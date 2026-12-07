"""hep-statistics INF-2: oracles, metamorphic tests and fast negative benchmarks of core/stats/resample.py.

Oracles (spec Part B 6.2 INF-2): the BCa endpoints equal scipy.stats.bootstrap(method="BCa") computed on the identical
bootstrap replicates (bootstrap_result, n_resamples=0) to 1e-10 (|endpoint| + SE); z0 with SciPy's tie convention;
the acceleration of the mean against the closed form sum d^3 / (6 (sum d^2)^(3/2)); the type-7 quantile against
NumPy; the Student-t quantile against SciPy; the exact permutation p-value and the small-sample Student-t interval
against hep-ml's compare_model_runs.py. Metamorphic: affine equivariance of the percentile and BCa intervals, sign
reversal of permutation statistics. Negative benchmark (fast tier, not the coverage acceptance, which is the INF-2
studies): on an AR(1) series the i.i.d. bootstrap standard error of the mean is far below the block-bootstrap one.
All inputs SYNTHETIC.
"""
import importlib.util
import math
import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import resample as rs  # noqa: E402

try:
    import numpy as np
    from scipy import stats as sps
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover
    HAVE_SCIPY = False


def gauss(n, seed, mu=0.0, sigma=1.0):
    r = random.Random(seed)
    return [r.gauss(mu, sigma) for _ in range(n)]


def autoregressive_series(n, rho, seed):
    r = random.Random(seed)
    x, prev = [], r.gauss(0, 1) / math.sqrt(1 - rho * rho)
    for _ in range(n):
        prev = rho * prev + r.gauss(0, 1)
        x.append(prev)
    return x


@unittest.skipUnless(HAVE_SCIPY, "NumPy and SciPy needed for the oracles")
class ScipyOracles(unittest.TestCase):
    def _compare(self, x, stat_name, np_stat, cl, seed):
        stat = rs.statistic(stat_name)
        reps = rs.bootstrap_replicates(x, stat, 1500, random.Random(seed))
        theta = stat(x)
        jack = rs.jackknife_values(x, stat)
        mine = rs.bca_interval(reps, theta, jack, cl)
        prior = SimpleNamespace(bootstrap_distribution=np.array(reps))
        ref = sps.bootstrap((np.array(x),), np_stat, method="BCa", n_resamples=0, bootstrap_result=prior,
                            confidence_level=cl)
        se = float(np.std(np.array(reps), ddof=1))
        for a, b in ((mine["low"], ref.confidence_interval.low), (mine["high"], ref.confidence_interval.high)):
            self.assertLessEqual(abs(a - b), 1e-10 * (abs(b) + se), (stat_name, cl, a, b))
        lo, hi = rs.percentile_interval(reps, cl)
        refp = sps.bootstrap((np.array(x),), np_stat, method="percentile", n_resamples=0, bootstrap_result=prior,
                             confidence_level=cl)
        self.assertLessEqual(abs(lo - refp.confidence_interval.low), 1e-12 * (abs(lo) + se))
        self.assertLessEqual(abs(hi - refp.confidence_interval.high), 1e-12 * (abs(hi) + se))

    def test_bca_endpoints_equal_scipy_on_identical_replicates(self):
        r = random.Random(11)
        expo = [r.expovariate(1.0) for _ in range(120)]
        for cl in (0.68, 0.95):
            self._compare(gauss(100, 5), "mean", np.mean, cl, 1)
            self._compare(expo, "mean", np.mean, cl, 2)      # skewed: a clearly nonzero acceleration
            self._compare(expo, "std", lambda v, axis=-1: np.std(v, ddof=1, axis=axis), cl, 3)

    def test_quantile7_equals_numpy(self):
        r = random.Random(4)
        v = sorted(r.random() for _ in range(37))
        for p in (0.0, 0.01, 0.16, 0.5, 0.8413, 0.975, 1.0):
            self.assertAlmostEqual(rs.quantile7(v, p), float(np.quantile(v, p, method="linear")), places=14)

    def test_t_quantile_equals_scipy(self):
        for df in (1, 2, 4, 9, 30, 200):
            for p in (0.6, 0.84, 0.975, 0.995):
                self.assertAlmostEqual(rs.t_quantile(p, df), float(sps.t.ppf(p, df)), delta=1e-9 * max(1, abs(sps.t.ppf(p, df))))


