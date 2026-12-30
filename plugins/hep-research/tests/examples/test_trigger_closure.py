"""The closure gate passes correct estimators and fails the registered faults."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from trigger_closure import clopper_pearson, closure_gate  # noqa: E402

TRUTH = np.r_[np.full(10, 0.99), np.full(10, 0.8)]
PROBES = 1000
SIGMA = np.sqrt(TRUTH * (1 - TRUTH) / PROBES)


def counts(seed: int, replicas: int = 200, efficiency=TRUTH) -> np.ndarray:
    return np.random.default_rng(seed).binomial(PROBES, efficiency, size=(replicas, len(TRUTH)))


def judged(k: np.ndarray, sigma=SIGMA) -> dict:
    return closure_gate(k / PROBES, TRUTH, sigma, *clopper_pearson(k, PROBES))


class ClosureGate(unittest.TestCase):
    def test_correct_estimators_pass(self):
        failed = sum(not judged(counts(seed))["passed"] for seed in range(300))
        self.assertLessEqual(failed, 4)          # 0.2 % expected: 5 or more of 300 has a probability of 4e-4

    def test_a_shift_of_the_registered_size_fails(self):
        shift = np.where(np.arange(20) < 10, 0.21, 0.0) * SIGMA
        results = [judged(counts(seed, efficiency=TRUTH - shift)) for seed in range(50)]
        self.assertGreaterEqual(sum(not r["clauses"]["bias"] for r in results), 48)

    def test_sigma_from_the_data_fails(self):
        failed = 0
        for replica in range(20):
            k = counts(100 + replica)
            rate = np.clip(k / PROBES, 0.5 / PROBES, 1 - 0.5 / PROBES)
            pulls = (k / PROBES - TRUTH) / np.sqrt(rate * (1 - rate) / PROBES)
            unit = np.ones(len(TRUTH))
            low, high = (np.zeros_like(pulls), np.ones_like(pulls))
            failed += not closure_gate(pulls, 0 * TRUTH, unit, low - 9, high + 9)["passed"]
        self.assertEqual(failed, 20)

    def test_short_intervals_fail(self):
        k = counts(5)
        rate = k / PROBES
        self.assertFalse(closure_gate(rate, TRUTH, SIGMA, rate - 0.8 * SIGMA, rate + 0.8 * SIGMA)["clauses"]["coverage"])

    def test_correlated_bins_need_the_ensemble(self):
        """All bins share one term: the limit for independent bins is 3.3 times too tight."""
        def draw(seed: int, replicas: int) -> np.ndarray:
            rng = np.random.default_rng(seed)
            return TRUTH + SIGMA * (np.sqrt(0.5) * rng.standard_normal((replicas, 20)) + np.sqrt(0.5) * rng.standard_normal((replicas, 1)))
        ensemble = draw(1, 4000)
        reference = {"ensemble": ensemble, "ensemble_low": ensemble - SIGMA, "ensemble_high": ensemble + SIGMA}
        alone = shared = 0
        for seed in range(100, 200):
            x = draw(seed, 200)
            alone += not closure_gate(x, TRUTH, SIGMA, x - SIGMA, x + SIGMA)["passed"]
            shared += not closure_gate(x, TRUTH, SIGMA, x - SIGMA, x + SIGMA, **reference)["passed"]
        self.assertLessEqual(shared, 3)
        self.assertGreaterEqual(alone, 30)

    def test_bad_input_is_refused(self):
        k = counts(1, replicas=3)
        low, high = clopper_pearson(k, PROBES)
        for sigma in (0 * SIGMA, SIGMA * np.nan):
            with self.assertRaises(ValueError):
                closure_gate(k / PROBES, TRUTH, sigma, low, high)
        with self.assertRaises(ValueError):
            closure_gate(k / PROBES, TRUTH, SIGMA, low, high, ensemble=low, ensemble_low=low, ensemble_high=high)


if __name__ == "__main__":
    unittest.main()
