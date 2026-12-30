"""shape-limit, shape-significance and the two-signal contour of likelihood_limits.py for signal yields in any unit (sci-fix
SHAPE-LIMIT-SIGNAL-UNIT). The global fits started at mu = 0.1 and took steps of 1e-4 max(1, mu), so a signal of 1e-6 events
or of 1e5 events per unit strength stopped before the minimum: a significance of 0.0016 instead of 0.73 with exit 0.

Expected values come from the Poisson and Gaussian terms written out here, in units of the error of mu."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import likelihood_limits as ll  # noqa: E402

try:
    from scipy import optimize
except ImportError:
    optimize = None
try:
    import sympy
except ImportError:
    sympy = None

# counts, backgrounds, signal per unit strength, relative background uncertainty
SMALL_SIGNAL = ((12, 221), (7.9, 225.6), (5.25e-7, 4.97e-6), 0.1)
LARGE_SIGNAL = ((202, 432, 173), (176.7, 397.7, 156.7), (5595.0, 15830.0, 11470.0), 0.282)
ORDINARY = ((12, 9, 4), (10.0, 6.0, 3.0), (3.0, 5.0, 2.0), 0.1)
CASES = (SMALL_SIGNAL, LARGE_SIGNAL, ORDINARY)
Z95 = 1.6448536269514722


def document(case, unit=1.0):
    return {"bins": [{"n": n, "b": b, "s": s * unit} for n, b, s in zip(*case[:3])],
            "nuisances": [{"name": "norm", "kind": "background_norm", "sigma": case[3]}]}


def error_of_mu(case):
    return 1.0 / math.sqrt(sum(s * s / (max(n, b) + 1.0) for n, b, s in zip(*case[:3])))


def results(case):
    """(best mu, upper limit) in errors of mu, and the significance; None for a refused or failed fit."""
    size = error_of_mu(case)
    try:
        limit, excess = ll.shape_limit(document(case), 0.95, 0, 1), ll.shape_significance(document(case), 0, 1)
    except ll.LikelihoodError:
        return None
    if limit["status"] != "ok" or excess["status"] != "ok":
        return None
    return limit["best_fit_mu"] / size, limit["asymptotic_observed_upper_limit"] / size, excess["asymptotic_z"]


def nll(case, strength, shift):
    """-ln L with the strength in errors of mu."""
    total, size = 0.5 * shift * shift, error_of_mu(case)
    for n, b, s in zip(*case[:3]):
        mean = strength * size * s + b * (1.0 + case[3] * shift)
        if mean <= 0.0:
            return math.inf
        total += mean - n * math.log(mean)
    return total


def scipy_results(case):
    def profile(strength):
        return optimize.minimize_scalar(lambda t: nll(case, strength, t), bounds=(-3.0, 3.0), method="bounded",
                                        options={"xatol": 1e-10}).fun
    best = optimize.minimize_scalar(profile, bounds=(0.0, 20.0), method="bounded", options={"xatol": 1e-9})
    limit = optimize.brentq(lambda v: 2.0 * (profile(v) - best.fun) - Z95 ** 2, best.x, best.x + 30.0)
    return best.x, limit, math.sqrt(max(2.0 * (profile(0.0) - best.fun), 0.0))


class SignalUnit(unittest.TestCase):
    def compare(self, case, expected, tol):
        got = results(case)
        self.assertIsNotNone(got, "refused or failed")
        for name, value, want in zip(("mu", "limit", "z"), got, expected):
            self.assertLess(abs(value - want), tol, f"{name}: {value} instead of {want}")

    @unittest.skipIf(optimize is None, "needs scipy")
    def test_against_a_scipy_profile(self):
        """Oracle (independent implementation): the profile of the likelihood above by scipy.optimize."""
        for case in CASES:
            with self.subTest(case):
                self.compare(case, scipy_results(case), 2e-4)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_significance_against_sympy_roots(self):
        """Oracle (symbolic): the stationary points of the likelihood, solved by SymPy to 30 digits."""
        for case in (SMALL_SIGNAL, LARGE_SIGNAL):
            with self.subTest(case):
                strength, shift = sympy.symbols("strength shift", real=True)
                size = sympy.Float(error_of_mu(case), 30)
                rise = shift ** 2 / 2
                for n, b, s in zip(*case[:3]):
                    mean = strength * size * sympy.Float(s, 30) + sympy.Float(b, 30) * (1 + sympy.Float(case[3], 30) * shift)
                    rise += mean - n * sympy.log(mean)
                top = sympy.nsolve([sympy.diff(rise, v) for v in (strength, shift)], (strength, shift), (0.1, 0.1), prec=30)
                none = rise.subs(strength, 0)
                flat = sympy.nsolve(sympy.diff(none, shift), shift, 0.1, prec=30)
                z = sympy.sqrt(2 * (none.subs(shift, flat) - rise.subs({strength: top[0], shift: top[1]})))
                got = results(case)
                self.assertIsNotNone(got, "refused or failed")
                self.assertLess(abs(got[0] - float(top[0])), 2e-4)
                self.assertLess(abs(got[2] - float(z)), 1e-5)

    def test_results_follow_the_unit_of_the_signal(self):
        """Invariance: s -> s / k changes mu to k mu and nothing else."""
        for case in CASES:
            scaled = (*case[:2], tuple(s * error_of_mu(case) for s in case[2]), case[3])     # the error of mu is 1
            want = results(scaled)
            for k in (1e-3, 0.1, 1e2, 1e4, 1e6):
                with self.subTest(case=case, unit=k):
                    self.compare((*case[:2], tuple(s / k for s in scaled[2]), case[3]), want, 1e-6)

    def test_contour_follows_the_units_of_the_signals(self):
        def contour(k1, k2):
            doc = {"bins": [{"n": n, "b": b, "s1": s1 / k1, "s2": s2 / k2} for n, b, s1, s2 in
                            ((30, 10.0, 15.0, 3.0), (25, 6.0, 5.0, 12.0), (14, 3.0, 4.0, 6.0))],
                   "nuisances": [{"name": "norm", "kind": "background_norm", "sigma": 0.1}]}
            out = ll.profile_contour(doc, (0.6827,), 8)
            return out["status"], [(a / k1, b / k2) for a, b in out["contours"]["0.6827"]["points"]]
        _, want = contour(1.0, 1.0)
        for units in ((1e-4, 1.0), (1e6, 1.0), (1e6, 1e-3), (1e7, 1e7)):
            with self.subTest(units):
                status, got = contour(*units)
                self.assertEqual(status, "ok")
                self.assertLess(max(abs(a - b) for p, q in zip(got, want) for a, b in zip(p, q)), 1e-5)

    def test_negative_control_fit_in_the_given_unit(self):
        """With mu fitted in the unit of the input, as before, the small signal gives a significance near 0."""
        with mock.patch.object(ll._ShapeModel, "_mu_unit", lambda self, ns: 1.0, create=True), \
                mock.patch.object(ll, "resolved_fit", lambda f, x0, *_: ll.newton_fit(f, x0)), \
                mock.patch.object(ll._ShapeModel, "_others", lambda *_: []):         # which would find the lower -ln L
            got = results(SMALL_SIGNAL)
            self.assertIsNone(results(LARGE_SIGNAL))
        self.assertTrue(got is None or got[2] < 0.1, got)


if __name__ == "__main__":
    unittest.main()
