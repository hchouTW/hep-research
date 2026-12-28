"""Rate of `true` among all and among the decided comparisons of equal populations with 8 runs and strong run-to-run offsets.
Added after the round 3 study to answer review point R3-2; reported, no limit. SYNTHETIC. Usage: decided.py PART TOYS, in plugins/hep-research."""
import json, sys
import numpy as np
sys.path[:0] = [".", "skills/hep-ml/scripts"]
import domain_shift_report as dsr
part, toys = int(sys.argv[1]), int(sys.argv[2])
groups = np.repeat(np.arange(8), 100)
for features in (2, 10):
    rng, verdicts = np.random.default_rng([20261228, 3, features, part]), []
    for _ in range(toys):
        r, t = (rng.normal(size=(800, features)) + rng.normal(0, 2.0, (8, features))[groups] for _ in range(2))
        report = dsr.compare_samples(r, np.ones(800), groups, t, np.ones(800), groups + 1000, [f"x{i}" for i in range(features)],
                                     alpha=0.05, seed=int(rng.integers(2 ** 31)))
        verdicts.append(report["shift_detected"])
    print(json.dumps({"features": features, "part": part, "toys": toys, "true": verdicts.count(True), "false": verdicts.count(False),
                      "null": verdicts.count(None)}), flush=True)
