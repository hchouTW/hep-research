"""core/stats/intervals.py (hep-statistics INF-1): general intervals and tests on model-spec/1 models.

Oracles: the exact single-count Neyman construction against Feldman and Cousins (1998) Table IV entries, the classical
Poisson upper limit and the Garwood central interval; Wald and profile intervals against closed forms of a one-bin
Poisson model; asymptotic CLs against likelihood_limits (profile-cls with no nuisance, toys off) and against the CCGV
closed form; the LRT reference distributions (chi2(1) interior, half chi2(1) on the bound). Negative cases: missing
toy settings, user orderings outside the exact path, out-of-range input. Ledger: boundary route, flip-flopping with and
without a decision record, Davies routing to lrt-toys. Metamorphic: scaling the signal yields by k scales every POI
end by 1/k; common random numbers across the toy CLs grid. The Combine counting-datacard reader is checked against
its hand-written binned-poisson twin, and the pyhf-workspace toy generator against a stand-in model (NumPy only).
The Feldman-Cousins tables in full (step 0.001, within 0.01) are the slow tier: tests/core/test_intervals_tables.py.
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "adapters" / "pyhf-combine" / "assets"))

from core.stats import extension_points as xp  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
import datacard_card as dc  # noqa: E402

SCRIPT = ROOT / "core" / "stats" / "intervals.py"
NLL = {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
       "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}


def count_card(n, b, s=1.0, ensemble="plug-in"):
    return {"schema": "model-spec/1", "poi": "mu", "ensemble": ensemble,
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [s], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b], "modifiers": []}],
            "constraints": [], "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0}], "nll": NLL}


def nuisance_card(n, s, b, width, lower=0.0, form="gaussian", ensemble="conditional-fluctuated-aux"):
    poi = {"name": "mu", "role": "poi", "init": 1.0}
    if lower is not None:
        poi["lower"] = lower
    mod = {"type": "constrained-normalization", "parameter": "bn"}
    return {"schema": "model-spec/1", "poi": "mu", "ensemble": ensemble,
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [s], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b], "modifiers": [mod]}],
            "constraints": [{"parameter": "bn", "form": form, "width": width}],
            "parameters": [poi, {"name": "bn", "role": "nuisance", "init": 0.0}], "nll": NLL}


class Cli:
    """Write documents to a temporary directory and run the CLI in-process (main) or as a subprocess."""

    def setUp(self):  # noqa: D401 - unittest hook
        self._workdir = tempfile.TemporaryDirectory()
        self.workdir = Path(self._workdir.name)

    def tearDown(self):
        self._workdir.cleanup()

    def file(self, doc, name="m.json"):
        p = self.workdir / name
        p.write_text(json.dumps(doc), encoding="utf-8")
        return str(p)

    def run_cli(self, *args):
        res = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, timeout=600)
        self.assertNotIn("Traceback", res.stderr, res.stderr[-800:])
        return res.returncode, json.loads(res.stdout)

    def ledger(self, out):
        return {i["name"]: i for i in out.get("assumption_ledger", [])}


def fc_ordering(b):
    return xp.select(xp.registry(), "ordering", "feldman-cousins", params={"background": b}, options={},
                     error=ValueError)


class ExactSingleCountTests(Cli, unittest.TestCase):
    def test_feldman_cousins_table_four_entries(self):
        # (n, b) -> [mu1, mu2] at 90% CL, Table IV; n = 0, b = 2 needs the monotone-in-b construction (plain: 1.08)
        for n, b, lo, hi in ((0, 2.0, 0.0, 1.26), (10, 1.0, 4.5, 15.5), (4, 3.0, 0.0, 5.60)):
            r = iv.exact_count_interval(fc_ordering(b), n, 1.0, b, 0.9, 0.001, True)
            self.assertAlmostEqual(r["lower"], lo, delta=0.01, msg=(n, b))
            self.assertAlmostEqual(r["upper"], hi, delta=0.01, msg=(n, b))
        plain = iv.exact_count_interval(fc_ordering(2.0), 0, 1.0, 2.0, 0.9, 0.001, False)
        self.assertAlmostEqual(plain["upper"], 1.08, delta=0.01)
        self.assertFalse(plain["monotone_in_b"])

    def test_agrees_with_poisson_diagnostics_plain_construction(self):
        from core.stats.poisson_diagnostics import fc_interval
        for n, b in ((3, 0.5), (7, 4.0), (1, 1.5)):
            ref = fc_interval(n, b, 0.9, monotone=False)
            r = iv.exact_count_interval(fc_ordering(b), n, 1.0, b, 0.9, 0.001, False)
            self.assertAlmostEqual(r["lower"], ref["lower"], delta=0.006, msg=(n, b))
            self.assertAlmostEqual(r["upper"], ref["upper"], delta=0.006, msg=(n, b))

    def test_cached_membership_equals_selection_acceptance(self):
        """The cached feldman-cousins membership test gives the region of Selection.acceptance exactly."""
        sel = fc_ordering(0.0)
        mem = iv._Membership(sel, 0.9)
        for s in (0.0, 0.7, 1.265, 2.5, 7.3):
            for b in (0.0, 2.0, 3.5):
                sel.params["background"] = b
                counts = sel.acceptance(s, 0.9)["counts"]
                for n in range(15):
                    self.assertEqual(mem.stats(n, s, b), (n in counts, min(counts)), msg=(s, b, n))

    def test_upper_and_central_orderings_cli(self):
        code, out = self.run_cli("neyman", "--model", self.file(count_card(0, 0.0)), "--cl", "0.9", "--ordering", "upper")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["interval"]["upper"], -math.log(0.1), delta=0.0015)
        code, out = self.run_cli("neyman", "--model", self.file(count_card(3, 0.0)), "--cl", "0.9", "--ordering",
                                 "central")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["interval"]["lower"], 0.818, delta=0.0015)   # Garwood 90% central, n = 3
        self.assertAlmostEqual(out["interval"]["upper"], 7.754, delta=0.0015)
        self.assertEqual(out["label"], "[General method]")
        self.assertIn("trace", out)

    def test_signal_scale_maps_poi(self):
        # a signal yield s0 per unit POI divides every end by s0 (metamorphic)
        a = iv.exact_count_interval(fc_ordering(1.0), 5, 1.0, 1.0, 0.9, 0.001, False)
        b = iv.exact_count_interval(fc_ordering(1.0), 5, 2.0, 1.0, 0.9, 0.0005, False)
        self.assertAlmostEqual(b["upper"], a["upper"] / 2.0, delta=0.001)
        self.assertAlmostEqual(b["lower"], a["lower"] / 2.0, delta=0.001)

    def test_range_condition_rejects_large_means(self):
        code, out = self.run_cli("neyman", "--model", self.file(count_card(400, 300.0)))
        self.assertEqual(code, 2, out)
        self.assertIn("exact-enumeration-range", out["error"])


class AsymptoticIntervalTests(Cli, unittest.TestCase):
    def test_wald_sigma_closed_form(self):
        # one bin, no nuisance: sigma(mu) = sqrt(n) / s at mu-hat = (n - b) / s
        prob = iv.Problem(ms.from_document(count_card(100, 50.0, s=50.0)))
        glob = prob.fit()
        w = iv.wald_interval(prob, glob, 0.6827, "unified")
        self.assertAlmostEqual(glob.x[0], 1.0, places=6)
        self.assertAlmostEqual(w["sigma"], 0.2, delta=2e-4)

    def test_wald_with_nuisance_adds_in_quadrature(self):
        code, out = self.run_cli("wald", "--model", self.file(nuisance_card(60, 20.0, 40.0, 0.1)))
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["sigma"], math.sqrt(60.0 / 400.0 + 0.04), delta=2e-3)

    def test_profile_ends_solve_the_likelihood_ratio(self):
        n, b, s = 30, 10.0, 10.0
        prob = iv.Problem(ms.from_document(count_card(n, b, s=s)))
        glob = prob.fit()
        r = iv.profile_interval(prob, glob, 0.6827, "unified", 0.3)

        def rise(mu):
            nu = b + s * mu
            return (nu - n * math.log(nu)) - (n - n * math.log(n))
        z = iv.z_level(0.6827, "unified")
        for end in ("lower", "upper"):
            self.assertAlmostEqual(rise(r[end]), 0.5 * z * z, delta=1e-5)

    def test_nuisance_widens_profile_interval(self):
        prob0 = iv.Problem(ms.from_document(count_card(60, 40.0, s=20.0)))
        prob1 = iv.Problem(ms.from_document(nuisance_card(60, 20.0, 40.0, 0.1)))
        r0 = iv.profile_interval(prob0, prob0.fit(), 0.6827, "unified", 0.3)
        r1 = iv.profile_interval(prob1, prob1.fit(), 0.6827, "unified", 0.3)
        self.assertGreater(r1["upper"] - r1["lower"], r0["upper"] - r0["lower"])

    def test_boundary_routes_profile_to_neyman(self):
        # mu-hat < 0 sits on the bound mu >= 0: without toys the route is not run (incomplete, exit 3)
        code, out = self.run_cli("profile", "--model", self.file(nuisance_card(2, 5.0, 3.0, 0.1)))
        self.assertEqual(code, 3, out)
        self.assertEqual(out["route"]["to"], "neyman")
        self.assertFalse(out["route"]["run"])
        led = self.ledger(out)
        self.assertEqual(led["regular-mle"]["action"], "method-switched")
        self.assertEqual(led["boundary-minimum"]["result"], "pass")
        # a single count with known background runs the route exactly
        code, out = self.run_cli("profile", "--model", self.file(count_card(1, 3.0)))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["method_switched_from"], "profile")
        self.assertTrue(out["route"]["run"])
        self.assertEqual(out["interval"]["lower"], 0.0)

    def test_bounded_fit_reports_the_boundary(self):
        prob = iv.Problem(ms.from_document(count_card(1, 3.0)))
        glob = prob.fit()
        self.assertTrue(glob.ok)
        self.assertEqual(glob.at_bound, {0: "lower"})
        self.assertTrue(glob.boundary["ok"] if isinstance(glob.boundary, dict) and "ok" in glob.boundary else True)

    def test_one_sided_flip_flopping_ledger(self):
        m = self.file(nuisance_card(60, 20.0, 40.0, 0.1))
        code, out = self.run_cli("profile", "--model", m, "--sides", "upper")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.ledger(out)["flip-flopping"]["result"], "not-checked")
        self.assertIsNone(out["interval"]["lower"])
        rec = self.file({"decision_records": [{"ref": "decisions/sided.json", "sha256": "a" * 64}]}, "a.json")
        code, out = self.run_cli("profile", "--model", m, "--sides", "upper", "--applicability", rec)
        self.assertEqual(self.ledger(out)["flip-flopping"]["result"], "pass")
        code, out = self.run_cli("profile", "--model", m)
        self.assertNotIn("flip-flopping", self.ledger(out))


class ClsTests(Cli, unittest.TestCase):
    def test_asymptotic_cls_matches_closed_form(self):
        # no nuisance: the q-tilde CLs limit solves CLs = 0.05 with the Asimov sigma (CCGV eqs. (65)-(66))
        n, b, s = 40, 40.0, 10.0
        code, out = self.run_cli("cls", "--model", self.file(count_card(n, b, s=s)))
        self.assertEqual(code, 0, out)
        prob = iv.Problem(ms.from_document(count_card(n, b, s=s)))
        sel = xp.select(xp.registry(), "test-statistic", "q-tilde-mu", options={}, error=ValueError)
        glob = prob.fit()
        asimov = iv.asimov_dataset(prob.model, [0.0])
        ga = prob.fit(asimov)
        mu = out["upper_limit"]
        q = sel.statistic(mu, prob.fit_record(None, glob))
        qa = sel.statistic(mu, prob.fit_record(asimov, ga))
        clsb = iv._clsb_asymptotic(q, qa)
        clb = 1.0 - iv._ND.cdf(math.sqrt(qa) - math.sqrt(q)) if q <= qa else 1.0 - iv._ND.cdf((q - qa) / (2 * math.sqrt(qa)))
        self.assertAlmostEqual(clsb / clb, 0.05, delta=2e-4)
        self.assertLess(out["expected"]["-1sigma"], out["expected"]["median"])
        self.assertLess(out["expected"]["median"], out["expected"]["+1sigma"])

    def test_asymptotic_cls_matches_shape_limit(self):
        # core-side verification: likelihood_limits.shape_limit on the same three-bin model without nuisances (its
        # Asimov data set, the nominal background, is then the background-only fit's)
        from core.stats import likelihood_limits as ll
        bins = [{"n": 14, "b": 12.0, "s": 1.0}, {"n": 22, "b": 20.5, "s": 2.5}, {"n": 35, "b": 36.0, "s": 4.0}]
        ref = ll.shape_limit({"bins": bins}, 0.95, 0, 1)
        card = {"schema": "model-spec/1", "poi": "mu", "ensemble": "plug-in",
                "channels": [{"name": f"c{k}", "role": "signal-region", "observed": [x["n"]]} for k, x in enumerate(bins)],
                "samples": [d for k, x in enumerate(bins) for d in (
                    {"name": f"s{k}", "channel": f"c{k}", "yields": [x["s"]], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                    {"name": f"b{k}", "channel": f"c{k}", "yields": [x["b"]], "modifiers": []})],
                "constraints": [], "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0}], "nll": NLL}
        code, out = self.run_cli("cls", "--model", self.file(card))
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["upper_limit"], ref["asymptotic_observed_cls_upper_limit"], delta=1e-4)
        for band in ("-1sigma", "median", "+1sigma"):
            self.assertAlmostEqual(out["expected"][band], ref["asymptotic_expected_limits"]["cls"][band], delta=1e-4)

    def test_low_counts_need_toys(self):
        code, out = self.run_cli("cls", "--model", self.file(nuisance_card(2, 5.0, 3.0, 0.1)))
        self.assertEqual(code, 3, out)
        self.assertEqual(out["incomplete_reasons"], ["calibration-not-done"])
        self.assertEqual(self.ledger(out)["asymptotic-counts"]["action"], "method-switched")

    def test_toy_cls_is_reproducible_and_uses_common_seeds(self):
        prob = iv.Problem(ms.from_document(nuisance_card(2, 5.0, 3.0, 0.1)))
        sel = xp.select(xp.registry(), "test-statistic", "q-tilde-mu", options={}, error=ValueError)
        a = iv.cls_scan(prob, sel, 0.95, [0.0, 0.5, 1.0], 60, 11, "conditional-fluctuated-aux")
        b = iv.cls_scan(iv.Problem(ms.from_document(nuisance_card(2, 5.0, 3.0, 0.1))), sel, 0.95, [0.5, 1.5],
                        60, 11, "conditional-fluctuated-aux")
        self.assertEqual(a["rows"][1], b["rows"][0])          # the same toys at mu = 0.5 on either grid
        self.assertEqual(a["b_only_seed"], 12)
        self.assertEqual(a["failed_toys"], 0)

    def test_toys_need_seed_and_ensemble(self):
        m = self.file(nuisance_card(2, 5.0, 3.0, 0.1))
        code, out = self.run_cli("cls", "--model", m, "--toys", "10", "--poi-range", "0", "1")
        self.assertEqual(code, 2, out)
        self.assertIn("--ensemble", out["error"])
        code, out = self.run_cli("cls", "--model", m, "--toys", "10", "--seed", "1", "--ensemble", "plug-in",
                                 "--poi-range", "0", "1")
        self.assertEqual(code, 2, out)          # plug-in needs --theta-gen
        self.assertIn("--theta-gen", out["error"])

    def test_pcl_is_never_below_the_power_constraint(self):
        code, out = self.run_cli("pcl", "--model", self.file(count_card(30, 40.0, s=10.0)))
        self.assertEqual(code, 0, out)
        self.assertGreaterEqual(out["upper_limit"], out["power_constraint"] - 1e-12)
        self.assertTrue(out["constrained"])
        code, out = self.run_cli("pcl", "--model", self.file(count_card(30, 40.0, s=10.0)), "--power-threshold", "0.6")
        self.assertEqual(code, 2, out)


class LikelihoodRatioTests(Cli, unittest.TestCase):
    def test_reference_distributions(self):
        m = self.file(nuisance_card(60, 20.0, 40.0, 0.1))
        code, on_bound = self.run_cli("lrt", "--model", m, "--mu0", "0")
        self.assertEqual(code, 0, on_bound)
        self.assertEqual(on_bound["reference"], "half-chi2")
        self.assertAlmostEqual(on_bound["p_asymptotic"], 0.5 * math.erfc(math.sqrt(on_bound["q"] / 2.0)), places=12)
        code, inner = self.run_cli("lrt", "--model", m, "--mu0", "0.5")
        self.assertEqual(inner["reference"], "chi2-1")
        self.assertAlmostEqual(inner["p_asymptotic"], math.erfc(math.sqrt(inner["q"] / 2.0)), places=12)

    def test_davies_routes_to_toys(self):
        m = self.file(nuisance_card(60, 20.0, 40.0, 0.1))
        code, out = self.run_cli("lrt", "--model", m, "--mu0", "0", "--undefined-under-h0", "bn")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["route"]["to"], "lrt-toys")
        self.assertIsNone(out.get("p_asymptotic"))
        code, out = self.run_cli("lrt", "--model", m, "--mu0", "0", "--undefined-under-h0", "bn", "--toys", "40",
                                 "--seed", "5", "--ensemble", "conditional-fluctuated-aux")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["method_switched_from"], "lrt")
        self.assertEqual(out["p_toys"]["n"], 40)
        self.assertIsNone(out["p_asymptotic_for_comparison"])


class RejectionTests(Cli, unittest.TestCase):
    def test_bad_inputs_are_rejected(self):
        m = self.file(count_card(3, 1.0))
        for args, needle in ((["wald", "--model", m, "--cl", "1.5"], "--cl"),
                             (["wald", "--model", m, "--poi", "nope"], "poi-declared"),
                             (["neyman", "--model", self.file(nuisance_card(9, 5.0, 3.0, 0.1)), "--ordering", "mine"],
                              "user orderings"),
                             (["neyman", "--model", self.file(nuisance_card(9, 5.0, 3.0, 0.1))], "needs toys"),
                             (["lrt", "--model", m, "--mu0", "-1"], "bounds")):
            with self.subTest(args=args[:1] + args[3:]):
                code, out = self.run_cli(*args)
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")
                self.assertIn(needle, out["error"])

    def test_missing_model_file(self):
        code, out = self.run_cli("cls", "--model", str(self.workdir / "missing.json"))
        self.assertEqual(code, 2)
        self.assertIn("cannot read", out["error"])


def free_count_card(n, b, s=1.0):
    """count_card with an unbounded POI (no lower bound)."""
    doc = count_card(n, b, s=s)
    del doc["parameters"][0]["lower"]
    return doc


class ReviewFixTests(Cli, unittest.TestCase):
    """Step-8 review r1 of INF-1 (2026-12-09): B1-B3 and N1-N4, N10; each test fails at 8be53fdad."""

    def test_b1_one_sided_likelihood_ratio_uses_half_chi2_at_an_interior_mu0(self):
        # n = 100, b = 50, s = 1, POI unbounded, mu0 = 70 (interior): q = t = 3.5357; one-sided p = 1 - Phi(sqrt q)
        m = self.file(free_count_card(100, 50.0))
        code, out = self.run_cli("lrt", "--model", m, "--mu0", "70", "--sides", "upper")
        self.assertEqual(code, 0, out)
        self.assertFalse(out.get("mu0_on_bound", False))
        self.assertEqual(out["reference"], "half-chi2")
        self.assertAlmostEqual(out["q"], 3.5357, delta=1e-3)
        self.assertAlmostEqual(out["p_asymptotic"], 1.0 - iv._ND.cdf(math.sqrt(out["q"])), places=12)
        self.assertAlmostEqual(out["p_asymptotic"], 0.03003, delta=5e-5)
        self.assertAlmostEqual(out["z_asymptotic"], 1.880, delta=1e-3)
        # the two-sided t keeps chi2(1): twice the one-sided value
        code, two = self.run_cli("lrt", "--model", m, "--mu0", "70")
        self.assertEqual(two["reference"], "chi2-1")
        self.assertAlmostEqual(two["p_asymptotic"], 0.06006, delta=5e-5)
        # lrt-toys reports the same asymptotic reference for comparison
        code, toys = self.run_cli("lrt-toys", "--model", m, "--mu0", "70", "--sides", "upper", "--toys", "20",
                                  "--seed", "3", "--ensemble", "plug-in", "--theta-gen", "{}")
        self.assertEqual(toys["reference"], "half-chi2", toys)    # (status: the ensemble check of a model without
        # nuisances is outside this test)
        self.assertAlmostEqual(toys["p_asymptotic_for_comparison"], out["p_asymptotic"], places=12)

    def test_b2_expected_signal_plus_background_bands_below_the_median_match_the_band_data_sets(self):
        # b = 10000, s = 1, POI >= 0: sigma ~ 100. The -1 sigma band's expected CLs+b limit is the observed CLs+b
        # limit of the data set at mu-hat = -sigma (n = 9900); at -2 sigma (n = 9800) z + N < 0 gives 0
        args = ("--poi-range", "0", "2000")
        code, med = self.run_cli("pcl", "--model", self.file(count_card(10000, 10000.0)), *args)
        self.assertEqual(code, 0, med)
        _, m1 = self.run_cli("cls", "--model", self.file(count_card(9900, 10000.0)), *args)
        _, m2 = self.run_cli("cls", "--model", self.file(count_card(9800, 10000.0)), *args)
        self.assertAlmostEqual(med["detail"]["expected_clsb"]["median"], med["clsb_upper_limit"], delta=0.05)
        self.assertAlmostEqual(med["detail"]["expected_clsb"]["-1sigma"], m1["clsb_upper_limit"], delta=1.0)
        self.assertLess(abs(med["power_constraint"] - m1["clsb_upper_limit"]), 1.0)    # not 92.78
        self.assertEqual(med["detail"]["expected_clsb"]["-2sigma"], 0.0)
        self.assertLess(m2["clsb_upper_limit"], 0.05)          # the observed CLs+b limit is at the bound too
        # cls reports the same corrected bands
        _, c = self.run_cli("cls", "--model", self.file(count_card(10000, 10000.0)), *args)
        self.assertAlmostEqual(c["expected_clsb"]["-1sigma"], med["power_constraint"], delta=1e-6)

    def test_b3_empty_exact_acceptance_set_is_a_flagged_empty_interval(self):
        m = self.file(count_card(0, 3.0))
        for args in (("--ordering", "upper", "--cl", "0.9"), ("--ordering", "upper", "--cl", "0.95"),
                     ("--ordering", "central", "--cl", "0.9")):
            with self.subTest(args=args):
                code, out = self.run_cli("neyman", "--model", m, *args)
                self.assertEqual(code, 3, out)
                self.assertEqual((out["status"], out["incomplete_reasons"]), ("incomplete", ["empty-interval"]))
                self.assertTrue(out["empty"])
                self.assertEqual(out["interval"], {"lower": None, "upper": None})
                self.assertTrue(any(w.startswith("empty-interval") for w in out["warnings"]))
        # b = 0.5 still gives the classical upper limit
        code, out = self.run_cli("neyman", "--model", self.file(count_card(0, 0.5)), "--ordering", "upper",
                                 "--cl", "0.95")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["interval"]["upper"], 2.495, delta=2e-3)
        self.assertFalse(out.get("empty", False))

    def test_b3_one_sided_boundary_route_goes_to_feldman_cousins(self):
        code, out = self.run_cli("wald", "--model", self.file(count_card(0, 3.0)), "--sides", "upper", "--cl", "0.9")
        self.assertEqual(code, 0, out)
        self.assertTrue(out["route"]["run"])
        self.assertEqual(out["ordering"], "feldman-cousins")
        self.assertAlmostEqual(out["interval"]["upper"], 1.078, delta=2e-3)    # FC 1998 Table IV: 1.08

    def _main(self, argv):
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = iv.main(argv)
        return code, json.loads(buf.getvalue())

    def test_n2_data_fit_failure_inside_a_construction_is_failed(self):
        from unittest import mock
        m = self.file(count_card(30, 40.0, s=10.0))

        def boom(*a, **k):
            raise iv.FitFailed("fit-converged: the background-only fit on the data failed")
        with mock.patch.object(iv, "cls_asymptotic", boom):
            code, out = self._main(["cls", "--model", m])
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(self.ledger(out)["fit-converged"]["result"], "fail")
        # neyman on a toy model checks fit-converged on the data
        bad = iv.Fit([0.5, 0.0], math.nan, False, ["not_converged"])
        with mock.patch.object(iv.Problem, "fit", lambda self, *a, **k: bad):
            code, out = self._main(["neyman", "--model", self.file(nuisance_card(9, 5.0, 3.0, 0.1)), "--toys", "5",
                                    "--seed", "1", "--ensemble", "conditional-fluctuated-aux", "--poi-range", "0", "2"])
        self.assertEqual(code, 1, out)
        self.assertEqual(self.ledger(out)["fit-converged"]["result"], "fail")

    def test_n3_invalid_boundary_stop_fails_boundary_minimum(self):
        from unittest import mock
        bad = iv.Fit([0.0, 0.0], 1.0, False, ["boundary_not_a_minimum"], {0: "lower"})
        with mock.patch.object(iv.Problem, "fit", lambda self, *a, **k: bad):
            code, out = self._main(["wald", "--model", self.file(nuisance_card(2, 5.0, 3.0, 0.1))])
        self.assertEqual(code, 1, out)
        self.assertEqual(self.ledger(out)["boundary-minimum"]["result"], "fail")

    def test_n1_toy_limit_beyond_the_grid_is_incomplete(self):
        code, out = self.run_cli("cls", "--model", self.file(nuisance_card(2, 5.0, 3.0, 0.1)), "--toys", "30",
                                 "--seed", "4", "--ensemble", "conditional-fluctuated-aux", "--poi-range", "0", "0.2",
                                 "--points", "3")
        self.assertEqual(code, 3, out)
        self.assertIn("limit-beyond-grid", out["incomplete_reasons"])
        self.assertIsNone(out["upper_limit"])
        self.assertIn("observed", out["detail"]["grid_flags"]["limit_beyond_grid"])

    def test_n1_unresolved_observed_cls_is_skipped_not_replaced(self):
        # n = 0 with b = 8: no b-only toy reaches q_obs (k_b = 0), so CLs = p_sb / CLb is unresolved there. The
        # observed curve carries None (skipped in the crossing), not the lower bound p_sb n_b of the old stand-in
        from unittest import mock
        prob = iv.Problem(ms.from_document(nuisance_card(0, 1.0, 8.0, 0.1)))
        sel = xp.select(xp.registry(), "test-statistic", "q-tilde-mu", options={}, error=ValueError)
        curves = []
        orig = iv._log_crossing
        with mock.patch.object(iv, "_log_crossing", lambda g, v, a: curves.append(list(v)) or orig(g, v, a)):
            res = iv.cls_scan(prob, sel, 0.95, [1.0, 2.0, 4.0], 30, 7, "conditional-fluctuated-aux")
        unresolved = [i for i, r in enumerate(res["rows"]) if r["cls"] is None]
        self.assertTrue(unresolved, res["rows"])
        self.assertTrue(all(curves[0][i] is None for i in unresolved), curves[0])
        self.assertEqual(res["grid_flags"]["observed_cls_unresolved_at"], [res["rows"][i]["mu"] for i in unresolved])
        self.assertEqual(iv._log_crossing([1.0, 2.0, 3.0], [0.5, None, 0.01], 0.05), 3.0)

    def test_n10_nuisance_on_its_bound_under_h0_routes_an_interior_likelihood_ratio_test(self):
        doc = nuisance_card(60, 20.0, 40.0, 0.1)
        doc["parameters"][1]["lower"] = 0.0          # the background scale cannot fall: at mu0 = 1.5 it sits on 0
        code, out = self.run_cli("lrt", "--model", self.file(doc), "--mu0", "1.5")
        led = self.ledger(out)
        self.assertIn("chernoff-single-boundary", led, out)
        self.assertEqual(led["chernoff-single-boundary"]["action"], "method-switched")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["route"]["to"], "lrt-toys")


class ReviewRoundTwoTests(Cli, unittest.TestCase):
    """Step-8 review r2 of INF-1 (2026-12-09): R2-2 to R2-4; each test fails at 094d6da98."""

    def test_r2_2_pcl_toy_threshold_accepts_the_printed_band_values(self):
        m = self.file(nuisance_card(2, 5.0, 3.0, 0.1))
        toys = ("--toys", "20", "--seed", "8", "--ensemble", "conditional-fluctuated-aux", "--poi-range", "0", "6",
                "--points", "4")
        code, out = self.run_cli("pcl", "--model", m, "--power-threshold", "0.02275", *toys)
        self.assertNotEqual(code, 2, out)
        self.assertEqual(out["power_threshold"], 0.02275)
        self.assertEqual(out["power_constraint"], out["detail"]["expected_clsb"]["-2sigma"])
        code, out = self.run_cli("pcl", "--model", m, "--power-threshold", "0.3", *toys)
        self.assertEqual(code, 2, out)
        for v in ("0.02275", "0.15866", "0.50000", "0.84134", "0.97725"):
            self.assertIn(v, out["error"])

    def test_r2_3_plug_in_toys_on_a_model_without_nuisances_pass_the_ensemble_check(self):
        m = self.file(free_count_card(100, 50.0))
        code, out = self.run_cli("lrt-toys", "--model", m, "--mu0", "70", "--sides", "upper", "--toys", "20",
                                 "--seed", "3", "--ensemble", "plug-in", "--theta-gen", "{}")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.ledger(out)["ensemble-consistency"]["result"], "pass")

    def test_r2_4_toy_construction_accepting_only_the_degenerate_bound_is_not_a_result(self):
        # n = 0, b = 3: the exact path's empty set; the toy grid accepts only the bound (R2-4), and since R3-1 the run
        # says "below the next grid value or empty" (incomplete), never a categorical [0, 0] or empty
        m = self.file(nuisance_card(0, 1.0, 3.0, 0.1))
        code, out = self.run_cli("neyman", "--model", m, "--ordering", "upper", "--cl", "0.9", "--toys", "300",
                                 "--seed", "2", "--ensemble", "conditional-fluctuated-aux", "--poi-range", "0", "3",
                                 "--points", "4")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["status"], "incomplete")
        self.assertIn("refine-grid", out["incomplete_reasons"])
        self.assertNotIn("empty", out)
        self.assertEqual(out["interval"], {"lower": None, "upper": None})
        self.assertTrue(out["construction"]["degenerate_bound_only"])
        self.assertEqual(out["construction"]["upper_end_below"], 1.0)
        self.assertTrue(any(w.startswith("refine-grid") for w in out["warnings"]))
        # a finer grid still rejects mu = 0.1: consistent with the exact path's empty set, still not claimed empty
        code, out = self.run_cli("neyman", "--model", m, "--ordering", "upper", "--cl", "0.9", "--toys", "300",
                                 "--seed", "2", "--ensemble", "conditional-fluctuated-aux", "--poi-range", "0", "1",
                                 "--points", "11")
        self.assertEqual(code, 3, out)
        self.assertAlmostEqual(out["construction"]["upper_end_below"], 0.1)
        exact = self.run_cli("neyman", "--model", self.file(count_card(0, 3.0), "c.json"), "--ordering", "upper",
                             "--cl", "0.9")[1]
        self.assertTrue(exact["empty"], exact)
        # a count that accepts more than the bound keeps its interval
        code, out = self.run_cli("neyman", "--model", self.file(nuisance_card(4, 1.0, 3.0, 0.1)), "--ordering",
                                 "upper", "--cl", "0.9", "--toys", "300", "--seed", "2", "--ensemble",
                                 "conditional-fluctuated-aux", "--poi-range", "0", "6", "--points", "4")
        self.assertEqual(code, 0, out)
        self.assertFalse(out.get("empty", False))
        self.assertEqual(out["interval"]["lower"], 0.0)


class ReviewRoundThreeTests(Cli, unittest.TestCase):
    """Step-8 r3 finding R3-1: a coarse grid must not turn a valid [0, x] interval into an empty set."""

    def check_coarse(self, n, b, exact_upper):
        exact = self.run_cli("neyman", "--model", self.file(count_card(n, b), "c.json"), "--ordering", "upper",
                             "--cl", "0.9")[1]
        self.assertAlmostEqual(exact["interval"]["upper"], exact_upper, places=3)
        code, out = self.run_cli("neyman", "--model", self.file(nuisance_card(n, 1.0, b, 0.1)), "--ordering", "upper",
                                 "--cl", "0.9", "--toys", "300", "--seed", "2", "--ensemble",
                                 "conditional-fluctuated-aux", "--poi-range", "0", "100")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["status"], "incomplete")
        self.assertIn("refine-grid", out["incomplete_reasons"])
        self.assertNotIn("empty", out)
        self.assertEqual(out["interval"], {"lower": None, "upper": None})
        self.assertTrue(out["construction"]["degenerate_bound_only"])
        below = out["construction"]["upper_end_below"]
        self.assertEqual(below, 2.5)
        self.assertGreater(below, exact_upper)  # the true upper end lies inside the stated gap

    def test_r3_1_n0_b05_coarse_grid_is_incomplete_not_empty(self):
        self.check_coarse(0, 0.5, 1.802)

    def test_r3_1_n1_b3_coarse_grid_is_incomplete_not_empty(self):
        self.check_coarse(1, 3.0, 0.889)


DATACARD = """imax 1
jmax 1
kmax 2
------------
bin sr
observation 20
------------
bin       sr     sr
process   sig    bkg
process   0      1
rate      5      20
------------
bkg_norm lnN  -   1.1
ctrl     gmN 40  -  0.5
"""


class DatacardTests(unittest.TestCase):
    def test_non_integer_process_id_is_refused(self):
        with self.assertRaises(dc.DatacardRefused):
            dc.read_datacard(DATACARD.replace("process   0      1", "process   0.5    1"), "plug-in")

    def test_translation_matches_the_handwritten_twin(self):
        card = dc.read_datacard(DATACARD, "conditional-fluctuated-aux")
        twin = {"schema": "model-spec/1", "poi": "r", "ensemble": "conditional-fluctuated-aux",
                "channels": [{"name": "sr", "role": "signal-region", "observed": [20]}],
                "samples": [{"name": "s", "channel": "sr", "yields": [5.0],
                             "modifiers": [{"type": "poi", "parameter": "r"}]},
                            {"name": "b", "channel": "sr", "yields": [20.0],
                             "modifiers": [{"type": "constrained-normalization", "parameter": "bkg_norm"},
                                           {"type": "constrained-normalization", "parameter": "ctrl"}]}],
                "constraints": [{"parameter": "bkg_norm", "form": "lognormal", "width": 0.1},
                                {"parameter": "ctrl", "form": "poisson", "width": 1.0 / math.sqrt(40.0)}],
                "parameters": [{"name": "r", "role": "poi", "init": 1.0, "lower": 0.0},
                               {"name": "bkg_norm", "role": "nuisance", "init": 0.0},
                               {"name": "ctrl", "role": "nuisance", "init": 1.0, "lower": 0.0}], "nll": NLL}
        a, b = ms.from_document(card), ms.from_document(twin)
        self.assertEqual(a.names, b.names)
        for th in ([1.0, 0.0, 1.0], [2.3, 0.7, 0.9], [0.1, -1.2, 1.3]):
            self.assertAlmostEqual(a.nll(th), b.nll(th), places=12)
        # the translated lognormal is kappa^theta and gmN keeps the control count: Poisson(40 | 40 f)
        self.assertAlmostEqual(ms._Card(card, a.parameters).expected([1.0, 1.0, 1.0])[0], 5.0 + 20.0 * 1.1, places=12)
        self.assertEqual(len(card["metadata"]["provenance"]["datacard_sha256"]), 64)

    def test_kappa_below_one_flips_theta(self):
        text = DATACARD.replace("1.1", "0.8").replace("kmax 2", "kmax 1").replace("ctrl     gmN 40  -  0.5\n", "")
        card = dc.read_datacard(text, "plug-in")
        self.assertAlmostEqual(card["constraints"][0]["width"], 0.25, places=12)
        self.assertEqual(card["metadata"]["provenance"]["theta_sign_flipped"], ["bkg_norm"])

    def test_refusals(self):
        cases = {
            "shapes": DATACARD.replace("------------\nbin sr", "shapes * * f.root $PROCESS\n------------\nbin sr", 1),
            "asymmetric": DATACARD.replace("1.1", "0.9/1.1"),
            "autoMCStats": DATACARD + "sr autoMCStats 10\n",
            "rateParam": DATACARD + "nb rateParam sr bkg 1\n",
            "shape systematic": DATACARD + "jes shape 1 1\n",
            "gmN 0": DATACARD.replace("gmN 40  -  0.5", "gmN 0  -  0.5"),
            "gmN rate": DATACARD.replace("gmN 40  -  0.5", "gmN 40  -  0.4"),
            "kappas differ": DATACARD.replace("bkg_norm lnN  -   1.1", "bkg_norm lnN  1.05  1.1"),
            "observation -1": DATACARD.replace("observation 20", "observation -1"),
            "no signal": DATACARD.replace("process   0      1", "process   1      2"),
            "kmax": DATACARD.replace("kmax 2", "kmax 3"),
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                with self.assertRaises(dc.DatacardRefused):
                    dc.read_datacard(text, "plug-in")
        with self.assertRaises(dc.DatacardRefused):
            dc.read_datacard(DATACARD, "none")


class _Set:
    def __init__(self, kind, widths):
        self.pdf_type = kind
        if kind == "normal":
            self.sigmas = widths
        else:
            self.factors = widths


class _Config:
    """Stand-in for pyhf's model.config: poi mu, normal-constrained alpha, poisson-constrained gamma (tau = 25)."""
    auxdata_order = ["alpha", "gamma"]
    _slices = {"mu": slice(0, 1), "alpha": slice(1, 2), "gamma": slice(2, 3)}
    _sets = {"alpha": _Set("normal", [1.0]), "gamma": _Set("poisson", [25.0])}

    def par_slice(self, name):
        return self._slices[name]

    def param_set(self, name):
        return self._sets[name]


