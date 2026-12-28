"""Wald sigmas from a finite-difference Hessian (sci-fix INTERVALS-WALD-STEP-ERROR). The fixed step 1e-4 max(1, |x|) was
too coarse for a nuisance known better than about 1e-3 in its own unit, and too fine for large counts, where the rounding of
-ln L enters the second differences. Both gave a wrong sigma without a message. Sigma is now checked with other steps; above
an estimated step error of 1 % (a choice, SIGMA_STEP_TOL) no sigma is given.

The expected sigmas are the exact observed information: closed forms, sympy.stats densities, scipy.differentiate."""
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402

try:
    import numpy as np
    from scipy import differentiate, stats
except ImportError:
    np = differentiate = stats = None
try:
    import sympy
    import sympy.stats as symbolic_stats
except ImportError:
    sympy = symbolic_stats = None

# n ~ Pois(s e), e measured as e +- width: n, e, width, start of s and e relative to the best fit
NARROW = ((12000, 0.0099, 0.0039, 0.95, 0.995), (7200, 0.011, 0.0056, 0.957, 1.018), (110, 0.0024, 0.002, 0.96, 0.968),
          (657, 0.0005416793128328253, 0.0001516408, 0.768, 1.302))
ORDINARY = ((25, 0.5, 0.05, 1.1, 0.9), (900, 0.2, 0.03, 1.1, 0.95), (12, 1.0, 0.3, 0.9, 1.1))
# two bins with one background factor each (Gaussian, width): counts, signal, background, widths
LARGE = (([348700, 175200], [8700.0, 5200.0], [340000.0, 170000.0], [0.25, 0.18]),
         ([345000, 192300], [15000.0, 2300.0], [330000.0, 190000.0], [0.15, 0.23]),
         ([370900, 2027370], [16900.0, 70370.0], [354000.0, 1957000.0], [0.28, 0.12]))
HOPELESS = ([1200000000, 900000000], [100000.0, 100000.0], [1200000000.0, 900000000.0], [0.3, 0.3])
TOL = 0.01


def exact_sigma(case):
    n, e, width = case[:3]
    return n / e * math.sqrt(1.0 / n + (width / e) ** 2)


def model(case):
    n, e, width, start_s, start_e = case

    def nll(theta):
        x = theta[0] * theta[1]
        if not (x > 0 and theta[1] > 0):
            return math.inf
        return x - n - n * math.log(x / n) + 0.5 * ((theta[1] - e) / width) ** 2
    return ms.from_callable(nll, [{"name": "s", "role": "poi", "init": start_s * n / e, "lower": 0.0},
                                  {"name": "e", "role": "nuisance", "init": start_e * e, "lower": 1e-12}])


def wald(spec):
    prob = iv.Problem(spec)
    best = prob.fit(None, None)
    return prob, best, iv.wald_interval(prob, best, 0.6827, "unified")


def card(case):
    observed, signal, background, widths = case
    backgrounds = [{"name": f"b{k}", "channel": "c", "yields": [b if j == k else 0.0 for j in range(2)],
                    "modifiers": [{"type": "constrained-normalization", "parameter": f"n{k}"}]}
                   for k, b in enumerate(background)]
    return {"schema": "model-spec/1", "poi": "mu", "ensemble": "conditional-fluctuated-aux",
            "channels": [{"name": "c", "role": "signal-region", "observed": observed}],
            "samples": [{"name": "s", "channel": "c", "yields": signal,
                         "modifiers": [{"type": "poi", "parameter": "mu"}]}] + backgrounds,
            "constraints": [{"parameter": f"n{k}", "form": "gaussian", "width": w} for k, w in enumerate(widths)],
            "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": -50.0}]
            + [{"name": f"n{k}", "role": "nuisance", "init": 0.0} for k in range(2)],
            "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}


