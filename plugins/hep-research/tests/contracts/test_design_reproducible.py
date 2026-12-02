"""H-XPLAT: the design fixture (tests/contracts/design_fixtures.py) under HEP_RESEARCH_REPRODUCIBLE=1.

- A fresh build under the switch reproduces the committed fixture numerically (tests/_outputs.py), every file.
- Rounding the tool outputs to 12 significant digits moves no verdict and no margin: contracts/design.py derives the
  same project from a normal build and from a reproducible one (results, codes, screening, comparison basis, ranking
  identical; numbers within 1e-9 relative: the Gaussian-core charge confusion is 0.5 erfc(z / sqrt 2), whose relative
  change is about z^2 times that of its upstream resolution; rounding to 12 significant digits moves a value by up to
  5e-12 relative (observed 5.12e-12, design-minimal-spectrometer CALC-CC-N8), and here the resolution's rounding
  moves the fixture's 5.05e-55 (z near 15.6) by 1.6e-10 relative). The (1 +- 1e-12) margins of contracts/design.py
  are smaller than one rounding step; why none is crossed today is recorded in core/repro.py ("Margins"), and the
  derived verdicts here are the evidence.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import repro  # noqa: E402
from design_fixtures import OUT, build, derive  # noqa: E402
from tests._outputs import numeric_differences  # noqa: E402


def without_file_digests(node, key=None):
    """node with the sha256 of files (output_hashes, script_sha256, every sha256 field) replaced by a placeholder:
    a fixture file's hash moves with its bytes (a 12-digit rounding flip on another C library), a script's with the
    code; contracts/design.py checks that every recorded hash matches its file (no errors), which is the binding."""
    if isinstance(node, dict):
        return {k: ({x: "<sha256>" for x in v} if k in ("output_hashes", "script_sha256") and isinstance(v, dict)
                    else without_file_digests(v, k)) for k, v in node.items()}
    if isinstance(node, list):
        return [without_file_digests(v, key) for v in node]
    return "<sha256>" if key == "sha256" and isinstance(node, str) else node


def verdict_view(d: dict) -> dict:
    """What a design decision rests on: per requirement and constraint and candidate, result, codes, provisional
    flag and missing evidence; the gates, screening, comparison basis, ranking, Pareto status and errors."""
    rows = {}
    for item in d["requirements"] + d["constraints"]:
        for m in item["matrix"]:
            for c in m["candidates"]:
                rows[f"{item['id']} {c}"] = {"result": m["result"], "codes": m["codes"],
                                             "provisional": m["provisional"],
                                             "missing_evidence": m["missing_evidence"],
                                             "used": [(u["evaluation"], u["verdict"], u["code"], u["bound"])
                                                      for u in m["used"]]}
    return {"rows": rows, "gate_flags": d["gate_flags"], "status": d["status"],
            "screened_out": [c["candidates"] for c in d["candidates"] if c.get("screened_out")],
            "comparison_basis": d["comparison_basis"], "ranking": d["ranking"], "pareto": d["pareto"]["status"],
            "errors": [(e["code"], e["path"]) for e in d["errors"]]}


class DesignFixtureReproducible(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.normal = build(root / "normal")
        with repro.on():
            cls.reproducible = build(root / "reproducible")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_fresh_build_reproduces_the_committed_fixture(self):
        committed = sorted(p.relative_to(OUT / "artifacts") for p in (OUT / "artifacts").rglob("*.json"))
        fresh = sorted(p.relative_to(self.reproducible.art) for p in self.reproducible.art.rglob("*.json"))
        self.assertEqual(fresh, committed)
        for rel in committed:
            with self.subTest(file=str(rel)):
                a, b = (json.loads((d / rel).read_text(encoding="utf-8")) for d in (self.reproducible.art,
                                                                                   OUT / "artifacts"))
                self.assertEqual(numeric_differences(without_file_digests(a), without_file_digests(b)), [])
        self.assertEqual(derive(self.reproducible)["errors"], [])

    def test_rounding_moves_no_verdict_or_margin(self):
        normal = derive(self.normal)
        rounded = derive(self.reproducible)
        self.assertEqual(numeric_differences(verdict_view(rounded), verdict_view(normal), rel=1e-9), [])
        self.assertEqual(rounded["status"], "ok")
        values = {}
        for b in (self.normal, self.reproducible):
            for f in sorted(b.art.glob("evaluations/*.json")):
                values.setdefault(f.name, []).append(json.loads(f.read_text(encoding="utf-8"))["extension"]["value"])
        moved = [k for k, (x, y) in values.items() if x != y]
        self.assertTrue(moved)  # the switch did round something
        for k, (x, y) in values.items():
            self.assertLessEqual(abs(x - y), 1e-9 * abs(x), k)


if __name__ == "__main__":
    unittest.main()
