"""Upper ends of profile-likelihood intervals on a flat profile (sci-fix INTERVALS-PROFILE-STEP-TOO-COARSE): a count
n ~ Pois(s e) with an efficiency e that has its own constraint. Far above the best fit the nuisance's minimum is narrower
than the fixed finite-difference step of the fitter, which then accepted a point beside the minimum. The same happens at
the best fit itself, and beside a bound, when a nuisance is a small number in its own unit (UNIT_CASES).

The expected ends do not use the fitter: for one count without background the conditional best fit of e is the root of a
quadratic (Gaussian constraint) or (n + tau) / (s + tau) (Poisson-form constraint, tau = 1 / width^2), so the profile is
in closed form. SciPy and SymPy give the same ends from their own densities."""
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import fit_diagnostics as fd  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import matrix_element as me  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402

try:
    from core.stats import scaled_fit  # noqa: E402
except ImportError:      # the parent commit of the sci-fix entry
    scaled_fit = None

try:
    from scipy import optimize, stats
except ImportError:
    optimize = stats = None
try:
    import sympy
    import sympy.stats as symbolic_stats
except ImportError:
    sympy = symbolic_stats = None

# constraint, observed count, efficiency, its uncertainty, confidence level
CASES = (("gaussian", 25481, 0.37, 0.1877, 0.95), ("gaussian", 14697, 0.25, 0.1508, 0.90),
         ("gaussian", 26, 0.74, 0.7394, 0.6827), ("poisson", 55, 1.0, 1.8, 0.95))
# the search in the parameter's own unit stalls on the way to these ends
STALLED = (("gaussian", 24291, 0.41, 0.2089, 0.95), ("gaussian", 18370, 0.38, 0.3797, 0.6827),
           ("gaussian", 10197, 0.54, 0.328, 0.90))
# mean s value / e: a factor known to a relative width whose value e is small, and the start (s / n, value / e)
UNIT_CASES = ((66226, 0.006879683749001066, 0.20254035255781117, 0.95, 0.875328, 1.142430),
              (9438, 0.004553634578531293, 0.2859922869792716, 0.9973, 1.2, 0.85),
              (57104, 0.0012867371449254057, 0.16328500506394275, 0.90, 0.8, 1.2))
# relative width just below 1 / z in per cent and in units of 1: 1e-5 in -ln L moves this end by many per cent
NEARLY_UNBOUNDED = (("gaussian", 21, 0.4760450024133425, 0.47601570382409825, 0.6827, 100.0),
                    ("gaussian", 742, 0.27645473568699497, 0.27644835602400986, 0.6827, 1.0))
MATRIX_ELEMENT = ("gaussian", 27012, 0.7687441249236762, 0.2976529083275053, 0.99)
ORDINARY = (("gaussian", 25, 0.5, 0.05, 0.95), ("gaussian", 900, 0.2, 0.03, 0.6827), ("poisson", 40, 1.0, 0.2, 0.90))
TOL = 1e-3   # relative, on the end; the fitter accepts an NLL 1e-5 above the minimum, which moves these ends by less


def constraint(kind, e, width, value):
    if kind == "gaussian":
        return 0.5 * ((value - e) / width) ** 2
    return (value - 1.0 - math.log(value)) / width ** 2


def rise(kind, n, e, width, s, value):
    """-ln L above its lowest value at the signal s and the efficiency value."""
    x = s * value
    return x - n - n * math.log(x / n) + constraint(kind, e, width, value)


def best_efficiency(kind, n, e, width, s):
    if kind == "poisson":
        tau = 1.0 / width ** 2
        return (n + tau) / (s + tau)
    k, q = e - s * width ** 2, 4.0 * n * width ** 2
    root = math.sqrt(k * k + q)
    return 0.5 * (k + root) if k > 0 else 0.5 * q / (root - k)


def level(cl):
    return 0.5 * NormalDist().inv_cdf(0.5 + 0.5 * cl) ** 2


