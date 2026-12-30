#!/usr/bin/env python3
"""The whole case build of E-R2 and E-S2, started by the user; the developer context starts it on development papers only.

  author_build.py er2-draft --config CFG.json --root AUTHOR --work WORK --wr WR     pool, proposals, vetting, draw, Chinese bases,
      draft instances, control audit; ends with the audit sheets in WORK/er2/draft/private/audit/ for the user
  author_build.py er2-final (same options)     reads the answered sheets, builds AUTHOR/manuscript-review-2/{public,private},
      adds calibration set, audit records and run plan, writes manifest and commitments; custody.sh encrypts
  author_build.py g4-draft  (same options)     builds and checks suite G4, audits its correct instances, writes the sheets
  author_build.py g4-final  (same options)     refuses if the user confirmed a major mistake (then: --discard, and g4-draft
      again with a new seed); else seals; custody.sh encrypts
  author_build.py node-fetch --config CFG.json --work WORK/er2     (a Slurm job of er2-draft: arXiv pool and sources)

Runs on the login node, which has the figure converters, and waits for Slurm jobs that hold every model session and the
arXiv download. A stage that stops (usage window, time limit) is started again with the same command: finished
steps are marked in WORK and skipped. The seed is 256 random bits in WORK/er2/secret.json (mode 0600), read by the steps in this
process, never on a command line and never printed. What a step prints goes to WORK/<suite>/log.txt, which names papers and
mistakes and belongs to the user; the console shows step names and states only. --local runs the jobs here (tests).
Exit codes: 0 ok; 1 a step failed; 2 bad input; 3 stopped, start again or answer the sheets.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import secrets
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import check_run  # noqa: E402
import er2_build as E  # noqa: E402
import er2_plan  # noqa: E402
import mutate as M  # noqa: E402
import paper_pool as P  # noqa: E402
import seal  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, python_prefix, sha256_file, write_json  # noqa: E402

PARTITION, ACCOUNT = "edr2-al9_short_serial", "ams"  # never --qos (site rule)
FIELDS = {"window", "quota", "max_tries", "literature", "latex", "zh", "genres", "vetter", "auditor", "writer", "cards", "calibration", "calibration_sha256", "cards_sha256", "jobs", "both_arm_defects"}


class Stop(Exception):
    """(exit code, message without any case content)"""


def tree_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(p for d in ("calibration", "calibration-key") for p in (root / d).rglob("*") if p.is_file()):
        h.update(f"{p.relative_to(root).as_posix()} {sha256_file(p)}\n".encode())
    return h.hexdigest()


class Build:
    def __init__(self, a, suite: str):
        self.a, self.cfg = a, load_json(a.config, "build configuration")
        if set(self.cfg) != FIELDS:
            raise InputError(f"build configuration: fields must be {sorted(FIELDS)}")
        self.cfg["cards"] = os.path.expanduser(self.cfg["cards"])
        if a.stage != "node-fetch" and (bad := check_run.cards_differ(Path(self.cfg["cards"]), self.cfg["cards_sha256"])):
            raise InputError(f"the base cards are not the frozen ones: {', '.join(bad)}")
        self.w = Path(a.work).resolve() / suite
        self.w.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.w.parent, 0o700)
        os.chmod(self.w, 0o700)
        (self.w / "done").mkdir(exist_ok=True)

    def say(self, text: str) -> None:
        print(text, flush=True)

    def call(self, main, *argv, allow=(OK,)) -> int:
        """A tool's main() in this process: its output, which may name papers, goes to the log."""
        with open(self.w / "log.txt", "a", encoding="utf-8") as f, contextlib.redirect_stdout(f):
            rc = main([str(x) for x in argv])
        if rc not in allow:
            if argv[0] == "collect" and rc == INCOMPLETE and main is E.main:
                raise Stop(rc, "some sheets have no valid answer after ANSWER: (see the sheets in private/audit), then start the same command again")
            raise Stop(FAIL if rc == FAIL else INCOMPLETE if rc == INCOMPLETE else rc, "the step did not finish; the reason is in log.txt of the work folder")
        return rc

    def step(self, name: str, fn) -> None:
        mark = self.w / "done" / name
        if mark.exists():
            return
        self.say(f"{name} ...")
        try:
            fn()
        except Stop as e:
            raise Stop(e.args[0], f"{name}: {e.args[1]}") from None
        mark.touch()

    def jobs(self, name: str, script: str, args: list, n: int, sandbox: bool, hours: int = 3) -> None:
        """N parallel jobs of SCRIPT with --part k/N; waits for all. A held or failed session makes its job fail; a rerun redoes only those."""
        d, run = self.w / "jobs", []
        d.mkdir(exist_ok=True)
        cli = os.path.realpath(shutil.which(self.a.claude_bin) or self.a.claude_bin)
        for k in range(1, n + 1):
            cmd = [sys.executable, "-B", str(HERE / script), *map(str, args), *(["--part", f"{k}/{n}"] if n > 1 else [])]
            if sandbox:
                cmd += ["--wr", self.a.wr, "--credential", self.a.credential, "--network", self.a.network, "--claude-bin", cli, "--interp-prefix", python_prefix(), "--wall-s", "1800"]
            s, log = d / f"{name}-{k}.sh", d / f"{name}-{k}.log"
            work = f' --sweep --work-root "/var/tmp/rp-build-{os.getuid()}-{name}-{k}"' if sandbox else ""
            s.write_text(f"#!/bin/bash\n#SBATCH --job-name=rp-build-{k}\n#SBATCH --partition={PARTITION}\n#SBATCH --account={ACCOUNT}\n#SBATCH --time=0{hours}:59:00\n"
                         f"#SBATCH --cpus-per-task=2\n#SBATCH --mem=6G\n#SBATCH --export=NONE\n#SBATCH --output={log}\n#SBATCH --open-mode=append\n"
                         f"export HOME={shlex.quote(str(Path.home()))} PATH={shlex.quote(os.path.dirname(sys.executable))}:/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1\n"
                         f"{shlex.join(cmd)}{work}\n", encoding="utf-8")
            with open(log, "a", encoding="utf-8") as f:
                run.append(subprocess.Popen(["bash", str(s)] if self.a.local else ["sbatch", "--wait", "--parsable", str(s)], stdout=f, stderr=f))
        bad = sum(p.wait() != 0 for p in run)
        if bad:
            raise Stop(INCOMPLETE, f"{bad} of {n} jobs did not finish; start the same command again (after the usage window's reset, if it was full)")

    def private(self, path: Path, doc) -> None:
        path.touch(mode=0o600)
        write_json(path, doc)


