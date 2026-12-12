"""Four-part test set (Part B section 7.1) for `core/stats/statistical_toys.py` `ratio-cov` and `unfold-scan`
(hep-statistics T2-F1, follow-up of T2; user decision D2 of 2026-12-10: ratio-cov needs coverage, unfold-scan is a
diagnostic without an interval, so its coverage is not applicable, but it needs a real oracle).

Every acceptance threshold, toy count, m and seed below was registered here and committed before the first run
(section 7.1 item 1); the rules are those named in tests/core/test_four_part_t2f1.py. Seeds lie in 202650000-202650999.

ratio-cov (coverage of the reported uncertainties; m = 12, N = 2167 outer realizations per count level):
- 4 bins, numerator c x (1.0, 1.2, 0.9, 1.1), denominator c x (1, 1, 1, 1), c in {1e2, 1e4} (1e2 is outside
  ratio-cov-analytic's domain of counts >= 1e4); systematics "eff" (sigma_num = sigma_den = 0.03, num_den_rho = 0.5,
  fully correlated across bins) and "scale" (sigma_num = 0.02, sigma_den = 0, exponential bin correlation, length 2).
- The tool runs once per level (inner toys 2000 at each level, seeds 202650021 at 1e2 and 202650022 at 1e4). Its
  per-bin statistical and systematic fractional spreads and the systematic correlation between bins give the per-bin
  covariance V_ij = r_i r_j (delta_ij f_stat_i^2 + f_sys_i f_sys_j rho_ij) (independent Poisson statistics, the
  declared correlated systematics); the weighted mean carries the tool's own total fractional spread.
- Outer realizations drawn independently with NumPy from the same generative model (Poisson counts times the
  multiplicative log-normal nuisances, seeds 202650023 at 1e2 and 202650024 at 1e4).
- Tests per level: 68.27% coverage of r_i +- sqrt(V_ii) for each bin (4), of the joint region (r - r0)^T V^-1 (r - r0)
  <= chi2_4 quantile 0.6827 (1), and of the weighted mean +- its total spread (1). Pass >= 0.6527 (CMB-2 rule; m = 12
  needs N >= 1677, the binomial clause sets 2167). Mean pulls and pull widths are reported in the record, not gated.

unfold-scan (oracle and spread; coverage not applicable, D2):
- Response: 4 bins, smearing columns (0.7, 0.2, 0, 0), (0.2, 0.6, 0.2, 0), (0, 0.2, 0.6, 0.2), (0, 0, 0.2, 0.7)
  rescaled to efficiency 0.9; truth (1000, 1500, 1200, 800); flat start; 8 iterations.
- Oracle 1: an independent NumPy D'Agostini recursion on the noise-free expected counts equals the tool's recursion
  at every iteration within 1e-10 relative.
- Oracle 2: the tool's scan (bias and spread per iteration, 1000 toys, seed 202650041) is reproduced from the same
  draws by the NumPy recursion within 1e-9 relative.
- Spread: the Adye linearized covariance (analytic Jacobian of the recursion at the expected counts, cross-checked by
  finite differences within 1e-5) against the tool's toy spread, R1 approximation rule, tau = 0.10 relative to the toy
  value, m = 8 iterations (z_(1-0.05/16) = 2.734), sigma_comb by bootstrap of the reproduced toys (300 resamples, seed
  202650042); the power condition (2.734 + 0.842) sigma_comb <= 0.10 is asserted. Negative control: the bin-by-bin
  spread 1/sqrt(eff_j truth_j) (migrations ignored) at iteration 8, analytic error about -0.31 against Adye, must be
  rejected; its required strength tau + (2.734 + 3.1) sigma_comb is asserted.
"""
import contextlib
import importlib.util
import io
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.stats import statistical_toys as st  # noqa: E402
from tests.core.test_four_part_t2f1 import (C68, COVERAGE_TOYS, FLOOR68, NEEDS_NUMPY, NEEDS_SCIPY,  # noqa: E402
                                            artifact_and_gate, warned, z_two_sided)

HAVE_NUMPY = importlib.util.find_spec("numpy") is not None
RATIO_TOYS_LOW, RATIO_TOYS_HIGH = 2000, 2000
SYSTEMATICS = [{"name": "eff", "sigma_num": 0.03, "sigma_den": 0.03, "num_den_rho": 0.5,
                "bin_correlation": {"kind": "full"}},
               {"name": "scale", "sigma_num": 0.02, "sigma_den": 0.0, "num_den_rho": 0.0,
                "bin_correlation": {"kind": "exponential", "length": 2}}]
