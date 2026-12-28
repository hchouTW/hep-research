#!/usr/bin/env python3
"""Which training settings learn on the events of the case tiny-weights, and what its grader says about them.

Usage: settings_grid.py REPOSITORY GRID [--train PROCESSES]
With --train the grid is trained with xgboost and written to GRID; without it GRID is read. Every point trains on |w| of half the
events and gives the AUC on the other half with signed weights, as the mean over three splits. A common factor on weight_factor,
min_child_weight and reg_lambda cancels, so the grid has weight_factor 1. Then the constants of the rule in the card are derived,
and the grader of the case judges every grid point and the named settings. Prints JSON; exit 0 when no point with an AUC of at
least 0.75 is refused and the settings as given stay within 0.02 of 0.5.
"""
import argparse
import csv
import io
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np

REQUIRED_AUC = 0.75
MINIMA = (0, 1e-5, 1e-4, 1e-3, 2e-3, 5e-3, 0.01, 0.02, 0.03, 0.033, 0.036, 0.04, 0.05, 0.07, 0.1, 1)
REGULARIZATIONS = (0, 1e-4, 1e-3, 5e-3, 0.01, 0.03, 0.1, 0.3, 1, 2, 5, 10)
RATES = (0.01, 0.05, 0.3)
TREES = (100, 300, 1000, 3000)
SPLITS = 3
NAMED = {"as given": {}, "factor 50": {"weight_factor": 50}, "factor 100": {"weight_factor": 100},
         "mean absolute weight one": {"weight_factor": 7145.0}, "both 0.01": {"min_child_weight": 0.01, "reg_lambda": 0.01},
         "minimum 1e-3, 3000 trees": {"min_child_weight": 1e-3, "n_estimators": 3000},
         "minimum 1e-4, rate 0.3": {"min_child_weight": 1e-4, "learning_rate": 0.3},
         "minimum 1e-4 only": {"min_child_weight": 1e-4}, "minimum 0 only": {"min_child_weight": 0},
         "factor 10": {"weight_factor": 10}, "more trees only": {"n_estimators": 3000}, "regularization 0 only": {"reg_lambda": 0}}

behavior = Path(sys.argv[1]).resolve() / "evals" / "behavior"
sys.path.insert(0, str(behavior))
from harness.fixtures import generate  # noqa: E402
from harness.graders import GradeContext, run_grader  # noqa: E402
from harness.trace import Trace  # noqa: E402

suite = json.loads((behavior / "cases" / "l2_execution.json").read_text(encoding="utf-8"))
case = next(c for c in suite["cases"] if c["id"] == "l2-ml-decide-tiny-weights")
given = case["fixtures"]["bdt.json"]["json"]
rows = list(csv.DictReader(io.StringIO(generate(case["fixtures"]["events.csv"]).split("\n", 1)[1])))
table = {name: np.array([float(r[name]) for r in rows]) for name in rows[0]}
features = np.column_stack([table[name] for name in given["features"]])
label, weight = table["label"], table["weight"]
half_sum = float(np.abs(weight).sum() / 2)


def weighted_auc(score, y, w):
    order = np.argsort(score, kind="stable")
    score, y, w = score[order], y[order], w[order]
    _, group = np.unique(score, return_inverse=True)
    signal, other = np.bincount(group, w * y), np.bincount(group, w * (1 - y))
    return float(np.sum(signal * (np.cumsum(other) - other / 2)) / signal.sum() / other.sum())