class _Model:
    config = _Config()

    def expected_actualdata(self, t):
        mu, alpha, gamma = t
        return [5.0 * mu + 20.0 * (1.1 ** alpha) * gamma]


class PyhfGeneratorTests(unittest.TestCase):
    def setUp(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy is needed for the numpy-pcg64 stream")
        import model_card as mc
        self.np, self.mc = np, mc
        model = _Model()

        def nll(th, b):
            n, a_aux, g_aux = b["pyhf_data"]
            nu = model.expected_actualdata(th)[0]
            if nu <= 0 or th[2] <= 0:
                return math.inf
            return (nu - n * math.log(nu)) + 0.5 * (th[1] - a_aux) ** 2 + (25 * th[2] - g_aux * math.log(25 * th[2]))
        self.gen = mc.toy_generator(model, nll, [22.0, 0.0, 25.0], [(0, 10), (-5, 5), (1e-10, 10)],
                                    ["poi", "nuisance", "nuisance"])

    def toys(self, kind, k=30):
        g = self.gen(kind, [1.0, 0.0, 1.0], None)
        return [g(self.np.random.default_rng(i), i) for i in range(k)]

    def test_constraint_rows(self):
        self.assertEqual(self.mc.constraint_rows(_Model()), [(1, "normal", 1.0), (2, "poisson", 25.0)])

    def test_a_normal_constraint_without_sigmas_has_width_one(self):
        """pyhf 0.7.6 sets no sigmas attribute for unit-width constraints (normsys, histosys: paramsets.py)."""
        class Unit:
            pdf_type = "normal"

        class Config(_Config):
            _slices = {"mu": slice(0, 1), "alpha": slice(1, 3), "gamma": slice(3, 4)}
            _sets = {"alpha": Unit(), "gamma": _Set("poisson", [25.0])}

        class Model:
            config = Config()
        self.assertEqual(self.mc.constraint_rows(Model()),
                         [(1, "normal", 1.0), (2, "normal", 1.0), (3, "poisson", 25.0)])

    def test_kinds_have_their_signatures(self):
        from core.stats.applicability import ensemble_kinds
        for kind in ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior"):
            with self.subTest(kind=kind):
                ts = self.toys(kind)
                self.assertTrue(all(len(t.main["pyhf_data"]) == 3 for t in ts))
                self.assertTrue(all(t.main["pyhf_data"][1:] == list(t.aux) for t in ts))
                self.assertIn(kind, ensemble_kinds([list(t.aux) for t in ts], [list(t.theta_gen) for t in ts]))
        fixed = self.toys("conditional-fixed-aux")
        self.assertEqual({t.aux for t in fixed}, {(0.0, 25.0)})
        self.assertNotAlmostEqual(fixed[0].theta_gen[2], 1.0, places=3)   # conditional fit moved gamma (n = 22 > 25)

    def test_same_seed_same_toy(self):
        a = self.gen("conditional-fluctuated-aux", [1.0, 0.0, 1.0], None)(self.np.random.default_rng(7), 7)
        b = self.gen("conditional-fluctuated-aux", [1.0, 0.0, 1.0], None)(self.np.random.default_rng(7), 7)
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
