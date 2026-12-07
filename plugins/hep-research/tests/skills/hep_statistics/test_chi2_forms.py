"""TST-3 (task specification Part B §6.3): choice of the chi2 form for fits to unweighted histograms and the
comparison of weighted histograms, skills/hep-statistics/scripts/sensitivity_and_gof.py fit, chi2-fit and
compare-weighted. All inputs SYNTHETIC; every random input is seeded, so each check reproduces exactly.

Tolerances, fixed here before the first run (development record TST-3, Design):
  EXACT_REL 1e-9    closed forms and identities evaluated after an iterative fit that stops at a relative step of
                    1e-10 (Baker-Cousins total = observed total; single-template Pearson/Neyman closed forms).
  OPT_REL 1e-6      agreement of a fitted yield with an independent SciPy minimization (trust-exact with the
                    analytic gradient and Hessian, gtol 1e-10; the first run used L-BFGS-B, whose own error, 7e-6
                    relative with a total off the exact sum N, exceeded the tolerance: the oracle was replaced, the
                    tolerance kept).
  Normalization bias (acceptance: "the biases really exist"): T = 400 datasets, k bins, N = 1000 events, mean
                    count per bin N/k >= 20 (every bin passes the old ">= 5 per bin" rule). Asymptotically the
                    fitted total is N + k/2 (Pearson) and N - k (Neyman); the mean bias over the datasets must lie
                    within 25% of that value (the O(k/N, 1/mu) corrections and the Monte Carlo error, about 1% of k
                    here, are far smaller) and be more than 10 Monte Carlo standard errors from zero.
  Shape bias (acceptance: "consistent with the O(1/N) ML bias and much smaller than the Neyman and Pearson
                    normalization biases"): T = 20000 datasets, two templates, true fraction f = 0.3. Asserted:
                    |bias of f| <= 3 sigma_MC + 2/N (consistent with O(1/N)), and the upper bound
                    N (|bias of f| + 3 sigma_MC), in events of the first template, at most 1/5 of the Pearson (k/2)
                    and 1/10 of the Neyman (k) normalization bias in events.
  Weighted comparison calibration (§7.1 coverage part, discrete p-values, one-sided rule): D = 1000 datasets per
                    configuration, 199 toys each; alpha in {0.05, 0.2}; two configurations, so m = 4 comparisons and
                    z_{1-0.05/4} = 2.2414. Asserted: P(p <= alpha) <= alpha + 2.2414 sqrt(alpha (1 - alpha) / D) for
                    the toy p-value; the negative control is the asymptotic chi2(k - 1) reference on the same data
                    sets, which must exceed that bound at alpha = 0.05 when the weight scale differs between bins.
"""
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)
ENTRY = "skills/hep-statistics/scripts/sensitivity_and_gof.py"

try:
    import numpy as np
    import sensitivity_and_gof as sg
    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False
try:
    from scipy import optimize
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover
    HAVE_SCIPY = False

EXACT_REL = 1e-9
OPT_REL = 1e-6
Z_4 = 2.2414  # z_{1 - 0.05/4}


def cli(cmd, doc, *args, appl=None):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "in.json"
        path.write_text(json.dumps(doc))
        extra = []
        if appl is not None:
            ap_path = Path(tmp) / "appl.json"
            ap_path.write_text(json.dumps(appl))
            extra = ["--applicability", str(ap_path)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = sg.main([cmd, "--input", str(path), *args, *extra])
    return code, json.loads(buf.getvalue())


def item(out, name):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name]
    return hits[0] if hits else None


def falling(k, slope=1.0):
    x = (np.arange(k) + 0.5) / k
    t = np.exp(-slope * x)
    return t / t.sum()


def template_doc(n, **templates):
    return {"observed": [int(v) for v in n], "templates": {k: [float(v) for v in t] for k, t in templates.items()}}


def histo(w, s2):
    return {"sumw": [float(v) for v in w], "sumw2": [float(v) for v in s2]}


