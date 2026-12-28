"""Time and peak memory: keys and split check against the parent, and the new options on large inputs. SYNTHETIC data.

Usage: large_samples.py PARENT CHANGED REPORT.json     (one node, trees on its local disk, 2 threads)
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

STAGES = """
import json, sys, time, types
sys.path[:0] = [sys.argv[1] + "/skills/hep-ml/assets", sys.argv[1] + "/skills/hep-ml/scripts", sys.argv[1]]
import train_bdt, bdt_inputs, bdt_folds, bdt_weights, bdt_records
args = types.SimpleNamespace(data=sys.argv[2], config=sys.argv[3], out_dir=sys.argv[4], negative_weights="reject")
state = bdt_inputs.read_configuration(args, train_bdt.MODULES)
bdt_inputs.read_events(args, state); bdt_weights.apply_policy(args, state); bdt_records.open_output(args, state)
start = time.perf_counter(); bdt_folds.assign_folds(args, state); middle = time.perf_counter(); bdt_folds.check_folds(args, state)
print(json.dumps([middle - start, time.perf_counter() - middle]))
"""


def table_of(rows, groups=None, negative=0.0, seed=0):
    rng = np.random.default_rng(seed)
    label = rng.integers(0, 2, rows)
    table = {f"f{i}": rng.normal(0.1 * label, 1) for i in range(20)}
    table |= {"label": label, "event": np.arange(rows), "run": np.arange(rows) // 100, "id": np.arange(rows),
              "w": rng.uniform(0.5, 1.5, rows) * np.where(rng.random(rows) < negative, -1, 1)}
    if groups:
        table["period"] = rng.integers(0, groups, rows)
    return table


def config(folder, **more):
    path = folder / "bdt.json"
    path.write_text(json.dumps({"features": [f"f{i}" for i in range(20)], "label": "label", "weight": "w", "event_number": "event",
                                "folds": 2, "backend": "xgboost", "objective": "auc", "n_threads": 2, "hyperparameters": {
                                    "max_depth": [4], "learning_rate": [0.1], "n_estimators": [100]}, **more}))
    return path


def whole_run(root, folder, policy):
    """Exit status, wall time in s, peak memory in GB, and the output."""
    start = time.perf_counter()
    with open(folder / "stdout.json", "wb") as out:
        child = subprocess.Popen([sys.executable, "-B", str(root / "skills/hep-ml/scripts/train_bdt.py"), "--data", str(folder / "events.npz"),
                                  "--config", str(folder / "bdt.json"), "--negative-weights", policy, "--out-dir", str(folder / "out")], stdout=out)
        _, status, usage = os.wait4(child.pid, 0)
    result = json.loads((folder / "stdout.json").read_text())
    return {"exit": os.waitstatus_to_exitcode(status), "seconds": time.perf_counter() - start, "peak_gb": usage.ru_maxrss / 1024 ** 2,
            "status": result["status"], "reason": result.get("reason") or result.get("error"), "folds": result.get("folds")}, result


def main():
    parent, changed = (Path(a).resolve() for a in sys.argv[1:3])
    report = {"stages": {}}
    sys.path[:0] = [str(changed / "skills/hep-ml/assets")]
    import fold_rules
    with tempfile.TemporaryDirectory() as top:
        folder = Path(top)
        np.savez(folder / "events.npz", **table_of(200_000))
        for key in ("event", ["run", "event"]):
            config(folder, event_number=key)
            times = {"parent": [], "changed": []}
            for _ in range(3):
                for name, root in (("parent", parent), ("changed", changed)):
                    done = subprocess.run([sys.executable, "-B", "-c", STAGES, str(root), str(folder / "events.npz"), str(folder / "bdt.json"),
                                           str(folder / "out")], capture_output=True, text=True, check=True)
                    times[name].append(json.loads(done.stdout.strip().splitlines()[-1]))
            report["stages"][str(key)] = {name: dict(zip(("keys_and_folds", "manifest_and_check"), map(statistics.median, zip(*t))))
                                          for name, t in times.items()}
        table = table_of(1_000_000, groups=5000)
        np.savez(folder / "events.npz", **table)
        fold = [fold_rules.group_fold(str(g), "large", 5) for g in range(5000)]
        names, ids = [str(g) for g in table["period"].tolist()], [str(i) for i in range(1_000_000)]
        manifest = {f"fold{k}": [] for k in range(5)}
        for i, g in zip(ids, table["period"].tolist()):
            manifest[f"fold{fold[g]}"].append(i)
        manifest |= {"groups": dict(zip(ids, names)), "assignment": {
            "mode": "hash", "salt": "large", "seed": None, "folds": 5, "fractions": None, "group_columns": ["period"],
            "case_sensitive": False, "tool_version": "0.0.0"}}
        (folder / "manifest.json").write_text(json.dumps(manifest))
        config(folder, folds=5, id="id", fold_manifest=str(folder / "manifest.json"))
        report["million_events_5000_groups"] = whole_run(changed, folder, "reject")[0]
        config(folder, folds=5, id="id")
        report["million_events_parent_without_manifest"] = whole_run(parent, folder, "reject")[0]
        np.savez(folder / "events.npz", **table_of(100_000, negative=0.15))
        config(folder, resample_scale="std")
        run, result = whole_run(changed, folder, "resample")
        report["resampling_100000_events"] = {**run, "cells": (result.get("weights") or {}).get("resampling")}
        config(folder)
        report["same_events_abs"] = whole_run(changed, folder, "abs-train-signed-eval")[0]
    report["ok"] = all(report[k]["exit"] == 0 for k in report if isinstance(report[k], dict) and "exit" in report[k])
    Path(sys.argv[3]).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
