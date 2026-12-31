#!/usr/bin/env python3
"""Row G: time and peak memory of one process for disjoint subsets of a large background file. Usage: largest_input.py --events N --events-per-run M --jobs J --out FILE"""
import argparse
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from toy_samples import FEATURES, draw

TOOL = Path(__file__).resolve().parents[6] / "skills" / "hep-ml" / "scripts" / "weak_supervision_tests.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("events", "events-per-run", "jobs"):
        parser.add_argument(f"--{name}", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        place = Path(folder)
        np.savez(place / "background.npz", **draw("flat", 41000, args.events))
        (place / "config.json").write_text(json.dumps({
            "features": FEATURES, "resonant_variable": "mass", "range": [100, 200], "signal_region": [140, 160], "background_function": {"family": "expo-poly", "order": 1},
            "background_sample": "simulation", "selected_fraction": 0.05, "events_per_run": args.events_per_run,
            "classifier": {"train_bdt": {"folds": 5, "backend": "xgboost", "objective": "auc", "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [50]}}}}))
        start = time.time()
        done = subprocess.run([sys.executable, "-B", str(TOOL), "--background", str(place / "background.npz"), "--config", str(place / "config.json"),
                               "--out-dir", str(place / "result"), "--jobs", str(args.jobs), "--status", "synthetic"], capture_output=True, text=True)
        seconds = time.time() - start
    report = json.loads(done.stdout)
    result = {"events": args.events, "columns": 6, "events_per_run": args.events_per_run, "jobs": args.jobs, "exit_code": done.returncode, "verdict": report.get("verdict"),
              "reason": report.get("reason"), "runs": report["series"]["null"]["runs"], "seconds": round(seconds),
              "peak_memory_of_one_process_gb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2 ** 20, 2)}
    args.out.write_text(json.dumps(result, indent=1) + "\n")
    print(result)


if __name__ == "__main__":
    main()
