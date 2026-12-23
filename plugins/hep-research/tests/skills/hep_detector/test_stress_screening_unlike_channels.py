"""stress_screening.py: false alarms when channels differ in stability, have noise with long tails, or are rounded. Thresholds
and seeds were registered before the code; full toy counts with HEP_SLOW_TESTS=1. All inputs are SYNTHETIC."""
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector import test_stress_screening as base


class UnlikeChannels(unittest.TestCase):
    def test_false_alarms_of_unlike_channels(self):
        """channels that differ in stability, or noise with long tails"""
        def scaled(scales):
            return lambda rng, size: rng.normal(size=size) * scales(rng, size[-1])

        def some(fraction, factor):
            return scaled(lambda rng, m: np.where(rng.permutation(m) < fraction * m, factor, 1.0))

        def lognormal(width):
            return scaled(lambda rng, m: np.exp(width * rng.normal(size=m)))
        noises = {"log 0.3": lognormal(0.3), "log 0.5": lognormal(0.5), "20 % x 10": some(0.2, 10), "20 % x 3": some(0.2, 3), "5 % x 5": some(0.05, 5),
                  "t5": lambda rng, size: rng.standard_t(5, size), "t3": lambda rng, size: rng.standard_t(3, size)}
        units, limit = (4000, 0.065) if base.SLOW else (400, 0.09)
        cases = [(name, spread, 2) for name in noises for spread in base.screening.SPREADS] + [(n, "channel", r) for n in ("log 0.3", "20 % x 10") for r in (3, 5)]
        for k, (name, spread, runs) in enumerate(cases):
            with self.subTest(noise=name, spread=spread, runs=runs):
                rate = base.rate(units, [20261411, k], 128, 1, spread, runs=runs, noise=noises[name], flagged=spread == "channel")
                self.assertLessEqual(rate, limit)
        with mock.patch.object(base.screening, "NOISE_MODEL", 0.0):
            self.assertGreater(base.rate(400, [5], 128, 1, "pooled", noise=noises["20 % x 3"], flagged=False), 0.09)

    def test_false_alarms_of_rounded_values(self):
        def rounded(width, points=0.0):
            """working points spread over the steps, or all in the middle of a step"""
            return lambda rng, size: np.round(width * rng.normal(size=size) + rng.uniform(0, points, size[-1]))
        units, limit = (4000, 0.065) if base.SLOW else (400, 0.09)
        for k, (points, width, channels) in enumerate((x, w, m) for x in (50, 0) for w in (0.2, 0.3, 0.5, 1.0) for m in (1, 4, 128)):
            for spread in ("channel", "pooled"):
                for given in (None, 1.0):  # without a resolution the values must be recognized as rounded, and are not tested
                    with self.subTest(points=points, width=width, channels=channels, spread=spread, resolution=given):
                        rate = base.rate(units, [20261413, k, len(spread)], channels, 1, spread, noise=rounded(width, points), resolution=given)
                        self.assertLessEqual(rate, limit)
        with mock.patch.object(base.screening, "looks_rounded", lambda before, after: False):
            self.assertGreater(base.rate(200, [7], 128, 1, "pooled", noise=rounded(0.2)), 0.2)


if __name__ == "__main__":
    unittest.main()
