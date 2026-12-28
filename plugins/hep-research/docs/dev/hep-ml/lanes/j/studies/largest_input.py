#!/usr/bin/env python3
"""Time and peak memory of sbi_diagnostics.py. Run: largest_input.py [SIMULATIONS DRAWS]   default 100000 1000"""
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

SCRIPT = Path(__file__).resolve().parents[6] / "skills" / "hep-ml" / "scripts" / "sbi_diagnostics.py"
simulations, draws = (int(v) for v in sys.argv[1:3]) if len(sys.argv) > 2 else (100_000, 1000)
rng = np.random.default_rng(20261228)
theta = rng.standard_normal(simulations)
x = theta + rng.standard_normal(simulations)
with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
    path = str(Path(folder) / "estimates.npz")
    np.savez(path, truth=theta, x=x, draws=x[:, None] / 2 + np.sqrt(0.5) * rng.standard_normal((simulations, draws)))
    started = time.time()
    done = subprocess.run([sys.executable, str(SCRIPT), "--estimates", path, "--kind", "posterior", "--draws-are", "independent", "--data-columns", "x"],
                          capture_output=True, text=True)
report = json.loads(done.stdout)
print(json.dumps({"simulations": simulations, "draws": draws, "exit": done.returncode, "verdict": report["verdict"], "seconds": round(time.time() - started, 1),
                  "peak_memory_gb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1e6, 2)}))
