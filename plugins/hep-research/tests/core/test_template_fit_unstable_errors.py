"""Hessian errors of template fits that the finite differences cannot give (follow-up of sci-fix TEMPLATE-FIT-HESSIAN-ROUNDING):
three templates, two of them similar, and data far from the model. The rounding of ln L is magnified by the inversion; the
outcome was converged with errors wrong by more than 10%. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path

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


class UnstableErrors(unittest.TestCase):
    def fitted(self, ripple, slope=2.2, small=300.0):
        rows = [simulated(s) for s in ([math.exp(-2.0 * x) for x in GRID], [math.exp(-slope * x) for x in GRID],
                                       [1.0 + x for x in GRID])]
        data = [sum(y * r[i] / sum(r) for y, r in zip((small, 2.1e6, 1.3e6), rows)) * (1.0 + ripple * math.cos(40.0 * x))
                for i, x in enumerate(GRID)]
        yields, cov, _, found = tf.fit_yields_full(data, rows, [sum(r) for r in rows], "naive")
        shares = np.array([np.array(r) / sum(r) for r in rows])
        mean = np.array(yields) @ shares
        exact = np.linalg.inv((shares * (np.array(data) / mean ** 2)) @ shares.T)       # the Hessian of the naive ln L
        off = max(abs(math.sqrt(max(cov[j][j], 0.0) / exact[j, j]) - 1.0) for j in range(3))
        return off, found["outcome"]

    @unittest.skipIf(np is None, "needs numpy")
    def test_a_wrong_error_is_never_called_converged(self):
        """Oracle (analytic): the exact second derivatives of the naive likelihood."""
        wrong = 0
        for ripple in (0.03, 0.1, 0.3):
            for slope in (2.02, 2.05, 2.2):
                for small in (0.3, 300.0, 3e4):
                    with self.subTest(ripple=ripple, slope=slope, small=small):
                        off, outcome = self.fitted(ripple, slope, small)
                        wrong += off > 0.1
                        if off > 0.1:
                            self.assertNotEqual(outcome, "converged", f"error off by {off:.0%}")
        self.assertGreater(wrong, 3)

    @unittest.skipIf(np is None, "needs numpy")
    def test_good_errors_stay_converged(self):
        for ripple, slope in ((0.0, 3.0), (0.003, 3.0), (0.0, 4.0)):
            with self.subTest(ripple=ripple, slope=slope):
                off, outcome = self.fitted(ripple, slope, 3e5)
                self.assertLess(off, 0.01)
                self.assertEqual(outcome, "converged")


if __name__ == "__main__":
    unittest.main()
