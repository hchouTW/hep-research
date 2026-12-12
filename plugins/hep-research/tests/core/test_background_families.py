"""core/stats/background_families.py (hep-statistics MOD-3): oracle tests of the shared background families, the
nesting rules, the fits and the spurious-signal rows. Tolerances fixed in advance (stated per test). All inputs
SYNTHETIC.

Oracles:
- bin integrals: the Gauss-Legendre sums equal the analytic integrals of an exponential and a power law (1e-12
  relative) and are exact for a Bernstein polynomial (1e-12);
- tail_extrapolation.py and discrete_profile.py use these functions (the same objects; the discrete_profile forms
  equal the formulas of FORK, bit for bit);
- nesting: the embedding of a smaller function in the next order gives the same bin means (1e-12 relative for the
  log-linear families and the Bernstein degree elevation; exp-sum within exp(-20));
- fits: on an Asimov spectrum of an exponential the fit returns the truth (1e-6 relative) and the yield error
  equals the inverse Fisher information (1e-3 relative); a function fitted to its own Asimov spectrum has a spurious
  signal below 1e-3 of its data error; with a template variance c times the template, the template MC error of the
  yield is sqrt(c) times its data error (the Fisher identity at an Asimov point, 1e-3);
- tests: the F-test and Wilks p-values equal scipy.stats f.sf and chi2.sf (1e-10).
Negative: exp-sum orders are irregular (not tested asymptotically); different families are not nested; a dijet
without sqrt_s and a power law at x <= 0 are rejected.
"""
import importlib.util
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    np = None

