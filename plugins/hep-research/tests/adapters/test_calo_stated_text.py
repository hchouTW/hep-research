"""The calo-cluster adapter states what its code does: the command-line help, the recipe's docstrings and the adapter's records.

Each class is one audit item, fixed as text only (no product byte and no result changes):
- CHK-AT-10-02, HelpNamesEveryFormat: calo_cluster.py reads calo-cells/1 and /2 and calo-cluster-configuration/1 and /2, and writes
  and reads calo-cluster-product/1, /2 and /3 (product.FORMATS; cell_input.read_cells; configuration.load), but its help and parser
  description named only the unlabelled formats, and product.py's first docstring line only /1 and /2.
- CHK-AT-10-04, CentroidScope: calo_recipe/clustering.py gives the one-peak position x = sum e_c x_c / A and its sigma_x without
  saying that the position is the uncorrected energy-weighted centroid, or that sigma_x and sigma_y are shown (t04-values-v4.md
  section 7.1, "One-peak position uncertainty: what has been shown") for iso and far objects only; next to an edge or a dead cell
  the centroid lies far outside sigma_x while the object carries uncertainty_status ok. The docstring now states both.
- CHK-AT-11-05 (the calo sibling), OneJsonObjectScope: calo_cluster.py's docstring promised one JSON object on stdout, but an
  argument error exits 2 with argparse's usage on stderr and nothing on stdout, and --help prints the usage. The docstring now
  scopes the promise to runs that pass argument parsing; the behaviour is unchanged and checked here as it is.
- The T08 sibling of CHK-AT-13-04 (issue H-JOR-T08-STALE-VERDICT), RecordCitesTheEvaluation: adapter.json's status_rule, the
  capability-matrix row and examples/reconstruction-calorimetry/run.py said T08's quality verdict "waits for K09 at Freeze B",
  while decisions.md ("Evaluation attempt 1 on block 11") and tests/contracts/t12_benchmark.py QUALITY_RECORDS record T08 as
  passed, 8 of 8 gates, summary of record 7620411. Each now cites that evaluation at the Freeze B bytes; 7620411 is a summary,
  never written as "job 7620411" (the records test reads "job NNN" as a job of record).

Expected text is taken from what the code reads and writes, not from the help itself. Whitespace is normalised before comparing
(argparse wraps the help; COLUMNS is set wide so that it never breaks a name at its hyphen). Tolerances: none; every comparison
is a substring test or an exact exit code.

Run from the plugin root: python3 -m unittest tests.adapters.test_calo_stated_text -v
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "adapters" / "calo-cluster" / "assets"
CLI = ASSETS / "calo_cluster.py"


def help_text(*args) -> str:
    """The help the tool prints, whitespace normalised."""
    run = subprocess.run([sys.executable, "-I", "-B", str(CLI), *args, "--help"], capture_output=True, text=True, timeout=60,
                         env={**os.environ, "COLUMNS": "1000"})
    assert run.returncode == 0, run.stderr
    return re.sub(r"\s+", " ", run.stdout)


def docstring_first_line(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("\n", 1)[0]


class HelpNamesEveryFormat(unittest.TestCase):
    def test_the_parser_description_names_the_labelled_readout_and_its_product(self):
        text = help_text()
        for name in ("calo-cells/1", "calo-cells/2", "calo-cluster-product/1", "calo-cluster-product/3"):
            with self.subTest(name=name):
                self.assertIn(name, text)

    def test_reconstruct_help_names_both_readouts_both_configurations_and_every_product(self):
        text = help_text("reconstruct")
        for phrase in ("calo-cells/1 readout, or calo-cells/2 (labelled)", "calo-cluster-configuration/1, or /2",
                       "/3 for a calo-cells/2 readout", "/2 for a calo-gain-payload/1 gain",
                       "a calo-cells/2 readout needs calo-calibration-payload/1"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_check_product_help_names_every_product_it_reads(self):
        self.assertIn("calo-cluster-product/1, /2 or /3 to read", help_text("check-product"))

    def test_the_product_module_names_every_format_it_writes_in_its_first_line(self):
        first = docstring_first_line(ASSETS / "calo_recipe" / "product.py")
        self.assertIn("calo-cluster-product/1, /2 and /3", first)


class CentroidScope(unittest.TestCase):
    """The scope of the one-peak position and its uncertainty, as the clustering module's docstring states it."""

    @classmethod
    def setUpClass(cls):
        cls.text = re.sub(r"\s+", " ", (ASSETS / "calo_recipe" / "clustering.py").read_text(encoding="utf-8").split('"""')[1])

    def test_the_one_peak_position_is_stated_as_the_uncorrected_centroid(self):
        self.assertIn("x = sum e_c x_c / A, likewise y: the uncorrected energy-weighted centroid", self.text)
        for correction in ("S-curve", "edge", "dead-cell"):
            with self.subTest(correction=correction):
                self.assertRegex(self.text, rf"no [^.]*{re.escape(correction)}[^.]* correction")

    def test_the_one_peak_uncertainty_states_where_it_was_shown(self):
        self.assertIn('"One-peak position uncertainty: what has been shown"', self.text)
        self.assertIn("shown for iso and far objects only, not for near, edge, dead or saturation objects", self.text)
        self.assertIn("edge and dead-cell bias are the large effects", self.text)
        self.assertIn("uncertainty_status ok", self.text)


