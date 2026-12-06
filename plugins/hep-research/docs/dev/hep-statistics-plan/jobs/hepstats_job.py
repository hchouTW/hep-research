"""Job entry of the hep-statistics strengthening task on Slurm (development tool, task spec A9; not a plugin tool).

Every batch chunk of the task runs this file, from a detached run worktree, through the batch-schedulers adapter
(`adapters/batch-schedulers/batch_campaign.py`): the frozen command names this file by its absolute path in the run
worktree, so the approver checks one entry point. Modes (one chunk = the manifest items [start, stop)):

  check   --layout gate|units|static --shards N --jobs J --index {start} --out {out} [--module-timeout S]
          item k < N: run_all_checks.py --part units --shard k+1/N; layout gate adds item N (--part static) and
          item N+1 (--part ams-optional, HEP_AMS_OPTIONAL_TIMEOUT 3600 unless set); layout static has one item (--part static).
          Always --no-cli. Check-run records go to <campaign>/records/<chunk>/<run folder>/.
  modules --list A+B+... --index {start} --stop {stop} --out {out} [--slow] [--module-timeout S]
          python3 -m unittest on list items [start, stop) (module names written with ':' for '.', '+' between them;
          the adapter's command grammar admits no '.'), each with its own time limit; --slow sets HEP_SLOW_TESTS=1.
  study   --script=ABS --prereg=ABS --start {start} --stop {stop} --out {out}
          runs `<python> SCRIPT run --prereg PREREG --start A --stop B --out OUT`; SCRIPT lies under
          docs/dev/hep-statistics-plan/studies/ of this worktree and writes additive counts only.
  probe   --out {out}
          site probe (A9.1): reads <campaign>/token written on the login node, writes <campaign>/records/<chunk>/
          node.json (host, Python, NumPy, SciPy, TMPDIR, /tmp/.git); proves the shared file system both ways.

The result written to {out} is additive (batch_campaign.py merge sums every key): a failing test or a non-covering toy
is a result, not a failed chunk; the exit code is non-zero only when the work could not run (no record written,
refusal). Environment: TMPDIR private and node-local (S4 tmp_base from the site file, else /var/tmp, else the chunk folder),
PYTHONPATH/PYTHONHOME/PYTHONSTARTUP/PYTHONUSERBASE removed and PYTHONNOUSERSITE=1, GIT_OPTIONAL_LOCKS=0 (no
index refresh in a job), PYTHONDONTWRITEBYTECODE=1, HEP_RESEARCH_REPRODUCIBLE removed. Refuses to run from a worktree
that has a branch checked out (an editing worktree) or inside the progress or integration worktree.
Exit codes: 0 ran (see the result), 2 usage or refusal, 3 the work could not run. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[4]  # <plugin>/docs/dev/hep-statistics-plan/jobs/hepstats_job.py
STUDIES = PLUGIN / "docs" / "dev" / "hep-statistics-plan" / "studies"


def refuse(msg: str) -> int:
    print(f"hepstats_job: refused: {msg}", file=sys.stderr)
    return 2


def worktree_head(plugin: Path) -> tuple[Path | None, str | None]:
    """(worktree root, HEAD text) read from files only: no git process, no lock."""
    for d in [plugin, *plugin.parents]:
        g = d / ".git"
        if g.is_file():
            gitdir = Path(g.read_text(encoding="utf-8").split("gitdir:", 1)[1].strip())
            gitdir = gitdir if gitdir.is_absolute() else (d / gitdir).resolve()
            return d, (gitdir / "HEAD").read_text(encoding="utf-8").strip()
        if g.is_dir():
            return d, (g / "HEAD").read_text(encoding="utf-8").strip()
    return None, None


def site_tmp_base(out: Path) -> Path:
    """S4 tmp_base from $HUB/.hepstats/site/site.json (the campaign folder is $HUB/.hepstats/jobs/<WP>/<K>)."""
    try:
        site = chunk_dirs(out)[0].parent.parent.parent / "site" / "site.json"
        return Path(json.loads(site.read_text(encoding="utf-8"))["tmp_base"])
    except (OSError, ValueError, KeyError, IndexError):
        return Path("/var/tmp")


def job_env(work: Path, base: Path) -> dict:
    drop = {"HEP_RESEARCH_REPRODUCIBLE", "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE"}
    env = {k: v for k, v in os.environ.items() if k not in drop}   # --export=NONE reloads the login environment
    env["PYTHONNOUSERSITE"] = "1"
    try:
        private_tmp = Path(tempfile.mkdtemp(prefix="hepstats-", dir=base if os.access(base, os.W_OK) else work))
    except OSError:
        private_tmp = Path(tempfile.mkdtemp(prefix="hepstats-", dir=work))
    os.chmod(private_tmp, 0o700)
    env.update(TMPDIR=str(private_tmp), GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", PYTHONDONTWRITEBYTECODE="1",
               PATH=f"{Path(sys.executable).parent}:{env.get('PATH', '/usr/bin:/bin')}")
    return env


def chunk_dirs(out: Path) -> tuple[Path, str]:
    """{out} is <campaign>/outputs/<chunk>/.run-XXXX/out.json (core/partition/runner.py): the campaign folder and the
    chunk id, so records land in <campaign>/records/<chunk>/<run folder>/ and survive the runner's temporary folder."""
    run_dir = out.resolve().parent
    chunk = run_dir.parent
    return chunk.parent.parent, f"{chunk.name}/{run_dir.name.lstrip('.')}"


