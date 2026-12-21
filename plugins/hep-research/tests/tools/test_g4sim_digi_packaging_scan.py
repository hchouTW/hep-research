"""Task g4sim-digi, Validation "Packaging": a scan of the shipped code the task adds or edits, for what
tools/check_packaging.py and tests/tools/test_shipped_links.py leave out. No `import tests...` or `from tests... import`;
no plugin-root path constant or relative path string that resolves outside the plugin root; no path string into a
left-out tree (tests, docs/dev, contracts/fixtures, release-manifests, adapters/geant4/tests), whether or not its target
exists. Source repository only (not shipped)."""
from __future__ import annotations

import ast
import os
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEFT_OUT = ("tests", "docs/dev", "contracts/fixtures", "release-manifests", "adapters/geant4/tests")
# the shipped code files the task adds or edits (records and data files are covered by check_packaging.py)
SHIPPED = ("adapters/geant4/assets/g4sim_digi/CMakeLists.txt", "adapters/geant4/assets/g4sim_digi/Samplers.hh",
           "adapters/geant4/assets/g4sim_digi/g4sim_digi.cc", "adapters/geant4/assets/g4sim_digi/sources.txt",
           "adapters/geant4/assets/g4sim_simcal_eval.py", "core/simcal/chain.py", "core/simcal/design_g4sim.py",
           "core/simcal/toy.py", "core/simulation/digitize.py", "core/simulation/efficiency_map.py",
           "tools/bench/simcal_speed.py")
LEFT_OUT_TEXT = re.compile(r"(?<![\w./-])(?:\.\./)*(?:" + "|".join(re.escape(p) for p in LEFT_OUT) + r")/[\w.*-]")
QUOTED = re.compile(r"\"((?:[^\"\\\n]|\\.)*)\"")


def _resolves_outside(base: Path, text: str, root: Path = ROOT) -> bool:
    if not text.startswith("../"):
        return False
    return root not in (base / text).resolve().parents and (base / text).resolve() != root


def python_problems(path: Path, root: Path = ROOT) -> list[str]:
    rel = path.relative_to(root).as_posix()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [f"{rel}:{node.lineno}: import {a.name}" for a in node.names if a.name.split(".")[0] == "tests"]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "tests" and not node.level:
            out.append(f"{rel}:{node.lineno}: from {node.module} import")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if LEFT_OUT_TEXT.search(node.value):
                out.append(f"{rel}:{node.lineno}: path string into a left-out tree: {node.value[:80]!r}")
            if _resolves_outside(path.parent, node.value, root):
                out.append(f"{rel}:{node.lineno}: path string outside the plugin root: {node.value[:80]!r}")
        elif (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "parents"
              and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, int)
              and "__file__" in ast.unparse(node.value)):
            # Path(__file__)....parents[k] names path.parents[k]; it must not leave the plugin root
            if len(path.relative_to(root).parents) <= node.slice.value:
                out.append(f"{rel}:{node.lineno}: plugin-root path constant parents[{node.slice.value}] leaves the plugin root")
    return out


def text_problems(path: Path, root: Path = ROOT) -> list[str]:
    rel = path.relative_to(root).as_posix()
    out = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        for literal in QUOTED.findall(line):
            if LEFT_OUT_TEXT.search(literal):
                out.append(f"{rel}:{number}: path string into a left-out tree: {literal[:80]!r}")
            if _resolves_outside(path.parent, literal, root):
                out.append(f"{rel}:{number}: path string outside the plugin root: {literal[:80]!r}")
        if path.name in ("CMakeLists.txt", "sources.txt"):
            for word in re.findall(r"[\w./${}-]+", line):
                if LEFT_OUT_TEXT.search(word) or _resolves_outside(path.parent, word, root):
                    out.append(f"{rel}:{number}: path outside the shipped tree: {word[:80]!r}")
    return out


def problems(path: Path, root: Path = ROOT) -> list[str]:
    return python_problems(path, root) if path.suffix == ".py" else text_problems(path, root)


class ShippedCodeScan(unittest.TestCase):
    def test_every_listed_file_exists_and_is_shipped(self):
        for rel in SHIPPED:
            self.assertTrue((ROOT / rel).is_file(), rel)
            self.assertFalse(any(rel == p or rel.startswith(p + "/") for p in LEFT_OUT), rel)

    def test_the_task_s_shipped_code_has_no_link_to_left_out_trees(self):
        found = [p for rel in SHIPPED for p in problems(ROOT / rel)]
        self.assertEqual(found, [])

    def test_the_scan_sees_each_kind_of_problem(self):
        # FUP4-TESTS: the probes are written under a temporary root laid out like the plugin (same relative folders,
        # so parents[k] and ../ resolve as they would in the tree), never into the shared worktree: other modules that
        # scan the tree at the same time (test_constant_literals, test_check_layering) opened a probe that this test
        # had just removed (FileNotFoundError in shared Slurm run worktrees).
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR") or None) as folder:
            root = Path(folder).resolve()
            probe = root / "core" / "simulation" / "_probe_scan_g4sim_digi.py"
            probe.parent.mkdir(parents=True)
            cases = {"import tests.adapters.helper\n": "import tests",
                     "from tests.core import x\n": "from tests.core import",
                     "P = 'docs/dev/simulator-calibration/card.md'\n": "left-out tree",
                     "P = '../../../outside.txt'\n": "outside the plugin root",
                     "from pathlib import Path\nR = Path(__file__).resolve().parents[3]\n": "parents[3]"}
            for source, expected in cases.items():
                probe.write_text(source, encoding="utf-8")
                self.assertTrue(any(expected in p for p in problems(probe, root)), (source, problems(probe, root)))
            probe.write_text("P = 'core/simulation/digitize.py'\nR = __import__('pathlib').Path(__file__).parents[2]\n",
                             encoding="utf-8")
            self.assertEqual(problems(probe, root), [])
            cc = root / "adapters" / "geant4" / "assets" / "g4sim_digi" / "_probe_scan.cc"
            cc.parent.mkdir(parents=True)
            cc.write_text('const char* kPath = "adapters/geant4/tests/g4proto/x.cc";\n', encoding="utf-8")
            self.assertTrue(problems(cc, root))
            cc.write_text('const char* kName = "g4sim_digi";\n', encoding="utf-8")
            self.assertEqual(problems(cc, root), [])


if __name__ == "__main__":
    unittest.main()
