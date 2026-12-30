#!/usr/bin/env python3
"""Row E3: verdicts of weak_supervision_tests.py on a good chain with independent runs: linear classifier trained out of fold (user_chain.py), cut per fold, in one process.
Any `failed` is a false alarm. The exponential is fitted here by Newton steps, because the fit of the tool takes most of the time; in every test the first runs are compared with it.
Usage: independent_study.py --seed 34000 --tests 250 --runs 500 --part K --parts N --out FILE (part K of N, counted from 0; each test has a seed of its own)."""
import argparse
import json
import math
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
from toy_samples import FEATURES, draw  # noqa: E402
from user_chain import linear  # noqa: E402

COMPARED = 3  # runs per test whose z is also computed by the tool


def exponential(counts, middle, half):
    """Shares of the bins for a density exp(-b m) fitted to the counts: Newton steps for b."""
    slope, total = 0.02, counts.sum()
    for _ in range(50):
        weight = np.exp(-slope * middle) * np.sinh(slope * half) / slope
        # derivatives of log(weight): of exp(-b m) and of sinh(b h) / b
        first = -middle + half / np.tanh(slope * half) - 1 / slope
        second = -(half / np.sinh(slope * half)) ** 2 + 1 / slope ** 2
        share = weight / weight.sum()
        mean = share @ first
        gradient = counts @ first - total * mean
        curvature = counts @ second - total * (share @ (second + first ** 2) - mean ** 2)
        step = gradient / curvature
        slope -= step
        if abs(step) < 1e-12:
            break
    return slope


def quick_z(mass, edges, region):
    """The z of the tool for a first-order exponential: signed root of the likelihood ratio with and without a yield in the bin of the signal region."""
    counts = np.histogram(mass, edges)[0].astype(float)
    middle, half = (edges[1:] + edges[:-1]) / 2 - edges[0], (edges[1:] - edges[:-1]) / 2
    side = np.arange(len(counts)) != region

    def shares(slope):
        return np.exp(-slope * middle) * np.sinh(slope * half) / slope
    every, outside = shares(exponential(counts, middle, half)), shares(exponential(counts[side], middle[side], half[side]))
    without = counts.sum() * every / every.sum()
    free = counts[side].sum() * outside / outside[side].sum()
    excess = counts[region] - free[region]
    free[region] = counts[region]
    ratio = 2 * float((counts * np.log(free / without)).sum() - free.sum() + without.sum())
    return math.copysign(math.sqrt(max(0.0, ratio)), excess)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("seed", "tests", "runs", "part", "parts"):
        parser.add_argument(f"--{name}", type=int, required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    outcomes, details, difference = Counter(), [], 0.0
    with tempfile.TemporaryDirectory() as folder:
        given = argparse.Namespace(case="valid", depth=3, fraction=0.05, runs=args.runs, events=10_000, amount=0.0)
        path = Path(folder) / "config.json"
        path.write_text(json.dumps(configuration(given, 1)))
        cfg = tool.read_config(path)
        chain, edges = tool.Chain(cfg, folder), np.asarray(cfg["edges"], float)
        for number in range(args.part, args.tests, args.parts):
            z = {"control": [], "reference": [], "null": []}
            for run in range(args.runs):
                table = draw("flat", (args.seed + number) * 1000 + run, 10_000)
                mass, x = table["mass"], np.column_stack([table[name] for name in FEATURES])
                rng = np.random.default_rng([args.seed, number, run])
                events = {"in_signal_region": tool.region_of(cfg, mass).astype(int), "event": np.arange(len(mass))}
                for series, used in (("control", None), ("reference", x[rng.permutation(len(x))]), ("null", x)):
                    score, fold = (rng.random(len(mass)), None) if used is None else linear({**events, **dict(zip(FEATURES, used.T))}, FEATURES, 0)
                    kept = mass[chain.cut(score, fold, rng)]
                    z[series].append(quick_z(kept, edges, cfg["region_bin"]))
                    if run < COMPARED:
                        difference = max(difference, abs(z[series][-1] - chain.local_z(kept)[0]))
            report = tool.judge(z, args.runs, cfg)
            outcomes[f"{report['verdict']}, {report['reason']}"] += 1
            details.append({"test": number, "reason": report["reason"], "tests": report["tests"]})
    result = {"seed": args.seed, "runs": args.runs, "largest_difference_from_the_fit_of_the_tool": difference, "outcomes": outcomes, "details": details}
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    print(dict(outcomes), difference)


if __name__ == "__main__":
    main()