# ---------------------------------------------------------------- E-R2

def node_fetch(b: Build) -> int:
    seed, c = str(load_json(b.w / "secret.json", "secret")["seed"]), b.cfg
    if not (b.w / "pool.json").exists():
        b.call(P.main, "list", "--from", c["window"][0], "--until", c["window"][1], "--out", b.w / "pool.json")
    number = int(hashlib.sha256(f"{seed}:fetch".encode()).hexdigest(), 16)  # paper_pool.py takes a number
    b.call(P.main, "fetch", "--pool", b.w / "pool.json", "--quota", c["quota"], "--seed", number, "--dest", b.w / "papers", "--max-tries", c["max_tries"], allow=(OK, INCOMPLETE))
    return OK  # a category that has fewer papers than its quota is used up; the draw tells whether that is enough


def er2_draft(b: Build) -> None:
    w, c, n = b.w, b.cfg, b.cfg["jobs"]
    if not (w / "secret.json").exists():
        b.private(w / "secret.json", {"seed": secrets.token_hex(32)})
    seed = load_json(w / "secret.json", "secret")["seed"]
    for name in ("latex", "zh"):
        write_json(w / f"{name}.cfg.json", c[name])

    def vetted(kind: str, papers: Path, lit: int) -> None:
        f = {k: w / f"{kind}.{k}.json" for k in ("proposals", "vetted", "build")}
        b.step(f"{kind}-propose", lambda: b.call(E.main, "propose", "--papers", papers, "--config", w / f"{kind}.cfg.json", "--seed", seed, "--out", f["proposals"], "--literature", lit))
        b.step(f"{kind}-vet", lambda: b.jobs(f"{kind}-vet", "er2_build.py", ["vet", "--proposals", f["proposals"], "--papers", papers, "--runs", w / f"{kind}-vet", "--model", c["vetter"]], n if kind == "latex" else 1, True))
        b.step(f"{kind}-merge", lambda: b.call(E.main, "merge-vet", "--proposals", f["proposals"], "--papers", papers, "--runs", w / f"{kind}-vet", "--out", f["vetted"]))
        b.step(f"{kind}-draw", lambda: b.call(E.main, "draw", "--vetted", f["vetted"], "--papers", papers, "--config", w / f"{kind}.cfg.json", "--seed", seed, "--out", f["build"],
                                              *(["--sp2", w / "sp2"] if kind == "latex" else []), allow=(OK, INCOMPLETE)))

    b.step("fetch", lambda: b.jobs("fetch", "author_build.py", ["node-fetch", "--config", Path(b.a.config).resolve(), "--work", w.parent], 1, False))
    (w / "sp2").mkdir(exist_ok=True)
    b.step("corrections", lambda: b.call(E.main, "sp2", "--pool", w / "pool.json", "--dest", w / "sp2"))
    vetted("latex", w / "papers", c["literature"])

    def bases() -> None:
        author = w / "zh"
        author.mkdir(exist_ok=True, mode=0o700)
        t = (HERE / "prompts" / "zh-base-writer.md").read_text(encoding="utf-8")
        (author / "brief.md").write_text(t.replace("@N@", str(len(c["genres"]))).replace("@EVAL@", "eval").replace("@GENRES@", "、".join(c["genres"])), encoding="utf-8")
        if not (author / "eval" / "bases").is_dir():
            b.jobs("zh-write", "author_mode.py", ["start", "--author", author, "--evaluation", "eval", "--brief", author / "brief.md", "--engine", "claude", "--model", c["writer"]], 1, True)
        b.call(E.main, "bases", "--bases", author / "eval" / "bases", "--out", w / "zh-papers")
    b.step("chinese-bases", bases)
    vetted("zh", w / "zh-papers", 0)
    ev = w / "draft"

    def build() -> None:
        shutil.rmtree(ev, ignore_errors=True)  # a half-built draft of this run
        plans = [load_json(w / f"{k}.build.json", "build plan") for k in ("latex", "zh")]
        write_json(w / "draft.build.json", {"seed": seed, "instances": [e for p in plans for e in p["instances"] + p["reserve"]]})  # the reserve too: its papers are audited like the others
        b.call(M.main, "build", "--papers", w / "papers", "--plan", w / "draft.build.json", "--out", ev, "--literature")
    b.step("draft-instances", build)
    audit(b, ev, n)
    b.step("sheets", lambda: b.call(E.main, "sheets", "--author", ev, "--config", w / "latex.cfg.json", "--seed", seed, "--sp2", w / "sp2"))
    b.say(f"Sheets to answer: {len(list((ev / 'private' / 'audit').glob('*.txt')))} files in {ev / 'private' / 'audit'}")


