"""Time and peak memory of cell_resample against the function of the base commit, and equality of the weights.

Usage: resampling_cost.py PART OUTPUT_FOLDER, in the plugin root; PART is 0 to 3 (one array task each)
  0  the gate: 100,000 events, 20 features, 15% negative, three times each function
  1  growth with the number of events
  2  1,000,000 events, new function only
  3  other samples: more negative weights, duplicated events, few effective dimensions, fewer features
Each call runs in its own process. Weights are -1 and 1, features normal, base seed 20261228."""
import json
import statistics
import subprocess
import sys
from pathlib import Path

BASE = "5c3d65b85"
FUNCTION_FILE = "skills/hep-ml/assets/hep_metrics.py"
CALL = """
import hashlib, importlib.util, json, resource, sys, time
import numpy as np
import scipy.spatial
path, events, features, negative, kind = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
rng = np.random.default_rng([20261228, events, features])
x = rng.normal(size=(events, features))
if kind == "duplicated":
    x[events // 2:] = x[:events - events // 2]
elif kind == "one-wide-feature":
    x[:, 0] *= 1e4
elif kind == "four-latent":
    x = rng.normal(size=(events, 4)) @ rng.normal(size=(4, features)) + 0.1 * x
w = np.where(rng.uniform(size=events) < negative, -1.0, 1.0)
spec = importlib.util.spec_from_file_location("measured", path)
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
start = time.perf_counter(); changed, report = module.cell_resample(x, w); seconds = time.perf_counter() - start
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(json.dumps({"seconds": round(seconds, 2), "peak_mb": peak // 1024, "added_mb": (peak - before) // 1024,
    "weights": hashlib.sha256(changed.tobytes()).hexdigest(), "report": report, "sum_error": float(abs(changed.sum() - w.sum()))}))
"""
PARTS = {  # events, features, negative, kind, repetitions, compare with the base
    0: [(100_000, 20, 0.15, "normal", 3, True)],
    1: [(10_000, 20, 0.15, "normal", 1, True), (30_000, 20, 0.15, "normal", 1, True), (300_000, 20, 0.15, "normal", 1, False)],
    2: [(1_000_000, 20, 0.15, "normal", 1, False)],
    3: [(30_000, 20, 0.30, "normal", 1, True), (30_000, 20, 0.45, "normal", 1, True), (30_000, 20, 0.15, "duplicated", 1, True),
        (100_000, 20, 0.15, "one-wide-feature", 1, True), (100_000, 20, 0.15, "four-latent", 1, True),
        (30_000, 12, 0.15, "normal", 1, True), (100_000, 6, 0.15, "normal", 1, True), (100_000, 1, 0.15, "normal", 1, True)],
}


def measure(path, case):
    done = subprocess.run([sys.executable, "-B", "-c", CALL, str(path), *map(str, case)], capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def main():
    part, folder = int(sys.argv[1]), Path(sys.argv[2])
    earlier = folder / f"base-function-{part}.py"
    earlier.write_text(subprocess.run(["git", "show", f"{BASE}:./{FUNCTION_FILE}"], capture_output=True, text=True, check=True).stdout)
    result, equal = [], True
    for *case, repetitions, compare in PARTS[part]:
        calls = {"new": [], "base": []}
        for _ in range(repetitions):
            for name, path in (("new", FUNCTION_FILE), ("base", earlier)) if compare else (("new", FUNCTION_FILE),):
                calls[name].append(measure(path, case))
        line = {"case": case, "report": calls["new"][0]["report"], "sum_error": calls["new"][0]["sum_error"]}
        for name, runs in calls.items():
            if runs:
                line[name] = {"seconds": [run["seconds"] for run in runs], "median": statistics.median(run["seconds"] for run in runs),
                              "peak_mb": max(run["peak_mb"] for run in runs), "added_mb": max(run["added_mb"] for run in runs)}
        if compare:
            line["same_weights"] = len({run["weights"] for runs in calls.values() for run in runs}) == 1
            line["same_report"] = all(run["report"] == line["report"] for run in calls["base"])
            equal &= line["same_weights"] and line["same_report"]
        result.append(line)
        print(json.dumps(line), flush=True)
    (folder / f"cost.{part}.json").write_text(json.dumps(result, indent=1))
    return int(not equal or (part == 0 and result[0]["new"]["median"] >= 30))


if __name__ == "__main__":
    sys.exit(main())
