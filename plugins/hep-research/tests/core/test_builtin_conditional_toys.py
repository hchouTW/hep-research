"""Conditional toys of the builtin binned-poisson model (core/stats/model_spec.py): the nuisances they are generated at
are the conditional best fit within the bounds of the parameter table, wherever the fit starts. Expected values:
scipy.optimize.brentq on analytic derivatives, and the KKT conditions (sufficient: the likelihood is convex)."""
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import optimize
except ImportError:  # the optional numerical stack
    np = optimize = None

from core.stats import model_spec  # noqa: E402

KINDS = ("conditional-fluctuated-aux", "conditional-fixed-aux")


def card(observed, samples, constraints=(), parameters=None):
    """samples: (name, yields, modifier type, parameter); parameters: (name, role, init, lower, upper)."""
    doc = {"schema": "model-spec/1", "poi": "mu", "ensemble": "plug-in", "constraints": list(constraints),
           "nll": {"family": "binned-poisson", "constants": "theta-free-dropped",
                   "implementation": {"kind": "builtin", "ref": "binned-poisson"}},
           "channels": [{"name": "c", "role": "signal-region", "observed": list(observed)}],
           "samples": [{"name": n, "channel": "c", "yields": list(y), "modifiers": [{"type": t, "parameter": p}]}
                       for n, y, t, p in samples]}
    if parameters is not None:
        doc["parameters"] = [{"name": n, "role": r, "init": i, **({} if a is None else {"lower": a}),
                              **({} if b is None else {"upper": b})} for n, r, i, a, b in parameters]
    return doc


def generated_at(doc, theta, kind="conditional-fixed-aux"):
    return model_spec.from_document(doc).toy_generator(kind, theta)(random.Random(1), 0).theta_gen


