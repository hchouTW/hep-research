#!/usr/bin/env python3
"""Rates of the verdicts of compare_samples (card, C1 and C2): samples with a known difference, no fit.

verdict_rates.py run --root PLUGIN --task I --tasks N --toys T --out FILE     toys I, I+N, ... of every case, as counts
verdict_rates.py add FILE [FILE ...]                                          the sum, the limits and the outcome
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy.stats import norm

BASE_SEED = 1000
TRUTHS = ("none", "ks-at-tolerance", "correlation-at-tolerance", "ks-twice", "correlation-twice")


def cases():
    """The tolerance of every case is one that its effective rows can just resolve: far from it all verdicts are trivial."""
    found = []
    for rows, tolerances in ((500, (0.15, 0.25, 0.25)), (5000, (0.05, 0.08, 0.08)), (50_000, (0.02, 0.03, 0.03))):
        found += [dict(rows=rows, tolerance=t, weights=w, features=1, groups=0, grouped="none") for t, w in zip(tolerances, ("equal", "spread", "negative"))]
    found += [dict(rows=20_000, tolerance=t, weights=w, features=n, groups=0, grouped="none") for n in (3, 8) for t, w in ((0.04, "equal"), (0.06, "negative"))]
    found += [dict(rows=100 * groups, tolerance=tolerance, weights="equal", features=2, groups=groups, grouped=grouped)
              for groups, tolerance in ((12, 0.18), (20, 0.14), (100, 0.06)) for grouped in ("both", "target")]
    return found


def draw(case, truth, rng):
    """Two samples whose KS distance in the first feature, or correlation of the first two columns, is the wanted one."""
    size = {"none": 0, "ks-at-tolerance": 1, "correlation-at-tolerance": 1, "ks-twice": 2, "correlation-twice": 2}[truth] * case["tolerance"]
    spread = math.sqrt(1 + 0.3 ** 2) if case["groups"] else 1.0
    shift = 2 * spread * norm.ppf((1 + size) / 2) if truth.startswith("ks") else 0.0
    rho = 2 * math.sin(math.pi * size / 6) if truth.startswith("correlation") else 0.0
    samples = []
    for number, side in enumerate(("events", "target")):
        rows = case["rows"]
        x = rng.normal(size=(rows, case["features"] + 1))       # column 0 is the condition
        grouped = case["groups"] and case["grouped"] in ("both", side)
        codes = np.arange(rows) % case["groups"] if grouped else np.arange(rows)
        if number:
            x[:, 1] = rho * x[:, 0] + math.sqrt(1 - rho ** 2) * x[:, 1]
        if case["groups"]:                                     # the same population: offsets by group, or by row
            offsets = 0.3 * rng.normal(size=(case["groups"] if grouped else rows, case["features"]))
            x[:, 1:] += offsets[codes]
        x[:, 1] += shift * number
        w = {"equal": lambda: np.ones(rows), "spread": lambda: rng.lognormal(0, 1, rows),
             "negative": lambda: np.where(rng.random(rows) < 0.2, -1.0, 1.0)}[case["weights"]]()
        samples.append({"path": side, "C": x[:, :1], "Y": x[:, 1:], "w": w, "g": codes})
    return samples


def run(args):
    sys.path.insert(0, str(Path(args.root) / "skills" / "hep-ml" / "scripts"))
    import correct_inputs as tool
    counts = []
    for number, case in enumerate(cases()):
        names = [f"f{k}" for k in range(case["features"])]
        config = tool.check_config({"features": names, "conditioning": ["c"], "tolerances": {"ks": case["tolerance"], "correlation": case["tolerance"]},
                                    "validation": {"events": "a", "target": "b", "description": "c"}})[0]
        for position, truth in enumerate(TRUTHS):
            if case["groups"] and truth.startswith("correlation"):
                continue
            found = dict.fromkeys((tool.CLOSES, tool.OPEN, tool.UNDECIDED), 0)
            for toy in range(args.task, args.toys, args.tasks):
                rng = np.random.default_rng([BASE_SEED, number, position, toy])
                found[tool.compare_samples(*draw(case, truth, rng), config, 0.0, (toy,))["verdict"]] += 1
            counts.append({**case, "truth": truth, **found})
    Path(args.out).write_text(json.dumps(counts))


def add(args):
    parts = [json.loads(Path(p).read_text()) for p in args.files]
    failed = 0
    for rows in zip(*parts):
        total = {k: sum(r[k] for r in rows) for k in ("closes", "does-not-close", "inconclusive")}
        case, toys = rows[0], sum(total.values())
        limit = 0.05 + 3 * math.sqrt(0.05 * 0.95 / toys) if not case["groups"] else 0.12 if case["groups"] < 20 else 0.10
        wrong = {"does-not-close": case["truth"] in TRUTHS[:3], "closes": case["truth"] != "none"}
        bad = [k for k, applies in wrong.items() if applies and total[k] > limit * toys]
        failed += bool(bad)
        print(f"{case['rows']:6d} rows {case['groups']:3d} groups ({case['grouped']:6s}) {case['weights']:8s} {case['features']} features tol {case['tolerance']:.2f} "
              f"{case['truth']:25s} " + "  ".join(f"{k} {total[k] / toys:.3f}" for k in total) + (f"  ABOVE {limit:.3f}: {bad}" if bad else ""))
    print(f"{failed} case(s) above the limit")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    runs = commands.add_parser("run")
    runs.add_argument("--root", required=True)
    for name in ("task", "tasks", "toys"):
        runs.add_argument(f"--{name}", type=int, required=True)
    runs.add_argument("--out", required=True)
    commands.add_parser("add").add_argument("files", nargs="+")
    args = parser.parse_args()
    return run(args) if args.command == "run" else add(args)


if __name__ == "__main__":
    sys.exit(main())