def audit(b: Build, ev: Path, n: int) -> None:
    import control_audit
    runs = b.w / "audit-runs"
    args = ["run", "--author", ev, "--cards", b.cfg["cards"], "--runs", runs, "--model", b.cfg["auditor"]]
    b.step("control-audit", lambda: b.jobs("control-audit", "control_audit.py", args, n, True))
    b.step("control-audit-collect", lambda: b.call(control_audit.main, "collect", "--author", ev, "--runs", runs, "--out", ev / "private" / "control-audit.json"))


def er2_final(b: Build) -> None:
    import control_audit
    w, c, draft, out = b.w, b.cfg, b.w / "draft", Path(b.a.root).resolve() / "manuscript-review-2"
    if not (w / "done" / "sheets").exists():
        raise InputError("er2-draft has not finished")
    seed, cal = load_json(w / "secret.json", "secret")["seed"], Path(os.path.expanduser(c["calibration"]))
    if tree_digest(cal) != c["calibration_sha256"]:
        raise InputError("the calibration set is not the frozen one")

    def answers() -> None:
        b.call(E.main, "collect", "--author", draft)
        b.call(E.main, "apply-audit", "--author", draft, "--build", f"{w / 'latex.build.json'},{w / 'zh.build.json'}", "--out", w / "final.build.json", "--sp2", w / "sp2", "--config", w / "latex.cfg.json", "--seed", seed)
    b.step("answers", answers)

    def build() -> None:
        shutil.rmtree(out, ignore_errors=True)
        out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(out.parent, 0o700)
        b.call(M.main, "build", "--papers", w / "papers", "--plan", w / "final.build.json", "--out", out, "--literature")
    b.step("instances", build)

    def late_audit() -> None:  # corrected versions enter as controls only now; what is found is recorded, and no sheet asks about it
        new = [i for i in control_audit.controls(out) if not (w / "audit-runs" / i / "record.json").exists()]
        if new:
            b.jobs("late-audit", "control_audit.py", ["run", "--author", out, "--cards", c["cards"], "--runs", w / "audit-runs", "--model", c["auditor"], "--only", ",".join(new)], 1, True)
        b.call(control_audit.main, "collect", "--author", out, "--runs", w / "audit-runs", "--out", out / "private" / "control-audit.json")
    b.step("late-control-audit", late_audit)

    def records() -> None:
        priv = out / "private"
        for d in ("calibration", "calibration-key"):
            shutil.copytree(cal / d, priv / d)
        shutil.copytree(draft / "private" / "audit", priv / "audit")
        (priv / "build").mkdir()
        for f in ("secret.json", "pool.json", "log.txt", "latex.build.json", "zh.build.json", "final.build.json", "latex.vetted.json", "zh.vetted.json"):
            shutil.copy2(w / f, priv / "build" / f)
        shutil.copy2(w / "papers" / "fetch.json", priv / "build" / "fetch.json")
        shutil.copytree(w / "zh" / "eval" / "bases", priv / "build" / "bases")
        b.call(er2_plan.main, "--private", priv, "--secret", w / "secret.json", "--out", priv / "plan", "--both-arm-defects", c["both_arm_defects"])
        run_plan = Path(b.a.wr).resolve() / "sealed" / out.name / "plan"  # the launcher needs it during the runs; it names what arm A leaves out
        shutil.rmtree(run_plan, ignore_errors=True)
        shutil.copytree(priv / "plan", run_plan)
    b.step("records-and-plan", records)
    seal_eval(b, out)


