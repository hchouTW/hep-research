"""sci-fix CONSTANT-COLUMN-LAST-DIGIT and CONSTANT-COLUMN-MANY-ROWS: which features are constant, and the spread of the others, against scikit-learn and
against exact fractions, for set models and for the tables of the trainer.

Only fit_standardization of the two modules is called, which exists before the fixes. There the standard deviation of a constant such as 0.1 was a rounding error, and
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
import training_data  # noqa: E402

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


def beside(column):
    return np.column_stack([column, np.arange(len(column))])


def trained(column):
    """The std that the trainer stores for the first of two features, or None when it refuses it as constant. A table with one feature hid the fault:
    NumPy adds a single column pairwise, with much less rounding."""
    try:
        return training_data.fit_standardization(beside(column), ["f", "other"])["std"][0]
    except training_data.InputError:
        return None


class ConstantFeaturesOfLargeTables(unittest.TestCase):
    """The trainer had a limit of 1e-12 of the value, which the rounding of a standard deviation passes from about 100,000 rows on."""
    ROWS = 1_000_000

    @unittest.skipUnless(SKLEARN, "scikit-learn (sklearn) not installed")
    def test_against_the_scaler_of_scikit_learn(self):
        """Independent implementation: StandardScaler gives a constant the scale 1 at this size too. No other column here has the spread 1."""
        from sklearn.preprocessing import StandardScaler
        rng = np.random.default_rng(8)
        for value in VALUES:
            for column in (np.full(self.ROWS, value), value * (1 + 1e-3 * rng.normal(size=self.ROWS))):
                scale, found = StandardScaler().fit(beside(column)).scale_[0], trained(column)
                with self.subTest(value=value, constant=scale == 1.0):
                    self.assertEqual(found is None, scale == 1.0)
                    self.assertAlmostEqual((found or 1.0) / scale, 1.0, delta=1e-9)

    def test_every_pair_of_values_against_exact_fractions(self):
        """Exhaustive: the 25 columns whose halves are one of the values each. A column is refused exactly when the variance of the two fractions is 0.
        Negative control: the old limit, 1e-12 of the value, takes some of the 5 constants for varying columns."""
        misled = 0
        for pair in itertools.product(VALUES, repeat=2):
            column, variance = np.repeat(pair, self.ROWS // 2), statistics.pvariance([Fraction(x) for x in pair])
            found = trained(column)
            with self.subTest(pair=pair):
                self.assertEqual(found is None, variance == 0)
                self.assertAlmostEqual((found or 1.0) / (float(variance) ** 0.5 or 1.0), 1.0, delta=1e-9)
            table = beside(column)
            misled += variance == 0 and table.std(axis=0)[0] > 1e-12 * max(abs(table.mean(axis=0)[0]), 1.0)
        self.assertGreater(misled, 1)

    def test_a_constant_is_refused_in_every_form(self):
        """Invariant: beside another feature, in single precision and as a feature of the particles of a set. A small table in double precision was right before."""
        for value in (0.1, 91.2, 1e5 + 0.1):
            for rows in (1000, self.ROWS):
                column = np.full(rows, value)
                with self.subTest(value=value, rows=rows):
                    for x in (beside(column), beside(column).astype(np.float32)):
                        with self.assertRaisesRegex(training_data.InputError, r"\['c'\] are constant"):
                            training_data.fit_standardization(x, ["c", "n"])
                    with self.assertRaisesRegex(training_data.InputError, r"\['c'\] are constant"):
                        training_data.fit_particle_standardization(beside(column).reshape(-1, 10, 2), np.ones((rows // 10, 10), dtype=bool), ["c", "n"])


if __name__ == "__main__":
    unittest.main()
