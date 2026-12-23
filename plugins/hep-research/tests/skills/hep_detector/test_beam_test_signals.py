"""beam_test_checks.py, third part: signals of ions on a readout grid (ADC counts, pooled channels, one gain).
Oracles: own simulations with a known slope. Thresholds and seeds were registered before the code. The full counts run
with HEP_SLOW_TESTS=1. SYNTHETIC inputs."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
from tests.skills.hep_detector.test_beam_test_checks import SLOW, beam_checks, refused_and_covered  # noqa: E402


class IntegerSignals(unittest.TestCase):
    @staticmethod
    def doc(width, seed, slope=10.13):
        rng = np.random.default_rng(seed)
        return {"model": "linear", "resamples": 100, "groups": [
            {"Z": z, "signals": np.rint(rng.normal(slope * z ** 2, width, 1000)).astype(int).tolist()} for z in (1, 2, 4, 6, 8, 12)]}

    def test_adc_counts(self):
        runs, least = (100, 90) if SLOW else (20, 16)  # the registered count in the slow tier
        for width in (1, 3, 5):
            n = 0
            for i in range(runs):
                lo, hi = beam_checks.charge_scale(self.doc(width, [20261325, width, i]), seed=i)[0]["parameters"]["a"]["interval"]
                n += lo <= 10.13 <= hi
            self.assertGreaterEqual(n, least, width)
        self.assertTrue(any("coarse grid" in w for w in beam_checks.charge_scale(self.doc(3, 1), seed=1)[1]))
        with mock.patch.object(beam_checks, "dense", lambda x: True), self.assertRaises(beam_checks.InputError):
            beam_checks.charge_scale(self.doc(1, 1), seed=1)

    def test_grid(self):
        step, dense = beam_checks.grid_step, beam_checks.dense
        rng = np.random.default_rng(1)
        self.assertAlmostEqual(step(np.array([1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 5, 5.0])), 1, places=9)
        self.assertAlmostEqual(step(np.array([0.1 * 3, 0.3, 0.3, 0.4, 0.4, 0.4, 0.4, 0.3, 0.5, 0.5, 0.6])), 0.1, places=9)
        self.assertTrue(dense(np.full(9, 2.0)))
        self.assertTrue(dense(np.round(rng.normal(0, 1, 1000), 3)))  # a grid much finer than the error of the median
        self.assertEqual(step(np.array([0, 0, 0.3, 0.3, 1, 1, 1.3, 1.3, 2, 2, 2.3, 2.3])), 0)
        self.assertEqual(step(np.repeat([0, 0.1, 1, 1.1, 2, 2.1, 3, 3.1], 40)), 0)  # step 0.1 fits, but most of it is empty
        lumps = np.repeat(np.arange(10.0), 100) + rng.normal(0, 0.001, 1000)  # no value repeated
        self.assertFalse(dense(lumps))
        self.assertAlmostEqual(step(lumps), 1, places=3)
        counts = np.rint(rng.normal(40000, 5, 1000))
        for signals in ((0.0371 * counts).astype(np.float32).astype(float), np.round(0.0371 * counts, 3)):  # one gain, rounded
            self.assertAlmostEqual(step(signals), 0.0371, places=4)

    def test_error_inside_gaps(self):
        self.assertAlmostEqual(beam_checks.gap_error(np.repeat(np.arange(9.0), 5)), math.sqrt(1 / 12), places=12)
        self.assertAlmostEqual(beam_checks.gap_error(np.repeat([0, 1, 3, 4.0], 9)), 0.5, places=12)  # gaps 1 and 2: (1 + 8) / 3 / 12
        self.assertEqual(beam_checks.gap_error(np.random.default_rng(1).normal(size=500)), 0)
        x = np.repeat(np.arange(400.0), 3)
        with mock.patch.object(beam_checks, "gap_error", lambda x: 0.0):
            doc = {"model": "linear", "groups": [{"Z": z, "signals": (x * z * z).tolist()} for z in (1, 2, 3)]}
            bare = beam_checks.charge_scale(doc, seed=1)[0]["groups"][0]
        full = beam_checks.charge_scale(doc, seed=1)[0]["groups"][0]
        self.assertAlmostEqual(full["u_peak"] ** 2 - bare["u_peak"] ** 2, 1 / 12, places=9)
        self.assertGreater(bare["interval"][0], full["interval"][0])

    def test_far_tail_value(self):
        x = np.random.default_rng(3).normal(500, 5, 1000)
        x[:3] = 5e5
        self.assertTrue(beam_checks.dense(x))
        self.assertAlmostEqual(beam_checks.grid_step(np.rint(x)), 1, places=9)

    @staticmethod
    def pedestals(width, close, seed, declared=False):
        rng = np.random.default_rng(seed)
        doc = {"model": "linear", "resamples": 100, "groups": []}
        for z in (1, 2, 4, 6, 8, 12):
            pedestal = rng.uniform(0, 0.011 if close else 1, 4)[rng.integers(0, 4, 1000)]
            doc["groups"].append({"Z": z, "signals": (np.rint(rng.normal(10.13 * z ** 2, width, 1000) + pedestal) - pedestal).tolist()})
        return {**doc, "signal_step": 1.0} if declared else doc

    def test_several_pedestals(self):
        def count(width, close, declared, runs, seed=20261353):
            return refused_and_covered(self.pedestals(width, close, [seed, width, int(close), i], declared) for i in range(runs))
        runs, most, least = (100, 3, 88) if SLOW else (20, 1, 15)
        self.assertGreaterEqual(count(3, False, False, runs)[0], 90 if SLOW else 17)
        for width, close, declared in ((3, False, True), (3, True, True), (3, True, False), (8, False, True), (8, True, True),
                                       (8, True, False)):
            with self.subTest(width=width, close=close, declared=declared):
                refused, covered = count(width, close, declared, runs)
                self.assertLessEqual(refused, most)
                self.assertGreaterEqual(covered, least)
        with mock.patch.object(beam_checks, "dense", lambda x: True), mock.patch.object(beam_checks, "gap_error", lambda x: 0.0):
            # no smoothing, no refusal, nothing added for the gaps
            self.assertLess(count(3, True, False, 20, seed=7)[1], 15)

    @staticmethod
    def channels(number, width, gains, seed):
        """ADC counts of several channels, pedestals subtracted or divided by the gain, pooled"""
        rng = np.random.default_rng(seed)
        doc = {"model": "linear", "resamples": 100, "groups": []}
        for z in (1, 2, 4, 6, 8, 12):
            true, which = rng.normal(10.13 * z ** 2, width, 1000), rng.integers(0, number, 1000)
            if gains:
                gain = rng.normal(1, gains, number)[which]
                signals = np.rint(true * gain) / gain
            else:
                pedestal = rng.uniform(0, 1, number)[which]
                signals = np.rint(true + pedestal) - pedestal
            doc["groups"].append({"Z": z, "signals": signals.tolist()})
        return doc

    def test_pooled_channels_are_accepted(self):
        runs, most, least = (100, 3, 88) if SLOW else (20, 1, 15)
        for code, case in enumerate(((16, 5, 0), (64, 3, 0), (64, 8, 0), (128, 8, 0), (16, 8, 0.05), (128, 8, 0.15))):
            with self.subTest(case=case):
                refused, covered = refused_and_covered(self.channels(*case, [20261372, code, i]) for i in range(runs))
                self.assertLessEqual(refused, most)
                self.assertGreaterEqual(covered, least)

    def test_one_odd_value(self):
        for width, change in ((1, 0.001), (3, 0.001), (1, 0.3), (3, 0.3)):
            doc = self.doc(width, [20261334, 99, width])
            clean = [g["u_peak"] for g in beam_checks.charge_scale(doc, seed=1)[0]["groups"]]
            for g in doc["groups"]:
                g["signals"][0] += change
            odd = [g["u_peak"] for g in beam_checks.charge_scale(doc, seed=1)[0]["groups"]]
            for a, b in zip(clean, odd):
                self.assertTrue(1 / 1.5 < b / a < 1.5, (width, a, b))

    def test_integers_in_small_samples(self):
        runs, most, least = (100, 3, 84) if SLOW else (30, 2, 22)
        for width, n in ((2, 50), (20, 50), (30, 100), (100, 100), (3, 150), (1000, 300)):
            with self.subTest(width=width, events=n):
                covered = refused = 0
                for i in range(runs):
                    rng = np.random.default_rng([20261358, width, n, i])
                    doc = {"model": "linear", "resamples": 100, "groups": [
                        {"Z": z, "signals": np.rint(rng.normal(10.13 * z ** 2, width, n)).astype(int).tolist()} for z in (1, 2, 4, 6, 8, 12)]}
                    try:
                        lo, hi = beam_checks.charge_scale(doc, seed=i)[0]["parameters"]["a"]["interval"]
                        covered += lo <= 10.13 <= hi
                    except beam_checks.Refused:
                        refused += 1
                self.assertLessEqual(refused, most)
                self.assertGreaterEqual(covered, least)

    def test_continuous_signals_are_accepted(self):
        rng = np.random.default_rng(20261357)
        for name in ("normal", "gumbel", "laplace", "exponential"):
            for n in (50, 150, 1000):
                with self.subTest(shape=name, events=n):
                    self.assertLessEqual(sum(not beam_checks.dense(getattr(rng, name)(size=n)) for _ in range(1000)), 2)

    def test_narrow_and_full_scale_signals(self):
        for width in (0.3, 0.5, 0.65):  # rounding shifts the median by up to 0.13, 0.06 and 0.04 with an error of 0.02 to 0.03
            with self.assertRaises(beam_checks.Refused):
                beam_checks.charge_scale(self.doc(width, 3), seed=1)
        tail = np.random.default_rng(5)
        doc = {"model": "linear", "resamples": 100, "groups": [
            {"Z": z, "signals": np.rint(10.13 * z ** 2 + tail.gumbel(size=8000)).tolist()} for z in (1, 2, 4)]}
        self.assertTrue(any("skewed peak" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        with self.assertRaises(beam_checks.Refused):  # a declared step in the wrong unit
            beam_checks.charge_scale({**self.doc(5, 3), "signal_step": 0.01}, seed=1)
        doc = self.doc(5, 4)
        self.assertFalse(any("full scale" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        doc["groups"][3]["signals"] = [min(v, 370) for v in doc["groups"][3]["signals"]]
        self.assertTrue(any("Z = 6" in w and "full scale" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        doc = {**self.doc(0.5, 3), "peak": "mean"}
        self.assertEqual(len(beam_checks.charge_scale(doc, seed=1)[0]["groups"]), 6)


if __name__ == "__main__":
    unittest.main()
