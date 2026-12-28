"""Is the standard error of the TreeSHAP subsample right? SYNTHETIC data, groups of 10 events with nearly equal features, weights of both signs.

Usage: importance_error.py PLUGIN_ROOT REPORT.json

Two fold models are trained once with |w|. Then 400 subsamples (seeds 1000 to 1399) are drawn, and each value is compared with the one of all
events: pull = (subsample - all) / error. Fixed in the card: the mean pull of every feature within 0.2 and its standard deviation from
0.85 to 1.15. The control uses the error without the factor for a finite sample; it must fail where half of the events are drawn.
"""
import json
import sys
from pathlib import Path

import numpy as np

DRAWS, FEATURES = 400, [f"f{j}" for j in range(6)]


def main():
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root / "skills/hep-ml/assets"))
    import bdt_backends
    cfg = {"task": "classification", "tree_method": "hist", "seed": 0, "n_threads": 2, "early_stopping_rounds": 0, "device": "cpu",
           "importance_events": "all", "features": FEATURES}
    report, good = {}, True
    for n, m in ((20_000, 1_000), (20_000, 10_000)):
        rng = np.random.default_rng(11)
        group = np.arange(n) // 10
        label = (rng.random(n // 10) < 0.5)[group].astype(float)
        x = (rng.normal(size=(n // 10, 6)))[group] + 0.05 * rng.normal(size=(n, 6)) + np.outer(label, [1.0, 0.7, 0.4, 0.2, 0.0, 0.0])
        x[:, 3] = np.where(rng.random(n) < 0.02, 40.0, x[:, 3])  # a rare value far away: a skewed distribution of |SHAP|
        weight = np.where(rng.random(n) < 0.2, -1.0, 1.0) * rng.uniform(0.2, 2.0, n)
        fold, backend, models = group % 2, bdt_backends.Xgb(cfg, FEATURES), []
        for k in range(2):
            matrices = backend.prepare(np, x, label, np.abs(weight), fold != k, np.zeros(n, dtype=bool))
            models.append(backend.fit(np, matrices, {"max_depth": 4, "learning_rate": 0.1, "n_estimators": 60}))
        whole = backend.importance(np, models, x, fold)["tree_shap_mean_abs"]
        pulls = []
        for draw in range(DRAWS):
            backend.cfg = {**cfg, "importance_events": m, "seed": 1000 + draw}
            part = backend.importance(np, models, x, fold)
            pulls.append([(part["tree_shap_mean_abs"][f] - whole[f]) / part["tree_shap_standard_error"][f] for f in FEATURES])
        pulls = np.array(pulls)
        mean, spread = pulls.mean(axis=0), pulls.std(axis=0, ddof=1)
        plain = spread * (1 - m / n) ** 0.5  # what the spread of the pull would be with s / sqrt(m) alone
        ok = bool((np.abs(mean) <= 0.2).all() and (spread >= 0.85).all() and (spread <= 1.15).all())
        good &= ok and (m < n / 2 or bool((plain < 0.85).any()))
        report[f"{m} of {n}"] = {"ok": ok, "features": {f: {"all": whole[f], "mean_pull": a, "spread_of_pull": b, "within_one_error": c, "control_spread": d}
                                                         for f, a, b, c, d in zip(FEATURES, mean.tolist(), spread.tolist(),
                                                                                  (np.abs(pulls) < 1).mean(axis=0).tolist(), plain.tolist())}}
    report = {"ok": good, "draws": DRAWS, **report}
    Path(sys.argv[2]).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return int(not good)


if __name__ == "__main__":
    sys.exit(main())