def closed_form_upper(kind, n, e, width, cl):
    lo, hi = math.log(n / e), math.log(n / e) + 40.0
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        s = math.exp(mid)
        if rise(kind, n, e, width, s, best_efficiency(kind, n, e, width, s)) < level(cl):
            lo = mid
        else:
            hi = mid
    return math.exp(lo)


def problem(kind, n, e, width, unit=1.0):
    """The model with the efficiency written in units of 1 / unit (value = unit * e)."""
    def nll(theta):
        s, value = theta[0], theta[1] / unit
        return rise(kind, n, e, width, s, value) if s > 0 and value > 0 else math.inf
    top = 1.0 if kind == "gaussian" else 1e6
    return iv.Problem(ms.from_callable(nll, [
        {"name": "s", "role": "poi", "init": n / e, "lower": 0.0},
        {"name": "e", "role": "nuisance", "init": unit * e, "lower": unit * 1e-9, "upper": unit * top}]))


def printed_upper(case, unit=1.0):
    kind, n, e, width, cl = case
    prob = problem(kind, n, e, width, unit)
    best = prob.fit(None, None)
    sigma = iv.wald_interval(prob, best, cl, "unified")["sigma"]
    return iv.profile_interval(prob, best, cl, "unified", sigma)["upper"]


def unit_problem(case, top=None):
    """n ~ Pois(s value / e), value = e +- width e (Gaussian): the closed forms of an efficiency of 1 +- width."""
    n, e, width, _, start_s, start_e = case

    def nll(theta):
        s, value = theta[0], theta[1] / e
        return rise("gaussian", n, 1.0, width, s, value) if s > 0 and value > 0 else math.inf
    row = {"name": "e", "role": "nuisance", "init": e * start_e}
    if top is not None:
        row.update(init=min(e * start_e, top * e), upper=top * e)
    return iv.Problem(ms.from_callable(nll, [{"name": "s", "role": "poi", "init": n * start_s, "lower": 0.0}, row]))


def own_verdict():
    """The search in the parameters' own units with its own verdict: no certificate, no second search (0.93.0's behavior)."""
    patches = contextlib.ExitStack()
    patches.enter_context(mock.patch.object(iv, "_certified", return_value=True, create=True))
    if scaled_fit is not None:
        patches.enter_context(mock.patch.object(scaled_fit, "minimum", side_effect=lambda f, x, *_: scaled_fit.Minimum(
            list(x), math.inf, False, ["not_repeated"])))
    return patches


