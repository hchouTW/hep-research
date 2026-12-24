"""NEYMAN-TOY-P-VALUE (core/stats/intervals.py neyman_grid): the toy p-value and the accept rule must not under-cover
because the number of toys is finite.

Without nuisances the observed statistic and the n toy statistics are exchangeable at the true parameter value, so the
number k of toys at or above the observed one takes each of 0..n with probability 1 / (n + 1). The coverage is then the
share of these n + 1 ranks that neyman_grid accepts; the tests feed it every rank. The statistic and the toys are given
(SYNTHETIC distinct numbers): fits and toy generation are not tested here.

Oracles:
- exhaustive: every rank for every number of toys in TOYS and every CL in LEVELS; the coverage must be at least CL and
  exceed it by at most 1 / (n + 1) (2 / (n + 1) for the central ordering, two tests): the closest a rank test can come;
- third party: scipy.stats.monte_carlo_test on the same numbers, whose p-value is defined as (k + 1) / (n + 1).
Property: a strictly increasing change of the statistic and the order of the toys change nothing.
Negative control: the earlier rule, k / n > 1 - CL, fails the exhaustive criterion.
Comparisons allow 1e-12 for rounding of 1 - CL and of the ratios.
"""
import math
import random
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import intervals as iv  # noqa: E402

try:
    import numpy as np
    from scipy import stats
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover - scipy is a core requirement
    HAVE_SCIPY = False

TOYS = (19, 20, 50, 99, 100, 101, 200, 333, 1000)
LEVELS = (0.6827, 0.9, 0.95, 0.99)
EPS = 1e-12


def construct(t_obs, toys, cl, ordering="feldman-cousins"):
    """neyman_grid's row at one grid value; t_obs and toys: numbers, or {part: numbers} for the central ordering."""
    prob = types.SimpleNamespace(log=types.SimpleNamespace(context=""))
    part = []

    def observed(_prob, _dataset, _mu, kind, _sel=None):
        part.append(kind)
        return t_obs[kind] if isinstance(t_obs, dict) else t_obs

    def generated(*_args, **_kwargs):
        values = toys[part[-1]] if isinstance(toys, dict) else toys
        return {"rows": [(i, "ok", v) for i, v in enumerate(values)], "generated": len(values)}
    with mock.patch.object(iv, "_stat_on", observed), mock.patch.object(iv, "_toy_values", generated):
        return iv.neyman_grid(prob, ordering, cl, [1.0], 1, 1, "conditional-fluctuated-aux")["rows"][0]


def coverage(n, cl):
    """The share of the n + 1 equally likely ranks that is accepted: the data are each of n + 1 distinct numbers."""
    return sum(construct(k + 0.5, range(n), cl)["accepted"] for k in range(-1, n)) / (n + 1)


class ToyPValue(unittest.TestCase):
    def test_every_rank_gives_at_least_the_nominal_coverage(self):
        for n in TOYS:
            for cl in LEVELS:
                with self.subTest(toys=n, cl=cl):
                    got = coverage(n, cl)
                    self.assertGreaterEqual(got, cl - EPS)
                    self.assertLessEqual(got, cl + 1 / (n + 1) + EPS)

    def test_central_ordering_covers_with_two_tests(self):
        for n in TOYS:
            for cl in LEVELS:
                with self.subTest(toys=n, cl=cl):
                    up, down = list(range(n)), [-v for v in range(n)]
                    got = sum(construct({"upper": k + 0.5, "lower": -(k + 0.5)}, {"upper": up, "lower": down}, cl,
                                        "central")["accepted"] for k in range(-1, n)) / (n + 1)
                    self.assertGreaterEqual(got, cl - EPS)
                    self.assertLessEqual(got, cl + 2 / (n + 1) + EPS)

    @unittest.skipUnless(HAVE_SCIPY, "scipy not installed")
    def test_p_value_matches_scipy_monte_carlo_test(self):
        rng = random.Random(202612241)
        for n in (19, 100, 1000):
            toys = [rng.expovariate(1.0) for _ in range(n)]
            for t_obs in (0.0, 0.5, 2.0, max(toys) + 1.0):
                with self.subTest(toys=n, t_obs=t_obs):
                    drawn = np.column_stack([toys, np.zeros(n)])      # monte_carlo_test takes samples of two or more
                    expected = stats.monte_carlo_test([t_obs, 0.0], lambda size, _d=drawn: _d.reshape(size),
                                                      lambda x, axis: np.sum(x, axis=axis), n_resamples=n,
                                                      vectorized=True, alternative="greater").pvalue
                    self.assertAlmostEqual(construct(t_obs, toys, 0.95)["tests"]["two-sided"]["p"], expected, delta=EPS)

    def test_a_monotone_change_and_the_toy_order_change_nothing(self):
        rng = random.Random(202612242)
        toys = [rng.uniform(0.0, 5.0) for _ in range(100)]
        moved = [math.exp(v) for v in toys]
        rng.shuffle(moved)
        for t_obs in (0.1, 2.5, 4.7, 4.9, 6.0):
            one, two = construct(t_obs, toys, 0.95), construct(math.exp(t_obs), moved, 0.95)
            self.assertEqual((one["accepted"], one["tests"]["two-sided"]["p"]),
                             (two["accepted"], two["tests"]["two-sided"]["p"]))

    def test_negative_control_the_earlier_rule_under_covers(self):
        def earlier(n, cl):
            return sum(k / n > 1.0 - cl for k in range(n + 1)) / (n + 1)
        self.assertAlmostEqual(earlier(100, 0.95), 95 / 101, delta=EPS)
        self.assertAlmostEqual(earlier(1000, 0.95), 950 / 1001, delta=EPS)
        self.assertLess(earlier(100, 0.95), 0.95 - 0.009)
        self.assertLess(earlier(100, 0.99), 0.99 - 0.009)


if __name__ == "__main__":
    unittest.main()
