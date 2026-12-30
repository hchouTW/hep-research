"""Property-based tests of the Step 0 default tools (hep-statistics T2; Part B §7.2), with hypothesis, an optional
test-only dependency: the classes are skipped without it (the settings are fast() of tests/core/test_properties.py:
derandomized, so a failure reproduces). One class per tool; tests/core/test_step0_robust.py lists them per tool.

Invariants: a profile CLs expected band is ordered; the half-chi2 discovery p-value is half the naive one; a
multi-bin q0 is non-negative with its half-chi2 tail as p-value; the asymptotic CLs limit of a shape model is not below its CLs+b limit; an inner profile contour lies inside the outer
one along every ray; a constant fit with a diagonal covariance is the weighted mean; replica weights average to 1 with
an effective number of replicas between 1 and N; a noise-free C90 series returns its truth; a ratio correlation
matrix is symmetric with unit diagonal; independent identical chains converge; a DAG has no stage-graph finding and a
back edge is a cycle; the Li & Ma sign follows the excess; a look-elsewhere global p-value is not below the local
one; a saturated deviance is non-negative and its p-value a probability; two splits give overall chi2 = pairwise
chi2; two uncorrelated measurements combine between them with a smaller variance; the total unfolding error is the
quadrature sum of bias and spread; a full-rank TSVD closure is exact; a projected uncertainty does not grow with
exposure; a tail-extrapolation envelope holds its nominal prediction; an efficiency interval holds k/n inside [0, 1];
a result artifact keeps a CLI's non-ok status.
Tolerances are stated per test. Run from the plugin root with `python3 -m unittest tests.core.test_properties_step0`.
"""
import copy
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from tests.core.test_properties import HAVE, SKIP, example, fast, given, st  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402

HAVE_NUMPY = importlib.util.find_spec("numpy") is not None
HAVE_SCIPY = HAVE_NUMPY and importlib.util.find_spec("scipy") is not None
NEEDS_NUMPY = unittest.skipUnless(HAVE_NUMPY, "NumPy missing")
NEEDS_SCIPY = unittest.skipUnless(HAVE_SCIPY, "NumPy/SciPy missing")
BAND_ORDER = ("-2sigma", "-1sigma", "median", "+1sigma", "+2sigma")


