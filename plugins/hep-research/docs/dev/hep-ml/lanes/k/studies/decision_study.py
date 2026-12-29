#!/usr/bin/env python3
"""Row V5: verdicts of weak_supervision_tests.py with the real fits, when all three series keep random events. Any `failed` is a false alarm.
Usage: decision_study.py --seed 32000 --tests 400 --runs 100 --part K --parts N --out FILE (part K of N, counted from 0; each test has a seed of its own)."""
import argparse
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[5] / "skills" / "hep-ml" / "scripts")]
import weak_supervision_tests as tool  # noqa: E402
from acceptance_study import configuration  # noqa: E402
from toy_samples import draw  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("seed", "tests", "runs", "part", "parts"):
        parser.add_argument(f"--{name}", type=int, required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    outcomes, details = Counter(), []
    with tempfile.TemporaryDirectory() as folder:
        given = argparse.Namespace(case="valid", depth=3, fraction=0.05, runs=args.runs, events=10_000, amount=0.0)
        path = Path(folder) / "config.json"
        path.write_text(json.dumps(configuration(given, 1)))
        cfg = tool.read_config(path)
        chain = tool.Chain(cfg, folder)
        for number in range(args.part, args.tests, args.parts):
            z = {"control": [], "reference": [], "null": []}
            for run in range(args.runs):
                mass = draw("flat", (args.seed + number) * 1000 + run, 10_000)["mass"]
                rng = np.random.default_rng([args.seed, number, run])
                for series in z:
                    try:
                        z[series].append(chain.local_z(mass[chain.cut(rng.random(len(mass)), None, rng)])[0])
                    except tool.NoResult:
                        z[series].append(None)
            report = tool.judge(z, args.runs, cfg)
            outcomes[f"{report['verdict']}, {report['reason']}"] += 1
            details.append({"test": number, "reason": report["reason"], "tests": report["tests"]})
    Path(args.out).write_text(json.dumps({"seed": args.seed, "runs": args.runs, "outcomes": outcomes, "details": details}, indent=1) + "\n")
    print(dict(outcomes))


if __name__ == "__main__":
    main()
