#!/usr/bin/env python3
"""One command of this folder as a Slurm job, with the sandbox options every model step uses.

  launch_step.py --step NAME --wr WR [--hours 2] -- SCRIPT.py ARGS...

Writes WR/slurm/NAME/job.sh, submits it, waits for its end and returns its exit code (1 when the submission fails). The model
steps of E-R2, E-S1 and E-S2 start through this file, so their options stand in one place. Exit code 2: bad input.
"""
from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from e0.common import InputError, check_id, main_guard, python_prefix  # noqa: E402

COMMON = ["--wall-s", "1800", "--credential", "token-file", "--network", "api-only"]


@main_guard
def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--" not in argv:
        raise InputError("the command follows --")
    i = argv.index("--")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--step", required=True)
    ap.add_argument("--wr", required=True)
    ap.add_argument("--hours", type=int, default=2)
    ap.add_argument("--claude-bin", default="claude")
    ap.add_argument("--dry-run", action="store_true")
    a, cmd = ap.parse_args(argv[:i]), argv[i + 1:]
    if not cmd or not (HERE / cmd[0]).is_file():
        raise InputError("no such script in this folder")
    wr = Path(a.wr).resolve()
    d = wr / "slurm" / check_id(a.step, "step")
    d.mkdir(parents=True)
    cli = os.path.realpath(shutil.which(a.claude_bin) or a.claude_bin)
    full = [sys.executable, "-B", *cmd, *COMMON, "--wr", str(wr), "--claude-bin", cli, "--interp-prefix", python_prefix()]
    (d / "job.sh").write_text(f"""#!/bin/bash
#SBATCH --job-name=rp-{a.step}
#SBATCH --partition=edr2-al9_short_serial
#SBATCH --account=ams
#SBATCH --time=0{a.hours}:00:00
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --export=NONE
#SBATCH --output={d}/job.log
export HOME={shlex.quote(str(Path.home()))} PATH={shlex.quote(os.path.dirname(sys.executable))}:/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1
cd {shlex.quote(str(HERE))} || exit 2
{shlex.join(full)} --work-root /var/tmp/rp-e0-$SLURM_JOB_ID
rc=$?; rm -rf /var/tmp/rp-e0-$SLURM_JOB_ID/snapshots; rmdir /var/tmp/rp-e0-$SLURM_JOB_ID 2>/dev/null; exit $rc
""", encoding="utf-8")
    if a.dry_run:
        return 0
    return subprocess.run(["sbatch", "--wait", "--parsable", str(d / "job.sh")], stdout=subprocess.DEVNULL).returncode


if __name__ == "__main__":
    sys.exit(main())
