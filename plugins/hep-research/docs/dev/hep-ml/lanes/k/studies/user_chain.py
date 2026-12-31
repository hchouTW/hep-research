#!/usr/bin/env python3
"""A user's selection for weak_supervision_tests.py. Usage: user_chain.py KIND DEPTH EVENTS SCORES (both .npz)

KIND: folds    out-of-fold scores of train_bdt.py with the fold of every row
      pooled   the same scores without the fold: the tool can only make one cut on all of them
      linear   difference of the class means, out of fold, with the fold
      no-folds one model, trained on the events that it scores, beside a fold label that promises otherwise
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "skills" / "hep-ml" / "scripts"))


def out_of_fold(events, features, depth):
    import train_bdt
    with tempfile.TemporaryDirectory() as folder:
        place = Path(folder)
        np.savez(place / "events.npz", one=np.ones(len(events["row"])), **events)
        (place / "config.json").write_text(json.dumps({
            "features": features, "label": "in_signal_region", "weight": "one", "event_number": "event", "folds": 5, "backend": "xgboost", "objective": "auc",
            "hyperparameters": {"max_depth": [depth], "learning_rate": [0.1], "n_estimators": [50]}, "domain_events": 0, "importance_events": 1000}))
        train_bdt.run(argparse.Namespace(data=str(place / "events.npz"), config=str(place / "config.json"), negative_weights="reject", out_dir=str(place / "run"),
                                         label=None, status="synthetic"))
        table = np.genfromtxt(place / "run" / "scores.csv", delimiter=",", names=True)
    return table["score"][np.argsort(table["id"])], table["fold"][np.argsort(table["id"])].astype(int)


def in_sample(events, features, depth):
    import xgboost
    x = np.column_stack([events[f] for f in features])
    model = xgboost.XGBClassifier(max_depth=depth, learning_rate=0.1, n_estimators=50, n_jobs=1).fit(x, events["in_signal_region"])
    return model.predict_proba(x)[:, 1], events["event"] % 5


def linear(events, features, depth):
    x, near, fold = np.column_stack([events[f] for f in features]), events["in_signal_region"] == 1, events["event"] % 5
    score = np.empty(len(x))
    for k in range(5):
        train = fold != k
        score[fold == k] = x[fold == k] @ (x[train & near].mean(0) - x[train & ~near].mean(0))
    return score, fold


if __name__ == "__main__":
    kind, tree_depth, table_in, table_out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    with np.load(table_in) as stored:
        rows = {name: stored[name] for name in stored.files}
    names = [name for name in rows if name not in ("row", "event", "mass", "in_signal_region")]
    score, fold = {"no-folds": in_sample, "linear": linear}.get(kind, out_of_fold)(rows, names, tree_depth)
    np.savez(table_out, row=rows["row"], score=score, **({} if kind == "pooled" else {"fold": fold}))