@unittest.skipUnless(HAVE, SKIP)
class ProfileLimitProperties(unittest.TestCase):
    @fast(5, shrink=False)
    @given(st.integers(0, 8), st.floats(0.5, 6.0, allow_nan=False), st.floats(0.0, 1.0, allow_nan=False))
    def test_profile_cls_expected_band_is_ordered(self, n, b, sig):
        """profile-cls: the expected limits are quantiles of one toy distribution, so they are ordered, and every
        limit is positive."""
        r = ll.profile_cls(n, b, sig * b, 0.95, 100, 100, 1)
        band = r["expected_under_background_only"]
        vals = [band[k] for k in BAND_ORDER if band.get(k) is not None]
        self.assertGreater(r["observed_upper_limit"], 0.0)
        for lo, hi in zip(vals, vals[1:]):
            self.assertLessEqual(lo, hi + 1e-12)

    @fast(25)
    @given(st.integers(0, 40), st.floats(0.5, 20.0, allow_nan=False), st.floats(0.0, 0.5, allow_nan=False))
    def test_half_chi2_p_value_is_half_the_naive_one(self, n, b, rel):
        """profile-significance: for q0 > 0 the half-chi2 p-value is exactly half the naive chi2(1) p-value (both
        from the same q0: relative 1e-12), and q0 = 0 (p = 0.5 and 1) for a deficit."""
        r = ll.profile_significance(n, b, rel * b, 100, 1)
        half, naive = r["p_value_half_chi2_asymptotic"], r["p_value_naive_wilks_chi2_1dof"]
        self.assertLessEqual(abs(half - 0.5 * naive), 1e-12 * max(naive, 1e-300))
        if n <= b:
            self.assertAlmostEqual(half, 0.5, places=9)

    @fast(25)
    @given(st.lists(st.tuples(st.integers(0, 40), st.floats(1.0, 30.0, allow_nan=False), st.floats(0.5, 5.0, allow_nan=False)),
                    min_size=1, max_size=4))
    def test_shape_significance_q0_and_its_p_value(self, rows):
        """shape-significance: q0 >= 0 (mu >= 0 is profiled), q0 = 0 when mu_hat = 0, and the asymptotic p-value is
        the half-chi2 tail 1 - Phi(sqrt(q0)) <= 0.5 (1e-12)."""
        doc = {"bins": [{"n": n, "b": b, "s": s} for n, b, s in rows]}
        r = ll.shape_significance(doc, 0, 1)
        q = r["q0_observed"]
        self.assertGreaterEqual(q, 0.0)
        if r["best_fit_mu"] <= 0.0:
            self.assertEqual(q, 0.0)
        self.assertAlmostEqual(r["asymptotic_p_value"], 0.5 * math.erfc(math.sqrt(q) / math.sqrt(2.0)), delta=1e-12)
        self.assertLessEqual(r["asymptotic_p_value"], 0.5 + 1e-12)

    @fast(15)
    @given(st.lists(st.tuples(st.integers(0, 30), st.floats(1.0, 30.0, allow_nan=False), st.floats(0.5, 5.0, allow_nan=False)),
                    min_size=1, max_size=4))
    def test_shape_limit_asymptotic_cls_not_below_signal_plus_background(self, rows):
        """shape-limit (asymptotic): CLs = CLs+b / CLb with CLb <= 1, so the CLs limit is at least the CLs+b limit of
        the same q-tilde (root tolerance 1e-6 relative)."""
        doc = {"bins": [{"n": n, "b": b, "s": s} for n, b, s in rows], "cl": 0.95}
        r = ll.shape_limit(doc, 0.95, 0, 1)
        cls, clsb = r["asymptotic_observed_cls_upper_limit"], r["asymptotic_observed_upper_limit"]
        self.assertGreaterEqual(cls, clsb - 1e-6 * max(1.0, clsb))

    @fast(6, shrink=False)
    @given(st.floats(5.0, 30.0, allow_nan=False), st.floats(0.5, 3.0, allow_nan=False), st.integers(0, 2 ** 31 - 1))
    def test_inner_contour_inside_outer_contour(self, b, s, seed):
        """contour: along each ray from the best fit the 68.27% point is not farther than the 95% point (q rises
        monotonically along a ray of a convex profile), within 1e-6 relative."""
        import random
        rng = random.Random(seed)
        bins = [{"n": int(b + s * a + rng.randint(-2, 2)), "b": b, "s1": s * a, "s2": s * (1.5 - a)}
                for a in (1.2, 0.3, 0.7)]
        r = ll.profile_contour({"bins": bins}, (0.6827, 0.95), 12)
        if r["status"] != "ok":
            return
        c = (r["best_fit"]["mu1"], r["best_fit"]["mu2"])
        inner, outer = r["contours"]["0.6827"]["points"], r["contours"]["0.95"]["points"]
        for p, q in zip(inner, outer):
            if p is None or q is None:
                continue
            dp, dq = math.dist(c, p), math.dist(c, q)
            self.assertLessEqual(dp, dq * (1 + 1e-6))


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_SCIPY
class CovarianceFitProperties(unittest.TestCase):
    @fast(30)
    @given(st.lists(st.tuples(st.floats(-10, 10, allow_nan=False), st.floats(0.05, 3.0, allow_nan=False)),
                    min_size=2, max_size=8))
    @example([(6.0, 0.0546875), (0.0, 1.0), (-6.5, 0.125)])
    @example([(10.0, 2.577380554867339), (10.0, 1.1862250433503676), (6.436707473839125, 0.05), (10.0, 0.05),
              (-10.0, 0.05), (-10.0, 0.05), (-10.0, 0.4293494436432674)])
    def test_constant_fit_with_a_diagonal_covariance_is_the_weighted_mean(self, rows):
        """covariance_fit fit, model constant: the GLS estimate with a diagonal covariance is sum(y/s^2)/sum(1/s^2),
        within 2e-4 of its standard error. The minimizer takes its gradient from differences of chi2, so rounding of
        chi2 limits it: points hundreds of errors apart give chi2 up to 3.2e5 here and a miss of about
        eps chi2 error / (2 step) = 4e-5 errors (largest seen in 39863 random inputs: 4.4e-5)."""
        import numpy as np
        import covariance_fit as cf
        y = np.array([v for v, _ in rows])
        s2 = np.array([e * e for _, e in rows])
        r = cf.fit(y, np.diag(s2), "constant")
        want = float(np.sum(y / s2) / np.sum(1 / s2))
        got = float(r["theta"][0])
        self.assertLessEqual(abs(got - want), 2e-4 * float(r["theta_errors"][0]))


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_NUMPY
class PdfReweightingProperties(unittest.TestCase):
    @fast(40)
    @given(st.lists(st.floats(10.0, 200.0, allow_nan=False), min_size=2, max_size=60), st.integers(1, 100),
           st.sampled_from(["nnpdf", "giele-keller"]))
    def test_weights_average_to_one_and_neff_is_bounded(self, chi2, n_data, form):
        """Weights are normalized to mean 1 (1e-12), non-negative, and the effective number of replicas (Shannon
        entropy form) lies in [1, N]; equal chi2 give N_eff = N."""
        import pdf_reweighting as pr
        w = pr.weights(chi2, n_data, form)
        self.assertAlmostEqual(float(w.mean()), 1.0, delta=1e-12)
        self.assertTrue(all(x >= 0 for x in w))
        ne = pr.neff(w)
        self.assertGreaterEqual(ne, 1.0 - 1e-9)
        self.assertLessEqual(ne, len(chi2) * (1 + 1e-12))
        self.assertAlmostEqual(pr.neff(pr.weights([chi2[0]] * len(chi2), n_data, form)), len(chi2), delta=1e-9)


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_NUMPY
class RatioCovProperties(unittest.TestCase):
    @fast(10, shrink=False)
    @given(st.lists(st.tuples(st.floats(20.0, 500.0, allow_nan=False), st.floats(20.0, 500.0, allow_nan=False)),
                    min_size=2, max_size=5), st.floats(0.01, 0.2, allow_nan=False))
    def test_systematic_correlation_is_symmetric_with_unit_diagonal(self, rows, frac):
        """ratio-cov: the systematic correlation between bins is symmetric (1e-12), bounded by 1 and has a unit
        diagonal (1e-9) when every bin has a non-zero systematic spread."""
        from core.stats import statistical_toys as stt
        doc = {"numerator": [a for a, _ in rows], "denominator": [b for _, b in rows],
               "systematics": [{"name": "s", "sigma_num": frac, "sigma_den": 0.0, "num_den_rho": 0.0,
                                "bin_correlation": {"kind": "none"}}]}
        try:
            r = stt.ratio_cov(doc, 200, 1)
        except stt.ToyError:
            return
        c = r["systematic_correlation_between_bins"]
        for i, row in enumerate(c):
            if row[i] is None:
                continue
            self.assertAlmostEqual(row[i], 1.0, delta=1e-9)
            for j, v in enumerate(row):
                self.assertAlmostEqual(v, c[j][i], delta=1e-12)
                self.assertLessEqual(abs(v), 1.0 + 1e-12)


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_NUMPY
class BayesDiagnoseProperties(unittest.TestCase):
    @fast(10, shrink=False)
    @given(st.integers(0, 2 ** 31 - 1), st.floats(-5, 5, allow_nan=False), st.floats(0.1, 10.0, allow_nan=False))
    def test_independent_identical_chains_converge(self, seed, loc, scale):
        """diagnose: four chains of 2000 independent draws of one normal distribution converge (R-hat < 1.01 and bulk
        and tail ESS above 100 per chain: at N = 8000 independent draws the R-hat excess is O(1/sqrt(N)), far below
        0.01)."""
        import numpy as np
        import bayes_diagnostics as bd
        draws = np.random.default_rng(seed).normal(loc, scale, size=(4, 2000))
        r = bd.diagnose({"x": draws.tolist()}, [0.05, 0.5, 0.95], 1.01, 100)
        self.assertEqual(r["status"], "converged", r["parameters"]["x"])


