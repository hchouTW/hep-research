"""The finite-difference Jacobian of core/stats/fisher.py for a parameter far from unit scale (sci-fix FISHER-JACOBIAN-STEP):
the step 1e-5 max(1, |theta|) does not resolve it, and the derivative was wrong without a sign; it is refused now. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from core.stats import fisher as FI
except ImportError:  # pragma: no cover
    np = None

X = (1.0, 2.0, 3.0)


def decay(unit):
    """1000 exp(-x / tau) at three times, tau = 1.5 units; and the exact derivative in units of 1 / unit."""
    exact = [1000.0 * math.exp(-x / 1.5) * x / 1.5 ** 2 for x in X]
    return FI.jacobian(lambda t: 1000.0 * np.exp(-np.array(X) * unit / t[0]), [1.5 * unit])[:, 0] * unit, exact


@unittest.skipIf(np is None, "needs NumPy")
class Step(unittest.TestCase):
    def test_right_or_refused(self):
        """Oracle (analytic): x N exp(-x / tau) / tau^2. In every unit the column is right within 1%, or refused."""
        refused = []
        for k in range(-15, 4):
            unit = 10.0 ** k
            with self.subTest(unit):
                try:
                    got, exact = decay(unit)
                except FI.FisherError as exc:
                    self.assertIn("give the parameter in a unit", str(exc))
                    refused.append(k)
                    continue
                np.testing.assert_allclose(got, exact, rtol=0.01)
        self.assertEqual([k for k in refused if k > -4], [])
        self.assertIn(-9, refused)

    def test_against_sympy(self):
        """Oracle (symbolic): SymPy's derivative of the model; right within 1%, or refused."""
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("needs sympy")
        x, tau = sp.symbols("x tau", positive=True)
        slope = sp.diff(1000 * sp.exp(-x / tau), tau)
        exact = [float(slope.subs({x: v, tau: sp.Rational(3, 2)})) for v in X]
        for k in (-12, -9, -7, -3, 0, 3):
            with self.subTest(k):
                try:
                    got, _ = decay(10.0 ** k)
                except FI.FisherError:
                    self.assertLess(k, -3)
                    continue
                np.testing.assert_allclose(got, exact, rtol=0.01)

    def test_against_scipy_derivative(self):
        """Oracle (third party): the adaptive scipy.differentiate.derivative of the model at tau = 1.5; right or refused."""
        try:
            from scipy.differentiate import derivative
        except ImportError:
            self.skipTest("needs scipy 1.15")
        exact = [float(derivative(lambda t, x=x: 1000.0 * np.exp(-x / t), 1.5).df) for x in X]
        for k in (-13, -10, -8, -2, 1):
            with self.subTest(k):
                try:
                    got, _ = decay(10.0 ** k)
                except FI.FisherError:
                    self.assertLess(k, -3)
                    continue
                np.testing.assert_allclose(got, exact, rtol=0.01)

    def test_a_slope_below_the_rounding(self):
        """A linear yield s per unit on a background of 1e4: right within 2%, or refused; never a silent 0."""
        for s in (1e-8, 1e-7, 3e-7, 1e-6, 3e-6, 1e-5, 1e-3, 1.0):
            with self.subTest(s):
                try:
                    got = FI.jacobian(lambda t, s=s: np.array([1e4 + s * t[0], 2e4 - s * t[0]]), [1.0])[0, 0]
                except FI.FisherError:
                    self.assertLess(s, 1e-4)
                    continue
                self.assertLess(abs(got / s - 1.0), 0.02)

    def test_a_weak_slope_on_a_large_mean(self):
        """Oracle (analytic): the slope of a mean 1e6 + s x. The rounding of the mean hides a step of 1e-5; a larger one
        resolves s = 1e-4. A slope that no tried step resolves is refused."""
        for mean, s in ((1e6, 1e-4), (-1e6, 1e-4), (1e5, 3e-6), (1e7, 1e-2)):
            with self.subTest(mean=mean, s=s):
                got = FI.jacobian(lambda t, mean=mean, s=s: np.array([mean + s * t[0], mean * t[1]]), [1.0, 1.0])
                np.testing.assert_allclose(got, [[s, 0.0], [0.0, mean]], rtol=0.01, atol=0.0)
        with self.assertRaises(FI.FisherError):
            FI.jacobian(lambda t: np.array([1e9 + 1e-2 * t[0]]), [1.0])

    def test_ordinary_columns_are_unchanged(self):
        def f(t):
            return np.array([t[0] * math.exp(0.1 * t[1]), t[0] + t[1] ** 2])
        h = 1e-5
        want = (f([50.0 + 50.0 * h, 0.3]) - f([50.0 - 50.0 * h, 0.3])) / (2.0 * 50.0 * h)
        self.assertEqual(FI.jacobian(f, [50.0, 0.3])[:, 0].tolist(), want.tolist())

    def test_a_slope_lost_in_a_large_mean(self):
        """Oracle (analytic): at a mean of 1.2e9 a slope of 1.9e-6 changes nothing at the step; it is refused, not 0."""
        for mean, s in ((1.2e9, 1.9e-6), (1e8, 1e-6), (1e6, 1e-6), (3e4, 1e-7)):
            with self.subTest(mean=mean, s=s):
                try:
                    got = FI.jacobian(lambda t, mean=mean, s=s: np.array([mean + s * t[0]]), [1.0])[0, 0]
                except FI.FisherError:
                    continue
                self.assertLess(abs(got / s - 1.0), 0.02)

    def test_a_right_zero_stays(self):
        """Oracle (analytic): a stationary point, and a threshold beyond the step but within the larger ones."""
        for f in (lambda t: np.array([5.0 + (t[0] - 1.0) ** 2]), lambda t: np.array([5.0 + max(t[0] - 1.004, 0.0)])):
            self.assertEqual(FI.jacobian(f, [1.0])[0, 0], 0.0)

    def test_a_parameter_without_effect(self):
        self.assertEqual(FI.jacobian(lambda t: np.array([3.0, 4.0]) * t[0], [1.0, 2.0])[:, 1].tolist(), [0.0, 0.0])

    def test_negative_control_without_the_check(self):
        with mock.patch.object(FI, "JACOBIAN_TOL", math.inf, create=True):
            got, exact = decay(1e-9)
        self.assertGreater(abs(got[0] / exact[0] - 1.0), 0.5)

if __name__ == "__main__":
    unittest.main()
