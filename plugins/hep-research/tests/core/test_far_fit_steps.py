"""Fits whose steps go far out, and minima that a search from the usual starts does not reach: background errors from simulated events in an
exponential factor, a refused fit with a lower accepted one, a minimum on several kinks, the end of a level range, and a normalization of 0
that hides the nuisances of its factor (multi_era_fit.py). The expected numbers come from 60-digit arithmetic, from exact algebra, or from
the formulas written out here."""
import contextlib
import decimal
import io
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for folder in (ROOT, ROOT / "skills" / "hep-statistics" / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
from core.stats import fit_diagnostics, intervals as iv, likelihood_limits as ll, minima, model_spec as ms  # noqa: E402

CARDS = json.loads((Path(__file__).parent / "fixtures" / "far_fit_steps.json").read_text(encoding="utf-8"))
try:
    from scipy import optimize
except ImportError:
    optimize = None


def run(main, args, doc, flag="--input"):
    """(exit code or the exception, output) of a script."""
    printed = io.StringIO()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "input.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = main([*args, flag, str(path)])
            except SystemExit as end:
                code = end.code
            except ArithmeticError as error:
                code = repr(error)
    try:
        return code, json.loads(printed.getvalue())
    except ValueError:
        return code, {}


def exact(n, s, b0, sig):
    """ln L of one bin at the profiled background, in 700 digits; None where the yield is not positive."""
    with decimal.localcontext() as c:
        c.prec, c.Emax, c.Emin = 700, 10 ** 7, -10 ** 7
        n, s, b0, var = (decimal.Decimal(v) for v in (n, s, b0, sig))
        var *= var
        p = s + b0 + var
        b = max(b0 + ((max(p * p + 4 * var * (n - s - b0), decimal.Decimal(0))).sqrt() - p) / 2, decimal.Decimal(0), -s)
        nu = s + b
        if nu < 0 or nu == 0 and n > 0:
            return None
        c.prec = 60
        return (n * nu.ln() if n > 0 else 0) - nu - (b - b0) ** 2 / (2 * var)


def shape_value(doc, mu, theta):
    """-ln L above the saturated model of a shape card with normalizations and templates of any code, mc_stat profiled by golden section."""
    def factor(d, t, hi, lo):
        code, up, down = d["interpolation"], hi - 1.0, lo - 1.0
        if code == "code0":
            return 1.0 + (up * t if t > 0 else -down * t)
        return hi ** t if t > 0 else lo ** -t        # code1, and code4 outside of -1 to 1
    total = sum(t * t / 2.0 for t in theta)
    for i, row in enumerate(doc["bins"]):
        s, b = mu * row["s"], row["b"]
        for d, t in zip(doc["nuisances"], theta):
            shape = d["kind"].endswith("shape")
            nominal = row["b" if d["kind"].startswith("background") else "s"]
            f = factor(d, t, d["up"][i] / nominal, d["down"][i] / nominal) if shape else factor(d, t, d["hi"], d["lo"])
            s, b = (s, b * f) if d["kind"].startswith("background") else (s * f, b)
        sig, n = row["mc_stat"] / row["b"] * b, row["n"]

        def term(x, s=s, b=b, sig=sig, n=n):
            return s + x - n + n * math.log(n / (s + x)) + (x - b) ** 2 / (2 * sig * sig)
        low, up = max(b - 8 * sig, 1e-9), b + 8 * sig
        for _ in range(90):
            one, two = up - 0.618034 * (up - low), low + 0.618034 * (up - low)
            low, up = (low, two) if term(one) < term(two) else (one, up)
        total += term(0.5 * (low + up))
    return total


def lowest(f, starts, lower=None):
    """The lowest Nelder-Mead end of f from the starts, the first parameter at least lower."""
    def inside(z):
        try:
            return f(z) if lower is None or z[0] >= lower else 1e12
        except (ValueError, OverflowError, ZeroDivisionError, TypeError):
            return 1e12
    ends = [optimize.minimize(inside, s, method="Nelder-Mead", options={"maxiter": 3000, "xatol": 1e-7, "fatol": 1e-9}) for s in starts]
    return min(ends, key=lambda e: e.fun)


class FarOut(unittest.TestCase):
    """0.93.0 to d3710168c: ZeroDivisionError in _ll1 or OverflowError in _b_hat."""

    def test_one_bin_against_exact_arithmetic(self):
        rng, checked = random.Random(8), 0
        cases = [(1000.5, 40.0, 1e-165, 1e-167), (3, 0.0, 1e-250, 1e-252), (3, 7.0, 1e150, 1e148), (0, 5.0, 1e160, 1e158),
                 (1000000.0, 0.0, 1e70, 1e63), (12, 1e200, 1e-200, 1e-202), (0, -524.1, 7223.6, 7223.6)]
        for _ in range(400):
            b0 = 10 ** rng.choice((rng.uniform(-300, 300), rng.uniform(-165, -135), rng.uniform(60, 165), rng.uniform(0, 20)))
            cases.append((rng.choice((0, 3, 1000.5, 1e6)), rng.choice((0.0, 10 ** rng.uniform(-300, 300), 10 ** rng.uniform(-2, 4), b0 * rng.random())),
                          b0, b0 * rng.choice((0.01, 0.05, 1e-7, 1.0))))
        bad = []
        for n, s, b0, sig in cases:
            true = exact(n, s, b0, sig)
            try:
                got = ll._ll1(n, s, ll._b_hat(n, s, b0, sig), b0, sig)
            except ArithmeticError as error:
                got = repr(error)
            if true is None or true < -4e299:
                right = got <= ll.NEG / 2 if isinstance(got, float) else False
            else:
                checked += 1
                right = isinstance(got, float) and abs(got - float(true)) <= 1e-8 * max(1.0, abs(float(true)))
            if not right:
                bad.append((n, s, b0, sig, got, true and float(true)))
        self.assertEqual(bad, [])
        self.assertGreater(checked, 350)

    def test_the_likelihood_is_finite_near_the_edge_and_infinite_beyond(self):
        doc = {"bins": [{"n": 10, "b": 5.0, "s": 8.0, "mc_stat": 0.1}], "nuisances": [
            {"name": "x", "kind": "background_norm", "interpolation": "code1", "hi": 0.1, "lo": 0.5}]}
        model = ll._ShapeModel(*ll._load_shape(doc, asymptotic=True))
        values = []
        for t in (150.0, 160.0, 170.0, 300.0, 1e160):
            try:
                values.append(model.nll(1.0, [t], model.n, model.aux_obs()))
            except ArithmeticError as error:
                values.append(repr(error))
        for t, got in zip((150.0, 160.0, 170.0, 300.0), values):          # the background is 0 there
            self.assertIsInstance(got, float)
            self.assertAlmostEqual(got, 8.0 - 10 * math.log(8.0) + 0.5 * t * t, delta=1e-6)
        doc["nuisances"][0].update(interpolation="code0", hi=1.1, lo=0.9)          # this factor stays finite, the square of t does not
        model = ll._ShapeModel(*ll._load_shape(doc, asymptotic=True))
        try:
            values.append(model.nll(1.0, [1e160], model.n, model.aux_obs()))
        except ArithmeticError as error:
            values.append(repr(error))
        self.assertEqual(values[-2:], [math.inf, math.inf])

    @unittest.skipIf(optimize is None, "needs SciPy")
    def test_the_tools_end_with_the_right_numbers(self):
        """Oracle: the formulas of shape_value, 25 starts. The four inputs ended with a traceback."""
        import syst_templates as st
        rng = random.Random(6)
        for key, args in (("significance", ["shape-significance", "--seed", "1", "--toys", "0"]), ("goodness_of_fit", ["shape-gof", "--seed", "1", "--toys", "0"]),
                          ("limit", ["shape-limit", "--seed", "1", "--toys", "0"]), ("template_fit", ["fit", "--compare-on", "observed"])):
            with self.subTest(key):
                doc = CARDS[key]
                code, out = run(st.main if key == "template_fit" else ll.main, args, doc)
                self.assertEqual(code, 0, out)
                k, wide = len(doc["nuisances"]), sum(b["n"] - b["b"] for b in doc["bins"]) / sum(b["s"] for b in doc["bins"])
                starts = [[max(rng.uniform(0, 2) * wide, 0.1), *(rng.gauss(0, 1.5) for _ in range(k))] for _ in range(25)]
                best = lowest(lambda z, doc=doc: shape_value(doc, z[0], z[1:]), starts, 0.0)
                if key == "goodness_of_fit":
                    self.assertAlmostEqual(out["statistic"], 2 * best.fun, delta=1e-3)
                elif key == "significance":
                    none = lowest(lambda z, doc=doc: shape_value(doc, 0.0, z), [s[1:] for s in starts])
                    self.assertAlmostEqual(out["q0_observed"], 2 * (none.fun - best.fun), delta=1e-3)
                elif key == "template_fit":
                    self.assertAlmostEqual(shape_value(doc, out["result"]["mu_hat"], list(out["result"]["theta"].values())), best.fun, delta=1e-3)
                else:
                    self.assertAlmostEqual(out["best_fit_mu"], best.x[0], delta=2e-2)

    def test_a_card_far_out_is_outside_the_domain(self):
        """The square of a nuisance of 1e160 left the range of a double, where its factor stays 1: OverflowError out of the fits of intervals.py."""
        doc = {"schema_version": "1.0", "name": "card", "poi": "mu", "channels": [{"name": "a", "role": "signal-region", "observed": [12]}],
               "samples": [{"name": "s", "channel": "a", "yields": [5.0], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                           {"name": "b", "channel": "a", "yields": [10.0], "modifiers": [{"type": "constrained-normalization", "parameter": "t", "hi": 1.0, "lo": 1.05}]}],
               "constraints": [{"parameter": "t", "form": "gaussian", "aux_id": "a0", "width": 0.1}],
               "parameters": [{"name": "mu", "role": "poi", "init": 1.0}, {"name": "t", "role": "nuisance", "constraint": "a0", "init": 0.0}]}
        model = ms.from_document(doc)
        for f in (model.nll, model.objective):
            for t in (1e160, -1e160):
                try:
                    got = f([1.0, t])
                except (ArithmeticError, ms.ModelEvaluationError) as error:
                    got = repr(error)
                self.assertEqual(got, math.inf)
            self.assertLess(f([1.0, 1e100]), math.inf)


class RefusedOrShort(unittest.TestCase):
    def test_an_accepted_lower_fit_replaces_a_refused_one(self):
        """The first fit failed in a valley 42.5 above the minimum; the search found the minimum at mu = 0, and the result was refused all
        the same. Oracle: q0 = 0, because -ln L rises from the best conditional point at mu = 0 into mu > 0."""
        doc = CARDS["refused_then_lower"]
        code, out = run(ll.main, ["shape-significance", "--seed", "1", "--toys", "0"], doc)
        self.assertEqual((code, out["status"], out["q0_observed"]), (0, "ok", 0.0))
        self.assertEqual(out["fit_diagnostics"]["events"]["refused_fit_superseded"], 1)

    def test_a_refused_fit_without_a_lower_accepted_one_still_refuses(self):
        """Negative controls: nothing else is found, or the lower fit is refused as well."""
        doc = CARDS["refused_then_lower"]
        with mock.patch.object(ll._ShapeModel, "_others", lambda *a, **k: []):
            code, out = run(ll.main, ["shape-significance", "--seed", "1", "--toys", "0"], doc)
        self.assertEqual((code, out["status"]), (1, "failed"))
        real, calls = ll._ShapeModel._glob_from, []

        def refused(model, *args):
            calls.append(1)
            got = real(model, *args)
            if len(calls) == 2:          # the one that ends lower; no later failure may hide that this one counts
                model.log.fail("refused_by_the_test")
            return got
        with mock.patch.object(ll._ShapeModel, "_glob_from", refused):
            code, out = run(ll.main, ["shape-significance", "--seed", "1", "--toys", "0"], doc)
        self.assertGreater(len(calls), 1)
        self.assertEqual((code, out["status"]), (1, "failed"))

    def test_only_the_replaced_failure_is_taken_back(self):
        log = fit_diagnostics.FitLog()
        log.fail("earlier")
        before = log.refused()
        log.fail("replaced")
        log.superseded(before)
        self.assertEqual((log.failures(), dict(log.reasons["observed"])), (1, {"earlier": 1}))

    def test_a_minimum_on_several_kinks_beside_an_accepted_point(self):
        """A point 2e-5 widths beside three kinks was accepted by the search, and then refused for its curvature. Oracle: -ln L rises from
        theta = 0 to all sides, and mu_hat there is (n - b) / s. The curvature differs from side to side, so the error is not defined there,
        and it depends on the last digit (the processor) whether the search ends on the kinks or 5e-5 widths beside them: an error given
        there lies between those of the sides, the square root of n + sum (b ln k)^2, over s, with the k of each side."""
        import syst_templates as st
        doc = CARDS["minimum_on_kinks"]
        ts = st.TemplateSet(doc)
        fit = st.Run("fit", compare_on="observed").fit(ts)
        self.assertTrue(fit["ok"], fit["reasons"])
        row = doc["bins"][0]
        self.assertAlmostEqual(fit["mu_hat"], (row["n"] - row["b"]) / row["s"], delta=1e-3)
        self.assertLess(max(map(abs, fit["theta"].values())), 1e-3)
        if fit["sigma_mu"] is None:
            self.assertIn("no_sigma", fit)
        else:
            steps = [[abs(math.log(d["hi"])), abs(math.log(d["lo"]))] if d["interpolation"] == "code1" else [abs(d["hi"] - 1), abs(d["lo"] - 1)]
                     for d in doc["nuisances"]]
            low, high = (math.sqrt(row["n"] + sum((row["b"] * side(v)) ** 2 for v in steps)) / row["s"] for side in (min, max))
            self.assertTrue(low < fit["sigma_mu"] < high, (low, fit["sigma_mu"], high))
        for signs in ((a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)):
            for size in (1e-3, 0.1, 1.0) if any(signs) else ():
                near = min(ts.model.nll(m, [size * v for v in signs], [row["n"]], [0.0] * 3) for m in (fit["mu_hat"] + 1e-3 * d for d in range(-4000, 4001, 5)))
                self.assertGreater(near, fit["nll"] - 1e-7)

    def test_the_end_of_a_long_level_range(self):
        """Two bins and three free normalizations: -ln L is level along a line, which ends where fa meets its bounds. Oracle: the solution of
        the two linear equations there. The range ended at 64903.45."""
        doc = CARDS["level_range"]
        code, out = run(iv.main, ["profile", "--cl", "0.95"], doc, "--model")
        n, (a, b, s) = doc["channels"][0]["observed"], [x["yields"] for x in doc["samples"]]
        ends = []
        for fa in (1.3, -1000.0):
            left = [n[i] - fa * a[i] for i in (0, 1)]
            ends.append((b[0] * left[1] - b[1] * left[0]) / (b[0] * s[1] - b[1] * s[0]))
        self.assertIn("mu_hat_range", out)
        got = out["mu_hat_range"]
        self.assertAlmostEqual(got["from"], ends[0], delta=1.0)          # -ln L may rise by the tolerance of a fit, 0.5 here
        self.assertAlmostEqual(got["to"], ends[1], delta=1.0)
        self.assertLess(got["from"], ends[0])
        self.assertGreater(got["to"], ends[1])


class Eras(unittest.TestCase):
    """multi_era_fit.py. One era with fewer events than its background pulls the normalization to 0; another has an excess that a small
    signal explains only with a large factor of its nuisances. -ln L has a minimum at 0 and one far from it."""

    def fit(self, key):
        import multi_era_fit
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "card.json"
            code, out = run(multi_era_fit.main, ["fit", "--cl", "0.95", "--model-out", str(path)], CARDS[key])
            return code, out, json.loads(path.read_text(encoding="utf-8"))

    def test_the_lower_minimum_away_from_the_bound(self):
        """Oracle: the value of -ln L at a point given here. The fit stopped at a normalization of 0, 4.38 and 3.55 above the minimum. In the
        second input the minimum is reached only with one nuisance displaced as well."""
        for key, rise, point in (("eras", 4.3, {"norm": 1.2238, "n0": 3.4591, "n1#0": -1.1802, "n1#1": 3.6210, "n1#2": -0.4036, "n2": 1.1889}),
                                 ("eras_one_nuisance_far", 3.5, {"norm": 0.71477, "n0#0": 1.0110, "n0#1": 7.5635, "n0#2": -0.1579, "n1": 2.7795})):
            with self.subTest(key):
                code, out, card = self.fit(key)
                self.assertEqual(code, 0, out)
                model = ms.from_document(card.get("payload", card))
                f = iv.Problem(model, "norm").nll_fn()
                theta = out["joint_fit"]["theta"]
                self.assertLess(f([theta[n] for n in model.names]), f([point[n] for n in model.names]) + 1e-6)
                self.assertGreater(f([0.0] * len(point)), f([theta[n] for n in model.names]) + rise)
                self.assertAlmostEqual(theta["norm"], point["norm"], delta=2e-3)
                self.assertTrue(any(w.startswith("several-minima:") for w in out["warnings"]), out["warnings"])

    def test_a_second_minimum_is_reported_with_a_fit_on_the_bound(self):
        """The minimum is at 0, so that no interval is given; the warning was lost with it."""
        code, out, _ = self.fit("eras_second_higher")
        self.assertEqual((code, out["joint_fit"]["theta"]["norm"]), (1, 0.0))
        self.assertTrue(any(w.startswith("several-minima:") for w in out["warnings"]), out["warnings"])

    def test_the_format_has_no_factor_on_one_side(self):
        """Every factor of an era nuisance is 1 + width up and 1 - width down (code4): its two variations lie on different sides."""
        _, _, card = self.fit("eras")
        found = [m for s in card.get("payload", card)["samples"] for m in s["modifiers"] if m["type"] == "constrained-normalization"]
        self.assertTrue(found)
        for m in found:
            self.assertAlmostEqual(m["hi"] + m["lo"], 2.0, delta=1e-12)

    def test_the_points_off_a_bound(self):
        """f = 3 x with x >= 0: the points raise f by the wanted sizes within a factor of 2; an upper bound mirrors them, and nothing beyond
        the other bound is proposed."""
        def f(x):
            return 3.0 * abs(x[0]), None, None
        for lower, upper, sign in (([0.0, None], [None, None], 1.0), ([None, None], [0.0, None], -1.0)):
            points = minima.off_bound(f, [0.0, 7.0], 0, lower, upper)
            self.assertEqual(len(points), len(minima.OFF_BOUND))
            for p, rise in zip(points, minima.OFF_BOUND):
                self.assertEqual((p[1], math.copysign(1.0, p[0])), (7.0, sign))
                self.assertTrue(0.5 * rise <= f(p)[0] <= rise, (p, rise))
        self.assertTrue(all(p[0] <= 2.0 for p in minima.off_bound(f, [0.0, 7.0], 0, [0.0, None], [2.0, None])))


if __name__ == "__main__":
    unittest.main()
