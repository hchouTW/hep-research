"""stress_screening.py with the default spread: long tails with many runs, a unit less stable than the others, and units
in which many channels are unstable. Thresholds and seeds were registered before the code; full toy counts with
HEP_SLOW_TESTS=1. All inputs are SYNTHETIC."""
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector import test_stress_screening as base

UNITS, LIMIT = (4000, 0.065) if base.SLOW else (400, 0.09)


def first_unit(units, seed, channels, runs, factor=1, common=0.0, common_factor=1):
    """fraction of false alarms of unit 0 among nine normal ones: its channel 0 is less stable, or its common shift is larger"""
    rng, found = np.random.default_rng(seed), 0
    for _ in range(units):
        def edit(u, x):
            if u == 0:
                x[:, 0, 0] = 100 + factor * (x[:, 0, 0] - 100)
            x += common * (common_factor if u == 0 else 1) * rng.normal(size=(runs + 1, 1, 1))
        found += bool(base.screening.compare(base.simulated(rng, 10, channels, runs=runs, spread="channel", edit=edit), base.limits())[0]["units"][0]["significant_change"])
    return found / units


def partly_unstable(channels, unstable, factor):
    scale = np.where(np.arange(channels) < unstable, factor, 1.0)
    return lambda rng, size: rng.normal(size=size) * scale


class OwnRuns(unittest.TestCase):
    def test_long_tails(self):
        def rate(units, seed, freedom, runs):
            return base.rate(units, seed, 128, 1, "channel", runs=runs, noise=lambda rng, size: rng.standard_t(freedom, size), flagged=False)
        for k, (freedom, runs) in enumerate((f, r) for f in (5, 3) for r in (2, 3, 5, 10, 20)):
            if not base.SLOW and k % 2:
                continue
            with self.subTest(freedom=freedom, runs=runs):
                self.assertLessEqual(rate(UNITS, [20261422, k], freedom, runs), LIMIT)
        with mock.patch.object(base.screening, "NOISE_MODEL", 0.0):
            self.assertGreater(rate(100, [1], 3, 10), 0.3)

    def test_noise_model_is_kept_for_gaussian_noise(self):
        def rejected(seed, unstable, runs, inputs=1000 if base.SLOW else 500):
            rng, noise = np.random.default_rng(seed), partly_unstable(128, unstable, 10)
            return sum(base.screening.compare(base.simulated(rng, 1, 128, runs=runs, spread="channel", noise=noise), base.limits())[0]["units"][0]["noise_model"]
                       == "rejected" for _ in range(inputs)) / inputs
        for k, (unstable, runs) in enumerate((u, r) for u in (0, 26) for r in (5, 10)):
            with self.subTest(unstable=unstable, runs=runs):
                self.assertLessEqual(rejected([20261424, k], unstable, runs), 0.03)
        with mock.patch.object(base.screening, "NOISE_MODEL", 0.2):
            self.assertGreater(rejected([1], 0, 5, 300), 0.03)

    def test_false_alarms_of_an_unstable_unit(self):
        cases = [{"channels": 8, "factor": 10}, {"channels": 32, "factor": 30}, {"channels": 128, "factor": 50},
                 {"channels": 32, "common": 0.3, "common_factor": 2}, {"channels": 32, "common": 0.3, "common_factor": 5}]
        for k, (case, runs) in enumerate((c, r) for c in cases for r in (2, 5, 10)):
            if not base.SLOW and k % 4:
                continue
            with self.subTest(runs=runs, **case):
                self.assertLessEqual(first_unit(UNITS, [20261423, k], runs=runs, **case), LIMIT)
        original = base.screening.common_repeatability
        with mock.patch.object(base.screening, "common_repeatability", lambda parts, k, spread: original(parts, k, "pooled")):
            self.assertGreater(first_unit(200, [1], 32, 5, common=0.3, common_factor=5), 0.2)

    def test_false_alarms_with_many_unstable_channels(self):
        def rate(units, seed, case, runs):
            return base.rate(units, seed, case[0], 1, "channel", runs=runs, noise=partly_unstable(*case))
        for k, (case, runs) in enumerate((c, r) for c in ((3, 2, 100), (4, 2, 100), (8, 4, 30)) for r in (2, 5, 10)):
            with self.subTest(case=case, runs=runs):
                self.assertLessEqual(rate(UNITS, [20261423, 100 + k], case, runs), LIMIT)
        original = base.screening.separate
        with mock.patch.object(base.screening, "separate", lambda before, after, usable, spread: original(before, after, usable, "robust")):
            self.assertGreater(rate(1000, [1], (4, 2, 100), 2), 0.12)  # a median taken line by line


if __name__ == "__main__":
    unittest.main()