@unittest.skipUnless(HAVE, SKIP)
class SimcalChainProperties(unittest.TestCase):
    @fast(40)
    @given(st.integers(2, 12), st.data())
    def test_dag_has_no_finding_and_a_back_edge_is_a_cycle(self, n, draws):
        """check: stage nodes with edges only from lower to higher index form a DAG with no finding; adding an edge
        from the last node of a path back to its first gives a graph.cycle finding."""
        from core.simcal import chain
        nodes = [{"id": f"s{i}", "kind": "stage", "kernel": "density", "stage": str(i)} for i in range(n)]
        edges = [{"from": f"s{i}", "to": f"s{i + 1}"} for i in range(n - 1)]
        extra = draws.draw(st.sets(st.tuples(st.integers(0, n - 1), st.integers(0, n - 1)).filter(lambda t: t[0] + 1 < t[1]),
                                  max_size=6))
        edges += [{"from": f"s{a}", "to": f"s{b}"} for a, b in sorted(extra)]
        self.assertEqual(chain.check_graph({"nodes": nodes, "edges": edges}), [])
        cyc = chain.check_graph({"nodes": nodes, "edges": edges + [{"from": f"s{n - 1}", "to": "s0"}]})
        self.assertEqual([f["code"] for f in cyc], ["graph.cycle"])


