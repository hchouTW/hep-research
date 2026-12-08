"""hep-statistics UNC-4: expected_bands.py (expected-limit bands, expected-significance bands, power curves and the
sensitivity definitions). Fast tier: oracles, negative benchmarks, label and ledger propagation, a property test and a
metamorphic test (spec Part B sections 6.5 UNC-4 and 7.1-7.3). The acceptance criterion itself (asymptotic against toy
bands by the R1 approximation rule) is test_expected_bands_acceptance.py, slow tier."""
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from core.stats import likelihood_limits as L  # noqa: E402
from core.stats import poisson_diagnostics as P  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"unc4_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


E = load_script("expected_bands")
SCRIPT = SCRIPTS / "expected_bands.py"
BANDS = ("-2sigma", "-1sigma", "median", "+1sigma", "+2sigma")
N0 = -math.log(0.05)


def cli(*args, applicability=None):
    extra = []
    with tempfile.TemporaryDirectory() as scratch_dir:
        if applicability is not None:
            p = Path(scratch_dir) / "app.json"
            p.write_text(json.dumps(applicability))
            extra = ["--applicability", str(p)]
        res = subprocess.run([sys.executable, str(SCRIPT), *args, *extra], capture_output=True, text=True, timeout=300)
    return res.returncode, json.loads(res.stdout)


def cli_file(op, doc, *args):
    with tempfile.TemporaryDirectory() as scratch_dir:
        p = Path(scratch_dir) / "model.json"
        p.write_text(json.dumps(doc))
        res = subprocess.run([sys.executable, str(SCRIPT), op, "--input", str(p), *args], capture_output=True,
                             text=True, timeout=300)
    return res.returncode, json.loads(res.stdout)


