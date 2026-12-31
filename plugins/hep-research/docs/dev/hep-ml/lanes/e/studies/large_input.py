"""Time and peak memory for one large nominal sample with one weight variation and one re-scored variation. SYNTHETIC.
Usage: large_input.py EVENTS WORK_DIR (run in the plugin root); prints one JSON line."""
import csv
import hashlib
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

events, work = int(sys.argv[1]), Path(sys.argv[2])
work.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(1)
label = (rng.random(events) < 0.3).astype(int)
score = np.where(label == 1, rng.beta(4, 2, events), rng.beta(2, 4, events))
weight = rng.uniform(0.5, 1.5, events) * np.where(rng.random(events) < 0.1, -1, 1)
for name, values in (("nominal", score), ("scale_up", np.clip(score + rng.normal(0.01, 0.02, events), 0, 1))):
    path = work / f"{name}.csv"
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "fold", "score", "out_of_domain", "label", "weight", "weight_up"])
        writer.writerows(zip(range(events), [0] * events, values.tolist(), [0] * events, label.tolist(), weight.tolist(),
                             (weight * 1.1).tolist()))
    side = {"format": "hep-ml-scored-sample/1", "rows": events, "score_columns": ["score"], "calibrated_score_columns": [],
            "scores_sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest(), "sample_kind": "simulation",
            "kept_columns": ["label", "weight", "weight_up"], "model_hash": "sha256:" + "a1" * 32, "calibration": None,
            "fold_rule": {"rule": "single-model", "k": None, "method": None, "salt": None, "reason": None},
            "status_label": "synthetic"}
    Path(f"{path}.json").write_text(json.dumps(side))
config = {"score_column": "score", "score_edges": [i / 20 for i in range(21)], "label_column": "label", "weight_column": "weight",
          "samples": [{"name": "signal", "kind": "signal", "labels": ["1"]}, {"name": "background", "kind": "background", "labels": ["0"]}],
          "variations": [{"name": "scale", "kind": "rescored", "up": "scale_up.csv", "events": "same-events"},
                         {"name": "pileup", "kind": "weights", "up": "weight_up"}]}
(work / "config.json").write_text(json.dumps(config))
start = time.time()
res = subprocess.run([sys.executable, "-B", "skills/hep-ml/scripts/score_systematics.py", "--nominal", str(work / "nominal.csv"),
                      "--config", str(work / "config.json"), "--out-dir", str(work / "templates")], capture_output=True, text=True)
report = json.loads(res.stdout)
print(json.dumps({"events": events, "exit": res.returncode, "status": report["status"], "problems": report.get("problems"),
                  "seconds": round(time.time() - start, 1),
                  "peak_memory_mb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024)}))