@unittest.skipUnless(optimize, "NumPy and SciPy are optional dependencies")
class ConditionalToys(unittest.TestCase):
    OBSERVED, SIGNAL, BACKGROUND = (6600, 7600), (4000.0, 1000.0), (2500.0, 7000.0)

    def two_bins(self, init):
        return card(self.OBSERVED, [("s", self.SIGNAL, "poi", "mu"), ("b", self.BACKGROUND, "free-normalization", "b")],
                    parameters=[("mu", "poi", 1.0, None, None), ("b", "nuisance", init, 0.0, 3.0)])

    def test_a_start_on_a_bound_is_released(self):
        def slope(b):
            return sum(y - n * y / (1.4 * s + b * y) for n, s, y in zip(self.OBSERVED, self.SIGNAL, self.BACKGROUND))
        best = optimize.brentq(slope, 0.01, 2.9)
        for kind in KINDS:
            for init in (0.0, 3.0):
                with self.subTest(kind=kind, init=init):
                    self.assertAlmostEqual(generated_at(self.two_bins(init), {"mu": 1.4, "b": init}, kind)[1], best, delta=1e-5)

    def test_a_best_fit_on_a_bound_is_reached_from_inside(self):
        # no parameter table: a and b start at 1 with lower bound 0. The best fit has a = 0 (the derivative of -ln L in
        # a is positive there), and b is then the root of its own derivative
        observed, signal, a, b = (700, 1900), (500.0, 500.0), (1000.0, 900.0), (300.0, 1000.0)
        doc = card(observed, [("s", signal, "poi", "mu"), ("a", a, "free-normalization", "a"), ("b", b, "free-normalization", "b")])

        def slope(y, v):
            return sum(yk - n * yk / (s + v * bk) for n, s, yk, bk in zip(observed, signal, y, b))
        best = optimize.brentq(lambda v: slope(b, v), 0.01, 5.0)
        self.assertGreater(slope(a, best), 0.0)
        got = generated_at(doc, {"mu": 1.0, "a": 1.0, "b": 1.0})
        self.assertAlmostEqual(got[2], best, delta=1e-5)
        self.assertAlmostEqual(got[1], 0.0, delta=1e-9)

    def test_conditional_best_fit_against_the_sympy_root(self):
        """Oracle (symbolic): the likelihood equations are derived by SymPy from sympy.stats' Poisson densities. (1) One
        nuisance: a quadratic with one positive root, reached from either bound of the table. (2) Two nuisances: with
        a = 0 the equation of b has one positive root and the derivative in a there is positive, so the best fit is on
        the bound a = 0 (the likelihood is convex). Tolerance 1e-5; negative control: the start values, where the toys
        were generated before the fix, are far from the roots."""
        try:
            import sympy as sp
            from sympy.stats import Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        a, b, rate = sp.symbols("a b rate", positive=True)

        def slope(counts, nus, parameter):
            return sum(sp.diff(-sp.expand_log(sp.log(density(Poisson("N", rate))(n)), force=True), rate).subs(rate, nu)
                       * sp.diff(nu, parameter) for n, nu in zip(counts, nus))

        def root(expression):
            (found,) = sp.solve(sp.numer(sp.together(expression)), b)     # b > 0: one root
            return found
        nus = [sp.Rational(7, 5) * int(s) + b * int(y) for s, y in zip(self.SIGNAL, self.BACKGROUND)]
        best = float(root(slope(self.OBSERVED, nus, b)))
        self.assertGreater(min(best, 3.0 - best), 0.5)
        for kind in KINDS:
            for init in (0.0, 3.0):
                with self.subTest(kind=kind, init=init):
                    self.assertAlmostEqual(generated_at(self.two_bins(init), {"mu": 1.4, "b": init}, kind)[1], best, delta=1e-5)
        counts, signal, first, second = (700, 1900), (500, 500), (1000, 900), (300, 1000)
        nus = [s + a * x + b * y for s, x, y in zip(signal, first, second)]
        edge = root(slope(counts, nus, b).subs(a, 0))
        self.assertGreater(sp.N(slope(counts, nus, a).subs({a: 0, b: edge}), 30), 0)
        self.assertGreater(abs(float(edge) - 1.0), 0.1)
        doc = card(counts, [("s", signal, "poi", "mu"), ("a", first, "free-normalization", "a"),
                            ("b", second, "free-normalization", "b")])
        got = generated_at(doc, {"mu": 1.0, "a": 1.0, "b": 1.0})
        self.assertAlmostEqual(got[1], 0.0, delta=1e-9)
        self.assertAlmostEqual(got[2], float(edge), delta=1e-5)

    def test_a_start_outside_the_domain_of_the_likelihood(self):
        # a Poisson constrained factor starts at 0, where its constraint term is infinite
        doc = card([130], [("s", [20.0], "poi", "mu"), ("b", [100.0], "constrained-normalization", "a")],
                   [{"parameter": "a", "form": "poisson", "width": 0.2}],
                   [("mu", "poi", 1.0, None, None), ("a", "nuisance", 1.0, 0.0, None)])
        best = optimize.brentq(lambda a: 100.0 - 130 * 100.0 / (20.0 + 100.0 * a) + 25.0 - 25.0 / a, 0.01, 5.0)
        self.assertAlmostEqual(generated_at(doc, {"mu": 1.0, "a": 0.0})[1], best, delta=1e-5)

    def test_a_fit_step_that_overflows_a_factor_is_rejected(self):
        # data far below the expectation: the Newton fit tries theta near 6e5, where 1.2 ** theta overflows
        def code4(t):     # HistFactory code 4 with hi = 1.2, lo = 0.8 and its derivative, for t <= -1 only
            return 0.8 ** -t, -0.8 ** -t * math.log(0.8)

        def lognormal(t):
            return math.exp(math.log1p(0.2) * t), math.log1p(0.2) * math.exp(math.log1p(0.2) * t)
        for form, factor in (("gaussian", code4), ("lognormal", lognormal)):
            doc = card([42], [("s", [30.0], "poi", "mu"), ("b", [90.0], "constrained-normalization", "k")],
                       [{"parameter": "k", "form": form, "width": 0.2}])

            def slope(t, _f=factor):
                f, d = _f(t)
                return 90.0 * d * (1.0 - 42.0 / (30.0 + 90.0 * f)) + t
            best = optimize.brentq(slope, -8.0, -1.0)
            for kind in KINDS:
                with self.subTest(form=form, kind=kind):
                    self.assertAlmostEqual(generated_at(doc, {"mu": 1.0, "k": 0.0}, kind)[1], best, delta=1e-4)

    def test_an_expectation_that_overflows_is_outside_the_domain(self):
        for form in ("gaussian", "lognormal"):
            doc = card([42], [("s", [30.0], "poi", "mu"), ("b", [90.0], "constrained-normalization", "k")],
                       [{"parameter": "k", "form": form, "width": 0.2}])
            with self.subTest(form=form):
                self.assertEqual(model_spec.from_document(doc).nll([1.0, 1e6]), math.inf)

    def test_random_models_satisfy_the_kkt_conditions(self):
        rng = np.random.default_rng(20261225)
        failed, at_bound = [], 0
        for index in range(60):
            k = int(rng.integers(1, 4))
            y, s = rng.uniform(100, 5000, (k, k + 1)), rng.uniform(100, 5000, k + 1)
            n = rng.poisson(s + rng.uniform(0, 1.5, k) @ y)
            hi = np.where(rng.random(k) < 0.5, np.inf, 1.2)
            start = np.where(rng.random(k) < 0.4, 0.0, np.where(np.isfinite(hi) & (rng.random(k) < 0.4), hi, 1.0))
            names = [f"b{j}" for j in range(k)]
            doc = card([int(v) for v in n], [("s", s.tolist(), "poi", "mu")] + [(p, v.tolist(), "free-normalization", p)
                                                                               for p, v in zip(names, y)],
                       parameters=[("mu", "poi", 1.0, None, None)] + [(p, "nuisance", float(a), 0.0, float(b) if np.isfinite(b) else None)
                                                                      for p, a, b in zip(names, start, hi)])
            x = np.array(generated_at(doc, {"mu": 1.0, **{p: float(a) for p, a in zip(names, start)}})[1:])
            v = s + x @ y
            g, info = y @ (1 - n / v), (y * n / v ** 2) @ y.T
            free = (x > 0) & (x < hi)
            at_bound += int((~free).sum())
            edm = 0.5 * float(g[free] @ np.linalg.solve(info[np.ix_(free, free)], g[free])) if free.any() else 0.0
            if not (np.all(g[x <= 0] >= 0) and np.all(g[x >= hi] <= 0) and edm < 1e-5):
                failed.append(index)
        self.assertEqual(failed, [])
        self.assertGreater(at_bound, 10)

    def test_a_fit_that_converges_inside_is_unchanged(self):
        from core.stats.fit_diagnostics import newton_fit
        spec = model_spec.from_document(self.two_bins(1.0))
        fit = newton_fit(lambda z: spec.objective([1.4, z[0]]) if 0.0 <= z[0] <= 3.0 else math.inf, [1.0])
        self.assertTrue(fit.ok)
        self.assertEqual(generated_at(self.two_bins(1.0), {"mu": 1.4, "b": 1.0}), (1.4, fit.x[0]))


if __name__ == "__main__":
    unittest.main()
