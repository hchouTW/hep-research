"""Hessian errors of the template fits with large MC samples or data (sci-fix TEMPLATE-FIT-HESSIAN-ROUNDING): the finite
differences change ln L by about 5e-7, which was lost in terms of the size w ln w of the MC contents and n ln n of the
data. All inputs SYNTHETIC.

The expected errors do not use the module: the full likelihood, with one Poisson term per data bin and per template bin
and the true contents as free parameters, is written with SciPy's densities (and profiled numerically) and with SymPy's
(and differentiated)."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:  # pragma: no cover
    np = optimize = stats = None
try:
    import sympy
    import sympy.stats as symbolic_stats
except ImportError:  # pragma: no cover
    sympy = symbolic_stats = None

from core.stats import template_fit as tf  # noqa: E402

BINS = 20
SIGMA = 0.1
SHAPES = ([math.exp(-0.5 * ((i + 0.5 - 0.5 * BINS) / (0.1 * BINS)) ** 2) + 0.01 for i in range(BINS)],
          [math.exp(-2.0 * (i + 0.5) / BINS) for i in range(BINS)])
# data events, signal fraction, MC events per template: the last two gave a background error 0.7% too large and 9% too small
CASES = ((1e4, 0.1, 1e4), (1e4, 0.1, 1e7), (1e4, 0.1, 5e7))
TOL = 2e-3


def templates(mc_events):
    return [[float(round(mc_events * v / sum(s))) for v in s] for s in SHAPES]


def document(events, fraction, mc_events, nuisance=True):
    m = templates(mc_events)
    observed = [float(round(events * (fraction * a / sum(m[0]) + (1.0 - fraction) * b / sum(m[1])))) for a, b in zip(*m)]
    doc = {"data": observed, "templates": {"sig": m[0], "bkg": m[1]}}
    if nuisance:
        doc["nuisances"] = [{"name": "norm", "kind": "norm", "template": "bkg", "sigma": SIGMA}]
    return doc


def fitted(case):
    doc = document(*case)
    r = tf.wbb_fit(doc)
    b = r["barlow_beeston"]
    return doc, (b["sig"]["yield"], b["bkg"]["yield"], r["nuisance_values_barlow_beeston"]["norm"]), \
        (b["sig"]["error"], b["bkg"]["error"])


class LargeSamples(unittest.TestCase):
    @unittest.skipIf(optimize is None, "needs numpy and scipy")
    def test_background_error_against_a_scipy_profile(self):
        """Oracle (third party): the deviances of scipy.stats.poisson for the data and for every MC content, minimized over
        the signal yield, the nuisance and all true contents by scipy.optimize.least_squares; the background yields where
        the minimum rises by 0.01, so that the profile's asymmetry (10% of the yield) does not enter."""
        for case in CASES:
            with self.subTest(case):
                doc, at, errors = fitted(case)
                observed, m = np.array(doc["data"]), np.array([doc["templates"]["sig"], doc["templates"]["bkg"]])
                mc = m.sum(axis=1)

                def deviance_root(count, mean):
                    dev = 2.0 * (stats.poisson.logpmf(count, count) - stats.poisson.logpmf(count, mean))
                    return np.sign(count - mean) * np.sqrt(np.maximum(dev, 0.0))

                def minimum(background):
                    def residuals(p):
                        p = p - 10.0        # start away from 0: least_squares' difference step is relative
                        contents = m + np.sqrt(m) * p[2:].reshape(m.shape)
                        signal, nuisance = at[0] + math.sqrt(at[0]) * p[0], at[2] + p[1]
                        nu = signal * contents[0] / mc[0] + background * (1.0 + SIGMA * nuisance) * contents[1] / mc[1]
                        return np.concatenate([deviance_root(observed, nu), deviance_root(m, contents).ravel(), [nuisance]])
                    return 2.0 * optimize.least_squares(residuals, np.full(2 + m.size, 10.0), diff_step=1e-4, xtol=1e-12,
                                                        ftol=1e-13, gtol=1e-12).cost
                low = minimum(at[1])
                ends = [optimize.brentq(lambda v: minimum(v) - low - 0.01, at[1], at[1] * (1.0 + 0.05 * sign), xtol=1e-3)
                        for sign in (-1.0, 1.0)]
                self.assertAlmostEqual(errors[1] / (5.0 * (ends[1] - ends[0])), 1.0, delta=TOL)

    @unittest.skipIf(sympy is None or np is None, "needs sympy and numpy")
    def test_errors_against_a_sympy_hessian(self):
        """Oracle (third party): the matrix of second derivatives, in the yields, the nuisance and the true contents, of the
        log of sympy.stats' Poisson and normal densities at the fitted point; its inverse holds the squared errors."""
        ys, yb, theta, a, b, ta, tb, rate = sympy.symbols("ys yb theta a b ta tb rate", positive=True)
        count = sympy.Symbol("count", positive=True, integer=True)
        n, wa, wb = sympy.symbols("n wa wb", positive=True, integer=True)

        def log_poisson(c, mean):
            density = symbolic_stats.density(symbolic_stats.Poisson("N", rate))(count)
            return sympy.expand_log(sympy.log(density), force=True).subs({count: c, rate: mean})
        nu = ys * a / ta + yb * (1 + sympy.Rational(str(SIGMA)) * theta) * b / tb
        term = -(log_poisson(n, nu) + log_poisson(wa, a) + log_poisson(wb, b))
        prior = -sympy.expand_log(sympy.log(symbolic_stats.density(symbolic_stats.Normal("T", 0, 1))(theta)), force=True)
        pars, args = (ys, yb, theta, a, b), (ys, yb, theta, a, b, ta, tb, n, wa, wb)
        gradient = sympy.lambdify(args, [sympy.diff(term, p) for p in (a, b)], "mpmath")
        second = sympy.lambdify(args, [[sympy.diff(term, p, q) for q in pars] for p in pars], "mpmath")
        for case in CASES:
            with self.subTest(case):
                doc, at, errors = fitted(case)
                m = [doc["templates"]["sig"], doc["templates"]["bkg"]]
                total = [sum(m[0]), sum(m[1])]
                h = np.zeros((3, 3))
                h[2, 2] = float(sympy.diff(prior, theta, 2))
                for i, seen in enumerate(doc["data"]):
                    known = (*total, int(seen), int(m[0][i]), int(m[1][i]))
                    best = _contents(gradient, at, known, (m[0][i], m[1][i]))
                    block = np.array(second(*at, *best, *known), dtype=float)
                    h += block[:3, :3] - block[:3, 3:] @ np.linalg.solve(block[3:, 3:], block[3:, :3])
                want = np.sqrt(np.diag(np.linalg.inv(h)))
                self.assertAlmostEqual(errors[0] / want[0], 1.0, delta=TOL)
                self.assertAlmostEqual(errors[1] / want[1], 1.0, delta=TOL)

    def test_finite_mc_never_makes_an_error_smaller(self):
        """More MC brings the Barlow-Beeston error down to the naive one, never below it."""
        for case in CASES:
            with self.subTest(case):
                r = tf.wbb_fit(document(*case))
                for name in ("sig", "bkg"):
                    self.assertGreater(r["error_inflation_bb_over_naive"][name], 1.0 - 1e-3)
        self.assertAlmostEqual(r["error_inflation_bb_over_naive"]["bkg"], 1.0, delta=1e-3)

    def test_similar_templates(self):
        """1000 data events, two exponentials of nearly equal slope, 5e7 MC events: the error of the exact templates, the
        inverse of the 2 x 2 matrix sum_i p_ji p_ki / nu_i (the MC adds a relative 1e-5)."""
        shapes = [[math.exp(-k * (i + 0.5) / 60) for i in range(60)] for k in (2.0, 1.9)]
        p = [[v / sum(s) for v in s] for s in shapes]
        m = [[float(round(5e7 * v)) for v in row] for row in p]
        observed = [500.0 * a + 500.0 * b for a, b in zip(*p)]
        _, cov, _, _ = tf.fit_yields_full(observed, m, [sum(row) for row in m], "bb", [500.0, 500.0])
        ss, sb, bb = (sum(u * v / n for u, v, n in zip(p[j], p[k], observed)) for j, k in ((0, 0), (0, 1), (1, 1)))
        self.assertAlmostEqual(math.sqrt(cov[0][0]) / math.sqrt(bb / (ss * bb - sb * sb)), 1.0, delta=0.01)


