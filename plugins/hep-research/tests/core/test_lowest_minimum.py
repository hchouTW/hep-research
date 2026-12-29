"""Limits, fits and toys where the search for the lowest minimum of -ln L is hard: limits that must solve their own equation, fits that end
on a bound or on a kink, contours and fast oscillations. The expected numbers come from a second likelihood (test_several_minima.Second) or from scipy fits with many
starts."""
import json
import math
import random
import statistics
import unittest
from pathlib import Path
from unittest import mock

from tests.core.test_several_minima import Second, iv, optimize, run

CARDS = json.loads((Path(__file__).parent / "fixtures" / "lowest_minimum.json").read_text(encoding="utf-8"))
NORMAL = statistics.NormalDist()


def least(f, starts, lower=None):
    """The smallest of scipy's Nelder-Mead fits of f from the starts, with the first parameter at least lower."""
    def bounded(z):
        v = 1e12 if lower is not None and z[0] < lower else f(list(z))
        return v if math.isfinite(v) else 1e12
    best = min((optimize.minimize(bounded, s, method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-10}) for s in starts),
               key=lambda r: r.fun)
    return best.fun, list(best.x)


@unittest.skipIf(optimize is None, "needs SciPy")
class Limits(unittest.TestCase):
    def test_a_limit_solves_its_own_equation(self):
        """Oracle: the second likelihood on the Asimov data set: sqrt(q) at the +1 sigma CLs+b limit is Phi^-1(cl) + 1. A step of the
        followed fits gave 1.90212, where -ln L was the lowest one but sqrt(q) was too small."""
        code, out = run("cls", CARDS["equation"], "--cl", "0.99")
        self.assertEqual(code, 0)
        limit = out["expected_clsb"]["+1sigma"]
        second, at = Second(CARDS["equation"]), list(out["detail"]["asimov_at"])
        asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
        self.assertAlmostEqual(math.sqrt(2.0 * asimov.lowest(limit, [at])), NORMAL.inv_cdf(0.99) + 1.0, delta=3e-3)
        self.assertAlmostEqual(limit, 1.92821, delta=2e-5)

    def test_a_shape_limit_solves_its_own_equation(self):
        """The two forms of the expected CLs+b median agree; the followed fits gave 1.7720 for the first."""
        from core.stats import likelihood_limits as ll
        out = ll.shape_limit(CARDS["equation_shape"], 0.95, 0, 1)
        self.assertEqual(out["status"], "ok", out["fit_diagnostics"])
        self.assertAlmostEqual(out["asymptotic_asimov_median_expected_limit"], out["asymptotic_expected_limits"]["clsb"]["median"], delta=1e-5)
        self.assertAlmostEqual(out["asymptotic_asimov_median_expected_limit"], 2.30161, delta=1e-4)

    def test_solves_tells_a_step_from_a_root(self):
        self.assertTrue(iv.solves(lambda m: 2.0 - m, 2.0, 0.0, 5.0))
        self.assertTrue(iv.solves(lambda m: 1e5 * (2.0 - m), 2.0 + 1e-7, 0.0, 5.0))           # steep: the precision of the root search
        self.assertFalse(iv.solves(lambda m: 1.0 if m < 2.0 else -0.5, 2.0, 0.0, 5.0))
        self.assertFalse(iv.solves(lambda m: 0.3 if m < 2.1 else -0.5, 2.0, 0.0, 5.0))
        self.assertTrue(iv.solves(lambda m: 0.3 if m <= 2.0 else -math.inf, 2.0, 0.0, 5.0))    # the model ends there
        self.assertTrue(iv.solves(lambda m: -1.0, 0.0, 0.0, 5.0))                              # the limit is the lowest value

    def test_a_step_that_stays_refuses_the_limit(self):
        """Negative control: a fit that ends too high above mu = 0.2, also with the full search, gives no limit."""
        real = iv.Problem.fit

        def high(problem, dataset=None, mu=None, *args, **kw):
            fit = real(problem, dataset, mu, *args, **kw)
            if mu is not None and mu > 0.2:
                fit.nll += 5.0
            return fit
        with mock.patch.object(iv.Problem, "fit", high):
            code, out = run("cls", CARDS["steps"], "--cl", "0.68")
        self.assertNotEqual(code, 0)
        self.assertIn("jumps", json.dumps(out))

    def test_a_root_search_keeps_the_nearest_minima_on_both_sides(self):
        """Oracle: the second likelihood. The +2 sigma limit was 0.2931 when only the last minima were followed."""
        code, out = run("cls", CARDS["steps"], "--cl", "0.95")
        self.assertEqual(code, 0)
        second, at = Second(CARDS["steps"]), list(out["detail"]["asimov_at"])
        asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
        for name, n in (("median", 0.0), ("+2sigma", 2.0)):
            q = 2.0 * (asimov.lowest(out["expected"][name], [at]) - asimov.lowest(None, [at]))
            self.assertAlmostEqual(math.sqrt(q), NORMAL.inv_cdf(1.0 - 0.05 * NORMAL.cdf(n)) + n, delta=5e-3)



