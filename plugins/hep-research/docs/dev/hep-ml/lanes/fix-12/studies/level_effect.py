"""Share of toys in which compare_model_runs.py finds a true difference as large as the detectable effect that it reports.

python3 level_effect.py PLUGIN_ROOT [TOYS]    paired seeds, normal differences of spread 1, one line of JSON per number of seeds and level
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(sys.argv[1]) / "skills/hep-ml/scripts"))
import compare_model_runs  # noqa: E402

toys = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
for seeds in (3, 5, 9, 10, 20, 30, 40):
    values = np.linspace(-1, 1, seeds)
    values = (values / values.std(ddof=1)).tolist()
    for level in (0.68, 0.8, 0.95, 0.99, 0.999):
        effect = compare_model_runs.compare([0.0] * seeds, values, level=level, resamples=100)["minimum_detectable_effect"]
        rng = np.random.default_rng([seeds, int(1000 * level)])
        seen = [compare_model_runs.compare([0.0] * seeds, rng.normal(effect, 1, seeds).tolist(), level=level, resamples=2000)["interval_excludes_zero"] for _ in range(toys)]
        print(json.dumps({"seeds": seeds, "level": level, "effect_in_standard_errors": round(effect * math.sqrt(seeds), 4), "found": round(float(np.mean(seen)), 4)}), flush=True)
