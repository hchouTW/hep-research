"""The calo-cluster adapter states what its code does: the command-line help, the recipe's docstrings and the adapter's records.

Each class is one audit item, fixed as text only (no product byte and no result changes):
- CHK-AT-10-02, HelpNamesEveryFormat: calo_cluster.py reads calo-cells/1 and /2 and calo-cluster-configuration/1 and /2, and writes
  and reads calo-cluster-product/1, /2 and /3 (product.FORMATS; cell_input.read_cells; configuration.load), but its help and parser
  description named only the unlabelled formats, and product.py's first docstring line only /1 and /2.

Expected text is taken from what the code reads and writes, not from the help itself. Whitespace is normalised before comparing
(argparse wraps the help). Tolerances: none; every comparison is a substring test.

Run from the plugin root: python3 -m unittest tests.adapters.test_calo_stated_text -v
"""
from __future__ import annotations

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
    run = subprocess.run([sys.executable, "-I", "-B", str(CLI), *args, "--help"], capture_output=True, text=True, timeout=60)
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


if __name__ == "__main__":
    unittest.main()
