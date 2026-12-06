"""theory:cr-secondary-antiprotons published cross-section sets (cr-flux-fits P1): channel coverage (P21), the
nuisance lists (P1-5), the committed benchmark results and tolerances (P1-4), and the predictions with each set
nominal (P1-1). The Winkler 2017 tables are not shipped: the tests that read them run when HEP_WINKLER_TABLES_DIR names
the folder of the ancillary files, and the Korsmeier benchmark when HEP_USINE_DATA names USINE's inputs folder."""
import json
import os
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
HAS_NUMPY = find_spec("numpy") is not None


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


@unittest.skipUnless(HAS_NUMPY, "numpy missing")
class PublishedSetTests(unittest.TestCase):
    def test_each_set_covers_the_p21_channels(self):
        import published_sets as ps
        for set_id, rel in ps.SETS.items():
            xs = load(rel)
            self.assertEqual(sorted(xs["channels"]), sorted(ps.CHANNELS), set_id)
            self.assertFalse(xs["illustrative"])

    def test_nuisance_lists(self):
        import published_sets as ps
        w = {n["name"] for n in ps.nuisances("winkler2017")}
        self.assertTrue({"xs_pbar_w17_norm", "xs_pbar_w17_c8", "xs_pbar_w17_c9", "xs_pbar_w17_c10",
                         "xs_pbar_w17_hyperon_br", "xs_pbar_w17_flux_mode_1", "xs_pbar_w17_flux_mode_57"} <= w)
        k = [n["name"] for n in ps.nuisances("korsmeier2018-IIB")]
        self.assertEqual(sum(n.startswith("xs_pbar_k18_pp_mode_") for n in k), 5)
        self.assertEqual(sum(n.startswith("xs_pbar_k18_pa_mode_") for n in k), 2)
        self.assertIn("xs_pbar_k18_c1_is", k)

    def test_k18_nuisance_shift_moves_the_parameters(self):
        import published_sets as ps
        xs = load(ps.SETS["korsmeier2018-IIB"])
        nominal = ps.k18_parameter_shift(xs, {})
        self.assertAlmostEqual(nominal["C1"], xs["pp"]["C"]["C1"])
        moved = ps.k18_parameter_shift(xs, {"xs_pbar_k18_pp_mode_1": 1.0, "xs_pbar_k18_c1_is": 1.0})
        self.assertNotAlmostEqual(moved["C1"] + moved["C2"] + moved["C5"], nominal["C1"] + nominal["C2"] + nominal["C5"])
        self.assertAlmostEqual(moved["c1_IS"], 0.214)

    def test_benchmark_tolerances_committed_and_results_recorded(self):
        for set_id, verdict in (("winkler2017", True), ("korsmeier2018-IIB", False)):
            bench = load(f"benchmarks/published-xs-{set_id}.json")
            res = load("benchmarks/published-xs-results.json")[set_id]
            self.assertIn("0.05", bench["tolerance"]["rule"])
            self.assertEqual(res["tolerance"], 0.05)
            self.assertEqual(res["rule_80_percent"], verdict)
            self.assertTrue(res["attribution"])

    def test_predictions_have_each_set_nominal(self):
        for set_id, name in (("winkler2017", "winkler2017"), ("korsmeier2018-IIB", "korsmeier2018-iib")):
            pred = load(f"predictions/source-term-{name}.prediction.json")
            pp = pred["extension"]["parameter_point"]
            self.assertEqual(pp["cross_section_set"], set_id)
            self.assertEqual(pp["flagged_channels"], [])
            fr = pp["channel_fractions"]
            for k in range(len(pred["extension"]["values"]["values"])):
                self.assertAlmostEqual(sum(fr[ch][k] for ch in fr), 1.0, places=9)
            self.assertEqual(pred["extension"]["uncertainties"][0]["kind"], "model-alternative")

    def test_k18_closed_form_is_positive_above_threshold(self):
        import published_sets as ps
        xs = load(ps.SETS["korsmeier2018-IIB"])
        for ch in ps.CHANNELS:
            val = ps.dsigma_dt(ps.invariant_k18(xs, ch), [100.0, 1000.0], 5.0)
            self.assertTrue((val > 0).all(), ch)
        self.assertEqual(float(ps.dsigma_dt(ps.invariant_k18(xs, "pp"), [4.0], 1.0)[0]), 0.0)  # below threshold

    @unittest.skipUnless(os.environ.get("HEP_WINKLER_TABLES_DIR"), "HEP_WINKLER_TABLES_DIR not set")
    def test_w17_benchmark_reproduces_the_recorded_result(self):
        import published_sets as ps
        out = ps.benchmark_w17(Path(os.environ["HEP_WINKLER_TABLES_DIR"]))
        res = load("benchmarks/published-xs-results.json")["winkler2017"]
        self.assertEqual((out["points"], out["passed"]), (res["points"], res["passed"]))

    @unittest.skipUnless(os.environ.get("HEP_USINE_DATA"), "HEP_USINE_DATA not set")
    def test_k18_usine_benchmark_reproduces_the_recorded_result(self):
        import published_sets as ps
        out = ps.benchmark_k18(Path(os.environ["HEP_USINE_DATA"]))
        res = load("benchmarks/published-xs-results.json")["korsmeier2018-IIB"]
        self.assertEqual((out["points"], out["passed"], out["rule_80_percent"]),
                         (res["points"], res["passed"], res["rule_80_percent"]))

    @unittest.skipUnless(os.environ.get("HEP_WINKLER_TABLES_DIR"), "HEP_WINKLER_TABLES_DIR not set")
    def test_w17_table_sha256_is_checked(self):
        import tempfile
        import published_sets as ps
        with tempfile.TemporaryDirectory() as scratch:
            src = Path(os.environ["HEP_WINKLER_TABLES_DIR"])
            for f in src.glob("*_cross.dat"):
                (Path(scratch) / f.name).write_bytes(f.read_bytes())
            with open(Path(scratch) / "pp_cross.dat", "a") as fh:
                fh.write("# changed\n")
            with self.assertRaises(ps.SetError):
                ps.read_w17_tables(Path(scratch), load(ps.SETS["winkler2017"]))


if __name__ == "__main__":
    unittest.main()


class PublishedPredictionArtifactTests(unittest.TestCase):
    def test_published_predictions_validate_with_the_profile_vocabulary(self):
        import tempfile
        from test_artifacts import validate
        with tempfile.TemporaryDirectory() as scratch:
            project = Path(scratch) / "hep-research.project.json"
            project.write_text(json.dumps({"schema_version": "1.0.0", "plugin_version": ">=0.10,<1.0", "experiments": [],
                                           "theory": [{"profile": "theory:cr-secondary-antiprotons",
                                                       "version": "0.2.0"}]}), encoding="utf-8")
            for name in ("winkler2017", "korsmeier2018-iib"):
                code, rep = validate(ROOT / "predictions" / f"source-term-{name}.prediction.json", project)
                self.assertEqual(code, 0, rep)
