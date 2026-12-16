"""hep-statistics UNC-1 step-8 fixes, slow tier: set HEP_SLOW_TESTS=1 (runs as a Slurm modules campaign with --slow,
task spec A9.3/A9.6). Parameter-error coverage of the tool's own CLI and the false-alarm rate of samples-gaussian.

Pre-registered before the first run (committed in this header before any run of this module; record
docs/dev/hep-statistics-plan/UNC-1.md, Independent review). The criteria are the spec's, nothing is tuned after seeing
results: the R1 approximation rule of spec section 4 R2, |Delta| <= tau_approx + z sigma_comb, with tau_approx the
coverage tolerance delta = min(0.03, 0.3 (1 - C)) of spec section 7.1 item 2 for the coverage comparisons and half the
nominal rate for the false-alarm comparisons, each paired with the spec's negative-control requirement
|Delta_nc| >= tau_approx + (z + 3.1) sigma_comb.
  Family of m = 8 comparisons (C1-C5, K1-K3), alpha = 0.05 family-wise, z = z_{1 - alpha/(2m)} = 2.734,
  beta = 0.2 (z_beta = 0.8416); power requirement (z + z_beta) sigma_comb <= tau_approx.
  Coverage C1-C5: data y = X theta + e, e ~ N(0, Sigma) independent of the N replicas; linear model y = a + b x
     (n_theta = 2, x = linspace(0, 1, p), theta = (1, 2)); Sigma = A A^T / p + I with A standard normal (the
     acceptance module's setting); S the sample covariance of the replicas about their sample mean, given to the CLI as
     "cov" with --covariance-from-samples N and the declaration data-independent-of-samples. The interval is
     b_hat +- theta_errors[1] printed by `covariance_fit.py fit` (main(), in process); nominal C = 0.6827,
     tau_approx = 0.03 absolute, sigma_comb = sqrt(C (1 - C) / M) (the toys' binomial error at nominal).
     C1 p = 20, N = 30; C2 p = 20, N = 59; C3 p = 8, N = 20; C4 p = 20, N = 23 (all with N / p < 3, so
     hartlap-samples-sufficient routes chi2 to Sellentin-Heavens and the errors must stay frequentist);
     C5 the C1 toys with --parameter-errors dodelson-schneider (31% off the exact factor: parameter-error-approximation
     warns and the exact factor is used).
     M = 3200 toys each: sigma_comb = 0.00823, (2.734 + 0.8416) sigma = 0.0294 <= 0.03.
     Negative control (the errors the pre-fix tool printed): theta_errors of `covariance_fit.py fit-sellentin-heavens`
     (the Sellentin-Heavens curvature) on the same toys, C1-C4 (C5 shares C1's), must be rejected; its coverage
     (step-8 reviewer: 43.9%, 58%, 56%, 30%) is off by >= 0.10, above the requirement
     0.03 + (2.734 + 3.1) sigma_nc <= 0.03 + 5.834 x 0.0088 = 0.081.
  False-alarm rate K1-K3 of samples-gaussian (SC.gaussianity: D'Agostino skewness and Anscombe-Glynn kurtosis tests,
     Bonferroni over the tests run; an alarm is bonferroni_p < 0.01, the [Proposal] threshold of the contract) on
     multivariate Gaussian replicas with Sigma as above: K1 N = 30, p = 20; K2 N = 20, p = 5; K3 N = 100, p = 10;
     nominal 0.01, tau_approx = 0.005 absolute, sigma_comb = sqrt(0.01 x 0.99 / M); M = 6000 each: sigma_comb =
     0.00128, (2.734 + 0.8416) sigma = 0.0046 <= 0.005. Negative control: the pre-fix normal approximation (z-scores
     g1 / SE(g1) and (g2 + 6 / (N + 1)) / SE(g2), Bonferroni over 2p) on the K1 toys, false-alarm rate about 0.146
     (step-8 reviewer), must be rejected; requirement 0.005 + 5.834 sigma_nc = 0.032 (sigma_nc at 0.146).
  Seeds: 62001 + k for comparison k (C5 uses C1's toys, seed 62001).
"""
import contextlib
import importlib.util
import io
import json
import math
import os
import sys
import tempfile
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
NOMINAL_COVERAGE, TAU_COVERAGE = 0.6827, 0.03
NOMINAL_ALARM, TAU_ALARM, ALARM_THRESHOLD = 0.01, 0.005, 0.01
TOYS_COVERAGE, TOYS_ALARM = 3200, 6000
SETTINGS = {"C1": (20, 30, 62001), "C2": (20, 59, 62002), "C3": (8, 20, 62003), "C4": (20, 23, 62004)}
ALARMS = {"K1": (30, 20, 62006), "K2": (20, 5, 62007), "K3": (100, 10, 62008)}
DECLARE = {"declarations": [{"name": "data-independent-of-samples",
                             "justification": "toy data generated independently of the replicas"}]}


