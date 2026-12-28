"""Time and peak memory of calibration.py on 1,000,000 rows. Usage: largest_input.py PLUGIN_ROOT FOLDER OUT.json"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

root, folder, report_file = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3])
ROWS, rows = 1_000_000, []
rng = np.random.default_rng(1)
for classes, method in ((4, "vector"), (4, "temperature"), (1, "platt")):
    files = []
    for part in range(2):
        u = rng.normal(0, 1.5, (ROWS, max(classes, 2)))
        p = np.exp(u) / np.exp(u).sum(axis=1, keepdims=True)
        y = np.minimum((rng.random((ROWS, 1)) > np.cumsum(p, axis=1)).sum(axis=1), p.shape[1] - 1)
        names = [f"score_c{k}" for k in range(classes)] if classes > 1 else ["score"]
        files.append(folder / f"{method}{part}.csv")
        np.savetxt(files[-1], np.column_stack([np.arange(ROWS) + part * ROWS, y, np.ones(ROWS), p if classes > 1 else p[:, 1]]), delimiter=",",
                   header=",".join(["id", "label", "weight", *names]), comments="", fmt=["%d", "%d", "%.1f", *["%.17g"] * len(names)])
    start = time.time()
    child = subprocess.Popen([sys.executable, "-B", str(root / "skills/hep-ml/assets/calibration.py"), "--fit", str(files[0]), "--eval",
                                str(files[1]), "--id-col", "id", "--method", method], stdout=open(folder / "answer.json", "w"))
    _, state, usage = os.wait4(child.pid, 0)
    answer = json.loads((folder / "answer.json").read_text())
    rows.append({"classes": max(classes, 2), "method": method, "rows": 2 * ROWS, "exit": os.waitstatus_to_exitcode(state),
                 "seconds": round(time.time() - start, 1), "peak_mb": usage.ru_maxrss // 1024, "outcome": answer["calibration"]["outcome"]})
    print(rows[-1], flush=True)
report_file.write_text(json.dumps(rows, indent=1))
sys.exit(any(r["exit"] for r in rows))
