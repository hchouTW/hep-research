"""Time and peak memory of plan, run (2 trials) and confirm for a large table. Usage: largest_input.py PLUGIN_ROOT ROWS OUT.json"""
import json
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

root, rows, target = Path(sys.argv[1]).resolve(), int(sys.argv[2]), Path(sys.argv[3])
rng = np.random.default_rng(1)
report = {"rows": rows, "features": 10, "groups": rows // 4}
with tempfile.TemporaryDirectory() as name:
    folder = Path(name)
    for table, first in (("events", 0), ("unused", rows)):
        x = rng.normal(size=(rows, 10))
        np.savez(folder / f"{table}.npz", **{f"x{j}": x[:, j] for j in range(10)}, kind=(x[:, 0] + x[:, 1] * x[:, 2] + rng.normal(size=rows) > 0).astype(int),
                 weight=np.where(rng.random(rows) < 0.1, -1.0, 1.0), run=first + np.arange(rows) // 4)
    (folder / "config.json").write_text(json.dumps({
        "trainer": "train_bdt", "events": "events.npz", "features": [f"x{j}" for j in range(10)], "label": "kind", "weight": "weight", "group": "run",
        "folds": 2, "method": "grid", "ranges": {"max_depth": [2, 5]}, "fixed": {"n_estimators": 30}, "objective": "asimov",
        "reference": {"max_depth": 1}, "trainer_options": {"negative_weights": "abs-train-signed-eval"}, "confirm": {"replicas": 2}}))
    manifest = folder / "out" / "search.json"
    for step, more in (("plan", ["--config", folder / "config.json", "--out-dir", folder / "out"]), ("run", ["--manifest", manifest]),
                       ("confirm", ["--manifest", manifest, "--confirm-data", folder / "unused.npz"])):
        started = time.monotonic()
        done = subprocess.run([sys.executable, "-B", str(root / "skills/hep-ml/scripts/search_hyperparameters.py"), step, *map(str, more)],
                              capture_output=True, text=True)
        report[step] = {"exit": done.returncode, "seconds": round(time.monotonic() - started, 1),
                        "peak_memory_mb_so_far": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024, "status": json.loads(done.stdout)["status"]}
target.write_text(json.dumps(report, indent=1))
print(json.dumps(report))
