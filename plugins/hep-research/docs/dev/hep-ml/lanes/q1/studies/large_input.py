"""Time and peak memory: 200,000 rows per sample, 5 features, 2 conditions, 5 replicas, applied to 1,000,000 rows.
Usage: large_input.py PLUGIN_ROOT WORK_DIR THREADS; prints one JSON object."""
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

root, work, threads = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), sys.argv[3]
work.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(3000)
names = [f"shape{k}" for k in range(5)]


def table(rows, as_target):
    energy, angle = rng.exponential(1, rows), rng.uniform(-1, 1, rows)
    mixed = rng.normal(size=(rows, 5)) @ np.linalg.cholesky(np.full((5, 5), 0.5 if as_target else 0.2) + np.eye(5) * (0.5 if as_target else 0.8)).T
    return {"energy": energy, "angle": angle, **{n: 0.2 * energy + (1.1 * mixed[:, k] + 0.1 if as_target else mixed[:, k]) for k, n in enumerate(names)}}


for name, rows, as_target in (("control_events", 200_000, False), ("control_target", 200_000, True), ("validation_events", 200_000, False),
                         ("validation_target", 200_000, True), ("signal", 1_000_000, False)):
    np.savez(work / f"{name}.npz", **table(rows, as_target))
(work / "config.json").write_text(json.dumps({
    "features": names, "conditioning": ["energy", "angle"], "tolerances": {"ks": 0.02, "correlation": 0.03}, "replicas": 5,
    "validation": {"events": "validation_events.npz", "target": "validation_target.npz", "description": "synthetic"}}))
begin = time.perf_counter()
res = subprocess.run([sys.executable, "-B", str(root / "skills/hep-ml/scripts/correct_inputs.py"), "--events", work / "control_events.npz", "--target",
                      work / "control_target.npz", "--config", work / "config.json", "--out-dir", work / "out", "--apply", work / "signal.npz",
                      "--threads", threads, "--status", "synthetic"], capture_output=True, text=True)
answer = json.loads(res.stdout)
print(json.dumps({"seconds": round(time.perf_counter() - begin, 1), "threads": int(threads), "exit": res.returncode, "verdict": answer.get("verdict"),
                  "peak_memory_mb": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024,
                  "largest": {s: [answer[s]["largest_ks"], answer[s]["largest_correlation_difference"]] for s in ("control", "validation")}}))
sys.exit(res.returncode)