def _contents(gradient, at, known, start):
    """The true contents of one bin at the fitted yields: the root of the SymPy gradient."""
    import mpmath
    root = mpmath.findroot(lambda a, b: gradient(*at, a, b, *known), start, tol=1e-18)
    return float(root[0]), float(root[1])


@unittest.skipIf(np is None, "needs numpy")
class SmallYield(unittest.TestCase):
    def test_a_yield_far_below_its_error(self):
        """A yield of 0.3 next to a template of similar shape, and data the model does not describe (ln L near -750): the
        error is 1e4 times the Poisson error of the yield, so the usual step changes ln L by less than its rounding.
        Expected: the inverse of J diag(n / nu^2) J^T, exact for the naive likelihood at any point."""
        x = (np.arange(BINS) + 0.5) / BINS
        shapes = np.array([np.exp(-2.0 * x), np.exp(-2.2 * x), 1.0 + x])
        shapes /= shapes.sum(axis=1)[:, None]
        yields = [0.3, 2.1e4, 1.3e4]
        nu = np.array(yields) @ shapes
        observed = nu * (1.0 + 0.3 * np.cos(40.0 * x))
        rows = [[float(v) for v in row] for row in shapes * 1e7]
        total = [math.fsum(row) for row in rows]
        got = tf._hessian_cov(lambda y: tf._ll_naive([float(v) for v in observed], rows, total, y, True), yields)
        want = np.linalg.inv((shapes * observed / nu ** 2) @ shapes.T)
        self.assertGreater(want[0, 0] ** 0.5, 1e4)
        self.assertIsNotNone(got)
        for j in range(3):
            self.assertAlmostEqual(got[j][j] / want[j, j], 1.0, delta=0.05)


