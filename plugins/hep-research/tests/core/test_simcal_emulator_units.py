"""The surrogate of core/simcal/emulator.py for observables in a small unit (sci-fix EMULATOR-CONSTANT-OBSERVABLE-SCALE): an
observable whose spread was below 1e-12 counted as constant, whatever its mean, so its correlation length was not fitted and
its interpolation variance was zero. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import linalg, optimize, stats
    from core.simcal import emulator as EM
except ImportError:  # pragma: no cover
    np = None

UNITS = (1e-18, 1e-13, 1e-6, 1.0, 1e9)
X = (0.0, 0.1, 0.25, 0.4, 0.5, 0.65, 0.8, 1.0)


def response(x):
    return 1.0 + 0.5 * math.sin(12.0 * x)


def surrogate(unit, extra=()):
    values = [[unit * response(x), *extra] for x in X]
    return EM.Surrogate(["x"], {"x": [0.0, 1.0]}, [{"x": x} for x in X], values)


def variance(s, k):
    """The process variance of observable k in its own unit."""
    return s.B[k, k] * s.scale[k] ** 2


def contrasts(points):
    """Orthonormal contrasts that remove a constant and a slope."""
    return linalg.null_space(np.vstack([np.ones(len(points)), points]))


def correlation(points, length):
    d = np.subtract.outer(points, points) / length
    return np.exp(-0.5 * d * d) + EM.JITTER * np.eye(len(points))


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Units(unittest.TestCase):
    def test_length_against_the_density_of_the_contrasts(self):
        """Oracle (third party): the correlation length that maximizes the scipy.stats density of the contrasts, with the
        variance at its maximum, and that variance (per degree of freedom)."""
        k = contrasts(X)
        z = k.T @ np.array([response(x) for x in X])

        def sigma2(length):
            return float(z @ linalg.solve(k.T @ correlation(X, length) @ k, z)) / z.size

        def nll(log_length):
            length = math.exp(log_length)
            cov = sigma2(length) * (k.T @ correlation(X, length) @ k)
            return -float(stats.multivariate_normal(np.zeros(z.size), cov, allow_singular=True).logpdf(z))
        grid = np.linspace(math.log(0.03), math.log(0.6), 60)
        i = int(np.argmin([nll(g) for g in grid]))
        want = math.exp(optimize.minimize_scalar(nll, bounds=(grid[i - 1], grid[i + 1]), method="bounded",
                                                 options={"xatol": 1e-8}).x)
        for unit in UNITS:
            with self.subTest(unit):
                s = surrogate(unit)
                self.assertAlmostEqual(s.length[0] / want, 1.0, places=2)
                self.assertAlmostEqual(variance(s, 0) / unit ** 2 / sigma2(s.length[0]), 1.0, places=4)

    def test_length_is_a_maximum_in_exact_arithmetic(self):
        """Oracle (symbolic): the log density of the contrasts from sympy.stats, with 40 digits, is lower at a length 5% shorter
        and 5% longer than the fitted one."""
        try:
            import sympy as sp
            from sympy import stats as ss
        except ImportError:
            self.skipTest("needs sympy")
        points = [sp.Rational(str(x)) for x in X]
        basis = sp.Matrix([[1] * len(X), points]).nullspace()
        k = sp.Matrix.hstack(*basis)
        z = (k.T * sp.Matrix([sp.Rational(repr(response(x))) for x in X]))

        def log_density(length):
            length = sp.Rational(repr(float(length)))
            c = sp.Matrix(len(X), len(X), lambda i, j: sp.exp(-(points[i] - points[j]) ** 2 / (2 * length ** 2)).evalf(40)
                          + (sp.Rational(1, 10 ** 10) if i == j else 0))
            m = (k.T * c * k)
            m = (m + m.T) / 2
            low = m.cholesky(hermitian=False)
            u = low.LUsolve(z)               # independent standard contrasts, up to the variance
            var = (u.T * u)[0] / len(u)
            one = ss.density(ss.Normal("u", 0, sp.sqrt(var)))
            return float(sum(sp.log(one(v)).evalf(40) for v in u) - sum(sp.log(low[i, i]) for i in range(low.rows)))
        for unit in (1e-13, 1.0):
            with self.subTest(unit):
                length = surrogate(unit).length[0]
                top = log_density(length)
                self.assertGreater(top, log_density(0.95 * length))
                self.assertGreater(top, log_density(1.05 * length))

    def test_the_surrogate_does_not_depend_on_the_unit(self):
        one = surrogate(1.0)
        for unit in UNITS:
            with self.subTest(unit):
                s = surrogate(unit)
                self.assertAlmostEqual(s.length[0] / one.length[0], 1.0, places=6)
                self.assertGreater(variance(s, 0), 0.0)
                self.assertAlmostEqual(variance(s, 0) / unit ** 2 / variance(one, 0), 1.0, places=4)

    def test_a_constant_observable_stays_constant(self):
        for value in (0.0, 0.1, 3e-15, 7e8):
            with self.subTest(value):
                s = surrogate(1.0, (value,))
                self.assertEqual(s.varying.tolist(), [True, False])
                self.assertEqual(variance(s, 1), 0.0)

    def test_the_design_box_in_a_small_unit(self):
        s = EM.Surrogate(["x"], {"x": [0.0, 1e-12]}, [{"x": 1e-12 * x} for x in X], [[response(x)] for x in X])
        self.assertTrue(s.in_domain({"x": 1e-12}))
        self.assertFalse(s.in_domain({"x": 1.5e-12}))

    def test_negative_control_a_threshold_that_is_not_relative(self):
        """The rule before the fix used at least 1 in place of the mean; a mean of 1 gives the same rule: the response in a
        small unit counts as constant, with the variance 0."""
        values = [[1.0 + 1e-13 * response(x)] for x in X]
        s = EM.Surrogate(["x"], {"x": [0.0, 1.0]}, [{"x": x} for x in X], values)
        self.assertEqual((s.varying.tolist(), s.B[0, 0]), ([False], 0.0))

if __name__ == "__main__":
    unittest.main()
