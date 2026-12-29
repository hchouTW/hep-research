"""What split_test still finds between a part with few runs and one with more, at the level 0.01 of check_training_inputs.py. SYNTHETIC. Reported, no limit.
Run in plugins/hep-research: few_runs_study.py > few-runs-results.json.  found_before_the_repair in the results: the same toys with the script of 137d48d3c. 20 toys per case; 100 rows per run, 2 features, run offsets of 0.1."""
import json, sys
from pathlib import Path
import numpy as np

sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "skills/hep-ml/scripts")]
import domain_shift_report  # noqa: E402


def part(rng, runs, move, scale, first):
    code = np.repeat(np.arange(runs), 100)
    X = rng.normal(size=(len(code), 2)) + 0.1 * rng.normal(size=(runs, 2))[code]
    X[:, 0] = X[:, 0] * scale + move
    return X, np.ones(len(X)), code + first


rows = []
for few, many in ((10, 50), (20, 40), (20, 100), (30, 150), (40, 200), (10, 14), (20, 28)):
    for move, scale in ((0.3, 1), (1, 1), (3, 1), (0, 1.3), (0, 2)):
        found = 0
        for toy in range(20):
            rng = np.random.default_rng([5, few, many, toy])
            target = part(rng, few, move, scale, 0)
            found += bool(domain_shift_report.split_test(*part(rng, many, 0, 1, few), *target, alpha=0.01, seed=0)["rejects"])
        rows.append({"runs": [few, many], "move": move, "scale": scale, "found": found, "toys": 20})
print(json.dumps({"synthetic": True, "level": 0.01, "rows": rows}, indent=1))
