"""Closure of a synthetic correction chain (hep-measurement strengthening, WP-B): the nominal chain closes, a factor applied
twice or left out does not, the shift vectors and thresholds of references/analysis-validation.md are the ones that hold,
and a second truth spectrum stays within the spectral-shape systematic. All inputs are SYNTHETIC."""
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import numpy as np
    import scipy  # noqa: F401
    import synthetic_chain as chain
except ImportError:
    np = None

SEED = 20261226


@unittest.skipIf(np is None, "NumPy or SciPy is missing")
class Closure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(SEED)
        cls.factors = chain.corrections(chain.draw(chain.expected(chain.EVENTS_CORRECTIONS, 2.7), rng))
        cls.sample = chain.check_sample(rng)
        cls.ideal = chain.corrections(chain.expected(chain.EVENTS_CORRECTIONS, 2.7))

    def test_nominal_chain_closes(self):
        self.assertTrue(chain.close(self.factors, self.sample)["closes"])

    def test_every_testable_defect_is_rejected(self):
        needed = chain.threshold((chain.LEVEL - chain.LEVEL_CHI2) / 6, chain.MISS, 6)
        significance = chain.expected_significance(self.ideal, self.sample)
        self.assertEqual(set(significance), set(chain.INJECTED))
        for defect, times in chain.INJECTED.items():
            with self.subTest(defect=defect):
                self.assertGreater(min(significance[defect]), needed)
                result = chain.close(self.factors, self.sample, times)
                self.assertFalse(result["closes"])
                self.assertGreater(abs(result["z"][defect]), result["critical"])

    def test_shift_vectors_are_the_shifts(self):
        """Without fluctuations, a defect moves the result by exactly its shift vector."""
        content = chain.expected(chain.EVENTS_CHECK, 2.7)
        background = 0.1 * content["migration"].sum(axis=1)
        counts = content["migration"].sum(axis=1) + background
        np.testing.assert_allclose(chain.recover(counts, background, self.ideal), content["generated"], rtol=1e-9)
        shifts = chain.shift_vectors(content["generated"], background, self.ideal)
        for defect, times in chain.INJECTED.items():
            with self.subTest(defect=defect):
                moved = chain.recover(counts, background, self.ideal, times) - content["generated"]
                np.testing.assert_allclose(moved, shifts[defect], rtol=1e-7)

    def test_covariance_of_the_check_sample(self):
        """At a fixed number of generated events the events of a true bin are shared out: a multinomial covariance."""
        content = chain.expected(chain.EVENTS_CHECK, 2.7)
        table, generated = content["migration"], content["generated"]
        background = 0.1 * table.sum(axis=1)
        counts = table.sum(axis=1) + background
        exact = np.diag(counts) - (table / generated) @ table.T
        transfer = np.linalg.inv(self.ideal["response"]) / (self.ideal["efficiency"] * self.ideal["acceptance"])[:, None]
        found, _ = chain.covariances(counts, background, self.ideal, generated)
        scale = np.sqrt(np.diag(found))
        np.testing.assert_allclose(found / np.outer(scale, scale), transfer @ exact @ transfer.T / np.outer(scale, scale),
                                   atol=1e-9)

    def test_covariance_describes_the_scatter(self):
        rng = np.random.default_rng(SEED + 7)
        nominal = chain.expected(chain.EVENTS_CORRECTIONS, 2.7)
        statistics = []
        for _ in range(300):
            factors, sample = chain.corrections(chain.draw(nominal, rng)), chain.check_sample(rng)
            covariance = sum(chain.covariances(sample["counts"], sample["background"], factors, sample["truth"]))
            difference = chain.recover(sample["counts"], sample["background"], factors) - sample["truth"]
            statistics.append(difference @ np.linalg.solve(covariance, difference))
        self.assertAlmostEqual(float(np.mean(statistics)), 8, delta=4 * 4 / math.sqrt(300))  # variance 16 for 8 bins

    def test_covariance_with_weighted_events(self):
        """Subtract the sum of w^2 of the generated events, times c_i^2; checked by simulation."""
        text = re.sub(r"\s+", " ", (ROOT / "skills/hep-measurement/references/analysis-validation.md").read_text(
            encoding="utf-8"))
        self.assertIn("With weighted events subtract the sum of w^2 over the events generated in bin i, provided that "
                      "within a bin the weight is independent of what the detector does with the event", text)
        self.assertIn("multiply what is subtracted by c_i^2", text)
        rng = np.random.default_rng(SEED + 11)
        response, efficiency = np.array([[0.8, 0.15], [0.2, 0.85]]), np.array([0.5, 0.7])
        scale, events, repeats = np.array([2.0, 0.5]), np.array([300, 200]), 4000
        transfer = (scale / efficiency)[:, None] * np.linalg.inv(response)
        differences, variance, generated = [], np.zeros((2, 2)), np.zeros(2)
        for _ in range(repeats):
            counts, squares, truth = np.zeros(2), np.zeros(2), np.zeros(2)
            for j in range(2):
                weights = rng.exponential(1.0, rng.poisson(events[j]))  # spread weights, independent of the outcome
                found = rng.random(len(weights)) < efficiency[j]
                first = rng.random(len(weights)) < response[0, j]
                truth[j] = weights.sum()
                generated[j] += (weights ** 2).sum() / repeats
                for i, inside in enumerate((found & first, found & ~first)):
                    counts[i] += weights[inside].sum()
                    squares[i] += (weights[inside] ** 2).sum()
            differences.append(transfer @ counts - scale * truth)
            variance += np.diag(squares) / repeats
        scatter = np.cov(np.array(differences).T)
        full = transfer @ variance @ transfer.T
        size = np.sqrt(np.outer(np.diag(scatter), np.diag(scatter)))
        tolerance = 5 * math.sqrt(2 / repeats)
        np.testing.assert_allclose((full - np.diag(scale ** 2 * generated)) / size, scatter / size, atol=tolerance)
        for wrong in (events, scale ** 2 * events, generated):  # Phi_i in counts, and either factor left out
            self.assertGreater(np.abs((full - np.diag(wrong) - scatter) / size).max(), 2 * tolerance)

    def test_second_spectrum_within_the_systematic(self):
        systematic, second = chain.spectral_shift(3.0), chain.spectral_shift(2.85)
        self.assertTrue((np.abs(chain.spectral_shift(2.7)) < 1e-9).all())
        self.assertTrue((np.abs(second) <= np.abs(systematic)).all())
        self.assertGreater(np.abs(second).max(), 1e-3)  # it does not close within itself: the test can see the shape

    def test_documented_thresholds(self):
        self.assertEqual(round(chain.threshold(0.05, 0.05, 1), 2), 3.60)
        self.assertEqual(round(chain.threshold((0.05 - 0.025) / 5, 0.05, 1), 2), 4.45)
        self.assertAlmostEqual(chain.threshold(0.025 / 6, 0.05, 6), 2.86526 + 2.39398, places=4)
        text = (ROOT / "skills/hep-measurement/references/analysis-validation.md").read_text(encoding="utf-8")
        text = re.sub(r"\s+", " ", text)
        self.assertIn("3.6 for alpha_d = beta = 0.05 and K = 1", text)
        self.assertIn("4.45 for alpha = 0.05, alpha_chi2 = 0.025, m = 5, beta = 0.05 and K = 1", text)


if __name__ == "__main__":
    unittest.main()