@unittest.skipUnless(HAVE, SKIP)
class OnOffSignificanceProperties(unittest.TestCase):
    @fast(80)
    @given(st.integers(0, 500), st.integers(0, 500), st.floats(0.01, 10.0, allow_nan=False))
    def test_sign_follows_the_excess(self, n_on, n_off, alpha):
        """The signed significance has the sign of the excess n_on - alpha n_off (0 when it vanishes)."""
        import li_ma_significance as lm
        z = lm.li_ma_significance(n_on, n_off, alpha)["significance"]
        excess = n_on - alpha * n_off
        if abs(excess) < 1e-9:
            self.assertAlmostEqual(z, 0.0, places=6)
        elif excess > 0:
            self.assertGreaterEqual(z, 0.0)
        else:
            self.assertLessEqual(z, 0.0)


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_NUMPY
class LookElsewhereProperties(unittest.TestCase):
    @fast(8, shrink=False)
    @given(st.integers(0, 2 ** 31 - 1), st.floats(20.0, 200.0, allow_nan=False))
    def test_global_p_not_below_local_p(self, seed, level):
        """brute and gross-vitells: the reported global p-value of the maximum over a scan is never below its local
        p-value (brute: a toy estimate below it is Monte Carlo noise, set to the local p with a note; gross-vitells:
        p_loc + N exp(-(q - c0)/2) >= p_loc by construction)."""
        import numpy as np
        import look_elsewhere as le
        rng = np.random.default_rng(seed)
        x = np.linspace(0.5, 19.5, 20)
        b = level * np.exp(-x / 10.0)
        n = rng.poisson(b).astype(float)
        grid = np.linspace(2.0, 18.0, 9)
        t = np.exp(-0.5 * ((x[None, :] - grid[:, None]) / 1.0) ** 2)
        t /= t.sum(axis=1, keepdims=True)
        r = le.brute(b, n, grid, t, "m", 200, seed % 1000 + 1)
        g = r["global"]
        if g.get("global_p") is not None:
            self.assertGreaterEqual(g["global_p"], g["local_p"])
        else:
            self.assertGreaterEqual(g["global_p_upper_95"], 0.0)
        v = le.gross_vitells(b, n, grid, t, "m", 100, seed % 1000 + 1, 0.5)["global"]
        self.assertGreaterEqual(v["global_p"], v["local_p"] - 1e-15)


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_SCIPY
class GofProperties(unittest.TestCase):
    @fast(10, shrink=False)
    @given(st.lists(st.tuples(st.integers(0, 60), st.floats(1.0, 30.0, allow_nan=False)), min_size=3, max_size=8),
           st.integers(1, 1000))
    def test_deviance_non_negative_and_p_a_probability(self, rows, seed):
        """gof: the saturated Poisson deviance is >= 0 (to 1e-9) and the toy p-value (or its bound) lies in [0, 1]."""
        import sensitivity_and_gof as sg
        doc = {"observed": [n for n, _ in rows], "templates": {"bkg": [b for _, b in rows],
                                                              "flat": [1.0] * len(rows)}}
        res, code = sg.gof(doc, 100, seed)
        if code != 0:
            return
        self.assertGreaterEqual(res["observed"], -1e-9)
        p = res["p_value"] if res["p_value"] is not None else res["p_upper_95"]
        self.assertTrue(0.0 <= p <= 1.0)


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_SCIPY
class SplitConsistencyProperties(unittest.TestCase):
    @fast(30)
    @given(st.integers(1, 4), st.data())
    def test_two_splits_overall_equals_pairwise(self, n, draws):
        """gaussian: with two splits the overall GLS chi2 and the single pairwise chi2 are the same quadratic form
        (relative 1e-8)."""
        import split_consistency as sc
        vals = [[draws.draw(st.floats(-5, 5, allow_nan=False)) for _ in range(n)] for _ in range(2)]
        sig = [[draws.draw(st.floats(0.1, 2.0, allow_nan=False)) for _ in range(n)] for _ in range(2)]
        splits = [{"id": f"s{k}", "values": vals[k],
                   "covariance": [[sig[k][i] ** 2 if i == j else 0.0 for j in range(n)] for i in range(n)]}
                  for k in range(2)]
        r = sc.analyse(splits, [])
        a, b = r["overall"]["chi2"], r["pairs"][0]["chi2"]
        self.assertLessEqual(abs(a - b), 1e-8 * max(1.0, abs(a)))


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_NUMPY
class CombineMeasurementsProperties(unittest.TestCase):
    @fast(40)
    @given(st.floats(-10, 10, allow_nan=False), st.floats(-10, 10, allow_nan=False), st.floats(0.1, 3.0, allow_nan=False),
           st.floats(0.1, 3.0, allow_nan=False))
    def test_uncorrelated_measurements_combine_between_them(self, a, b, sa, sb):
        """Two uncorrelated measurements: the GLS combination lies between them and its variance is below the
        smaller input variance (1e-12 relative)."""
        import combine_measurements as cm
        from tests.core.test_fault_injection import _combine_doc
        doc = _combine_doc(0.0)
        doc["datasets"][0]["values"], doc["datasets"][1]["values"] = [a], [b]
        doc["joint_covariance"] = [[sa * sa, 0.0], [0.0, sb * sb]]
        doc["correlations"] = [{"between": ["alpha:A", "beta:B"], "independent": True,   # a zero cross block
                                "assumption": {"justification": "synthetic test assumption", "scope": "this test only"}}]
        r = cm.combine(doc)
        self.assertEqual(r["status"], "combined", r)
        x, var = r["values"][0], r["covariance"][0][0]
        tol = 1e-12 * max(1.0, abs(a), abs(b))
        self.assertGreaterEqual(x, min(a, b) - tol)
        self.assertLessEqual(x, max(a, b) + tol)
        self.assertLessEqual(var, min(sa, sb) ** 2 * (1 + 1e-12))


