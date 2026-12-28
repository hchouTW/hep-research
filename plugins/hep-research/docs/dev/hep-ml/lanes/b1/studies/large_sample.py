"""Time and peak memory of the working points on a large sample. SYNTHETIC. Usage: large_sample.py PLUGIN_ROOT REPORT.json [ROWS]"""
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "skills/hep-ml/assets"))
import bdt_evaluation  # noqa: E402

rows = int(sys.argv[3]) if len(sys.argv) > 3 else 1_000_000
rng = np.random.default_rng(3)
label = rng.integers(0, 2, rows)
score, value = rng.normal(size=rows) + label, rng.uniform(0, 20, rows)
weight = np.where(rng.random(rows) < 0.2, -1.0, 1.0)
out = {"rows": rows, "bins": 20, "targets": 3, "memory_of_the_input_gb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6}
for name, keys in (("one row per event", [str(i) for i in range(rows)]), ("two rows per event", [str(i // 2) for i in range(rows)])):
    times = [time.perf_counter()]
    unit = bdt_evaluation.event_units(np, keys)
    times.append(time.perf_counter())
    bdt_evaluation.working_points(np, score, label, weight, [0.5, 0.7, 0.9], unit)
    times.append(time.perf_counter())
    bdt_evaluation.working_points_per_bin(np, score, label, weight, [0.5, 0.7, 0.9], value, list(range(21)), unit)
    times.append(time.perf_counter())
    out[name] = dict(zip(("event_units_s", "whole_sample_s", "bins_s"), np.diff(times).round(2).tolist()))
out["peak_memory_gb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
print(json.dumps(out))