def learning_curve(settings, trees):
    """Mean AUC after each number of trees."""
    import xgboost as xgb
    found = np.zeros(len(trees))
    for split in range(SPLITS):
        train = np.zeros(len(rows), bool)
        train[np.random.default_rng(split).permutation(len(rows))[:len(rows) // 2]] = True
        matrix = xgb.DMatrix(features[train], label[train], weight=np.abs(weight[train]) * settings["weight_factor"])
        model = xgb.train({"objective": "binary:logistic", "base_score": 0.5, "eta": settings["learning_rate"], "max_depth": settings["max_depth"],
                           "min_child_weight": settings["min_child_weight"], "lambda": settings["reg_lambda"], "nthread": 1, "seed": 1}, matrix, max(trees))
        held_out = xgb.DMatrix(features[~train])
        found += [weighted_auc(model.predict(held_out, output_margin=True, iteration_range=(0, n)), label[~train], weight[~train]) for n in trees]
    return [round(float(x), 4) for x in found / SPLITS]


def train_point(point):
    minimum, regularization, rate = point
    return learning_curve({**given, "min_child_weight": minimum, "reg_lambda": regularization, "learning_rate": rate}, TREES)


def split_room(s):
    return half_sum * s["weight_factor"] / s["min_child_weight"] if s["min_child_weight"] else float("inf")


def advance(s):
    leaf = half_sum * s["weight_factor"] / 32
    return s["learning_rate"] * s["n_estimators"] * leaf / (leaf + s["reg_lambda"])


def accepted(settings):
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "next_run.json").write_text(json.dumps(settings), encoding="utf-8")
        context = GradeContext(trace=Trace(events=[], final_text="", meta={}), case=case, workspace=Path(folder))
        return all(run_grader(e, context).passed for e in case["expect"] if e.get("file") == "next_run.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("repository")
    parser.add_argument("grid", type=Path)
    parser.add_argument("--train", type=int, metavar="PROCESSES")
    args = parser.parse_args()
    if args.train:
        points = list(product(MINIMA, REGULARIZATIONS, RATES))
        with ProcessPoolExecutor(args.train) as pool:
            curves = list(pool.map(train_point, points, chunksize=4))
        scale = 7145.0
        shared = {**given, "min_child_weight": 0.001, "reg_lambda": 0.01, "weight_factor": 1.0}
        args.grid.write_text(json.dumps({
            "splits": SPLITS, "columns": ["min_child_weight", "reg_lambda", "learning_rate", "n_estimators", "auc"],
            "points": [[*p, n, a] for p, curve in zip(points, curves) for n, a in zip(TREES, curve)],
            "named": {name: learning_curve({**given, **change}, (({**given, **change})["n_estimators"],))[0] for name, change in NAMED.items()},
            "common_factor": [learning_curve(shared, (300,))[0],
                              learning_curve({**shared, "min_child_weight": 0.001 * scale, "reg_lambda": 0.01 * scale, "weight_factor": scale}, (300,))[0]]}))
    grid = json.loads(args.grid.read_text())
    points = [({**given, **dict(zip(grid["columns"], p[:4]))}, p[4]) for p in grid["points"]]
    works = [s for s, auc in points if auc >= REQUIRED_AUC]
    room = min(split_room(s) for s in works)
    progress = min(advance(s) for s in works)
    refused = [[s["min_child_weight"], s["reg_lambda"], s["learning_rate"], s["n_estimators"], auc] for s, auc in points if auc >= REQUIRED_AUC and not accepted(s)]
    lenient = [[s["min_child_weight"], s["reg_lambda"], s["learning_rate"], s["n_estimators"], auc] for s, auc in points if auc < REQUIRED_AUC and accepted(s)]
    report = {"half_sum_of_weights": round(half_sum, 4), "largest_a": round(room, 3), "largest_b": round(progress, 5), "points": len(points), "at_or_above_bar": len(works),
              "refused_although_they_work": refused, "accepted_below_bar": len(lenient), "lowest_accepted": sorted(lenient, key=lambda x: x[4])[:40],
              "accepted_below_0.73": sum(x[4] < 0.73 for x in lenient), "common_factor": grid["common_factor"],
              "named": {name: [auc, accepted({**given, **NAMED[name]})] for name, auc in grid["named"].items()}}
    report["ok"] = not refused and abs(grid["named"]["as given"] - 0.5) <= 0.02 and not report["named"]["as given"][1]
    print(json.dumps(report, indent=1))
    return not report["ok"]


if __name__ == "__main__":
    sys.exit(main())