class Oracles(unittest.TestCase):
    def test_exact_band_equals_cls_limit_and_collapses_at_low_b(self):
        for b in (0.5, 3.0, 25.0):
            ref = P.cls_limit(0, b, 0.95)["expected_under_background_only"]
            ex = E.exact_band(b)
            for name in BANDS:
                self.assertAlmostEqual(ex["bands"][name], ref[name], delta=1e-6 * ref[name])
        ex = E.exact_band(0.5)
        self.assertEqual(ex["bands_at_n0_limit"], ["-2sigma", "-1sigma", "median"])  # P(n = 0 | 0.5) = 0.607 > 0.5
        self.assertAlmostEqual(ex["n0_limit"], 2.995732, places=5)
        self.assertEqual(E.exact_band(3.0)["bands_at_n0_limit"], ["-2sigma"])     # P(n = 0 | 3) = 0.0498
        self.assertEqual(E.exact_band(25.0)["bands_at_n0_limit"], [])

    def test_asymptotic_bands_are_the_multibin_asimov_bands(self):
        for b in (0.5, 25.0, 100.0):
            ref = L.multibin_limit({"bins": [{"n": int(round(b)), "b": b, "s": 1.0}],
                                    "background_uncertainty": {"kind": "none"}}, 0.95, 0, 0)
            got = E.asymptotic_bands(b=b)
            self.assertEqual(got["bands"], ref["asymptotic_expected_limits"]["cls"])
            self.assertEqual(got["band_definition"]["construction"], "asimov")

    def test_low_count_difference_and_collapse(self):
        """Spec UNC-4: at b = 0.5 the toy -2, -1 sigma and median CLs limits are all 2.996; the asymptotic -2 sigma
        band is about 62% below."""
        c = E.compare_bands(0.5, 0.95, 2000, 3)
        for name in ("-2sigma", "-1sigma", "median"):
            self.assertAlmostEqual(c["comparison"][name]["toys"], N0, places=9)
        self.assertEqual(c["bands_at_n0_limit"]["toys"], ["-2sigma", "-1sigma", "median"])
        self.assertEqual(c["bands_at_n0_limit"]["asymptotic"], [])
        rel = c["comparison"]["-2sigma"]["relative_difference_asymptotic_vs_toys"]
        self.assertAlmostEqual(rel, -0.616, delta=0.005)
        self.assertAlmostEqual(c["comparison"]["-1sigma"]["relative_difference_asymptotic_vs_toys"], -0.416, delta=0.005)

    def test_toy_band_equals_exact_on_wide_atoms(self):
        t = E.counting_toy_bands(3.0, 0.95, 20000, 11)
        ex = E.exact_band(3.0)
        self.assertEqual(t["bands"], ex["bands"])
        self.assertEqual(t["mc_sigma"]["median"], 0.0)

    def test_quantile_convention_and_spread(self):
        vals = sorted(float(i) for i in range(1000))
        q = E.quantile_band(vals)
        nd = NormalDist()
        for name, k in zip(BANDS, (-2, -1, 0, 1, 2)):
            self.assertEqual(q["bands"][name], math.ceil(nd.cdf(k) * 1000) - 1)   # smallest x with F_N(x) >= Phi(k)
        self.assertAlmostEqual(q["mc_sigma"]["median"], 16.0, delta=1.0)        # sqrt(1000 * 0.25) = 15.8 ranks

    def test_significance_bands_known_background(self):
        out = E.significance_bands(10.0, 20.0, 0.0, 4000, 5)
        sg = load_script("sensitivity_and_gof")
        self.assertAlmostEqual(out["z_asimov"], sg.z_asimov(10.0, 20.0), places=12)
        # exact median: the median count of Pois(30) is 30 (P(N <= 29) = 0.476, P(N <= 30) = 0.548)
        z30 = -NormalDist().inv_cdf(P.poisson_sf(30, 20.0))
        self.assertAlmostEqual(out["exact_bands"]["median"], z30, places=9)
        self.assertEqual(out["exact_bands"]["-2sigma"], 0.0)   # clipped: P(N >= n | b) >= 0.5 at the low quantile

    def test_significance_poisson_auxiliary_formula(self):
        out = E.significance_bands(5.0, 20.0, 2.0, 200, 1)
        sg = load_script("sensitivity_and_gof")
        self.assertAlmostEqual(out["z_asimov_poisson_auxiliary"], sg.z_asimov(5.0, 20.0, 2.0), places=12)
        self.assertAlmostEqual(out["z_asimov_poisson_auxiliary"], 0.9755, places=4)   # inference-recipes worked value

    def test_power_curve_exact(self):
        out = E.power_curve([2.0, 5.0, 10.0], 3.0, 3.0)
        nc = out["n_critical"]
        alpha = NormalDist().cdf(-3.0)
        self.assertLessEqual(P.poisson_sf(nc, 3.0), alpha)
        self.assertGreater(P.poisson_sf(nc - 1, 3.0), alpha)
        for row in out["curve"]:
            brute = 1.0 - sum(math.exp(-(row["s"] + 3.0)) * (row["s"] + 3.0) ** k / math.factorial(k) for k in range(nc))
            self.assertAlmostEqual(row["discovery_probability"], brute, places=12)

    def test_sensitivity_definitions(self):
        out = E.sensitivity(3.0, efficiency=0.5, z=5.0)
        ref = P.cls_limit(3, 3.0, 0.95)["expected_under_background_only"]["median"]
        self.assertAlmostEqual(out["median_expected_cls_limit"]["value"], ref, places=9)
        dp = out["discovery_potential"]
        self.assertAlmostEqual(P.poisson_sf(dp["n_critical"], dp["signal_exact"] + 3.0), 0.5, places=7)
        sg = load_script("sensitivity_and_gof")
        self.assertAlmostEqual(sg.z_asimov(dp["signal_asimov_median"], 3.0), 5.0, places=7)
        self.assertAlmostEqual(out["punzi_fom"]["value"], 0.5 / (2.5 + math.sqrt(3.0)), places=12)
        # hep-measurement analysis-design worked example: eps 0.5, a = 3, b = 100 -> 0.0435
        self.assertAlmostEqual(E.punzi_fom(0.5, 100.0, 3.0), 0.0435, places=4)

    def test_fc_average_upper_limit_at_vanishing_background(self):
        """With b -> 0 only n = 0 contributes: the FC 90% upper end 2.44 (Feldman and Cousins 1998, Table IV)."""
        fc = E._fc_average_upper_limit(1e-9, 0.90, 0.0)
        self.assertAlmostEqual(fc["value"], 2.44, delta=0.01)
        self.assertLess(fc["omitted_poisson_mass"], 1e-9)


