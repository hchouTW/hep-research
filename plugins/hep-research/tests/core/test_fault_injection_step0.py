"""Fault injection on the Step 0 default tools that tests/core/test_fault_injection.py does not reach (hep-statistics
T2; Part B §7.4): each case ends correct (agreeing with its oracle), failed, incomplete or rejected, or carries the
correct warning; never a wrong ok without a warning. tests/core/test_step0_robust.py lists the cases per tool.

Outcome classes (T2.md, development record): caught (the tool already handles the case; the test pins it), fixed in
T2 (an escape at T2's fork that T2 fixed: the test fails on the fork's code). Fixed in T2: the C90 fit of a series
without modulation (C = 0 leaves t_half and Delta t undetermined) crashed in stage 2 (joint stage 1) or returned
converged with standard errors of 1e16 days (per-bin stage 1); now not converged. profile-cls at an extreme deficit
(no background-only toy as extreme as the observation) returned ok with a limit near 0; now incomplete. Warned since T2 (new warn
conditions, the run status unchanged): few effective replicas without --min-neff, a near-singular difference
covariance of two splits, a closure test against the model truth itself, a low-count Wilks contour.

Oracles: the conditional binomial tail of Li & Ma's ON count summed in log space with math.lgamma; the
Clopper-Pearson ends at k = 0 and k = n in closed form (1 - (alpha/2)^(1/n), (alpha/2)^(1/n)); the classical upper
limit at n = 0 (-ln(1 - cl), independent of b); the Feldman-Cousins 90% table at n = 0, b = 0 (upper end 2.44,
Feldman and Cousins 1998, Table IV); the identity of a duplicated split (a singular joint covariance). All inputs
SYNTHETIC.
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

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import poisson_diagnostics as pd  # noqa: E402

HAVE_NUMPY = importlib.util.find_spec("numpy") is not None
HAVE_SCIPY = HAVE_NUMPY and importlib.util.find_spec("scipy") is not None
NEEDS_NUMPY = unittest.skipUnless(HAVE_NUMPY, "NumPy missing")
NEEDS_SCIPY = unittest.skipUnless(HAVE_SCIPY, "NumPy/SciPy missing")


def _log_binom_sf(k, n, p):
    """log P(X >= k), X ~ Binomial(n, p), summed in log space (independent of the tool's code)."""
    terms = [math.lgamma(n + 1) - math.lgamma(j + 1) - math.lgamma(n - j + 1) + j * math.log(p)
             + (n - j) * math.log1p(-p) for j in range(k, n + 1)]
    m = max(terms)
    return m + math.log(sum(math.exp(t - m) for t in terms))


class Boundary(unittest.TestCase):
    def test_cls_limit_at_zero_events_is_the_classical_bound(self):
        """cls-limit, n = 0: CLs(s) = exp(-s) for any known b, so the limit is -ln(1 - cl) (caught)."""
        for b in (0.0, 1.0, 7.5):
            r = pd.cls_limit(0, b, 0.95)
            self.assertAlmostEqual(r["observed_upper_limit"], -math.log(0.05), delta=1e-6)

    def test_fc_interval_at_zero_events_matches_the_published_table(self):
        """fc-interval, n = 0, b = 0, 90% CL: [0, 2.44] (Feldman and Cousins 1998, Table IV), within the 0.01 grid
        step (caught)."""
        r = pd.fc_interval(0, 0.0, 0.90, 0.01)
        self.assertEqual(r["lower"], 0.0)
        self.assertAlmostEqual(r["upper"], 2.44, delta=0.011)

    def test_profile_cls_at_an_extreme_deficit_is_not_a_limit_near_zero(self):
        """profile-cls, n = 0 against b = 10 with 400 toys: no background-only toy is as extreme, so CLb = 0 and CLs is
        0/0. Fixed in T2: the floor of CLb at 1/toys read CLs as 0 and returned ok with a limit near 0 (5e-5, where
        the known-background CLs limit is 3.0); now incomplete (cls-undetermined). At b = 2 the limit is near
        -ln(0.05) = 3.0 with 2000 toys and a bounded MC range."""
        import contextlib
        import io
        for b, sig, toys, want in ((10.0, 1.0, 400, ("incomplete", 3)), (2.0, 0.2, 2000, ("ok", 0))):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ll.main(["profile-cls", "--n", "0", "--b", str(b), "--sigma-b", str(sig), "--toys", str(toys),
                                "--seed", "1"])
            out = json.loads(buf.getvalue())
            self.assertEqual((out["status"], code), want, b)
            if code == 0:
                self.assertGreater(out["observed_upper_limit"], 2.0)
            else:
                self.assertEqual(out["incomplete_reasons"], ["cls-undetermined"])

    def test_profile_cls_deficit_band_is_never_a_wrong_ok(self):
        """profile-cls, n = 0, b in [4, 10], sigma_b 0.1 and 1, 400 toys, seeds 1-3 (review r1 B1): before the fix,
        b = 6-8 gave ok with limits of 0 to 0.8 and no warning, depending on the seed. Now every run is incomplete
        (cls-undetermined), or ok with a bounded MC range that holds the known-background CLs limit -ln 0.05 = 3.0
        (sigma_b only widens it)."""
        oracle = -math.log(0.05)
        for b in (4.0, 5.0, 6.0, 6.5, 7.0, 8.0, 10.0):
            for sig in (0.1, 1.0):
                for seed in (1, 2, 3):
                    r = ll.profile_cls(0, b, sig, 0.95, 400, 0, seed)
                    key = (b, sig, seed, r.get("status", "ok"), r["observed_upper_limit"], r["observed_limit_mc_range"])
                    if r.get("status") == "incomplete":
                        self.assertEqual(r["incomplete_reasons"], ["cls-undetermined"], key)
                        continue
                    lo, hi = r["observed_limit_mc_range"]
                    self.assertIsNotNone(hi, key)
                    self.assertTrue(lo <= r["observed_upper_limit"] <= hi, key)
                    self.assertTrue(lo <= oracle * 1.2 and hi >= oracle * 0.8, key)

    def test_efficiency_at_zero_and_all_passing(self):
        """efficiency interval, k = 0 and k = n: the Clopper-Pearson ends in closed form, and Wilson and Jeffreys
        hold the boundary estimate (caught)."""
        import efficiency as ef
        a = (1 - 0.6827) / 2
        for n in (1, 5, 40):
            lo, hi = ef.interval(0, n, 0.6827, "clopper-pearson")["interval"]
            self.assertEqual(lo, 0.0)
            self.assertAlmostEqual(hi, 1 - a ** (1 / n), delta=1e-9)
            lo, hi = ef.interval(n, n, 0.6827, "clopper-pearson")["interval"]
            self.assertAlmostEqual(lo, a ** (1 / n), delta=1e-9)
            self.assertEqual(hi, 1.0)
            for m in ("wilson", "jeffreys"):
                self.assertEqual(ef.interval(0, n, 0.6827, m)["interval"][0], 0.0)
                self.assertEqual(ef.interval(n, n, 0.6827, m)["interval"][1], 1.0)

    def test_projection_below_the_floor_is_not_reached(self):
        """projection: a target below a systematic floor is never reached at any k: reach k is None with the floor
        named, not a large finite k (caught)."""
        import project_uncertainty as pu
        m = pu.parse({"quantity": "x", "stat": 0.5, "systematics": [
            {"name": "f", "scaling": "floor", "sigma": 1.0, "control_grows_with_exposure": False}],
            "reach": {"target": "total", "value": 0.5, "k_max": 100}})
        r = pu.reach(m)
        self.assertIsNone(r["k"])
        self.assertIn("floor", r["note"])


class ExtremePValues(unittest.TestCase):
    def test_on_off_exact_conditional_tail_far_below_1e_15(self):
        """li-ma --exact-conditional at n_on = 70, n_off = 10, alpha = 0.5: the tail (about 1e-27) agrees with the
        log-space binomial oracle to 1e-9 relative and is never rounded to 0 (caught)."""
        import li_ma_significance as lm
        p = lm.exact_conditional_p(70, 10, 0.5)
        want = math.exp(_log_binom_sf(70, 80, 0.5 / 1.5))
        self.assertGreater(p, 0.0)
        self.assertLess(want, 1e-15)
        self.assertLessEqual(abs(p - want), 1e-9 * want)

    def test_profile_significance_without_toy_exceedances_is_not_ok(self):
        """profile-significance far in the tail with 200 toys: no toy reaches q0, so the asymptotic p-value cannot be
        calibrated; the run is incomplete (calibration-undecided), not ok (caught)."""
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ll.main(["profile-significance", "--n", "60", "--b", "5", "--sigma-b", "0.5", "--toys", "200",
                            "--seed", "1"])
        out = json.loads(buf.getvalue())
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIn("calibration-undecided", out["incomplete_reasons"])


class AsymptoticOutsideItsDomain(unittest.TestCase):
    def test_on_off_low_counts_warned(self):
        """li-ma at N_on = 3, N_off = 4: the Wilks reading of S is outside its domain: warned (caught, T2 ledger)."""
        import li_ma_significance as lm
        rows = lm.p_values(3, 4, 0.5)
        self.assertTrue(rows)
        from tests.core.test_applicability_step0 import run_on_off_cli
        code, out = run_on_off_cli(["--on", "3", "--off", "4", "--alpha", "0.5"])
        self.assertEqual(code, 0)
        self.assertTrue(any(w.startswith("asymptotic-counts:") for w in out["warnings"]))

    def test_shape_significance_low_counts_warned(self):
        """shape-significance, expected background 2 per bin, no toys: the half-chi2 p-value is warned (since T2)."""
        import contextlib
        import io
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text(json.dumps({"bins": [{"n": 5, "b": 2.0, "s": 1.0}, {"n": 2, "b": 2.0, "s": 2.0}]}))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = ll.main(["shape-significance", "--input", str(p), "--seed", "1"])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        self.assertTrue(any(w.startswith("asymptotic-counts:") for w in out["warnings"]))

    @NEEDS_NUMPY
    def test_gross_vitells_beyond_the_checked_levels_is_warned(self):
        """gross-vitells with an observed maximum above every toy maximum: the upcrossing formula is extrapolated and
        says so (caught)."""
        import numpy as np
        import look_elsewhere as le
        x = np.linspace(0.5, 19.5, 20)
        b = 30.0 * np.exp(-x / 10.0)
        n = np.round(b)
        n[9] += 30
        grid = np.linspace(2.0, 18.0, 9)
        t = np.exp(-0.5 * ((x[None, :] - grid[:, None]) / 1.0) ** 2)
        g = le.gross_vitells(b, n, grid, t / t.sum(axis=1, keepdims=True), "m", 50, 1, 0.5)["global"]
        self.assertTrue(any("extrapolated" in w for w in g["warnings"]), g["warnings"])


class DegenerateDirection(unittest.TestCase):
    @NEEDS_SCIPY
    def test_c90_series_without_modulation_is_not_converged(self):
        """c90-fit of a series with C = 0 in every bin (t_half and Delta t undetermined), joint and per-bin stage 1:
        not converged (fixed in T2: the joint form crashed in stage 2, the per-bin form returned converged)."""
        import modulation_series_fit as tool
        from tests.core.test_properties_step0 import c90_table
        d, _ = c90_table()
        flat = copy.copy(d)
        flat.y = d.y[:1].repeat(d.y.shape[0], axis=0)
        for form in ("joint", "per-bin"):
            f = tool.c90_fit(flat, flat.y, {"transition_days": 600.0, "t_half_days": 0.0}, stage1=form)
            self.assertFalse(f["converged"], form)
            self.assertTrue(f["reason"].startswith("stage-1"), f["reason"])

    def test_simcal_cycle_and_unconstrainable_parameter_fail(self):
        """simcal check with a back edge (a cycle) and p4 with a parameter no enabled reference reaches: failed
        (caught)."""
        from core.simcal import chain
        fx = json.loads((ROOT / "core" / "simcal" / "data" / "ecal.json").read_text())
        g = copy.deepcopy(fx["contract"]["stage_graph"])
        g["edges"].append({"from": g["edges"][-1]["to"], "to": g["edges"][0]["from"]})
        self.assertIn("graph.cycle", [f["code"] for f in chain.check_graph(g)])
        sub = json.loads((ROOT / "core" / "simcal" / "data" / "toy_detector_subgraph.json").read_text())
        sub["contract"]["references"] = [dict(r, enabled=r["id"] == "single_photoelectron")
                                         for r in sub["contract"]["references"]]
        r = chain.p4(sub["contract"])
        self.assertEqual(r["status"], "failed")
        self.assertTrue(r["unconstrainable"])

    @NEEDS_NUMPY
    def test_chains_in_different_modes_are_not_converged(self):
        """diagnose with one chain stuck 3 sigma away: R-hat flags it, not-converged (caught)."""
        import numpy as np
        import bayes_diagnostics as bd
        x = np.random.default_rng(2).normal(size=(4, 1000))
        x[2] += 3.0
        r = bd.diagnose({"x": x.tolist()}, [0.5], 1.01, 100)
        self.assertEqual(r["status"], "not-converged")
        self.assertGreater(r["parameters"]["x"]["rhat"], 1.01)


class FullyCorrelatedCopy(unittest.TestCase):
    @NEEDS_SCIPY
    def test_duplicated_split_is_rejected_and_near_copy_warned(self):
        """split_consistency: a split declared fully correlated with an identical twin makes the joint covariance
        singular: rejected (caught); a near copy (correlation 1 - 1e-10) passes with the difference-covariance
        conditioning above 1e10 recorded (warned since T2)."""
        import split_consistency as sc
        a = {"id": "a", "values": [1.0], "covariance": [[1.0]]}
        with self.assertRaises(sc.InputError):
            sc.analyse([a, dict(a, id="b")], [{"a": "a", "b": "b", "block": [[1.0]]}])
        r = sc.analyse([a, dict(a, id="b", values=[1.1])], [{"a": "a", "b": "b", "block": [[0.9999999999]]}])
        self.assertGreater(r["_applicability"]["condition_number"], 1e10)


class SmallEffectiveSample(unittest.TestCase):
    @NEEDS_NUMPY
    def test_one_dominant_replica(self):
        """pdf reweighting where one replica carries almost every weight: N_eff near 1, below the default 10:
        the effective-replicas condition fails (warned since T2; before, only with --min-neff)."""
        import pdf_reweighting as pr
        chi2 = [40.0] + [400.0] * 49
        w = pr.weights(chi2, 30, "giele-keller")
        self.assertLess(pr.neff(w), 1.5)


class HighToyFailureRate(unittest.TestCase):
    @NEEDS_NUMPY
    def test_ratio_with_near_zero_denominators_loses_toys_with_a_warning(self):
        """ratio-cov with denominators near 0: toys with a zero denominator are lost and counted, and the ledger warns
        (caught, R6b)."""
        import contextlib
        import io
        import tempfile
        from core.stats import statistical_toys as stt
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.json"
            p.write_text(json.dumps({"numerator": [100, 50], "denominator": [3, 200], "systematics": []}))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = stt.main(["ratio-cov", "--input", str(p), "--toys", "300", "--seed", "1"])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        self.assertGreater(out["toys_lost_zero_denominator"], 0)
        it = [i for i in out["assumption_ledger"] if i["name"] == "zero-denominator-fraction"][0]
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))