@unittest.skipUnless(HAVE, SKIP)
class UnfoldingProperties(unittest.TestCase):
    @fast(10, shrink=False)
    @given(st.floats(0.5, 0.9, allow_nan=False), st.floats(0.0, 0.95, allow_nan=False), st.integers(1, 1000))
    def test_unfold_scan_total_is_the_quadrature_sum(self, diag, frac, seed):
        """unfold-scan: per iteration count the RMS relative total is sqrt(bias^2 + spread^2) (1e-9 relative)."""
        from core.stats import statistical_toys as stt
        off = frac * (1.0 - diag) / 2.0   # every column sum stays <= 1 (probabilities)
        doc = {"response": [[diag, off, 0.0], [off, diag, off], [0.0, off, diag]], "truth": [800, 500, 200],
               "max_iterations": 5}
        r = stt.unfold_scan(doc, 30, seed)
        for row in r["scan"]:
            want = math.hypot(row["rms_relative_bias"], row["rms_relative_spread"])
            self.assertLessEqual(abs(row["rms_relative_total"] - want), 1e-9 * max(1.0, want))

    @fast(10, shrink=False)
    @given(st.floats(-0.6, 0.6, allow_nan=False), st.floats(1.5, 3.5, allow_nan=False))
    def test_full_rank_closure_is_exact(self, tilt, gamma):
        """closure: TSVD keeping every singular value is the exact inverse of a well-conditioned response, so the
        noise-free closure of any test truth has zero bias (RMS relative bias below 1e-9)."""
        from core.stats import unfolding_diagnostics as ud
        from tests.core.test_stats_unfolding_diagnostics import N, make_doc
        r = ud.closure(make_doc(gamma=gamma, test_tilt=tilt), "tsvd", N, 50, 1)
        self.assertLess(r["closure_rms_relative_bias"], 1e-9)


