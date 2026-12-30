"""Example E-4 (analysis to paper): SYNTHETIC signal plus background through score, cut, template fit, result
artifact, rendered macros, a draft and HEPData. Reproduction against the committed output and every pre-declared
criterion: the AUC within the statistical range of the Bayes limit, mu consistent with the injected value, macros and
table equal to the artifacts, HEPData values equal to the artifacts, the draft's numbers consistent, the RooFit step
either run or exiting 3, synthetic watermarks in the macros. With pdflatex the draft builds and a final build fails;
with PyROOT ($HEP_ROOT_PYTHON) the RooFit and core yields agree; with xgboost the BDT path meets the AUC criterion,
and its score templates hold the predictions of the saved models for events that no model was trained on."""
import contextlib
import csv
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests._outputs import json_file_differences, numeric_differences, text_differences, without_writer_versions

PLUGIN = Path(__file__).resolve().parents[2]
SCRIPT = PLUGIN / "examples" / "analysis-to-paper" / "run.py"
ROOT_PYTHON = os.environ.get("HEP_ROOT_PYTHON")
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_XGB = HAS_NUMPY and importlib.util.find_spec("xgboost") is not None


def has_pyroot():
    if not ROOT_PYTHON:
        return False
    try:
        return subprocess.run([ROOT_PYTHON, "-c", "import sys, ROOT; assert sys.version_info >= (3, 13)"],
                              capture_output=True, timeout=120).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def load():
    spec = importlib.util.spec_from_file_location("analysis_to_paper_run", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["analysis_to_paper_run"] = mod
    spec.loader.exec_module(mod)
    return mod


HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _without_release(doc):
    """The document without versions.plugin_release, with every 64-hex hash replaced by a placeholder."""
    if isinstance(doc, dict):
        return {k: _without_release(v) for k, v in doc.items() if k != "plugin_release"}
    if isinstance(doc, list):
        return [_without_release(v) for v in doc]
    if isinstance(doc, str) and HEX64.match(doc):
        return "<hash>"
    return doc


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class AnalysisToPaper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load()
        cls.tmp = tempfile.TemporaryDirectory()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cls.code = cls.mod.main(["--out", cls.tmp.name])
        cls.stdout = json.loads(buf.getvalue())
        cls.r = json.loads((Path(cls.tmp.name) / "results.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_all_criteria_pass(self):
        self.assertEqual(self.code, 0, self.r["pass"])
        self.assertTrue(all(self.r["pass"].values()), self.r["pass"])

    def test_reproduces_committed_output(self):
        # versions.plugin_release is the release identity: "unreleased" in a working tree, the version and manifest
        # digest in a tree identical to its release manifest (CI after a release). It is not compared, nor are the
        # sha256 hashes of artifacts that carry it (record provenance, numbers.tex), nor the plugin version that wrote
        # the artifact; every value is.
        # JSON numerically and the rendered numbers token by token (tests/_outputs.py); main.tex prints no number
        # (it \input-s numbers.tex), so it stays byte for byte.
        out = SCRIPT.parent / "output"
        self.assertEqual(json_file_differences(Path(self.tmp.name) / "results.json", out / "results.json"), [])
        self.assertEqual((Path(self.tmp.name) / "draft/main.tex").read_bytes(), (out / "draft/main.tex").read_bytes())
        # the error of mu comes from finite differences of -ln L, whose rounding differs between processors (3e-12 on macOS)
        error = {"$.extension.results.sigma_mu": {"rel": 1e-9}, "$.extension.data.uncertainties[0].values[0]": {"rel": 1e-9}}
        for rel in ("artifacts/signal_strength.json", "artifacts/selected_mass.json",
                    "artifacts/signal_strength_record.json"):
            with self.subTest(file=rel):
                a, b = (_without_release(without_writer_versions(json.loads((d / rel).read_text(encoding="utf-8"))))
                        for d in (Path(self.tmp.name), out))
                self.assertEqual(numeric_differences(a, b, overrides=error), [])
        sha = re.compile(r"sha256 [0-9a-f]{64}")
        a, b = (sha.sub("sha256 <hash>", (d / "draft/numbers.tex").read_text(encoding="utf-8"))
                for d in (Path(self.tmp.name), out))
        self.assertEqual(text_differences(a, b), [])

    def test_synthetic_everywhere(self):
        self.assertIn("SYNTHETIC", self.r["label"])
        for f in (Path(self.tmp.name) / "artifacts").glob("*.json"):
            self.assertIn("synthetic", json.loads(f.read_text(encoding="utf-8"))["status"], f.name)

    def test_roofit_step_without_root_exits_3(self):
        if self.stdout["roofit"].get("ran"):
            self.skipTest("this interpreter has PyROOT")
        self.assertEqual(self.stdout["roofit"]["exit_code"], 3)

    @unittest.skipUnless(shutil.which("pdflatex"), "no pdflatex: the watermark rule is checked at the macro level")
    def test_draft_builds_and_final_fails(self):
        self.assertTrue(self.stdout["latex"]["draft_build_ok"])
        self.assertFalse(self.stdout["latex"]["final_build_ok"])

    @unittest.skipUnless(has_pyroot(), "no PyROOT on Python >= 3.13 (set HEP_ROOT_PYTHON)")
    def test_roofit_and_core_agree(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as buf:
            code = self.mod.main(["--out", d, "--root-python", ROOT_PYTHON])
        rf = json.loads(buf.getvalue())["roofit"]
        self.assertEqual(code, 0)
        self.assertTrue(rf["ran"] and rf["agree"] and rf["check_status"] == "ok", rf)

    @unittest.skipUnless(HAS_XGB, "xgboost is not installed (optional extra bdt)")
    def test_bdt_path(self):
        """The BDT path, and its score templates against predictions of the saved models by xgboost alone."""
        make = self.mod.bdt_templates
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            kept = Path(d) / "work"

            def keep_inputs(work, *rest):
                found = make(work, *rest)
                shutil.copytree(work, kept)
                return found
            with mock.patch.object(self.mod, "bdt_templates", keep_inputs):
                code = self.mod.main(["--out", d, "--with-bdt"])
            r = json.loads((Path(d) / "results_bdt.json").read_text(encoding="utf-8"))
            self.assertEqual(code, 0, r["pass"])
            self.assertIn("train_bdt.py", r["score"])
            self.assertFalse((Path(d) / "results.json").exists())
            self.check_templates(kept, json.loads((Path(d) / "bdt_templates" / "workspace.json").read_text(encoding="utf-8")), r)

    def check_templates(self, work, workspace, results):
        import numpy as np
        import xgboost

        def table(name):
            with open(work / f"{name}.csv", newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            return {c: np.array([float(row[c]) for row in rows]) for c in ("id", "event", "label", "weight", "x0", "x1")}
        trained, nominal, moved = table("bdt"), table("nominal"), {side: table(f"scale_{side}") for side in ("up", "down")}
        for columns in (("x0", "x1"), ("event",), ("id",)):  # other events, not the training events under another number
            seen = set(zip(*(trained[c].tolist() for c in columns)))
            self.assertFalse(seen & set(zip(*(nominal[c].tolist() for c in columns))), columns)
        signal = nominal["label"] == 1
        for side, sign in (("up", 1), ("down", -1)):
            for column in ("id", "event", "label", "weight", "x1"):
                np.testing.assert_array_equal(moved[side][column], nominal[column])
            np.testing.assert_allclose(moved[side]["x0"] - nominal["x0"], np.where(signal, 0, sign * self.mod.SCALE_SHIFT), atol=1e-12)
        summary = json.loads((work / "bdt" / "run_summary.json").read_text(encoding="utf-8"))

        def contents(events, chosen):
            score = np.empty(len(chosen))
            for fold, path in enumerate(summary["models"]):
                booster = xgboost.Booster()
                booster.load_model(work / "bdt" / Path(path).name)
                own = events["event"] % len(summary["models"]) == fold
                features = np.column_stack([events["x0"], events["x1"]])[own]
                score[own] = booster.predict(xgboost.DMatrix(features, feature_names=["x0", "x1"]))
            return np.histogram(score[chosen], self.mod.SCORE_EDGES, weights=events["weight"][chosen])[0]
        samples = {s["name"]: s for s in workspace["channels"][0]["samples"]}
        for name, chosen in (("signal", signal), ("background", ~signal)):
            np.testing.assert_allclose(samples[name]["data"], contents(nominal, chosen), rtol=1e-9)
        shapes = [m for s in samples.values() for m in s["modifiers"] if m["type"] == "histosys"]
        self.assertEqual([m["name"] for m in shapes], ["background_scale"])
        for key, side in (("hi_data", "up"), ("lo_data", "down")):
            np.testing.assert_allclose(shapes[0]["data"][key], contents(moved[side], ~signal), rtol=1e-9)
        # the yields: generated events of the data set times the fraction inside the mass window
        inside = 1 - np.exp(-(self.mod.MASS_EDGES[-1] - self.mod.MASS_EDGES[0]) / 25.0)
        for name, wanted in (("signal", self.mod.N_SIG_DATA), ("background", self.mod.N_BKG_DATA * inside)):
            self.assertAlmostEqual(sum(samples[name]["data"]) / wanted, 1.0, delta=0.01)
            generated = nominal["weight"][nominal["label"] == (name == "signal")].sum()
            self.assertAlmostEqual(sum(samples[name]["data"]) / generated, 1.0, delta=1e-9)
        self.assertEqual(results["bdt_templates"]["training_events_among_them"], 0)


if __name__ == "__main__":
    unittest.main()
