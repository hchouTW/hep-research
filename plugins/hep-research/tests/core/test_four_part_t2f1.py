"""Four-part test set (Part B section 7.1) for four Step 0 default tools whose coverage part the T2 audit left open
(hep-statistics T2-F1, follow-up of T2; user decisions D1-D4 of 2026-12-10): `poisson_diagnostics.py cls-limit`,
`combine_measurements.py`, `pdf_reweighting.py` and `project_uncertainty.py`. The toy-based checks of
`statistical_toys.py ratio-cov` and `unfold-scan` are in tests/core/test_four_part_t2f1_toys.py.

Every acceptance threshold, toy count, m and seed below was registered here and committed before the first run
(section 7.1 item 1). Seeds lie in the T2-F1 range 202650000-202650999. Rules: the CMB-2 coverage rule of section
7.1 item 2 (point estimate >= C - delta, delta = min(0.03, 0.3 (1 - C)), N >= z^2_(1-0.05/m) C (1 - C) / delta^2 and
binomial error <= 0.01; at C = 0.6827 the binomial clause sets N = 2167 for every m <= 37); the TST-1 two-sided size
rule (non-rejection of a continuous statistic: |rate - alpha| <= z_(1-0.05/m) sqrt(alpha (1 - alpha) / N)); the R1
agreement rule (|Delta| <= z_(1-0.05/(2m)) sigma_comb, power tolerance 0.02 relative, sigma_comb by bootstrap for a
spread) and the R1 approximation rule (|Delta| <= tau + z_(1-0.05/(2m)) sigma_comb, with a negative control that must
be rejected), both from the R2 acceptance.

cls-limit (exact sums, no toys):
- sigma_b = 0: the exact CLs coverage of every point of the committed coverage-grid benchmark (s in {0, 0.5, 1, 2, 3,
  5, 8} x b in {0, 0.5, 2, 5}, 95% CL) is >= 0.95 - 1e-12, and an independent recomputation (critical count n* by the
  CLs ratio, then the exact Poisson tail) agrees with the committed column within the benchmark's probability beyond
  its sum plus 1e-9.
- sigma_b > 0 (user decision D3): the auxiliary measurement b_hat ~ Normal(b, sigma_b) truncated at 0, and the tool run
  with b = b_hat and the known sigma_b (default 40 prior nodes). Coverage = integral over b_hat of P(N >= n*(b_hat) |
  s + b), exact in N; the b_hat integral is exact on the piecewise-constant n*(b_hat) (201-point grid in the truncated
  normal's probability, every change bisected to 1e-10; n* must be monotone in b_hat on the grid). Grid: b in {0.5, 3,
  10} x sigma_b / b in {0.1, 0.3} x s in {0.5, 1, 2, 3, 5, 8, 12}. Pass: every point >= 0.95 - 0.015. If a point falls
  short, D3 applies: an additive `warn` applicability condition, never a failure of the tool.
- The coverage criterion "limit >= s" is evaluated as "CLs(s) >= 1 - cl" with the tool's own prior nodes; checked
  against the tool's observed limit at n* and n* - 1 for s = 5 at b_hat = b in every sigma_b configuration.

combine_measurements.py (Gaussian toys through the tool's GLS solver; m = 10, N = 2167 per configuration):
- (A) two inputs of one bin, sigma 1 and 1.5, rho = 0 (declared independent); (B) one bin, sigma 1 and 2, rho = 0.6 (the
  negative-weight regime, rho > sigma1/sigma2); (C) three datasets x four bins, per-bin statistical sigmas and a shared
  2% normalization (every cross block non-zero, declared with a source).
- Tests: per-bin 68.27% coverage of value +- sqrt(covariance) (A 1, B 1, C 4), the joint Delta chi2 region (4 dof,
  quantile 0.6827) in C, and the size of the chi2 goodness-of-fit test (chi2 with ndf, p <= 0.05) in A, B and C:
  coverage >= 0.6527; size |rate - 0.05| <= z_(1-0.05/10) sqrt(0.05 x 0.95 / 2167) = 0.0121.
- Seeds 202650001 (A), 202650002 (B), 202650003 (C); numpy default_rng.

pdf_reweighting.py (user decision D4: graded on the Giele-Keller form; the NNPDF form is computed and recorded with no
pass or fail):
- Linear-Gaussian closure: theta (2 parameters) ~ prior Normal(theta0, Sigma0); 1000 replicas from the prior,
  predictions A theta with rows (1, x_i), x_i equally spaced in [0, 1] (x = 0.5 for one point); theta_true from the
  prior; data ~ Normal(A theta_true, v0 n I) with v0 = 0.04 (the same total information for every n_data); observable
  O = theta_1 + theta_2. The reweighted mean +- sd covers O_true.
- n_data in {1, 5, 20}, m = 3, N = 2167 toys each (fresh replicas every toy); pass >= 0.6527. Seeds 202650011-13.
- Negative benchmark: n_data = 20 with v0 = 1e-6 (seed 202650014): N_eff falls below the declared 10 and the run is
  warned (effective-replicas, fail / warned).

project_uncertainty.py (user decision D2: interval coverage not applicable, a labelled projection; the bias check
applies):
- sigma(k) closure at k = 4 for each scaling class, R1 agreement rule, m = 3 (z_(1-0.05/6) = 2.394), N = 15000 toys
  per class at k = 4, sigma_comb by bootstrap (500 resamples, seed 202650036) of the toy sd; the power condition
  (2.394 + 0.842) sigma_comb <= 0.02 is asserted. statistical-like: an efficiency from a control sample of 400 events
  (p = 0.8), control grows with the exposure (seed 202650031); floor: a model offset Normal(0, 0.015) (seed
  202650032); mixed: a floor 0.01 plus a control sample of 200 events (p = 0.5) that grows (seed 202650033).
- Z_A against the median toy Z (known-background q0) at k = 4 of s = 7.5, b = 2.5 (s = 30, b = 10), R1 approximation
  rule, tau = 0.10, m = 1 (z = 1.960), N = 15000 toys (seed 202650034), sigma_comb by bootstrap of the median (500,
  seed 202650035). Negative control s / sqrt(b) = 9.49 (error about +33%) must be rejected at the same tau and toys.
"""
import importlib.util
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.stats import poisson_diagnostics as pd  # noqa: E402
from tests.core.test_applicability_step0 import load_script, run  # noqa: E402

