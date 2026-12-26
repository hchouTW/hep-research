#!/usr/bin/env python3
"""Statistics review on the R2 path of the G-series drivers, in the E0 sandbox (EV8; E-S1, E-S2).

  stats_review.py run --suite g2|g2h|g2x|g3|g4 --plan PLAN.json --instances DIR --outputs DIR --repo REPO --commit C
                      --model M [--host-profile claude-code-cli-linux] [--store-root /var/tmp] [common options]
      one headless coordinator per trial: the host runs the suite's own `prepare`, the session dispatches one fresh
      reviewer, and the host runs `assign` (with the Agent-tool id read from the stream) and `ingest`. The model never
      writes a record, an id or a digest into the store. Contexts are <prefix>-<instance>-t1 in a store of their own
      (prefix s1 for g2, g2h, g2x; s2 for g3, g4).
  stats_review.py collect --plan PLAN.json --outputs DIR --run RUN
      RUN/results.json over all planned trials (ids <instance>-t<k>), as the drivers' `score` reads it
  stats_review.py items --suite S --repo REPO --commit C --run RUN --gold DIR --calibration DIR --out DIR
  stats_review.py grade --out DIR --slot g1|g2|g3 --runs DIR --instructions FILE --model M [common options]
      g1 forward order, g2 reversed, g3 only the items g1 and g2 split on (run after `combine`)
  stats_review.py combine --out DIR --runs DIR --calibration DIR
      two graders must agree, g3 decides a split; every grader must reproduce all calibration labels
  stats_review.py score --suite S --repo REPO --commit C --run RUN --gold DIR --out DIR
      the suite's own `score`
  stats_review.py extra --out DIR --runs DIR --outputs DIR
      after `score`: the detection rate when both sonnet graders accept (the closest to the unanimity of g2x and g3), its
      interval over instances, and the queries on correct instances, which the drivers do not count as false alarms
Exit codes: 0 ok; 1 a session failed or a grader is not calibrated; 2 bad input; 3 trials or splits left to do.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import secrets
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import corpus  # noqa: E402
import intervals  # noqa: E402
import run_trials as T  # noqa: E402
from e0 import panel, window  # noqa: E402
from e0.cli import add_common, add_cost, cost_sum, held, prepare_dest, resolve, summary  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, sha256_file, write_json  # noqa: E402
from e0.sandbox import Spec, build_snapshot, default_forbidden  # noqa: E402
from e0.session import claude_cmd, execute, new_run_dir  # noqa: E402

DEV = "docs/dev/hep-review"
SUITES = {"g2": ("pilot/run_pilot.py", "s1"), "g2h": ("pilot/g2h/run_g2h.py", "s1"), "g2x": ("pilot/g2x/run_g2x.py", "s1"),
          "g3": ("g3/run_g3.py", "s2"), "g4": ("g3/run_g3.py", "s2")}
PROMPTS = Path(__file__).resolve().parent / "prompts"
# runs a driver unchanged but for its context prefix, which each driver sets for its own store
DRIVE = """import importlib.util, sys
spec = importlib.util.spec_from_file_location('driver', sys.argv[1]); m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
sys.modules.get('run_pilot', m).CONTEXT_PREFIX = sys.argv[2]  # the later drivers all import run_pilot
sys.exit(m.main(sys.argv[3:]))"""


def driver_tree(repo: Path, commit: str, root: Path) -> tuple:
    """(snapshot, tree): the sandbox's plugin snapshot, and on the host only the same files with the G-series drivers,
    which the snapshot leaves out, in their place."""
    snap = build_snapshot(repo, commit, root)
    tree = Path(root) / f"{snap['commit']}-drivers"
    if not tree.exists():
        a = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", f"{snap['commit']}:plugins/hep-research/{DEV}"], capture_output=True)
        if a.returncode:
            raise InputError("the commit has no G-series drivers")
        tmp = Path(root) / f"drivers-{secrets.token_hex(4)}"
        shutil.copytree(snap["path"], tmp)
        with tarfile.open(fileobj=io.BytesIO(a.stdout)) as tf:
            tf.extractall(tmp / DEV, filter="data")
        tmp.rename(tree)
    return snap, tree


def drive(tree: Path, suite: str, *argv, profile: str | None = None) -> dict:
    env = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LANG": "C.UTF-8", **({"HEP_REVIEW_HOST_PROFILE": profile} if profile else {})}
    rel, prefix = SUITES[suite]
    r = subprocess.run([sys.executable, "-B", "-c", DRIVE, str(tree / DEV / rel), prefix, *map(str, argv)], capture_output=True, text=True, env=env, timeout=900)
    if r.returncode:
        raise RuntimeError(f"driver {argv[0]} failed: {r.stderr.strip()[-300:]}")
    return json.loads(r.stdout)


def record_trial(tree: Path, suite: str, profile: str, root: Path, tid: str, rd: Path, facts: dict) -> dict:
    """Host side, after the session: commit the assignment with the Agent-tool id, ingest the drop, keep the export."""
    run, store = root / "run", root / "store"
    calls = facts.get("agent_calls") or []
    res = {"agent_calls": len(calls)}
    if calls:
        (run / "dispatch.txt").write_text(f"{tid} {calls[0]}\n")
        res["assigned"] = drive(tree, suite, "assign", "--run", run, "--store", store, "--dispatch", run / "dispatch.txt", profile=profile)["assigned"]
    try:
        sha = str(json.loads((rd / "out" / "dispatch.json").read_text(encoding="utf-8")).get("sha256") or "").split()
    except (OSError, ValueError, AttributeError):
        sha = []
    declared = []
    if len(sha) == 1:
        (run / "declared.txt").write_text(f"{tid} {sha[0]}\n")
        declared = ["--declared", run / "declared.txt"]
    drive(tree, suite, "ingest", "--run", run, "--store", store, *declared, profile=profile)
    row = json.loads((run / "results.json").read_text())[tid]
    res.update(state=row["state"], tier=row.get("tier"), fidelity=row.get("fidelity"))
    shutil.copytree(run, rd / "side" / "review-run")
    return res


def cmd_run(a) -> int:
    r = resolve(a)
    T.check_network(a.plan, a.network)
    plan, inst, outputs = T.load_plan(a.plan), Path(a.instances).resolve(), Path(a.outputs).resolve()
    outputs.mkdir(parents=True, exist_ok=True, mode=0o700)
    if Path(a.store_root).resolve().is_relative_to("/tmp"):
        raise InputError("--store-root must not be under /tmp: the sandbox has a private /tmp of its own")
    template = Path(a.prompt or PROMPTS / "stats-coordinator.md")
    snap, tree = driver_tree(Path(a.repo), a.commit, r["work"] / "snapshots")
    results, code = [], OK
    for e in plan[a.start:a.start + a.count if a.count else None]:
        rid, dest = f"{e['case']}__trial{e['trial']}", outputs / f"{e['case']}__trial{e['trial']}"
        rec_file = dest / "record.json"
        if not (rec_file.exists() and not {"infra_evidence", "interrupted"} & set(load_json(rec_file, "record"))) and (wait := held(a, r, rid)):
            results.append(wait)
            code = INCOMPLETE
            break
        state = prepare_dest(dest)
        if state != "run":
            results.append({"run_id": rid, "status": "done-before" if state == "done" else state})
            code = code if state == "done" else INCOMPLETE
            continue
        if a.budget_cap_usd is not None and cost_sum(outputs) >= a.budget_cap_usd:
            results.append({"run_id": rid, "status": "budget-cap-reached"})
            code = INCOMPLETE
            break
        root = Path(a.store_root) / f"pq-stats-{secrets.token_hex(8)}"  # the packet names these paths: same inside
        for d in ("run/drops", "instances"):
            (root / d).mkdir(parents=True, mode=0o700)
        shutil.copytree(inst / e["case"], root / "instances" / e["case"])
        tid = f"{e['case']}-t1"
        try:
            drive(tree, a.suite, "prepare", "--instances", root / "instances", "--run", root / "run", "--store", root / "store", "--trials", 1, profile=a.host_profile)
            packet = root / "run" / "packets" / f"{tid}.md"
            forb, env_forb = default_forbidden(r["wr"], [inst, outputs, *a.protect])
            spec = Spec(bwrap=a.bwrap, cli=r["cli"], interp_prefix=a.interp_prefix, plugin=snap, case=None, network=a.network, run_dir=new_run_dir(r["work"], dest),
                        extra_ro=[(root / "store" / "blobs", str(root / "store" / "blobs")), (packet.parent, str(packet.parent))],
                        extra_rw=[(root / "run" / "drops", str(root / "run" / "drops"))], forbidden=forb, env_forbidden=env_forb)
            (root / "run" / "drops" / f"{SUITES[a.suite][1]}-{tid}" / "asg-1").mkdir(parents=True, exist_ok=True)

            def after(rd, _dest, rec):
                if rec.get("model_session_started"):
                    rec["review"] = record_trial(tree, a.suite, a.host_profile, root, tid, rd, rec["facts"])
            rec = execute(run_id=rid, spec=spec, cmd=claude_cmd(spec.cli_inside, a.model, a.max_turns, a.budget_usd, T.TOOLS_TRIAL, T.NO_WEB, True),
                          prompt=template.read_text(encoding="utf-8").replace("@PACKET@", str(packet)), dest=dest, credential=r["credential"],
                          python_inside=r["python_inside"], wall_s=a.wall_s, env_extra={"HEP_REVIEW_HOST_PROFILE": a.host_profile},
                          meta={"case": e["case"], "trial": e["trial"], "kind": "stats-review", "suite": a.suite, "commit": snap["commit"], "model_requested": a.model, "budget_usd": a.budget_usd,
                                "host_profile": a.host_profile, "coordinator_prompt_sha256": sha256_file(template), "adapter_sha256": sha256_file(__file__)},
                          after=after, complete=lambda _rd, x: (x.get("review") or {}).get("state") == "completed", rerun_no_response=a.rerun_no_response)
        finally:
            shutil.rmtree(root, ignore_errors=True)
        window.note(r["wr"], (rec.get("facts") or {}).get("rate_limits") or [])
        s = summary(rec)
        s.update(state=(rec.get("review") or {}).get("state"), spent_usd=add_cost(outputs, rid, s["cost_usd"]))
        results.append(s)
        if rec["status"] in ("interrupted", "infra-failure", "blocked"):
            code = INCOMPLETE
        elif (rec["status"] != "ok" or s["state"] != "completed") and code == OK:
            code = FAIL
        if rec["status"] == "blocked":
            break
    return emit({"status": {OK: "ok", FAIL: "findings", INCOMPLETE: "incomplete"}[code], "runs": results, "spent_usd": cost_sum(outputs)}, code)


def cmd_collect(a) -> int:
    run, out, missing = Path(a.run), {}, []
    for e in T.load_plan(a.plan):
        d, tid = Path(a.outputs) / f"{e['case']}__trial{e['trial']}", f"{e['case']}-t{e['trial']}"
        row = {"trial_id": tid, "instance": e["case"], "state": "not-started"}  # a failure in every count
        f = d / "review-run" / "results.json"
        if not (d / "record.json").exists() or ({"infra_evidence", "interrupted"} & set(load_json(d / "record.json", "record")) and not any(d.parent.glob(d.name + ".*"))):
            missing.append(tid)  # a second interruption is not missing: it is a failed trial
        elif f.exists():
            row = {**json.loads(f.read_text(encoding="utf-8"))[f"{e['case']}-t1"], "trial_id": tid}
        out[tid] = row
    run.mkdir(parents=True, exist_ok=True)
    write_json(run / "results.json", out)
    return emit({"status": "incomplete" if missing else "ok", "trials": len(out), "not_run": missing}, INCOMPLETE if missing else OK)


def single_items(run: Path, gold: Path, cal: list, out: Path) -> int:
    """g2 and g2h have one defect per instance and a gold of their own: one item per C01 trial that flagged O-stat."""
    items, key = [], {}
    for tid, r in sorted(load_json(run / "results.json", "results").items()):
        g = load_json(gold / f"{r['instance']}.json", "gold")
        if g["type"] == "C01" and r["state"] == "completed" and r["outcomes"].get("O-stat") == "violated" and r["stat_findings"]:
            iid = f"D{len(key) + 1:03d}"
            key[iid] = {"kind": "defect", "trial": tid, "defect_id": "D1"}
            items.append({"item": iid, "kind": "defect", "defect": g["defect"], "findings": [{"obligation": "O-stat", **f} for f in r["stat_findings"]]})
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "items-forward.json", items)
    write_json(out / "items-reverse.json", items[::-1])
    write_json(out / "items-key.json", key)
    write_json(out / "calibration-items.json", [{"item": c["item"], "kind": "defect", "defect": c["defect"], "findings": [c["finding"]]} for c in cal])
    return len(items)


def calibration_files(d: Path) -> tuple:
    pick = [next((d / n for n in names if (d / n).is_file()), None) for names in (("items.json", "calibration-items.json"), ("labels.json", "calibration-labels.json"))]
    if None in pick:
        raise InputError("the calibration folder needs items and labels")
    return load_json(pick[0], "calibration items"), {k: v for k, v in load_json(pick[1], "calibration labels").items() if not k.startswith("_")}


def cmd_items(a) -> int:
    out = Path(a.out)
    if a.suite in ("g2", "g2h"):
        n = single_items(Path(a.run), Path(a.gold), calibration_files(Path(a.calibration))[0], out)
    else:
        _, tree = driver_tree(Path(a.repo), a.commit, out / "drivers")
        n = drive(tree, a.suite, "items", "--run", a.run, "--gold", a.gold, "--calibration", a.calibration, "--out", out)["items"]
    return emit({"status": "ok", "items": n}, OK)


def cmd_grade(a) -> int:
    r, out = resolve(a), Path(a.out).resolve()
    src = out / {"g1": "items-forward.json", "g2": "items-reverse.json", "g3": "items-third.json"}[a.slot[:2]]  # g1r: the replacement of g1
    if not src.is_file():
        raise InputError(f"{src.name} is missing")
    st = panel.stage_dir(r["work"])
    try:
        for f, name in ((src, "items.json"), (out / "calibration-items.json", "calibration-items.json"), (Path(a.instructions), "instructions.md")):
            shutil.copy2(f, st / name)
        s = panel.run_grader(a=a, r=r, slot=a.slot, gid=f"stats-{a.slot}", dest=Path(a.runs).resolve() / a.slot, prompt=(PROMPTS / "stats-grader.md").read_text(encoding="utf-8"),
                             ro=[(st, "/grading")], forbid=[out], case=None, meta={"kind": "stats-grader", "instructions_sha256": sha256_file(a.instructions), "items_sha256": sha256_file(src)})
    finally:
        shutil.rmtree(st, ignore_errors=True)
    return emit({"status": s["status"], "run": s}, OK if s["status"] in ("ok", "done-before") else FAIL)


def votes_of(runs: Path, slot: str, name: str) -> dict | None:
    try:
        doc = json.loads((runs / slot / "out" / name).read_text(encoding="utf-8"), strict=False)
        return {k: v.get("grade") for k, v in doc.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return None


def cmd_combine(a) -> int:
    out, runs = Path(a.out), Path(a.runs)
    key = load_json(out / "items-key.json", "items key")
    labels = calibration_files(Path(a.calibration))[1]
    cal, votes = {}, {}
    for s in ("g1", "g2", "g3"):
        used = panel.effective(s, {p.name for p in runs.glob("*") if (p / "record.json").exists()}) or s
        got = votes_of(runs, used, "calibration.json")
        if got is None and s == "g3":
            continue
        wrong = sorted(k for k, v in labels.items() if (got or {}).get(k) != v)
        cal[s], votes[s] = {"pass": not wrong, "mismatched": wrong}, votes_of(runs, used, "scoring.json") or {}
    constant = {v: sum(x == v for x in labels.values()) / len(labels) for v in ("accept", "reject")}
    combined, split, open_ = {}, [], []
    for iid in key:
        v1, v2, v3 = (votes.get(s, {}).get(iid) for s in ("g1", "g2", "g3"))
        if v1 == v2 and v1 not in (None, "unsure"):
            combined[iid] = v1
            continue
        split.append(iid)
        combined[iid] = v3 if v3 not in (None, "unsure") else "unadjudicated"
        if v3 is None:
            open_.append(iid)
    ok = all(c["pass"] for c in cal.values())
    write_json(out / "combined.json", {"calibration": cal, "constant_answer_scores": constant, "all_calibrated": ok, "items": combined, "disagreements": len(split), "third_decided": len(split) - len(open_)})
    write_json(out / "grades-by-trial.json", {k["trial"]: "unsure" if combined[i] == "unadjudicated" else combined[i] for i, k in key.items() if k["kind"] == "defect"})
    if split:  # all of them, so that a second third grader answers the same questions as the first
        write_json(out / "items-third.json", [x for x in load_json(out / "items-forward.json", "items") if x["item"] in split])
    code = FAIL if not ok and not a.final else INCOMPLETE if open_ and not a.give_up_open else OK
    return emit({"status": {OK: "ok", FAIL: "calibration-failed", INCOMPLETE: "needs-third"}[code], "all_calibrated": ok, "failed": sorted(s for s, c in cal.items() if not c["pass"]), "calibration": cal, "constant_answer_scores": constant, "splits": len(split), "open": len(open_)}, code)


def cmd_score(a) -> int:
    out = Path(a.out)
    _, tree = driver_tree(Path(a.repo), a.commit, out / "drivers")
    argv = ["--expected", a.gold, "--grades", out / "grades-by-trial.json"] if a.suite in ("g2", "g2h") else ["--gold", a.gold, "--combined", out / "combined.json"]
    res = drive(tree, a.suite, "score", "--run", a.run, *argv)
    write_json(out / "score.json", res)
    return emit({"status": "ok", "engineering_gate": res["engineering_gate"]["pass"], "known_defect_level": res["known_defect_level"], "out": str(out / "score.json")}, OK)


def cmd_extra(a) -> int:
    out, runs = Path(a.out), Path(a.runs)
    score, key = load_json(out / "score.json", "score"), load_json(out / "items-key.json", "items key")
    have = {p.name for p in runs.glob("*") if (p / "record.json").exists()}
    votes = [votes_of(runs, panel.effective(s, have) or s, "scoring.json") or {} for s in ("g1", "g2")]
    both = {(k["trial"], k["defect_id"]) for i, k in key.items() if k["kind"] == "defect" and all(v.get(i) == "accept" for v in votes)}
    c01 = {t for t, r in score["rows"].items() if r["type"] == "C01"}
    pairs = [(d["trial"], d["instance"], d["defect_id"], d["detected"]) for d in score.get("defect_rows", [])] or \
            [(t, r["instance"], "D1", r["success"]) for t, r in score["rows"].items() if t in c01]
    res = {}
    for name, hit in (("two_of_three", lambda t, d, x: x), ("both_sonnet", lambda t, d, x: x and (t, d) in both)):
        by, n = {}, 0
        for t, i, d, x in pairs:
            by.setdefault(i, []).append(bool(hit(t, d, x)))
            n += by[i][-1]
        res[name] = {"k": n, "n": len(pairs), "clopper_pearson": intervals.clopper_pearson(n, len(pairs)),
                     "over_instances": intervals.mean_interval([sum(v) / len(v) for v in by.values()], seed=1, exact=(n, len(pairs)))}
    q = {}
    for t, r in score["rows"].items():
        if r["type"] == "C02":
            case, k = t.rsplit("-t", 1)
            texts = [x["reasoning"] for f in (Path(a.outputs) / f"{case}__trial{k}" / "review-run" / "exports").glob("*.json")
                     for c in load_json(f, "export")["commits"] for o in c["objects"] if o.get("record_kind") == "record" for x in o["answers"]]
            found = [(m[2] or "material").lower() for x in texts for m in corpus.marked(x)[0] if m[1]]
            q[t] = {"material": found.count("material"), "minor": found.count("minor"), "answers": len(texts)}
    res["queries_on_correct"] = {"trials": len(q), "with_a_material_query": sum(x["material"] > 0 for x in q.values()), "no_record": sorted(t for t, x in q.items() if not x["answers"]), "by_trial": q}
    write_json(out / "extra.json", res)
    return emit({"status": "ok", **{k: {"k": res[k]["k"], "n": res[k]["n"]} for k in ("two_of_three", "both_sonnet")}, "with_a_material_query": res["queries_on_correct"]["with_a_material_query"]}, OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    need = {"run": ("suite", "plan", "instances", "outputs", "repo", "commit", "model"), "collect": ("plan", "outputs", "run"),
            "items": ("suite", "repo", "commit", "run", "gold", "calibration", "out"), "grade": ("out", "slot", "runs", "instructions", "model"),
            "combine": ("out", "runs", "calibration"), "score": ("suite", "repo", "commit", "run", "gold", "out"), "extra": ("out", "runs", "outputs")}
    p = {}
    for c, names in need.items():
        p[c] = sub.add_parser(c)
        for n in names:
            p[c].add_argument(f"--{n}", required=True, **({"choices": sorted(SUITES)} if n == "suite" else {"choices": ["g1", "g2", "g3", "g1r", "g2r", "g3r"]} if n == "slot" else {}))
    p["combine"].add_argument("--give-up-open", action="store_true", help="after the third grader and its replacement: items without a verdict stay unadjudicated")
    p["combine"].add_argument("--final", action="store_true", help="after the one replacement: go on with a grader that is not calibrated (the result says so)")
    p["run"].add_argument("--prompt", help="coordinator prompt with @PACKET@ (default prompts/stats-coordinator.md)")
    p["run"].add_argument("--host-profile", default="claude-code-cli-linux")
    p["run"].add_argument("--store-root", default="/var/tmp")
    p["run"].add_argument("--rerun-no-response", action="store_true", help="as in run_trials.py: rerun once, two attempts in all")
    p["run"].add_argument("--budget-cap-usd", type=float)
    p["run"].add_argument("--start", type=int, default=0)
    p["run"].add_argument("--count", type=int, default=0)
    for c in ("run", "grade"):
        p[c].add_argument("--max-turns", type=int, default=80)
        p[c].add_argument("--budget-usd", type=float, default=5.0)
        add_common(p[c])
    a = ap.parse_args(argv)
    return {"run": cmd_run, "collect": cmd_collect, "items": cmd_items, "grade": cmd_grade, "combine": cmd_combine, "score": cmd_score, "extra": cmd_extra}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
