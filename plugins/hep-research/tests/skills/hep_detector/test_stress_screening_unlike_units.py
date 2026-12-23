"""stress_screening.py: false alarms of a unit compared with units of another size or noise, with the default spread.
Thresholds and seeds were registered before the code; full toy counts with HEP_SLOW_TESTS=1. All inputs are SYNTHETIC."""
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector import test_stress_screening as base


class UnlikeUnits(unittest.TestCase):
    spread = "channel"

    def test_false_alarms_of_unlike_units(self):
        def odd(units, seed, size, factor, others, spread):
            rng, found = np.random.default_rng(seed), 0
            for _ in range(units):
                doc = base.simulated(rng, 9, others, spread=spread)
                other = base.simulated(rng, 1, size, noise=lambda g, shape: factor * g.normal(size=shape))["units"][0]
                doc["units"].append({**other, "unit": "odd"})
                found += bool(base.screening.compare(doc, base.limits())[0]["units"][-1]["significant_change"])
            return found / units
        units, limit = (4000, 0.065) if base.SLOW else (400, 0.09)
        cases = [(1, 1, 128), (4, 1, 128), (8, 1, 128), (16, 1, 128), (32, 1, 128), (256, 1, 128), (32, 3, 32)]
        for k, (size, factor, others) in enumerate(cases):
            with self.subTest(size=size, factor=factor, spread=self.spread):
                self.assertLessEqual(odd(units, [20261412, k, len(self.spread)], size, factor, others, self.spread), limit)
        original = base.screening.common_repeatability
        with mock.patch.object(base.screening, "common_repeatability", lambda parts, k, spread: original([{**p, "size": 1} for p in parts], k, "pooled")):
            self.assertGreater(odd(200, [6], 8, 1, 128, self.spread), 0.2)


if __name__ == "__main__":
    unittest.main()
