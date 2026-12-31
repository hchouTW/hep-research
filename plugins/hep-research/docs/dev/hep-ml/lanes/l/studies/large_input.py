"""Time and peak memory of compare_quantized_scores.py for one large input: two classes, 10 bins, a declared and a target threshold.
Usage: large_input.py PLUGIN_ROOT WORK_DIR EVENTS [PROFILE_FILE]"""
import cProfile
import csv
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

root, work, events = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), int(sys.argv[3])
work.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(1)
label = rng.integers(0, 2, events)
reference = 1 / (1 + np.exp(-rng.normal(np.where(label == 1, 1, -1), 1.2)))
quantized = np.clip(np.round((reference + rng.normal(0, 0.002, events)) * 256) / 256, 0, 1 - 1 / 256)
order = rng.permutation(events)
for name, header, columns in (("reference.csv", ("id", "score", "label", "weight", "energy"), (
        range(events), reference.tolist(), label.tolist(), rng.choice([1.0, 1.0, 1.0, -1.0], events).tolist(), rng.uniform(0, 100, events).tolist())),
        ("quantized.csv", ("id", "score"), (order.tolist(), quantized[order].tolist()))):
    with open(work / name, "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(zip(*columns))
(work / "tolerances.json").write_text(json.dumps({
    "label_column": "label", "weight_column": "weight", "bins": {"column": "energy", "edges": list(range(0, 101, 10))},
    "thresholds": [{"name": "declared", "cut": 0.9}, {"name": "rate", "class": "background", "efficiency": 0.05, "reach": "at-most"}],
    "number_format": {"total_bits": 8, "integer_bits": 0, "signed": False},
    "tolerances": [{"quantity": "efficiency_change", "class": "signal", "limit": 0.02}, {"quantity": "clipped_fraction", "limit": 0.01}]}))
call = [str(root / "skills/hep-ml/scripts/compare_quantized_scores.py"), "--reference", str(work / "reference.csv"), "--quantized",
        str(work / "quantized.csv"), "--tolerances", str(work / "tolerances.json")]
if len(sys.argv) > 4:
    sys.path.insert(0, str(Path(call[0]).parent))
    import compare_quantized_scores as comparison
    cProfile.run("comparison.main(call[1:])", sys.argv[4])
    sys.exit()
start = time.time()
res = subprocess.run([sys.executable, "-B", *call], capture_output=True, text=True, timeout=900)
print(json.dumps({"events": events, "exit_code": res.returncode, "verdict": json.loads(res.stdout).get("verdict"), "seconds": round(time.time() - start, 1),
                  "peak_memory_mb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024)}))
