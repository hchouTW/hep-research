"""ISOTOPE-FRACTION-TOY-P-VALUE (isotope_fraction.py, the toy-calibrated interval at a boundary minimum): the toy
p-value and the accept rule must not under-cover because the number of toys is finite, failed toys included.

Without nuisances the observed statistic and the n toy statistics are exchangeable at the true fraction, so the data
take each of the n + 1 ranks with probability 1 / (n + 1), and the coverage is the accepted share of the ranks. The
statistics are given (SYNTHETIC distinct numbers, through the engine's neyman_grid); fits and toy generation are not
tested here. A failed toy has no statistic; the tool counts it as at or above the observed one.

Oracles:
- exhaustive: every rank for every number of toys in TOYS; the coverage must lie in [CL, CL + 1 / (n + 1)], the closest
  a rank test can come;
- exhaustive: every rank and every set of failed toys for up to 7 toys; the coverage must be at least CL, and no value
  accepted with the true statistics may be rejected;
- third party: scipy.stats.monte_carlo_test on the same numbers, whose p-value is defined as (k + 1) / (n + 1).
Behavioral: the grid, the bisection, the printed p-values and end_mc_error of toy_calibrated_interval with given counts.
Properties: a strictly increasing change of the statistic and the toy order change nothing; a failing toy never lowers p.
Negative control: the earlier rule, (k + failed) / n > 1 - CL, fails the exhaustive criterion.
Comparisons of p-values allow 1e-12 for rounding; those of the coverage 1e-9, because the tool's CL has 9 digits.
"""
import importlib.util
import itertools
import math
import random
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-measurement" / "scripts" / "isotope_fraction.py"
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))
from core.stats import intervals as engine  # noqa: E402

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False
try:
    from scipy import stats
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover - scipy is a core requirement
    HAVE_SCIPY = False

CL = math.erf(math.sqrt(0.5))       # 68.27%: one Gaussian standard deviation, two-sided
TOYS = (8, 19, 20, 50, 99, 100, 101, 104, 200, 300, 333, 500, 1000)
EPS = 1e-9                          # the tool states CL with 9 digits
FAILED = None                       # the statistic of a failed toy