class Offset(unittest.TestCase):
    def test_the_offset_is_a_constant(self):
        """ln L with and without `offset` differ by the same number at every point, for every likelihood."""
        doc = document(1e3, 0.3, 2e3)
        doc["templates"]["sig"][0] = 0.0          # a bin without MC of one template
        _, observed, w, c, total, nuis = tf._load_w(doc)
        s2 = [[c[j][i] * w[j][i] for i in range(BINS)] for j in range(2)]
        points = [[300.0, 700.0, 0.0], [250.0, 760.0, 0.4], [900.0, 90.0, -1.2]]
        likelihoods = {"naive": lambda x, o: tf._ll_w(observed, w, total, c, nuis, x, "naive", o),
                       "bb": lambda x, o: tf._ll_w(observed, w, total, c, nuis, x, "bb", o),
                       "unweighted naive": lambda x, o: tf._ll_naive(observed, w, total, x[:2], o),
                       "unweighted bb": lambda x, o: tf._ll_bb(observed, w, total, x[:2], o),
                       "effective": lambda x, o: tf._ll_eff(observed, w, s2, total, nuis, x, (), o)}
        for name, ln_l in likelihoods.items():
            with self.subTest(name):
                shift = [ln_l(x, True) - ln_l(x, False) for x in points]
                self.assertAlmostEqual(shift[1], shift[0], places=7)
                self.assertAlmostEqual(shift[2], shift[0], places=7)
                self.assertLess(abs(ln_l(points[0], True)), 20.0)

    def test_negative_control_large_terms_in_the_differences(self):
        """The Hessian of ln L with its large terms, as before the fix, misses the background error."""
        real = tf._ll_w

        def with_large_terms(*args):
            return real(*args[:7])
        good = fitted(CASES[2])[2][1]
        with mock.patch.object(tf, "_ll_w", with_large_terms):
            self.assertGreater(abs(fitted(CASES[2])[2][1] / good - 1.0), 0.02)


if __name__ == "__main__":
    unittest.main()