HAVE_NUMPY = importlib.util.find_spec("numpy") is not None
HAVE_SCIPY = HAVE_NUMPY and importlib.util.find_spec("scipy") is not None
NEEDS_NUMPY = unittest.skipUnless(HAVE_NUMPY, "NumPy missing")
NEEDS_SCIPY = unittest.skipUnless(HAVE_SCIPY, "NumPy/SciPy missing")

C68 = 0.6827
FLOOR68 = C68 - 0.03          # CMB-2 rule at 68.27% CL
COVERAGE_TOYS = 2167          # binomial-error clause at C = 0.6827 (m <= 37)


def z_two_sided(m: int) -> float:
    """z_(1-0.05/(2m)), the R1 agreement and approximation rules."""
    return NormalDist().inv_cdf(1.0 - 0.05 / (2 * m))


def z_one_sided(m: int) -> float:
    """z_(1-0.05/m), the CMB-2 and TST-1 rules."""
    return NormalDist().inv_cdf(1.0 - 0.05 / m)


def artifact_and_gate(cli: dict, name: str, poi: str):
    """Write a CLI output through result_artifact.build (likelihood-only, as for an unfolded spectrum) and return the
    artifact, its validation report and its publication gate (Part B section 7.1 item 4)."""
    from contracts.validate import publication_gate, validate_artifact
    ra = load_script("result_artifact")
    a = SimpleNamespace(paradigm="likelihood-only", construction="other", test_statistic="none",
                        coverage_check="not-checked", coverage_method="not studied (T2-F1 ledger probe)",
                        coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=[poi],
                        model=None, prior=None, sampler=None, assume_status=None, artifact_id=f"t2f1-{name}",
                        objective="T2-F1", created="2026-12-11")
    art = ra.build(cli, a, None)
    return art, validate_artifact(art), publication_gate(art)


def warned(out: dict) -> set:
    return {i["name"] for i in out.get("assumption_ledger", []) if (i["result"], i["action"]) == ("fail", "warned")}