def run_checks(a, env: dict) -> tuple[dict, int]:
    k = a.index
    n = a.shards
    if k < n and a.layout != "static":
        part = ["--part", "units", "--shard", f"{k + 1}/{n}"]
    elif (a.layout == "gate" and k == n) or (a.layout == "static" and k == 0):
        part = ["--part", "static"]
    elif a.layout == "gate" and k == n + 1:
        part = ["--part", "ams-optional"]  # 3600 s as in the 0.75.0 release job (1800 s timed out under node load)
        env = dict(env, HEP_AMS_OPTIONAL_TIMEOUT=env.get("HEP_AMS_OPTIONAL_TIMEOUT", "3600"))
    else:
        return {}, refuse(f"index {k} outside layout {a.layout} with {n} shards")
    campaign, sub = chunk_dirs(Path(a.out))
    rec = campaign / "records" / sub
    rec.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(PLUGIN / "tools" / "run_all_checks.py"), "--no-cli", "--jobs", str(a.jobs),
           "--out", str(rec), *part]
    if a.module_timeout:
        cmd += ["--module-timeout", str(a.module_timeout)]
    with open(rec / "stdout.log", "w") as o, open(rec / "stderr.log", "w") as e:
        p = subprocess.run(cmd, cwd=PLUGIN, env=env, stdout=o, stderr=e)
    files = sorted(rec.glob("check-run-*.json"))
    if not files:
        print(f"no check-run record (exit {p.returncode}); see {rec}/stderr.log", file=sys.stderr)
        return {}, 3
    doc = json.loads(files[-1].read_text(encoding="utf-8"))
    units = next((c for c in doc["checks"] if c.get("name") == "unittest"), {})
    uc = units.get("counts") or {}
    return {"records": 1, "checks_pass": doc["counts"]["pass"], "checks_fail": doc["counts"]["fail"],
            "checks_skip": doc["counts"]["skip"], "tests_run": uc.get("run", 0),
            "tests_failed": uc.get("failures", 0) + uc.get("errors", 0),
            "modules_unfinished": uc.get("modules_failed_to_finish", 0)}, 0


def run_modules(a, env: dict) -> tuple[dict, int]:
    names = [m.replace(":", ".") for m in a.list.split("+") if m]
    if not 0 <= a.index < a.stop <= len(names):
        return {}, refuse(f"range [{a.index}, {a.stop}) outside the {len(names)} listed modules")
    if a.slow:
        env = dict(env, HEP_SLOW_TESTS="1")
    campaign, sub = chunk_dirs(Path(a.out))
    rec = campaign / "records" / sub
    rec.mkdir(parents=True, exist_ok=True)
    res = {"modules": 0, "modules_ok": 0, "modules_failed": 0, "modules_timed_out": 0}
    for m in names[a.index:a.stop]:
        with open(rec / f"{m}.log", "w") as fh:
            try:
                p = subprocess.run([sys.executable, "-m", "unittest", m], cwd=PLUGIN, env=env, stdout=fh,
                                   stderr=subprocess.STDOUT, timeout=a.module_timeout)
                key = "modules_ok" if p.returncode == 0 else "modules_failed"
            except subprocess.TimeoutExpired:
                key = "modules_timed_out"
        res["modules"] += 1
        res[key] += 1
    return res, 0