class BcaPieces(unittest.TestCase):
    def test_z0_tie_convention(self):
        # replicates with ties at theta_hat: fraction < is 2/6, fraction <= is 4/6, z0 = Phi^-1(0.5) = 0
        self.assertEqual(rs.bca_z0([1.0, 1.0, 2.0, 2.0, 3.0, 3.0], 2.0), 0.0)
        # fractions 1/4 and 3/4 -> 1/2; fractions 0 and 1/4 -> 1/8
        self.assertAlmostEqual(rs.bca_z0([1.0, 2.0, 2.0, 3.0], 2.0), 0.0)
        self.assertAlmostEqual(rs.bca_z0([1.0, 2.0, 3.0, 4.0], 1.0), rs._N.inv_cdf(1 / 8), places=15)
        self.assertEqual(rs.bca_z0([2.0, 3.0], 1.0), -math.inf)  # every replicate above theta_hat
        self.assertEqual(rs.bca_z0([0.0, 0.5], 1.0), math.inf)

    def test_acceleration_of_the_mean_is_the_closed_form(self):
        r = random.Random(9)
        x = [r.expovariate(0.5) for _ in range(57)]
        jack = rs.jackknife_values(x, rs.statistic("mean"))
        m = sum(x) / len(x)
        d = [v - m for v in x]  # jackknife deviations of the mean are (x_i - mean)/(n - 1): the ratio is unchanged
        closed = sum(v ** 3 for v in d) / (6 * sum(v * v for v in d) ** 1.5)
        self.assertAlmostEqual(rs.bca_acceleration(jack), closed, delta=1e-12 * abs(closed))
        self.assertTrue(math.isnan(rs.bca_acceleration([1.0, 1.0, 1.0])))

    def test_undefined_bca_gives_nan_endpoints(self):
        res = rs.bca_interval([2.0, 3.0, 4.0], 1.0, [1.0, 1.1, 0.9], 0.68)
        self.assertTrue(math.isnan(res["low"]) and math.isnan(res["high"]))