class SmallUnits(unittest.TestCase):
    def ends(self, case):
        prob = unit_problem(case)
        best = prob.fit(None, None)
        self.assertTrue(best.ok, best.reasons)
        n, width, cl = case[0], case[2], case[3]
        out = iv.profile_interval(prob, best, cl, "unified", n * math.sqrt(1.0 / n + width ** 2))
        self.assertIsNotNone(out["lower"])
        self.assertIsNotNone(out["upper"])
        return best, out

    @unittest.skipIf(optimize is None, "needs scipy")
    def test_best_fit_and_both_ends_against_scipy_densities(self):
        """Oracle (third party): scipy.stats densities, minimized by scipy.optimize over the efficiency in its natural unit."""
        for case in UNIT_CASES:
            with self.subTest(case):
                n, _, width, cl = case[:4]

                def nll(log_s, value):
                    return -stats.poisson.logpmf(n, math.exp(log_s) * value) - stats.norm.logpdf(value, 1.0, width)

                def excess(log_s):
                    low = optimize.minimize_scalar(lambda v: nll(log_s, v), bounds=(0.05, 1.0 + 6.0 * width),
                                                   method="bounded", options={"xatol": 1e-10}).fun
                    return 2.0 * (low - nll(math.log(n), 1.0)) - stats.chi2.ppf(cl, 1)
                best, out = self.ends(case)
                self.assertLess(abs(best.x[0] / n - 1.0), TOL)
                for key, side in (("lower", -1.0), ("upper", 1.0)):
                    expected = optimize.brentq(excess, math.log(n), math.log(n) + side * 6.0, xtol=1e-11)
                    self.assertLess(abs(math.log(out[key]) - expected), TOL, key)

    def test_the_wide_example(self):
        best, out = self.ends(UNIT_CASES[0])
        for value, expected in ((best.x[0], 66226), (out["lower"], 47402), (out["upper"], 109827)):
            self.assertLess(abs(value / expected - 1.0), 1e-4)

    def test_no_false_minimum_on_a_bound(self):
        """The conditional minimum lies above the lower bound 1e-9; at s = 1e10 that bound costs 2,460 in -ln L."""
        kind, n, e, width = NEARLY_UNBOUNDED[1][:4]
        prob = problem(kind, n, e, width)
        best = prob.fit(None, None)
        for s in (1e6, 1e8, 1e10):
            with self.subTest(s):
                value = best_efficiency(kind, n, e, width, s)
                fitted = prob.profile(None, s, best)
                self.assertLess(fitted.nll - rise(kind, n, e, width, s, value), 1e-5)
                self.assertTrue(fitted.ok, fitted.reasons)
                self.assertEqual(fitted.at_bound, {})

    def test_a_minimum_on_a_bound_in_a_small_unit(self):
        case = UNIT_CASES[1]
        n, e, width = case[:3]
        prob = unit_problem(case, top=1.0 - 0.5 * width)      # the free minimum at 1 is outside
        best = prob.fit(None, None)
        self.assertTrue(best.ok, best.reasons)
        self.assertEqual(best.at_bound, {1: "upper"})
        self.assertEqual(best.x[1], (1.0 - 0.5 * width) * e)
        self.assertLess(abs(best.x[0] * (1.0 - 0.5 * width) / n - 1.0), TOL)
        inside = unit_problem(case, top=1.0 + 0.02 * width).fit(None, None)   # and here just inside
        self.assertTrue(inside.ok, inside.reasons)
        self.assertLess(inside.nll, 1e-5)

    def test_ends_of_a_nearly_unbounded_profile(self):
        for *case, unit in NEARLY_UNBOUNDED:
            with self.subTest(case):
                end = printed_upper(tuple(case), unit)
                self.assertIsNotNone(end)
                self.assertLess(abs(math.log(end / closed_form_upper(*case))), 2 * TOL)

    def test_negative_control_steps_in_the_own_unit(self):
        """Without the units of the conditional widths the fits of UNIT_CASES fail or give a wrong best fit or end."""
        with own_verdict():
            for case in UNIT_CASES:
                with self.subTest(case):
                    prob = unit_problem(case)
                    best = prob.fit(None, None)
                    self.assertFalse(best.ok and abs(best.x[0] / case[0] - 1.0) < TOL)
            kind, n, e, width = NEARLY_UNBOUNDED[1][:4]
            prob = problem(kind, n, e, width)
            fitted = prob.profile(None, 1e10, prob.fit(None, None))
            self.assertTrue(fitted.ok)
            self.assertGreater(fitted.nll - rise(kind, n, e, width, 1e10, best_efficiency(kind, n, e, width, 1e10)), 1e3)