@unittest.skipUnless(HAVE, SKIP)
class ProjectionProperties(unittest.TestCase):
    @fast(60)
    @given(st.floats(0.01, 5.0, allow_nan=False), st.lists(st.tuples(
        st.sampled_from(["statistical-like", "floor", "mixed"]), st.floats(0.0, 2.0, allow_nan=False),
        st.floats(0.0, 2.0, allow_nan=False), st.booleans()), max_size=4),
        st.lists(st.floats(0.1, 100.0, allow_nan=False), min_size=2, max_size=6))
    def test_total_does_not_grow_with_exposure(self, stat, systs, ks):
        """projection: every scaling class is non-increasing in k, so the total is (1e-12 relative)."""
        import project_uncertainty as pu
        doc = {"quantity": "x", "stat": stat, "systematics": [
            dict({"name": f"s{i}", "scaling": c, "control_grows_with_exposure": g},
                 **({"a": a, "b": b} if c == "mixed" else {"sigma": a})) for i, (c, a, b, g) in enumerate(systs)]}
        model = pu.parse(doc)
        totals = [pu.project(model, k)["total"] for k in sorted(ks)]
        for lo, hi in zip(totals[1:], totals):
            self.assertLessEqual(lo, hi * (1 + 1e-12))


@unittest.skipUnless(HAVE, SKIP)
@NEEDS_SCIPY
class TailExtrapolationProperties(unittest.TestCase):
    @fast(5, shrink=False)
    @given(st.floats(5000.0, 50000.0, allow_nan=False), st.floats(0.02, 0.08, allow_nan=False))
    def test_envelope_holds_the_nominal_prediction(self, norm, lam):
        """extrapolate: the envelope [low, high] holds the nominal model's signal-region prediction, which is >= 0."""
        import tail_extrapolation as tx
        from tests.skills.hep_statistics.test_tail_extrapolation import EDGES, doc
        counts = [round(norm * (math.exp(-lam * (a - 100)) - math.exp(-lam * (b - 100))))
                  for a, b in zip(EDGES[:-1], EDGES[1:])]
        out = tx.analyse(doc(counts))
        out.pop("_applicability", None)
        self.assertFalse(out["failed"])   # Asimov counts of the nominal model: its fit and validation pass
        pred = out["models"][out["nominal"]]
        p = pred["signal_region"]["prediction"]
        self.assertGreaterEqual(p, 0.0)
        env = out["envelope"]
        self.assertLessEqual(env["low"], p * (1 + 1e-12) + 1e-12)
        self.assertGreaterEqual(env["high"], p * (1 - 1e-12) - 1e-12)