# ------------------------------------------------------------------------------------------------ cls-limit
CLS_ALPHA = 1.0 - 0.95        # the tool's alpha = 1 - cl
HYBRID_B = (0.5, 3.0, 10.0)
HYBRID_REL = (0.1, 0.3)
HYBRID_S = (0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 12.0)
HYBRID_FLOOR = 0.95 - 0.015


def cls_ratio(nodes, s: float, n_cap: int):
    """CLs(s; n) for n = 0..n_cap with the tool's marginalization (mean over its prior nodes of the Poisson cdf)."""
    import numpy as np
    from scipy.stats import poisson
    n = np.arange(n_cap + 1)[:, None]
    bk = np.asarray(nodes, dtype=float)[None, :]
    return poisson.cdf(n, s + bk).mean(axis=1) / poisson.cdf(n, bk).mean(axis=1)


def n_star(b_hat: float, sigma_b: float, s: float, n_cap: int) -> int:
    """Smallest n whose CLs limit (tool run with b = b_hat, sigma_b) is >= s: CLs(s; n) >= alpha."""
    import numpy as np
    ok = np.nonzero(cls_ratio(pd._b_nodes(b_hat, sigma_b, 40), s, n_cap) >= CLS_ALPHA)[0]
    return int(ok[0]) if ok.size else n_cap + 1


def hybrid_coverage(b: float, sigma_b: float, s: float, grid: int = 200, tol: float = 1e-10) -> dict:
    """Coverage of the cls-limit upper limit at true (s, b), integrated over b_hat ~ Normal(b, sigma_b) truncated at 0
    (exact sum in N; exact integral over the piecewise-constant n*(b_hat))."""
    from scipy.stats import poisson
    dist = NormalDist(b, sigma_b)
    f0 = dist.cdf(0.0)
    n_cap = int(s + b + 8.0 * sigma_b + 10.0 * math.sqrt(s + b + 8.0 * sigma_b + 1.0) + 30)

    def at(u):
        return n_star(0.0 if u <= 0.0 else dist.inv_cdf(f0 + (1.0 - f0) * u), sigma_b, s, n_cap)

    us = [k / grid for k in range(grid)] + [1.0 - 1e-12]
    ns = [at(u) for u in us]
    steps = [b2 - b1 for b1, b2 in zip(ns, ns[1:])]
    monotone = all(d >= 0 for d in steps) or all(d <= 0 for d in steps)
    segments = []

    def refine(u1, n1, u2, n2):
        if n1 == n2:
            segments.append((u2 - u1, n1))
        elif u2 - u1 < tol:
            segments.extend(((u2 - u1) / 2.0, n) for n in (n1, n2))
        else:
            um = 0.5 * (u1 + u2)
            nm = at(um)
            refine(u1, n1, um, nm)
            refine(um, nm, u2, n2)

    for (u1, n1), (u2, n2) in zip(zip(us, ns), zip(us[1:], ns[1:])):
        refine(u1, n1, u2, n2)
    cov = math.fsum(w * float(poisson.sf(n - 1, s + b)) for w, n in segments)
    return {"coverage": cov, "monotone": monotone, "n_star_range": (min(ns), max(ns)), "n_cap": n_cap,
            "weight": math.fsum(w for w, _ in segments)}


COVERAGE_GRID_RESULTS = ROOT / "examples" / "stats-benchmarks" / "coverage-grid" / "output" / "results.json"


