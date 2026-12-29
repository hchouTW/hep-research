"""syst_templates.py fit, TEMPLATE-FIT-KINK-SIGMA: the error of mu when the best fit lies on the kink of a piecewise interpolation (code0, code1).

At theta = 0 the slope of the yields changes, so differences taken across it mix the two sides: with variations that lie on one side of the
nominal yields the correlation with mu cancelled, and the error came out far too small. Oracles: the error on each side, where -ln L is
smooth, from the closed form of one bin, from SymPy derivatives and from scipy.differentiate. The counts are the expected ones at mu = 1, so
the best fit is (1, 0). All inputs SYNTHETIC."""
import importlib.util
import itertools
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("template_error_at_a_kink", ROOT / "skills" / "hep-statistics" / "scripts" / "syst_templates.py")
syst_templates = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(syst_templates)


def norm(name, kind, code, hi, lo):
    return {"name": name, "kind": kind, "interpolation": code, "hi": hi, "lo": lo}


ONE_BIN = [{"n": 640, "b": 612.0, "s": 28.0}]
TWO_BINS = [{"n": 120, "b": 100.0, "s": 20.0}, {"n": 210, "b": 200.0, "s": 10.0}]
SAME_SIDE = [norm("a", "background_norm", "code0", 0.98, 0.95), norm("b", "background_norm", "code1", 1.1, 1.06)]
UNEQUAL = [norm("a", "background_norm", "code0", 1.2, 0.99)]
EQUAL = [norm("a", "background_norm", "code0", 1.1, 0.9)]
SHAPE = [{"name": "a", "kind": "background_shape", "interpolation": "code0", "up": [106.0, 204.0], "down": [103.0, 209.0]},
         norm("b", "signal_norm", "code1", 1.1, 1.05)]


def fit(bins, nuisances):
    return syst_templates.Run("fit", compare_on="observed").fit(syst_templates.TemplateSet({"bins": bins, "nuisances": nuisances, "cl": 0.95}))


def yields(bins, nuisances, signs, x, power):
    """Expected counts with each nuisance on the given side of 0 (its variation continued to both sides)."""
    signal, background, shift = 1, 1, [0] * len(bins)
    for d, sign, t in zip(nuisances, signs, x[1:]):
        if d["kind"] == "background_shape":
            shift = [v + sign * t * (w - b["b"]) for v, w, b in zip(shift, d["up" if sign > 0 else "down"], bins)]
            continue
        k = d["hi" if sign > 0 else "lo"]
        factor = 1 + sign * t * (k - 1) if d["interpolation"] == "code0" else power(k, sign * t)
        signal, background = (signal * factor, background) if d["kind"] == "signal_norm" else (signal, background * factor)
    return [x[0] * b["s"] * signal + (b["b"] + v) * background for b, v in zip(bins, shift)]


def sides(nuisances):
    return itertools.product((1, -1), repeat=len(nuisances))


class ErrorAtAKink(unittest.TestCase):
    def check(self, bins, nuisances, errors):
        got = fit(bins, nuisances)
        self.assertTrue(got["ok"], got["reasons"])
        self.assertAlmostEqual(got["mu_hat"], 1.0, delta=1e-4)
        if got["sigma_mu"] is None:
            self.assertIn("no_sigma", got)
        else:
            self.assertGreater(got["sigma_mu"], 0.97 * min(errors))
            self.assertLess(got["sigma_mu"], 1.03 * max(errors))
        return got["sigma_mu"]

    def closed_form(self, nuisances):
        """One bin with the expected count: the square root of n + sum (b d)^2, over s, with the relative step d of each side."""
        def step(d, sign):
            k = d["hi" if sign > 0 else "lo"]
            return k - 1 if d["interpolation"] == "code0" else math.log(k)
        n, b, s = (ONE_BIN[0][key] for key in ("n", "b", "s"))
        return [math.sqrt(n + sum((b * step(d, sign)) ** 2 for d, sign in zip(nuisances, signs))) / s for signs in sides(nuisances)]

    def test_one_bin_against_the_closed_form(self):
        for nuisances in (SAME_SIDE, SAME_SIDE[:1], SAME_SIDE[1:], UNEQUAL):
            with self.subTest(nuisances=[d["name"] for d in nuisances]):
                self.check(ONE_BIN, nuisances, self.closed_form(nuisances))

    def test_an_error_between_the_sides_is_kept(self):
        errors = self.closed_form(UNEQUAL)
        self.assertGreater(max(errors), 4 * min(errors))
        self.assertIsNotNone(self.check(ONE_BIN, UNEQUAL, errors))

    def test_equal_sides_keep_their_error(self):
        """Invariant: a code0 factor with equal steps has no kink, and its error is the closed form."""
        want = self.closed_form(EQUAL)
        self.assertAlmostEqual(want[0], want[1], places=12)
        self.assertAlmostEqual(self.check(ONE_BIN, EQUAL, want), want[0], delta=1e-3 * want[0])

    def test_against_the_sympy_derivatives(self):
        import sympy as sp
        for bins, nuisances in ((TWO_BINS, SHAPE), (ONE_BIN, SAME_SIDE)):
            x = sp.symbols(f"x0:{1 + len(nuisances)}", real=True)
            errors = []
            for signs in sides(nuisances):
                nll = sum(v - b["n"] * sp.log(v) for v, b in zip(yields(bins, nuisances, signs, x, sp.Pow), bins)) + sum(t ** 2 for t in x[1:]) / 2
                hess = sp.hessian(nll, x).subs(dict(zip(x, [1.0] + [0.0] * len(nuisances)))).evalf()
                errors.append(math.sqrt(hess.inv()[0, 0]))
            self.check(bins, nuisances, errors)

    def test_against_the_scipy_derivatives(self):
        import numpy as np
        from scipy import differentiate, stats
        for bins, nuisances in ((TWO_BINS, SHAPE), (TWO_BINS, SAME_SIDE)):
            errors = []
            for signs in sides(nuisances):
                def nll(x, signs=signs, bins=bins, nuisances=nuisances):
                    return (sum(-stats.gamma.logpdf(v, b["n"] + 1) for v, b in zip(yields(bins, nuisances, signs, x, np.power), bins))
                            - sum(stats.norm.logpdf(t) for t in x[1:]))
                hess = differentiate.hessian(nll, np.array([1.0] + [0.0] * len(nuisances)), initial_step=0.1).ddf
                errors.append(math.sqrt(np.linalg.inv(hess)[0, 0]))
            self.check(bins, nuisances, errors)

    def test_negative_control_differences_across_the_kink(self):
        """Without the errors of the sides the printed error is far below each of them."""
        with mock.patch.object(syst_templates, "_errors_of_the_sides", lambda *a: [0.0, math.inf]):
            got = fit(ONE_BIN, SAME_SIDE[1:])
        self.assertLess(got["sigma_mu"], 0.8 * min(self.closed_form(SAME_SIDE[1:])))


if __name__ == "__main__":
    unittest.main()