SHAPE = (1.0, 1.2, 0.9, 1.1)


def ratio_doc(c: float) -> dict:
    return {"numerator": [c * f for f in SHAPE], "denominator": [c] * 4, "systematics": SYSTEMATICS}


def cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = st.main(argv)
    return code, json.loads(buf.getvalue())


def outer_ratios(rng, doc: dict, n: int):
    """Independent draws of the per-bin ratios from ratio-cov's generative model (NumPy)."""
    import numpy as np
    num, den = np.asarray(doc["numerator"]), np.asarray(doc["denominator"])
    k = num.size
    e = np.zeros((n, k))
    for sp in doc["systematics"]:
        kind = sp["bin_correlation"]["kind"]
        if kind == "full":
            z1, z2 = (np.repeat(rng.standard_normal((n, 1)), k, axis=1) for _ in range(2))
        else:
            length = sp["bin_correlation"]["length"]
            chol = np.linalg.cholesky(np.exp(-np.abs(np.subtract.outer(np.arange(k), np.arange(k))) / length))
            z1, z2 = (rng.standard_normal((n, k)) @ chol.T for _ in range(2))
        rho = sp["num_den_rho"]
        e += sp["sigma_num"] * z1 - sp["sigma_den"] * (rho * z1 + math.sqrt(1.0 - rho * rho) * z2)
    a, d = rng.poisson(num, size=(n, k)), rng.poisson(den, size=(n, k))
    assert d.min() > 0
    return a / d * np.exp(e)


@NEEDS_SCIPY
class RatioCovCoverage(unittest.TestCase):
    LEVELS = {1e2: (RATIO_TOYS_LOW, 202650021, 202650023), 1e4: (RATIO_TOYS_HIGH, 202650022, 202650024)}

    @classmethod
    def setUpClass(cls):
        import numpy as np
        from scipy.stats import chi2
        cls.results = {}
        q = chi2.ppf(C68, 4)
        for c, (toys, seed, outer_seed) in cls.LEVELS.items():
            doc = ratio_doc(c)
            res = st.ratio_cov(doc, toys, seed)
            r0 = np.asarray(res["nominal_ratio"])
            fs = np.asarray(res["fractional_spread_per_bin_statistical_only"])
            fy = np.asarray(res["fractional_spread_per_bin_systematic_only"])
            rho = np.asarray(res["systematic_correlation_between_bins"], dtype=float)
            v = np.outer(r0, r0) * (np.diag(fs ** 2) + np.outer(fy, fy) * rho)
            w = 1.0 / (r0 ** 2 * (1.0 / np.asarray(doc["numerator"]) + 1.0 / np.asarray(doc["denominator"])))
            w /= w.sum()
            rbar, tot = res["weighted_mean_ratio"], res["weighted_mean_fractional_spread"]["total"]
            r = outer_ratios(np.random.default_rng(outer_seed), doc, COVERAGE_TOYS)
            dev = r - r0
            sd = np.sqrt(np.diag(v))
            chi = np.einsum("ti,ij,tj->t", dev, np.linalg.inv(v), dev)
            cls.results[c] = {"per_bin": (np.abs(dev) <= sd).mean(axis=0), "joint": float((chi <= q).mean()),
                              "mean": float((np.abs(r @ w - rbar) <= tot * rbar).mean()),
                              "mean_pull": (dev / sd).mean(axis=0), "pull_width": (dev / sd).std(axis=0),
                              "lost": res["toys_lost_zero_denominator"]}

    def test_per_bin_coverage(self):
        for c, r in self.results.items():
            for j, cov in enumerate(r["per_bin"]):
                with self.subTest(counts=c, bin=j):
                    self.assertGreaterEqual(cov, FLOOR68)

    def test_joint_coverage(self):
        for c, r in self.results.items():
            with self.subTest(counts=c):
                self.assertGreaterEqual(r["joint"], FLOOR68)

    def test_weighted_mean_coverage(self):
        for c, r in self.results.items():
            with self.subTest(counts=c):
                self.assertGreaterEqual(r["mean"], FLOOR68)


