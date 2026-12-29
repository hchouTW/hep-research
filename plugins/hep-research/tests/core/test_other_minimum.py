"""Likelihoods with a second minimum: sci-fix INTERVALS-OTHER-MINIMUM (a conditional fit that jumped to another minimum was taken as the
interval end; a best fit could be such a minimum). The expected numbers do not use the plugin's fitter: SciPy densities
minimized by scipy.optimize, and direct searches without derivatives."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from tests.core.test_scaled_fit import interval  # noqa: E402

try:
    import numpy
    from scipy import optimize, stats
except ImportError:
    numpy = optimize = stats = None
try:
    import sympy
    from sympy import stats as symbolic_stats
except ImportError:
    sympy = symbolic_stats = None

# three bins; signal s e P exp(g t), background b Q exp(h t); e = 1 +- 0.27, b = 1 +- 0.24, t = 0 +- 1
SIGNAL, OTHER = (8271.0, 17550.0, 2931.0), (2159.0, 14278.0, 3655.0)
TILT, OTHER_TILT, COUNTS = (0.0747, 0.0252, -0.0487), (-0.0201, 0.0832, 0.1270), (9390, 24735, 4873)


def three_bins(x):
    s, e, b, t = x
    if s < 0 or b < 0:
        return math.inf
    total = 0.0
    for p, q, g, h, n in zip(SIGNAL, OTHER, TILT, OTHER_TILT, COUNTS):
        nu = s * e * p * math.exp(g * t) + b * q * math.exp(h * t)
        if not nu > 0:
            return math.inf
        total += nu - n * math.log(nu)
    return total + 0.5 * ((e - 1) / 0.27) ** 2 + 0.5 * ((b - 1) / 0.24) ** 2 + 0.5 * t * t


def three_bin_problem():
    return iv.Problem(ms.from_callable(three_bins, [
        {"name": "s", "role": "poi", "init": 1.0, "lower": 0.0}, {"name": "e", "role": "nuisance", "init": 1.0, "lower": 0.0},
        {"name": "b", "role": "nuisance", "init": 1.0, "lower": 0.0}, {"name": "t", "role": "nuisance", "init": 0.0}]))


def three_bin_fit(s=None):
    """The lowest -ln L (at the signal s, or over it) from scipy.stats densities, over several starts."""
    counts, p, q, g, h = map(numpy.array, (COUNTS, SIGNAL, OTHER, TILT, OTHER_TILT))

    def nll(z):
        mu, (e, b, t) = (z[0], z[1:]) if s is None else (s, z)
        if not (mu >= 0 and e > 0 and b > 0 and abs(t) < 60):
            return 1e12
        nu = mu * e * p * numpy.exp(g * t) + b * q * numpy.exp(h * t)
        return float(-stats.poisson.logpmf(counts, nu).sum() - stats.norm.logpdf([e, b, t], [1, 1, 0], [0.27, 0.24, 1]).sum())
    found = []
    for first in ((1.0, 1.0, 0.0), (1.0 / max(s or 1.0, 0.2), 1.0, 0.0)):
        z = first if s is not None else (1.0, *first)
        for _ in range(3):
            z = optimize.minimize(nll, z, method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-10, "maxiter": 3000}).x
        found.append(nll(z))
    return min(found)


def pattern_minimum(f, x, step):
    """Direct search without derivatives (Hooke-Jeeves); step 0 holds a coordinate."""
    x, step, fx = list(x), list(step), f(x)
    while max(step) > 1e-7:
        base, moved = list(x), False
        for i, h in enumerate(step):
            for sign in (1.0, -1.0) if h else ():
                z = list(x)
                z[i] += sign * h
                fz = f(z)
                if fz < fx:
                    x, fx, moved = z, fz, True
                    break
        if moved:
            z = [2.0 * v - b for v, b in zip(x, base)]
            fz = f(z)
            if fz < fx:
                x, fx = z, fz
        else:
            step = [0.5 * h for h in step]
    return x


class OtherMinimum(unittest.TestCase):
    @unittest.skipIf(optimize is None, "needs scipy")
    def test_the_upper_end_against_scipy_densities(self):
        """Oracle (third party): scipy.stats densities and scipy.optimize (Nelder-Mead, two starts)."""
        level, least = 0.5 * stats.chi2.ppf(0.95, 1), three_bin_fit()
        best, out = interval(three_bin_problem())
        self.assertIsNotNone(out["upper"])
        self.assertAlmostEqual(three_bin_fit(out["upper"]) - least, level, delta=1e-4)
        self.assertLess(three_bin_fit(0.5 * (out["upper"] + best.x[0])) - least, level)

    def test_the_likelihood_rises_by_the_level_at_both_ends(self):
        """Invariant: -ln L at the printed end, minimized by coordinate and pattern steps from the best fit, is the level above
        the best fit, no more."""
        prob = three_bin_problem()
        best, out = interval(prob)
        for key in ("lower", "upper"):
            self.assertIsNotNone(out[key])
            x, step = list(best.x), [0.0, 0.1, 0.1, 0.5]
            for k in range(1, 41):               # the POI moves in small steps, so that the minimum is followed
                x[0] = best.x[0] + (out[key] - best.x[0]) * k / 40
                x = pattern_minimum(three_bins, x, step)
            self.assertAlmostEqual(three_bins(x) - three_bins(best.x), out["level_delta_nll"], delta=2e-3)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_the_upper_end_against_sympy_stats(self):
        """Oracle (third party): the stationary point of the sympy.stats log densities in the three nuisances, followed from the best fit
        to the printed end by Newton's method on SymPy's own derivatives; there the log density is lower by the level."""
        s, e, b, t, rate = sympy.symbols("s e b t rate", positive=True)
        k = sympy.Symbol("k", positive=True, integer=True)
        log_poisson = sympy.expand_log(sympy.log(symbolic_stats.density(symbolic_stats.Poisson("N", rate))(k)), force=True)
        log_poisson = sympy.expand(log_poisson - log_poisson.subs(rate, k))      # the factorial of the count is a constant
        total = 0
        for p, q, g, h, n in zip(SIGNAL, OTHER, TILT, OTHER_TILT, COUNTS):
            nu = s * e * p * sympy.exp(g * t) + b * q * sympy.exp(h * t)
            total += log_poisson.subs({rate: nu, k: n})
        for v, centre, width in ((e, 1, 0.27), (b, 1, 0.24), (t, 0, 1)):
            total += sympy.expand_log(sympy.log(symbolic_stats.density(symbolic_stats.Normal("G", centre, width))(v)), force=True)
        slopes = [sympy.diff(total, v) for v in (e, b, t)]
        value = sympy.lambdify((s, e, b, t), total, "mpmath")
        best, out = interval(three_bin_problem())
        self.assertIsNotNone(out["upper"])
        x = best.x[1:]
        for i in range(21):
            at = best.x[0] + (out["upper"] - best.x[0]) * i / 20
            x = [float(v) for v in sympy.nsolve([w.subs(s, at) for w in slopes], (e, b, t), x)]
            top = float(value(at, *x)) if i == 0 else top
        self.assertAlmostEqual(top - float(value(out["upper"], *x)), out["level_delta_nll"], delta=1e-4)

    def test_pre_fix_emulation_takes_the_jump_as_the_end(self):
        """Negative control emulating the pre-fix code: conditional fits from the best fit alone, bisection, no look at the rise there."""
        prob = three_bin_problem()
        best, out = interval(prob)
        f, free = prob.nll_fn(), [i for i in prob.free if i != prob.p]

        def rise(mu):
            return iv._bounded_fit(f, [mu, *best.x[1:]], free, prob.lower, prob.upper).nll - best.nll
        lo = hi = best.x[0]
        while rise(hi) < out["level_delta_nll"]:
            lo, hi = hi, hi + 0.35
        while hi - lo > 1e-7:
            mid = 0.5 * (lo + hi)
            lo, hi = (lo, mid) if rise(mid) >= out["level_delta_nll"] else (mid, hi)
        self.assertLess(hi, 0.8 * out["upper"])
        self.assertGreater(rise(hi), 10.0 * out["level_delta_nll"])

    def test_a_jump_is_no_end(self):
        """Negative control: a rise that steps over the level has no end; the same rise without the step has one."""
        def jump(mu):
            return mu * mu + (50.0 if mu > 1.0 else 0.0)
        self.assertEqual(iv._crossing(jump, 0.0, 0.3, None, 1, 1.92), (None, False, False))
        v, at_bound, ok = iv._crossing(lambda mu: mu * mu, 0.0, 0.3, None, 1, 1.92)
        self.assertTrue(ok and not at_bound)
        self.assertAlmostEqual(v, math.sqrt(1.92), places=7)
        self.assertEqual(iv._crossing(lambda mu: mu * mu, 0.0, 0.3, 1.0, 1, 1.92), (1.0, True, True))

    def test_a_lower_conditional_fit_replaces_the_best_fit(self):
        """Two minima, 2.0 apart in -ln L; the nominal start leads to the upper one, the scan finds the other."""
        def nll(x):
            mu, t = x
            return 0.5 * (mu - 1.0) ** 2 + min(8.0 * t * t, 8.0 * (t - 3.0) ** 2 - 2.0 + 0.05 * (mu - 1.0) ** 2)
        prob = iv.Problem(ms.from_callable(nll, [{"name": "mu", "role": "poi", "init": 1.0}, {"name": "t", "role": "nuisance", "init": 0.0}]))
        best = prob.fit(None, None)
        self.assertAlmostEqual(best.x[1], 0.0, places=6)
        with self.assertRaises(iv.LowerMinimum) as caught:
            prob.log.context = "observed"
            with mock.patch.object(iv.Problem, "profile", lambda self, *_a, **_k: iv.Fit([1.0, 3.0], nll([1.0, 3.0]), True)):
                iv._profile_ends(prob, best, 0.95, "unified", 1.0)
        prob.observed_starts.append(caught.exception.x)
        self.assertAlmostEqual(prob.fit(None, None).x[1], 3.0, places=6)

    def test_far_from_the_best_fit_each_nuisance_is_tried(self):
        """Without signal either of two backgrounds can take up the excess; the smaller -ln L counts."""
        a, b, sa, sb, n, unit = 28453.94878, 28453.94878, math.log(1.16370795358), math.log(1.16291307409), 347322.0, 240733.859

        def nll(x):
            mu, ta, tb = x[0], x[1] / unit, x[2]
            if max(abs(ta), abs(tb)) > 1e3:
                return math.inf
            nu = 299854.94046572 * mu + a * math.exp(sa * ta) + b * math.exp(sb * tb)
            r = (nu - n) / n
            return n * (r - math.log1p(r)) + 0.5 * ta * ta + 0.5 * tb * tb if mu >= 0 and r > -1 else math.inf
        rows = [{"name": "mu", "role": "poi", "init": 0.0, "lower": 0.0}, {"name": "ta", "role": "nuisance", "init": 0.0},
                {"name": "tb", "role": "nuisance", "init": 0.0}]
        prob = iv.Problem(ms.from_callable(nll, rows))
        got = iv.likelihood_ratio_test(prob, prob.fit(None, None), 0.0, "unified")["cond"].nll
        low = min(nll(pattern_minimum(nll, [0.0, i * unit, j], [0.0, 0.5 * unit, 0.5])) for i in range(0, 18, 3) for j in range(0, 18, 3))
        self.assertAlmostEqual(got, low, delta=1e-6 * low)


if __name__ == "__main__":
    unittest.main()
