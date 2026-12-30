"""The bound test of the engine minimizer for a parameter in a small unit (sci-fix SIMULATOR-FIT-ABSOLUTE-BOUND): within an
absolute 1e-12 of a bound a parameter counted as at it, so a fit of a value near 1e-13 returned its start as converged. All inputs SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import optimize
    from core.simulator_inference import fit as F
    from core.simulator_inference import likelihood as L
except ImportError:  # pragma: no cover
    np = None

UNITS = (1e-14, 1e-13, 1e-12, 1e-6, 1.0, 1e6)
Y, VAR = (1.2, 1.0, 1.4), (0.01, 0.02, 0.03)


class Problem:
    """Three measurements of (t / unit)^1.5 with 0 <= t <= 10 units."""

    def __init__(self, unit, y=Y):
        n = len(y)
        self.unit = unit
        blocks = [L.Block(f"o{i}", "gaussian-scalar", "identity", np.array([i])) for i in range(n)]
        self.layout = L.Layout(blocks, n, ["t"], [], 0, 0)
        self.observed = L.Observations(y_gauss=np.array(y))

    def h(self, theta):
        return np.full(len(VAR), abs(theta[0] / self.unit) ** 1.5)

    def bounds(self):
        return [(0.0, 10.0 * self.unit)]

    prior_box = bounds

    def fit(self, start):
        v = np.diag(VAR)
        empty = np.zeros((len(VAR), 0))
        reference = L.Reference(v, v, empty, empty).finalize()
        return F.minimize(self, reference, np.array([start * self.unit]))


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Bound(unittest.TestCase):
    def test_against_scipy(self):
        """Oracle (third party): value and error of scipy.optimize.curve_fit."""
        best, cov = optimize.curve_fit(lambda _, t: np.full(3, t ** 1.5), np.arange(3.0), Y, p0=(1.0,), sigma=np.sqrt(VAR),
                                       absolute_sigma=True, xtol=1e-12)
        for unit in UNITS:
            with self.subTest(unit):
                m = Problem(unit).fit(0.3)
                self.assertTrue(m.converged)
                self.assertAlmostEqual(m.beta[0] / unit / best[0], 1.0, places=3)
                self.assertAlmostEqual(float(F.covariance(m.F)[0, 0]) ** 0.5 / unit / cov[0, 0] ** 0.5, 1.0, places=3)

    def test_against_the_exact_root(self):
        """Oracle (symbolic): the root SymPy finds for the derivative of chi2."""
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("needs sympy")
        u = sp.symbols("u", positive=True)       # u = t^1.5, monotonic
        chi2 = sum((sp.Rational(str(y)) - u) ** 2 / sp.Rational(str(v)) for y, v in zip(Y, VAR))
        root, = sp.solve(sp.diff(chi2, u), u)
        want = float(root ** sp.Rational(2, 3))
        for unit in UNITS:
            with self.subTest(unit):
                self.assertAlmostEqual(Problem(unit).fit(0.3).beta[0] / unit / want, 1.0, places=3)

    def test_a_value_at_its_bound(self):
        """Negative measurements: the minimum is on the bound 0 in every unit."""
        for unit in UNITS:
            with self.subTest(unit):
                self.assertLess(Problem(unit, (-1.2, -1.0, -1.4)).fit(0.3).beta[0] / unit, 0.05)

    def test_a_value_small_against_its_range(self):
        """The bounds [0, 10] of a value near 1e-13 (the unit is far smaller than the range)."""
        p = Problem(1e-13)
        p.bounds = lambda: [(0.0, 10.0)]
        self.assertAlmostEqual(p.fit(0.3).beta[0], Problem(1e-13).fit(0.3).beta[0], delta=1e-16)

    def test_negative_control_a_held_component(self):
        """What the parent did: the component counts as at its bound, so the start comes back as converged."""
        p = Problem(1.0)
        v, empty = np.diag(VAR), np.zeros((len(VAR), 0))
        m = F.minimize(p, L.Reference(v, v, empty, empty).finalize(), np.array([0.3]), fixed={0: 0.3})
        self.assertTrue(m.converged)
        self.assertGreater(abs(m.beta[0] / p.fit(0.3).beta[0] - 1.0), 0.5)

if __name__ == "__main__":
    unittest.main()
