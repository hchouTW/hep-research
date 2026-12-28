"""poisson_diagnostics.py cls-limit when P(N <= n | b) leaves the range of a double: POISSON-CLS-UNDERFLOW.

CLs is the ratio P(N <= n | s + b) / P(N <= n | b). Up to 0.93.0 both were formed as numbers: from about b = 709 (n = 0) they lost
their digits, the limit was wrong with status ok (1.13 instead of 3.00 at b = 744), and beyond 745 the command ended in a
traceback.

Oracles, none of which uses the code under test: SciPy's poisson.logpmf and logsumexp with brentq (independent implementation); the sums of
the n + 1 Poisson terms with mpmath at 40 digits (analytic). Invariant: for n = 0 the limit is -ln(1 - cl) whatever b. Negative
control: the ratio of the two rounded numbers, rebuilt here. All inputs are SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import poisson_diagnostics as pd  # noqa: E402

HAVE_SCIPY = importlib.util.find_spec("scipy") is not None
HAVE_MPMATH = importlib.util.find_spec("mpmath") is not None
CASES = ((0, 744.0), (0, 800.0), (0, 880.0), (3, 760.0), (5, 775.0), (100, 1100.0), (400, 2500.0))


class TestUnderflow(unittest.TestCase):
    def limit(self, n, b, cl=0.95, *extra):
        text = io.StringIO()
        try:
            with contextlib.redirect_stdout(text):
                code = pd.main(["cls-limit", "--n", str(n), "--b", str(b), "--cl", str(cl), *extra])
        except ZeroDivisionError:
            self.fail("traceback: division by a probability that rounds to 0")
        out = json.loads(text.getvalue())
        self.assertEqual((code, out["status"]), (0, "ok"))
        return out["observed_upper_limit"]

    def test_no_events_whatever_the_background(self):
        for b in (10.0, 700.0, 720.0, 735.0, 740.0, 744.0, 745.0, 746.0, 800.0, 5000.0):
            with self.subTest(b=b):
                self.assertAlmostEqual(self.limit(0, b), -math.log(0.05), delta=1e-9)

    @unittest.skipUnless(HAVE_SCIPY, "needs SciPy")
    def test_limit_against_scipy(self):
        from scipy.optimize import brentq
        from scipy.special import logsumexp
        from scipy.stats import poisson

        def log_below(n, mean):
            return logsumexp(poisson.logpmf(range(n + 1), mean))
        for n, b in CASES:
            with self.subTest(n=n, b=b):
                ref = brentq(lambda s: log_below(n, s + b) - log_below(n, b) - math.log(0.1), 0.0, 50.0, xtol=1e-12)
                self.assertAlmostEqual(self.limit(n, b, 0.9), ref, delta=1e-7 * ref)

    @unittest.skipUnless(HAVE_MPMATH, "needs mpmath")
    def test_cls_at_the_limit_by_the_sums(self):
        import mpmath as mp
        with mp.workdps(40):
            def below(n, mean):
                return mp.exp(-mean) * mp.fsum(mean ** k / mp.factorial(k) for k in range(n + 1))
            for n, b in CASES:
                with self.subTest(n=n, b=b):
                    found = below(n, mp.mpf(self.limit(n, b)) + b) / below(n, mp.mpf(b))
                    self.assertAlmostEqual(float(found), 0.05, delta=1e-9)

    def test_background_error(self):
        # a background known to 1e-6 gives the limit of a known background
        self.assertAlmostEqual(self.limit(0, 800.0, 0.95, "--sigma-b", "1e-6"), -math.log(0.05), delta=1e-6)

    def test_negative_control_the_rounded_ratio(self):
        s = -math.log(0.05)
        self.assertGreater(abs(math.exp(-744.0 - s) / math.exp(-744.0) - 0.05), 0.02)
        self.assertEqual(math.exp(-800.0), 0.0)


if __name__ == "__main__":
    unittest.main()
