"""Fisher matrices of parameters in very different units (sci-fix FISHER-MIXED-UNITS-DEGENERATE): the screen compared the
eigenvalues of F itself, so a yield of 1e5 with a mass in TeV gave a "degenerate direction" and no errors, although both
parameters are well determined. All inputs SYNTHETIC."""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from core.stats import fisher as FI
except ImportError:  # pragma: no cover
    np = None

FORECAST = ROOT / "skills/hep-statistics/scripts/fisher_forecast.py"
UNITS = {"MeV": 1e3, "GeV": 1.0, "TeV": 1e-3, "PeV": 1e-6}
J = ((1.0, 20000.0), (1.0, -15000.0), (1.0, 3000.0))     # three measured yields, d / d (yield, mass in GeV)
YIELD_ERROR = 100.0


def jacobian(unit):
    return [[a, b / UNITS[unit]] for a, b in J]


def information(unit):
    return FI.fisher_gaussian(jacobian(unit), (np.eye(3) * YIELD_ERROR ** 2).tolist())


@unittest.skipIf(np is None, "needs NumPy")
class MixedUnits(unittest.TestCase):
    def forecast(self, jac):
        spec = {"form": "jacobian-gaussian", "parameters": ["yield", "mass"], "theta0": {"yield": 1e5, "mass": 1.0},
                "jacobian": jac, "covariance": (np.eye(3) * YIELD_ERROR ** 2).tolist()}
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / "spec.json"
            path.write_text(json.dumps(spec), encoding="utf-8")
            r = subprocess.run([sys.executable, str(FORECAST), "forecast", "--spec", str(path)], capture_output=True,
                               text=True, timeout=120)
        return r.returncode, json.loads(r.stdout)

    def test_errors_against_scipy_least_squares(self):
        """Oracle (third party): the covariance scipy.optimize.curve_fit gives for the linear model, in GeV."""
        try:
            from scipy import optimize
        except ImportError:
            self.skipTest("needs scipy")
        _, cov = optimize.curve_fit(lambda i, a, b: np.array([p * a + q * b for p, q in J]), np.arange(3.0),
                                    np.array([1e5 + 9e4, 1e5, 1e5]), p0=(1.0, 1.0), sigma=np.full(3, YIELD_ERROR), absolute_sigma=True)
        for unit, factor in UNITS.items():
            with self.subTest(unit):
                got = FI.covariance(information(unit))
                self.assertIsNotNone(got)
                s = np.array([1.0, factor])
                np.testing.assert_allclose(got / np.outer(s, s), cov, rtol=1e-6)

    def test_errors_in_exact_arithmetic(self):
        """Oracle (symbolic): the variances of the best linear estimates, SymPy's exact inverse of the normal equations."""
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("needs sympy")
        jac = sp.Matrix([[sp.Integer(int(v)) for v in row] for row in J])
        exact = (jac.T * jac / sp.Integer(int(YIELD_ERROR)) ** 2).inv()
        for unit, factor in UNITS.items():
            with self.subTest(unit):
                rc, out = self.forecast(jacobian(unit))
                self.assertEqual((rc, out["status"], out["degenerate_directions"]), (0, "ok", []))
                self.assertAlmostEqual(out["marginal_errors"]["yield"] / math.sqrt(exact[0, 0]), 1.0, places=9)
                self.assertAlmostEqual(out["marginal_errors"]["mass"] / factor / math.sqrt(exact[1, 1]), 1.0, places=9)

    def test_the_axes_reproduce_the_covariance(self):
        """In every unit the kept axes give F^-1 = sum v v^T / lambda, and sigma = 1 / sqrt(lambda)."""
        for unit in UNITS:
            with self.subTest(unit):
                f = information(unit)
                _, eig, degenerate, keep = FI.eigen_screen(f, ["yield", "mass"], [math.inf, math.inf])
                self.assertEqual(degenerate, [])
                s = 1.0 / np.sqrt(np.diag(f))
                got = sum(np.outer(v, v) / lam for _, v, lam in keep) / np.outer(s, s)
                np.testing.assert_allclose(got, np.linalg.inv(f / np.sqrt(np.outer(np.diag(f), np.diag(f)))), rtol=1e-9)
                for entry, v, lam in keep:
                    self.assertAlmostEqual(float(np.linalg.norm(v)), 1.0, places=12)
                    self.assertAlmostEqual(entry["sigma"] * math.sqrt(lam), 1.0, places=12)


@unittest.skipIf(np is None, "needs NumPy")
class StillDegenerate(unittest.TestCase):
    def test_a_real_degeneracy_is_found_in_every_unit(self):
        for unit, factor in UNITS.items():
            with self.subTest(unit):
                jac = np.array([[1.0, 5.0 / factor], [2.0, 10.0 / factor], [3.0, 15.0 / factor]])
                f = FI.fisher_gaussian(jac, np.eye(3))
                self.assertIsNone(FI.covariance(f))
                self.assertEqual(len(FI.eigen_screen(f, ["a", "b"], [math.inf, math.inf])[2]), 1)

    def test_a_parameter_without_information(self):
        f = np.diag([1.0, 0.0])
        self.assertIsNone(FI.covariance(f))
        self.assertEqual(len(FI.eigen_screen(f, ["a", "b"], [math.inf, math.inf])[2]), 1)

    def test_an_axis_wider_than_the_box_stays_flat(self):
        f = np.diag([1.0, 1e-12])                  # b has the error 1e6
        self.assertEqual(FI.eigen_screen(f, ["a", "b"], [100.0, 1e8])[2], [])
        for span in (1e3, 1e6):
            self.assertEqual(len(FI.eigen_screen(f, ["a", "b"], [100.0, span])[2]), 1)

    def test_an_ordinary_matrix_is_screened_as_before(self):
        f = np.array([[4.0, 1.0], [1.0, 3.0]])
        cond, eig, _, _ = FI.eigen_screen(f, ["a", "b"], [100.0, 100.0])
        want = np.linalg.eigvalsh(f)
        self.assertEqual([e["eigenvalue"] for e in eig], want.tolist())
        self.assertEqual(cond, want[1] / want[0])
        self.assertNotIn("axes", eig[0])

    def test_negative_control_eigenvalues_of_the_raw_matrix(self):
        """The rule before the fix, applied to the same matrix, calls it degenerate in TeV and not in GeV."""
        def ratio(unit):
            ev = np.linalg.eigvalsh(information(unit))
            return ev[0] / ev[-1]
        self.assertLess(ratio("TeV"), FI.DEGENERATE_EIG)
        self.assertGreater(ratio("MeV"), FI.DEGENERATE_EIG)


if __name__ == "__main__":
    unittest.main()
