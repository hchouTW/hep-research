#!/usr/bin/env python3
"""Slurm wrappers (E0 item 4), following evals/reconstruction-holdout/run_holdout_slurm.py: partition
edr2-al9_short_serial, account ams, never --qos, --export=NONE, afterok chains, job-<k>.start.json / end.json.

  slurm.py plan --step STEP --jobs JOBS.json [--wr WR] [--chain]
      JOBS.json = {"jobs": [{"name", "cmd": [...], "cwd", "cpus"?, "mem"?, "time"?, "nodelist"?, "commit"?,
                             "sessions"?, "wall_s"?}, ...]}  (sessions x wall_s must fit the time limit; runner
      commands get an absolute --claude-bin and --interp-prefix resolved now, since --export=NONE empties PATH;
      jobs get SIGTERM 120 s before the limit so a running session is recorded as killed, never lost)
      writes WR/slurm/<STEP>/job-<k>.sh and slurm-manifest.json; submits nothing
  slurm.py submit [--dry-run] DIR     sbatch --parsable each job (with --chain: --dependency=afterok:<previous>)
  slurm.py status DIR                 start, end, exit and node of every job from the jobs' own records
Exit codes: 0 ok; 1 a job failed or sbatch failed; 2 bad input; 3 jobs still pending or running.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e0.common import (DEFAULT_WR, FAIL, INCOMPLETE, OK, InputError, emit, load_json, main_guard, now,  # noqa
                       python_prefix, write_json)

PARTITION, ACCOUNT = "edr2-al9_short_serial", "ams"  # never --qos (site rule)
SAFE = re.compile(r"^[A-Za-z0-9_./+:,=-]+$")


def job_script(k: int, d: Path, j: dict) -> str:
    q = shlex.quote
    for key in ("mem", "time"):
        if not SAFE.match(str(j[key])):
            raise InputError(f"job {k}: {key} has unsafe characters")
    if j.get("nodelist") and not SAFE.match(j["nodelist"]):
        raise InputError(f"job {k}: nodelist has unsafe characters")
    start, end = q(f"{d}/job-{k}.start.json"), q(f"{d}/job-{k}.end.json")
    commit = j.get("commit") or "unknown"
    node = f"#SBATCH --nodelist={j['nodelist']}\n" if j.get("nodelist") else ""
    cmd = " ".join(q(str(x)) for x in j["cmd"])
    fmt_start = '{"job": "%s", "host": "%s", "start": "%s", "commit": "%s"}\\n'
    fmt_end = '{"job": "%s", "host": "%s", "end": "%s", "commit": "%s", "exit": %s}\\n'
    return f"""#!/bin/bash