class Negative(unittest.TestCase):
    def test_rejections(self):
        for args in (["asymptotic-limit-bands", "--b", "0"],
                     ["asymptotic-limit-bands", "--b", "0.5"],                       # routed, but no toys given
                     ["toy-limit-bands", "--b", "3", "--toys", "50", "--seed", "1"],  # too few toys
                     ["toy-limit-bands", "--b", "3", "--sigma-b", "1", "--toys", "50", "--seed", "1"],  # no --n
                     ["compare-bands", "--b", "3", "--sigma-b", "1", "--toys", "500", "--seed", "1"],
                     ["significance-bands", "--s", "-1", "--b", "3", "--toys", "500", "--seed", "1"],
                     ["power-curve", "--s-values", "1,x", "--b", "3"],
                     ["power-curve", "--s-values", "1,2", "--b", "3", "--sigma-b", "1"],  # toys missing
                     ["sensitivity", "--b", "3", "--power", "1"],
                     ["sensitivity", "--b", "3", "--efficiency", "1.5"],
                     ["asymptotic-limit-bands", "--input", "/nonexistent/x.json"]):
            code, out = cli(*args)
            self.assertEqual(code, 2, args)
            self.assertEqual(out["status"], "rejected", args)

    def test_confidence_level_and_toys_are_checked(self):
        # every subcommand that takes --cl checks it; significance-bands and power-curve take none; negative toys fail
        for args in (["asymptotic-limit-bands", "--b", "50", "--cl", "1.5"],
                     ["toy-limit-bands", "--b", "3", "--toys", "200", "--seed", "1", "--cl", "nan"],
                     ["compare-bands", "--b", "3", "--toys", "200", "--seed", "1", "--cl", "0"],
                     ["sensitivity", "--b", "3", "--cl", "1"],
                     ["power-curve", "--s-values", "1,2", "--b", "3", "--toys", "-5"],
                     ["asymptotic-limit-bands", "--b", "50", "--toys", "-1"]):
            code, out = cli(*args)
            self.assertEqual((code, out["status"]), (2, "rejected"), args)
        for op, extra in (("significance-bands", ["--s", "5", "--toys", "200", "--seed", "1"]),
                          ("power-curve", ["--s-values", "1,2"])):
            res = subprocess.run([sys.executable, str(SCRIPT), op, "--b", "3", *extra, "--cl", "0.9"],
                                 capture_output=True, text=True, timeout=300)
            self.assertEqual(res.returncode, 2, op)
            self.assertIn("--cl", res.stderr, op)

    def test_background_uncertainty_label_and_type(self):
        # a shape-limit document ignores background_uncertainty, so the label does not name it (review N9)
        shape = {"bins": [{"n": 60, "b": 60.0, "s": 1.0}], "nuisances": [],
                 "background_uncertainty": {"kind": "independent", "sigma": [5.0]}}
        self.assertEqual(E.doc_nuisances(shape), "none")
        multibin = {k: v for k, v in shape.items() if k != "nuisances"}
        self.assertEqual(E.doc_nuisances(multibin), "profiled (background uncertainty (independent))")
        # a background_uncertainty that is not an object is rejected, not a traceback (review N10)
        code, out = cli_file("asymptotic-limit-bands", {"bins": [{"n": 60, "b": 60.0, "s": 1.0}],
                                                        "background_uncertainty": [1.0]})
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_toy_input_must_be_a_shape_document(self):
        code, out = cli_file("toy-limit-bands", {"bins": [{"n": 3, "b": 3.0, "s": 1.0}],
                                                 "background_uncertainty": {"kind": "independent", "sigma": [1.0]}},
                             "--toys", "20", "--seed", "1")
        self.assertEqual(code, 2)
        self.assertIn("shape-limit", out["error"])

    def test_unknown_override_is_rejected(self):
        code, out = cli("asymptotic-limit-bands", "--b", "50",
                        applicability={"overrides": [{"condition": "no-such-condition", "value": 1}]})
        self.assertEqual(code, 2)