class ModelInfeasible(unittest.TestCase):
    @NEEDS_SCIPY
    def test_gof_with_data_where_no_template_reaches_is_rejected(self):
        """gof where a bin with data has every template zero: infeasible, exit 2, never a deviance (caught)."""
        import sensitivity_and_gof as sg
        res, code = sg.gof({"observed": [5, 4, 3, 6], "templates": {"b": [1.0, 0.0, 1.0, 1.0]}}, 100, 1)
        self.assertEqual(code, 2)
        self.assertNotIn("observed", res if isinstance(res, dict) else {})

    @NEEDS_SCIPY
    def test_tail_extrapolation_with_the_wrong_nominal_shape_is_failed(self):
        """tail extrapolation of a power-law tail with an exponential nominal: its validation fails, so the run fails
        (caught)."""
        import random
        import tail_extrapolation as tx
        from tests.skills.hep_statistics.test_tail_extrapolation import doc, pow_counts
        out = tx.analyse(doc(pow_counts(20000.0, 6.0, random.Random(5)), models=("exponential",)))
        self.assertTrue(out["failed"])
        self.assertFalse(out["models"]["exponential"]["validation"]["passed"])

    def test_unfold_scan_with_an_impossible_response_is_rejected(self):
        """unfold-scan with a response column summing above 1 (not probabilities) or a truth bin no reco bin sees
        (zero efficiency): rejected, exit 2, with the condition named (caught, R6b)."""
        import contextlib
        import io
        import tempfile
        from core.stats import statistical_toys as stt
        for resp, name in (([[0.7, 0.0], [0.6, 0.9]], "response-probabilities"),
                           ([[0.7, 0.0], [0.2, 0.0]], "truth-efficiency")):
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "u.json"
                p.write_text(json.dumps({"response": resp, "truth": [10, 10]}))
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = stt.main(["unfold-scan", "--input", str(p), "--toys", "10", "--seed", "1"])
            out = json.loads(buf.getvalue())
            self.assertEqual((code, out["status"]), (2, "rejected"), name)
            self.assertIn(name, json.dumps(out))

    def test_closure_against_the_model_truth_is_warned(self):
        """closure where test_truth equals the truth the response was built with: the closure is circular; the
        test-truth-differs condition fails (warned since T2)."""
        from core.stats import unfolding_diagnostics as ud
        from tests.core.test_stats_unfolding_diagnostics import make_doc
        r = ud.closure(make_doc(test_tilt=0.0), "tikhonov", 0.01, 50, 1)
        self.assertFalse(r["test_truth_differs_from_model"])


class GateHolds(unittest.TestCase):
    def test_failing_ledger_item_keeps_the_artifact_from_passing(self):
        """result_artifact with a CLI ledger holding a failed item (result fail, action none): the artifact carries
        it and the publication gate does not pass (caught, R6b)."""
        import contextlib
        import io
        import tempfile
        import result_artifact as ra
        from contracts.validate import publication_gate
        bad = {"name": "fit-converged", "source": "applicability:test", "result": "fail", "action": "none",
               "evidence": {}}
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "cli.json", Path(d) / "res.json"
            src.write_text(json.dumps({"status": "ok", "observed_upper_limit": 3.0, "assumption_ledger": [bad]}))
            with contextlib.redirect_stdout(io.StringIO()):
                code = ra.main(["--cli-output", str(src), "--poi", "mu", "--construction", "asymptotic",
                                "--test-statistic", "q_mu_tilde", "--label", "observed", "--artifact-id",
                                "synthetic-t2-gate", "--out", str(out)])
            self.assertEqual(code, 0)
            art = json.loads(out.read_text())
        self.assertIn(bad, art["extension"]["assumption_ledger"])
        self.assertNotEqual(publication_gate(art)["status"], "passed")


if __name__ == "__main__":
    unittest.main()
