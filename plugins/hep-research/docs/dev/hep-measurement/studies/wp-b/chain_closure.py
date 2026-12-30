#!/usr/bin/env python3
"""Study D of WP-B: closure of a synthetic correction chain (card docs/dev/hep-measurement/tasks/wp-b.md). The chain is
tests/skills/hep_measurement/synthetic_chain.py. Everything is SYNTHETIC.
Run: chain_closure.py [--toys N] [--seed S] [--out FILE]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "tests" / "skills" / "hep_measurement"))
from synthetic_chain import (EVENTS_CHECK, EVENTS_CORRECTIONS, INJECTED, LEVEL, LEVEL_CHI2, MISS, check_sample,  # noqa: E402
                             close, corrections, draw, expected, expected_significance, spectral_shift, threshold)


def study(toys: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    directed = (LEVEL - LEVEL_CHI2) / len(INJECTED)
    nominal = expected(EVENTS_CORRECTIONS, 2.7)
    significance = expected_significance(corrections(nominal), check_sample(np.random.default_rng(seed + 1)))
    defects = [name for name, (limit, _) in significance.items() if limit > threshold(directed, MISS, len(INJECTED))]
    needed = threshold(directed, MISS, max(1, len(defects)))
    systematic, second = spectral_shift(3.0), spectral_shift(2.85)
    single, rejected, accepted_second = None, dict.fromkeys(["nominal", *defects], 0), 0
    for number in range(toys):
        factors, check = corrections(draw(nominal, rng)), check_sample(rng)
        results = {"nominal": close(factors, check), **{d: close(factors, check, INJECTED[d]) for d in defects}}
        for name, result in results.items():
            rejected[name] += not result["closes"]
        if number == 0:
            single = {name: result["closes"] for name, result in results.items()}
        other = check_sample(rng, 2.85)
        size = systematic * other["truth"]
        accepted_second += close(factors, other, extra=np.outer(size, size))["p_chi2"] >= 0.01
    rates = {name: count / toys for name, count in rejected.items()}
    power = 1 - MISS / len(defects)
    slack = lambda p: 3 * math.sqrt(p * (1 - p) / toys)  # noqa: E731
    checks = {
        "at least 5 testable defects": len(defects) >= 5,
        "test sample large enough": all(significance[d][1] > needed for d in defects),
        "level": rates["nominal"] <= LEVEL + slack(LEVEL),
        "power": all(rates[d] >= power - slack(power) for d in defects),
        "single run": single["nominal"] and not any(single[d] for d in defects),
        "second truth below the systematic": bool((np.abs(second) <= np.abs(systematic)).all()),
        "second truth with fluctuations": accepted_second / toys >= 0.975,
        "thresholds 3.6 and 4.45": [round(threshold(0.05, 0.05, 1), 2), round(threshold(0.005, 0.05, 1), 2)] == [3.60, 4.45]}
    return {"label": "SYNTHETIC", "toys": toys, "seed": seed, "expected_significance": significance, "testable": defects,
            "threshold": needed, "rejection_rate": rates, "single_run_closes": single,
            "systematic": systematic.tolist(), "second_truth": second.tolist(),
            "second_truth_accepted": accepted_second / toys, "checks": checks, "passed": all(checks.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--toys", type=int, default=4000)
    parser.add_argument("--seed", type=int, default=20261226)
    parser.add_argument("--out", type=Path)
    options = parser.parse_args()
    text = json.dumps(study(options.toys, options.seed), indent=1)
    if options.out:
        options.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    sys.exit(0 if json.loads(text)["passed"] else 1)
