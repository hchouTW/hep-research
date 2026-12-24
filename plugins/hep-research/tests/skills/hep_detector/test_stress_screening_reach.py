"""stress_screening.py: the stated size of a significant change, and units without others of similar size. Thresholds and
seeds were registered before the code; full toy counts with HEP_SLOW_TESTS=1. All inputs are SYNTHETIC."""
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector import test_stress_screening as base

SPREADS = ("pooled", "robust")


def document(units, spread="channel"):
    return {"units": [{"unit": f"U{u}", "before": [{"q0": v.tolist()} for v in x[:-1]], "after": {"q0": x[-1].tolist()}} for u, x in enumerate(units)],
            "spread": spread}


class Reach(unittest.TestCase):
    def named(self, seed, channels, runs, units):
        rng, found, at_reach = np.random.default_rng(seed), 0, base.screening.compare
        for _ in range(units // 10):
            x = 100 + rng.normal(size=(10, runs + 1, channels))
            stated = [r["smallest_significant_change"]["q0"] for r in at_reach(document(x), base.limits())[0]["units"]]
            x[:, -1, 0] += stated
            found += sum(any(c["channel"] == 0 for c in r["changed_channels"]) for r in at_reach(document(x), base.limits())[0]["units"])
        return found / units

    def test_stated_size(self):
        units, low, high = (4000, 0.45, 0.68) if base.SLOW else (400, 0.38, 0.75)
        for k, (channels, runs) in enumerate((m, r) for m in (2, 3, 4, 8, 128) for r in (5, 10)):
            with self.subTest(channels=channels, runs=runs):
                found = self.named([20261432, k], channels, runs, units)
                self.assertTrue(low <= found <= high, found)
        with mock.patch.object(base.screening, "reference_noise", lambda part: 1.0):
            self.assertLess(self.named([1], 2, 10, 400), 0.38)

    def test_repeatability_of_few_channels(self):
        """the mean of s^2 over many units is 1 for the noise of one run, also when the reference is made of the same few channels"""
        rng = np.random.default_rng(7)
        for channels in (2, 8):
            rows = base.screening.compare(document(100 + rng.normal(size=(1000, 6, channels))), base.limits())[0]["units"]
            self.assertAlmostEqual(np.mean([r["repeatability"]["q0"] ** 2 for r in rows]), 1, delta=0.1)


class NoOthers(unittest.TestCase):
    def test_no_input_fails(self):
        def run(seed, sizes, runs, spread):
            rng = np.random.default_rng(seed)
            return base.screening.compare(document([100 + rng.normal(size=(runs + 1, m)) for m in sizes], spread), base.limits())[0]["units"][0]
        for k, (sizes, runs, spread) in enumerate((s, r, p) for s in ((32,), (16, 128, 128, 128, 128)) for r in range(2, 16) for p in SPREADS):
            with self.subTest(sizes=sizes, runs=runs, spread=spread):
                for i in range(300 if base.SLOW else 40):
                    self.assertIn(run([20261433, k, i], sizes, runs, spread)["significant_change"], (True, False))


if __name__ == "__main__":
    unittest.main()
