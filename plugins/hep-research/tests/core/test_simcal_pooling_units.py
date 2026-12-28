"""The REML spread of core/simcal/pooling.py in small and large units (sci-fix POOLING-REML-ABSOLUTE-SCALE): the ridge and the
stopping rule of the Fisher scoring were absolute, so for values far from 1 the search stopped at or near its start, one
segment standard error. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import linalg, optimize, stats
    from core.simcal import pooling as PL
except ImportError:  # pragma: no cover
    np = None

UNITS = (1e-6, 1e-4, 1e-2, 1.0, 1e3, 1e6)
SEGMENT_ERRORS = (1.0, 1.2, 0.8, 1.0, 1.1, 0.9, 1.0, 1.3)
Y = (4.9, -5.6, 1.5, -0.7, -0.9, -0.4, -3.9, 1.7)


def model(unit, se=SEGMENT_ERRORS, y=Y):
    """One parameter measured in len(y) segments, y_s ~ N(theta_bar, tau^2 + se_s^2), in the given unit."""
    n = len(y)
    return PL.Lin(np.array(y) * unit, np.ones((n, 1)), np.eye(n), [np.eye(n)], np.diag((np.array(se) * unit) ** 2), n,
                  np.array([30.0 * unit]))


def two_parameters(unit):
    """The same data twice, the second time in reversed order: the first parameter in the given unit, the second in unit 1."""
    n = len(Y)
    x = np.zeros((2 * n, 2))
    x[:n, 0], x[n:, 1] = 1, 1
    zero = np.zeros((n, n))
    cols = [np.vstack([np.eye(n), zero]), np.vstack([zero, np.eye(n)])]
    var = np.r_[(np.array(SEGMENT_ERRORS) * unit) ** 2, np.array(SEGMENT_ERRORS[::-1]) ** 2]
    return PL.Lin(np.r_[np.array(Y) * unit, np.array(Y[::-1])], x, np.eye(2 * n), cols, np.diag(var), 2 * n,
                  np.array([30.0 * unit, 30.0]))


def contrast_nll(tau, y=Y, se=SEGMENT_ERRORS):
    """The restricted likelihood by its definition: the density (scipy.stats) of the contrasts that remove the mean."""
    k = linalg.null_space(np.ones((1, len(y))))
    v = np.diag(np.array(se) ** 2 + tau * tau)
    return -float(stats.multivariate_normal(np.zeros(k.shape[1]), k.T @ v @ k).logpdf(k.T @ np.array(y)))


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Reml(unittest.TestCase):
    def check(self, estimate, k, unit, want):
        tau, upper, lower, q0 = want
        self.assertAlmostEqual(estimate.tau_pool_hat[k] / unit / tau, 1.0, places=5)
        self.assertAlmostEqual(estimate.upper[k] / unit / upper, 1.0, places=5)
        self.assertAlmostEqual(estimate.lower[k] / unit / lower, 1.0, places=5)
        self.assertAlmostEqual(estimate.q0[k], q0, places=6)

    def test_against_the_density_of_the_contrasts(self):
        """Oracle (third party): maximum and 2.706 crossings of the scipy.stats density of the error contrasts."""
        best = optimize.minimize_scalar(contrast_nll, bounds=(0.0, 30.0), method="bounded", options={"xatol": 1e-10})

        def q(t):
            return 2.0 * (contrast_nll(t) - best.fun) - stats.chi2.ppf(0.9, 1)
        want = (best.x, optimize.brentq(q, best.x, 30.0), optimize.brentq(q, 0.0, best.x),
                2.0 * (contrast_nll(0.0) - best.fun))
        for unit in UNITS:
            with self.subTest(unit):
                self.check(PL.reml(model(unit)), 0, unit, want)
                both = PL.reml(two_parameters(unit))
                self.check(both, 0, unit, want)
                self.check(both, 1, 1.0, want)

    def test_equal_errors_against_exact_arithmetic(self):
        """Oracle (symbolic): with equal errors s the root SymPy finds for the derivative of the sympy.stats density of the
        (independent, orthonormal) contrasts, tau^2 = sum (y - mean)^2 / (n - 1) - s^2."""
        try:
            import sympy as sp
            from sympy import stats as ss
        except ImportError:
            self.skipTest("needs sympy")
        y = [sp.Rational(str(v)) for v in Y]
        v = sp.symbols("v", positive=True)
        contrasts = []
        for i in range(1, len(y)):       # Helmert contrasts: orthonormal, orthogonal to the mean
            contrasts.append((sum(y[:i]) - i * y[i]) / sp.sqrt(i * (i + 1)))
        log_density = sum(sp.expand_log(sp.log(ss.density(ss.Normal("c", 0, sp.sqrt(v)))(c)), force=True) for c in contrasts)
        root, = sp.solve(sp.diff(log_density, v), v)
        tau = math.sqrt(float(root - 1))
        for unit in UNITS:
            with self.subTest(unit):
                got = PL.reml(model(unit, se=(1.0,) * len(Y)), intervals=False).tau_pool_hat[0] / unit
                self.assertAlmostEqual(got / tau, 1.0, places=6)

    def test_no_spread_gives_zero_in_every_unit(self):
        y = (0.3, -0.2, 0.1, 0.4, -0.3, 0.0, 0.2, -0.1)
        for unit in UNITS:
            with self.subTest(unit):
                e = PL.reml(model(unit, y=y))
                self.assertEqual((e.tau_pool_hat[0], bool(e.covers0[0])), (0.0, True))

    def test_negative_control_absolute_scale(self):
        """With the scale 1 (the rule before the fix) the estimate in a large unit is not the maximum."""
        search = PL._maximize
        want = PL.reml(model(1.0), intervals=False).tau_pool_hat[0]

        def absolute(lin, v0, *args, **kw):
            args = [np.ones(len(a)) if isinstance(a, np.ndarray) else a for a in args]
            return search(lin, v0, *args, **kw)
        with mock.patch.object(PL, "_maximize", absolute):
            got = PL.reml(model(1e6), intervals=False).tau_pool_hat[0] / 1e6
        self.assertGreater(abs(got / want - 1.0), 0.1)


if __name__ == "__main__":
    unittest.main()
