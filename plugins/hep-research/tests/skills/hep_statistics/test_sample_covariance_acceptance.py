"""hep-statistics UNC-1 acceptance (spec Part B section 6.5), slow tier: set HEP_SLOW_TESTS=1 (runs as a Slurm
modules campaign with --slow, task spec A9.3/A9.6).

Pre-registered before the first run (record docs/dev/hep-statistics-plan/UNC-1.md, Design; the rules are the R1
agreement and approximation rules of spec section 4 R2, nothing here is tuned after seeing results):
  family of m = 8 comparisons, alpha = 0.05 family-wise, z = z_{1 - alpha/(2m)} = 2.734, beta = 0.2 (z_beta = 0.8416).
  Data vectors independent of the replicas; linear model y = a + b x (n_theta = 2) for the parameter tests.
  A1-A3 (agreement rule, power tolerance 0.02 relative, spec "[Proposal]" default): mean of the Hartlap-corrected
     chi2 at p = 10, N = 30: A1 model mean known, S about the sample mean, factor (N-p-2)/(N-1), expect p;
     A2 S about the known mean, factor (N-p-1)/N, expect p; A3 prediction = mean of the same replicas, expect
     p (1 + 1/N). sigma_comb = MC error of the toy mean (relative); toys 12,000 each: the relative sd of the
     corrected chi2 is 0.592 (A1, A3) and 0.584 (A2) from Hotelling's law, so (2.734 + 0.8416) sigma <= 0.02 needs
     >= 11,190 and 10,910.
  A4-A5 (agreement rule, 0.02 relative): p = 20, n_theta = 2, N = 30: Var(slope)/F^-1 against 2.80 and
     Var(slope)/mean(Hartlap-corrected variance) against 2.036; sigma_comb by bootstrap (200 resamples); toys
     100,000 (a 40,000-toy pilot on the login node gave sigma 0.0083 relative, so >= 89,000 are needed for
     sigma <= 0.00559); the test also asserts the power requirement with the measured sigma.
  A6-A7 (approximation rule, tau_approx = 0.12, the spec's UNC-1 setting): p = 20, n_theta = 2, N = 40:
     Dodelson-Schneider against Var(slope)/F^-1, Percival m1 against Var(slope)/mean(Hartlap variance);
     negative control (spec): the Hartlap-corrected variance without a parameter-error factor (error about -0.39)
     must be rejected at the same tau and toys; requirements (z + 0.84) sigma <= 0.12 and
     0.386 >= 0.12 + (z + 3.1) sigma, i.e. sigma <= 0.0336; toys 20,000.
  A8 Sellentin-Heavens on the full distribution: p = 20, N = 30, the probability integral transform of
     r^T S^-1 r through the Sellentin-Heavens (Hotelling) law is uniform: Kolmogorov-Smirnov p >= alpha/m = 0.00625;
     negative control: the Hartlap-corrected chi2 against chi2_p must give p < 0.00625; toys 20,000.
  Seeds: 61001 + k for comparison k (A4/A5 share 61004, A6/A7 and the control share 61006).
"""
import math
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
try:
    import numpy as np
    from scipy import stats
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False

M_FAMILY, ALPHA, BETA = 8, 0.05, 0.2
TOL_AGREE, TAU_APPROX = 0.02, 0.12
TOYS = {"A1": 12000, "A2": 12000, "A3": 12000, "A45": 100000, "A67": 20000, "A8": 20000}
BATCH = 5000


def z_family():
    return float(stats.norm.ppf(1 - ALPHA / (2 * M_FAMILY)))


def setting(p, seed):
    rng = np.random.default_rng(seed)
    a = rng.normal(size=(p, p))
    sig = a @ a.T / p + np.eye(p)
    x = np.linspace(0.0, 1.0, p)
    return rng, np.linalg.cholesky(sig), sig, np.column_stack([np.ones(p), x])


def batch_cov(s, known=None):
    n = s.shape[1]
    if known is None:
        xc = s - s.mean(axis=1, keepdims=True)
        return np.einsum("bni,bnj->bij", xc, xc) / (n - 1)
    xc = s - known
    return np.einsum("bni,bnj->bij", xc, xc) / n


def quad(r, S):
    return np.einsum("bi,bi->b", r, np.linalg.solve(S, r[..., None])[..., 0])


def gls_toys(p, n, toys, seed):
    """Slope estimates and their naive variances (X^T S^-1 X)^-1 with S from n replicas about the sample mean."""
    rng, L, sig, X = setting(p, seed)
    th = np.array([1.0, 2.0])
    est, var = [], []
    for start in range(0, toys, BATCH):
        b = min(BATCH, toys - start)
        s = rng.standard_normal((b, n, p)) @ L.T
        Si = np.linalg.inv(batch_cov(s))
        y = X @ th + rng.standard_normal((b, p)) @ L.T
        G = np.linalg.inv(np.einsum("ia,bij,jc->bac", X, Si, X))
        est.append(np.einsum("bac,ic,bij,bj->ba", G, X, Si, y)[:, 1])
        var.append(G[:, 1, 1])
    fisher_inv = np.linalg.inv(X.T @ np.linalg.solve(sig, X))[1, 1]
    return np.concatenate(est), np.concatenate(var), fisher_inv, rng


def bootstrap_relative_error(fn, n, rng, reps=200):
    vals = [fn(rng.integers(0, n, n)) for _ in range(reps)]
    return float(np.std(vals, ddof=1) / np.mean(vals))