@unittest.skipIf(optimize is None, "needs SciPy")
class ShapeFits(unittest.TestCase):
    def shape(self, key, mu=None):
        """(lowest -ln L of scipy from 30 starts, the saturated value, model) of a shape card."""
        from core.stats import likelihood_limits as ll
        model, rng = ll._ShapeModel(*ll._load_shape(CARDS[key], asymptotic=True)), random.Random(4)
        size = max((sum(model.n) - sum(model.b)) / sum(model.s), 0.3)
        starts = [[size * rng.uniform(0.0, 1.5), *(rng.gauss(0.0, 1.2) for _ in range(model.k))] for _ in range(30)]
        value, _ = least(lambda z: model.nll(z[0], z[1:], model.n, model.aux_obs()), starts, 0.0)
        return value, ll._nll_saturated(model, model.n, model.aux_obs())

    def test_a_fit_on_a_bound_is_searched_too(self):
        """The fit is accepted at mu = 0 without a curvature matrix, and the search was skipped: theta -1.143, 1.58 above the minimum."""
        import syst_templates as st
        doc = CARDS["on_a_bound"]
        ts = st.TemplateSet(doc)
        fit = st.Run("fit", compare_on="observed").fit(ts)
        counts = [b["n"] for b in doc["bins"]]
        rng = random.Random(3)
        value, _ = least(lambda z: ts.model.nll(z[0], z[1:], counts, [0.0]), [[rng.uniform(0, 1), rng.gauss(0, 1.5)] for _ in range(20)], 0.0)
        self.assertAlmostEqual(fit["nll"], value, delta=1e-4)
        self.assertAlmostEqual(next(iter(fit["theta"].values())), 0.970, delta=2e-3)

    def test_a_fit_beside_a_kink_does_not_leave_the_domain(self):
        """The repeated search from an end on a kink made trial steps to theta = -1111, where the yields are negative, and the guard of the
        positive yields failed a correct fit. Oracle: scipy; and no point that the fit itself visits has a negative yield."""
        import syst_templates as st
        doc = CARDS["steps_from_a_kink"]
        ts = st.TemplateSet(doc)
        out = st.Run("fit", compare_on="observed")
        fit = out.fit(ts)
        self.assertEqual([g.non_positive for g in out.guards], [0] * len(out.guards))
        self.assertTrue(out.guards and out.guards[0].evaluated)
        counts, rng = [b["n"] for b in doc["bins"]], random.Random(4)
        starts = [[rng.uniform(0, 1), rng.gauss(0, 1.5), rng.gauss(0, 1.5)] for _ in range(30)]
        value, _ = least(lambda z: ts.model.nll(z[0], z[1:], counts, [0.0] * ts.k), starts, 0.0)
        self.assertAlmostEqual(fit["nll"], value, delta=1e-4)

    def test_goodness_of_fit_on_kinks_and_beside_them(self):
        """12.347 and 3.8157 before: the lower end of the search lay on a kink, where no fit was certified, and the second minimum lay on
        the other side of a kink, 0.05 widths away."""
        from core.stats import likelihood_limits as ll
        for key, expected in (("uncertified_end", 10.6691), ("beside_a_kink", 3.81337)):
            with self.subTest(key):
                value, saturated = self.shape(key)
                out = ll.shape_gof(CARDS[key], 0, 1)
                self.assertEqual(out["status"], "ok")
                self.assertAlmostEqual(out["statistic"], 2.0 * (value - saturated), delta=1e-4)
                self.assertAlmostEqual(out["statistic"], expected, delta=1e-4)

    def test_a_search_that_cannot_start_is_reported(self):
        from core.stats import likelihood_limits as ll
        with mock.patch.object(iv.minima.Differences, "__call__", lambda self, x: (math.inf, None, None)):
            out = ll.shape_gof(CARDS["beside_a_kink"], 0, 1)
        self.assertTrue(any(w.startswith("several-minima-not-searched") for w in out["warnings"]), out.get("warnings"))
        self.assertFalse(any("not-searched" in w for w in ll.shape_gof(CARDS["beside_a_kink"], 0, 1).get("warnings", [])))

    def test_a_shape_fit_above_a_point_of_the_search_is_refused(self):
        """Negative control: a fit that ends above a point which the search has seen is not printed as good."""
        from core.stats import likelihood_limits as ll
        real = ll._ShapeModel._others

        def lower(model, f, r, *args):
            starts = real(model, f, r, *args)
            model.lowest_end = r.fval - 1.0
            return starts
        with mock.patch.object(ll._ShapeModel, "_others", lower):
            out = ll.shape_gof(CARDS["uncertified_end"], 0, 1)
        self.assertEqual(out["status"], "failed")
        self.assertIn("refused_start_is_lower", out["fit_diagnostics"]["observed"]["reasons"])

    def test_a_kink_without_a_slope_is_decided_from_its_sides(self):
        """f = x^2 for x > 0 and 9 x^2 for x < 0 in each of two parameters: the minimum at 0 has no curvature. Moved by a term that lets it
        fall on one side, it is none."""
        def f(x):
            return sum(v * v * (1.0 if v > 0 else 9.0) for v in x[:2]) + (x[2] - 1.0) ** 2
        got = iv.at_kinks(f, [1e-3, -1e-3, 1.0], [0, 1], [0, 1, 2], [None] * 3, [None] * 3)
        self.assertIsNotNone(got)
        self.assertEqual(got.at_bound, {0: "kink", 1: "kink"})
        self.assertLess(max(abs(a - b) for a, b in zip(got.x, (0.0, 0.0, 1.0))), 1e-5)
        lower = iv.at_kinks(lambda x: f(x) - 4.0 * max(x[0], 0.0) * max(x[1], 0.0) * math.exp(-x[0] ** 2), [1e-3, 1e-3, 1.0], [0, 1], [0, 1, 2], [None] * 3, [None] * 3)
        self.assertIsNone(lower)

    def test_template_fit_on_a_kink_gives_the_value(self):
        import syst_templates as st
        doc = {"bins": [{"n": 100, "b": 100.0, "s": 4.0}, {"n": 100, "b": 100.0, "s": 8.0}, {"n": 100, "b": 100.0, "s": 4.0}],
               "nuisances": [{"name": "x", "kind": "background_shape", "interpolation": "code0", "up": [110.0, 100.0, 100.0], "down": [100.0, 100.0, 95.0]}]}
        out = st.Run("fit", compare_on="observed", poi_lower=-50.0).fit(st.TemplateSet(doc))
        self.assertTrue(out["ok"], out)
        self.assertAlmostEqual(out["mu_hat"], 0.0, delta=1e-5)