class FlatProfile(unittest.TestCase):
    def test_upper_end_against_the_closed_form(self):
        for case in CASES:
            with self.subTest(case):
                end = printed_upper(case)
                self.assertIsNotNone(end)
                self.assertLess(abs(math.log(end / closed_form_upper(*case))), TOL)

    def test_ends_where_the_search_stalls_in_the_own_unit(self):
        for case in STALLED:
            with self.subTest(case):
                end = printed_upper(case)
                self.assertIsNotNone(end)
                self.assertLess(abs(math.log(end / closed_form_upper(*case))), TOL)

    @unittest.skipIf(optimize is None, "needs scipy")
    def test_upper_end_against_scipy_densities(self):
        """Oracle (third party): scipy.stats' Poisson and normal densities, minimized over ln e by scipy.optimize (bounded
        Brent), and the crossing of the chi2 quantile by brentq."""
        for case in CASES[:3]:
            with self.subTest(case):
                _, n, e, width, cl = case

                def nll(s, value):
                    return -stats.poisson.logpmf(n, s * value) - stats.norm.logpdf(value, e, width)

                def excess(log_s):
                    s = math.exp(log_s)
                    centre = math.log(n / s)
                    low = optimize.minimize_scalar(lambda u: nll(s, math.exp(u)), bounds=(centre - 2.0, centre + 1.0),
                                                   method="bounded", options={"xatol": 1e-12}).fun
                    return 2.0 * (low - nll(n / e, e)) - stats.chi2.ppf(cl, 1)
                start = math.log(n / e)
                expected = optimize.brentq(excess, start + 1.0, start + 15.0, xtol=1e-10)
                self.assertLess(abs(math.log(printed_upper(case)) - expected), TOL)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_profile_at_the_end_against_sympy_stats(self):
        """Oracle (third party): the conditional best efficiency is the root SymPy finds for the derivative of its own
        Poisson and normal log densities; twice the drop of the log density at the printed end is the chi2 quantile."""
        n, s, e, e0, w = (sympy.Symbol(name, positive=True) for name in ("n", "s", "e", "e0", "w"))
        count = sympy.Symbol("count", positive=True, integer=True)
        rate = sympy.Symbol("rate", positive=True)
        poisson = symbolic_stats.density(symbolic_stats.Poisson("N", rate))(count).subs({rate: s * e, count: n})
        log_density = sympy.expand_log(sympy.log(poisson), force=True) + sympy.expand_log(
            sympy.log(symbolic_stats.density(symbolic_stats.Normal("E", e0, w))(e)), force=True)
        roots = sympy.solve(sympy.together(sympy.diff(log_density, e) * e * w ** 2), e)
        for case in CASES[:3]:
            with self.subTest(case):
                _, count_seen, eff, width, cl = case
                put = {n: count_seen, e0: sympy.Rational(str(eff)), w: sympy.Rational(str(width))}
                end = sympy.Float(printed_upper(case), 40)
                best = [v for v in (root.subs(put).subs(s, end).evalf(40) for root in roots) if v > 0]
                self.assertEqual(len(best), 1)
                top = log_density.subs(put).subs({s: count_seen / put[e0], e: put[e0]})
                drop = (top - log_density.subs(put).subs({s: end, e: best[0]})).evalf(30)
                self.assertLess(abs(float(drop) - level(cl)), 1e-4)

    def test_the_end_does_not_depend_on_the_unit_of_the_nuisance(self):
        for case in CASES[:3]:
            with self.subTest(case):
                # in the unit 1e-6 the efficiency is a large number and the fitter's step is relative to it
                self.assertLess(abs(math.log(printed_upper(case) / printed_upper(case, 1e6))), TOL)

    @unittest.skipIf(optimize is None, "needs scipy")
    def test_matrix_element_interval_uses_the_same_fits(self):
        kind, n, e, width, cl = MATRIX_ELEMENT
        prob = problem(kind, n, e, width)
        best = prob.fit(None, None)
        sigma = iv.wald_interval(prob, best, cl, "unified")["sigma"]
        end = me.profile_interval(prob, best, cl, sigma)["upper"]
        self.assertLess(abs(math.log(end / closed_form_upper(*MATRIX_ELEMENT))), TOL)


class SignalStrengthUnit(unittest.TestCase):
    def test_shape_limit_does_not_depend_on_the_unit_of_the_strength(self):
        # 10 and 3 signal events per unit strength, then the same strength in a unit 30,000 times larger
        def limit(k):
            spec = {"bins": [{"n": 110, "b": 100.0, "s": 10.0 * k}, {"n": 55, "b": 50.0, "s": 3.0 * k}],
                    "nuisances": [{"name": "x", "kind": "background_norm", "sigma": 0.05}]}
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "shape.json"
                path.write_text(json.dumps(spec), encoding="utf-8")
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    ll.main(["shape-limit", "--input", str(path), "--toys", "0", "--seed", "1"])
            r = json.loads(out.getvalue())
            self.assertEqual(r["status"], "ok")
            return r["asymptotic_observed_upper_limit"] * k
        self.assertLess(abs(limit(3e4) / limit(1.0) - 1.0), 1e-6)