@unittest.skipUnless(SLOW and HAVE, "slow (about a minute): set HEP_SLOW_TESTS=1")
class Acceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.stats import sample_covariance as SC
        cls.SC = SC
        cls.z = z_family()
        cls.zb = float(stats.norm.ppf(1 - BETA))

    def agree(self, toy, sigma, analytic, label):
        delta = (toy - analytic) / analytic
        self.assertLessEqual((self.z + self.zb) * sigma, TOL_AGREE, f"{label}: underpowered, sigma {sigma:.4g}")
        self.assertLessEqual(abs(delta), self.z * sigma, f"{label}: toy {toy:.5g} vs {analytic:.5g}")
        print(f"UNC-1 {label}: toy {toy:.5g} analytic {analytic:.5g} delta {delta:+.4f} sigma {sigma:.4f}",
              file=sys.stderr)

    def approx(self, value, toy, sigma, label):
        delta = (value - toy) / toy
        print(f"UNC-1 {label}: approx {value:.5g} toy {toy:.5g} delta {delta:+.4f} sigma {sigma:.4f}",
              file=sys.stderr)
        return abs(delta) <= TAU_APPROX + self.z * sigma

    def hartlap_mean(self, key, seed, mean, prediction_from_samples=False):
        p, n = 10, 30
        rng, L, _, _ = setting(p, seed)
        h = self.SC.hartlap_factor(n, p, mean)
        vals = []
        for start in range(0, TOYS[key], BATCH):
            b = min(BATCH, TOYS[key] - start)
            s = rng.standard_normal((b, n, p)) @ L.T
            S = batch_cov(s, None if mean == "estimated" else np.zeros(p))
            r = rng.standard_normal((b, p)) @ L.T
            if prediction_from_samples:
                r = r - s.mean(axis=1)
            vals.append(h * quad(r, S))
        v = np.concatenate(vals)
        target = self.SC.expected_corrected_chi2(n, p, prediction_from_samples)
        self.agree(float(v.mean()), float(v.std(ddof=1) / math.sqrt(len(v)) / target), target, key)

    def test_a1_hartlap_mean_known_model_mean(self):
        self.hartlap_mean("A1", 61001, "estimated")

    def test_a2_hartlap_mean_about_the_known_mean(self):
        self.hartlap_mean("A2", 61002, "known")

    def test_a3_hartlap_mean_prediction_from_the_same_replicas(self):
        self.hartlap_mean("A3", 61003, "estimated", prediction_from_samples=True)

    def test_a4_a5_exact_parameter_factors(self):
        p, n, nt = 20, 30, 2
        est, var, finv, rng = gls_toys(p, n, TOYS["A45"], 61004)
        h = self.SC.hartlap_factor(n, p, "estimated")
        vh = var / h
        r_true = float(est.var(ddof=1) / finv)
        s_true = bootstrap_relative_error(lambda i: est[i].var(ddof=1), len(est), rng)
        self.agree(r_true, s_true, self.SC.exact_factor_vs_true(n, p, nt, "estimated"), "A4 vs F^-1 (2.80)")
        r_h = float(est.var(ddof=1) / vh.mean())
        s_h = bootstrap_relative_error(lambda i: est[i].var(ddof=1) / vh[i].mean(), len(est), rng)
        self.agree(r_h, s_h, self.SC.exact_factor_vs_hartlap(n, p, nt, "estimated"), "A5 vs Hartlap (2.036)")

    def test_a6_a7_approximations_and_the_negative_control(self):
        p, n, nt = 20, 40, 2
        est, var, finv, rng = gls_toys(p, n, TOYS["A67"], 61006)
        vh = var / self.SC.hartlap_factor(n, p, "estimated")
        r_true = float(est.var(ddof=1) / finv)
        s_true = bootstrap_relative_error(lambda i: est[i].var(ddof=1), len(est), rng)
        r_h = float(est.var(ddof=1) / vh.mean())
        s_h = bootstrap_relative_error(lambda i: est[i].var(ddof=1) / vh[i].mean(), len(est), rng)
        for s in (s_true, s_h):
            self.assertLessEqual((self.z + 0.8416) * s, TAU_APPROX)
            self.assertLessEqual(TAU_APPROX + (self.z + 3.1) * s, 0.386)
        self.assertTrue(self.approx(self.SC.dodelson_schneider_factor(n, p, nt, "estimated"), r_true, s_true, "A6 DS"))
        self.assertTrue(self.approx(self.SC.percival_m1(n, p, nt, "estimated"), r_h, s_h, "A7 Percival"))
        self.assertFalse(self.approx(1.0, r_h, s_h, "A6/A7 negative control (no parameter-error factor)"))

    def test_a8_sellentin_heavens_full_distribution(self):
        p, n = 20, 30
        rng, L, _, _ = setting(p, 61008)
        nu = n - 1
        t2 = []
        for start in range(0, TOYS["A8"], BATCH):
            b = min(BATCH, TOYS["A8"] - start)
            S = batch_cov(rng.standard_normal((b, n, p)) @ L.T)
            t2.append(quad(rng.standard_normal((b, p)) @ L.T, S))
        t2 = np.concatenate(t2)
        u = stats.f.cdf(t2 * (nu - p + 1) / (nu * p), p, nu - p + 1)
        p_sh = stats.kstest(u, "uniform").pvalue
        p_nc = stats.kstest(self.SC.hartlap_factor(n, p, "estimated") * t2, stats.chi2(p).cdf).pvalue
        print(f"UNC-1 A8: KS p (Sellentin-Heavens) {p_sh:.4g}; negative control (Hartlap chi2 vs chi2_p) {p_nc:.3g}",
              file=sys.stderr)
        self.assertGreaterEqual(p_sh, ALPHA / M_FAMILY)
        self.assertLess(p_nc, ALPHA / M_FAMILY)
        # the routine's own law agrees with the vectorized one
        self.assertAlmostEqual(self.SC.hotelling_cdf(float(t2[0]), p, nu), float(u[0]), places=12)


if __name__ == "__main__":
    unittest.main()
