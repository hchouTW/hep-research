"""What do the uncertainties of the working points leave out when the scores come from trained models? SYNTHETIC, xgboost.

Usage: trained_models.py PLUGIN_ROOT OUT_DIR TASK TASKS [TOYS]     OUT_DIR/trained-<TASK>.json (one row per toy)
       trained_models.py --summary OUT_DIR

Each toy trains 3 fold models on a new sample through train_bdt.main and reads its working points. The truth comes from 60,000
independent events, each scored by the model of its own fold, as in an application. Two questions: does the reported efficiency
fit the efficiency of this cut with these models, and how large is the spread over repeated trainings?
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

SETTINGS = [{"separation": d, "events": n, "negative": f} for d in (0.0, 0.5, 1.5) for n, f in ((1500, 0.0), (6000, 0.0), (6000, 0.2))]
TARGETS = [0.5, 0.8]


def sample(rng, setting, n):
    label = np.arange(n) % 2
    x = rng.normal(size=(n, 4))
    x[:, :2] += label[:, None] * setting["separation"] / np.sqrt(2)
    return label, x, np.where(rng.random(n) < setting["negative"], -1.0, 1.0)


def one_toy(train_bdt, setting, seed):
    import xgboost
    rng = np.random.default_rng(seed)
    label, x, w = sample(rng, setting, setting["events"])
    with tempfile.TemporaryDirectory() as top:
        folder = Path(top)
        np.savez(folder / "events.npz", label=label, w=w, event=np.arange(len(w)), **{f"f{j}": x[:, j] for j in range(4)})
        (folder / "config.json").write_text(json.dumps({
            "features": [f"f{j}" for j in range(4)], "label": "label", "weight": "w", "event_number": "event", "folds": 3, "backend": "xgboost",
            "objective": "auc", "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [60]},
            "working_point_efficiencies": TARGETS}))
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(io.StringIO()):
            code = train_bdt.main(["--data", str(folder / "events.npz"), "--config", str(folder / "config.json"), "--negative-weights",
                                   "abs-train-signed-eval", "--out-dir", str(folder / "run")])
        if code:
            raise RuntimeError(text.getvalue())
        out = json.loads(text.getvalue())
        far, fx, fw = sample(rng, setting, 60000)
        fold, score = np.arange(len(far)) // 2 % 3, np.zeros(len(far))
        for k in range(3):
            model = xgboost.Booster(model_file=str(folder / "run" / f"model_fold{k}.json"))
            score[fold == k] = model.predict(xgboost.DMatrix(fx[fold == k], feature_names=[f"f{j}" for j in range(4)]))
    rows = []
    for p in out["working_points"]:
        passed = score >= p["score_cut"]
        rows.append({**setting, "seed": seed, "target": p["target_signal_efficiency"],
                     "true_signal": float(passed[far == 1].mean()), "true_background": float(passed[far == 0].mean()),
                     **{k: v for k, v in p.items() if k not in ("entries", "limitations", "computed_on")}})
    return rows


def summary(folder):
    rows = [r for f in sorted(folder.glob("trained-*.json")) for r in json.loads(f.read_text())]
    out = []
    for s in SETTINGS:
        for target in TARGETS:
            some = [r for r in rows if r["target"] == target and all(r[k] == v for k, v in s.items())]
            line = {**s, "target": target, "toys": len(some)}
            for name, value, true, sigma in (
                    ("signal_at_this_cut", "signal_efficiency", "true_signal", "signal_efficiency_uncertainty_fixed_cut"),
                    ("background_at_this_cut", "background_efficiency", "true_background", "background_efficiency_uncertainty_fixed_cut"),
                    ("background_repeated_training", "background_efficiency", None, "background_efficiency_uncertainty_chosen_cut")):
                has = [r for r in some if r[sigma] is not None]
                if len(has) < 50:
                    line[name] = {"quoted": len(has)}
                    continue
                v, size = (np.array([r[k] for r in has]) for k in (value, sigma))
                off = v - (np.array([r[true] for r in has]) if true else np.mean([r["true_background"] for r in has]))
                line[name] = {"quoted": len(has), "size_over_spread": float(size.mean() / off.std()), "coverage": float((abs(off) < size).mean()),
                              "bias_in_spreads": float(off.mean() / off.std())}
            out.append(line)
    (folder / "trained_summary.json").write_text(json.dumps(out, indent=1))
    for line in out:
        print(json.dumps(line))
    return 0


def main():
    if sys.argv[1] == "--summary":
        return summary(Path(sys.argv[2]))
    root, folder, task, tasks = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
    toys = int(sys.argv[5]) if len(sys.argv) > 5 else 400
    sys.path.insert(0, str(root / "skills/hep-ml/scripts"))
    import train_bdt
    rows = []
    for i, setting in enumerate(SETTINGS):
        for toy in range(toys):
            if (i * toys + toy) % tasks == task:
                rows += one_toy(train_bdt, setting, 5_000_000 + i * toys + toy)
    (folder / f"trained-{task}.json").write_text(json.dumps(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