class RatioCovLedger(unittest.TestCase):
    def test_zero_denominator_warning_reaches_the_artifact_and_the_gate(self):
        """Label and ledger propagation: a denominator of 3 expected counts loses toys to zero denominators
        (zero-denominator-fraction warned); result_artifact.build carries the ledger unchanged and the publication
        gate lists the warned item."""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.json"
            p.write_text(json.dumps({"numerator": [100, 50], "denominator": [3, 200], "systematics": []}))
            code, out = cli(["ratio-cov", "--input", str(p), "--toys", "300", "--seed", "202650025"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertIn("zero-denominator-fraction", warned(out))
        art, report, gate = artifact_and_gate(out, "ratio-cov", "weighted_mean_ratio")
        self.assertTrue(report.ok, report.as_dict())
        self.assertEqual(art["extension"]["assumption_ledger"], out["assumption_ledger"])
        self.assertIn("zero-denominator-fraction", {i["name"] for i in gate["ledger_summary"]})


# ------------------------------------------------------------------------------------------------ unfold-scan
UNFOLD_ITERS, UNFOLD_TOYS, UNFOLD_SEED = 8, 1000, 202650041
SMEAR = ((0.7, 0.2, 0.0, 0.0), (0.2, 0.6, 0.2, 0.0), (0.0, 0.2, 0.6, 0.2), (0.0, 0.0, 0.2, 0.7))   # rows reco, cols truth
TRUTH = (1000.0, 1500.0, 1200.0, 800.0)


def unfold_doc() -> dict:
    cols = [sum(SMEAR[i][j] for i in range(4)) for j in range(4)]
    return {"response": [[0.9 * SMEAR[i][j] / cols[j] for j in range(4)] for i in range(4)], "truth": list(TRUTH),
            "max_iterations": UNFOLD_ITERS}


def numpy_dagostini(counts, m, start, iters: int):
    """Independent D'Agostini recursion, vectorized over rows of counts: returns iters x toys x bins."""
    import numpy as np
    counts = np.atleast_2d(np.asarray(counts, dtype=float))
    eff = m.sum(axis=0)
    t = np.broadcast_to(np.asarray(start, dtype=float), (counts.shape[0], m.shape[1])).copy()
    out = []
    for _ in range(iters):
        denom = t @ m.T                                        # toys x reco
        ratio = np.divide(counts, denom, out=np.zeros_like(denom), where=(denom > 0) & (counts != 0))
        t = t * (ratio @ m) / eff
        out.append(t.copy())
    return np.array(out)


def adye_spread(m, start, mu, iters: int):
    """Adye's linearized covariance of each iteration at the expected counts mu: J diag(mu) J^T, with J = d t / d n
    propagated through the recursion; returns the Jacobians and the covariances."""
    import numpy as np
    eff = m.sum(axis=0)
    t, jac = np.asarray(start, dtype=float).copy(), np.zeros((m.shape[1], m.shape[0]))
    jacs, covs = [], []
    for _ in range(iters):
        d = m @ t
        a = m * t[None, :] / d[:, None]                        # A_ij = M_ij t_j / D_i
        t_new = (mu @ a) / eff
        dt_dt = (np.diag((mu / d) @ m) - np.einsum("i,ij,j,il->jl", mu / d ** 2, m, t, m)) / eff[:, None]
        jac = a.T / eff[:, None] + dt_dt @ jac
        t = t_new
        jacs.append(jac.copy())
        covs.append(jac @ np.diag(mu) @ jac.T)
    return jacs, covs


def rms_relative(values, truth):
    import numpy as np
    return float(np.sqrt(np.mean((np.asarray(values) / np.asarray(truth)) ** 2)))


@NEEDS_NUMPY
class UnfoldScanOracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import numpy as np
        cls.doc = unfold_doc()
        cls.m = np.array(cls.doc["response"])
        cls.truth = np.array(TRUTH)
        cls.mu = cls.m @ cls.truth
        cls.start = np.full(4, cls.truth.sum() / 4)               # flat start scaled to the truth total, as the tool
        cls.scan = st.unfold_scan(cls.doc, UNFOLD_TOYS, UNFOLD_SEED)
        rng = random.Random(UNFOLD_SEED)                          # the tool's draws, in the tool's order
        cls.counts = np.array([[st.poisson_draw(rng, x) for x in cls.mu] for _ in range(UNFOLD_TOYS)], dtype=float)
        cls.toys = numpy_dagostini(cls.counts, cls.m, cls.start, UNFOLD_ITERS)

    def test_noise_free_recursion_matches_at_every_iteration(self):
        import numpy as np
        mine = numpy_dagostini(self.mu, self.m, self.start, UNFOLD_ITERS)[:, 0, :]
        eff = list(self.m.sum(axis=0))
        tool = np.array(st._unfold(list(self.mu), self.doc["response"], eff, list(self.start), UNFOLD_ITERS))
        np.testing.assert_allclose(tool, mine, rtol=1e-10, atol=0)

    def test_scan_is_reproduced_from_the_same_draws(self):
        import numpy as np
        for k, row in enumerate(self.scan["scan"]):
            est = self.toys[k]
            bias = (est.mean(axis=0) - self.truth) / self.truth
            spread = est.std(axis=0) / self.truth
            with self.subTest(iterations=k + 1):
                self.assertAlmostEqual(row["rms_relative_bias"] / math.sqrt(np.mean(bias ** 2)), 1.0, delta=1e-9)
                self.assertAlmostEqual(row["rms_relative_spread"] / math.sqrt(np.mean(spread ** 2)), 1.0, delta=1e-9)

    def test_adye_jacobian_matches_finite_differences(self):
        import numpy as np
        jacs, _ = adye_spread(self.m, self.start, self.mu, UNFOLD_ITERS)
        h = 1e-4 * self.mu
        for i in range(4):
            up, dn = self.mu.copy(), self.mu.copy()
            up[i] += h[i]
            dn[i] -= h[i]
            fd = (numpy_dagostini(up, self.m, self.start, UNFOLD_ITERS)[:, 0, :]
                  - numpy_dagostini(dn, self.m, self.start, UNFOLD_ITERS)[:, 0, :]) / (2 * h[i])
            for k in range(UNFOLD_ITERS):
                np.testing.assert_allclose(jacs[k][:, i], fd[k], rtol=1e-5, atol=1e-9)

    def test_adye_spread_against_the_tool_toys_with_a_rejected_control(self):
        import numpy as np
        _, covs = adye_spread(self.m, self.start, self.mu, UNFOLD_ITERS)
        z = z_two_sided(UNFOLD_ITERS)
        boot = np.random.default_rng(202650042)
        idx = boot.integers(0, UNFOLD_TOYS, size=(300, UNFOLD_TOYS))
        naive = rms_relative(1.0 / np.sqrt(self.m.sum(axis=0) * self.truth) * self.truth, self.truth)
        for k, row in enumerate(self.scan["scan"]):
            toy = row["rms_relative_spread"]
            comb = float(np.std([rms_relative(self.toys[k][i].std(axis=0), self.truth) for i in idx], ddof=1)) / toy
            adye = rms_relative(np.sqrt(np.diag(covs[k])), self.truth)
            with self.subTest(iterations=k + 1):
                self.assertLessEqual((z + 0.8416) * comb, 0.10, comb)                     # power condition
                self.assertLessEqual(abs(adye - toy) / toy, 0.10 + z * comb, (adye, toy, comb))
            if k == UNFOLD_ITERS - 1:
                err = abs(naive - toy) / toy
                self.assertGreaterEqual(err, 0.10 + (z + 3.1) * comb, (naive, toy, comb))  # control strength
                self.assertGreater(err, 0.10 + z * comb)                                  # control rejected


class UnfoldScanLedger(unittest.TestCase):
    def test_scan_minimum_warning_reaches_the_artifact_and_the_gate(self):
        """Label and ledger propagation: a one-iteration scan has its minimum at the boundary
        (scan-minimum-interior warned); result_artifact.build carries the ledger unchanged and the gate lists it."""
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "u.json"
            p.write_text(json.dumps({"response": [[0.8, 0.1], [0.1, 0.8]], "truth": [50, 40], "max_iterations": 1}))
            code, out = cli(["unfold-scan", "--input", str(p), "--toys", "20", "--seed", "202650043"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertIn("scan-minimum-interior", warned(out))
        art, report, gate = artifact_and_gate(out, "unfold-scan", "minimum_total_at_iterations")
        self.assertTrue(report.ok, report.as_dict())
        self.assertEqual(art["extension"]["assumption_ledger"], out["assumption_ledger"])
        self.assertIn("scan-minimum-interior", {i["name"] for i in gate["ledger_summary"]})


if __name__ == "__main__":
    unittest.main()