@NEEDS_SCIPY
class ClsLimitCoverage(unittest.TestCase):
    # the AMS-optional check (tools/check_ams_optional.py) copies the plugin without the examples' output folders;
    # tests.examples.test_stats_benchmarks reads the same file unconditionally in the full tree
    @unittest.skipUnless(COVERAGE_GRID_RESULTS.is_file(), "no committed output in this copy")
    def test_known_background_exact_coverage_on_the_committed_grid(self):
        """sigma_b = 0: every point of the committed coverage-grid benchmark covers at >= 0.95 (exact sum), and an
        independent recomputation from the critical count agrees with the committed column."""
        from scipy.stats import poisson
        res = json.loads(COVERAGE_GRID_RESULTS.read_text())
        self.assertEqual(len(res["exact"]), 28)
        for row in res["exact"]:
            with self.subTest(s=row["s"], b=row["b"]):
                self.assertGreaterEqual(row["cls"], 0.95 - 1e-12)
                n = n_star(row["b"], 0.0, row["s"], 200)
                mine = float(poisson.sf(n - 1, row["s"] + row["b"]))
                self.assertGreaterEqual(mine, 0.95 - 1e-12)
                self.assertLessEqual(abs(mine - row["cls"]), row["probability_beyond_sum"] + 1e-9)

    def test_criterion_agrees_with_the_tool_limit(self):
        """'limit >= s' and 'CLs(s) >= alpha' select the same counts: the tool's observed limit at n* is >= s and at
        n* - 1 is below s (s = 5, b_hat = b, every sigma_b configuration)."""
        s = 5.0
        for b in HYBRID_B:
            for rel in HYBRID_REL:
                with self.subTest(b=b, rel=rel):
                    sb = rel * b
                    n = n_star(b, sb, s, 200)
                    self.assertGreaterEqual(pd.cls_limit(n, b, 0.95, sb)["observed_upper_limit"], s)
                    if n > 0:
                        self.assertLess(pd.cls_limit(n - 1, b, 0.95, sb)["observed_upper_limit"], s)

    def test_marginalized_background_coverage(self):
        """sigma_b > 0 (D3): coverage over the auxiliary measurement, every grid point >= 0.95 - 0.015."""
        for b in HYBRID_B:
            for rel in HYBRID_REL:
                for s in HYBRID_S:
                    with self.subTest(b=b, rel=rel, s=s):
                        got = hybrid_coverage(b, rel * b, s)
                        self.assertTrue(got["monotone"], got)
                        self.assertAlmostEqual(got["weight"], 1.0 - 1e-12, delta=1e-9)
                        self.assertGreaterEqual(got["coverage"], HYBRID_FLOOR, got)


# ------------------------------------------------------------------------------------------- combine_measurements
ASSUME = {"justification": "synthetic test assumption", "scope": "this test only"}
EDGES = [-1.0, -0.5, 0.0, 0.5, 1.0]


def _dataset(ident: str, bins: int, aux) -> dict:
    obs = {"quantity": "differential-cross-section", "variables": [{"name": "x", "unit": "1", "edges": EDGES[:bins + 1]}],
           "phase_space": {"definition": "synthetic", "fiducial": False}, "level": "parton", "frame": "rest",
           "normalization": {"kind": "integrated-luminosity", "value": "not-applicable"},
           "bin_semantics": "bin-averaged", "unit": "pb", "conventions": {"energy_variable": "sqrt_s"}}
    return {"id": ident, "observable": obs, "covariance": "present", "auxiliary": list(aux), "uncertainties": [],
            "values": [0.0] * bins}


def combine_config(name: str):
    """(document, truth, joint covariance) of configuration A, B or C."""
    import numpy as np
    if name in ("A", "B"):
        s1, s2, rho = (1.0, 1.5, 0.0) if name == "A" else (1.0, 2.0, 0.6)
        aux = [] if name == "A" else ["alpha:norm"]
        cov = np.array([[s1 * s1, rho * s1 * s2], [rho * s1 * s2, s2 * s2]])
        corr = ({"between": ["alpha:A", "beta:B"], "independent": True, "assumption": ASSUME} if name == "A" else
                {"between": ["alpha:A", "beta:B"], "source": "alpha:norm", "assumption": ASSUME})
        doc = {"datasets": [_dataset("alpha:A", 1, aux), _dataset("beta:B", 1, aux)], "correlations": [corr]}
        truth = np.array([10.0])
    else:
        ids = ("alpha:A", "beta:B", "gamma:C")
        truth = np.array([100.0, 80.0, 60.0, 40.0])
        stat = np.concatenate([truth * f for f in (0.03, 0.05, 0.04)])
        y = np.concatenate([truth] * 3)
        cov = np.diag(stat ** 2) + 0.02 ** 2 * np.outer(y, y)
        doc = {"datasets": [_dataset(i, 4, ["alpha:norm"]) for i in ids],
               "correlations": [{"between": [ids[i], ids[j]], "source": "alpha:norm", "assumption": ASSUME}
                                for i in range(3) for j in range(i + 1, 3)]}
    doc["joint_covariance"] = cov.tolist()
    return doc, truth, cov


