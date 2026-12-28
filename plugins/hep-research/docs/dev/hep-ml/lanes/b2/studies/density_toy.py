"""Which density does a BDT learn when the negative weights lie in one region? SYNTHETIC data.

Usage: density_toy.py PLUGIN_ROOT REPORT.json     (seeds 11 to 15, both backends; about two minutes)

The toy is cluster_toy of the test module: the true signed density ratio is known. Every score is that of a model that did not train on
the event, so the mean |score - truth| is taken on independent points. Limit, fixed in the card: resample smaller than
abs-train-signed-eval for every seed, and at most 0.7 times as large on average.
"""
import csv
import json
import sys
import tempfile
from pathlib import Path


def main():
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root))
    import numpy as np
    from tests.skills.hep_ml import test_bdt_folds_and_weights as lane
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        for seed in range(11, 16):
            table = lane.cluster_toy(seed)
            truth, strip = 2 * table["f1"] / (2 * table["f1"] + 1), table["f0"] > 0.7
            for backend in ("xgboost", "sklearn"):
                row = {"seed": seed, "backend": backend}
                for policy in ("resample", "abs-train-signed-eval", "drop"):
                    code, out, run = lane.train(folder, table, "run", policy, backend=backend, resample_scale={"f0": 0.3, "f1": 0.3},
                                                hyperparameters={"max_depth": [3], "learning_rate": [0.1], "n_estimators": [60]})
                    assert code == 0, out
                    with open(run / "scores.csv", encoding="utf-8") as handle:
                        score = np.array([float(line["score"]) for line in csv.DictReader(handle)])
                    error = np.abs(score - truth)
                    row[policy] = {"all": error.mean(), "strip": error[strip].mean(), "auc": out["metrics"]["test"]["auc_weighted"]}
                rows.append(row)
    ratios = [r["resample"]["all"] / r["abs-train-signed-eval"]["all"] for r in rows]
    report = {"ok": bool(max(ratios) < 1 and sum(ratios) / len(ratios) <= 0.7), "ratios": ratios, "rows": rows}
    Path(sys.argv[2]).write_text(json.dumps(report, indent=1, default=float))
    print(json.dumps(report, indent=1, default=float))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
