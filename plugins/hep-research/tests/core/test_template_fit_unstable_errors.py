"""Hessian errors of template fits that the finite differences cannot give (follow-up of sci-fix TEMPLATE-FIT-HESSIAN-ROUNDING):
three templates, two of them similar, and data far from the model. The rounding of ln L is magnified by the inversion; the
outcome was converged with errors wrong by more than 10%. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from core.stats import template_fit as tf  # noqa: E402

BINS = 20
GRID = [(i + 0.5) / BINS for i in range(BINS)]


def simulated(shape, events=1e7):
    return [float(round(events * v / sum(shape))) for v in shape]


# slope of the second template, yields of the three (exp(-2x), exp(-slope x), 1 + x), ripple of the data and its frequency
CASES = ((2.028, (3236.83, 1486141.13, 6672.32), 0.0, 0.0), (2.025, (15.12, 2730174.14, 2631.52), 0.0, 0.0),
         (1.888, (923.91, 51211.94, 30188.68), 0.3, 8.517), (1.979, (1028.92, 6330.82, 3163.44), 0.0, 0.0),
         (2.019, (419944.35, 3341.32, 11226.31), 0.0, 0.0), (2.026, (28856.55, 729704.01, 23846.2), 0.03, 23.426))


def fitted(slope, yields, ripple, frequency):
    """The largest relative distance of an error from the exact second derivatives of the naive ln L, and the outcome."""
    rows = [simulated(s) for s in ([math.exp(-2.0 * x) for x in GRID], [math.exp(-slope * x) for x in GRID],
                                   [1.0 + x for x in GRID])]
    observed = [float(round(sum(y * r[i] / sum(r) for y, r in zip(yields, rows)) * (1.0 + ripple * math.cos(frequency * x))))
                for i, x in enumerate(GRID)]
    best, cov, _, found = tf.fit_yields_full(observed, rows, [sum(r) for r in rows], "naive")
    shares = np.array([np.array(r) / sum(r) for r in rows])
    exact = np.linalg.inv((shares * (np.array(observed) / (np.array(best) @ shares) ** 2)) @ shares.T)
    return max(abs(math.sqrt(max(cov[j][j], 0.0) / exact[j, j]) - 1.0) for j in range(3)), found["outcome"]


@unittest.skipIf(np is None, "needs numpy")
class UnstableErrors(unittest.TestCase):
    def test_a_wrong_error_is_never_called_converged(self):
        """Oracle (analytic): the exact second derivatives of the naive likelihood."""
        for case in CASES:
            with self.subTest(case=case):
                off, outcome = fitted(*case)
                self.assertTrue(off < 0.05 or outcome != "converged", f"error off by {off:.0%}, outcome {outcome}")

    def test_good_errors_stay_converged(self):
        for slope, ripple in ((3.0, 0.0), (3.0, 0.003), (4.0, 0.0)):
            with self.subTest(slope=slope, ripple=ripple):
                off, outcome = fitted(slope, (3e5, 2.1e6, 1.3e6), ripple, 40.0)
                self.assertLess(off, 0.01)
                self.assertEqual(outcome, "converged")

    def test_a_yield_on_its_floor_does_not_spoil_the_others(self):
        """Oracle (analytic): the exact second derivatives in the two yields above 0; the third rests on its floor."""
        observed = [28532.0, 30727.0, 31674.0, 31395.0, 30033.0, 27835.0, 24354.0, 20399.0]
        rows = [[20220.0, 20881.0, 20642.0, 19951.0, 18234.0, 16552.0, 14158.0, 11863.0],
                [25.0, 29.0, 31.0, 52.0, 51.0, 46.0, 53.0, 57.0],
                [386609.0, 423279.0, 444984.0, 446384.0, 428534.0, 396420.0, 351053.0, 296067.0]]
        best, cov, _, found = tf.fit_yields_full(observed, rows, [sum(r) for r in rows], "naive")
        shares = np.array([np.array(r) / sum(r) for r in rows])
        exact = np.linalg.inv(((shares * (np.array(observed) / (np.array(best) @ shares) ** 2)) @ shares.T)[::2, ::2])
        self.assertLess(best[1], 1e-6)
        self.assertEqual(found["outcome"], "converged-at-boundary")
        for a, j in enumerate((0, 2)):
            self.assertAlmostEqual(math.sqrt(cov[j][j] / exact[a, a]), 1.0, delta=1e-3)

    def test_negative_control_without_the_second_step(self):
        """Without the check most of these fits are converged with an error off by more than 10%."""
        with mock.patch.object(tf, "_covariance_unstable", lambda *args: False, create=True):
            wrong = [case for case in CASES if (lambda r: r[0] > 0.1 and r[1] == "converged")(fitted(*case))]
        self.assertGreaterEqual(len(wrong), 4)


if __name__ == "__main__":
    unittest.main()