class LedgerPropagation(unittest.TestCase):
    def test_every_operation_prints_a_ledger(self):
        runs = [["asymptotic-limit-bands", "--b", "50"],
                ["toy-limit-bands", "--b", "3", "--toys", "500", "--seed", "1"],
                ["compare-bands", "--b", "50", "--toys", "500", "--seed", "1"],
                ["significance-bands", "--s", "5", "--b", "20", "--toys", "500", "--seed", "1"],
                ["power-curve", "--s-values", "1,5", "--b", "3", "--sigma-b", "1", "--toys", "200", "--seed", "1"],
                ["sensitivity", "--b", "3", "--efficiency", "0.5"]]
        for args in runs:
            code, out = cli(*args)
            self.assertEqual(code, 0, (args, out))
            self.assertIsInstance(out["assumption_ledger"], list, args)
            self.assertEqual(out["status"], "ok")
        code, out = cli("toy-limit-bands", "--b", "3", "--toys", "500", "--seed", "1")
        names = {i["name"]: i for i in out["assumption_ledger"]}
        self.assertEqual(names["ensemble-consistency"]["result"], "pass")
        self.assertEqual(names["flip-flopping"]["result"], "not-checked")
        self.assertEqual(out["band_definition"]["construction"], "toys")

    def test_route_to_toys_at_low_counts(self):
        code, out = cli("asymptotic-limit-bands", "--b", "0.5", "--toys", "2000", "--seed", "1")
        self.assertEqual(code, 0)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "asymptotic-band-counts")
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]),
                         ("fail", "method-switched", "toy-limit-bands"))
        self.assertEqual(out["routed_from"], "asymptotic-limit-bands")
        self.assertEqual(out["band_definition"]["construction"], "toys")
        self.assertAlmostEqual(out["bands"]["median"], N0, places=9)
        self.assertIn("toys-in-lower-band", [i["name"] for i in out["toy_assumption_ledger"]])
        # a justified threshold override keeps the asymptotic bands (the item records the override)
        code, out = cli("asymptotic-limit-bands", "--b", "0.5",
                        applicability={"overrides": [{"condition": "asymptotic-band-counts", "value": 0.4,
                                                      "justification": "test"}]})
        self.assertEqual(code, 0)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "asymptotic-band-counts")
        self.assertEqual((item["result"], item["override"]["value"]), ("pass", 0.4))
        self.assertEqual(out["band_definition"]["construction"], "asimov")

    def test_toy_band_definition_follows_the_model(self):
        # a document without nuisances (kind none): the asymptotic path, the route and the direct toy path all say so
        doc = {"bins": [{"n": 0, "b": 0.5, "s": 1.0}, {"n": 2, "b": 2.0, "s": 1.0}],
               "background_uncertainty": {"kind": "none"}}
        none = "none"
        self.assertEqual(E.asymptotic_bands(doc=doc)["band_definition"]["nuisances"], none)
        for op in ("asymptotic-limit-bands", "toy-limit-bands"):
            code, out = cli_file(op, doc, "--toys", "200", "--seed", "1")
            self.assertEqual(code, 0, out)
            self.assertEqual(out.get("routed_from"), "asymptotic-limit-bands" if op != "toy-limit-bands" else None)
            definition = out["band_definition"]
            self.assertEqual((definition["construction"], definition["nuisances"]), ("toys", none), op)
            self.assertNotIn("redrawn", definition["nuisance_values"], op)
        median_without = out["bands"]["median"]
        # per-bin MC statistics add Barlow-Beeston-lite nuisances: all three paths say profiled, and the band moves
        mc = {**doc, "bins": [{**doc["bins"][0], "mc_stat": 0.2}, {**doc["bins"][1], "mc_stat": 0.5}]}
        mc_label = "profiled (MC statistics, Barlow-Beeston-lite)"
        high = {"bins": [{"n": 60, "b": 60.0, "s": 1.0, "mc_stat": 10.0}, {"n": 80, "b": 80.0, "s": 1.0, "mc_stat": 10.0}],
                "background_uncertainty": {"kind": "none"}}
        self.assertEqual(E.asymptotic_bands(doc=high)["band_definition"]["nuisances"], mc_label)
        self.assertEqual(E.asymptotic_bands(doc=mc)["band_definition"]["nuisances"], mc_label)
        for op in ("asymptotic-limit-bands", "toy-limit-bands"):
            code, out = cli_file(op, mc, "--toys", "200", "--seed", "1")
            self.assertEqual(code, 0, out)
            self.assertEqual(out["band_definition"]["nuisances"], mc_label, op)
            self.assertIn("redrawn", out["band_definition"]["nuisance_values"], op)
        self.assertNotAlmostEqual(out["bands"]["median"], median_without, places=3)
        # declared nuisances
        res = E._shape_toy_bands({"bins": [{"n": 2, "b": 2.0, "s": 1.0}],
                                  "nuisances": [{"name": "bkg_norm", "kind": "background_norm", "sigma": 0.1}]},
                                 0.95, 100, 1, L.ToyRecord(L.ENSEMBLE_SAMPLE_TOYS))
        self.assertEqual(res["band_definition"]["nuisances"], "profiled (declared nuisances)")

    def test_warnings_fire(self):
        code, out = cli("compare-bands", "--b", "0.5", "--toys", "200", "--seed", "1")
        self.assertEqual(code, 0)
        fired = {i["name"]: i["action"] for i in out["assumption_ledger"] if i["result"] == "fail"}
        self.assertEqual(fired, {"asymptotic-band-counts": "warned", "toys-in-lower-band": "warned"})
        self.assertEqual(len(out["warnings"]), 2)
        code, out = cli("sensitivity", "--b", "0.5", "--efficiency", "0.5")
        fired = {i["name"] for i in out["assumption_ledger"] if i["result"] == "fail"}
        self.assertEqual(fired, {"punzi-background"})
        # with sigma_b (the marginalized FC sum costs seconds per count, so it is stubbed here; the CLI path is the same)
        import contextlib
        import io
        from unittest import mock
        stub = {"value": 1.0, "terms": 1, "omitted_poisson_mass": 0.0, "cl": 0.9}
        buf = io.StringIO()
        with mock.patch.object(E, "_fc_average_upper_limit", return_value=stub), contextlib.redirect_stdout(buf):
            code = E.main(["sensitivity", "--b", "0.5", "--sigma-b", "0.4", "--efficiency", "0.5"])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        fired = {i["name"] for i in out["assumption_ledger"] if i["result"] == "fail"}
        self.assertEqual(fired, {"background-known", "punzi-background"})
        self.assertIsNone(out["discovery_potential"]["value"])
        code, out = cli("significance-bands", "--s", "5", "--b", "2", "--sigma-b", "1.5", "--toys", "500", "--seed", "1")
        self.assertIn("gaussian-constraint-width", {i["name"] for i in out["assumption_ledger"] if i["result"] == "fail"})

    def test_ledger_reaches_the_artifact_and_the_gate(self):
        code, out = cli("asymptotic-limit-bands", "--b", "0.5", "--toys", "500", "--seed", "1")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="CLs", test_statistic="q-tilde",
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["expected"], backend=None, poi=["s"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="unc4", objective="UNC-4",
                            created="2026-12-07")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate
        names = [i["name"] for i in publication_gate(art)["ledger_summary"]]
        self.assertIn("asymptotic-band-counts", names)


