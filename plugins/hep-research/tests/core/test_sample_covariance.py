"""hep-statistics UNC-1: core/stats/sample_covariance.py (fast tier; never claims the acceptance criterion).

Oracles: the closed-form factors of spec Part B section 6.5 (2.80, 2.036, 3.67, 2.48 at p = 20, n_theta = 2, N = 30),
the Hartlap factor equal to core/simcal/likelihood.py bootstrap_report_factor, the Sellentin-Heavens density
normalized, Hotelling's T^2 law, Ledoit-Wolf against an independent loop implementation. Properties (Hypothesis when
installed): the Ledoit-Wolf estimate is positive definite and scale-equivariant, the intensity lies in [0, 1].
Small toy checks only (the acceptance comparisons are tests/skills/hep_statistics/test_sample_covariance_acceptance.py).
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

try:
    from hypothesis import given, settings, strategies as hst
    HAVE_HYPOTHESIS = True
except ImportError:  # pragma: no cover
    HAVE_HYPOTHESIS = False

if HAVE:
    from core.stats import sample_covariance as SC


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class Oracles(unittest.TestCase):
    def test_spec_example_factors(self):
        self.assertAlmostEqual(SC.exact_factor_vs_true(30, 20, 2, "estimated"), 2.80, places=12)
        self.assertAlmostEqual(SC.exact_factor_vs_hartlap(30, 20, 2, "estimated"), 224 / 110, places=12)
        self.assertAlmostEqual(round(SC.exact_factor_vs_hartlap(30, 20, 2, "estimated"), 3), 2.036)
        self.assertAlmostEqual(SC.dodelson_schneider_factor(30, 20, 2, "estimated"), 11 / 3, places=12)
        self.assertAlmostEqual(SC.percival_m1(30, 20, 2, "estimated"), 2.475, places=12)
        # error factors: square roots (1.67 and 1.43); 2.80 on the Hartlap-corrected covariance overestimates by ~37%
        self.assertAlmostEqual(math.sqrt(2.80), 1.673, places=3)
        self.assertAlmostEqual(math.sqrt(224 / 110), 1.427, places=3)
        self.assertAlmostEqual(2.80 / (224 / 110) - 1, 0.375, places=3)
        # N = 40: the approximations within 12% of the exact factors, the uncorrected Hartlap covariance -0.39 off
        self.assertAlmostEqual(SC.exact_factor_vs_true(40, 20, 2, "estimated"), 1.9, places=12)
        self.assertLess(SC.dodelson_schneider_factor(40, 20, 2, "estimated") / 1.9 - 1, 0.12)
        ex = SC.exact_factor_vs_hartlap(40, 20, 2, "estimated")
        self.assertLess(SC.percival_m1(40, 20, 2, "estimated") / ex - 1, 0.12)
        self.assertAlmostEqual(1 / ex - 1, -0.386, places=3)

    def test_hartlap_reuses_simcal_and_the_known_mean_form(self):
        from core.simulator_inference.likelihood import bootstrap_report_factor
        for n, p in ((30, 10), (2500, 50), (40, 20)):
            self.assertEqual(SC.hartlap_factor(n, p, "estimated"), bootstrap_report_factor(n, p))
            self.assertAlmostEqual(SC.hartlap_factor(n, p, "estimated"), (n - p - 2) / (n - 1))
            self.assertAlmostEqual(SC.hartlap_factor(n, p, "known"), (n - p - 1) / n)

    def test_domains(self):
        with self.assertRaises(SC.SampleCovarianceError):
            SC.hartlap_factor(22, 20, "estimated")      # nu = p + 1
        self.assertGreater(SC.hartlap_factor(23, 20, "estimated"), 0)
        with self.assertRaises(SC.SampleCovarianceError):
            SC.dodelson_schneider_factor(24, 20, 2, "estimated")   # N = p + 4
        with self.assertRaises(SC.SampleCovarianceError):
            SC.degrees_of_freedom(10, "sample")
        with self.assertRaises(SC.SampleCovarianceError):
            SC.degrees_of_freedom(True, "known")
        self.assertTrue(SC.invertible(21, 20, "estimated"))
        self.assertFalse(SC.invertible(20, 20, "estimated"))
        self.assertTrue(SC.invertible(20, 20, "known"))
        self.assertEqual(SC.expected_corrected_chi2(30, 10), 10.0)
        self.assertAlmostEqual(SC.expected_corrected_chi2(30, 10, True), 10 * (1 + 1 / 30))

    def test_sellentin_heavens_density_is_normalized_and_matches_hotelling(self):
        from scipy import integrate
        for p, nu in ((1, 3), (1, 10), (2, 5)):
            if p == 1:
                val = integrate.quad(lambda r: math.exp(SC.sellentin_heavens_logpdf(r * r / 1.7, nu, 1, math.log(1.7))),
                                     -np.inf, np.inf)[0]
            else:  # radial: area element 2 pi r dr with |S| = 1
                val = integrate.quad(lambda r: 2 * math.pi * r * math.exp(SC.sellentin_heavens_logpdf(r * r, nu, 2, 0.0)),
                                     0, np.inf)[0]
            self.assertAlmostEqual(val, 1.0, places=6, msg=(p, nu))
        # P(chi2 <= t) from the density equals Hotelling's law (p = 1: radial integral of the density)
        nu, t = 7, 2.3
        mass = integrate.quad(lambda r: 2 * math.exp(SC.sellentin_heavens_logpdf(r * r, nu, 1, 0.0)), 0, math.sqrt(t))[0]
        self.assertAlmostEqual(mass, SC.hotelling_cdf(t, 1, nu), places=8)
        self.assertAlmostEqual(SC.hotelling_cdf(t, 1, nu) + SC.hotelling_sf(t, 1, nu), 1.0, places=12)
        self.assertAlmostEqual(SC.sellentin_heavens_deviance(3.0, 9), 10 * math.log1p(3 / 9))

    def test_hotelling_law_small_toy(self):
        rng = np.random.default_rng(11)
        p, n = 4, 12
        u = []
        for _ in range(3000):
            s = rng.standard_normal((n, p))
            S = SC.sample_covariance(s)
            r = rng.standard_normal(p)
            u.append(SC.hotelling_cdf(float(r @ np.linalg.solve(S, r)), p, n - 1))
        from scipy.stats import kstest
        self.assertGreater(kstest(u, "uniform").pvalue, 1e-3)

    def test_sample_covariance_known_mean(self):
        x = np.array([[1.0, 2.0], [3.0, 1.0], [2.0, 4.0]])
        np.testing.assert_allclose(SC.sample_covariance(x), np.cov(x, rowvar=False))
        mu = np.array([2.0, 2.0])
        np.testing.assert_allclose(SC.sample_covariance(x, mu), (x - mu).T @ (x - mu) / 3)
        with self.assertRaises(SC.SampleCovarianceError):
            SC.sample_covariance(x, [1.0])
        with self.assertRaises(SC.SampleCovarianceError):
            SC.sample_covariance([[1.0, float("nan")], [1.0, 2.0]])


def _lw_reference(x):
    """Ledoit-Wolf (2004) written with explicit loops over the standardized samples (independent of the module)."""
    n, p = len(x), len(x[0])
    mean = [sum(r[j] for r in x) / n for j in range(p)]
    sd = [math.sqrt(sum((r[j] - mean[j]) ** 2 for r in x) / n) for j in range(p)]
    z = [[(r[j] - mean[j]) / sd[j] for j in range(p)] for r in x]
    c = [[sum(zk[i] * zk[j] for zk in z) / n for j in range(p)] for i in range(p)]
    d2 = sum((c[i][j] - (i == j)) ** 2 for i in range(p) for j in range(p)) / p
    b2 = sum((zk[i] * zk[j] - c[i][j]) ** 2 for zk in z for i in range(p) for j in range(p)) / (n * n * p)
    lam = min(b2, d2) / d2
    sd1 = [math.sqrt(sum((r[j] - mean[j]) ** 2 for r in x) / (n - 1)) for j in range(p)]
    return [[((i == j) * lam + (1 - lam) * c[i][j]) * sd1[i] * sd1[j] for j in range(p)] for i in range(p)], lam


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class LedoitWolf(unittest.TestCase):
    def test_against_the_reference(self):
        rng = np.random.default_rng(5)
        a = rng.normal(size=(4, 4))
        x = rng.standard_normal((9, 4)) @ a.T * np.array([1.0, 10.0, 0.1, 3.0])
        cov, lam = SC.ledoit_wolf(x)
        ref, lam_ref = _lw_reference(x.tolist())
        self.assertAlmostEqual(lam, lam_ref, places=12)
        np.testing.assert_allclose(cov, np.array(ref), rtol=1e-10)
        np.testing.assert_allclose(np.diag(cov), np.var(x, axis=0, ddof=1), rtol=1e-12)

    def test_n_below_p_gives_a_positive_definite_estimate(self):
        rng = np.random.default_rng(6)
        x = rng.standard_normal((8, 20))
        self.assertLess(np.linalg.matrix_rank(np.cov(x, rowvar=False)), 20)
        cov, lam = SC.ledoit_wolf(x)
        self.assertGreater(lam, 0.0)
        self.assertGreater(np.linalg.eigvalsh(cov)[0], 0.0)

    def test_large_n_shrinks_little_for_a_correlated_truth(self):
        rng = np.random.default_rng(7)
        corr = np.array([[1, 0.8, 0.5], [0.8, 1, 0.6], [0.5, 0.6, 1]])
        x = rng.standard_normal((20000, 3)) @ np.linalg.cholesky(corr).T
        _, lam = SC.ledoit_wolf(x)
        self.assertLess(lam, 0.01)

    def test_zero_variance_coordinate_is_refused(self):
        with self.assertRaises(SC.SampleCovarianceError):
            SC.ledoit_wolf([[1.0, 2.0], [1.0, 3.0], [1.0, 1.0]])

    if HAVE and HAVE_HYPOTHESIS:
        @settings(max_examples=40, deadline=None)
        @given(seed=hst.integers(0, 2 ** 31 - 1), n=hst.integers(3, 30), p=hst.integers(1, 12),
               scale=hst.floats(1e-3, 1e3))
        def test_property_psd_bounded_and_scale_equivariant(self, seed, n, p, scale):
            rng = np.random.default_rng(seed)
            x = rng.standard_normal((n, p)) @ rng.normal(size=(p, p))
            cov, lam = SC.ledoit_wolf(x)
            self.assertTrue(0.0 <= lam <= 1.0)
            self.assertGreaterEqual(np.linalg.eigvalsh(cov)[0], -1e-10 * np.max(np.abs(cov)))
            d = np.ones(p)
            d[0] = scale
            cov2, lam2 = SC.ledoit_wolf(x * d)        # metamorphic: rescale one coordinate
            self.assertAlmostEqual(lam2, lam, delta=1e-9)
            np.testing.assert_allclose(cov2, cov * np.outer(d, d), rtol=1e-8, atol=1e-12 * np.max(np.abs(cov2)))


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class Checks(unittest.TestCase):
    def test_gaussianity_flags_skewed_replicas(self):
        rng = np.random.default_rng(8)
        g = SC.gaussianity(rng.standard_normal((400, 5)))
        self.assertGreater(g["bonferroni_p"], 0.01)
        self.assertEqual(g["tests"], 10)
        g = SC.gaussianity(rng.exponential(size=(400, 5)))
        self.assertLess(g["bonferroni_p"], 1e-6)
        with self.assertRaises(SC.SampleCovarianceError):
            SC.gaussianity(np.ones((9, 2)))

    def test_skewness_and_kurtosis_tests_match_scipy(self):
        from scipy import stats
        rng = np.random.default_rng(81)
        for n in (5, 8, 9, 20, 30, 200):
            x = rng.standard_normal((n, 4)) ** np.array([1, 2, 3, 1])
            xc = x - x.mean(axis=0)
            m2 = np.mean(xc ** 2, axis=0)
            if n >= 8:
                np.testing.assert_allclose(SC.skewness_test_z(np.mean(xc ** 3, axis=0) / m2 ** 1.5, n),
                                           stats.skewtest(x).statistic, rtol=1e-10, atol=1e-12)
            np.testing.assert_allclose(SC.kurtosis_test_z(np.mean(xc ** 4, axis=0) / m2 ** 2, n),
                                       stats.kurtosistest(x).statistic, rtol=1e-10, atol=1e-12)
            g = SC.gaussianity(x)
            ps = ([stats.skewtest(x).pvalue] if n >= 8 else []) + [stats.kurtosistest(x).pvalue]
            pmin = float(np.min(np.concatenate(ps)))
            self.assertAlmostEqual(g["bonferroni_p"], min(1.0, pmin * g["tests"]), places=12)

    def test_gaussianity_not_checked_for_small_n(self):
        rng = np.random.default_rng(82)
        g = SC.gaussianity(rng.standard_normal((4, 3)))
        self.assertEqual((g["tests"], g["bonferroni_p"]), (0, None))
        self.assertEqual(len(g["not_checked"]), 2)
        g = SC.gaussianity(rng.standard_normal((6, 3)))   # kurtosis only below N = 8
        self.assertEqual((g["tests"], g["kurtosis_test"]), (3, "Anscombe-Glynn"))
        self.assertNotIn("skewness_test", g)

    def test_exact_factor_vs_uncorrected(self):
        h = SC.hartlap_factor(30, 20, "estimated")
        self.assertAlmostEqual(SC.exact_factor_vs_uncorrected(30, 20, 2, "estimated"),
                               SC.exact_factor_vs_hartlap(30, 20, 2, "estimated") / h, places=12)
        self.assertAlmostEqual(SC.exact_factor_vs_uncorrected(10, 8, 2, "estimated"), 8 * 9 / (2 * 3))  # nu = p + 1
        with self.assertRaises(SC.SampleCovarianceError):
            SC.exact_factor_vs_uncorrected(8, 8, 2, "estimated")   # nu - 1 = dof: no finite variance

    def test_data_is_a_replica(self):
        x = np.array([[1.0, 2.0], [3.0, 1.0], [2.0, 6.0]])
        self.assertEqual(SC.data_is_a_replica([3.0, 1.0], x), "replica 1")
        self.assertEqual(SC.data_is_a_replica([2.0, 3.0], x), "replica mean")
        self.assertIsNone(SC.data_is_a_replica([2.5, 3.0], x))

    def test_small_toy_hartlap_mean_moves_the_right_way(self):
        """Uncorrected chi2 is biased high by 1/h; the corrected one is near p (few toys: no acceptance claim)."""
        rng = np.random.default_rng(9)
        p, n = 5, 15
        vals = []
        for _ in range(2000):
            S = SC.sample_covariance(rng.standard_normal((n, p)))
            r = rng.standard_normal(p)
            vals.append(float(r @ np.linalg.solve(S, r)))
        h = SC.hartlap_factor(n, p, "estimated")
        self.assertGreater(np.mean(vals), p * 1.3)
        self.assertLess(abs(h * np.mean(vals) - p), 0.6)


if __name__ == "__main__":
    unittest.main()
