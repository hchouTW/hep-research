"""Ties in the energy test of unscaled data in a small unit (sci-fix TWO-SAMPLE-ENERGY-TIE-TOLERANCE): a resampled
statistic counted as equal to the observed one within 1e-12, whatever the unit. All inputs SYNTHETIC."""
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
except ImportError:  # pragma: no cover
    np = stats = None

from core.stats import distribution_tests as dt  # noqa: E402

UNITS = (1e-15, 1e-12, 1e-6, 1.0, 1e9)


def scaled(values, unit):
    return [v * unit for v in values]


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Energy(unittest.TestCase):
    X = [0.31, 0.12, 0.55, 0.42, 0.27]
    Y = [1.21, 0.95, 1.40, 0.77, 1.13]

    def statistic(self, unit, scale="none"):
        pooled = dt.Pooled([np.array(scaled(v, unit))[:, None] for v in (self.X, self.Y)], None, scale)
        return dt.Statistic("energy", pooled)

    def p(self, unit, scale="none", resamples=999):
        return dt.permutation_null(self.statistic(unit, scale), resamples, np.random.default_rng(1))["p_value"]

    @staticmethod
    def energy_exceeds(x, y):
        """The fraction of the arrangements whose energy distance is at least the observed one, by sums of |difference| in
        exact rational arithmetic (n1 = n2, so the factor n1 n2 / N does not matter)."""
        pooled = [Fraction(str(v)) for v in (*x, *y)]
        n = len(x)

        def energy(first):
            a, b = [pooled[i] for i in first], [pooled[i] for i in range(len(pooled)) if i not in first]
            within = sum(abs(u - v) for g in (a, b) for u in g for v in g)
            return 2 * sum(abs(u - v) for u in a for v in b) - within
        values = [energy(set(c)) for c in itertools.combinations(range(2 * n), n)]
        return sum(v >= energy(set(range(n))) for v in values) / len(values)

    def test_energy_against_enumeration(self):
        """Oracle (exhaustive): the exact p-value over all 252 arrangements, 2/252; 20,000 random ones agree within 4 binomial
        standard errors, in every unit."""
        want = self.energy_exceeds(self.X, self.Y)
        self.assertEqual(want, 2 / 252)
        for unit in UNITS:
            with self.subTest(unit):
                self.assertAlmostEqual(self.p(unit, resamples=20000), want, delta=4 * math.sqrt(want / 20000) + 1 / 20000)

    def test_energy_against_scipy(self):
        """Oracle (third party): scipy.stats.energy_distance in each of the 252 arrangements (the square root is monotonic)."""
        pooled = self.X + self.Y
        n = len(self.X)
        values = [stats.energy_distance([pooled[i] for i in c], [pooled[i] for i in range(2 * n) if i not in c])
                  for c in itertools.combinations(range(2 * n), n)]
        want = float(np.mean(np.array(values) >= stats.energy_distance(self.X, self.Y) - 1e-10))
        self.assertAlmostEqual(self.p(1e-13, resamples=20000), want, delta=4 * math.sqrt(want / 20000) + 1 / 20000)

    def test_energy_does_not_depend_on_the_unit(self):
        for unit in UNITS:
            with self.subTest(unit):
                self.assertEqual(self.p(unit), self.p(1.0))
                self.assertEqual(self.p(unit, "pooled-std"), self.p(1.0, "pooled-std"))

    def test_negative_control_fixed_tolerance(self):
        with mock.patch.object(dt, "_hits", lambda v, t, unit=1.0: int((np.asarray(v) >= t - 1e-12 * max(1.0, abs(t))).sum())):
            self.assertGreater(self.p(1e-13), 0.05)


if __name__ == "__main__":
    unittest.main()
