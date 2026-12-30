#!/usr/bin/env python3
"""Rows V2b, V2c, S2 and R of card.md, from the z values in the runs.csv files of acceptance_study.py. Usage: one_cut_rows.py NEW_FOLDER FIRST_ROUND_FOLDER [--out FILE]; exit 1 when a row is not met."""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "skills" / "hep-ml" / "scripts"))
import weak_supervision_tests as tool  # noqa: E402

SERIES = ("control", "reference", "null")


def values(path):
    with path.with_suffix(".csv").open() as handle:
        table = list(csv.DictReader(handle))
    return {name: [float(r["z"]) if r["z"] else None for r in table if r["series"] == name] for name in SERIES}


def redrawn(z, cfg, size, seed, tests=1000):
    """Outcomes of tests whose runs are drawn with replacement; the three values of a run stay together."""
    rng, outcomes = np.random.default_rng([seed, size]), Counter()
    table = np.array([z[name] for name in SERIES], float)
    for _ in range(tests):
        drawn = table[:, rng.integers(0, table.shape[1], size)]
        report = tool.judge(dict(zip(SERIES, drawn.tolist())), size, cfg, one_cut=True)
        outcomes[f"{report['verdict']}, {report['reason']}"] += 1
    return dict(outcomes)


def share(outcomes, verdict):
    return sum(n for name, n in outcomes.items() if name.startswith(verdict)) / sum(outcomes.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("new", type=Path)
    parser.add_argument("first", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    paths = [args.new / f"pooled-{seed}.json" for seed in range(30201, 30207)]
    reports = [json.loads(p.read_text()) for p in paths]
    rows = [{"row": "V2b", "met": all(r["verdict"] == "inconclusive" for r in reports), "numbers": [
        [r["reason"], *(round(r["series"][name][key], 3) for name in ("reference", "null") for key in ("mean_z", "standard_error"))] for r in reports]}]
    pool = {name: sum((values(p)[name] for p in paths), []) for name in SERIES}
    outcomes = {size: redrawn(pool, reports[0]["configuration"], size, 30210) for size in (100, 200, 500)}
    rows.append({"row": "V2c", "met": all(share(o, "failed") <= 0.01 and share(o, "passed") <= 0.01 for o in outcomes.values()), "numbers": outcomes})
    path = args.new / "pooled-sculpting-30207.json"
    bump = json.loads(path.read_text())
    rows.append({"row": "S2", "met": (bump["verdict"], bump["reason"]) == ("failed", "sculpting"), "numbers": {
        "detail": bump["detail"], "reference": bump["series"]["reference"], "null": bump["series"]["null"], "power": bump["power"], "tests of 50 runs": redrawn(values(path), bump["configuration"], 50, 30210)}})
    first = sorted(args.first.rglob("*-3*.json"))
    changed = []
    for path in first:
        old = json.loads(path.read_text())
        judged_again = tool.judge(values(path), old["independent_runs"], old["configuration"], one_cut=old["case"] == "pooled")
        if (judged_again["verdict"], judged_again["reason"]) != (old["verdict"], old["reason"]):
            changed.append([path.stem, old["reason"], judged_again["reason"]])
    rows.append({"row": "R", "met": len(first) == 48 and not changed, "numbers": {"reports": len(first), "changed": changed}})
    text = json.dumps({"not_met": [r["row"] for r in rows if not r["met"]], "rows": rows}, indent=1)
    if args.out:
        args.out.write_text(text + "\n")
    print(text)
    return 1 if any(not r["met"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
