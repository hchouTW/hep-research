"""Time and peak memory of a normal training, parent against changed code. SYNTHETIC data.

Usage: timing.py PARENT CHANGED REPORT.json [EVENTS] [REPETITIONS]   (alternating runs on one node, medians, 2 threads)
Both trees must lie on the same local disk: the first run read only the changed code from the shared file system.
"""
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

import numpy as np


def one_run(root, folder):
    """Wall time in s, peak memory in MB of the largest process, and processor time in s with the split check."""
    arguments = [sys.executable, "-B", str(root / "skills/hep-ml/scripts/train_bdt.py"), "--data", str(folder / "events.npz"),
                 "--config", str(folder / "bdt.json"), "--negative-weights", "reject", "--out-dir", str(folder / "out")]
    start = time.perf_counter()
    child = os.fork()
    if child == 0:
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
        os.execv(sys.executable, arguments)
    _, status, usage = os.wait4(child, 0)
    if status:
        raise SystemExit(f"{root}: status {status}")
    return time.perf_counter() - start, usage.ru_maxrss / 1024, usage.ru_utime + usage.ru_stime


def main():
    roots = {"parent": Path(sys.argv[1]).resolve(), "changed": Path(sys.argv[2]).resolve()}
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 200_000
    repetitions = int(sys.argv[5]) if len(sys.argv) > 5 else 3
    rng, names = np.random.default_rng(0), [f"f{i}" for i in range(20)]
    label = rng.integers(0, 2, n)
    table = {name: rng.normal(0.1 * label, 1) for name in names}
    runs = {name: [] for name in roots}
    with tempfile.TemporaryDirectory() as top:
        folder = Path(top)
        np.savez(folder / "events.npz", label=label, w=rng.uniform(0.5, 1.5, n), event=np.arange(n), **table)
        (folder / "bdt.json").write_text(json.dumps({
            "features": names, "label": "label", "weight": "w", "event_number": "event", "folds": 2, "backend": "xgboost",
            "objective": "auc", "n_threads": 2, "hyperparameters": {"max_depth": [4], "learning_rate": [0.1], "n_estimators": [100]}}))
        one_run(roots["parent"], folder)  # fills the file caches
        for number in range(repetitions):
            for name in (("parent", "changed") if number % 2 == 0 else ("changed", "parent")):
                runs[name].append(one_run(roots[name], folder))
    middle = {name: [statistics.median(v) for v in zip(*r)] for name, r in runs.items()}
    ratios = [c / p for p, c in zip(middle["parent"], middle["changed"])]
    report = {"events": n, "runs_wall_memory_processor": runs, "medians": middle, "ratio_time": ratios[0], "ratio_memory": ratios[1],
              "ratio_processor_time": ratios[2], "ok": max(ratios) <= 1.03}
    Path(sys.argv[3]).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