#SBATCH --job-name=pq-{k}-{j['name']}
#SBATCH --partition={PARTITION}
#SBATCH --account={ACCOUNT}
#SBATCH --cpus-per-task={int(j['cpus'])}
#SBATCH --mem={j['mem']}
#SBATCH --time={j['time']}
#SBATCH --output={d}/job-{k}.%j.log
#SBATCH --export=NONE
#SBATCH --signal=B:TERM@120
{node}# paper-quality E0 job {k} ({j['name']}), written by slurm.py
# B: sends the time-limit signal to this batch shell (a plain --signal reaches job steps only, and these jobs have
# none); the trap forwards TERM/INT to the runner's own process group, so the runners' SIGTERM handling applies
# (T2 dry run: without it a TERM never reached the runner). Cancel by hand with `scancel --batch --signal=TERM <id>`.
set -uo pipefail
cd {q(j['cwd'])} || exit 2
commit=$(git rev-parse HEAD 2>/dev/null || echo {q(commit)})
printf '{fmt_start}' "${{SLURM_JOB_ID:-none}}" "$(hostname)" "$(date -u +%FT%TZ)" "$commit" > {start}
setsid {cmd} &
pid=$!
trap 'kill -TERM -- -$pid 2>/dev/null' TERM INT
wait $pid; rc=$?
while kill -0 $pid 2>/dev/null; do wait $pid; rc=$?; done
# the runner may outlive its bash -c parent while it moves outputs: wait for the whole process group
while kill -0 -- -$pid 2>/dev/null; do sleep 1; done
printf '{fmt_end}' "${{SLURM_JOB_ID:-none}}" "$(hostname)" "$(date -u +%FT%TZ)" "$commit" "$rc" > {end}
exit $rc
"""


RUNNERS = ("run_answers.py", "run_trials.py", "ceiling_check.py", "author_mode.py")


def seconds(t: str) -> int:
    """Slurm time [D-]HH:MM:SS or MM:SS -> seconds."""
    days, _, rest = t.rpartition("-")
    parts = [int(x) for x in rest.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return int(days or 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def resolve_runner_cmd(cmd: list) -> list:
    """Under --export=NONE the job has a minimal PATH: give runner commands an absolute, resolved CLI binary and
    the interpreter prefix at plan time."""
    if not any(str(x).endswith(RUNNERS) for x in cmd):
        return cmd
    cmd = [str(x) for x in cmd]
    for flag in ("--claude-bin", "--codex-bin"):
        if flag in cmd:
            i = cmd.index(flag) + 1
            found = shutil.which(cmd[i])
            if not found:
                raise InputError(f"{flag} {cmd[i]} not found")
            cmd[i] = os.path.realpath(found)
    codex = "--engine" in cmd and cmd[cmd.index("--engine") + 1] == "codex"
    if "--claude-bin" not in cmd and not codex:
        found = shutil.which("claude")
        if not found:
            raise InputError("no claude CLI on PATH: pass --claude-bin in the job command")
        cmd += ["--claude-bin", os.path.realpath(found)]
    if "--interp-prefix" not in cmd:
        cmd += ["--interp-prefix", python_prefix()]
    return cmd


def cmd_plan(a) -> int:
    jobs = load_json(a.jobs, "jobs file").get("jobs")
    if not isinstance(jobs, list) or not jobs:
        raise InputError("jobs file needs a non-empty jobs list")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", a.step):
        raise InputError("step must be a simple name")
    d = Path(os.path.expanduser(a.wr)).resolve() / "slurm" / a.step
    if not SAFE.match(str(d)):
        raise InputError("the job folder path may hold only letters, digits and _ . / + : , = -")
    if (d / "slurm-manifest.json").exists():
        raise InputError("this step has a manifest already")
    d.mkdir(parents=True, exist_ok=True)
    entries = []
    for k, j in enumerate(jobs, 1):
        if not isinstance(j.get("cmd"), list) or not j["cmd"] or not j.get("cwd") or not j.get("name"):
            raise InputError(f"job {k} needs name, cmd (list) and cwd")
        if any("--qos" in str(x) for x in j["cmd"]):
            raise InputError("--qos is never used")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", j["name"]):
            raise InputError(f"job {k}: name must be a simple name")
        j = {"cpus": 4, "mem": "8G", "time": "02:00:00", **j}
        if j.get("sessions") and j.get("wall_s") and \
                int(j["sessions"]) * int(j["wall_s"]) + 600 > seconds(str(j["time"])):
            raise InputError(f"job {k}: sessions x wall_s (+10 min) exceeds the time limit {j['time']}")
        j["cmd"] = resolve_runner_cmd(j["cmd"])
        (d / f"job-{k}.sh").write_text(job_script(k, d, j), encoding="utf-8")
        entries.append({"k": k, "name": j["name"], "script": f"job-{k}.sh", "job_id": None, "submitted": None,
                        "nodelist": j.get("nodelist")})
    write_json(d / "slurm-manifest.json", {"schema": "e0-slurm/1", "created": now(), "chain": a.chain,
                                           "partition": PARTITION, "account": ACCOUNT, "submitted": False,
                                           "jobs": entries})
    return emit({"status": "ok", "jobs": len(entries), "dir": str(d)}, OK)


def cmd_submit(a) -> int:
    d = Path(a.dir).resolve()
    man = load_json(d / "slurm-manifest.json", "manifest")
    if man.get("submitted") and not a.dry_run:
        raise InputError("this step was submitted already")
    prev, cmds = None, []
    for job in man["jobs"]:
        cmd = ["sbatch", "--parsable"] + ([f"--dependency=afterok:{prev}"] if prev and man["chain"] else [])
        cmd.append(str(d / job["script"]))
        cmds.append(" ".join(cmd))
        if a.dry_run:
            prev = f"<job-{job['k']}>"
            continue
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            write_json(d / "slurm-manifest.json", {**man, "submitted": True})
            return emit({"status": "failed", "error": f"sbatch failed for {job['script']}"}, FAIL)
        prev = r.stdout.strip().split(";")[0]
        job.update(job_id=prev, submitted=now())
        man["submitted"] = True
        write_json(d / "slurm-manifest.json", man)
    return emit({"status": "ok", "dry_run": a.dry_run, "commands": cmds,
                 "job_ids": [j["job_id"] for j in man["jobs"]]}, OK)


def cmd_status(a) -> int:
    d = Path(a.dir).resolve()
    man = load_json(d / "slurm-manifest.json", "manifest")
    out, code = [], OK
    for job in man["jobs"]:
        s, e = d / f"job-{job['k']}.start.json", d / f"job-{job['k']}.end.json"
        rec = {"k": job["k"], "job_id": job.get("job_id")}
        if s.exists():
            sd = json.loads(s.read_text())
            rec.update(start=sd.get("start"), host=sd.get("host"), commit=sd.get("commit"))
        if e.exists():
            rec.update(end=json.loads(e.read_text()).get("end"), exit=json.loads(e.read_text()).get("exit"))
            if rec["exit"] != 0:
                code = FAIL
        elif code == OK:
            code = INCOMPLETE
        out.append(rec)
    return emit({"status": {OK: "ok", FAIL: "failed", INCOMPLETE: "incomplete"}[code], "jobs": out}, code)


@main_guard
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--step", required=True)
    p.add_argument("--jobs", required=True)
    p.add_argument("--wr", default=DEFAULT_WR)
    p.add_argument("--chain", action="store_true")
    s = sub.add_parser("submit")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("dir")
    t = sub.add_parser("status")
    t.add_argument("dir")
    a = ap.parse_args(argv)
    return {"plan": cmd_plan, "submit": cmd_submit, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