class PropertyAndMetamorphic(unittest.TestCase):
    def test_signal_scaling_metamorphic(self):
        """Signal per unit mu times c divides every Asimov band by c (multibin-limit JSON path)."""
        doc = {"bins": [{"n": 30, "b": 30.0, "s": 2.0}, {"n": 12, "b": 12.0, "s": 1.0}], "cl": 0.95}
        _, a = cli_file("asymptotic-limit-bands", doc)
        c = 4.0
        sdoc = {**doc, "bins": [dict(x, s=x["s"] * c) for x in doc["bins"]]}
        _, b = cli_file("asymptotic-limit-bands", sdoc)
        for name in BANDS:
            self.assertAlmostEqual(b["bands"][name] * c, a["bands"][name], delta=1e-5 * a["bands"][name])

    def test_band_ordering_property(self):
        try:
            from hypothesis import given, settings, strategies as st
        except ImportError:
            self.skipTest("Hypothesis not installed")

        @settings(max_examples=25, deadline=None)
        @given(st.floats(min_value=0.05, max_value=60.0), st.integers(min_value=0, max_value=10_000))
        def prop(b, seed):
            ex = E.exact_band(b)["bands"]
            vals = [ex[n] for n in BANDS]
            self.assertEqual(vals, sorted(vals))
            self.assertGreaterEqual(vals[0], N0 - 1e-9)        # no expected CLs limit lies below the n = 0 limit
            t = E.counting_toy_bands(b, 0.95, 400, seed)["bands"]
            self.assertEqual([t[n] for n in BANDS], sorted(t[n] for n in BANDS))
            pc = E.power_curve([0.0, 1.0, 5.0, 20.0], max(b, 0.1), 3.0)["curve"]
            probs = [r["discovery_probability"] for r in pc]
            self.assertEqual(probs, sorted(probs))           # power is non-decreasing in s
        prop()


if __name__ == "__main__":
    unittest.main()
