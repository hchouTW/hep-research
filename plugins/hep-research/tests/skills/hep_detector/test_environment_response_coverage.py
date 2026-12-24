"""environment_response.py (K4): coverage of the intervals of the coefficient and of the lag, by toys with white and with first-order
autoregressive noise, with few readings of the variable, and without a dependence. Gates K4-COVERAGE, K4-FLAG, K4-SPARSE and K4-NO-DEPENDENCE; full size with HEP_SLOW_TESTS=1."""
import os
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector.test_environment_response import COEFFICIENT, LAG, READINGS, document, tool

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
WHITE, CORRELATED = {0.6827: (-0.055, 0.06), 0.95: (-0.025, 0.025)}, {0.6827: (-0.055, 0.09), 0.95: (-0.035, 0.04)}


class Coverage(unittest.TestCase):
    def coverage(self, seed, toys, model, points, level, correlation=0.0, drift=0.0, inflate=False):
        """fractions of experiments in which the intervals of the coefficient and of the lag contain the truth, and that are flagged"""
        rng, count = np.random.default_rng(seed), np.zeros(3)
        for _ in range(toys):
            found = tool.fit(document(rng, model, points, correlation, drift, confidence_level=level, inflate=inflate))[0]["intervals"]
            (low, high), (first, last) = found["coefficient"]["interval"], found["lag"]["interval"]
            count += low <= COEFFICIENT <= high, first <= LAG <= last, found["flagged"]
        return count / toys

    def test_both_intervals(self):
        cases = [(m, n, c, 0.02 if n == 100 else 0.0) for m in ("delay", "first-order") for n in (100, 400) for c in (0.0, 0.6)]
        for k, (model, points, correlation, drift) in enumerate(cases):
            if not SLOW and k not in (0, 5):
                continue
            for level in (0.6827, 0.95):
                low, high = (CORRELATED if correlation else WHITE)[level] if SLOW else {0.6827: (-0.12, 0.12), 0.95: (-0.06, 0.06)}[level]
                inside = self.coverage([20261613, k, int(level * 100)], 1500 if SLOW else 200, model, points, level, correlation, drift, inflate=correlation > 0)
                for name, value in zip(("coefficient", "lag"), inside):
                    with self.subTest(interval=name, model=model, points=points, correlation=correlation, level=level):
                        self.assertGreaterEqual(value, level + low)
                        self.assertLessEqual(value, level + high)

    def test_a_grid_that_is_not_refined_is_noticed(self):
        with mock.patch.object(tool, "ROUNDS", 0):
            self.assertLess(self.coverage([5], 100, "delay", 400, 0.6827)[1], 0.55)

    def test_correlated_noise_is_flagged(self):
        toys = 1000 if SLOW else 100
        for k, model in enumerate(("delay", "first-order")):
            with self.subTest(model=model):
                inside = self.coverage([20261614, k], toys, model, 100, 0.95, correlation=0.6)
                self.assertGreaterEqual(inside[2], 0.98)
                self.assertLess(inside[0], 0.88)  # without inflation the interval is too short
        self.assertLessEqual(self.coverage([20261614, 9], toys, "delay", 400, 0.95)[2], 0.06)

    def test_few_readings_are_never_silent(self):
        """a wrong interval of the coefficient without a flag, for readings every 2 to 8 h of a cycle of 24 h with and without a random walk"""
        cases = [(m, hours, walk) for m in ("delay", "first-order") for hours in (2, 3, 4, 6, 8) for walk in (False, True)]
        for k, (model, hours, walk) in enumerate(cases):
            if not SLOW and k not in (2, 7, 16):
                continue
            rng, toys, silent = np.random.default_rng([20261615, k]), 300 if SLOW else 40, 0
            for _ in range(toys):
                doc = document(rng, model, 100, confidence_level=0.95)
                if not walk:
                    cycle = 20 + 3 * np.sin(2 * np.pi * (READINGS / 24 + rng.uniform()))
                    followed = tool.lagged({"time": READINGS, "value": cycle}, np.array(doc["response"]["time"]), model, [LAG])[0]
                    doc["environment"]["value"], doc["response"]["value"] = cycle.tolist(), (100 + COEFFICIENT * (followed - 20) + rng.normal(0, 0.5, 100)).tolist()
                for key in ("time", "value"):
                    doc["environment"][key] = doc["environment"][key][::4 * hours]
                found = tool.fit(doc)[0]["intervals"]
                low, high = found["coefficient"]["interval"]
                silent += not low <= COEFFICIENT <= high and not found["flagged"]
            with self.subTest(model=model, hours=hours, walk=walk):
                self.assertLessEqual(silent / toys, 0.02)

    def test_no_dependence_gives_no_coefficient(self):
        """a variable with a new independent value every 1 or 4 h, and a response that does not follow it"""
        for k, (model, hours, wide) in enumerate((m, h, w) for m in ("delay", "first-order") for h in (1, 4) for w in (False, True)):
            if not SLOW and k not in (1, 6):
                continue
            rng, toys, found = np.random.default_rng([20261616, k]), 1000 if SLOW else 100, 0
            grid = np.arange(-20 if model == "delay" else 0, 20.5 if model == "delay" else 10.5, 0.5).tolist() if wide else None
            for _ in range(toys):
                doc = document(rng, model, 100)
                knots = READINGS[::4 * hours]
                doc["environment"]["value"] = (20 + np.interp(READINGS, knots, rng.normal(0, 2, len(knots)))).tolist()
                doc["response"]["value"] = rng.normal(100, 0.5, 100).tolist()
                try:
                    tool.fit({**doc, "lag": {"model": model, "grid": grid}} if wide else doc)
                    found += 1
                except tool.Refusal:
                    pass
            with self.subTest(model=model, hours=hours, wide=wide):
                self.assertLessEqual(found / toys, 0.025 if SLOW else 0.06)


if __name__ == "__main__":
    unittest.main()