def seal_eval(b: Build, out: Path) -> None:
    """The manifest and the commitments name the files of each instance, and so its kind: they stay in the private part, and only
    their digests are handed over before the reveal."""
    pub, keep = b.w / "to-commit", b.w / "sealing"
    pub.mkdir(exist_ok=True)
    keep.mkdir(exist_ok=True)
    b.step("calibration-check", lambda: b.call(seal.main, "check-calibration", out))
    b.step("manifest", lambda: b.call(seal.main, "manifest", out, "--out", keep / "manifest.json"))
    b.step("commitments", lambda: b.call(seal.main, "commit", out, "--out", keep / "commitments.json"))
    into = out / "private" / "_nonces" / "sealing"
    into.mkdir(exist_ok=True)
    files = [keep / "manifest.json", keep / "commitments.json", *(out / "private" / "plan" / f for f in ("plan-A.json", "plan-B.json", "order.json"))]
    for f in files[:2]:
        shutil.copy2(f, into / f.name)
    write_json(pub / "digests.json", {f.name: sha256_file(f) for f in files})
    encryption(b, out)


def encryption(b: Build, out: Path) -> None:
    b.call(seal.main, "commands", out, "--sealed", Path(b.a.wr) / "sealed" / out.name)  # refuses strays and a calibration set that tells its answers
    give = Path(b.a.wr).resolve() / "sealed" / out.name / "to-commit"
    shutil.rmtree(give, ignore_errors=True)
    shutil.copytree(b.w / "to-commit", give)
    b.say("Ready to encrypt (custody.sh encrypt)")


