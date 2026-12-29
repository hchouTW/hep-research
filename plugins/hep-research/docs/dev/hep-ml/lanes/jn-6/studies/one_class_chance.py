#!/usr/bin/env python3
"""How often chance alone gives the warning about a feature without values in one class (card row W2).

Run: python3 one_class_chance.py HEP_ML_FOLDER REPORT.json    A feature filled in k of 2,000 events, two equal classes, 2,000 toys for each k. SYNTHETIC."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "assets"))
import bdt_inputs  # noqa: E402

rng = np.random.default_rng(20261228)
y = (np.arange(2000) % 2).astype(float)
shares = {}
for k in range(1, 31):
    count = 0
    for first in range(0, 2000, 100):
        x = np.full((2000, 100), np.nan)
        for j in range(100):
            x[rng.choice(2000, k, replace=False), j] = 1.0
        count += len(bdt_inputs.missing_in_one_class(np, x, y, [str(j) for j in range(100)]))
    shares[k] = count / 2000
always = 0
for toy in range(200):
    x = np.full((2000, 1), np.nan)
    x[rng.choice(np.flatnonzero(y == toy % 2), 200, replace=False)] = 1.0
    always += len(bdt_inputs.missing_in_one_class(np, x, y, ["x"]))
report = {"share_of_toys_with_a_warning": shares, "largest": max(shares.values()), "real_one_class_features_named": [always, 200]}
report["ok"] = report["largest"] <= 0.01 and always == 200
Path(sys.argv[2]).write_text(json.dumps(report, indent=1))
print(json.dumps(report))
sys.exit(not report["ok"])