@NEEDS_SCIPY
class CombineCoverage(unittest.TestCase):
    SEEDS = {"A": 202650001, "B": 202650002, "C": 202650003}
    M = 10

    @classmethod
    def setUpClass(cls):
        import numpy as np
        from scipy.stats import chi2 as chi2_dist
        cm = load_script("combine_measurements")
        cls.results = {}
        for name, seed in cls.SEEDS.items():
            doc, truth, cov = combine_config(name)
            k, nsets = truth.size, len(doc["datasets"])
            rng = np.random.default_rng(seed)
            draws = rng.multivariate_normal(np.concatenate([truth] * nsets), cov, size=COVERAGE_TOYS, method="cholesky")
            per_bin, joint, reject, same = np.zeros(k), 0, 0, True
            quantile = chi2_dist.ppf(C68, k)
            for t, y in enumerate(draws):
                x, cov_x, chi2, ndf = cm.gls([y[i * k:(i + 1) * k] for i in range(nsets)], cov)
                if t < 20:   # the tool's own entry point gives the same combination
                    for d, part in zip(doc["datasets"], np.split(y, nsets)):
                        d["values"] = part.tolist()
                    r = cm.combine(doc)
                    same = same and r["status"] == "combined" and np.allclose(r["values"], x, rtol=1e-12, atol=0)
                dev = x - truth
                per_bin += np.abs(dev) <= np.sqrt(np.diag(cov_x))
                joint += float(dev @ np.linalg.solve(cov_x, dev)) <= quantile
                reject += chi2_dist.sf(chi2, ndf) <= 0.05
            cls.results[name] = {"per_bin": per_bin / COVERAGE_TOYS, "joint": joint / COVERAGE_TOYS,
                                 "size": reject / COVERAGE_TOYS, "same": same, "k": k}

    def test_the_toys_run_through_the_tool(self):
        for name, r in self.results.items():
            self.assertTrue(r["same"], name)

    def test_per_bin_coverage(self):
        for name, r in self.results.items():
            for j, c in enumerate(r["per_bin"]):
                with self.subTest(config=name, bin=j):
                    self.assertGreaterEqual(c, FLOOR68)
        # the binomial-error clause is the design condition on N at the nominal C (module docstring: it sets N = 2167)
        self.assertLessEqual(math.sqrt(C68 * (1 - C68) / COVERAGE_TOYS), 0.01)

    def test_joint_region_coverage(self):
        self.assertGreaterEqual(self.results["C"]["joint"], FLOOR68)

    def test_chi2_size(self):
        tol = z_one_sided(self.M) * math.sqrt(0.05 * 0.95 / COVERAGE_TOYS)
        for name, r in self.results.items():
            with self.subTest(config=name):
                self.assertLessEqual(abs(r["size"] - 0.05), tol)


@NEEDS_SCIPY
class CombineLedger(unittest.TestCase):
    def test_near_singular_warning_reaches_the_artifact_and_the_gate(self):
        """Label and ledger propagation: a near-singular joint covariance (rho = 1 - 1e-12) is combined with the warned
        joint-covariance-conditioning item; result_artifact.build carries the ledger unchanged and the publication
        gate lists the warned item."""
        doc, _, _ = combine_config("B")
        doc["datasets"][0]["values"], doc["datasets"][1]["values"] = [10.0], [10.5]
        rho = 1.0 - 1e-12
        doc["joint_covariance"] = [[1.0, rho * 2.0], [rho * 2.0, 4.0]]
        cm = load_script("combine_measurements")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps(doc))
            code, out = run(cm.main, [str(p)])
        self.assertEqual((code, out["status"]), (0, "combined"), out)
        self.assertIn("joint-covariance-conditioning", warned(out))
        art, report, gate = artifact_and_gate(out, "combine", "combined_value")
        self.assertTrue(report.ok, report.as_dict())
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        self.assertIn("joint-covariance-conditioning", {i["name"] for i in gate["ledger_summary"]})
        self.assertEqual(art["extension"]["results"]["cli_status"], "ok")

    def test_refused_combination_gives_no_artifact(self):
        """A combination the plan refused (no declared cross-dataset correlation) is not written as a result."""
        doc, _, _ = combine_config("B")
        doc["correlations"] = []
        cm = load_script("combine_measurements")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "c.json"
            p.write_text(json.dumps(doc))
            code, out = run(cm.main, [str(p)])
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        with self.assertRaises(ValueError):
            artifact_and_gate(out, "combine-refused", "combined_value")


