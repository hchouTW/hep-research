"""The answer of train_bdt.py against the commit of S2 (join JN-7): folds, selection, scores, models, metrics. SYNTHETIC data.

Usage: same_answer.py S2_TREE CHANGED_TREE REPORT.json [--jobs N] [--only TEXT]

Fields that a lane added are ignored; a field that S2 wrote must have the same value.
"""
import argparse
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "s2"))
import compare_outputs as base  # noqa: E402

ANSWER = re.compile(r"file (fold_manifest\.json|scores\.csv|model_fold\d+\.(json|ubj))")
FIELDS = ("hyperparameters", "metrics", "rounds_per_fold", "importance", "working_points", "overtraining", "model_hash", "mass_sculpting")


def missing_or_changed(of_s2, changed, where=""):
    """The places of of_s2 whose value changed does not have. A number may not change in any digit."""
    if isinstance(of_s2, dict) and isinstance(changed, dict):
        return [p for k, v in of_s2.items() for p in (missing_or_changed(v, changed[k], f"{where}.{k}") if k in changed else [f"{where}.{k} is absent"])]
    if isinstance(of_s2, list) and isinstance(changed, list) and len(of_s2) == len(changed):
        return [p for i, (a, b) in enumerate(zip(of_s2, changed)) for p in missing_or_changed(a, b, f"{where}[{i}]")]
    return [] if of_s2 == changed or (of_s2 != of_s2 and changed != changed) else [f"{where}: {of_s2!r} became {changed!r}"]


def large_cases():
    """30,000 events with everything that B1 and C2 can switch on; S2 does not know these keys and ignores them."""
    rng = np.random.default_rng(7)
    n = 30_000
    label = rng.integers(0, 2, n)
    table = {"f0": rng.normal(0.5 * label, 1), "f1": np.where(rng.random(n) < 0.1, -999.0, rng.normal(size=n)), "f2": rng.exponential(1.0, n),
             "label": label, "event": np.arange(n) + 2 ** 40, "energy": rng.uniform(0, 100, n), "mass": rng.gamma(4.0, 20.0, n),
             "w": np.where(rng.random(n) < 0.1, -0.5, 1.0) * rng.uniform(0.5, 1.5, n)}
    config = {"mass_column": "mass", "missing_values": {"f1": -999.0}, "working_point_efficiencies": [0.5, 0.9], "importance_events": "all",
              "working_point_bins": {"column": "energy", "edges": [0, 20, 60, 100]}, "training_sample_kind": "simulation",
              "hyperparameters": {"max_depth": [3, 5], "learning_rate": [0.2], "n_estimators": [20]}, "early_stopping_rounds": 5}
    return {f"30,000 events {backend} {policy}": {"policy": policy, "suffix": ".npz", "config": {**base.BASE_CONFIG, **config, "backend": backend},
                                                  "hidden": None, "before": None, "arguments": [], "columns": table}
            for backend in ("xgboost", "sklearn") for policy in ("abs-train-signed-eval", "drop")}


def judge(of_s2, changed):
    if of_s2["exit code"] != b"0":
        return ["S2 did not finish this run, the changed program did"] if changed["exit code"] == b"0" else []
    if changed["exit code"] != b"0":
        return [f"exit code {changed['exit code'].decode()}: {changed['stdout'][-300:].decode()}"]
    files = {k for k in {*of_s2, *changed} if ANSWER.fullmatch(k)}
    faults = [f"{k} differs" for k in sorted(files) if of_s2.get(k) != changed.get(k)]
    first, second = json.loads(of_s2["stdout"]), json.loads(changed["stdout"])
    return faults + [p for k in FIELDS if k in first for p in missing_or_changed(first[k], second.get(k), k) if "note" not in p]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("trees", nargs=2, type=lambda p: Path(p).resolve())
    ap.add_argument("report")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    cases = {k: v for k, v in {**base.all_cases(), **large_cases()}.items() if args.only in k}

    def one(item):
        name, case = item
        with tempfile.TemporaryDirectory() as top:
            folder = Path(top)
            table = case["columns"] if name.startswith("30,000") else {**base.events(), **case["columns"]}
            base.write_table(table, folder / f"events{case['suffix']}")
            (folder / "config.json").write_text(json.dumps(case["config"]))
            (folder / "before.json").write_text(json.dumps({**base.BASE_CONFIG, **(case["before"] or {})}))
            for module in case["hidden"] or []:
                (folder / "hidden").mkdir(exist_ok=True)
                (folder / "hidden" / f"{module}.py").write_text(base.HIDDEN)
            of_s2, changed = (base.one_state(tree, folder, case) for tree in args.trees)
        return name, {"exit_codes": [int(of_s2["exit code"]), int(changed["exit code"])], "faults": judge(of_s2, changed)}
    with ThreadPoolExecutor(args.jobs) as pool:
        runs = dict(pool.map(one, cases.items()))
    faulty = {k: v for k, v in runs.items() if v["faults"]}
    pairs = [tuple(v["exit_codes"]) for v in runs.values()]
    report = {"ok": bool(runs) and not faulty and (0, 0) in pairs, "cases": len(runs), "exit_codes": {str(p): pairs.count(p) for p in sorted(set(pairs))}, "faulty": faulty}
    Path(args.report).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return int(not report["ok"])


if __name__ == "__main__":
    sys.exit(main())
