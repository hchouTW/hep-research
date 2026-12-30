#!/usr/bin/env python3
"""Rows Q1 to Q3, E1, E2 and R2 of card.md. Usage: spread_rows.py --spread FOLDER --fits FOLDER --first FOLDER --second FOLDER [--out FILE]
(runs of counted-runs-3.txt, of decision_study.py, and the stored runs of counted-runs.txt and counted-runs-2.txt); exit 1 when a row is not met."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
from one_cut_rows import SERIES, share, tool, values  # noqa: E402

ADDED = {"spread_ratio": 1.6}  # not in the configuration of the stored runs


def redrawn(paths, cfg, size, seed, tests):
    table = np.concatenate([np.array([values(p)[name] for name in SERIES], float) for p in paths], axis=1)
    rng, outcomes = np.random.default_rng([seed, size]), Counter()
    for _ in range(tests):
        drawn = [[None if np.isnan(v) else v for v in row] for row in table[:, rng.integers(0, table.shape[1], size)].tolist()]
        report = tool.judge(dict(zip(SERIES, drawn)), size, {**cfg, **ADDED})
        outcomes[f"{report['verdict']}, {report['reason']}"] += 1
    return dict(outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("spread", "fits", "first", "second"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    paths = [args.spread / f"random-sign-{seed}.json" for seed in range(30301, 30306)]
    reports = [json.loads(p.read_text()) for p in paths]
    again = [tool.judge(values(p), 200, r["configuration"]) for p, r in zip(paths, reports)]
    rows = [{"row": "Q1", "met": not any(r["verdict"] == "passed" for r in [*reports, *again]) and sum(r["verdict"] == "failed" for r in reports) >= 4, "numbers": [
        [r["reason"], new_name["reason"], round(r["series"]["null"]["mean_z"], 3), round(r["tests"]["spread_ratio"], 3), r["tests"]["p_spread_above_reference"]] for r, new_name in zip(reports, again)]}]
    outcomes = redrawn(paths, reports[0]["configuration"], 100, 30310, 1000)
    rows.append({"row": "Q2", "met": share(outcomes, "passed") <= 0.35, "numbers": outcomes})
    good = json.loads((args.spread / "linear-30306.json").read_text())
    rows.append({"row": "Q3", "met": good["verdict"] == "passed", "numbers": {"reason": good["reason"], "tests": good["tests"]}})
    outcomes = sum((Counter(json.loads(p.read_text())["outcomes"]) for p in args.fits.glob("decision*.json")), Counter())
    rows.append({"row": "E1", "met": sum(outcomes.values()) == 400 and share(outcomes, "failed") <= 11 / 400, "numbers": dict(outcomes)})
    chains = [args.first / f"valid-{seed}.json" for seed in (30101, *range(31000, 31040))]
    cfg = json.loads(chains[0].read_text())["configuration"]
    drawn = {size: redrawn(chains, cfg, size, 33010, 2000) for size in (100, 200, 500)}
    rows.append({"row": "E2", "met": all(share(o, "failed") <= 34 / 2000 for o in drawn.values()), "numbers": drawn})
    changed, wrong = [], 0
    for path in sorted([*args.first.glob("*-3*.json"), *args.second.glob("*-3*.json")]):
        old = json.loads(path.read_text())
        report = tool.judge(values(path), old["independent_runs"], {**old["configuration"], **ADDED}, one_cut=old["case"].startswith("pooled"))
        if path.stem.startswith("valid-31"):
            wrong += report["verdict"] == "failed"
        if (report["verdict"], report["reason"]) != (old["verdict"], old["reason"]):
            changed.append([path.stem, old["reason"], report["reason"], report["tests"] and round(report["tests"]["spread_ratio"], 3)])
    rows.append({"row": "R2", "met": wrong <= 3 and all(name.startswith("valid-31") for name, *_ in changed), "numbers": {"V4 failed": wrong, "changed": changed}})
    text = json.dumps({"not_met": [r["row"] for r in rows if not r["met"]], "rows": rows}, indent=1)
    if args.out:
        args.out.write_text(text + "\n")
    print(text)
    return 1 if any(not r["met"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