class CombineAsymmetricStatus(unittest.TestCase):
    """The "combined" alias of result_artifact.py (CLI_STATUS_ALIASES, T2-F1) is global: combine_asymmetric.py reports the
    same success status, so its output is written as an ok result too (refused with ValueError before T2-F1, step-8 r1
    C2). It writes no assumption_ledger, so the publication gate holds the result unresolved (gate.ledger_missing)."""

    def test_asymmetric_combination_is_ok_and_held_by_the_gate(self):
        ca = load_script("combine_asymmetric")
        doc = {"quantity": "x", "method": "linear_variance",
               "measurements": [{"name": "A", "value": 2.0, "plus": 0.7, "minus": 0.4},
                                {"name": "B", "value": 2.5, "plus": 0.5, "minus": 0.5}]}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            p.write_text(json.dumps(doc))
            code, out = run(ca.main, ["measurements", "--input", str(p)])
        self.assertEqual((code, out["status"]), (0, "combined"), out)
        self.assertNotIn("assumption_ledger", out)
        art, report, gate = artifact_and_gate(out, "combine-asymmetric", "x")
        self.assertEqual(art["extension"]["results"]["cli_status"], "ok")
        self.assertNotIn("assumption_ledger", art["extension"])
        self.assertIn("gate.ledger_missing", json.dumps(gate))


# ------------------------------------------------------------------------------------------------ pdf_reweighting
PDF_THETA0 = (1.0, 0.5)
PDF_SIGMA0 = ((0.04, 0.006), (0.006, 0.01))
PDF_REPLICAS = 1000
PDF_V0 = 0.04


def pdf_toy(rng, n_data: int, v0: float):
    """One closure toy: (document for pdf_reweighting.run, true observable)."""
    import numpy as np
    x = np.array([0.5]) if n_data == 1 else np.linspace(0.0, 1.0, n_data)
    a = np.column_stack([np.ones(n_data), x])
    theta = rng.multivariate_normal(PDF_THETA0, PDF_SIGMA0, size=PDF_REPLICAS + 1)
    truth, reps = theta[0], theta[1:]
    cov = v0 * n_data * np.eye(n_data)
    observed = a @ truth + rng.normal(0.0, math.sqrt(v0 * n_data), size=n_data)
    doc = {"set": "synthetic", "kind": "replicas", "origin": "native-replicas", "predictions": reps @ a.T,
           "data": observed, "covariance": cov, "observables": {"O": reps.sum(axis=1)}}
    return doc, float(truth.sum())


def pdf_coverage(n_data: int, seed: int, toys: int = COVERAGE_TOYS) -> dict:
    import numpy as np
    pr = load_script("pdf_reweighting")
    rng = np.random.default_rng(seed)
    hits = {"reweighted": 0, "alternative": 0}
    neff = []
    for _ in range(toys):
        doc, o_true = pdf_toy(rng, n_data, PDF_V0)
        out = pr.run(doc, "giele-keller", 2, None, None)
        for key in hits:
            m = out["observables"]["O"][key]
            hits[key] += abs(o_true - m["mean"]) <= m["std"]
        neff.append(out["N_eff"])
    return {"giele_keller": hits["reweighted"] / toys, "nnpdf": hits["alternative"] / toys,
            "median_neff": float(np.median(neff))}


