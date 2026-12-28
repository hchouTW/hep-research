"""Is the standard error of the TreeSHAP subsample right? SYNTHETIC data, groups of 10 events with nearly equal features, weights of both signs.

Usage: importance_error.py PLUGIN_ROOT REPORT.json

Two fold models are trained once with |w|. Then 400 subsamples (seeds 1000 to 1399) are drawn, and each value is compared with the one of all
events: pull = (subsample - all) / error. Fixed in the card: the mean pull of every feature within 0.2 and its standard deviation from
0.85 to 1.15. A feature for which some draws give no error (fewer than 25 events carry the value) is tested by another
number, fixed before the first run with it: a value given with an error lies more than 1.96 errors off in at most 0.063 of the draws (the
bound derived in bdt_backends.mean_of_subsample) plus 4 standard deviations of that fraction. Flags set in few events of 300,000 are tested
so with 2000 draws of 20,000 events, taken from the |TreeSHAP| of all events. The last feature, few far values in one that varies
otherwise, shows what the tool says it does not notice; it has no gate. The control uses the error without the factor for a finite sample; it must fail where half of the events are drawn.
"""
import json
import sys
from pathlib import Path

import numpy as np

DRAWS, FEATURES = 400, [f"f{j}" for j in range(6)]


LIMIT = 0.063


def allowed(draws):
    return LIMIT + 4 * (LIMIT * (1 - LIMIT) / draws) ** 0.5


def rare_flags(bdt_backends, cfg):
    """expected number of drawn events with the flag -> how often an error is given, and how often the value is then wrong"""
    n, m, draws, expected = 300_000, 20_000, 2000, (2, 7, 15, 30, 60, 200)
    names = ["wide", *(f"flag {e}" for e in expected), "wide with 2 far values"]
    rng = np.random.default_rng(21)
    label = (rng.random(n) < 0.5).astype(float)
    flags = np.column_stack([np.where(rng.random(n) < e / m, 2 * label - 1, 0.0) for e in expected])
    far = np.where(rng.random(n) < 2 / m, 40 * (2 * label - 1), 0.1 * rng.normal(size=n))
    x, fold = np.column_stack([rng.normal(size=n) + 0.3 * label, flags, far]), np.arange(n) % 2
    backend = bdt_backends.Xgb({**cfg, "features": names}, names)
    sizes = np.empty((n, len(names)))
    for k in range(2):
        model = backend.fit(np, backend.prepare(np, x, label, np.ones(n), fold != k, np.zeros(n, dtype=bool)),
                            {"max_depth": 3, "learning_rate": 0.3, "n_estimators": 40, "min_child_weight": 0.1})
        matrix = backend.xgb.DMatrix(x[fold == k], feature_names=names)
        sizes[fold == k] = np.abs(model["booster"].predict(matrix, pred_contribs=True)[:, :-1])
    truth, stated, wrong, unguarded = sizes.mean(axis=0), np.zeros(len(names)), np.zeros(len(names)), np.zeros(len(names))
    for seed in range(draws):
        rows = bdt_backends.explained_rows(np, n, {"importance_events": m, "seed": seed})
        chosen = sizes[rows]
        part = backend.estimate(np, chosen, x[rows], n, set(names))
        given = np.array([part["tree_shap_standard_error"][f] is not None for f in names])
        mean, error, _ = bdt_backends.mean_of_subsample(np, chosen, n)
        off = np.abs(mean - truth) > 1.96 * error
        stated, wrong, unguarded = stated + given, wrong + (given & off), unguarded + off
    return {"draws": draws, "allowed": allowed(draws), "ok": bool((wrong[:-1] / draws <= allowed(draws)).all() and stated[0] == draws), "features": {
        f: {"error_given": a, "given_and_wrong": b, "wrong_without_the_limit": c}
        for f, a, b, c in zip(names, (stated / draws).tolist(), (wrong / draws).tolist(), (unguarded / draws).tolist())}}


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
            pulls.append([(part["tree_shap_mean_abs"][f] - whole[f]) / (part["tree_shap_standard_error"][f] or np.nan) for f in FEATURES])
        pulls = np.array(pulls)
        always, wrong = np.isfinite(pulls).all(axis=0), (np.abs(np.nan_to_num(pulls)) > 1.96).mean(axis=0)
        mean, spread = np.nanmean(pulls, axis=0), np.nanstd(pulls, axis=0, ddof=1)
        plain = spread * (1 - m / n) ** 0.5  # what the spread of the pull would be with s / sqrt(m) alone
        ok = bool(np.where(always, (np.abs(mean) <= 0.2) & (spread >= 0.85) & (spread <= 1.15), wrong <= allowed(DRAWS)).all() and always[0])
        good &= ok and (m < n / 2 or bool((plain < 0.85).any()))
        report[f"{m} of {n}"] = {"ok": ok, "features": {f: {"all": whole[f], "mean_pull": a, "spread_of_pull": b, "within_one_error": c, "control_spread": d,
                                                                 "error_always_given": e, "given_and_wrong": g}
                                                         for f, a, b, c, d, e, g in zip(FEATURES, mean.tolist(), spread.tolist(),
                                                                                  (np.abs(pulls) < 1).mean(axis=0).tolist(), plain.tolist(),
                                                                                        always.tolist(), wrong.tolist())}}
    rare = rare_flags(bdt_backends, cfg)
    report = {"ok": good and rare["ok"], "draws": DRAWS, **report, "rare flags": rare}
    Path(sys.argv[2]).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return int(not report["ok"])


if __name__ == "__main__":
    sys.exit(main())
