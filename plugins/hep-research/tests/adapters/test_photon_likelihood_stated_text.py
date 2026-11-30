"""The photon-likelihood adapter states what its code does: the command-line help, the module docstring and the adapter's records.

Each class is one audit item, fixed as text only (no product byte and no result changes):
- CHK-AT-11-05 (the photon sibling), OneJsonObjectScope: photon_likelihood.py's docstring promised one JSON object on stdout, but an
  argument error exits 2 with argparse's usage on stderr and nothing on stdout, and --help prints the usage. The docstring now
  scopes the promise to runs that pass argument parsing; the behaviour is unchanged and checked here as it is.

Expected text is taken from what the code does, not from the help itself. Whitespace is normalised before comparing (argparse wraps
the help). Tolerances: none; every comparison is a substring test or an exact exit code.

Run from the plugin root: python3 -m unittest tests.adapters.test_photon_likelihood_stated_text -v
"""
from __future__ import annotations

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
    return subprocess.run([sys.executable, "-I", "-B", str(CLI), *args], capture_output=True, text=True, timeout=60)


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


if __name__ == "__main__":
    unittest.main()
