"""Time and memory of one report: 200,000 rows per sample, 10 features, 10 bins. Usage: largest_input.py OUT.json"""
import json
import resource
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / "skills/hep-ml/scripts"))
import generative_report as report  # noqa: E402

ROWS, FEATURES = 200_000, 10


def main():
    rng = np.random.default_rng(20261229)
    names = [f"feature_{k}" for k in range(FEATURES)]
    config = report.checked_config({"features": names, "conditions": [{"column": "energy", "edges": [float(k) for k in range(11)]}],
                                    "distortions": [{"kind": "shift", "feature": "feature_0", "strength": 0.1}]})
    pair = [{"X": rng.normal(size=(ROWS, FEATURES)), "conditions": {"energy": rng.uniform(0, 10, ROWS)}, "groups": None, "labels": None} for _ in range(2)]
    start = time.perf_counter()
    status, result = report.compare(config, *pair)
    summary = {"rows_per_sample": ROWS, "features": FEATURES, "bins": 10, "status": status, "verdict": result["verdict"], "seconds": round(time.perf_counter() - start, 1),
               "peak_memory_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 ** 2, 2)}
    Path(sys.argv[1]).write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