# ---------------------------------------------------------------- E-S2, suite G4

def g4_draft(b: Build) -> None:
    import gen_stats
    w, ev = b.w, Path(b.a.root).resolve() / "statistics-multi-step-g4"

    def build() -> None:
        shutil.rmtree(ev, ignore_errors=True)
        ev.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(ev.parent, 0o700)
        b.call(gen_stats.main, "build", "--out", ev)
        b.call(gen_stats.main, "verify", ev)
    b.step("suite", build)
    audit(b, ev, min(5, b.cfg["jobs"]))
    write_json(w / "audit.cfg.json", {"audit_controls": 100})  # every major candidate: a confirmed one discards the suite
    seed = load_json(ev / "private" / "seed.json", "seed")["seed"]
    b.step("sheets", lambda: b.call(E.main, "sheets", "--author", ev, "--config", w / "audit.cfg.json", "--seed", seed))
    b.say(f"Sheets to answer: {len(list((ev / 'private' / 'audit').glob('*.txt')))} files in {ev / 'private' / 'audit'}")


def g4_final(b: Build) -> None:
    import seal_stats
    w, ev = b.w, Path(b.a.root).resolve() / "statistics-multi-step-g4"
    if not (w / "done" / "sheets").exists():
        raise InputError("g4-draft has not finished")
    if b.a.discard:
        shutil.rmtree(ev)
        shutil.rmtree(w)
        b.say("suite discarded; correct the generator before g4-draft is started again")
        return
    b.step("answers", lambda: b.call(E.main, "collect", "--author", ev))
    if load_json(ev / "private" / "audit" / "answers.json", "answers")["counts"].get("kept"):
        raise Stop(FAIL, "a correct instance has a confirmed major mistake: the suite cannot be used. Tell the developer, then run g4-final --discard")
    b.step("commitments", lambda: b.call(seal_stats.main, "seal", "--author", ev, "--out", w / "sealed-out"))
    pub = w / "to-commit"
    pub.mkdir(exist_ok=True)
    shutil.copy2(w / "sealed-out" / "commitments.json", pub / "commitments.json")
    encryption(b, ev)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["er2-draft", "er2-final", "g4-draft", "g4-final", "node-fetch"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--root")
    ap.add_argument("--wr", default="")
    ap.add_argument("--claude-bin", default="claude")
    ap.add_argument("--credential", default="token-file")
    ap.add_argument("--network", default="api-only")
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--discard", action="store_true")
    a = ap.parse_args(argv)
    if a.stage != "node-fetch" and not (a.root and a.wr):
        raise InputError("--root and --wr are needed")
    os.umask(0o077)
    b = Build(a, "g4" if a.stage.startswith("g4") else "er2")
    if a.stage == "node-fetch":
        return node_fetch(b)
    try:
        {"er2-draft": er2_draft, "er2-final": er2_final, "g4-draft": g4_draft, "g4-final": g4_final}[a.stage](b)
    except Stop as e:
        return emit({"status": "stopped", "why": e.args[1]}, e.args[0])
    return emit({"status": "ok", "stage": a.stage}, OK)


if __name__ == "__main__":
    sys.exit(main())
