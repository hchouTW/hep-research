"""Output files of trigger_selection_optimize.py through the validators and the hep-statistics tools that read them. All events are SYNTHETIC."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tests.skills.hep_detector.test_trigger_selection_optimize import EXAMPLE, PLUGIN, Plateau, command, small_problem

STATISTICS = PLUGIN / "skills" / "hep-statistics" / "scripts"


def output_of(*arguments):
    done = subprocess.run([sys.executable, *map(str, arguments)], capture_output=True, text=True, timeout=300, check=False)
    return done.returncode, json.loads(done.stdout)


class OutputFiles(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)

    def write(self, document, *options, code=0):
        self.out = self.folder / "out"
        found, report = command(document, "--out", str(self.out), *options)
        self.assertEqual(found, code, report.get("error"))
        return report

    def read(self, name):
        return json.loads((self.out / name).read_text(encoding="utf-8"))

    def check_design(self):
        """Only leaves that are listed as unresolved, and warnings, are left."""
        _, verdict = output_of(PLUGIN / "contracts" / "validate.py", self.out / "trigger_design.json")
        self.assertEqual([f for f in verdict["findings"] if f["severity"] not in ("unresolved", "warning")], [])
        self.assertEqual([f for f in verdict["findings"] if "not_listed" in f["code"]], [])

    def test_all_files_of_the_example(self):
        report = self.write(json.loads(EXAMPLE.read_text(encoding="utf-8")), "--created", "2026-01-02T03:04:05Z")
        self.assertEqual(set(report["files"]["names"]), {p.name for p in self.out.iterdir()})
        self.check_design()
        code, verdict = output_of(PLUGIN / "contracts" / "validate.py", self.out / "computational_run.json")
        self.assertEqual((code, verdict["ok"]), (0, True), verdict)
        run, design, pareto = (self.read(f"{n}.json") for n in ("computational_run", "trigger_design", "pareto"))
        self.assertEqual({run["provenance"]["created"], design["provenance"]["created"]}, {"2026-01-02T03:04:05Z"})
        for name, digest in run["extension"]["output_hashes"].items():
            self.assertEqual(hashlib.sha256((self.out / name).read_bytes()).hexdigest(), digest)
        search_run = design["extension"]["optimization"]["search_run"]
        self.assertEqual(hashlib.sha256((self.out / search_run["ref"]).read_bytes()).hexdigest(), search_run["sha256"])
        self.assertEqual(pareto["optimization_label"], "optimization-biased")
        self.assertTrue(all(b["optimization_label"] == "optimization-biased" for b in pareto["front"]))
        self.assertEqual(design["status"], ["synthetic"])

    def test_created_is_a_full_time_stamp(self):
        self.write(small_problem())
        self.assertRegex(self.read("computational_run.json")["provenance"]["created"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_rate_table_reproduces_the_or_rates(self):
        """Contract rule TD3 recomputes rate and bandwidth from the raw patterns and the prescales; one contract column for each bin."""
        for model in ("independent-random", "coherent"):
            report = self.write(small_problem(prescale_model=model))
            self.check_design()
            columns = self.read("trigger_design.json")["extension"]["rate_estimate"]["columns"]
            bins = {b["id"]: b for c in report["chosen"]["evaluation"]["columns"] for b in c["condition_bins"]}
            self.assertEqual([c["column"] for c in columns], ["low.quiet", "low.busy", "high"])
            for column, name in zip(columns, ("quiet", "busy", "peak"), strict=True):
                self.assertAlmostEqual(column["stages"][0]["or_rate_hz"], bins[name]["rate_hz"], delta=1e-12 * bins[name]["rate_hz"])
                self.assertEqual(column["stages"][0]["pattern_table"]["prescale_state"], "raw")

    def test_design_with_plateau_time_average_and_veto(self):
        plateau = Plateau("problem").problem()["offline"]
        document = small_problem(offline=plateau, budget_scope="time-average")
        document["paths"][1]["logic"] = {"op": "coincidence-veto", "terms": document["paths"][1]["logic"]["terms"], "veto": {"op": "threshold", "variable": "c", "comparison": "<", "value": -3.0}}
        document["prescale_columns"][1]["budget"] = document["prescale_columns"][0]["budget"] = {"headroom": 0.1, "rate_hz": 200.0}
        report = self.write(document)
        self.check_design()
        extension = self.read("trigger_design.json")["extension"]
        self.assertEqual(extension["optimization"]["figure_of_merit_value"], report["chosen"]["evaluation"]["figure_of_merit"])
        self.assertNotEqual(extension["optimization"]["figure_of_merit_value"], report["chosen"]["optimization"]["figure_of_merit"])
        self.assertEqual(extension["offline_binding"][0]["trigger_variables"], ["a"])
        self.assertEqual(extension["graph"]["stages"][0]["budget"]["rate_hz"], 200.0)
        self.assertEqual([c["id"] for c in extension["prescale_columns"]], ["low", "high"])

    def test_cutflow_agrees_with_the_report_and_its_readers(self):
        report = self.write(small_problem())
        path = self.out / "cutflow.json"
        code, verdict = output_of(PLUGIN / "contracts" / "cutflow.py", "validate", path)
        self.assertEqual((code, verdict["status"], verdict["findings"]), (0, "ok", []))
        cutflow = self.read("cutflow.json")
        for sample in cutflow["samples"]:
            last = sample["yields"][cutflow["steps"][-1]["name"]]
            self.assertAlmostEqual(last["sumw"], report["chosen"]["evaluation"]["yields"][sample["name"]], delta=1e-9)
            produced = sum(a * t for a, t in zip({"signal": (0.01, 0.005, 0.02), "background": (0.02, 0.03, 0.04)}[sample["name"]], (1e3, 2e3, 3e3), strict=True))
            self.assertAlmostEqual(sample["yields"]["all"]["sumw"], produced, delta=1e-9)
        code, efficiency = output_of(STATISTICS / "cutflow_stats.py", "efficiency", "--cutflow", path, "--sample", "signal")
        self.assertEqual((code, efficiency["status"]), (0, "ok"), efficiency)
        code, holdout = output_of(STATISTICS / "cutflow_optimize.py", "holdout", "--cutflow", path, "--candidates", "trigger,offline_cut", "--fom", "asimov-z")
        self.assertEqual((code, holdout["status"]), (0, "ok"), holdout)

    def test_without_evaluation_no_draft(self):
        report = self.write(small_problem(roles=("optimization",)))
        self.assertFalse((self.out / "trigger_design.json").exists())
        self.assertTrue(any("no trigger_design.json" in w for w in report["warnings"]))

    def test_cross_fitted_draft(self):
        report = self.write(small_problem(roles=("optimization",), cross_fitting={"folds": 2, "seed": 3, "minimum_effective_size": 1}))
        self.check_design()
        self.assertEqual(self.read("trigger_design.json")["extension"]["optimization"]["figure_of_merit_value"], report["cross_fitting"]["figure_of_merit"])
        self.assertEqual(self.read("trigger_design.json")["extension"]["optimization"]["cross_fitting"]["folds"], 2)

    def test_failed_design_keeps_its_label(self):
        document = small_problem()
        for sample in document["samples"]:
            if sample["role"] == "evaluation" and sample["kind"] == "rate":
                sample["live_time_s"] = 0.5
        self.write(document, code=1)
        for name in ("trigger_design", "computational_run", "pareto"):
            self.assertIn("failed", self.read(f"{name}.json")["status"])

    def test_binary_files_and_sample_references(self):
        """npz samples with float32 columns: named with their hash, relative to the project folder."""
        document = small_problem()
        for sample in document["samples"]:
            events = sample.pop("events")
            sample["file"] = f"{sample['id']}.npz"
            np.savez(self.folder / sample["file"], **{k: np.asarray(v, np.float32 if k != "weight" else float) for k, v in events.items()})
        self.out = self.folder / "out"
        code, report = command(document, "--out", str(self.out), "--root", str(self.folder), folder=self.folder)
        self.assertEqual(code, 0, report.get("error"))
        self.check_design()
        for entry in self.read("trigger_design.json")["extension"]["samples"]:
            self.assertEqual(hashlib.sha256((self.folder / entry["file"]["ref"]).read_bytes()).hexdigest(), entry["file"]["sha256"])


if __name__ == "__main__":
    unittest.main()
