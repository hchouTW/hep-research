"""beam_test_checks.py, fourth part: when digitized signals need signal_step, and pooled channels with it, with the
occupancies and pedestals of a real beam. Oracles: own simulations with a known slope. Thresholds and seeds were
registered before the code. The full counts run with HEP_SLOW_TESTS=1. SYNTHETIC inputs."""
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
from tests.skills.hep_detector.test_beam_test_checks import SLOW, beam_checks, refused_and_covered  # noqa: E402
from tests.skills.hep_detector.test_beam_test_signals import channels, one_channel  # noqa: E402

POOLED = (dict(width=5, events=2000, share=4), dict(width=5, events=10000, share=4),
          dict(width=3, events=1000, share=2, pedestals="tenths"), dict(width=3, events=3000, share=2, pedestals="tenths"),
          dict(width=5, events=10000, share=2, pedestals="halves"), dict(width=2, events=1000, share="one", pedestals="tenths"),
          dict(width=5, events=10000, share=4, gains=0.05))


def fast_peak(x, name, resamples, rng):
    """the bootstrap of the tool for the median, with NumPy: fast enough for many large samples"""
    x, draw = np.asarray(x), np.random.default_rng(rng.getrandbits(60))
    return float(np.median(x)), [float(np.median(x[draw.integers(0, len(x), len(x))])) for _ in range(resamples)]


class PooledChannels(unittest.TestCase):
    def check(self, docs, most, least):
        refused, covered = refused_and_covered(docs)
        self.assertLessEqual(refused, most)
        self.assertGreaterEqual(covered, least)

    def test_coarse_signals_need_the_step(self):
        cases = [lambda i, w=w: one_channel(w, [20261391, w, i], step=None) for w in (1, 3, 5)]
        cases += [lambda i, c=c, k=k: channels(128, seed=[20261391, 10 + k, i], step=None, **c) for k, c in enumerate(POOLED)]
        for k, case in enumerate(cases):
            for i in range(20):
                with self.subTest(case=k, run=i), self.assertRaisesRegex(beam_checks.Refused, "declare signal_step"):
                    beam_checks.charge_scale(case(i), seed=i)

    def test_fine_signals_do_not(self):
        runs, most, least = (100, 3, 88) if SLOW else (20, 1, 15)
        cases = (lambda s: one_channel(1000, s, events=300, step=None), lambda s: channels(128, 20, s, step=None),
                 lambda s: channels(1024, 5, s, step=None), lambda s: one_channel(5, s, step=None, decimals=3))
        for k, case in enumerate(cases):
            with self.subTest(case=k):
                self.check((case([20261391, 20 + k, i]) for i in range(runs)), most, least)

    def test_pooled_channels_with_the_step(self):
        runs, most, least = (200, 4, 176) if SLOW else (40, 1, 32)
        with mock.patch.object(beam_checks, "peak", fast_peak):
            for k, case in enumerate(POOLED):
                with self.subTest(case=case):
                    self.check((channels(128, seed=[20261392, k, i], **case) for i in range(runs)), most, least)


if __name__ == "__main__":
    unittest.main()
