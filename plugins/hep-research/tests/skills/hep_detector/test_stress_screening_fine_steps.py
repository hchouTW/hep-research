"""stress_screening.py: values written with 3 decimals or as 32-bit floats are tested for significance, unless a coarser step
is hidden in them; quantities that were not tested are marked. Thresholds and seeds of the simulations were registered
before the code; full toy counts with HEP_SLOW_TESTS=1. All inputs are SYNTHETIC."""
import math
import unittest
from unittest import mock

import numpy as np

from tests.skills.hep_detector import test_stress_screening as base
from tests.skills.hep_detector.test_stress_screening_reach import document


def decimals(x):
    return np.round(x, 3)


def single(x):
    return x.astype(np.float32).astype(float)


def judged(rng, inputs, make):
    """fraction of inputs in which the quantity was tested, and of units with a significant change; make(rng) gives one unit"""
    tested = found = 0
    for _ in range(inputs):
        out = base.screening.compare(document([make(rng) for _ in range(10)]), base.limits())[0]
        tested += not out["not_tested_for_significance"]
        found += sum(bool(r["significant_change"]) for r in out["units"])
    return tested / inputs, found / inputs / 10


class FineSteps(unittest.TestCase):
    INPUTS = 200 if base.SLOW else 40

    def limit(self, channels):
        return 0.09 if not base.SLOW else 0.07 if channels == 128 else 0.065

    def fine(self, seed, write, channels, runs, inputs):
        return judged(np.random.default_rng(seed), inputs, lambda rng: write(100 + rng.normal(size=(runs + 1, channels))))

    def hidden(self, seed, width, channels, runs, inputs):
        def make(rng):
            gain = 5 * (1 + 0.05 * rng.normal(size=channels))
            return decimals(np.round(rng.uniform(20, 70, channels) + width * rng.normal(size=(runs + 1, channels))) * gain)
        return judged(np.random.default_rng(seed), inputs, make)

    def test_fine_values_are_tested(self):
        for k, case in enumerate(((decimals, 8, 5), (decimals, 32, 5), (decimals, 128, 5), (decimals, 128, 2), (single, 128, 2), (single, 128, 10))):
            with self.subTest(case=(case[0].__name__, *case[1:])):
                tested, found = self.fine([20261431, k], *case, self.INPUTS)
                self.assertGreaterEqual(tested, 0.99)
                self.assertLessEqual(found, self.limit(case[1]))
        with mock.patch.object(base.screening, "written_step", lambda values, tiny: 0.0):  # every coincidence counts as rounding
            self.assertLess(self.fine([1], decimals, 128, 5, 10)[0], 0.5)

    def test_steps_hidden_by_a_gain(self):
        for k, case in enumerate((w, m, runs) for w in (0.2, 0.5, 1.0) for m in (4, 128) for runs in (2, 5)):
            with self.subTest(case=case):
                self.assertLessEqual(self.hidden([20261431, 100 + k], *case, self.INPUTS)[1], self.limit(case[1]))
        with mock.patch.object(base.screening, "looks_rounded", lambda units: False):
            self.assertGreater(self.hidden([1], 0.2, 128, 5, 10)[1], 0.3)

    def test_written_step(self):
        rng = np.random.default_rng(5)
        x = 100 + rng.normal(size=(3, 40))
        text = np.array([float(str(v)) for v in x.astype(np.float32).ravel()])  # shortest text of a 32-bit float
        for name, values, step in (("full", x, 0.0), ("decimals", decimals(x), 1e-3), ("tens", np.round(100 * x, -1), 10.0), ("small", np.round(1e-9 * x, 11), 1e-11),
                                   ("32 bits", single(x), 2.0 ** -17), ("32 bits as text", text, 1e-5)):
            with self.subTest(name=name):
                found = base.screening.written_step(values, 8 * np.finfo(float).eps * np.abs(values).max())
                self.assertTrue(step / 1.4 <= found <= 1.4 * step, found)

    def test_coincidences_by_hand(self):
        """channels 0 and 1 change by the same amount from run 0 to run 1, channel 2 has two equal runs, channel 3 is constant"""
        before = np.array([[1.0, 4.0, 7.0, 9.0], [1.5, 4.5, 7.25, 9.0], [2.0, 5.25, 7.25, 9.0]])
        self.assertEqual(base.screening.coincidences(before, before[0]), 2)
        self.assertEqual(base.screening.expected_coincidences(math.pi * before, math.pi * before[0]), 0)
        for inputs, runs, channels in ((400, 5, 30), (4000, 10, 3)):  # the expected number: the mean over many inputs
            values = np.round(np.random.default_rng(6).normal(size=(inputs, runs + 1, channels)), 2)
            observed, expected = (np.mean([f(x[:-1], x[-1]) for x in values]) for f in (base.screening.coincidences, base.screening.expected_coincidences))
            self.assertAlmostEqual(observed / expected, 1, delta=0.1 if channels == 30 else 0.15)


class NotTested(unittest.TestCase):
    def test_marked_in_the_unit(self):
        rng = np.random.default_rng(8)
        x = 100 + rng.normal(size=(6, 2, 32))
        x[:, 0] = np.round(5 * x[:, 0])  # steps of a fifth of the spread
        x[-1, 0] += 250

        def row(shift=0.0, **more):
            runs = [{"q0": v[0].tolist(), "q1": (v[1] + (shift if k == 5 else 0)).tolist()} for k, v in enumerate(x)]
            return base.screening.compare({"units": [{"unit": "A", "before": runs[:-1], "after": runs[-1]}], **more}, base.limits(2))[0]["units"][0]
        nothing = row()
        self.assertEqual([nothing[k] for k in ("significant_change", "not_tested_for_significance", "noise_model")], [None, ["q0"], "not checked"])
        self.assertIs(row(shift=50)["significant_change"], True)
        self.assertEqual([row(resolution={"q0": 1})[k] for k in ("significant_change", "not_tested_for_significance", "noise_model")], [True, [], "not rejected"])


if __name__ == "__main__":
    unittest.main()
