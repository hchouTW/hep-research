"""core/stats/likelihood_limits.py with an error of the background far below its rounding (sci-fix LIKELIHOOD-LIMITS-TINY-BACKGROUND-ERROR).
The rounding of the profiled background was divided by that error, so a value written for "no error" (1e-18, 1e-30) changed the limits."""
import sys
import unittest
from pathlib import Path
from statistics import NormalDist
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGIN), str(PLUGIN / "skills" / "hep-statistics" / "scripts")]

import expected_bands  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402

try:
    import mpmath
except ImportError:
    mpmath = None
try:
    import sympy
except ImportError:
    sympy = None

BINS = ((3, 2.3, 1.0), (2, 0.9, 2.0))             # n, b, s
TINY = (1e-10, 1e-15, 1e-18, 1e-30, 1e-170)
Z95 = NormalDist().inv_cdf(0.95)
OBSERVED = "asymptotic_observed_upper_limit"


def multibin(kind, error):
    bins = [{"n": n, "b": b, "s": s} for n, b, s in BINS]
    doc = {"bins": bins}
    if kind == "mc_stat":
        doc["bins"] = [dict(x, mc_stat=error) for x in bins]
    elif error:
        doc["background_uncertainty"] = {"kind": kind, "sigma": [error] * 2 if kind == "independent" else error}
    return ll.multibin_limit(doc, 0.95, 0, 1)



class ExactBackground(unittest.TestCase):
    def check_multibin(self, want, tol):
        for kind in ("independent", "common_scale", "mc_stat"):
            for error in TINY:
                with self.subTest(kind=kind, error=error):
                    self.assertLess(abs(multibin(kind, error)[OBSERVED] - want), tol)

    @unittest.skipIf(mpmath is None, "needs mpmath")
    def test_multibin_limit_against_mpmath(self):
        """Oracle (independent implementation): the likelihood ratio with exact backgrounds, solved by mpmath with 40 digits."""
        with mpmath.workdps(40):
            def rise(mu):
                return mpmath.fsum(mu * s + b - n * mpmath.log(mu * s + b) for n, b, s in BINS)
            best = mpmath.findroot(lambda mu: mpmath.diff(rise, mu), 0.6)
            want = float(mpmath.findroot(lambda mu: 2 * (rise(mu) - rise(best)) - mpmath.mpf(Z95) ** 2, 2.0))
        self.check_multibin(want, 1e-6)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_multibin_limit_against_sympy(self):
        """Oracle (symbolic): best fit and end from the log densities of sympy.stats, solved by SymPy."""
        from sympy.stats import Poisson, density
        mu = sympy.symbols("mu", positive=True)
        rise = -sum(sympy.expand_log(sympy.log(density(Poisson(f"n{i}", mu * sympy.Float(s, 30) + sympy.Float(b, 30)))(n)), force=True)
                    for i, (n, b, s) in enumerate(BINS))
        best = sympy.nsolve(sympy.diff(rise, mu), mu, 0.6, prec=30)
        end = sympy.nsolve(2 * (rise - rise.subs(mu, best)) - sympy.Float(Z95, 30) ** 2, mu, 2.0, prec=30)
        self.check_multibin(float(end), 1e-6)

    def test_a_tiny_error_is_no_error(self):
        """Invariance: every single-bin result is that of an exact background; just above the limit the statistic agrees with it."""
        def results(error):
            return ([f(n, b, error, *rest) for n, b in ((3, 2.3), (5, 1.7), (0, 0.7)) for f, rest in
                     ((ll.profile_cls, (0.95, 100, 100, 1)), (ll.profile_limit, (0.95, 100, 1)), (ll.profile_significance, (100, 1)))],
                    expected_bands.significance_bands(5.0, 2.3, error, 1000, 1), expected_bands.power_curve([5.0], 2.3, 2.0, error, 1000, 1))
        exact = results(0.0)
        for error in TINY:
            with self.subTest(error):
                self.assertEqual(results(error), exact)
        for n, b, s in ((3, 2.3, 6.0), (0, 0.7, 6.0), (40, 20.0, 60.0), (150, 200.0, 0.5)):
            self.assertLess(abs(ll._q1(n, b, 1.01 * ll.NO_ERROR * b, s) - ll._q1(n, b, 0.0, s)), 1e-6)

    @unittest.skipIf(mpmath is None, "needs mpmath")
    def test_an_empty_bin_with_a_tiny_background_and_its_error(self):
        """Oracle (independent implementation): a filler background far below the signal, with an error of its own size."""
        for bins, errors in ((((1, 2.817e-16, 0.5052),), (1.586e-16,)), (((8, 9.27, 0.519), (0, 2.56e-20, 0.96)), (5.7e-7, 6.8e-21))):
            with mpmath.workdps(60):
                def profiled(mu, n, b, s, e):
                    mean, var = mu * s + b, mpmath.mpf(e) ** 2
                    shift = max((-(mean + var) + mpmath.sqrt((mean + var) ** 2 + 4 * var * (n - mean))) / 2, -mpmath.mpf(b))
                    return mean + shift - (n * mpmath.log(mean + shift) if n else 0) + shift ** 2 / (2 * var)

                def rise(mu):
                    return mpmath.fsum(profiled(mpmath.mpf(mu), n, mpmath.mpf(b), mpmath.mpf(s), e) for (n, b, s), e in zip(bins, errors))
                lo, hi = mpmath.mpf(0), mpmath.mpf(60)
                for _ in range(200):                                   # ternary search of the best fit
                    a, c = lo + (hi - lo) / 3, hi - (hi - lo) / 3
                    lo, hi = (lo, c) if rise(a) < rise(c) else (a, hi)
                best = rise(lo)
                hi = mpmath.mpf(200)
                for _ in range(120):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if 2 * (rise(mid) - best) < mpmath.mpf(Z95) ** 2 else (lo, mid)
                want = float(lo)
            doc = {"bins": [{"n": n, "b": b, "s": s} for n, b, s in bins],
                   "background_uncertainty": {"kind": "independent", "sigma": list(errors)}}
            with self.subTest(bins=bins):
                self.assertLess(abs(ll.multibin_limit(doc, 0.95, 0, 1)[OBSERVED] / want - 1), 1e-5)

    def test_an_ordinary_error_is_unchanged(self):
        self.assertEqual(ll._background_error(0.4, 2.3), 0.4)
        self.assertEqual(ll._background_error(1e-6, 200.0), 1e-6)
        self.assertEqual(ll._background_error(1e-30, 0.0), 1e-30)       # a background of zero has no scale of its own

    def test_negative_control_rounding_divided_by_the_error(self):
        """With the error used as given, as before, the limits are wrong or the program stops."""
        exact = multibin("independent", 0.0)[OBSERVED]
        with (mock.patch.object(ll, "_background_error", lambda sig, b: sig, create=True),
              mock.patch.object(ll, "SMALL_ERROR", 0.0, create=True)):
            self.assertLess(multibin("independent", 1e-18)[OBSERVED], 0.2 * exact)
            self.assertGreater(ll.profile_cls(3, 2.3, 1e-30, 0.95, 100, 100, 1)["observed_upper_limit"], 10.0)
            with mock.patch.object(ll, "SQUARES", (0.0, float("inf")), create=True):        # _b_hat and _ll1 as they were at such sizes
                self.assertRaises(ZeroDivisionError, multibin, "independent", 1e-170)


if __name__ == "__main__":
    unittest.main()