@contextlib.contextmanager
def refused_searches():
    with mock.patch.object(scaled_fit, "certificate", return_value=scaled_fit.Certificate(False)), mock.patch.object(
            scaled_fit, "minimum", side_effect=lambda f, x, *_: scaled_fit.Minimum(list(x), math.inf, False, ["no_certificate"])):
        yield


class Controls(unittest.TestCase):
    def test_negative_control_fits_without_the_step_check_give_a_wrong_end(self):
        with own_verdict():
            for case in CASES + STALLED:
                with self.subTest(case):
                    try:
                        end = printed_upper(case)
                    except KeyError:                 # no sigma for the scan either
                        end = None
                    if end is not None:
                        self.assertGreater(abs(math.log(end / closed_form_upper(*case))), 2 * TOL)

    def test_an_unresolved_fit_is_refused(self):
        """Neither the first search nor the one in standard deviations gives a certificate: no fit."""
        prob = problem(*ORDINARY[0][:4])
        with refused_searches():
            r = prob.fit(None, None)
            plain = fd.resolved_fit(lambda x: 0.5 * (x[0] - 1.0) ** 2, [0.0])
        self.assertFalse(r.ok)
        self.assertEqual(r.reasons, ["no_certificate"])
        self.assertEqual((plain.ok, plain.reasons), (False, ["no_certificate"]))

    def test_a_refused_fit_gives_no_end(self):
        prob = problem(*CASES[1][:4])
        best = prob.fit(None, None)
        cl = CASES[1][4]
        sigma = iv.wald_interval(prob, best, cl, "unified")["sigma"]
        with refused_searches():
            self.assertIsNone(iv.profile_interval(prob, best, cl, "unified", sigma)["upper"])

    def test_ordinary_ends_keep_their_values(self):
        for case in ORDINARY:
            with self.subTest(case):
                end = printed_upper(case)
                self.assertLess(abs(math.log(end / closed_form_upper(*case))), 1e-5)
                with mock.patch.object(iv, "_certified", return_value=True):
                    self.assertLess(abs(printed_upper(case) / end - 1.0), 1e-5)

    def test_step_error_of_the_gradient(self):
        # a parabola has no step error; x - ln x in units of w has third derivative 2 at its minimum, so the error of
        # the gradient there is (h / w)^2 / 3
        flat = fd.newton_fit(lambda x: 0.5 * (x[0] - 3.0) ** 2, [0.0])
        self.assertTrue(flat.ok)
        self.assertLess(flat.step_edm, 1e-12)
        w = 2e-4
        narrow = fd.newton_fit(lambda x: x[0] / w - math.log(x[0] / w) if x[0] > 0 else math.inf, [1.1 * w])
        self.assertTrue(narrow.ok, narrow.reasons)
        self.assertGreater(narrow.step_edm, 1e-3)

    def test_a_minimum_beside_the_edge_of_the_domain_is_not_refused(self):
        def edge(x):   # defined at the step 1e-4 from the minimum at 1, not at the doubled step
            return 0.5 * (x[0] - 1.0) ** 2 if x[0] < 1.0 + 1.5e-4 else math.inf
        self.assertEqual(fd.newton_fit(edge, [0.9]).step_edm, math.inf)
        r = fd.resolved_fit(edge, [0.9])
        self.assertTrue(r.ok, r.reasons)
        self.assertAlmostEqual(r.x[0], 1.0, places=9)
        self.assertAlmostEqual(r.curvature[0], 1.0, places=5)


if __name__ == "__main__":
    unittest.main()
