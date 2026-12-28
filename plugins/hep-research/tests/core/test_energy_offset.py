"""Energy and MMD tests of data far from zero with --scale none (sci-fix TWO-SAMPLE-DISTANCE-OFFSET): the distances came from
|x|^2 + |y|^2 - 2 x.y, which loses them to rounding (times in unix seconds: a negative energy distance and p = 0.75 instead
of 0.014). All inputs SYNTHETIC."""
import itertools
import math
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
    from scipy.spatial import distance
except ImportError:  # pragma: no cover
    np = stats = distance = None

from core.stats import distribution_tests as dt  # noqa: E402

OFFSETS = (0, 10 ** 4, 10 ** 7, -1_700_000_000)
FIRST, SECOND = [0, 1, 2, 4, 6, 7], [3, 5, 8, 9, 10, 11]     # in milliunits; mirror images and others tie


def gram_distances(z, measure=1.0):
    """The distances before the correction."""
    z = z * measure
    sq = (z ** 2).sum(axis=1)
    d2 = np.maximum(sq[:, None] + sq[None, :] - 2.0 * (z @ z.T), 0.0)
    np.fill_diagonal(d2, 0.0)
    return np.sqrt(d2)


def prepared(first, second, name="energy", scale="none", **options):
    return dt.Statistic(name, dt.Pooled([np.asarray(first, float), np.asarray(second, float)], None, scale), **options)


def sample(offset, dimensions=1):
    rng = np.random.default_rng(4)
    x, y = rng.normal(0.0, 2.0, (60, dimensions)), rng.normal(0.9, 2.0, (60, dimensions))
    return np.round(x, 3) + offset, np.round(y, 3) + offset


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Offset(unittest.TestCase):
    def hits(self, first, second, name="energy", scale="none", **options):
        """Arrangements of the two samples (all of them) that the tool counts at or above the observed statistic."""
        stat = prepared(first, second, name, scale, **options)
        n = len(first) + len(second)
        labels = np.ones((n, math.comb(n, len(first))), dtype=int)
        for j, chosen in enumerate(itertools.combinations(range(n), len(first))):
            labels[list(chosen), j] = 0
        return dt._hits(stat.value(stat.pooled.masses(labels)), stat.observed(), stat.unit)

    @staticmethod
    def exact_hits():
        """The same number from sums of |difference| in rational arithmetic."""
        pooled = [Fraction(v, 1000) for v in FIRST + SECOND]
        n = len(FIRST)
        total = sum(abs(u - v) for u in pooled for v in pooled)

        def energy(chosen):
            a = [pooled[i] for i in chosen]
            b = [pooled[i] for i in range(2 * n) if i not in chosen]
            within = sum(abs(u - v) for g in (a, b) for u in g for v in g)
            return total - 2 * within
        values = [energy(set(c)) for c in itertools.combinations(range(2 * n), n)]
        return sum(v >= energy(set(range(n))) for v in values)

    def test_against_enumeration(self):
        """Oracle (exhaustive): the ties of 924 arrangements in exact arithmetic, for values far from zero."""
        want = self.exact_hits()
        for offset in OFFSETS:
            with self.subTest(offset):
                args = [[offset + v / 1000 for v in part] for part in (FIRST, SECOND)]
                self.assertEqual(self.hits(*args), want)
                self.assertEqual(self.hits(*args, scale="pooled-std"), want)

    def test_energy_against_scipy(self):
        """Oracle (third party): n1 n2 / N times the square of scipy.stats.energy_distance (times 2) of the shifted data."""
        base = sample(0.0)
        want = 30.0 * 2.0 * stats.energy_distance(base[0][:, 0], base[1][:, 0]) ** 2 / 2.0
        for offset in OFFSETS:
            with self.subTest(offset):
                self.assertAlmostEqual(prepared(*sample(offset)).observed() / want, 1.0, delta=1e-5)

    def test_two_dimensions_against_scipy_distances(self):
        """Oracle (third party): scipy.spatial's Euclidean distances of the data without the offset, energy and MMD."""
        base = np.vstack(sample(0.0, 2))
        dist = distance.cdist(base, base)
        mass = np.r_[np.full(60, 1 / 60), np.full(60, -1 / 60)]
        for offset in OFFSETS:
            with self.subTest(offset):
                x, y = sample(offset, 2)
                self.assertAlmostEqual(prepared(x, y).observed() / (-30.0 * mass @ dist @ mass), 1.0, delta=1e-5)
                kernel = np.exp(-dist ** 2 / (2.0 * 1.5 ** 2))
                self.assertAlmostEqual(prepared(x, y, "mmd", bandwidth=1.5).observed() / (30.0 * mass @ kernel @ mass), 1.0,
                                       delta=1e-5)

    def test_the_p_value_does_not_depend_on_the_offset(self):
        for name in ("energy", "mmd"):
            want = dt.permutation_null(prepared(*sample(0.0), name), 499, np.random.default_rng(1))
            for offset in OFFSETS:
                with self.subTest(name=name, offset=offset):
                    got = dt.permutation_null(prepared(*sample(offset), name), 499, np.random.default_rng(1))
                    self.assertEqual(got["p_value"], want["p_value"])
                    self.assertGreater(got["statistic_observed"], 0.0)

    def test_large_samples_with_a_small_spread(self):
        """Metamorphic: 2 x 400 unix times that spread over 0.1 ms, with the p-value of the same times minus 1.7e9 (exact in
        double precision). The tie tolerance of the first correction grew with N and the offset: p was 1."""
        rng = np.random.default_rng(3)
        x, y = 1.7e9 + 1e-4 * rng.normal(size=400), 1.7e9 + 1e-4 * rng.normal(0.15, 1.0, 400)
        for name, scale in itertools.product(("energy", "mmd", "knn"), ("none", "pooled-std")):
            with self.subTest(name=name, scale=scale):
                got, want = (dt.permutation_null(prepared(u, v, name, scale), 199, np.random.default_rng(1))["p_value"]
                             for u, v in ((x, y), (x - 1.7e9, y - 1.7e9)))
                self.assertEqual(got, want)

    def test_neighbours_at_equal_distance(self):
        """Oracle (exhaustive): whole numbers, whose distances tie exactly; the same data in steps of 0.1 near 1000."""
        rng = np.random.default_rng(2)
        for _ in range(20):
            x, y = rng.integers(0, 12, 9), rng.integers(1, 13, 9)
            for scale in ("none", "pooled-std"):
                got, want = (prepared(u, v, "knn", scale, neighbours=3).observed()
                             for u, v in ((1000 + 0.1 * x, 1000 + 0.1 * y), (x, y)))
                self.assertAlmostEqual(got, want, places=12)

    def test_negative_control_gram_distances(self):
        with mock.patch.object(dt, "difference_distances", gram_distances), \
                mock.patch.object(dt, "common_grid", lambda values: None, create=True):
            self.assertGreater(abs(prepared(*sample(-1.7e9)).observed() / prepared(*sample(0.0)).observed() - 1.0), 0.1)


if __name__ == "__main__":
    unittest.main()