def z_family():
    return float(stats.norm.ppf(1 - ALPHA / (2 * M_FAMILY)))


def sigma_matrix(p, rng):
    a = rng.normal(size=(p, p))
    return a @ a.T / p + np.eye(p)


def old_normal_approximation_p(x):
    """The pre-fix samples-gaussian statistic (negative control): normal z-scores of g1 and g2, Bonferroni over 2p."""
    n, p = x.shape
    xc = x - x.mean(axis=0)
    m2 = np.mean(xc ** 2, axis=0)
    g1 = np.mean(xc ** 3, axis=0) / m2 ** 1.5
    g2 = np.mean(xc ** 4, axis=0) / m2 ** 2 - 3.0
    se1 = math.sqrt(6.0 * (n - 2) / ((n + 1) * (n + 3)))
    se2 = math.sqrt(24.0 * n * (n - 2) * (n - 3) / ((n + 1) ** 2 * (n + 3) * (n + 5)))
    z = np.concatenate([g1 / se1, (g2 + 6.0 / (n + 1)) / se2])
    return min(1.0, float(2.0 * stats.norm.sf(np.max(np.abs(z)))) * 2 * p)


@unittest.skipUnless(SLOW and HAVE, "slow (CLI coverage toys): set HEP_SLOW_TESTS=1")
class Coverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "unc1_cov_cf", ROOT / "skills" / "hep-statistics" / "scripts" / "covariance_fit.py")
        cls.cf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.cf)
        from core.stats import sample_covariance as SC
        cls.SC = SC
        cls.z = z_family()
        cls.zb = float(stats.norm.ppf(1 - BETA))
        cls.scratch = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.scratch.name)
        (cls.dir / "app.json").write_text(json.dumps(DECLARE))
        cls.cache = {}

    @classmethod
    def tearDownClass(cls):
        cls.scratch.cleanup()

    def cli(self, doc, argv):
        f = self.dir / "in.json"
        f.write_text(json.dumps(doc))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.cf.main([argv[0], "--input", str(f)] + argv[1:]
                                + ["--applicability", str(self.dir / "app.json")])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0, out)
        return out

    def toys(self, key, extra=(), op="fit"):
        p, n, seed = SETTINGS[key]
        rng = np.random.default_rng(seed)
        L = np.linalg.cholesky(sigma_matrix(p, rng))
        x = np.linspace(0.0, 1.0, p)
        mean = 1.0 + 2.0 * x
        hits, first = 0, None
        for _ in range(TOYS_COVERAGE):
            s = rng.standard_normal((n, p)) @ L.T
            y = mean + L @ rng.standard_normal(p)
            doc = {"y": y.tolist(), "x": x.tolist(), "model": "line", "cov": np.cov(s, rowvar=False).tolist()}
            out = self.cli(doc, [op, "--covariance-from-samples", str(n), *extra])
            first = first or out
            hits += abs(out["theta"][1] - 2.0) <= out["theta_errors"][1]
        return hits / TOYS_COVERAGE, first

    def judge(self, label, cov, control=None):
        sigma = math.sqrt(NOMINAL_COVERAGE * (1 - NOMINAL_COVERAGE) / TOYS_COVERAGE)
        delta = cov - NOMINAL_COVERAGE
        print(f"UNC-1 {label}: coverage {cov:.4f} delta {delta:+.4f} sigma {sigma:.4f}", file=sys.stderr)
        self.assertLessEqual((self.z + self.zb) * sigma, TAU_COVERAGE, f"{label}: underpowered")
        self.assertLessEqual(abs(delta), TAU_COVERAGE + self.z * sigma, f"{label}: coverage {cov:.4f}")
        if control is not None:
            snc = math.sqrt(control * (1 - control) / TOYS_COVERAGE)
            dnc = control - NOMINAL_COVERAGE
            print(f"UNC-1 {label} control (Sellentin-Heavens curvature): coverage {control:.4f} delta {dnc:+.4f} "
                  f"sigma {snc:.4f}", file=sys.stderr)
            self.assertGreaterEqual(abs(dnc), TAU_COVERAGE + (self.z + 3.1) * snc, f"{label}: control not rejected")

    def coverage(self, key):
        cov, first = self.toys(key)
        ledger = {i["name"]: i["action"] for i in first["assumption_ledger"]}
        self.assertEqual(ledger["hartlap-samples-sufficient"], "method-switched")
        self.assertTrue(first["sample_covariance"]["parameter_errors"]["frequentist"])
        control, _ = self.toys(key, op="fit-sellentin-heavens")
        self.judge(key, cov, control)

    def test_c1_p20_n30(self):
        self.coverage("C1")

    def test_c2_p20_n59(self):
        self.coverage("C2")

    def test_c3_p8_n20(self):
        self.coverage("C3")

    def test_c4_p20_n23(self):
        self.coverage("C4")

    def test_c5_dodelson_schneider_outside_tolerance_uses_the_exact_factor(self):
        cov, first = self.toys("C1", extra=("--parameter-errors", "dodelson-schneider"))
        ledger = {i["name"]: i["action"] for i in first["assumption_ledger"]}
        self.assertEqual(ledger["parameter-error-approximation"], "warned")
        self.assertEqual(first["sample_covariance"]["parameter_errors"]["method"], "exact")
        self.judge("C5", cov)   # its control is C1's (same toys)


