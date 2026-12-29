"""The profiled common background scale far above its constraint (sci-fix COMMON-SCALE-SEARCH-RANGE): the search ended at
1 + 12 sigma + 5, and that end was returned as the profiled value. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import optimize, stats
    from core.stats import likelihood_limits as LL
except ImportError:  # pragma: no cover
    np = None

B = (1.0, 2.0)
SIGMA = 0.5
CASES = ((600, 3), (5000, 40), (0, 40000), (3, 2))     # the last one: inside the old range


def nll(t, counts):
    """scipy.stats densities: Poisson counts with mean t b, and the constraint of t."""
    return -float(sum(stats.poisson(t * b).logpmf(n) for n, b in zip(counts, B)) + stats.norm(1.0, SIGMA).logpdf(t))


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Scale(unittest.TestCase):
    def profile(self, counts, mc=None):
        model = LL._Model([{"n": n, "b": b, "s": 0.0} for n, b in zip(counts, B)], "common_scale", SIGMA, mc)
        return model._prof_nu(list(counts), [1.0] + [1.0] * (len(B) if mc else 0), 0.0)

    def test_against_scipy_densities(self):
        """Oracle (third party): the maximum of the scipy.stats densities."""
        for counts in CASES:
            with self.subTest(counts):
                want = optimize.minimize_scalar(nll, bounds=(0.0, 1e4), args=(counts,), method="bounded",
                                                options={"xatol": 1e-9}).x
                self.assertAlmostEqual(self.profile(counts)[1][0] / want, 1.0, places=5)

    def test_against_the_exact_root(self):
        """Oracle (symbolic): the positive root SymPy finds for the derivative of the sympy.stats log densities."""
        try:
            import sympy as sp
            from sympy import stats as ss
        except ImportError:
            self.skipTest("needs sympy")
        t = sp.symbols("t", positive=True)
        for counts in CASES:
            with self.subTest(counts):
                log_l = sum(sp.expand_log(sp.log(ss.density(ss.Poisson("n", t * int(b)))(n)), force=True)
                            for n, b in zip(counts, B))
                log_l += sp.expand_log(sp.log(ss.density(ss.Normal("g", 1, sp.Rational(1, 2)))(t)), force=True)
                roots = [float(r) for r in sp.solve(sp.numer(sp.together(sp.diff(log_l, t))), t)]
                self.assertAlmostEqual(self.profile(counts)[1][0] / max(roots), 1.0, places=9)

    def test_with_simulation_statistics(self):
        """A vanishing simulation uncertainty (golden-section branch) gives the same scale as none."""
        for counts in CASES:
            with self.subTest(counts):
                self.assertAlmostEqual(self.profile(counts, [1e-6, 1e-6])[1][0] / self.profile(counts)[1][0], 1.0, places=5)

    def test_negative_control_the_old_end_is_not_the_maximum(self):
        end = 1.0 + 12.0 * SIGMA + 5.0
        self.assertGreater(nll(end, CASES[0]) - nll(1.05 * end, CASES[0]), 0.1)


if __name__ == "__main__":
    unittest.main()