def load():
    spec = importlib.util.spec_from_file_location("isotope_fraction_toy_p_value", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ISO = load()


def decide(t_obs, toys):
    """(p, accepted) of the tool for one grid value: the engine's own counts of these statistics, then the tool's rule."""
    prob = types.SimpleNamespace(log=types.SimpleNamespace(context=""))
    rows = [(i, "failed" if v is FAILED else "ok", v) for i, v in enumerate(toys)]
    with mock.patch.object(engine, "_stat_on", lambda *_a, **_k: t_obs), \
            mock.patch.object(engine, "_toy_values", lambda *_a, **_k: {"rows": rows, "generated": len(rows)}):
        row = engine.neyman_grid(prob, "feldman-cousins", CL, [0.5], len(rows), 1, "conditional-fluctuated-aux")
    return ISO._accepted(row["rows"][0]["tests"]["two-sided"])


def coverage(n):
    """The accepted share of the n + 1 equally likely ranks: the data are each of n + 1 distinct numbers in turn."""
    return sum(decide(k + 0.5, range(n))[1] for k in range(-1, n)) / (n + 1)


class ToyPValue(unittest.TestCase):
    def test_every_rank_gives_at_least_the_nominal_coverage(self):
        for n in TOYS:
            with self.subTest(toys=n):
                got = coverage(n)
                self.assertGreaterEqual(got, CL - EPS)
                self.assertLessEqual(got, CL + 1 / (n + 1) + EPS)

    def test_every_set_of_failed_toys_keeps_the_coverage(self):
        for n in range(1, 8):
            for lost in itertools.product((False, True), repeat=n):
                with self.subTest(toys=n, failed=lost):
                    accepted = 0
                    for k in range(-1, n):
                        ok = decide(k + 0.5, [FAILED if gone else v for v, gone in enumerate(lost)])[1]
                        accepted += ok
                        self.assertTrue(ok or not decide(k + 0.5, range(n))[1])
                    self.assertGreaterEqual(accepted / (n + 1), CL - EPS)

    @unittest.skipUnless(HAVE_NUMPY and HAVE_SCIPY, "numpy or scipy not installed")
    def test_p_value_matches_scipy_monte_carlo_test(self):
        rng = random.Random(202612251)
        for n, failures in ((19, 0), (100, 0), (100, 3), (200, 0), (1000, 14)):
            toys = [rng.expovariate(1.0) for _ in range(n)]
            for t_obs in (0.0, 0.5, 2.0, max(toys) + 1.0):
                with self.subTest(toys=n, failed=failures, t_obs=t_obs):
                    given = [FAILED] * failures + toys[failures:]
                    high = [1e6] * failures + toys[failures:]         # a failed toy counts as t >= t_obs
                    drawn = np.column_stack([high, np.zeros(n)])      # monte_carlo_test takes samples of two or more
                    expected = stats.monte_carlo_test([t_obs, 0.0], lambda size, _d=drawn: _d.reshape(size),
                                                      lambda x, axis: np.sum(x, axis=axis), n_resamples=n,
                                                      vectorized=True, alternative="greater").pvalue
                    self.assertAlmostEqual(decide(t_obs, given)[0], expected, delta=1e-12)

    def test_a_monotone_change_and_the_toy_order_change_nothing(self):
        rng = random.Random(202612252)
        toys = [rng.uniform(0.0, 5.0) for _ in range(200)]
        moved = [math.exp(v) for v in toys]
        rng.shuffle(moved)
        for t_obs in (0.1, 2.5, 3.3, 3.5, 6.0):
            self.assertEqual(decide(t_obs, toys), decide(math.exp(t_obs), moved))

    def test_a_failing_toy_never_lowers_the_p_value(self):
        toys = list(range(100))
        for k in range(-1, 100):
            before = decide(k + 0.5, toys)[0]
            for gone in (0, 50, 99):
                self.assertGreaterEqual(decide(k + 0.5, [FAILED if v == gone else v for v in toys])[0], before)

    def test_negative_control_the_earlier_rule_under_covers(self):
        def earlier(n):
            return sum(k / n > 1.0 - CL for k in range(n + 1)) / (n + 1)
        for n, accepted in ((200, 137), (300, 205), (500, 342), (1000, 683)):
            self.assertAlmostEqual(earlier(n), accepted / (n + 1), delta=1e-12)
            self.assertLess(earlier(n), CL)
        self.assertGreater(earlier(100), CL)      # the default number of toys was not affected


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py needs numpy")
class Route(unittest.TestCase):
    """toy_calibrated_interval on the pure-A input of test_isotope_fraction_boundary, 200 toys, with given counts: k = 63
    between 0.990 and 0.994, 200 above, 0 below. With the data as one more toy 63 is the smallest accepted count
    (64 / 201 = 0.3184 > 0.3173; 63 / 200 = 0.315 is below)."""
    N, MIDDLE, TOP = 200, 0.990, 0.994

    def test_the_printed_p_values_and_the_ends_follow_the_rule(self):
        counts = {}

        def grid_counts(_prob, _ordering, _cl, grid, *_rest):
            rows = []
            for mu in grid:
                counts[mu] = 0 if mu < self.MIDDLE else 63 if mu < self.TOP else self.N
                rows.append({"tests": {"two-sided": {"k": counts[mu], "n": self.N, "failed": 0}}})
            return {"rows": rows}
        a, b = [200, 100, 30, 5, 1, 1], [1, 1, 5, 30, 100, 200]
        with mock.patch.object(engine, "neyman_grid", grid_counts):
            det = ISO.toy_calibrated_interval([float(v) for v in a], [a, b], [1000, 1000], 2, 0, [1000.0, 0.0],
                                              [0.9932, 1.0], self.N, 1)
        self.assertEqual(det["status"], "ok", det)
        for mu, p in zip(det["grid"], det["p_values"]):
            self.assertAlmostEqual(p, (counts[mu] + 1) / (self.N + 1), delta=1e-12)
        for step in det["refinement"]["lower"]:
            self.assertAlmostEqual(step["p"], (counts[step["fraction"]] + 1) / (self.N + 1), delta=1e-12)
        self.assertLess(det["interval"][0], self.MIDDLE)
        self.assertGreaterEqual(det["last_accepted"][0], self.MIDDLE)
        # end_mc_error: the end has k = 0, so p is clipped to 1 / n; the slope is that of the printed p-values
        first = det["accepted"].index(True)
        slope = 63 / (self.N + 1) / (det["grid"][first] - det["grid"][first - 1])
        self.assertAlmostEqual(det["end_mc_error"][0],
                               math.sqrt((1 / self.N) * (1 - 1 / self.N) / self.N) / slope, delta=1e-12)


if __name__ == "__main__":
    unittest.main()
