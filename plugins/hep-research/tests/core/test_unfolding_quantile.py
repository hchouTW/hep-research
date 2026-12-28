"""The chi2 quantile of unfolding_diagnostics.py far in the tail (sci-fix UNFOLDING-QUANTILE-RANGE): the search ended at
ndf + 20 sqrt(ndf) + 20, and that end was returned. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import stats
    from core.stats import unfolding_diagnostics as UD
except ImportError:  # pragma: no cover
    np = None

CASES = tuple((tail, ndf) for tail in (0.3173, 0.05, 1e-6, 1e-9, 1e-12) for ndf in (1, 2, 5, 30))


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Quantile(unittest.TestCase):
    def test_against_scipy(self):
        """Oracle (third party): scipy.stats.chi2.ppf, within the rounding of 1 - q."""
        for tail, ndf in CASES:
            with self.subTest(tail=tail, ndf=ndf):
                self.assertAlmostEqual(UD._chi2_quantile(1.0 - tail, ndf) / stats.chi2(ndf).ppf(1.0 - tail), 1.0,
                                       delta=1e-9 + 1e-15 / tail)

    def test_against_the_exact_distribution(self):
        """Oracle (symbolic): the tail probability above the quantile from the sympy.stats distribution, with 30 digits."""
        try:
            import sympy as sp
            from sympy import stats as ss
        except ImportError:
            self.skipTest("needs sympy")
        for tail, ndf in ((1e-6, 2), (1e-12, 1), (1e-12, 2), (1e-12, 4)):
            with self.subTest(tail=tail, ndf=ndf):
                q = sp.Float(UD._chi2_quantile(1.0 - tail, ndf), 30)
                above = 1 - ss.cdf(ss.ChiSquared("c", ndf))(q).evalf(30)
                self.assertAlmostEqual(float(above) / tail, 1.0, places=3)

    def test_a_probability_of_one_is_refused(self):
        for q in (1.0, 1.5, -0.1, math.nan):
            with self.subTest(q), self.assertRaises(ValueError):
                UD._chi2_quantile(q, 3)

    def test_negative_control_the_old_end(self):
        """The end of the old search, 41 for one degree of freedom, has a tail probability 152 times too large."""
        self.assertGreater(stats.chi2(1).sf(1 + 20.0 * math.sqrt(1) + 20.0) / 1e-12, 100.0)

if __name__ == "__main__":
    unittest.main()