@NEEDS_NUMPY
class PdfReweightingCoverage(unittest.TestCase):
    SEEDS = {1: 202650011, 5: 202650012, 20: 202650013}

    @classmethod
    def setUpClass(cls):
        cls.results = {n: pdf_coverage(n, seed) for n, seed in cls.SEEDS.items()}

    def test_giele_keller_coverage(self):
        for n, r in self.results.items():
            with self.subTest(n_data=n):
                self.assertGreaterEqual(r["giele_keller"], FLOOR68)

    def test_alternative_form_is_recorded_without_a_verdict(self):
        """D4: the NNPDF form is computed from the same toys and recorded, with no pass or fail."""
        for r in self.results.values():
            self.assertTrue(0.0 <= r["nnpdf"] <= 1.0)

    def test_low_effective_sample_is_warned_and_reaches_the_gate(self):
        """Negative benchmark and ledger: very informative data (n_data = 20, v0 = 1e-6) leave N_eff below the declared
        10; the CLI warns effective-replicas and the warned item reaches the artifact and the gate summary."""
        import numpy as np
        pr = load_script("pdf_reweighting")
        doc, _ = pdf_toy(np.random.default_rng(202650014), 20, 1e-6)
        doc = {**{k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in doc.items()},
               "observables": {"O": doc["observables"]["O"].tolist()}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "rw.json"
            p.write_text(json.dumps(doc))
            code, out = run(pr.main, [str(p), "--weights", "giele-keller", "--min-replicas", "2"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertLess(out["outputs"]["N_eff"], 10.0)
        # one replica holds all but about 4e-6 of the weight, so N_eff is 1 (it was inf before the T2-F1 fix: a
        # subnormal weight overflowed n / w)
        self.assertAlmostEqual(out["outputs"]["N_eff"], 1.0, delta=1e-3)
        self.assertIn("effective-replicas", warned(out))
        art, report, gate = artifact_and_gate(out, "pdf", "O")
        self.assertTrue(report.ok, report.as_dict())
        self.assertEqual(art["extension"]["assumption_ledger"], out["assumption_ledger"])
        self.assertIn("effective-replicas", {i["name"] for i in gate["ledger_summary"]})


def peaked_weights(rng, n: int, spread: float):
    """Giele-Keller-like weights normalized to sum n: w_k = n exp(-chi2_k / 2) / sum_j exp(-chi2_j / 2) with chi2_k
    uniform on [0, spread], by log-sum-exp; a wide spread makes some weights subnormal or zero."""
    import numpy as np
    lw = -0.5 * rng.uniform(0.0, spread, size=n)
    lw -= lw.max()
    return n * np.exp(lw - np.log(np.exp(lw).sum()))


@NEEDS_SCIPY
class PdfNeffEntropyOracle(unittest.TestCase):
    """Sci-fix PDF-REWEIGHTING-NEFF-OVERFLOW (registered with this test before its first run; tolerance and seed fixed
    here). Oracle (independent implementation, third-party definition): N_eff = exp(H), H the Shannon entropy of the
    normalized weights p = w / N, computed by scipy.stats.entropy (scipy.special.entr, finite for subnormal p).
    pdf_reweighting.neff must agree within a relative 1e-12 (rounding of N log terms, measured differences about 4e-15)
    on: 300 Dirichlet weight vectors (N = 10, 100, 1000, concentration 0.05 to 5), 300 Giele-Keller-like vectors with a
    chi2 spread of 1400 to 1600 (subnormal weights) and the hand cases one replica holding all but 3e-310, 3e-320 and
    4e-6 of the weight. Seed 202650051. Before the fix, log(N / w) overflowed for subnormal w and N_eff was inf."""
    TOL = 1e-12

    def test_neff_equals_the_exponential_of_scipy_entropy(self):
        import numpy as np
        from scipy.stats import entropy
        pr = load_script("pdf_reweighting")
        rng = np.random.default_rng(202650051)
        cases = []
        for n in (10, 100, 1000):
            for _ in range(100):
                cases.append(rng.dirichlet(np.full(n, rng.uniform(0.05, 5.0))) * n)
                cases.append(peaked_weights(rng, n, rng.uniform(1400.0, 1600.0)))
        for eps in (1e-310, 1e-320):
            cases.append(np.array([4.0 - 3 * eps, eps, eps, eps]))
        cases.append(np.array([20.0 - 4e-6] + [4e-6 / 19] * 19))
        for i, w in enumerate(cases):
            expected = math.exp(entropy(w / w.sum()))
            got = pr.neff(w)
            with self.subTest(case=i, n=len(w)):
                self.assertTrue(math.isfinite(got), got)
                self.assertLessEqual(abs(got - expected), self.TOL * expected, (got, expected))


# ---------------------------------------------------------------------------------------------- project_uncertainty
PROJ_TOYS = 15000
PROJ_K = 4
PROJ_BOOT = 500
BUDGET = {"quantity": "SYNTHETIC flux in one bin", "stat": 0.02,
          "systematics": [{"name": "control", "scaling": "statistical-like", "sigma": math.sqrt(0.8 * 0.2 / 400),
                           "control_grows_with_exposure": True},
                          {"name": "model", "scaling": "floor", "sigma": 0.015, "control_grows_with_exposure": False},
                          {"name": "mixed", "scaling": "mixed", "a": 0.01, "b": math.sqrt(0.5 * 0.5 / 200),
                           "control_grows_with_exposure": True}],
          "counting": {"s": 7.5, "b": 2.5}}


def project(doc: dict, k: str) -> tuple[int, dict]:
    pu = load_script("project_uncertainty")
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "budget.json"
        p.write_text(json.dumps(doc))
        return run(pu.main, [str(p), "--k", k])


def bootstrap_std(rng, values, stat, resamples: int) -> float:
    import numpy as np
    idx = rng.integers(0, len(values), size=(resamples, len(values)))
    return float(np.std([stat(values[i]) for i in idx], ddof=1))


@NEEDS_NUMPY
class ProjectionClosure(unittest.TestCase):
    """Bias check of the projection (D2): sigma(k) and Z_A at k = 4 against toys at four times the exposure."""

    @classmethod
    def setUpClass(cls):
        code, out = project(BUDGET, str(PROJ_K))
        assert code == 0, out
        cls.out = out
        cls.row = out["projections"][0]

    def toy_sigma(self, name):
        import numpy as np
        rng = np.random.default_rng({"control": 202650031, "model": 202650032, "mixed": 202650033}[name])
        if name == "control":
            draws = rng.binomial(400 * PROJ_K, 0.8, size=PROJ_TOYS) / (400 * PROJ_K)
        elif name == "model":
            draws = rng.normal(0.0, 0.015, size=PROJ_TOYS)
        else:
            draws = rng.normal(0.0, 0.01, size=PROJ_TOYS) + rng.binomial(200 * PROJ_K, 0.5, size=PROJ_TOYS) / (200 * PROJ_K)
        return draws

    def test_sigma_k_agrees_with_the_toy_scatter(self):
        import numpy as np
        z = z_two_sided(3)
        boot = np.random.default_rng(202650036)
        got = {s["name"]: s["sigma"] for s in self.row["systematics"]}
        for name in ("control", "model", "mixed"):
            with self.subTest(scaling_class=name):
                draws = self.toy_sigma(name)
                toy = float(np.std(draws))
                comb = bootstrap_std(boot, draws, np.std, PROJ_BOOT) / toy
                self.assertLessEqual((z + NormalDist().inv_cdf(0.8)) * comb, 0.02, comb)   # power condition
                self.assertLessEqual(abs(got[name] - toy) / toy, z * comb, (got[name], toy, comb))

    def test_asimov_significance_against_the_median_toy(self):
        """R1 approximation rule, tau = 0.10, with the s / sqrt(b) negative control rejected."""
        import numpy as np
        s, b = 7.5 * PROJ_K, 2.5 * PROJ_K
        n = np.random.default_rng(202650034).poisson(s + b, size=PROJ_TOYS).astype(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            q0 = np.where(n > b, 2.0 * (n * np.log(n / b) - (n - b)), 0.0)
        zs = np.sqrt(q0)
        med = float(np.median(zs))
        comb = bootstrap_std(np.random.default_rng(202650035), zs, np.median, PROJ_BOOT) / med
        tol = 0.10 + z_two_sided(1) * comb
        self.assertLessEqual(abs(self.row["asimov_z"] - med) / med, tol, (self.row["asimov_z"], med, comb))
        control = s / math.sqrt(b)
        self.assertGreaterEqual(abs(control - med) / med, 0.10 + (z_two_sided(1) + 3.1) * comb)   # control strength
        self.assertGreater(abs(control - med) / med, tol)

    def test_projection_label_and_ledger_reach_the_gate(self):
        """Ledger and label: at k = 1 the scaled background 2.5 is below 10 (asymptotic-counts warned); the artifact
        keeps the projection label and the ledger, and the publication gate fails it with gate.projection."""
        code, out = project(BUDGET, "1,4")
        self.assertEqual((code, out["status"], out["label"]), (0, "ok", "projection"), out)
        self.assertIn("asymptotic-counts", warned(out))
        art, report, gate = artifact_and_gate(out, "projection", "total")
        self.assertIn("projection", art["status"])
        self.assertEqual(art["extension"]["assumption_ledger"], out["assumption_ledger"])
        self.assertEqual(gate["status"], "failed")
        self.assertIn("gate.projection", {r["code"] for r in gate["reasons"]})


if __name__ == "__main__":
    unittest.main()