class OneJsonObjectScope(unittest.TestCase):
    def test_the_docstring_scopes_the_one_json_object_to_runs_that_pass_argument_parsing(self):
        text = re.sub(r"\s+", " ", CLI.read_text(encoding="utf-8").split('"""')[1])
        self.assertIn("one JSON object on stdout with the status and the reason, for every run that passes argument parsing", text)
        self.assertIn("an argument error exits 2 with argparse's message on stderr and nothing on stdout", text)
        self.assertIn("--help prints the usage and exits 0", text)

    def test_an_argument_error_and_help_behave_as_the_docstring_says(self):
        error = subprocess.run([sys.executable, "-I", "-B", str(CLI)], capture_output=True, text=True, timeout=60)
        self.assertEqual((error.returncode, error.stdout), (2, ""))
        self.assertIn("usage:", error.stderr)
        shown = subprocess.run([sys.executable, "-I", "-B", str(CLI), "--help"], capture_output=True, text=True, timeout=60)
        self.assertEqual(shown.returncode, 0)
        self.assertTrue(shown.stdout.startswith("usage:"))



class RecordCitesTheEvaluation(unittest.TestCase):
    CITATION = ("evaluation attempt 1 on block 11 (pass, 8 of 8 gates, done with a narrowed claim; summary of record 7620411; "
                "final-report.md, T08) at the Freeze B bytes (freeze-b.md)")
    STALE = "waits for K09 at Freeze B"

    def records(self) -> dict:
        rule = json.loads((ASSETS.parent / "adapter.json").read_text(encoding="utf-8"))["status_rule"]
        matrix = (ROOT / "docs" / "capability-matrix.md").read_text(encoding="utf-8")
        row = next(line for line in matrix.splitlines() if line.startswith("| `adapters/calo-cluster`"))
        return {"adapter.json status_rule": rule, "capability-matrix row": row}

    def test_the_adapter_record_and_the_matrix_row_cite_evaluation_attempt_1(self):
        for name, text in self.records().items():
            with self.subTest(record=name):
                self.assertNotIn(self.STALE, text)
                self.assertIn("no calorimetry quality or performance claim beyond " + self.CITATION, text)
                self.assertNotRegex(text, r"job\s+7620411")

    def test_the_example_states_the_same_record(self):
        source = re.sub(r"\s+", " ", (ROOT / "examples" / "reconstruction-calorimetry" / "run.py").read_text(encoding="utf-8"))
        self.assertNotIn(self.STALE, source)
        self.assertNotIn("K09 at Freeze B", source)
        self.assertGreaterEqual(source.count("evaluation attempt 1 on block 11"), 3)   # docstring, quality_claim, report text

    def test_the_citation_agrees_with_the_t12_quality_record(self):
        harness = (ROOT / "tests" / "contracts" / "t12_benchmark.py").read_text(encoding="utf-8")
        found = re.search(r'T08: \{"status": "passed", "source": "evaluation attempt 1 on block 11, summary of record (\d+): passed, '
                          r'(\d+) of (\d+) gates', harness)
        self.assertIsNotNone(found)
        self.assertEqual(found.groups(), ("7620411", "8", "8"))


if __name__ == "__main__":
    unittest.main()
