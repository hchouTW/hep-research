"""CHK-AT-10-01 (S4): calo_cluster.py reconstruct with an empty --product-id.

Defect (calo-cluster 0.2.0): `reconstruct --product-id ''` passes argparse and opens <product>.partial; product.Writer then refuses the
header (ProductError "header.product_id: a product needs its identity"), which no except clause catches: a traceback, exit 1, an empty
stdout and a 0-byte <product>.partial left behind. contracts/tool_contracts/calo_cluster.json requires product_id to be "a non-empty
identity" and gives exit 2 for rejected input with no product written; the module docstring reserves exit 1 for a double count or an
undefined sharing.

Expected behaviour, from the docstring and the contract (not from the script): an empty --product-id is refused before the partial file
is opened: exit 2, one JSON object on stdout with status rejected and exit_code 2, no product and no <product>.partial. The fix is that
early refusal only: a ProductError raised later by Writer.event or Writer.finish is an internal ordering or count fault, not rejected
input, and is not relabelled as exit 2 (CHK-AT-10-01 verifier; out/H-JOR/1/choices.md item 1, option B).
Negative control: the same readout with a non-empty --product-id exits 0 and writes the product, with no partial file left.

Tolerances: none. Every comparison is exact (exit codes, status labels, file existence).

Requires NumPy and SciPy (the adapter's own dependencies). Run from the plugin root:
python3 -m unittest tests.adapters.test_calo_product_id -v
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "adapters" / "calo-cluster" / "assets"
sys.path.insert(0, str(ASSETS))

from calo_recipe import cell_input  # noqa: E402

GRID = 40  # the t08-grid/1 configuration's grid, cells per side


def write_inputs(folder: Path) -> list:
    """A hand-made two-event readout (one deposit per event, no noise) with unit pedestal and gain payloads; returns the reconstruct
    arguments but --product-id."""
    raw = numpy.zeros((2, GRID, GRID))
    raw[0, 12, 20] = 2000.0
    raw[1, 25, 10] = 1500.0
    live = numpy.ones(raw.shape, bool)
    saturated = numpy.zeros(raw.shape, bool)
    (folder / "events.cells").write_bytes(cell_input.cells_bytes(raw, live, saturated))
    pedestal = cell_input.payload_bytes("pedestal", "subtract", 0.0, GRID * GRID, "adc", "nominal", "hand-made test constant")
    gain = cell_input.payload_bytes("gain", "multiply", 1.0, GRID * GRID, "MeV/adc", "nominal", "hand-made test constant",
                                    derived_against=[hashlib.sha256(pedestal).hexdigest()])
    (folder / "pedestal.json").write_bytes(pedestal)
    (folder / "gain.json").write_bytes(gain)
    return ["reconstruct", "--cells", str(folder / "events.cells"), "--pedestal-payload", str(folder / "pedestal.json"),
            "--gain-payload", str(folder / "gain.json"), "--product", str(folder / "events.product.jsonl")]


def run_cli(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", "-B", str(ASSETS / "calo_cluster.py"), *args], capture_output=True, text=True,
                          timeout=120)


class EmptyProductId(unittest.TestCase):
    def test_an_empty_product_id_is_rejected_before_any_file_is_written(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            run = run_cli(*write_inputs(folder), "--product-id", "")
            self.assertNotIn("Traceback", run.stderr)
            self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
            self.assertEqual(len(run.stdout.strip().splitlines()), 1, run.stdout)
            out = json.loads(run.stdout)
            self.assertEqual((out["operation"], out["status"], out["exit_code"]), ("reconstruct", "rejected", 2))
            self.assertIn("product_id", out["reason"])
            self.assertFalse((folder / "events.product.jsonl").exists())
            self.assertFalse((folder / "events.product.jsonl.partial").exists())

    def test_negative_control_a_named_product_is_written(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            run = run_cli(*write_inputs(folder), "--product-id", "hand-made")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertEqual(json.loads(run.stdout)["status"], "ok")
            self.assertTrue((folder / "events.product.jsonl").is_file())
            self.assertFalse((folder / "events.product.jsonl.partial").exists())


if __name__ == "__main__":
    unittest.main()