EDGES = [100.0 + 2.0 * i for i in range(41)]          # 40 bins over [100, 180]


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"mod3_core_{name}", ROOT / "skills" / "hep-statistics" / "scripts"
                                                  / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Families(unittest.TestCase):
    def setUp(self):
        from core.stats import background_families as families
        self.families = families

    def test_bin_integrals_are_exact_for_known_shapes(self):
        families = self.families
        m = families.Model({"family": "expo-poly", "order": 1}, EDGES)
        a, b = 6.0, -3.0                        # exp(a + b u), u = (x - 100) / 80
        got = m.background([a, b])
        e = np.asarray(EDGES)
        u = (e - 100.0) / 80.0
        want = 80.0 * math.exp(a) / b * np.diff(np.exp(b * u))
        np.testing.assert_allclose(got, want, rtol=1e-12)
        p = families.Model({"family": "power-law", "order": 1}, EDGES)
        got = p.background([5.0, 4.5])            # exp(5) (x / 100)^-4.5
        want = math.exp(5.0) * 100.0 / (-3.5) * np.diff((e / 100.0) ** -3.5)
        np.testing.assert_allclose(got, want, rtol=1e-12)
        bern = families.Model({"family": "bernstein", "order": 3}, EDGES)
        c = [40.0, 25.0, 10.0, 6.0]
        # the integral of sum c_j B_j3(u) over a bin, by the antiderivative of the polynomial in u
        poly = np.polynomial.Polynomial([0.0])
        for j, cj in enumerate(c):
            poly = poly + cj * math.comb(3, j) * np.polynomial.Polynomial([0, 1]) ** j \
                * np.polynomial.Polynomial([1, -1]) ** (3 - j)
        anti = poly.integ()
        want = 80.0 * np.diff(anti(u))
        np.testing.assert_allclose(bern.background(c), want, rtol=1e-12)

    def test_tools_share_the_implementation(self):
        families = self.families
        te = load_script("tail_extrapolation")
        self.assertIs(te._exp_int, families.exp_integral)
        self.assertIs(te._pow_int, families.pow_integral)
        self.assertIs(te._family, families.tail_family)
        self.assertIs(te._start, families.tail_start)
        dp = load_script("discrete_profile")
        U, X = dp.U, dp.X
        p2, p4 = [4.0, 2.5], [4.0, 3.0, 2.0, 0.5]
        # the formulas of discrete_profile.py at FORK, bit for bit
        self.assertTrue(np.array_equal(dp._exp1(p2), np.exp(p2[0] - p2[1] * U)))
        self.assertTrue(np.array_equal(dp._pow1(p2), np.exp(p2[0]) * (X / 100.0) ** (-abs(p2[1]))))
        self.assertTrue(np.array_equal(dp._exp2(p4), np.exp(p4[0] - p4[1] * U) + np.exp(p4[2] - p4[3] * U)))
        c = np.exp(p4)
        self.assertTrue(np.array_equal(dp._bern3(p4), c[0] * (1 - U) ** 3 + 3 * c[1] * U * (1 - U) ** 2
                                       + 3 * c[2] * U ** 2 * (1 - U) + c[3] * U ** 3))

    def test_part_3_agrees_with_parts_1_and_2(self):
        # review r1 C5: the general families reproduce the co-located tail and study forms where they overlap
        families = self.families
        from scipy.integrate import quad
        n_tail, lam = 500.0, 0.03                       # N lam exp(-lam (x - 100)): exp(t0 + t1 u), u = (x - 100) / 80
        m = families.Model({"family": "expo-poly", "order": 1}, EDGES)
        got = m.background([math.log(n_tail * lam), -lam * 80.0])
        want = [families.exp_integral(n_tail, lam, 100.0, a, b) for a, b in zip(EDGES, EDGES[1:])]
        np.testing.assert_allclose(got, want, rtol=1e-12)
        p = [math.log(40.0), math.log(25.0), math.log(10.0), math.log(6.0)]   # dp_bern3: coefficients exp(p)
        bern = families.Model({"family": "bernstein", "order": 3}, EDGES)
        got = bern.background([math.exp(v) for v in p])
        want = [quad(lambda x: float(families.dp_bern3(p, (x - 100.0) / 80.0)), a, b, epsabs=0, epsrel=1e-13)[0]
                for a, b in zip(EDGES, EDGES[1:])]
        np.testing.assert_allclose(got, want, rtol=1e-11)
        # power law (review r2 N13): N (g - 1) / x0 (x / x0)^-g = exp(t0 - t1 L), L = ln(x / 100), x0 = 100
        n_pow, g = 800.0, 4.5
        pl = families.Model({"family": "power-law", "order": 1}, EDGES)
        got = pl.background([math.log(n_pow * (g - 1) / 100.0), g])
        want = [families.pow_integral(n_pow, g, 100.0, a, b) for a, b in zip(EDGES, EDGES[1:])]
        np.testing.assert_allclose(got, want, rtol=1e-12)
        # dp_exp1 = expo-poly-1 with (t0, t1) = (p0, -p1); dp_exp2 = exp-sum-2 with the same parameters
        e1, e2 = [4.0, 2.5], [4.0, 3.0, 2.0, 0.5]
        for spec, th, form, pp in ((("expo-poly", 1), [e1[0], -e1[1]], families.dp_exp1, e1),
                                   (("exp-sum", 2), e2, families.dp_exp2, e2)):
            m = families.Model({"family": spec[0], "order": spec[1]}, EDGES)
            want = [quad(lambda x: float(form(pp, (x - 100.0) / 80.0)), a, b, epsabs=0, epsrel=1e-13)[0]
                    for a, b in zip(EDGES, EDGES[1:])]
            np.testing.assert_allclose(m.background(th), want, rtol=1e-11, err_msg=spec[0])

    def test_nesting_and_embedding(self):
        families = self.families
        f = lambda fam, k: {"family": fam, "order": k}  # noqa: E731
        self.assertEqual(families.nesting(f("bernstein", 2), f("bernstein", 3)), "regular")
        self.assertEqual(families.nesting(f("dijet", 1), f("dijet", 2)), "regular")
        self.assertEqual(families.nesting(f("exp-sum", 1), f("exp-sum", 2)), "irregular")
        self.assertEqual(families.nesting(f("expo-poly", 1), f("expo-poly", 3)), "none")
        self.assertEqual(families.nesting(f("expo-poly", 2), f("power-law", 3)), "none")
        cases = [(f("expo-poly", 2), [5.0, -2.0, 0.4]), (f("power-law", 1), [5.0, 4.0]),
                 (f("dijet", 1), [3.0, 8.0, 4.5]), (f("ua2", 2), [3.0, 4.0, 2.0]),
                 (f("bernstein", 3), [40.0, 25.0, 10.0, 6.0])]
        for small, th in cases:
            large = {"family": small["family"], "order": small["order"] + 1}
            ms, ml = families.Model(small, EDGES, 1000.0), families.Model(large, EDGES, 1000.0)
            np.testing.assert_allclose(ml.background(families.embed(small, th, large)), ms.background(th), rtol=1e-12,
                                       err_msg=families.label(small))
        ms, ml = families.Model(f("exp-sum", 1), EDGES), families.Model(f("exp-sum", 2), EDGES)
        th = [5.0, 3.0]
        np.testing.assert_allclose(ml.background(families.embed(f("exp-sum", 1), th, f("exp-sum", 2))),
                                   ms.background(th), rtol=3e-9)

    def test_rejected_specifications(self):
        families = self.families
        for spec in ({"family": "spline", "order": 1}, {"family": "dijet", "order": 4}, {"family": "bernstein"},
                     {"family": "expo-poly", "order": True}, {"family": "landau", "order": 1}):
            with self.assertRaises(families.FamilyError, msg=str(spec)):
                families.Model(spec, EDGES, 1000.0)
        with self.assertRaises(families.FamilyError):
            families.Model({"family": "dijet", "order": 1}, EDGES)                     # no sqrt_s
        with self.assertRaises(families.FamilyError):
            families.Model({"family": "dijet", "order": 1}, EDGES, 150.0)              # sqrt_s inside the range
        with self.assertRaises(families.FamilyError):
            families.Model({"family": "power-law", "order": 1}, [-1.0, 0.0, 1.0, 2.0])

    def test_fit_returns_the_truth_and_the_fisher_error(self):
        families = self.families
        m = families.Model({"family": "expo-poly", "order": 1}, EDGES)
        truth = [7.0, -2.5]
        asimov = m.background(truth)
        r = families.fit(m, asimov)
        self.assertTrue(r["converged"], r["verdict"])
        np.testing.assert_allclose(r["theta"], truth, rtol=1e-6)
        m.signal = families.signal_template(EDGES, 140.0, 2.0)
        r = families.fit(m, asimov, "free")
        self.assertTrue(r["converged"], r["verdict"])
        self.assertLess(abs(r["mu"]), 1e-4)
        z = np.array(r["x"])

        def nu(v):
            return m.means(v[:-1], v[-1])
        jac = np.array([(nu(z + d) - nu(z - d)) / (2 * d.max()) for d in np.eye(3) * 1e-6])
        fisher = (jac / nu(z)) @ jac.T
        self.assertAlmostEqual(math.sqrt(r["cov"][-1, -1]) / math.sqrt(np.linalg.inv(fisher)[-1, -1]), 1.0,
                               delta=1e-3)

    def test_yield_scan_on_own_asimov_and_the_mc_error_identity(self):
        families = self.families
        spec = {"family": "dijet", "order": 1}
        m = families.Model(spec, EDGES, 1000.0)
        template = m.background([math.log(5e-4), 9.0, 4.5])
        scan = families.yield_scan(spec, EDGES, template, [120.0, 140.0, 160.0], 2.0, 1000.0, 0.04 * template)
        self.assertEqual(scan["failed_masses"], [])
        for row in scan["rows"]:
            self.assertLess(abs(row["yield"]), 1e-3 * row["error_data"])
            self.assertAlmostEqual(row["error_mc"] / row["error_data"], 0.2, delta=2e-4)
        scan = families.yield_scan(spec, EDGES, template, [140.0], 2.0, 1000.0, None)
        self.assertEqual(scan["rows"][0]["error_mc"], 0.0)

    def test_tests_equal_scipy(self):
        families = self.families
        from scipy import stats
        r = families.f_test(60.0, 48.0, 3, 4, 40)
        f = (60.0 - 48.0) / (48.0 / 36)
        self.assertAlmostEqual(r["statistic"], f, places=12)
        self.assertAlmostEqual(r["p_value"], float(stats.f.sf(f, 1, 36)), places=10)
        w = families.wilks(60.0, 48.0, 3, 5)
        self.assertAlmostEqual(w["p_value"], float(stats.chi2.sf(12.0, 2)), places=10)

    def test_minimum_found(self):
        families = self.families
        ok = {"means": [1.0], "nll": 1.0, "converged": True, "verdict": {"reasons": []}}
        flat = {"means": [1.0], "nll": 1.0, "converged": False, "verdict": {"reasons": ["hessian_singular"]}}
        saddle = {"means": [1.0], "nll": 1.0, "converged": False,
                  "verdict": {"reasons": ["hessian_singular", "hessian_negative_eigenvalue"]}}
        grad = {"means": [1.0], "nll": 1.0, "converged": False, "verdict": {"reasons": ["gradient_not_small"]}}
        self.assertTrue(families.minimum_found(ok))
        self.assertTrue(families.minimum_found(flat))
        self.assertFalse(families.minimum_found(saddle))
        self.assertFalse(families.minimum_found(grad))

    def test_landau_family_fits(self):
        families = self.families
        m = families.Model({"family": "landau", "order": 0}, EDGES)
        truth = [math.log(4000.0), 110.0, math.log(6.0)]
        r = families.fit(m, m.background(truth))
        self.assertTrue(r["converged"], r["verdict"])
        np.testing.assert_allclose(r["theta"], truth, rtol=1e-5)


if __name__ == "__main__":
    unittest.main()