@unittest.skipIf(optimize is None, "needs SciPy")
class ContoursOscillations(unittest.TestCase):
    def test_a_contour_follows_the_lowest_minimum(self):
        """Oracle: scipy from 12 starts at four points of the contour. The kinds of the templates give two minima."""
        from core.stats import likelihood_limits as ll
        base = CARDS["equation_shape"]
        scale = min(1.0, 300.0 / sum(b["n"] for b in base["bins"]))
        doc = {"bins": [{"n": round(b["n"] * scale), "b": b["b"] * scale, "s1": b["s"] * scale, "s2": 0.1 * b["b"] * scale * (1 + i % 2)}
                        for i, b in enumerate(base["bins"])],
               "nuisances": [{**d, **({k: [v * scale for v in d[k]] for k in ("up", "down")} if "up" in d else {})} for d in base["nuisances"]
                             if d["kind"] != "signal_shape"]}
        out = ll.profile_contour(doc, (0.6827,), 8)
        self.assertEqual(out["status"], "ok")
        self.assertTrue(any(w.startswith("several-minima") for w in out["warnings"]))
        model, rng = ll._TwoPoiModel(*ll._load_two_poi(doc)), random.Random(1)
        starts = [[rng.gauss(0, 1.3) for _ in range(model.k)] for _ in range(12)]
        hat = [out["best_fit"]["mu1"], out["best_fit"]["mu2"]]

        def f(m1, m2, th):
            return model.nll(m1, m2, th, model.n, model.m1.aux_obs())
        base_value, _ = least(lambda z: f(z[0], z[1], z[2:]), [[*hat, *s] for s in starts])
        entry = out["contours"]["0.6827"]
        for a, b in entry["points"][::2]:
            value, _ = least(lambda z, a=a, b=b: f(a, b, z), starts)
            self.assertAlmostEqual(2.0 * (value - base_value), entry["q_level"], delta=5e-3)

    def test_fast_oscillations(self):
        """Oracle: a grid with 40 points per oscillation, refined. The scan was cut at 200 points: 3.042 instead of 3.762."""
        import oscillation_stats as osc
        exp = osc.parse_experiment(CARDS["fast_oscillation"])
        problem = osc.OscProblem(osc.build_model(exp), exp)
        fit = problem.fit(None)
        self.assertAlmostEqual(fit.x[exp.names.index("dm2")], 3.7618, delta=1e-3)
        self.assertFalse(any("coarse" in w for w in problem.minima_warnings()))
        with mock.patch.object(osc, "SPLITTING_POINTS", 20):
            cut = osc.OscProblem(osc.build_model(exp), exp)
            cut.fit(None)
        self.assertTrue(any(w.startswith("splitting-scan-coarse") for w in cut.minima_warnings()))

    def test_the_gaussian_tail_does_not_end_at_zero(self):
        """Oracle: erfc."""
        import oscillation_stats as osc
        for z in (1.0, 8.0, 12.0, 30.0):
            t0 = 25.0
            got = osc.gaussian_tail(-t0 + 2.0 * math.sqrt(t0) * z, t0, True, -1.0)
            self.assertAlmostEqual(got / (0.5 * math.erfc(z / math.sqrt(2.0))), 1.0, delta=1e-9)

    def test_a_singular_curvature_ends_a_descent(self):
        """A division by zero before."""
        expand = iv.minima.Differences(lambda x: 0.0, [[1.0, 0.0], [0.0, 1.0]], [0, 1])
        expand.h = [[1.0, 0.0], [0.0, 0.0]]
        self.assertIsNone(expand([0.0, 0.0])[1])


if __name__ == "__main__":
    unittest.main()
