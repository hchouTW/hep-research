"""core/stats/robust.py (hep-statistics MOD-6): robust likelihoods, errors-in-variables fits, outlier diagnostics.

Four-part set (spec Part B section 7.1; the command line, its applicability conditions and the ledger are tested in
tests/skills/hep_statistics/test_robust_fit.py):
- oracle: the Pearson-York errors-in-variables benchmark (published intercept 5.47991, slope -0.480533, minimum
  chi2 11.8663; York et al. 2004) and an independent implementation of York's 2004 algorithm (estimates and standard
  errors); Deming regression in closed form; the chi2 loss equals weighted least squares; Huber's efficiency 0.95 at
  k = 1.345 (closed form) and the fixed-nu Student-t efficiency by quadrature against a Monte Carlo integral, both
  reached by the n Var of the sandwich at n = 20000 Gaussian points; the standardized residual equals the
  leave-one-out residual for a linear model with known errors; a leave-one-out row equals a direct refit;
- coverage: the calibration studies (docs/dev/hep-statistics-plan/studies/MOD-6/, development record; source
  repository only) run as batch jobs; here only the calibration machinery (determinism, the studentized interval);
- negative benchmarks (where the ordinary chi2 fails): one gross outlier moves the chi2 intercept by more than 3
  standard errors, Huber and Student-t by less than 1; least squares that ignores x errors is attenuated by the
  reliability ratio (regression dilution), the errors-in-variables fit is not; the maximum-likelihood shared scale
  with profiled x is about half the truth (Neyman-Scott) while chi2 / ndf is about 1; a nonlinear errors-in-variables
  fit is biased at order sigma_x^2 and the toys measure it, and its Hessian error is too small (a demonstration, not
  evidence: its thresholds 3.0 and 1.5 were set after seeing the observed values 3.6 and 2.7 at the fixed seed; not an
  acceptance test);
- fault injection (section 7.4): a degenerate design is not converged; equal clusters give two minima flagged as not
  unique.
Scale and parameterization (section 7.3 amplitude scaling and the brief): y and sigma times c = 1e-12 or 1e12 scale
the amplitudes by c and leave shape parameters and the objective unchanged; a peak of width 5e-6 at mean 1000 fits
under every loss, and the same data with x mapped to (x - 1000) 1e6 give the transformed estimates; amplitude 1e15
with a slope of 1e-6 fits. All inputs SYNTHETIC.
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    import scipy  # noqa: F401
    from core.stats import robust as R
except ImportError:  # pragma: no cover
    np = None

PY_X = [0.0, 0.9, 1.8, 2.6, 3.3, 4.4, 5.2, 6.1, 6.5, 7.4]
PY_Y = [5.9, 5.4, 4.4, 4.6, 3.5, 3.7, 2.8, 2.8, 2.4, 1.5]
PY_WEIGHT_X = [1000.0, 1000.0, 500.0, 800.0, 200.0, 80.0, 60.0, 20.0, 1.8, 1.0]
PY_WEIGHT_Y = [1.0, 1.8, 4.0, 8.0, 20.0, 20.0, 70.0, 70.0, 100.0, 500.0]


def york(x, y, weight_x, weight_y, b=-0.5, iterations=200):
    """York, Evensen, Lopez Martinez and De Basabe Delgado (2004), Am. J. Phys. 72, 367, Section III (r = 0)."""
    for _ in range(iterations):
        w = weight_x * weight_y / (weight_x + b * b * weight_y)
        xb, yb = np.sum(w * x) / np.sum(w), np.sum(w * y) / np.sum(w)
        u, v = x - xb, y - yb
        beta = w * (u / weight_y + b * v / weight_x)
        b = np.sum(w * beta * v) / np.sum(w * beta * u)
    a = yb - b * xb
    xa = xb + beta
    xm = np.sum(w * xa) / np.sum(w)
    sb = math.sqrt(1.0 / np.sum(w * (xa - xm) ** 2))
    sa = math.sqrt(1.0 / np.sum(w) + xm * xm * sb * sb)
    return a, b, sa, sb


def line(x0=0.5):
    return R.Model("polynomial", order=1, x0=x0)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ErrorsInVariablesOracles(unittest.TestCase):
    def setUp(self):
        self.x, self.y = np.array(PY_X), np.array(PY_Y)
        self.sx, self.sy = 1 / np.sqrt(PY_WEIGHT_X), 1 / np.sqrt(PY_WEIGHT_Y)

    def test_pearson_york_published_values(self):
        res = R.eiv_fit(R.Model("polynomial", order=1), self.x, self.y, self.sx, self.sy)
        self.assertTrue(res["converged"])
        self.assertAlmostEqual(res["theta"][0], 5.47991, delta=1e-5)
        self.assertAlmostEqual(res["theta"][1], -0.480533, delta=1e-6)
        self.assertAlmostEqual(res["chi2"], 11.8663, delta=1e-4)
        self.assertEqual(res["ndf"], 8)

    def test_york_2004_algorithm(self):
        a, b, sa, sb = york(self.x, self.y, np.array(PY_WEIGHT_X), np.array(PY_WEIGHT_Y))
        res = R.eiv_fit(R.Model("polynomial", order=1), self.x, self.y, self.sx, self.sy)
        np.testing.assert_allclose(res["theta"], [a, b], rtol=1e-8)
        np.testing.assert_allclose(res["se"], [sa, sb], rtol=1e-6)

    def test_deming_closed_form(self):
        rng = np.random.default_rng(1)
        xi = np.linspace(0, 10, 40)
        sx, sy = 0.3, 0.6
        x, y = xi + sx * rng.standard_normal(40), 1.0 + 0.8 * xi + sy * rng.standard_normal(40)
        delta = sy ** 2 / sx ** 2
        sxx, syy = np.var(x), np.var(y)
        sxy = np.mean((x - x.mean()) * (y - y.mean()))
        b = (syy - delta * sxx + math.sqrt((syy - delta * sxx) ** 2 + 4 * delta * sxy ** 2)) / (2 * sxy)
        a = y.mean() - b * x.mean()
        res = R.eiv_fit(R.Model("polynomial", order=1), x, y, np.full(40, sx), np.full(40, sy))
        np.testing.assert_allclose(res["theta"], [a, b], rtol=1e-8)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class LossOracles(unittest.TestCase):
    def test_gauss_equals_weighted_least_squares(self):
        rng = np.random.default_rng(2)
        x = np.linspace(-1, 2, 25)
        s = 0.5 + rng.random(25)
        y = 1 - x + 0.3 * x ** 2 + s * rng.standard_normal(25)
        m = R.Model("polynomial", order=2)
        res = R.fit(m, x, y, s, "gauss")
        a = np.vander(x, 3, increasing=True) / s[:, None]
        coef, *_ = np.linalg.lstsq(a, y / s, rcond=None)
        np.testing.assert_allclose(res["theta"], coef, rtol=1e-9, atol=1e-12)
        np.testing.assert_allclose(res["approx_cov"], np.linalg.inv(a.T @ a), rtol=1e-8)

    def test_huber_efficiency_closed_form(self):
        self.assertAlmostEqual(R.huber_efficiency(1.345), 0.950, delta=5e-4)
        self.assertGreater(R.huber_efficiency(3.0), 0.99)

    def test_student_t_efficiency_quadrature_equals_monte_carlo(self):
        z = np.random.default_rng(3).standard_normal(2_000_000)
        for nu in (1.0, 4.0, 10.0):
            p = (nu + 1) * z / (nu + z * z)
            dp = (nu + 1) * (nu - z * z) / (nu + z * z) ** 2
            mc = dp.mean() ** 2 / (p * p).mean()
            self.assertAlmostEqual(R.student_t_efficiency(nu), mc, delta=3e-3, msg=nu)
        self.assertAlmostEqual(R.student_t_efficiency(4.0), 0.9259, delta=2e-4)

    def test_sandwich_reaches_the_asymptotic_efficiency(self):
        n = 20000
        y = np.random.default_rng(4).standard_normal(n)
        m = R.Model("polynomial", order=0)
        hub = R.fit(m, np.zeros(n), y, np.ones(n), "huber")
        self.assertAlmostEqual(n * hub["se"][0] ** 2, 1 / R.huber_efficiency(1.345), delta=0.03)
        t4 = R.fit(m, np.zeros(n), y, np.ones(n), "student-t", nu=4.0)
        self.assertAlmostEqual(n * t4["cov"]["sandwich"][0, 0], 1 / R.student_t_efficiency(4.0), delta=0.03)
        # the model-based (Fisher) covariance of the t likelihood is (nu + 3) / (nu + 1) / n: misspecified here
        self.assertAlmostEqual(n * t4["se"][0] ** 2, 7 / 5, delta=1e-9)

    def test_scipy_losses_have_the_same_minimizer(self):
        rng = np.random.default_rng(5)
        x = np.linspace(0, 1, 30)
        y = 1 + 2 * x + rng.standard_t(2, 30)
        m = R.Model("polynomial", order=1)
        for loss in ("huber", "student-t"):
            res = R.fit(m, x, y, np.ones(30), loss)
            g = res["cov"]["grad"]
            # the scale-free measure: EDM ~1e-17 here; the absolute gradient depends on where the solver stops
            # (3.8e-8 on EL9, 1.2e-7 on the CI runner for student-t), so it gets a looser bound
            self.assertLess(res["cov"]["edm"], 1e-12, loss)
            self.assertLess(float(np.max(np.abs(g))), 1e-6, loss)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class OutlierOracles(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(6)
        self.x = np.linspace(0, 1, 30)
        self.y = 1 + 2 * (self.x - 0.5) + rng.standard_normal(30)
        self.y[7] += 12.0
        self.s = np.ones(30)
        self.m = line()

    def test_standardized_equals_leave_one_out_for_a_linear_gauss_fit(self):
        res = R.fit(self.m, self.x, self.y, self.s, "gauss")
        d = R.outliers(self.m, self.x, self.y, self.s, res)
        std = [p["standardized_residual"] for p in d["points"]]
        loo = [p["deleted_residual"] for p in d["points"]]
        np.testing.assert_allclose(std, loo, rtol=1e-7)
        p_values = [p["p_bonferroni"] for p in d["points"]]
        self.assertEqual(int(np.argmin(p_values)), 7)
        self.assertLess(p_values[7], 1e-20)

    def test_a_row_equals_a_direct_refit(self):
        res = R.fit(self.m, self.x, self.y, self.s, "huber")
        d = R.outliers(self.m, self.x, self.y, self.s, res, loss="huber")
        keep = np.arange(30) != 7
        direct = R.fit(self.m, self.x[keep], self.y[keep], self.s[keep], "huber")
        shift = (res["theta"] - direct["theta"]) / res["se"]
        np.testing.assert_allclose(d["points"][7]["parameter_shift_in_se"], shift, rtol=1e-6, atol=1e-9)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ChiSquareFails(unittest.TestCase):
    def test_one_gross_outlier(self):
        rng = np.random.default_rng(7)
        x = np.linspace(0, 1, 30)
        clean = 1 + 2 * (x - 0.5) + rng.standard_normal(30)
        dirty = clean.copy()
        dirty[3] += 25.0
        m, s = line(), np.ones(30)
        ref = R.fit(m, x, clean, s, "gauss")
        ls = R.fit(m, x, dirty, s, "gauss")
        self.assertGreater(abs(ls["theta"][0] - ref["theta"][0]) / ref["se"][0], 3.0)
        for loss in ("huber", "student-t"):
            rob = R.fit(m, x, dirty, s, loss)
            self.assertLess(abs(rob["theta"][0] - ref["theta"][0]) / ref["se"][0], 1.0, loss)
            self.assertLess(abs(rob["theta"][1] - ref["theta"][1]) / ref["se"][1], 1.0, loss)

    def test_agreement_without_outliers(self):
        rng = np.random.default_rng(8)
        x = np.linspace(0, 1, 40)
        y = 1 + 2 * (x - 0.5) + rng.standard_normal(40)
        m, s = line(), np.ones(40)
        ls = R.fit(m, x, y, s, "gauss")
        for loss in ("huber", "student-t"):
            rob = R.fit(m, x, y, s, loss)
            self.assertLess(float(np.max(np.abs(rob["theta"] - ls["theta"]) / ls["se"])), 0.5, loss)

    def test_regression_dilution_and_the_errors_in_variables_fit(self):
        rng = np.random.default_rng(9)
        n, b, sx, sy = 50, 2.0, 0.5, 0.2
        xi = np.linspace(-1.5, 1.5, n)
        lam = np.var(xi) / (np.var(xi) + sx ** 2)          # reliability ratio
        ols, eiv = [], []
        m = R.Model("polynomial", order=1)
        for _ in range(40):
            x, y = xi + sx * rng.standard_normal(n), b * xi + sy * rng.standard_normal(n)
            ols.append(R.fit(m, x, y, np.full(n, sy), "gauss")["theta"][1])
            eiv.append(R.eiv_fit(m, x, y, np.full(n, sx), np.full(n, sy))["theta"][1])
        ols, eiv = np.array(ols), np.array(eiv)
        self.assertLess(abs(ols.mean() - lam * b), 4 * ols.std() / math.sqrt(40) + 0.02)
        self.assertGreater(abs(ols.mean() - b), 0.3)
        self.assertLess(abs(eiv.mean() - b), 4 * eiv.std() / math.sqrt(40))

    def test_neyman_scott_shared_scale(self):
        rng = np.random.default_rng(10)
        n = 60
        xi = np.linspace(0, 5, n)
        m = R.Model("polynomial", order=1)
        mle, per_ndf = [], []
        for _ in range(30):
            x, y = xi + rng.standard_normal(n), 1 + xi + rng.standard_normal(n)
            res = R.eiv_fit(m, x, y, np.ones(n), np.ones(n))
            mle.append(R.neyman_scott_scale_mle(res["chi2"], n))
            per_ndf.append(res["chi2"] / res["ndf"])
        self.assertAlmostEqual(np.mean(mle), (n - 2) / (2 * n), delta=0.06)
        self.assertAlmostEqual(np.mean(per_ndf), 1.0, delta=0.1)

    def test_nonlinear_errors_in_variables_bias_is_measured_by_toys(self):
        m = R.Model("exponential")
        n = 40
        xe = np.linspace(0, 2, n)
        sx, sy = np.full(n, 0.5), np.full(n, 0.02)
        rng = np.random.default_rng(11)
        x, y = xe + sx * rng.standard_normal(n), m.f([10.0, 2.0], xe) + sy * rng.standard_normal(n)
        res = R.eiv_fit(m, x, y, sx, sy)
        cal = R.eiv_calibrate(m, x, sx, sy, res, n_toys=300, seed=12)
        self.assertEqual(cal["n_failed"], 0)
        z = [abs(b) / e for b, e in zip(cal["bias"], cal["bias_error"])]
        # demonstration, not evidence: the thresholds 3.0 and 1.5 were set after seeing the observed values at this seed
        self.assertGreater(max(z), 3.0, cal)          # fixed seed: 3.6 (one-sided p about 2e-4)
        # and the Hessian error of the amplitude is far too small (Wilks not assumed): toy sd / se 2.7
        self.assertGreater(cal["sd_over_se"][0], 1.5, cal)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class FaultInjection(unittest.TestCase):
    def test_degenerate_design_is_not_converged(self):
        y = np.random.default_rng(13).standard_normal(10)
        for loss in ("gauss", "huber", "student-t"):
            res = R.fit(line(), np.ones(10), y, np.ones(10), loss)
            self.assertFalse(res["converged"], loss)

    def test_two_equal_clusters_are_two_minima(self):
        e = np.random.default_rng(14).standard_normal(10) * 0.3
        y = np.concatenate([-6 + e, 6 - e])
        res = R.fit(R.Model("polynomial", order=0), np.zeros(20), y, np.ones(20), "student-t", nu=1.0)
        self.assertGreaterEqual(len(res["minima"]), 2)
        self.assertFalse(res["unique_minimum"])


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ScaleAndParameterization(unittest.TestCase):
    def test_amplitude_scaling(self):
        rng = np.random.default_rng(15)
        x = np.linspace(-3, 3, 41)
        m = R.Model("gaussian-peak", background_order=1)
        th = [50.0, 0.3, 0.7, 5.0, 0.4]
        s = np.sqrt(m.f(th, x))
        y = m.f(th, x) + s * rng.standard_t(3, 41)
        base = {loss: R.fit(m, x, y, s, loss, start=th) for loss in R.LOSSES}
        for c in (1e-12, 1e12):
            for loss in R.LOSSES:
                b = base[loss]
                st = [th[0] * c, th[1], th[2], th[3] * c, th[4] * c]
                r = R.fit(m, x, c * y, c * s, loss, start=st)
                self.assertTrue(r["converged"], (c, loss))
                want = b["theta"] * np.array([c, 1, 1, c, c])
                np.testing.assert_allclose(r["theta"], want, rtol=1e-6, err_msg=f"{c} {loss}")
                self.assertAlmostEqual(r["objective"], b["objective"], delta=1e-6 * max(1, b["objective"]))

    def test_narrow_peak_and_its_rescaled_twin(self):
        rng = np.random.default_rng(16)
        x = np.linspace(1000 - 5e-5, 1000 + 5e-5, 61)
        m = R.Model("gaussian-peak", background_order=0, x0=1000.0)
        th = [2e-3, 1000.0, 5e-6, 10.0]
        mu = m.f(th, x)
        s = np.sqrt(mu)
        y = mu + s * rng.standard_normal(61)
        u = (x - 1000.0) * 1e6
        mu_ = R.Model("gaussian-peak", background_order=0)
        for loss in R.LOSSES:
            r = R.fit(m, x, y, s, loss)          # data-driven start
            self.assertTrue(r["converged"], loss)
            self.assertLess(float(np.max(np.abs(r["theta"] - th) / r["se"])), 4.0, loss)
            t = R.fit(mu_, u, y, s, loss)
            self.assertTrue(t["converged"], loss)
            want = [r["theta"][0] * 1e6, (r["theta"][1] - 1000.0) * 1e6, r["theta"][2] * 1e6, r["theta"][3]]
            np.testing.assert_allclose(t["theta"], want, rtol=1e-5, atol=1e-6, err_msg=loss)

    def test_large_and_small_parameters(self):
        rng = np.random.default_rng(17)
        x = np.linspace(0, 2e6, 30)
        m = R.Model("exponential")
        th = [1e15, 1e-6]
        mu = m.f(th, x)
        s = 0.01 * mu
        y = mu + s * rng.standard_normal(30)
        for loss in R.LOSSES:
            r = R.fit(m, x, y, s, loss)
            self.assertTrue(r["converged"], loss)
            np.testing.assert_allclose(r["theta"], th, rtol=0.05, err_msg=loss)

    def test_errors_in_variables_peak_converges(self):
        rng = np.random.default_rng(18)
        xi = np.linspace(-1e-3, 1e-3, 40)
        m = R.Model("gaussian-peak", background_order=0)
        th = [1e-3, 1e-4, 3e-4, 0.5]
        sx, sy = np.full(40, 2e-5), np.full(40, 0.05)
        x, y = xi + sx * rng.standard_normal(40), m.f(th, xi) + sy * rng.standard_normal(40)
        r = R.eiv_fit(m, x, y, sx, sy, start=th)
        self.assertTrue(r["converged"])
        self.assertLess(float(np.max(np.abs(r["theta"] - th) / r["se"])), 4.0)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Calibration(unittest.TestCase):
    def test_studentized_interval(self):
        theta, se = np.array([1.0]), np.array([0.5])
        t = np.linspace(-2, 2, 101)            # (theta* - theta) / se* on a grid, se* = 1
        iv = R.studentized_interval(theta, se, (theta + t)[:, None], np.ones((101, 1)), 0.5)[0]
        q_lo, q_hi = np.quantile(t, [0.25, 0.75])
        self.assertAlmostEqual(iv[0], 1.0 - q_hi * 0.5, places=12)
        self.assertAlmostEqual(iv[1], 1.0 - q_lo * 0.5, places=12)

    def test_deterministic_and_contamination_draws(self):
        rng = np.random.default_rng(19)
        x = np.linspace(0, 1, 30)
        y = 1 + 2 * (x - 0.5) + rng.standard_normal(30)
        m = line()
        res = R.fit(m, x, y, np.ones(30), "huber")
        cont = R.check_contamination({"kind": "mixture", "fraction": 0.1, "width": 10.0})
        a = R.calibrate(m, x, np.ones(30), res, cont, loss="huber", n_toys=40, seed=5)
        b = R.calibrate(m, x, np.ones(30), res, cont, loss="huber", n_toys=40, seed=5)
        self.assertEqual(a, b)
        e = R.draw_errors(np.random.default_rng(1), cont, 200000)
        self.assertAlmostEqual(float(np.mean(np.abs(e) > 5)), 0.1 * math.erfc(5 / 10 / math.sqrt(2)), delta=0.003)
        for bad in ({"kind": "mixture", "fraction": 0.6, "width": 3}, {"kind": "student-t"}, {"kind": "x"},
                    {"kind": "gaussian", "nu": 3}):
            with self.assertRaises(R.RobustError):
                R.check_contamination(bad)


if __name__ == "__main__":
    unittest.main()