def run_study(a, env: dict) -> tuple[dict, int]:
    script, prereg = Path(a.script).resolve(), Path(a.prereg).resolve()
    for f in (script, prereg):
        if STUDIES.resolve() not in f.parents or not f.is_file():
            return {}, refuse(f"{f} is not a file under {STUDIES}")
    out = Path(a.out)
    p = subprocess.run([sys.executable, str(script), "run", "--prereg", str(prereg), "--start", str(a.start),
                        "--stop", str(a.stop), "--out", str(out)], cwd=PLUGIN, env=env)
    if p.returncode != 0 or not out.is_file():
        print(f"study exit {p.returncode}", file=sys.stderr)
        return {}, 3
    return json.loads(out.read_text(encoding="utf-8")), 0


def run_probe(a, env: dict) -> tuple[dict, int]:
    campaign, sub = chunk_dirs(Path(a.out))
    token = (campaign / "token").read_text(encoding="utf-8").strip() if (campaign / "token").is_file() else None
    rec = campaign / "records" / sub
    rec.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([sys.executable, "-I", "-c", "import sys, numpy, scipy; print(sys.version.split()[0], numpy.__version__, scipy.__version__)"],
                       capture_output=True, text=True, env=env)
    doc = {"host": os.uname().nodename, "token": token, "python": p.stdout.strip() or p.stderr.strip()[-300:],
           "executable": sys.executable, "tmpdir": env["TMPDIR"], "tmp_dot_git": os.path.exists("/tmp/.git"),
           "tmp_fs": subprocess.run(["stat", "-f", "-c", "%T", env["TMPDIR"]], capture_output=True, text=True).stdout.strip(),
           "tmp_mode": oct(os.stat(env["TMPDIR"]).st_mode & 0o777),
           "slurm_job_id": os.environ.get("SLURM_JOB_ID"), "cpus_on_node": os.environ.get("SLURM_CPUS_ON_NODE")}
    (rec / "node.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    tmp_ok = doc["tmp_mode"] == "0o700" and not any(x in doc["tmp_fs"].lower() for x in ("ceph", "nfs", "lustre", "gpfs", "fuse"))
    return {"probes": 1, "token_seen": int(token is not None), "python_ok": int(p.returncode == 0 and sys.version_info >= (3, 13)),
            "tmp_ok": int(tmp_ok)}, 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="mode", required=True)
    c = sub.add_parser("check")
    c.add_argument("--layout", choices=["gate", "units", "static"], required=True)
    c.add_argument("--shards", type=int, required=True)
    c.add_argument("--jobs", type=int, default=4)
    c.add_argument("--module-timeout", type=int)
    c.add_argument("--index", type=int, required=True)
    c.add_argument("--out", required=True)
    m = sub.add_parser("modules")
    m.add_argument("--list", required=True)
    m.add_argument("--index", type=int, required=True)
    m.add_argument("--stop", type=int, required=True)
    m.add_argument("--slow", action="store_true")
    m.add_argument("--module-timeout", type=int, default=1800)
    m.add_argument("--out", required=True)
    s = sub.add_parser("study")
    s.add_argument("--script", required=True)
    s.add_argument("--prereg", required=True)
    s.add_argument("--start", type=int, required=True)
    s.add_argument("--stop", type=int, required=True)
    s.add_argument("--out", required=True)
    pr = sub.add_parser("probe")
    pr.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    wt, head = worktree_head(PLUGIN)
    if wt is None or head is None:
        return refuse(f"{PLUGIN} is not inside a git worktree")
    if head.startswith("ref:"):
        return refuse(f"{wt} has a branch checked out ({head[5:]}): jobs run only from a detached run worktree (A9.4)")
    if wt.name in ("integration", "progress"):
        return refuse(f"{wt} is the {wt.name} worktree")
    work = Path(a.out).resolve().parent
    env = job_env(work, site_tmp_base(Path(a.out)))
    try:
        result, code = {"check": run_checks, "modules": run_modules, "study": run_study, "probe": run_probe}[a.mode](a, env)
    finally:
        shutil.rmtree(env["TMPDIR"], ignore_errors=True)
    if code == 0:
        Path(a.out).write_text(json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
