"""beam_test_checks.py, third part: digitized signals of ions (ADC counts of one channel, pooled channels, gains).
Oracles: own simulations with a known slope. Thresholds and seeds were registered before the code. The full counts run
with HEP_SLOW_TESTS=1. SYNTHETIC inputs."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
from tests.skills.hep_detector.test_beam_test_checks import SLOW, beam_checks, refused_and_covered  # noqa: E402

CHARGES = (1, 2, 4, 6, 8, 12)


def scale_input(groups, step=1.0):
    doc = {"model": "linear", "resamples": 100, "groups": [{"Z": z, "signals": np.asarray(x).tolist()} for z, x in zip(CHARGES, groups)]}
    return {**doc, "signal_step": step} if step else doc


def one_channel(width, seed, events=1000, step=1.0, decimals=0):
    rng = np.random.default_rng(seed)
    return scale_input([np.round(rng.normal(10.13 * z ** 2, width, events), decimals) for z in CHARGES], step)


def channels(number, width, seed, events=1000, step=1.0, pedestals="random", gains=0.0, share=None):
    """ADC counts of several channels, pedestals subtracted or divided by the gain, pooled. share: None (equal), 'one'
    (70 % in one channel) or the width of a Gaussian beam profile in channels, with 2 % spread evenly"""
    rng = np.random.default_rng(seed)
    pedestal, gain, part = rng.uniform(0, 1, number), np.ones(number), np.ones(number)
    pedestal = {"random": pedestal, "tenths": np.round(pedestal, 1), "halves": np.rint(2 * pedestal) / 2, "close": 0.011 * pedestal}[pedestals]
    if gains:
        pedestal, gain = np.zeros(number), rng.normal(1, gains, number)
    if share == "one":
        part[0] = 7 / 3 * (number - 1)
    elif share:
        part = np.exp(-0.5 * ((np.arange(number) - number / 2 - rng.uniform(-0.5, 0.5)) / share) ** 2)
        part = 0.98 * part / part.sum() + 0.02 / number
    groups = []
    for z in CHARGES:
        which = rng.choice(number, events, p=part / part.sum())
        counts = np.rint(rng.normal(10.13 * z ** 2, width, events) * gain[which] + pedestal[which])
        groups.append((counts - pedestal[which]) / gain[which])
    return scale_input(groups, step)


class DigitizedSignals(unittest.TestCase):
    def check(self, docs, most, least):
        refused, covered = refused_and_covered(docs)
        self.assertLessEqual(refused, most)
        self.assertGreaterEqual(covered, least)

    def test_adc_counts(self):
        runs, least = (100, 90) if SLOW else (20, 16)
        for width in (1, 3, 5):
            with self.subTest(width=width):
                self.check((one_channel(width, [20261393, width, i]) for i in range(runs)), 0, least)
        self.assertTrue(any("signal_step" in w for w in beam_checks.charge_scale(one_channel(3, 1), seed=1)[1]))

    def test_equal_channels(self):
        runs, most, least = (100, 3, 88) if SLOW else (20, 1, 15)
        for k, (number, width, gains) in enumerate(((16, 5, 0), (64, 3, 0), (64, 8, 0), (128, 8, 0), (16, 8, 0.05), (128, 8, 0.15))):
            with self.subTest(number=number, width=width, gains=gains):
                self.check((channels(number, width, [20261396, k, i], gains=gains) for i in range(runs)), most, least)

    def test_few_pedestals(self):
        runs, most, least = (100, 3, 88) if SLOW else (20, 1, 15)
        for width in (3, 8):
            for close in ("random", "close"):
                with self.subTest(width=width, pedestals=close):
                    self.check((channels(4, width, [20261395, width, len(close), i], pedestals=close) for i in range(runs)), most, least)
        with mock.patch.object(beam_checks, "coarse", lambda x: False):  # no smearing and no refusal
            self.assertLess(refused_and_covered(channels(4, 3, [7, i], pedestals="close", step=None) for i in range(20))[1], 15)

    def test_small_samples(self):
        runs, most, least = (100, 3, 84) if SLOW else (30, 2, 22)
        for width, events in ((2, 50), (20, 50), (30, 100), (100, 100), (3, 150), (1000, 300)):
            with self.subTest(width=width, events=events):
                self.check((one_channel(width, [20261394, width, events, i], events) for i in range(runs)), most, least)

    def test_coarse(self):
        coarse, rng = beam_checks.coarse, np.random.default_rng(1)
        x = np.concatenate([np.arange(700.0), np.repeat(np.arange(700.0, 800), 2)])  # 0.22 other events on average
        self.assertFalse(coarse(x))
        self.assertTrue(coarse(np.append(x, np.arange(700.0, 730))))  # 0.34
        self.assertFalse(coarse(np.full(9, 2.0)))  # no spread: another message
        self.assertTrue(coarse(np.repeat(np.arange(10.0), 100) + rng.normal(0, 0.001, 1000)))  # lumps without equal values
        far = rng.normal(500, 5, 1000)
        far[:3] = 5e5
        self.assertFalse(coarse(far))

    def test_continuous_signals_are_accepted(self):
        rng = np.random.default_rng(20261398)
        for name in ("normal", "gumbel", "laplace", "exponential"):
            for n in (50, 150, 1000):
                with self.subTest(shape=name, events=n):
                    self.assertLessEqual(sum(beam_checks.coarse(getattr(rng, name)(size=n)) for _ in range(1000)), 2)

    def test_narrow_and_full_scale_signals(self):
        for width in (0.3, 0.5, 0.65):  # rounding shifts the median by up to 0.13, 0.06 and 0.04 with an error of 0.02 to 0.03
            with self.assertRaisesRegex(beam_checks.Refused, "steps only"):
                beam_checks.charge_scale(one_channel(width, 3), seed=1)
        tail = np.random.default_rng(5)
        doc = scale_input([np.rint(10.13 * z ** 2 + tail.gumbel(size=4000)) for z in CHARGES])
        self.assertTrue(any("skewed peak" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        with self.assertRaisesRegex(beam_checks.Refused, "check signal_step"):  # a declared step in the wrong unit
            beam_checks.charge_scale(one_channel(5, 3, step=0.01), seed=1)
        doc = one_channel(5, 4)
        self.assertFalse(any("full scale" in w or "skewed" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        doc["groups"][3]["signals"] = [min(v, 370) for v in doc["groups"][3]["signals"]]
        self.assertTrue(any("Z = 6" in w and "full scale" in w for w in beam_checks.charge_scale(doc, seed=1)[1]))
        doc = {**one_channel(0.5, 3, step=None), "peak": "mean"}
        self.assertEqual(len(beam_checks.charge_scale(doc, seed=1)[0]["groups"]), 6)


if __name__ == "__main__":
    unittest.main()
