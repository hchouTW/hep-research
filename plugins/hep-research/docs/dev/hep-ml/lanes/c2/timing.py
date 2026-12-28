"""Time and peak memory of a training with 1,000,000 events and 20 features, two of them with gaps: parent against changed code.
SYNTHETIC data.

Usage: timing.py PARENT CHANGED REPORT.json [EVENTS] [REPETITIONS]    (both on the same local disk; alternating runs, medians)
"""
import importlib.util
import json
import statistics
import sys
import tempfile
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("timing_of_s2", Path(__file__).resolve().parents[1] / "s2/timing.py")
timing_of_s2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(timing_of_s2)


def main():
    roots = {"parent": Path(sys.argv[1]).resolve(), "changed": Path(sys.argv[2]).resolve()}
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 1_000_000
    repetitions = int(sys.argv[5]) if len(sys.argv) > 5 else 3
    rng, names, runs = np.random.default_rng(0), [f"f{i}" for i in range(20)], {name: [] for name in roots}
    label = rng.integers(0, 2, n)
    table = {name: rng.normal(0.1 * label, 1) for name in names}
    table["f3"][rng.random(n) < 0.1] = -999.0
    table["f7"][rng.random(n) < 0.05] = -999.0
    with tempfile.TemporaryDirectory() as top:
        folder = Path(top)
        np.savez(folder / "events.npz", label=label, w=rng.uniform(0.5, 1.5, n), event=np.arange(n), **table)
        (folder / "bdt.json").write_text(json.dumps({
            "features": names, "label": "label", "weight": "w", "event_number": "event", "folds": 2, "backend": "xgboost",
            "objective": "auc", "n_threads": 2, "missing_values": {"f3": -999.0, "f7": -999.0},
            "hyperparameters": {"max_depth": [4], "learning_rate": [0.1], "n_estimators": [100]}}))
        for number in range(repetitions):
            for name in (("parent", "changed") if number % 2 == 0 else ("changed", "parent")):
                runs[name].append(timing_of_s2.one_run(roots[name], folder))
        models = json.loads((folder / "out/run_summary.json").read_text()).get("domain_models")
    middle = {name: [statistics.median(v) for v in zip(*r)] for name, r in runs.items()}
    ratios = [c / p for p, c in zip(middle["parent"], middle["changed"])]
    report = {"events": n, "runs_wall_memory_processor": runs, "medians": middle, "ratio_time": ratios[0], "ratio_memory": ratios[1],
              "ratio_processor_time": ratios[2], "models_of_the_last_run": models, "ok": ratios[0] <= 1.10 and ratios[1] <= 1.05}
    Path(sys.argv[3]).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