def large_sigma(case):
    """At the best fit mu = 1, nuisances 0, where counts equal expectations: with the bin count n and the first derivative
    b r of the interpolated background, the bin measures mu with variance (n + (b r)^2) / s^2."""
    observed, signal, background, widths = case
    slope = [code4_slope(w) for w in widths]
    return 1.0 / math.sqrt(sum(s * s / (n + (b * r) ** 2) for n, s, b, r in zip(observed, signal, background, slope)))


def code4_slope(w):
    return ms.code4_poly(1.0 + w, 1.0 - w)[0]


def load(name):
    spec = importlib.util.spec_from_file_location(f"wald_step_{name}", PLUGIN / f"skills/hep-statistics/scripts/{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def cli(spec, *extra):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "card.json"
        path.write_text(json.dumps(spec), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = iv.main(["wald", "--model", str(path), "--cl", "0.6827", *extra])
    return code, json.loads(out.getvalue())


class WaldStep(unittest.TestCase):
    def sigma(self, case):
        out = wald(model(case))[2]
        self.assertIn("sigma", out)
        return out["sigma"]

    def test_sigma_against_the_closed_form(self):
        for case in NARROW:
            with self.subTest(case):
                self.assertLess(abs(self.sigma(case) / exact_sigma(case) - 1.0), TOL)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_sigma_against_the_sympy_information(self):
        """Oracle (third party): the inverse of the Hessian SymPy derives from the sympy.stats Poisson and normal densities."""
        s, e, n, e0, w, rate = sympy.symbols("s e n e0 w rate", positive=True)
        count = sympy.Symbol("count", positive=True, integer=True)
        poisson = symbolic_stats.density(symbolic_stats.Poisson("N", rate))(count).subs({rate: s * e, count: n})
        log_density = sympy.expand_log(sympy.log(poisson), force=True) + sympy.expand_log(
            sympy.log(symbolic_stats.density(symbolic_stats.Normal("E", e0, w))(e)), force=True)
        variance = (-sympy.hessian(log_density, (s, e))).inv()[0, 0]
        for case in NARROW:
            with self.subTest(case):
                put = {n: case[0], e0: sympy.Rational(str(case[1])), w: sympy.Rational(str(case[2]))}
                at = {s: put[n] / put[e0], e: put[e0]}
                expected = float(sympy.sqrt(variance.subs(at).subs(put)).evalf(20))
                self.assertLess(abs(self.sigma(case) / expected - 1.0), TOL)

    @unittest.skipIf(differentiate is None, "needs scipy")
    def test_sigma_against_scipy_derivatives(self):
        """Oracle (third party): scipy.differentiate.hessian of the scipy.stats densities, in units of the best fit."""
        for case in NARROW:
            with self.subTest(case):
                n, e, width = case[:3]

                def nll(u):
                    return -stats.poisson.logpmf(n, n * u[0] * u[1]) - stats.norm.logpdf(e * u[1], e, width)
                hess = differentiate.hessian(nll, np.array([1.0, 1.0]), initial_step=0.05).ddf
                expected = n / e * math.sqrt(np.linalg.inv(hess)[0, 0])
                self.assertLess(abs(self.sigma(case) / expected - 1.0), TOL)

    def test_sigma_does_not_depend_on_the_unit_of_the_nuisance(self):
        for case in NARROW:
            with self.subTest(case):
                n, e, width, start_s, start_e = case
                scaled = self.sigma((n, 1.0, width / e, start_s, start_e)) / e
                self.assertLess(abs(self.sigma(case) / scaled - 1.0), TOL)

    def test_sigma_at_large_counts(self):
        for case in LARGE:
            with self.subTest(case):
                code, out = cli(card(case))
                self.assertEqual(code, 0)
                self.assertLess(abs(out["sigma"] / large_sigma(case) - 1.0), TOL)

    def test_uncertainty_breakdown(self):
        tool = load("uncertainty_breakdown")
        for case in NARROW:
            with self.subTest(case):
                engine = tool.Engine(model(case))
                cov = engine.covariance(engine.fit().x)[0]
                self.assertLess(abs(math.sqrt(cov[(0, 0)]) / exact_sigma(case) - 1.0), TOL)

    def test_syst_templates(self):
        """9,705 and 7,822 events: the sigma of mu from one signal and two shape nuisances (code4p: slope (up - down) / 2)."""
        tool = load("syst_templates")
        content = [{"n": 9702, "b": 9521.0, "s": 181.0}, {"n": 7820, "b": 7749.0, "s": 71.0}]
        doc = {"bins": content, "nuisances": [
            {"name": "x", "kind": "background_shape", "interpolation": "code4p", "up": [11520.0, 8912.0], "down": [7522.0, 6586.0]},
            {"name": "y", "kind": "background_shape", "interpolation": "code4p", "up": [11810.0, 7749.0], "down": [7232.0, 7749.0]}]}
        ts = tool.TemplateSet(doc)
        r = tool.fit_set(ts, [float(c["n"]) for c in content], [0.0, 0.0], tool.Guard(ts, None), poi_lower=-50.0)
        # covariance of the bins V = diag(n) + sum of the shifts; 1 / sigma^2 = s^T V^-1 s
        x, y = (1999.0, 1163.0), (2289.0, 0.0)
        a, b, c = 9702 + x[0] ** 2 + y[0] ** 2, x[0] * x[1] + y[0] * y[1], 7820 + x[1] ** 2 + y[1] ** 2
        expected = math.sqrt((a * c - b * b) / (181.0 ** 2 * c - 2.0 * 181.0 * 71.0 * b + 71.0 ** 2 * a))
        self.assertTrue(r["ok"], r["reasons"])
        self.assertLess(abs(r["sigma_mu"] / expected - 1.0), TOL)

    def test_multi_era_joint_fit(self):
        tool = load("multi_era_fit")
        for case in LARGE:
            with self.subTest(case):
                out = tool.joint_fit(card(case), ["mu"], [0.6827])
                self.assertTrue(out.get("hessian_pd"))
                self.assertLess(abs(out["results"]["mu"]["sigma_hessian"] / large_sigma(case) - 1.0), TOL)


def rounded_sum():
    """The likelihood summed as nu - n ln nu, as a user's function may do: its rounding grows with the counts."""
    return mock.patch.object(ms.ModelSpec, "objective", ms.ModelSpec.nll, create=True)


class Refusal(unittest.TestCase):
    def test_a_card_of_two_billion_events(self):
        """The saturated sum keeps the digits that the sum of nu - n ln nu loses."""
        code, out = cli(card(HOPELESS))
        self.assertEqual(code, 0)
        self.assertLess(abs(out["sigma"] / large_sigma(HOPELESS) - 1.0), 1e-4)

    def test_no_sigma_above_the_limit(self):
        with rounded_sum():
            code, out = cli(card(HOPELESS))
        self.assertNotEqual(code, 0)
        self.assertIsNone(out.get("sigma"))
        self.assertIsNone(out.get("interval"))
        self.assertEqual(out["status"], "failed")            # the fit itself has no certificate
        self.assertEqual(out["global_fit"]["reasons"][-1], "no_certificate")

    def test_other_tools_name_the_reason(self):
        tool = load("multi_era_fit")
        with mock.patch.object(iv, "_step_error", side_effect=lambda at_scale, watch: (at_scale(1.0), math.inf)):
            out = tool.joint_fit(card(HOPELESS), ["mu"], [0.6827])
            engine = load("uncertainty_breakdown").Engine(ms.from_document(card(HOPELESS)))
            self.assertIsNone(engine.covariance(engine.fit().x)[0])
        self.assertFalse(out["hessian_pd"])
        self.assertEqual(out["no_covariance"], iv.STEP_REFUSAL)
        self.assertEqual(engine.no_covariance, iv.STEP_REFUSAL)

    def test_the_step_error_is_twice_the_largest_change(self):
        """Hessians of one parameter whose sigmas are 1, 1.02 and 0.99."""
        hess = {1.0: [[1.0]], 2.0: [[1.02 ** -2]], 3.0: [[0.99 ** -2]]}
        self.assertAlmostEqual(iv._step_error(lambda scale: hess[scale], [0])[1], 0.04, delta=1e-12)

    def test_a_wrong_hessian_that_is_stable_is_replaced(self):
        """Rounding can spoil the Hessians of all three steps in the same way: the differences along the principal axes show it."""
        def f(x):
            return 0.5 * (x[0] ** 2 + x[1] ** 2) + 0.9 * x[0] * x[1]
        wrong = [[1.0, 0.7], [0.7, 1.0]]
        first = [True]

        def stable(at_scale, watch, _own=iv._step_error):
            if first[0]:
                first[0] = False
                return wrong, 0.0
            return _own(at_scale, watch)
        with mock.patch.object(iv, "_step_error", stable):
            hess, _ = iv.checked_hessian(f, [0.0, 0.0], [0, 1], [0])
        self.assertAlmostEqual(hess[0][1], 0.9, delta=1e-6)

    def test_no_step_error_is_no_number(self):
        with mock.patch.object(iv, "_step_error", side_effect=lambda at_scale, watch: (at_scale(1.0), math.inf)):
            code, out = cli(card(LARGE[0]))
        self.assertNotEqual(code, 0)
        self.assertIsNone(out.get("sigma"))
        item = next(i for i in out["assumption_ledger"] if i["name"] == "sigma-step-error")
        self.assertEqual((item["result"], item["evidence"]["value"]), ("fail", 1.0))   # a number that JSON can hold

    def test_a_flat_direction_is_not_a_step_error(self):
        spec = ms.from_callable(lambda t: 0.5 * (t[0] + t[1] - 1.0) ** 2, [
            {"name": "s", "role": "poi", "init": 0.0}, {"name": "e", "role": "nuisance", "init": 1.0}])
        prob = iv.Problem(spec)
        out = iv.wald_interval(prob, iv.Fit([0.0, 1.0], 0.0, True), 0.9, "unified")
        self.assertFalse(out["hessian_pd"])
        self.assertNotIn("reason", out)

    def test_steps_stay_inside_the_domain(self):
        """The minimum of x - k ln x (in units of w) lies sqrt(k) standard deviations from the edge of the domain."""
        for k, w in ((1.0, 1e-5), (0.04, 1e-5), (0.04, 1e-7)):
            with self.subTest(k=k, w=w):
                def nll(t, k=k, w=w):
                    return t[0] / w - k * math.log(t[0] / w) if t[0] > 0 else math.inf
                hess, error = iv.checked_hessian(nll, [k * w], [0])
                self.assertLess(abs(hess[0][0] * w * w * k - 1.0), TOL)
                self.assertLessEqual(error, iv.SIGMA_STEP_TOL)


class Controls(unittest.TestCase):
    def test_negative_control_the_fixed_step_alone_is_wrong(self):
        with rounded_sum(), mock.patch.object(iv, "checked_hessian", lambda f, x, idx, watch=None: (iv._hessian(f, x, idx), 0.0),
                                              create=True):
            for case in NARROW:
                with self.subTest(case):
                    self.assertGreater(abs(wald(model(case))[2]["sigma"] / exact_sigma(case) - 1.0), TOL)
            for case in LARGE:
                with self.subTest(case):
                    self.assertGreater(abs(cli(card(case))[1]["sigma"] / large_sigma(case) - 1.0), TOL)

    def test_ordinary_sigmas_keep_their_values(self):
        for case in ORDINARY:
            with self.subTest(case):
                prob, best, out = wald(model(case))
                first = iv._inverse_hessian(iv._hessian(prob.nll_fn(), best.x, prob.free))
                self.assertEqual(out["sigma"], math.sqrt(first[0][0]))
                self.assertLess(out["step_error"], iv.SIGMA_STEP_TOL)


if __name__ == "__main__":
    unittest.main()
