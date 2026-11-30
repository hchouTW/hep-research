"""The photon-likelihood adapter states what its code does: the command-line help, the module docstring and the adapter's records.

Each class is one audit item, fixed as text only (no product byte and no result changes):
- CHK-AT-11-05 (the photon sibling), OneJsonObjectScope: photon_likelihood.py's docstring promised one JSON object on stdout, but an
  argument error exits 2 with argparse's usage on stderr and nothing on stdout, and --help prints the usage. The docstring now
  scopes the promise to runs that pass argument parsing; the behaviour is unchanged and checked here as it is.
- CHK-AT-13-03, FitHelpNamesEveryProduct: `fit --product` named only light-likelihood-product/1 and /2, but fit also writes /3
  (--starts multistart) and /3-single-photon (the single-photon configuration), as the --starts help, the module docstring and
  contracts/tool_contracts/photon_likelihood.json say.
- CHK-AT-13-04, RecordCitesTheEvaluation: adapter.json's status_rule, the capability-matrix row and the example's run.py said T09's
  quality verdict "waits for K09 at Freeze B", while decisions.md ("Evaluation attempt 1 on block 11") and
  tests/contracts/t12_benchmark.py QUALITY_RECORDS record T09 as passed, 13 of 13 gates, summary 7613459. Each now cites that
  evaluation at the Freeze B bytes. 7613459 is a summary, never written as "job 7613459" (the records test reads "job NNN" as a
  job of record).

Expected text is taken from what the code does, not from the help itself. Whitespace is normalised before comparing (argparse wraps
the help; COLUMNS is set wide so that it never breaks a name at its hyphen). Tolerances: none; every comparison is a substring
test or an exact exit code.

Run from the plugin root: python3 -m unittest tests.adapters.test_photon_likelihood_stated_text -v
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
ADAPTER = ROOT / "adapters" / "photon-likelihood"
CLI = ADAPTER / "assets" / "photon_likelihood.py"


def normalised(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def run_cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", "-B", str(CLI), *args], capture_output=True, text=True, timeout=60,
                          env={**os.environ, "COLUMNS": "1000"})


class OneJsonObjectScope(unittest.TestCase):
    def test_the_docstring_scopes_the_one_json_object_to_runs_that_pass_argument_parsing(self):
        text = normalised(CLI.read_text(encoding="utf-8").split('"""')[1])
        self.assertIn("one JSON object on stdout with the status and the reason, for every run that passes argument parsing", text)
        self.assertIn("an argument error exits 2 with argparse's message on stderr and nothing on stdout", text)
        self.assertIn("--help prints the usage and exits 0", text)

    def test_an_argument_error_and_help_behave_as_the_docstring_says(self):
        error = run_cli()
        self.assertEqual((error.returncode, error.stdout), (2, ""))
        self.assertIn("usage:", error.stderr)
        shown = run_cli("--help")
        self.assertEqual(shown.returncode, 0)
        self.assertTrue(shown.stdout.startswith("usage:"))



class FitHelpNamesEveryProduct(unittest.TestCase):
    def test_fit_product_help_names_every_format_fit_writes(self):
        shown = run_cli("fit", "--help")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertIn("light-likelihood-product/1 (charge-only), /2 (charge-time), /3 (charge-time multistart) or /3-single-photon "
                      "(the single-photon configuration) to write", normalised(shown.stdout))

    def test_the_formats_are_those_the_tool_contract_names_for_fit(self):
        contract = (ROOT / "contracts" / "tool_contracts" / "photon_likelihood.json").read_text(encoding="utf-8")
        for name in ("light-likelihood-product/3", "3-single-photon"):
            with self.subTest(name=name):
                self.assertIn(name, contract)



class RecordCitesTheEvaluation(unittest.TestCase):
    CITATION = ("evaluation attempt 1 on block 11 (pass, 13 of 13 gates, done with a narrowed claim; summary 7613459; final-report.md, "
                "T09) at the Freeze B bytes (freeze-b.md)")
    STALE = "waits for K09 at Freeze B"

    def records(self) -> dict:
        rule = json.loads((ADAPTER / "adapter.json").read_text(encoding="utf-8"))["status_rule"]
        matrix = (ROOT / "docs" / "capability-matrix.md").read_text(encoding="utf-8")
        row = next(line for line in matrix.splitlines() if line.startswith("| `adapters/photon-likelihood`"))
        return {"adapter.json status_rule": rule, "capability-matrix row": row}

    def test_the_adapter_record_and_the_matrix_row_cite_evaluation_attempt_1(self):
        for name, text in self.records().items():
            with self.subTest(record=name):
                self.assertNotIn(self.STALE, text)
                self.assertRegex(text, r"no photon-likelihood quality (or performance )?claim beyond " + re.escape(self.CITATION))
                self.assertNotRegex(text, r"job\s+7613459")

    def test_the_example_states_the_same_record(self):
        source = normalised((ROOT / "examples" / "reconstruction-photon-likelihood" / "run.py").read_text(encoding="utf-8"))
        self.assertNotIn(self.STALE, source)
        self.assertNotIn("K09 at Freeze B", source)
        self.assertGreaterEqual(source.count("evaluation attempt 1 on block 11"), 3)   # docstring, quality_claim, report text

    def test_the_citation_agrees_with_the_t12_quality_record(self):
        harness = (ROOT / "tests" / "contracts" / "t12_benchmark.py").read_text(encoding="utf-8")
        found = re.search(r'T09: \{"status": "passed", "source": "evaluation attempt 1 on block 11, summary (\d+): passed, (\d+) of (\d+) gates',
                          harness)
        self.assertIsNotNone(found)
        self.assertEqual(found.groups(), ("7613459", "13", "13"))


if __name__ == "__main__":
    unittest.main()