def weighted_doc(w1, s1, w2, s2):
    return {"histogram_1": histo(w1, s1), "histogram_2": histo(w2, s2)}


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py fit needs numpy")
class Oracle(unittest.TestCase):
    def test_single_template_closed_forms(self):
        # nu_i = A t_i with sum t = 1: Pearson A^2 = sum n^2/t; Neyman A = 1 / sum t^2/n; Poisson A = sum n
        rng = np.random.default_rng(11)
        t = falling(12, 2.0)
        n = rng.poisson(300 * t, size=(50, 12)).astype(float)
        self.assertTrue(np.all(n > 0))
        A = t[:, None]
        y, c = sg.fit_yields(n, A)
        yp, cp = sg.fit_yields_chi2(n, A, "pearson", y)
        yn, cn = sg.fit_yields_chi2(n, A, "neyman", y)
        self.assertTrue(c.all() and cp.all() and cn.all())
        np.testing.assert_allclose(y[:, 0], n.sum(1), rtol=EXACT_REL)
        np.testing.assert_allclose(yp[:, 0], np.sqrt((n ** 2 / t).sum(1)), rtol=EXACT_REL)
        np.testing.assert_allclose(yn[:, 0], 1.0 / (t ** 2 / n).sum(1), rtol=EXACT_REL)

    @unittest.skipUnless(HAVE_SCIPY, "SciPy cross-check of the two-template chi2 fits")
    def test_two_template_fits_match_scipy(self):
        rng = np.random.default_rng(12)
        k = 15
        t1, t2 = falling(k, 3.0), np.full(k, 1.0 / k)
        A = np.stack([t1, t2], 1)
        n = rng.poisson(400 * (0.4 * t1 + 0.6 * t2)).astype(float)
        y0, _ = sg.fit_yields(n, A)
        for form in sg.FORMS:
            with self.subTest(form=form):
                y, c = sg.fit_yields_chi2(n, A, form, y0)
                self.assertTrue(c[0])
                res = self.minimize(n, A, form, y0[0] * 0.9)
                np.testing.assert_allclose(y[0], res.x, rtol=OPT_REL)
        res = self.minimize(n, A, "poisson", y0[0] * 0.9)
        np.testing.assert_allclose(y0[0], res.x, rtol=OPT_REL)

    @staticmethod
    def minimize(n, A, form, x0):
        """Independent minimization (interior optimum here): written-out objective, gradient and Hessian."""
        def fun(v):
            nu = A @ v
            if form == "poisson":
                return float(np.sum(nu - n * np.log(nu)))
            return float(np.sum((n - nu) ** 2 / (nu if form == "pearson" else n)))

        def jac(v):
            nu = A @ v
            d = {"poisson": 1 - n / nu, "pearson": 1 - n ** 2 / nu ** 2, "neyman": -2 * (n - nu) / n}[form]
            return A.T @ d

        def hess(v):
            nu = A @ v
            w = {"poisson": n / nu ** 2, "pearson": 2 * n ** 2 / nu ** 3, "neyman": 2 / n}[form]
            return (A * w[:, None]).T @ A
        return optimize.minimize(fun, x0, jac=jac, hess=hess, method="trust-exact", options={"gtol": 1e-10})

    def test_baker_cousins_total_is_exact_at_any_count(self):
        # acceptance: with a free overall normalization the Baker-Cousins total equals sum N exactly, including
        # datasets with mean 0.5 per bin and zero counts
        rng = np.random.default_rng(13)
        for mean in (0.5, 3.0, 50.0):
            k = 20
            t1, t2 = falling(k, 2.0), np.full(k, 1.0 / k)
            for _ in range(20):
                n = rng.poisson(mean * k * (0.5 * t1 + 0.5 * t2))
                if n.sum() == 0:
                    continue
                code, out = cli("fit", template_doc(n, peak=t1, flat=t2))
                with self.subTest(mean=mean):
                    self.assertEqual(code, 0, out)
                    self.assertEqual(out["form"], "baker-cousins")
                    self.assertAlmostEqual(out["fitted_total"], out["observed_total"],
                                           delta=EXACT_REL * out["observed_total"])

    def test_weighted_chi2_formula(self):
        # equals the two-sample form sum (w1/W1 - w2/W2)^2 / (s1/W1^2 + s2/W2^2) of domain_shift_report.py, and
        # for unweighted histograms with equal totals the classic (n1 - n2)^2 / (n1 + n2)
        w1, s1 = np.array([10.0, 4.0, 0.0, 6.0]), np.array([20.0, 4.0, 0.0, 9.0])
        w2, s2 = np.array([5.0, 7.0, 3.0, 5.0]), np.array([5.0, 12.0, 3.0, 25.0])
        W1, W2 = w1.sum(), w2.sum()
        direct = np.sum((w1 / W1 - w2 / W2) ** 2 / (s1 / W1 ** 2 + s2 / W2 ** 2))
        self.assertAlmostEqual(float(sg.weighted_chi2(np.stack([w1, w2]), np.stack([s1, s2]))), direct,
                               delta=1e-12 * direct)
        n1, n2 = np.array([30.0, 10.0, 20.0]), np.array([25.0, 20.0, 15.0])
        classic = np.sum((n1 - n2) ** 2 / (n1 + n2))
        self.assertAlmostEqual(float(sg.weighted_chi2(np.stack([n1, n2]), np.stack([n1, n2]))), classic,
                               delta=1e-12)

    def test_unweighted_large_counts_toy_matches_chi2(self):
        rng = np.random.default_rng(14)
        nu = np.array([400.0, 300.0, 200.0, 150.0, 100.0])
        n1, n2 = rng.poisson(nu), rng.poisson(1.5 * nu)
        code, out = cli("compare-weighted", weighted_doc(n1, n1, n2, n2), "--toys", "20000", "--seed", "3")
        self.assertEqual(code, 0, out)
        self.assertNotIn("warnings", out)
        pa, pt = out["asymptotic_reference"]["p_value"], out["p_value"]
        self.assertLessEqual(abs(pt - pa), 3 * math.sqrt(pa * (1 - pa) / 20000) + 1.0 / 20001)


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py fit needs numpy")
class BoundaryFit(unittest.TestCase):
    def test_fit_yields_reaches_the_maximum_with_a_yield_at_zero(self):
        """fit_yields (also the fit of gof): a template whose ML yield is 0 must not stall the others. At the
        maximum the score equation gives fitted total = observed total, so a fit flagged converged must meet it.
        Before TST-3 the Newton step of every yield was shortened by the yield heading to zero, the relative step
        fell below the tolerance and the fit was flagged converged up to 0.3% (here) short of the observed total."""
        rng = np.random.default_rng(15)
        k = 20
        t1, t2 = falling(k, 2.0), np.full(k, 1.0 / k)
        A = np.stack([t1, t2], 1)
        n = rng.poisson(0.5 * k * (0.5 * t1 + 0.5 * t2), size=(300, k)).astype(float)
        n = n[n.sum(axis=1) > 0]
        y, c = sg.fit_yields(n, A)
        self.assertTrue(np.any(y.min(axis=1) < 1e-9 * y.sum(axis=1)))  # boundary maxima are present
        self.assertTrue(c.all())
        np.testing.assert_allclose(y.sum(axis=1), n.sum(axis=1), rtol=EXACT_REL)

    @unittest.skipUnless(HAVE_SCIPY, "SciPy oracle of the bounded Poisson fit")
    def test_boundary_fits_match_scipy_bounded_minimization(self):
        """Independent implementation: SciPy's L-BFGS-B on the Poisson -ln L written out here, with the bound y >= 0,
        on the boundary cases of the data sets above. The yields agree within 1e-4 events (L-BFGS-B's own accuracy
        at ftol 1e-15, pgtol 1e-12) and -ln L of fit_yields is never above SciPy's by more than 1e-9."""
        rng = np.random.default_rng(15)
        k = 20
        t1, t2 = falling(k, 2.0), np.full(k, 1.0 / k)
        A = np.stack([t1, t2], 1)
        n = rng.poisson(0.5 * k * (0.5 * t1 + 0.5 * t2), size=(300, k)).astype(float)
        n = n[n.sum(axis=1) > 0]
        y, c = sg.fit_yields(n, A)
        boundary = np.where(y.min(axis=1) < 1e-9 * y.sum(axis=1))[0]
        self.assertGreater(len(boundary), 5)
        for r in boundary:
            nr = n[r]

            def nll(v):
                nu = A @ v
                return float(np.sum(nu - np.where(nr > 0, nr * np.log(np.maximum(nu, 1e-300)), 0.0)))

            def grad(v):
                nu = np.maximum(A @ v, 1e-300)
                return A.T @ (1.0 - nr / nu)
            res = optimize.minimize(nll, np.full(2, nr.sum() / 2), jac=grad, method="L-BFGS-B",
                                    bounds=[(0.0, None)] * 2, options={"ftol": 1e-15, "gtol": 1e-12,
                                                                      "maxiter": 10000})
            with self.subTest(dataset=int(r)):
                np.testing.assert_allclose(y[r], res.x, atol=1e-4)
                self.assertLessEqual(nll(y[r]), res.fun + 1e-9)


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py compare-weighted needs numpy")
class WeightedProperties(unittest.TestCase):
    def test_swap_and_scale_invariance(self):
        """X2 is symmetric in the two histograms and invariant when every weight of one histogram is scaled by c
        (w -> c w, sumw2 -> c^2 sumw2); the toy p-value with the same seed is then identical too."""
        rng = np.random.default_rng(16)
        ev, wt = WeightedCalibration.EVENTS, WeightedCalibration.WEIGHTS
        for _ in range(20):
            m1, m2 = rng.poisson(ev).astype(float), rng.poisson(ev * wt).astype(float)
            w1, s1, w2, s2 = wt * m1, wt ** 2 * m1, m2, m2
            ref = float(sg.weighted_chi2(np.stack([w1, w2]), np.stack([s1, s2])))
            swap = float(sg.weighted_chi2(np.stack([w2, w1]), np.stack([s2, s1])))
            c = float(rng.uniform(0.01, 100.0))
            scaled = float(sg.weighted_chi2(np.stack([c * w1, w2]), np.stack([c * c * s1, s2])))
            self.assertAlmostEqual(ref, swap, delta=1e-12 * max(1.0, ref))
            self.assertAlmostEqual(ref, scaled, delta=1e-9 * max(1.0, ref))
        a, _ = sg.compare_weighted(weighted_doc(w1, s1, w2, s2), 300, 9)
        b, _ = sg.compare_weighted(weighted_doc(c * w1, c * c * s1, w2, s2), 300, 9)
        self.assertEqual(a["exceedances"], b["exceedances"])


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py fit needs numpy")
class NormalizationBias(unittest.TestCase):
    """Acceptance: the normalization biases of Neyman and Pearson exist, accumulate over bins (about -k and +k/2
    events) and appear at counts where every bin passes the old ">= 5 per bin" rule."""

    def biases(self, k, total, seed, datasets=400):
        rng = np.random.default_rng(seed)
        t = falling(k)
        n = rng.poisson(total * t, size=(datasets, k)).astype(float)
        self.assertTrue(np.all(n > 0))
        self.assertGreaterEqual(float(np.min(total * t)), 5.0)
        A = t[:, None]
        y, c = sg.fit_yields(n, A)
        yp, cp = sg.fit_yields_chi2(n, A, "pearson", y)
        yn, cn = sg.fit_yields_chi2(n, A, "neyman", y)
        self.assertTrue(c.all() and cp.all() and cn.all())
        obs = n.sum(1)
        out = {}
        for name, yy in (("poisson", y), ("pearson", yp), ("neyman", yn)):
            d = yy[:, 0] - obs
            out[name] = (float(d.mean()), float(d.std(ddof=1) / math.sqrt(datasets)))
        return out

    def test_bias_accumulates_over_bins(self):
        for k, total, seed in ((10, 1000, 21), (50, 1000, 22), (50, 10000, 23)):
            with self.subTest(k=k, total=total):
                b = self.biases(k, total, seed)
                self.assertLessEqual(abs(b["poisson"][0]), EXACT_REL * total)
                for name, expect in (("pearson", k / 2.0), ("neyman", -float(k))):
                    mean, se = b[name]
                    self.assertLessEqual(abs(mean - expect), 0.25 * abs(expect), (name, mean, expect))
                    self.assertGreater(abs(mean), 10 * se, (name, mean, se))

    def test_chi2_fit_reports_the_bias_and_routes(self):
        # k = 50 bins, N = 1000: the Pearson bias k/2 = 25 is 0.79 sqrt(N): routed to the Poisson likelihood
        rng = np.random.default_rng(24)
        t = falling(50)
        n = rng.poisson(1000 * t)
        code, out = cli("chi2-fit", template_doc(n, shape=t), "--form", "pearson")
        self.assertEqual((code, out["status"], out["form"], out["requested_form"]), (0, "ok", "baker-cousins", "pearson"))
        it = item(out, "chi2-normalization-bias")
        self.assertEqual((it["result"], it["action"], it["method_switched_to"]), ("fail", "method-switched", "fit"))
        self.assertAlmostEqual(it["evidence"]["value"]["bias_over_sqrt_total"], 25 / math.sqrt(n.sum()), delta=1e-12)
        self.assertEqual(item(out, "chi2-fit-counts")["result"], "pass")
        self.assertAlmostEqual(out["fitted_total"], n.sum(), delta=EXACT_REL * n.sum())

    def test_high_counts_run_the_requested_form(self):
        # k = 5, N = 1e6: Neyman bias k = 5 is 0.005 sqrt(N); the requested form runs and reports its bias
        rng = np.random.default_rng(25)
        t1, t2 = falling(5, 2.0), np.full(5, 0.2)
        n = rng.poisson(1e6 * (0.3 * t1 + 0.7 * t2))
        for form, expect in (("neyman", -5.0), ("pearson", 2.5)):
            with self.subTest(form=form):
                code, out = cli("chi2-fit", template_doc(n, a=t1, b=t2), "--form", form)
                self.assertEqual((code, out["status"], out["form"]), (0, "ok", form))
                self.assertNotIn("warnings", out)
                self.assertEqual(out["expected_normalization_bias"]["value"], expect)
                self.assertEqual({i["result"] for i in out["assumption_ledger"]}, {"pass"})
                self.assertLess(abs(out["fitted_total"] - n.sum()), 10 * abs(expect))


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py fit needs numpy")
class ShapeBias(unittest.TestCase):
    def test_baker_cousins_shape_bias_is_small(self):
        k, total, f, datasets = 50, 1000, 0.3, 20000
        t1, t2 = falling(k, 3.0), np.full(k, 1.0 / k)
        A = np.stack([t1, t2], 1)
        rng = np.random.default_rng(31)
        n = rng.poisson(total * (f * t1 + (1 - f) * t2), size=(datasets, k)).astype(float)
        y, c = sg.fit_yields(n, A)
        self.assertTrue(c.all())
        fh = y[:, 0] / y.sum(1)
        bias, se = float(fh.mean() - f), float(fh.std(ddof=1) / math.sqrt(datasets))
        self.assertLessEqual(abs(bias), 3 * se + 2.0 / total, (bias, se))
        bound_events = total * (abs(bias) + 3 * se)
        self.assertLessEqual(bound_events, (k / 2.0) / 5, bound_events)
        self.assertLessEqual(bound_events, k / 10.0, bound_events)
        np.testing.assert_allclose(y.sum(1), n.sum(1), rtol=EXACT_REL)


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py compare-weighted needs numpy")
class WeightedCalibration(unittest.TestCase):
    """§7.1 coverage: the toy p-value is super-uniform within the binomial bound, the asymptotic chi2(k - 1)
    reference is not when the weight scale differs between bins (each event of bin i has weight wt_i)."""
    EVENTS = np.array([1000.0, 100.0, 500.0, 50.0, 300.0])
    WEIGHTS = np.array([1.0, 10.0, 2.0, 20.0, 1.0])

    def rates(self, cfg, seed, datasets=1000, toys=199):
        ev1, wt1, ev2, wt2 = cfg
        rng = np.random.default_rng(seed)
        pa, pt = [], []
        for d in range(datasets):
            m1, m2 = rng.poisson(ev1).astype(float), rng.poisson(ev2).astype(float)
            out, _ = sg.compare_weighted(weighted_doc(wt1 * m1, wt1 ** 2 * m1, wt2 * m2, wt2 ** 2 * m2), toys,
                                         seed * 100000 + d)
            pt.append(out["p_value"])
            pa.append(sg._chi2_sf(out["observed"], out["ndof"]))
        return np.array(pa), np.array(pt)

    def test_toy_p_values_calibrated_and_chi2_reference_not(self):
        ev, wt = self.EVENTS, self.WEIGHTS
        configs = {"same-weights": (ev, wt, ev, wt), "unweighted-vs-weighted": (ev * wt, np.ones(5), ev, wt)}
        for (name, cfg), seed in zip(configs.items(), (41, 42)):
            pa, pt = self.rates(cfg, seed)
            for alpha in (0.05, 0.2):
                bound = alpha + Z_4 * math.sqrt(alpha * (1 - alpha) / len(pt))
                with self.subTest(config=name, alpha=alpha):
                    self.assertLessEqual(float(np.mean(pt <= alpha)), bound)
            with self.subTest(config=name, control="asymptotic"):
                self.assertGreater(float(np.mean(pa <= 0.05)), 0.05 + Z_4 * math.sqrt(0.05 * 0.95 / len(pa)))


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py needs numpy")
class Negative(unittest.TestCase):
    def test_rejected_inputs(self):
        t = [0.5, 0.3, 0.2]
        bad = [
            ("fit", {"observed": [1.5, 2, 3], "templates": {"a": t}}, ()),            # weighted / non-integer
            ("fit", {"observed": [0, 0, 0], "templates": {"a": t}}, ()),              # nothing to fit
            ("fit", {"observed": [1, 2], "templates": {"a": t}}, ()),                 # bin count mismatch
            ("fit", {"observed": [1, 2, 3], "templates": {"a": [1, 0, 0], "b": [0, 1, 0], "c": [0, 0, 1],
                                                             "d": t}}, ()),            # more templates than bins
            ("chi2-fit", {"observed": [1, -2, 3], "templates": {"a": t}}, ("--form", "pearson")),
            ("compare-weighted", {"histogram_1": histo([1, 2], [1, 2])}, ("--seed", "1")),
            ("compare-weighted", weighted_doc([1, 2, 3], [1, 2, 3], [1, 2], [1, 2]), ("--seed", "1")),
            ("compare-weighted", weighted_doc([3, -1, 2], [9, 1, 4], [1, 2, 3], [1, 2, 3]), ("--seed", "1")),
            ("compare-weighted", weighted_doc([2, 1, 2], [9, 1, 4], [1, 2, 3], [1, 2, 3]), ("--seed", "1")),
            ("compare-weighted", weighted_doc([2, 1, 0], [4, 1, 1], [1, 2, 3], [1, 2, 3]), ("--seed", "1")),
            ("compare-weighted", weighted_doc([0, 0, 0], [0, 0, 0], [1, 2, 3], [1, 2, 3]), ("--seed", "1")),
            ("compare-weighted", weighted_doc([1, 2, 3], [1, 2, 3], [1, 2, 3], [1, 2, 3]),
             ("--seed", "1", "--toys", "0")),
        ]
        for cmd, doc, args in bad:
            with self.subTest(cmd=cmd, doc=doc):
                code, out = cli(cmd, doc, *args)
                self.assertEqual((code, out["status"]), (2, "rejected"), out)

    def test_negative_weight_sums_name_the_condition(self):
        code, out = cli("compare-weighted", weighted_doc([3, -1, 2], [9, 1, 4], [1, 2, 3], [1, 2, 3]), "--seed", "1")
        self.assertEqual(code, 2)
        self.assertIn("nonnegative-weights", out["error"])

    def test_neyman_with_a_zero_count_is_refused(self):
        t = falling(6)
        n = [0, 40, 30, 25, 20, 15]
        code, out = cli("chi2-fit", template_doc(n, a=t), "--form", "neyman")
        self.assertEqual((code, out["status"]), (1, "refused"))
        it = item(out, "neyman-zero-count")
        self.assertEqual((it["result"], it["action"]), ("fail", "none"))

    def test_pearson_with_a_zero_count_routes(self):
        t = falling(6)
        n = [0, 40, 30, 25, 20, 15]
        code, out = cli("chi2-fit", template_doc(n, a=t), "--form", "pearson")
        self.assertEqual((code, out["status"], out["form"]), (0, "ok", "baker-cousins"))
        self.assertEqual(item(out, "chi2-fit-counts")["action"], "method-switched")

    def test_infeasible_model(self):
        doc = {"observed": [3, 4, 5], "templates": {"a": [1.0, 1.0, 0.0]}}
        for cmd, args in (("fit", ()), ("chi2-fit", ("--form", "neyman"))):
            with self.subTest(cmd=cmd):
                code, out = cli(cmd, doc, *args)
                self.assertEqual((code, out["status"]), (2, "infeasible"))

    def test_missing_declaration_is_incomplete(self):
        from unittest import mock
        ap = sg._applicability()
        t = falling(5)
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no entry")):
            for cmd, doc, args in (("fit", template_doc([5, 4, 3, 2, 1], a=t), ()),
                                   ("chi2-fit", template_doc([5, 4, 3, 2, 1], a=t), ("--form", "pearson")),
                                   ("compare-weighted", weighted_doc([1, 2], [1, 2], [2, 1], [2, 1]), ("--seed", "1"))):
                with self.subTest(cmd=cmd):
                    code, out = cli(cmd, doc, *args)
                    self.assertEqual((code, out["status"]), (3, "incomplete"))

    def test_help_lists_the_new_subcommands(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            sg.main(["--help"])
        for name in ("fit", "chi2-fit", "compare-weighted"):
            self.assertIn(name, buf.getvalue())


@unittest.skipUnless(HAVE_NUMPY, "sensitivity_and_gof.py needs numpy")
class LedgerAndLabels(unittest.TestCase):
    def artifact(self, out):
        import importlib.util
        spec = importlib.util.spec_from_file_location("result_artifact", SCRIPTS / "result_artifact.py")
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="chi2",
                            coverage_check="not-checked", coverage_method="not studied (TST-3 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="tst3-ledger",
                            objective="TST-3", created="2026-12-07")
        return ra.build(out, a, None)

    def test_route_reaches_the_artifact_and_the_gate_summary(self):
        t = falling(50)
        n = np.random.default_rng(51).poisson(1000 * t)
        code, out = cli("chi2-fit", template_doc(n, shape=t), "--form", "neyman")
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["chi2-normalization-bias"]["action"], "method-switched")

    def test_warning_reaches_the_gate_summary(self):
        ev, wt = WeightedCalibration.EVENTS, WeightedCalibration.WEIGHTS
        m = np.random.default_rng(52).poisson(ev).astype(float)
        code, out = cli("compare-weighted", weighted_doc(wt * m, wt ** 2 * m, ev * wt, ev * wt), "--seed", "2",
                        "--toys", "500")
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertIsNone(out["asymptotic_reference"])
        self.assertEqual(item(out, "weights-uniform-across-bins")["action"], "warned")
        self.assertTrue(any(w.startswith("weights-uniform-across-bins") for w in out["warnings"]))
        from contracts.validate import publication_gate
        names = [i["name"] for i in publication_gate(self.artifact(out))["ledger_summary"]]
        self.assertIn("weights-uniform-across-bins", names)

    def test_threshold_overrides_are_recorded(self):
        t = falling(50)
        n = np.random.default_rng(53).poisson(1000 * t)
        appl = {"overrides": [{"condition": "chi2-normalization-bias", "value": 1.0,
                               "justification": "display only (synthetic test)"}]}
        code, out = cli("chi2-fit", template_doc(n, shape=t), "--form", "pearson", appl=appl)
        self.assertEqual((code, out["form"]), (0, "pearson"))
        it = item(out, "chi2-normalization-bias")
        self.assertEqual((it["result"], it["override"]["kind"], it["override"]["value"]), ("pass", "threshold", 1.0))
        code, out = cli("chi2-fit", template_doc(n, shape=t), "--form", "pearson", "--min-expected", "2")
        self.assertEqual(item(out, "chi2-fit-counts")["override"]["value"], 2.0)
        # an override of a chi2-fit condition survives a route to fit (the fit context keeps its own overrides)
        appl = {"overrides": [{"condition": "chi2-fit-counts", "value": 3.0, "justification": "synthetic test"},
                              {"condition": "chi2-expected-counts", "value": 4.0, "justification": "synthetic test"}]}
        code, out = cli("chi2-fit", template_doc(n, shape=t), "--form", "neyman", appl=appl)
        self.assertEqual((code, out["form"]), (0, "baker-cousins"))
        self.assertEqual(item(out, "chi2-fit-counts")["override"]["value"], 3.0)
        self.assertEqual(item(out, "chi2-expected-counts")["override"]["value"], 4.0)
        code, out = cli("fit", template_doc(n, shape=t), "--min-expected", "50")
        self.assertEqual((code, item(out, "chi2-expected-counts")["action"]), (0, "warned"))
        self.assertIn("chi2_withheld", out)
        self.assertEqual(item(out, "chi2-expected-counts")["override"]["value"], 50.0)

    def test_declarations_equal_the_contract(self):
        ap = sg._applicability()
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "sensitivity_and_gof.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), ["chi2-fit", "compare-weighted", "fit", "gof"])
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])

    def test_gof_names_its_fit_statistic(self):
        bkg = falling(10)
        n = np.random.default_rng(54).poisson(500 * bkg)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.json"
            path.write_text(json.dumps(template_doc(n, bkg=bkg)))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = sg.main(["gof", "--input", str(path), "--toys", "50", "--seed", "1"])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(out["fit_statistic"], "Poisson likelihood (Baker-Cousins likelihood chi2)")


if __name__ == "__main__":
    unittest.main()
