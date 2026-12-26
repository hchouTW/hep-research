#!/usr/bin/env python3
"""Launches the reviews of a plan as one Slurm array, in the plan's order, a few at a time.

  launch_trials.py submit --launch LAUNCH.json --step NAME --wr WR [--concurrency 8] [--dry-run]
      LAUNCH.json {"order": ORDER.json of er2_plan.py or null, "arms": {"A": {"script": "run_trials.py"|"stats_review.py",
      "plan": PLAN.json, "outputs": DIR, "args": [every other option of `run`]}, ...}}. Without an order there is one arm, in its plan's
      order. The first review of a fresh start runs alone; the others start only if it succeeds. The same command again
      submits what is left: reviews without a record, held by the usage guard, or cut by a limit, a signal or a lost node (the runner
      allows two attempts). It refuses while earlier jobs of this launch run, and starts one alone until one has succeeded
  launch_trials.py task --launch LAUNCH.json --index N      one review, inside a job
  launch_trials.py status --launch LAUNCH.json              counts per arm and state, nothing about any case

Prints counts and job ids only. Exit codes: 0 ok (status: every review ended); 1 submission failed; 2 bad input; 3 reviews left.
"""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run_trials as T  # noqa: E402
from e0.common import FAIL, INCOMPLETE, OK, InputError, check_id, digest_tree, emit, load_json, main_guard, python_prefix, write_json  # noqa: E402

PARTITION, ACCOUNT, SCRIPTS = "edr2-al9_short_serial", "ams", ("run_trials.py", "stats_review.py")  # never --qos (site rule)


def reviews(doc: dict) -> list[dict]:
    """[{arm, start}] in launch order; START is the review's place in its arm's own plan."""
    arms = doc["arms"]
    if any(x["script"] not in SCRIPTS for x in arms.values()):
        raise InputError("unknown runner script")
    at = {arm: {(e["case"], e["trial"]): k for k, e in enumerate(T.load_plan(x["plan"]))} for arm, x in arms.items()}
    if not doc.get("order"):
        if len(arms) != 1:
            raise InputError("several arms need an order")
        return [{"arm": arm, "start": k} for arm, m in at.items() for k in m.values()]
    order = load_json(doc["order"], "order")["order"]
    if sorted((e["arm"], e["case"], e["trial"]) for e in order) != sorted((arm, *k) for arm, m in at.items() for k in m):
        raise InputError("the order and the plans do not hold the same reviews")
    return [{"arm": e["arm"], "start": at[e["arm"]][e["case"], e["trial"]]} for e in order]


def state(x: dict, start: int) -> str:
    e = T.load_plan(x["plan"])[start]
    d = Path(x["outputs"]) / f"{e['case']}__trial{e['trial']}"
    if not (d / "record.json").exists():
        return "left"
    r = load_json(d / "record.json", "record")
    if {"infra_evidence", "interrupted"} & set(r):
        return "left" if not any(d.parent.glob(d.name + ".*")) else "failed"  # the first attempt is moved aside
    return "ok" if r.get("status") == "ok" else "failed"


def running(jobs: Path) -> list:
    """The earlier jobs of this launch that Slurm still holds."""
    ids = set(jobs.read_text(encoding="utf-8").split()) if jobs.exists() else set()
    if not ids:
        return []
    r = subprocess.run(["squeue", "-h", "-u", str(os.getuid()), "-o", "%F"], capture_output=True, text=True)
    if r.returncode:
        raise InputError("squeue gave no answer, so nobody knows whether reviews still run")
    return sorted(ids & set(r.stdout.split()))


def close_lost(doc: dict) -> int:
    """A folder without a record, with no job left, is of a job that died with its node: it becomes an interrupted attempt."""
    n = 0
    for e in reviews(doc):
        x = doc["arms"][e["arm"]]
        t = T.load_plan(x["plan"])[e["start"]]
        d = Path(x["outputs"]) / f"{t['case']}__trial{t['trial']}"
        if d.is_dir() and not (d / "record.json").exists():
            write_json(d / "record.json", {"run_id": d.name, "status": "interrupted", "interrupted": True, "problems": ["the job ended without a record"],
                                           "model_session_started": True, "budget_usd": float(x["args"][x["args"].index("--budget-usd") + 1]) if "--budget-usd" in x["args"] else 0.0})
            digest_tree(d)
            n += 1
    return n