class AgreementWithHepMl(unittest.TestCase):
    """The permutation and small-sample machinery agree with hep-ml's compare_model_runs.py (the code it reuses)."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("cmr_inf2", ROOT / "skills" / "hep-ml" / "scripts" /
                                                      "compare_model_runs.py")
        cls.cmr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.cmr)

    def test_exact_permutation_p_values(self):
        r = random.Random(3)
        base = [r.gauss(0.7, 0.05) for _ in range(6)]
        var = [b + r.gauss(0.02, 0.03) for b in base]
        mean = rs.statistic("mean")
        for paired in (True, False):
            mine = rs.permutation_test(base, var, mean, paired, "two-sided", 1000, random.Random(1))
            self.assertEqual(mine["method"], "exact")
            ref = self.cmr.permutation_p_value(base, var, paired, 1)
            self.assertAlmostEqual(mine["p_value"], ref, places=12, msg=paired)

    def test_jackknife_t_interval_of_the_mean_is_the_student_t_interval(self):
        r = random.Random(5)
        diffs = [r.gauss(0.01, 0.02) for _ in range(7)]
        res = self.cmr.compare([0.0] * 7, diffs, level=0.95)
        self.assertIn("Student-t", res["method"])
        x = list(diffs)
        stat = rs.statistic("mean")
        jack = rs.jackknife_values(x, stat)
        n = len(x)
        jbar = sum(jack) / n
        se = math.sqrt((n - 1) / n * sum((v - jbar) ** 2 for v in jack))
        self.assertAlmostEqual(se, math.sqrt(rs._var(x) / n), places=14)  # SE_jack of the mean = s / sqrt(n)
        tq = rs.t_quantile(0.975, n - 1)
        self.assertAlmostEqual(stat(x) - tq * se, res["interval"][0], places=6)
        self.assertAlmostEqual(stat(x) + tq * se, res["interval"][1], places=6)


class Engines(unittest.TestCase):
    def test_same_seed_same_result_and_different_seeds_differ(self):
        x = gauss(50, 1)
        stat = rs.statistic("median")
        a = rs.bootstrap_replicates(x, stat, 200, random.Random(7))
        self.assertEqual(a, rs.bootstrap_replicates(x, stat, 200, random.Random(7)))
        self.assertNotEqual(a, rs.bootstrap_replicates(x, stat, 200, random.Random(8)))

    def test_moving_blocks_are_contiguous_runs(self):
        x = list(range(100))
        out = rs.moving_block_resample(x, 7, random.Random(2))
        self.assertEqual(len(out), 100)
        for k in range(0, 98, 7):  # each block of 7 is a run of consecutive values of x
            blk = out[k:k + 7]
            self.assertEqual(blk, list(range(blk[0], blk[0] + len(blk))))

    def test_stationary_blocks_wrap_and_have_the_declared_mean_length(self):
        x = list(range(1000))
        r = random.Random(3)
        breaks = total = 0
        for _ in range(50):
            out = rs.stationary_resample(x, 10.0, r)
            self.assertEqual(len(out), 1000)
            total += len(out) - 1
            breaks += sum(1 for a, b in zip(out, out[1:]) if b != (a + 1) % 1000)
        self.assertAlmostEqual(total / max(breaks, 1), 10.0, delta=1.0)  # mean geometric block length

    def test_block_length_rule(self):
        self.assertEqual(rs.default_block_length(2000), 19)
        self.assertEqual(rs.default_block_length(1), 1)

    def test_lag1_detects_autoregression(self):
        self.assertLess(rs.lag1(autoregressive_series(500, 0.5, 1))["p"], 1e-6)
        self.assertAlmostEqual(rs.lag1(autoregressive_series(5000, 0.5, 2))["r1"], 0.5, delta=0.05)

    def test_permutation_monte_carlo_uses_plus_one_rule(self):
        a, b = gauss(30, 1), gauss(30, 2, mu=0.3)
        res = rs.permutation_test(a, b, rs.statistic("mean"), False, "two-sided", 199, random.Random(4))
        self.assertEqual(res["method"], "monte-carlo")
        self.assertEqual(res["p_value"], (1 + res["exceedances"]) / 200)
        self.assertGreater(res["p_value"], 0.0)


class Metamorphic(unittest.TestCase):
    """x -> c x + d (c > 0): the same resample indices give replicates c t + d, so the percentile and BCa intervals of
    the mean transform the same way (up to rounding); the std interval scales by c and ignores d."""

    def test_affine_equivariance(self):
        x = gauss(80, 21)
        c, d = 3.5, -2.0
        y = [c * v + d for v in x]
        for name, f in (("mean", lambda t: c * t + d), ("std", lambda t: c * t)):
            stat = rs.statistic(name)
            rx = rs.bootstrap_replicates(x, stat, 500, random.Random(1))
            ry = rs.bootstrap_replicates(y, stat, 500, random.Random(1))
            px, py = rs.percentile_interval(rx, 0.9), rs.percentile_interval(ry, 0.9)
            for a, b in zip(px, py):
                self.assertAlmostEqual(f(a), b, delta=1e-9 * (1 + abs(b)))
            bx = rs.bca_interval(rx, stat(x), rs.jackknife_values(x, stat), 0.9)
            by = rs.bca_interval(ry, stat(y), rs.jackknife_values(y, stat), 0.9)
            self.assertAlmostEqual(bx["acceleration"], by["acceleration"], delta=1e-9)
            for k in ("low", "high"):
                self.assertAlmostEqual(f(bx[k]), by[k], delta=1e-9 * (1 + abs(by[k])))

    def test_swapping_samples_reverses_the_permutation_statistic(self):
        a, b = gauss(9, 1), gauss(8, 2, mu=0.5)
        mean = rs.statistic("mean")
        ab = rs.permutation_test(a, b, mean, False, "greater", 1000, random.Random(1))
        ba = rs.permutation_test(b, a, mean, False, "less", 1000, random.Random(1))
        self.assertAlmostEqual(ab["statistic_observed"], -ba["statistic_observed"], places=12)
        self.assertAlmostEqual(ab["p_value"], ba["p_value"], places=12)


class NegativeBenchmark(unittest.TestCase):
    def test_iid_bootstrap_underestimates_the_error_of_a_correlated_mean(self):
        x = autoregressive_series(2000, 0.5, 8)
        mean = rs.statistic("mean")
        iid = rs._sd(rs.bootstrap_replicates(x, mean, 300, random.Random(1)))
        blk = rs._sd(rs.block_replicates(x, mean, 300, rs.default_block_length(2000), "moving", random.Random(1)))
        # the true standard error of an AR(1) mean is sqrt((1 + rho)/(1 - rho)) = 1.73 times the i.i.d. one
        self.assertLess(iid / blk, 0.75)


if __name__ == "__main__":
    unittest.main()