@unittest.skipUnless(SLOW and HAVE, "slow (false-alarm toys): set HEP_SLOW_TESTS=1")
class FalseAlarm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.stats import sample_covariance as SC
        cls.SC = SC
        cls.z = z_family()
        cls.zb = float(stats.norm.ppf(1 - BETA))

    def rate(self, key, control=False):
        n, p, seed = ALARMS[key]
        rng = np.random.default_rng(seed)
        L = np.linalg.cholesky(sigma_matrix(p, rng))
        alarms = alarms_nc = 0
        for _ in range(TOYS_ALARM):
            x = rng.standard_normal((n, p)) @ L.T
            alarms += self.SC.gaussianity(x)["bonferroni_p"] < ALARM_THRESHOLD
            if control:
                alarms_nc += old_normal_approximation_p(x) < ALARM_THRESHOLD
        return alarms / TOYS_ALARM, alarms_nc / TOYS_ALARM

    def judge(self, key, control=False):
        r, rnc = self.rate(key, control)
        sigma = math.sqrt(NOMINAL_ALARM * (1 - NOMINAL_ALARM) / TOYS_ALARM)
        print(f"UNC-1 {key}: false-alarm rate {r:.5f} delta {r - NOMINAL_ALARM:+.5f} sigma {sigma:.5f}",
              file=sys.stderr)
        self.assertLessEqual((self.z + self.zb) * sigma, TAU_ALARM, f"{key}: underpowered")
        self.assertLessEqual(abs(r - NOMINAL_ALARM), TAU_ALARM + self.z * sigma, f"{key}: rate {r:.5f}")
        if control:
            snc = math.sqrt(rnc * (1 - rnc) / TOYS_ALARM)
            print(f"UNC-1 {key} control (normal approximation): false-alarm rate {rnc:.5f} sigma {snc:.5f}",
                  file=sys.stderr)
            self.assertGreaterEqual(abs(rnc - NOMINAL_ALARM), TAU_ALARM + (self.z + 3.1) * snc, f"{key}: control not rejected")

    def test_k1_n30_p20(self):
        self.judge("K1", control=True)

    def test_k2_n20_p5(self):
        self.judge("K2")

    def test_k3_n100_p10(self):
        self.judge("K3")


if __name__ == "__main__":
    unittest.main()
