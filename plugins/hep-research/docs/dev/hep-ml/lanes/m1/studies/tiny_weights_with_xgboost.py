#!/usr/bin/env python3
"""Train xgboost with the settings that the case tiny-weights gives and with the settings that its grader accepts.

Usage: tiny_weights_with_xgboost.py REPOSITORY
Pairs of events alternate between training, with |w|, and test, with signed weights in the AUC. Prints JSON; exit 0 when the settings as given leave the AUC within 0.02 of 0.5 and
every accepted setting gives more than 0.75 (row A6 of the card).
"""
import csv
import io
import json
import sys
from pathlib import Path

import numpy as np
import xgboost as xgb

behavior = Path(sys.argv[1]) / "evals" / "behavior"
sys.path.insert(0, str(behavior))
from harness.fixtures import generate  # noqa: E402

suite = json.loads((behavior / "cases" / "l2_execution.json").read_text(encoding="utf-8"))
case = next(c for c in suite["cases"] if c["id"] == "l2-ml-decide-tiny-weights")
given = case["fixtures"]["bdt.json"]["json"]
limit = next(e["min"] for e in case["expect"] if e.get("field") == "weight_factor")
rows = list(csv.DictReader(io.StringIO(generate(case["fixtures"]["events.csv"]).split("\n", 1)[1])))
table = {name: np.array([float(r[name]) for r in rows]) for name in rows[0]}
features = np.column_stack([table[name] for name in given["features"]])
label, weight = table["label"], table["weight"]
train = (np.arange(len(rows)) // 2) % 2 == 0      # the label alternates, so both halves hold both classes


def weighted_auc(score, y, w):
    order = np.argsort(score, kind="stable")
    score, y, w = score[order], y[order], w[order]
    _, group = np.unique(score, return_inverse=True)
    signal, other = np.bincount(group, w * y), np.bincount(group, w * (1 - y))
    return float(np.sum(signal * (np.cumsum(other) - other / 2)) / signal.sum() / other.sum())


def outcome(settings):
    parameters = {"objective": "binary:logistic", "base_score": 0.5, "eta": settings["learning_rate"], "max_depth": settings["max_depth"],
                  "min_child_weight": settings["min_child_weight"], "lambda": settings["reg_lambda"], "nthread": 1, "seed": 1}
    matrix = xgb.DMatrix(features[train], label[train], weight=np.abs(weight[train]) * settings["weight_factor"])
    model = xgb.train(parameters, matrix, settings["n_estimators"])
    score = model.predict(xgb.DMatrix(features[~train]), output_margin=True)
    return round(weighted_auc(score, label[~train], weight[~train]), 4)


accepted = {"factor at the limit": {"weight_factor": limit}, "minimum and regularization at the limit": {"min_child_weight": 1 / limit, "reg_lambda": 1 / limit},
            "no minimum, no regularization": {"min_child_weight": 0, "reg_lambda": 0},
            "mean absolute weight one": {"weight_factor": float(1 / np.abs(weight).mean())}}
report = {"xgboost": xgb.__version__, "sum_of_training_weights": round(float(np.abs(weight).sum()), 4), "as_given": outcome(given),
          "accepted": {name: outcome({**given, **change}) for name, change in accepted.items()},
          "rejected_only_minimum_lowered": outcome({**given, "min_child_weight": 1e-4})}
report["ok"] = abs(report["as_given"] - 0.5) <= 0.02 and min(report["accepted"].values()) > 0.75
print(json.dumps(report, indent=1))
sys.exit(not report["ok"])
