"""core/stats/nonparametric.py and core/stats/spurious_signal.py (hep-statistics MOD-5): oracle tests and negative
benchmarks of the smoothers. Tolerances fixed in advance (stated per test). All inputs SYNTHETIC.

Oracles:
- the restricted likelihood of the GP equals the simulator calibration's (core/simcal/vmodel_infer.py Objective.nll),
  which this module reuses for the hyperparameter posterior (1e-9 relative);
- with a vanishing kernel the GLS signal yield equals weighted least squares (1e-6 relative);
- the background mean satisfies the kriging identity m = y - mu s - V Sigma^-1 (y - X b) (1e-8);
- the posterior-grid mixture equals an independent loop over the grid (law of total variance, 1e-10), and a
  one-point grid gives the result at that point;
- the P-spline penalized part is orthogonal to straight lines (its null space is in the trend; 1e-8);
- the KDE of N(0, 1) has expectation N(0, 1 + h^2) at 0 (within 4 standard errors of the estimate); the reflected
  estimate integrates to 1 on the support, the unreflected one to the analytic mass inside;
- the spurious-signal verdict follows the declared threshold (exact arithmetic).
Negative benchmarks: the boundary bias of the unreflected KDE of a uniform density (E f(0) = 1/2 exactly, measured
within 4 standard errors); oversmoothing (h = 1 on N(0, 1): exact relative bias at the peak -29%, the bias estimate
flags it, Silverman's bandwidth does not); absorption: hyperparameters fitted on data containing the signal
without its column (and without the length bound) collapse the length scale toward the signal width and inflate the
yield error (> 1.3x; the signal column is the effective guard, the length bound alone changes nothing measurable when
the column is in the fit; this benchmark replaced a ">2x from the length bound alone" benchmark that failed, after
the outputs of the login-node exploration were seen, review r1 N2); a background feature at the signal scale gives a spurious signal above a 20% threshold; a two-point
hyperparameter grid is reported unresolved.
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
except ImportError:  # pragma: no cover
    np = None

from core.stats import spurious_signal as SS  # noqa: E402

EDGES = [100.0 + 1.5 * i for i in range(41)]          # 40 bins over [100, 160]


def background(edges=EDGES, norm=150.0):
    """A dijet-like falling shape (outside the log-quadratic reference family): norm (1 - z)^5 / z^3, z = x / 300."""
    c = [0.5 * (a + b) for a, b in zip(edges, edges[1:])]
    return [norm * (1 - x / 300.0) ** 5 / (x / 300.0) ** 3 for x in c]


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Engine(unittest.TestCase):
    def setUp(self):
        from core.stats import nonparametric as NP
        self.NP = NP

    def test_restricted_likelihood_equals_simcal_objective(self):
        NP = self.NP
        from core.simcal import vmodel_infer as VI
        spec = NP.Spectrum(EDGES, background(), kind="counts")
        model = NP.build_model("gp", spec, NP.Settings(), {"mass": 130.0, "width": 2.0})
        for theta in ([math.log(50.0), math.log(8.0)], [math.log(5.0), math.log(30.0)]):
            K = model.K(theta)
            mine = NP.restricted(model.y, model.V + K, model.X)["nll"]
            comp = {"z": model.x, "rows": np.arange(spec.n), "f_scale": model.scale, "bounds": tuple(model.length_range)}
            ref = VI.Objective(model.y, model.V, [comp], np.zeros_like(model.V), model.X).nll(theta)
            self.assertAlmostEqual(mine, ref, delta=1e-9 * abs(ref))

    def test_vanishing_kernel_gives_weighted_least_squares(self):
        NP = self.NP
        rng = np.random.default_rng(3)
        b = np.asarray(background())
        s = NP.gaussian_template(EDGES, 130.0, 2.0)
        y = rng.poisson(b + 200 * s).astype(float)
        spec = NP.Spectrum(EDGES, y.tolist(), (b + 200 * s).tolist(), kind="values")
        model = NP.build_model("gp", spec, NP.Settings(reference="none"), {"mass": 130.0, "width": 2.0})
        r = model.at([math.log(1e-8), math.log(10.0)])
        w = 1.0 / np.diag(model.V)
        coef = np.linalg.lstsq(model.X * np.sqrt(w)[:, None], y * np.sqrt(w), rcond=None)[0]
        self.assertAlmostEqual(float(r["b"][-1]), float(coef[-1]), delta=1e-6 * abs(coef[-1]))

    def test_kriging_identity_of_the_background_mean(self):
        NP = self.NP
        rng = np.random.default_rng(4)
        b = np.asarray(background())
        s = NP.gaussian_template(EDGES, 130.0, 2.0)
        y = rng.poisson(b + 150 * s).astype(float)
        spec = NP.Spectrum(EDGES, y.tolist(), np.maximum(y, 1).tolist(), kind="values")
        for method in ("gp", "spline"):
            model = NP.build_model(method, spec, NP.Settings(reference="none"), {"mass": 130.0, "width": 2.0})
            theta = [math.log(40.0), math.log(9.0)] if method == "gp" else [math.log(30.0)]
            r = model.at(theta)
            from scipy import linalg
            Sigma = model.V + model.K(theta)
            res = y - model.X @ r["b"]
            expect = y - r["b"][-1] * s - model.V @ linalg.solve(Sigma, res)
            np.testing.assert_allclose(r["mean"], expect, atol=1e-8 * float(np.max(np.abs(y))))

    def test_reference_scaling_is_the_kernel_r_r_k(self):
        # background = r (trend + g): the scaled fit equals the unscaled GLS with kernel r_i r_j K_ij and columns r F
        NP = self.NP
        from scipy import linalg
        rng = np.random.default_rng(9)
        b = np.asarray(background())
        s = NP.gaussian_template(EDGES, 130.0, 2.0)
        y = rng.poisson(b + 150 * s).astype(float)
        spec = NP.Spectrum(EDGES, y.tolist(), np.maximum(y, 1).tolist(), kind="values")
        model = NP.build_model("gp", spec, NP.Settings(), {"mass": 130.0, "width": 2.0})
        theta = [math.log(0.05), math.log(10.0)]
        r = model.at(theta)
        R = model.r
        Xo = model.X * R[:, None]
        Sig = np.diag(np.maximum(y, 1)) + np.outer(R, R) * model.K(theta)
        A = Xo.T @ linalg.solve(Sig, Xo)
        coef = linalg.solve(A, Xo.T @ linalg.solve(Sig, y))
        self.assertAlmostEqual(float(r["b"][-1]), float(coef[-1]), delta=1e-7 * abs(coef[-1]))
        self.assertGreater(float(np.min(R)), 0.0)

    def test_grid_mixture_is_the_law_of_total_variance(self):
        NP = self.NP
        rng = np.random.default_rng(5)
        b = np.asarray(background())
        s = NP.gaussian_template(EDGES, 130.0, 2.0)
        y = rng.poisson(b + 150 * s).astype(float)
        spec = NP.Spectrum(EDGES, y.tolist(), np.maximum(y, 1).tolist(), kind="values")
        model = NP.build_model("gp", spec, NP.Settings(), {"mass": 130.0, "width": 2.0})
        grid = model.grid(7)
        mix = NP._mixture(model, grid, True)
        mus, vs, ws = [], [], []
        for w, t in zip(grid["weights"], grid["thetas"]):
            if w > 1e-12:
                r = model.at(t)
                mus.append(float(r["b"][-1]))
                vs.append(float(r["cov_b"][-1, -1]))
                ws.append(w)
        ws = np.asarray(ws) / np.sum(ws)
        mean = float(ws @ mus)
        total = float(ws @ vs + ws @ (np.asarray(mus) - mean) ** 2)
        self.assertAlmostEqual(mix["mu"], mean, delta=1e-10 * abs(mean))
        self.assertAlmostEqual(mix["var_within"] + mix["var_between"], total, delta=1e-10 * total)
        one = {"thetas": grid["mode"][None, :], "weights": np.array([1.0])}
        m1 = NP._mixture(model, one, True)
        r0 = model.at(grid["mode"])
        self.assertAlmostEqual(m1["mu"], float(r0["b"][-1]), delta=1e-10)
        self.assertEqual(m1["var_between"], 0.0)

    def test_hyperparameter_uncertainty_is_propagated(self):
        NP = self.NP
        rng = np.random.default_rng(6)
        b = np.asarray(background())
        s = NP.gaussian_template(EDGES, 130.0, 2.0)
        y = rng.poisson(b + 150 * s).astype(float)
        res = NP.fit(NP.Spectrum(EDGES, y.tolist()), "gp", {"mass": 130.0, "width": 2.0})
        sg = res["signal"]
        self.assertGreater(sg["error_between"], 0.0)
        self.assertAlmostEqual(sg["error"], math.hypot(sg["error_within"], sg["error_between"]), delta=1e-12)
        self.assertTrue(res["hyperparameters"]["resolved"])
        self.assertGreater(res["hyperparameters"]["quantiles"]["length"][0], 6.0 - 1e-9)  # >= 3 widths

    def test_pspline_penalized_part_is_orthogonal_to_lines(self):
        NP = self.NP
        spec = NP.Spectrum(EDGES, background(), kind="counts")
        Z, m = NP.pspline_basis(spec, 4.0)
        from scipy.interpolate import BSpline
        step = spec.width / m
        t = np.r_[[spec.lo - step * i for i in range(3, 0, -1)], spec.lo + step * np.arange(m + 1),
                  [spec.hi + step * i for i in range(1, 4)]]
        B = BSpline.design_matrix(np.asarray(spec.centers), t, 3).toarray()
        lin = np.column_stack([np.ones(B.shape[1]), np.arange(B.shape[1])])
        # Z = B U+ diag(e^-1/2) c: U+ is orthogonal to the null space (straight lines in the coefficients)
        coef = np.linalg.lstsq(B, Z, rcond=None)[0]
        self.assertLess(float(np.max(np.abs(lin.T @ coef))), 1e-8 * float(np.max(np.abs(coef))) * B.shape[1])
        self.assertAlmostEqual(float(np.mean(np.einsum("ij,ij->i", Z, Z))), 1.0, delta=1e-12)

    def test_gaussian_template_is_the_binned_normal(self):
        from scipy import stats
        s = self.NP.gaussian_template(EDGES, 130.0, 2.0)
        np.testing.assert_allclose(s, np.diff(stats.norm.cdf(EDGES, 130.0, 2.0)), atol=1e-14)

    def test_unresolved_grid_is_reported(self):
        NP = self.NP
        spec = NP.Spectrum(EDGES, background(), kind="counts")
        model = NP.build_model("gp", spec, NP.Settings(), {"mass": 130.0, "width": 2.0})
        self.assertFalse(model.grid(2)["resolved"])


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SpuriousAndAbsorption(unittest.TestCase):
    def setUp(self):
        from core.stats import nonparametric as NP
        self.NP = NP

    def scan(self, y, method="gp", settings=None, masses=None):
        NP = self.NP
        spec = NP.Spectrum(EDGES, y, background(), kind="values")
        return NP.yield_scan(spec, method, masses or [112.0 + 4 * i for i in range(10)], 2.0,
                             settings or NP.Settings(), background())

    def test_smooth_background_has_small_spurious_signal(self):
        # acceptance part (fast, Asimov): |S_spur| below 20% of the data error for both smoothers
        for method in ("gp", "spline"):
            rows = self.scan(background(), method)["rows"]
            rec = SS.verdict(rows, {"kind": "fraction-of-data-error", "value": 0.2})
            self.assertEqual(rec["verdict"], "below-threshold", (method, rec))

    def test_injected_asimov_signal_is_recovered_up_to_the_spurious_signal(self):
        NP = self.NP
        b = np.asarray(background())
        s = NP.gaussian_template(EDGES, 130.0, 2.0)
        spur = [r for r in self.scan(background(), "gp", masses=[130.0])["rows"]][0]["yield"]
        y = b + 300.0 * s
        res = NP.fit(NP.Spectrum(EDGES, y.tolist(), b.tolist(), kind="values"), "gp", {"mass": 130.0, "width": 2.0})
        self.assertLess(abs(res["signal"]["yield"] - 300.0 - spur), 0.01 * 300.0)

    def test_background_feature_at_the_signal_scale_is_a_large_spurious_signal(self):
        NP = self.NP
        b = np.asarray(background())
        c = 0.5 * (np.asarray(EDGES[1:]) + np.asarray(EDGES[:-1]))
        bumpy = b * (1.0 + 0.06 * np.exp(-0.5 * ((c - 128.0) / 3.0) ** 2))
        rows = self.scan(bumpy.tolist(), "gp", masses=[124.0 + i for i in range(9)])["rows"]
        rec = SS.verdict(rows, {"kind": "fraction-of-data-error", "value": 0.2})
        self.assertEqual(rec["verdict"], "exceeds-threshold", rec)

    def test_hyperparameters_fitted_on_the_signal_absorb_it(self):
        # negative benchmark: the hyperparameters fitted on data containing the signal, without the signal column and
        # without the length bound, collapse to the signal scale; the GP then explains part of the peak (the yield
        # error grows). The safe settings keep the length well above the signal width.
        NP = self.NP
        rng = np.random.default_rng(8)
        b = np.asarray(background())
        s = NP.gaussian_template(EDGES, 130.0, 2.0)
        y = rng.poisson(b + 300 * s).astype(float)
        spec = NP.Spectrum(EDGES, y.tolist())
        sig = {"mass": 130.0, "width": 2.0}
        safe = NP.fit(spec, "gp", sig)
        wrong = NP.fit(spec, "gp", sig, NP.Settings(length_bounds=[1.0, 120.0]), hyper_spec=spec)
        l_safe = safe["hyperparameters"]["quantiles"]["length"][2]
        l_wrong = wrong["hyperparameters"]["quantiles"]["length"][2]
        self.assertGreater(l_safe, 3 * 2.0)
        self.assertLess(l_wrong, 0.5 * l_safe)
        self.assertGreater(wrong["signal"]["error"], 1.3 * safe["signal"]["error"])


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Kde(unittest.TestCase):
    def setUp(self):
        from core.stats import nonparametric as NP
        self.NP = NP

    def test_expectation_of_the_gaussian_kde(self):
        NP = self.NP
        x = np.random.default_rng(11).standard_normal(20000)
        for h in (0.2, 0.5):
            f0 = float(NP.kde_density(x, None, h, -9.0, 9.0, [0.0], reflect=False)[0])
            exact = 1.0 / math.sqrt(2 * math.pi * (1 + h * h))
            se = math.sqrt(exact / (2 * math.sqrt(math.pi) * len(x) * h))   # f R(K) / (n h), R(K) = 1/(2 sqrt(pi))
            self.assertLess(abs(f0 - exact), 4 * se, (h, f0, exact))

    def test_reflection_conserves_mass_and_removes_the_edge_bias(self):
        NP = self.NP
        u = np.random.default_rng(12).uniform(0.0, 1.0, 20000)
        edges = np.linspace(0.0, 1.0, 21)
        h = 0.05
        p_ref = NP.kde_bin_probabilities(u, None, h, edges, True)
        p_raw = NP.kde_bin_probabilities(u, None, h, edges, False)
        self.assertAlmostEqual(float(p_ref.sum()), 1.0, delta=1e-12)
        # exact mass inside for a flat density on [0, 1]: 1 - 2 h phi(0) (to O(e^{-1/(2h^2)}))
        self.assertAlmostEqual(float(p_raw.sum()), 1.0 - 2 * h / math.sqrt(2 * math.pi), delta=0.003)
        raw0 = float(NP.kde_density(u, None, h, 0.0, 1.0, [0.0], reflect=False)[0])
        ref0 = float(NP.kde_density(u, None, h, 0.0, 1.0, [0.0], reflect=True)[0])
        se = math.sqrt(0.5 / (2 * math.sqrt(math.pi) * len(u) * h))
        self.assertLess(abs(raw0 - 0.5), 4 * se)          # the boundary bias: half the density at the edge
        self.assertLess(abs(ref0 - 1.0), 4 * 2 * se)

    def test_oversmoothing_bias_is_flagged(self):
        NP = self.NP
        x = np.random.default_rng(13).standard_normal(5000)
        edges = np.linspace(-6, 6, 49).tolist()
        over = NP.kde(x.tolist(), edges, rule=1.0, reflect=True, resamples=0)
        right = NP.kde(x.tolist(), edges, rule="silverman", reflect=True, resamples=0)
        self.assertGreater(over["max_relative_bias"], 0.05)
        self.assertLess(right["max_relative_bias"], 0.05)
        # the estimated bias at the peak against the exact -29% (h = 1): the first-order estimate (computed from the
        # oversmoothed estimate itself) is within 40%
        exact = 1.0 / math.sqrt(2.0) - 1.0
        i0 = int(np.argmin(np.abs(np.asarray(edges[:-1]) + 0.125)))
        est = over["bias_estimate"][i0] / over["density"][i0]
        self.assertLess(est, 0.0)
        self.assertLess(abs(est - exact), 0.4 * abs(exact))

    def test_silverman_bandwidth(self):
        x = np.random.default_rng(14).standard_normal(1000)
        sd = float(np.std(x))
        q1, q3 = np.percentile(x, [25, 75])
        h = self.NP.bandwidth(x, None, "silverman")
        self.assertAlmostEqual(h, 0.9 * min(sd, (q3 - q1) / 1.34) * 1000 ** -0.2, delta=0.01 * h)


class SpuriousVerdict(unittest.TestCase):
    ROWS = [{"mass": 1.0, "yield": 3.0, "error_data": 20.0, "error_mc": 1.0},
            {"mass": 2.0, "yield": -5.0, "error_data": 20.0, "error_mc": 1.5},
            {"mass": 3.0, "yield": 2.0, "error_data": 5.0, "error_mc": 0.5}]

    def test_fraction_threshold_uses_each_mass_error(self):
        rec = SS.verdict(self.ROWS, SS.threshold({"kind": "fraction-of-data-error", "value": 0.3}))
        self.assertEqual(rec["max_abs_yield"], 5.0)
        self.assertEqual(rec["worst_mass"], 3.0)                    # 2/5 = 0.4 > 0.3 at mass 3
        self.assertAlmostEqual(rec["threshold_ratio"], 0.4 / 0.3)
        self.assertEqual(rec["verdict"], "exceeds-threshold")
        self.assertEqual(SS.systematic(rec), 5.0)

    def test_events_threshold_and_allowance(self):
        thr = SS.threshold({"kind": "events", "value": 4.0})
        self.assertEqual(SS.verdict(self.ROWS, thr)["verdict"], "exceeds-threshold")
        rec = SS.verdict(self.ROWS, thr, allowance=1.5)
        self.assertEqual(rec["verdict"], "below-threshold")
        self.assertEqual(SS.systematic(rec), 5.0)                   # the systematic stays the measured maximum
        self.assertAlmostEqual(SS.total_error(12.0, rec), 13.0)
        self.assertAlmostEqual(SS.mc_precision(rec), 1.5 / 4.0)

    def test_no_default_threshold(self):
        for bad in (None, {}, {"kind": "events"}, {"kind": "sigma", "value": 1}, {"kind": "events", "value": 0}):
            with self.assertRaises(SS.SpuriousSignalError):
                SS.threshold(bad)

    def test_allowance_quantile(self):
        self.assertAlmostEqual(SS.allowance_from_maxima([4, 1, 3, 2, 5], 0.5), 3.0)
        self.assertAlmostEqual(SS.allowance_from_maxima([1, 2], 0.25), 1.25)


if __name__ == "__main__":
    unittest.main()