@unittest.skipUnless(HAVE, SKIP)
class EfficiencyProperties(unittest.TestCase):
    @fast(150)
    @given(st.integers(1, 2000), st.data(), st.sampled_from(["wilson", "jeffreys", "clopper-pearson"]),
           st.sampled_from([0.6827, 0.9, 0.95]))
    def test_interval_holds_the_estimate_inside_the_unit_interval(self, n, draws, method, cl):
        """interval: 0 <= lower <= k/n <= upper <= 1 (1e-12)."""
        import efficiency as ef
        k = draws.draw(st.integers(0, n))
        lo, hi = ef.interval(k, n, cl, method)["interval"]
        self.assertTrue(-1e-12 <= lo <= k / n + 1e-12 and k / n - 1e-12 <= hi <= 1 + 1e-12, (k, n, lo, hi))


@unittest.skipUnless(HAVE, SKIP)
class ResultArtifactProperties(unittest.TestCase):
    @fast(40)
    @given(st.sampled_from(["ok", "failed", "incomplete", "refused", "not-converged", "converged"]),
           st.sampled_from(["frequentist", "bayesian"]))
    def test_effective_status_keeps_a_non_ok_cli_status(self, status, paradigm):
        """effective_status: a CLI status that is not ok (for a Bayesian result: not ok or converged) is never turned
        into ok, and an ok status stays ok."""
        import argparse
        import result_artifact as ra
        got = ra.effective_status({"status": status}, argparse.Namespace(paradigm=paradigm, assume_status=None))
        ok_in = status in (("ok", "converged") if paradigm == "bayesian" else ("ok",))
        self.assertEqual(got == "ok", ok_in, (status, paradigm, got))


C90_EDGES = [1.0, 1.6, 2.5, 4.0, 6.0, 9.0, 14.0, 21.0]


def c90_table():
    """A synthetic per-rotation ratio record (7 bins, 4 below 6 GeV) on 80 Bartels rotations, with its C90 truth."""
    import modulation_series_fit as tool
    periods = [{"bartels_rotation": r, "period": f"BR{r}", "data": {"edges": C90_EDGES, "values": [0.2] * 7,
                                                                   "uncertainties": [{"values": [0.004] * 7}]}}
               for r in range(2440, 2520)]
    table = tool.RatioData({"extension": {"periods": periods, "dataset_id": "synthetic",
                                          "observable": {"variables": [{"name": "energy", "unit": "GeV"}]}}})
    truth = tool.c90_truth(table, {"transition_days": 830, "tau_days": 580, "rho": -0.33, "c_at_1gev": 1.0,
                                   "e_zero_gev": 20.0, "r0_rotations": 20})
    d = copy.copy(table)
    d.y = truth["mean"]
    d.sigma = 0.02 * truth["mean"]
    return d, truth


@NEEDS_SCIPY
class C90FitProperties(unittest.TestCase):
    def test_noise_free_series_returns_its_truth(self):
        """c90-fit: a series equal to its C90 model is fitted with chi2 ~ 0 and the truth returned (transition time
        within 1e-3 days, tau within 1e-3 days, rho within 1e-6); a deterministic property of the estimator (one
        example: each fit takes seconds)."""
        import modulation_series_fit as tool
        d, truth = c90_table()
        f = tool.c90_fit(d, truth["mean"], {"transition_days": 600.0, "t_half_days": 0.0})
        self.assertTrue(f["converged"], f.get("reason"))
        # the maximum-likelihood estimate returns the truth; the reported Delta t is it minus its first-order bias
        # (FUP4-BENCH, sci-fix C90-FIT-DT-FIRST-ORDER-BIAS), which is not zero on a noise-free series
        s1 = f["stage1"]
        self.assertAlmostEqual(s1["transition_days_mle"], 830.0, delta=1e-3)
        self.assertAlmostEqual(s1["transition_days"], s1["transition_days_mle"] - s1["transition_days_first_order_bias"],
                               delta=1e-9)
        self.assertAlmostEqual(f["stage2"]["tau_days"], 580.0, delta=1e-3)
        self.assertAlmostEqual(f["stage2"]["rho"], -0.33, delta=1e-6)
        self.assertLess(f["chi2_total"], 1e-8)


if __name__ == "__main__":
    unittest.main()
