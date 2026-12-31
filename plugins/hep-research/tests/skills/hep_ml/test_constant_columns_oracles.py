"""sci-fix CONSTANT-COLUMN-LAST-DIGIT: which features of a set model are constant, and the spread of the others, against scikit-learn and against exact fractions.

Only fit_standardization is called, which exists before the fix. There the standard deviation of a constant such as 0.1 was a rounding error, and
the feature was divided by it. All data are synthetic."""
import importlib.util
import itertools
import statistics
import sys
import unittest
from fractions import Fraction
from pathlib import Path

import numpy as np

ASSETS = Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"
sys.path.insert(0, str(ASSETS))
import set_classifier  # noqa: E402

VALUES = (0.1, 1 / 3, 0.5, 91.2, 1e5 + 0.1)
SKLEARN = importlib.util.find_spec("sklearn") is not None


def stored(columns):
    return np.array(set_classifier.fit_standardization([columns])["std"])


class ConstantFeatures(unittest.TestCase):
    @unittest.skipUnless(SKLEARN, "scikit-learn (sklearn) not installed")
    def test_against_the_scaler_of_scikit_learn(self):
        """Independent implementation: StandardScaler has its own rule for constants and gives them the scale 1. Constants and normal columns around the same
        values, 3 to 200,000 rows. 1e-9: the spread of the narrowest column has about 1e-10 of rounding."""
        from sklearn.preprocessing import StandardScaler
        rng = np.random.default_rng(3)
        for rows in (3, 1000, 4097, 200000):
            columns = np.column_stack([np.full(rows, v) for v in VALUES] + [v * (1 + 1e-3 * rng.normal(size=rows)) for v in VALUES])
            with self.subTest(rows=rows):
                np.testing.assert_allclose(stored(columns), StandardScaler().fit(columns).scale_, rtol=1e-9)

    def test_every_column_of_a_finite_list_against_exact_fractions(self):
        """Exhaustive: all 5^4 = 625 columns of four of the values, each repeated 250 times. fractions.Fraction gives the exact variance: 0 for 5 of them, and
        then the scale is 1. Negative control: the standard deviation of NumPy is above 0 for some of these 5."""
        cases = np.array(list(itertools.product(VALUES, repeat=4))).T
        columns = np.tile(cases, (250, 1))
        variance = [statistics.pvariance([Fraction(x) for x in column]) for column in cases.T.tolist()]
        self.assertEqual(variance.count(0), 5)
        expected = np.array([1.0 if v == 0 else float(v) ** 0.5 for v in variance])
        self.assertGreater(int(np.sum((columns.std(axis=0) > 0) & (np.array(variance) == 0))), 1)
        np.testing.assert_allclose(stored(columns), expected, rtol=1e-9)

    def test_order_repetition_and_unit_of_the_rows(self):
        """Invariant: the rows in another order or each twice give the same scale; twice the values give twice the scale of what varies and leave that of a
        constant."""
        rng = np.random.default_rng(5)
        columns = np.column_stack([np.full(1000, v) for v in VALUES] + [rng.normal(size=1000)])
        scale = stored(columns)
        for name, other in (("order", columns[::-1]), ("repetition", np.repeat(columns, 2, axis=0)), ("unit", 2 * columns)):
            with self.subTest(name):
                np.testing.assert_allclose(stored(other), scale * ([1] * 5 + [2 if name == "unit" else 1]), rtol=1e-9)


if __name__ == "__main__":
    unittest.main()