def cmd_submit(a) -> int:
    doc = load_json(a.launch, "launch file")
    jobs = Path(a.launch).resolve().parent / "launch-jobs.txt"
    if not a.dry_run and (now := running(jobs)):
        raise InputError(f"jobs of this launch still run or wait: {', '.join(now)}")
    lost = close_lost(doc)
    todo = [i for i, e in enumerate(reviews(doc)) if state(doc["arms"][e["arm"]], e["start"]) == "left"]
    if not todo:
        return emit({"status": "ok", "submitted": 0, "lost_jobs": lost}, OK)
    fresh = not any(state(doc["arms"][e["arm"]], e["start"]) == "ok" for e in reviews(doc))  # one alone until one has succeeded
    d = Path(a.wr).resolve() / "slurm" / check_id(a.step, "step")
    d.mkdir(parents=True)
    (d / "logs").mkdir(mode=0o700)
    cli = os.path.realpath(shutil.which(a.claude_bin) or a.claude_bin)
    cmd = shlex.join([sys.executable, "-B", str(HERE / "launch_trials.py"), "task", "--launch", str(Path(a.launch).resolve()), "--claude-bin", cli, "--wr", str(Path(a.wr).resolve()), "--index"])
    s = d / "job.sh"
    s.write_text(f"""#!/bin/bash
#SBATCH --job-name=rp-{a.step}
#SBATCH --partition={PARTITION}
#SBATCH --account={ACCOUNT}
#SBATCH --time=02:15:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=12G
#SBATCH --export=NONE
#SBATCH --signal=B:TERM@120
#SBATCH --output={d}/logs/%a.log
export HOME={shlex.quote(str(Path.home()))} PATH={shlex.quote(os.path.dirname(sys.executable))}:/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1
cd {shlex.quote(str(HERE))} || exit 2
setsid {cmd} $SLURM_ARRAY_TASK_ID &
pid=$!; trap 'kill -TERM -- -$pid 2>/dev/null' TERM INT
wait $pid; rc=$?; while kill -0 $pid 2>/dev/null; do wait $pid; rc=$?; done
while kill -0 -- -$pid 2>/dev/null; do sleep 1; done
exit $rc
""", encoding="utf-8")
    groups = [todo[:1], todo[1:]] if fresh and len(todo) > 1 else [todo]
    ids = []
    for g in groups:
        c = ["sbatch", "--parsable", "--kill-on-invalid-dep=yes", f"--array={','.join(map(str, g))}%{a.concurrency}", *([f"--dependency=afterok:{ids[0]}"] if ids else []), str(s)]
        if a.dry_run:
            ids.append("0")
            continue
        r = subprocess.run(c, capture_output=True, text=True)
        if r.returncode:
            return emit({"status": "failed", "error": r.stderr.strip()[-300:], "jobs": ids}, FAIL)
        ids.append(r.stdout.strip().split(";")[0])
        with open(jobs, "a", encoding="utf-8") as f:
            f.write(ids[-1] + "\n")
    return emit({"status": "ok", "submitted": len(todo), "first_alone": len(groups) == 2, "lost_jobs": lost, "jobs": ids}, OK)


def cmd_task(a) -> int:
    doc = load_json(a.launch, "launch file")
    e = reviews(doc)[a.index]
    x = doc["arms"][e["arm"]]
    work = f"/var/tmp/rp-e0-{os.getuid()}-{os.environ.get('SLURM_JOB_ID', 'local')}"
    cmd = [sys.executable, "-B", str(HERE / x["script"]), "run", "--plan", x["plan"], "--outputs", x["outputs"], *map(str, x["args"]), "--start", str(e["start"]), "--count", "1",
           "--wr", a.wr, "--work-root", work, "--claude-bin", a.claude_bin, "--interp-prefix", python_prefix()]
    rc = subprocess.run(cmd).returncode
    shutil.rmtree(Path(work) / "snapshots", ignore_errors=True)
    return rc


def cmd_status(a) -> int:
    doc = load_json(a.launch, "launch file")
    n = Counter(f"{e['arm']}:{state(doc['arms'][e['arm']], e['start'])}" for e in reviews(doc))
    left = sum(v for k, v in n.items() if k.endswith(":left"))
    return emit({"status": "incomplete" if left else "ok", "reviews": dict(n)}, INCOMPLETE if left else OK)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["submit", "task", "status"])
    ap.add_argument("--launch", required=True)
    ap.add_argument("--step")
    ap.add_argument("--wr")
    ap.add_argument("--index", type=int)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--claude-bin", default="claude")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if (a.cmd == "submit" and not (a.step and a.wr)) or (a.cmd == "task" and (a.index is None or not a.wr)):
        raise InputError("submit needs --step and --wr, task needs --index and --wr")
    return {"submit": cmd_submit, "task": cmd_task, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
