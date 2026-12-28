"""Ties in the permutation test of resample.py for data in a small unit (sci-fix
RESAMPLE-PERMUTATION-TIE-TOLERANCE): a permuted statistic counted as equal to the observed one within 1e-12, whatever the
unit, so for lifetimes in seconds every arrangement was a tie. All inputs SYNTHETIC."""
import itertools
import random
import sys
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import stats
except ImportError:  # pragma: no cover
    np = stats = None

from core.stats import resample as rs  # noqa: E402

UNITS = (1e-15, 1e-12, 1e-6, 1.0, 1e9)
# picoseconds; with repeated values, so that arrangements tie with the observed one
A = [1.50, 1.52, 1.47, 1.50, 1.53, 1.49]
B = [1.53, 1.55, 1.50, 1.56, 1.54]


def scaled(values, unit):
    return [v * unit for v in values]


def exact_p(a, b, alternative, paired=False):
    """The p-value by enumeration in exact rational arithmetic (the decimals as written)."""
    fa, fb = [Fraction(str(v)) for v in a], [Fraction(str(v)) for v in b]

    def mean(values):
        return sum(values) / len(values)
    if paired:
        d = [y - x for x, y in zip(fa, fb)]
        observed = mean(d)
        values = [mean([s * v for s, v in zip(signs, d)]) for signs in itertools.product((1, -1), repeat=len(d))]
    else:
        pooled, n = fa + fb, len(fa)
        observed = mean(fb) - mean(fa)
        values = [mean([v for i, v in enumerate(pooled) if i not in set(c)]) - mean([pooled[i] for i in c])
                  for c in itertools.combinations(range(len(pooled)), n)]
    hits = {"two-sided": lambda t: abs(t) >= abs(observed), "greater": lambda t: t >= observed,
            "less": lambda t: t <= observed}[alternative]
    return sum(map(hits, values)) / len(values)


def p_value(a, b, alternative="two-sided", paired=False, seed=1):
    return rs.permutation_test(a, b, rs.statistic("mean"), paired, alternative, 999, random.Random(seed))["p_value"]


class Resample(unittest.TestCase):
    def test_exact_enumeration(self):
        """Oracle (exhaustive): every arrangement in rational arithmetic, in every unit."""
        for unit, alternative, paired in itertools.product(UNITS, ("two-sided", "greater", "less"), (False, True)):
            with self.subTest(unit=unit, alternative=alternative, paired=paired):
                a = A[:5] if paired else A
                self.assertEqual(p_value(scaled(a, unit), scaled(B, unit), alternative, paired),
                                 exact_p(a, B, alternative, paired))

    @unittest.skipIf(stats is None, "needs scipy")
    def test_against_scipy_permutation_test(self):
        """Oracle (third party): scipy.stats.permutation_test, all arrangements, on the data in picoseconds; the tool gets
        them in seconds."""
        for alternative in ("two-sided", "greater", "less"):
            with self.subTest(alternative):
                r = stats.permutation_test((B, A), lambda x, y: np.mean(x) - np.mean(y), alternative="greater"
                                           if alternative == "two-sided" else alternative, n_resamples=np.inf)
                want = r.pvalue
                if alternative == "two-sided":      # |T| >= |T_obs|, not SciPy's doubled tail
                    null = np.asarray(r.null_distribution)
                    want = float(np.mean(np.abs(null) >= abs(r.statistic) - 1e-10))
                self.assertAlmostEqual(p_value(scaled(A, 1e-12), scaled(B, 1e-12), alternative), want, places=12)

    def test_ties_of_values_far_from_zero(self):
        """Oracle (exhaustive): values of 1e5 to 1e7 in steps of 0.1. Their rounding is above 1e-12, so ties were missed and p
        was too small."""
        for offset, paired in itertools.product((10 ** 5, 10 ** 6, 10 ** 7), (False, True)):
            a, b = ([float(f"{offset + v}.{t}") for v, t in part] for part in
                    (((1, 0), (2, 1), (1, 7), (0, 1), (1, 0), (2, 9)), ((3, 7), (3, 2), (2, 8), (2, 5), (3, 1), (1, 8))))
            with self.subTest(offset=offset, paired=paired):
                self.assertEqual(p_value(a, b, paired=paired), exact_p(a, b, "two-sided", paired))

    def test_the_tolerance_does_not_grow_with_the_offset(self):
        """Metamorphic: unix times that spread over 0.1 ms, with the p-value of the same times minus 1.7e9 (exact in double
        precision). A tolerance relative to the values made nearby arrangements ties."""
        rng = random.Random(8)
        for paired in (False, True):
            a, b = [1.7e9 + rng.gauss(0.0, 1e-4) for _ in range(60)], [1.7e9 + rng.gauss(3e-5, 1e-4) for _ in range(60)]
            with self.subTest(paired=paired):
                self.assertEqual(p_value(a, b, paired=paired),
                                 p_value([v - 1.7e9 for v in a], [v - 1.7e9 for v in b], paired=paired))

    def test_random_arrangements_do_not_depend_on_the_unit(self):
        rng = random.Random(3)
        a, b = [rng.gauss(1.50, 0.02) for _ in range(12)], [rng.gauss(1.55, 0.02) for _ in range(12)]
        want = p_value(a, b)
        self.assertLess(want, 0.01)
        for unit in UNITS:
            with self.subTest(unit):
                self.assertEqual(p_value(scaled(a, unit), scaled(b, unit)), want)

    def test_a_large_offset_keeps_small_differences(self):
        """Times near 1e9 that differ by milliseconds: the tolerance is the rounding of the data, not 1e-12 of them."""
        self.assertEqual(p_value([1e9 + 0.001 * v for v in (1, 2, 3, 4)], [1e9 + 0.001 * v for v in (5, 6, 7, 8)]), 2 / 70)

    def test_ties_behind_a_large_offset(self):
        """Oracle (exhaustive): the same enumeration for hundredths added to 1000, where the rounding of the values is far
        above 1e-12 of the difference."""
        a = ["1000.19", "1000.04", "1000.06", "1000.14", "1000.25"]
        b = ["1000.20", "1000.31", "1000.59", "1000.06", "1000.11"]
        for alternative in ("two-sided", "greater", "less"):
            with self.subTest(alternative):
                self.assertEqual(p_value([float(v) for v in a], [float(v) for v in b], alternative), exact_p(a, b, alternative))

    def test_negative_control_fixed_tolerance(self):
        with mock.patch.object(rs, "tie_tolerance", lambda t, *sizes: 1e-12 * max(1.0, abs(t)), create=True), \
                mock.patch.object(rs, "common_grid", lambda values: None, create=True):
            if p_value(A, B) < 0.5:
                self.assertEqual(p_value(scaled(A, 1e-12), scaled(B, 1e-12)), 1.0)

if __name__ == "__main__":
    unittest.main()
