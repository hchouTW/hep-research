"""CHK-AT-09-06 evidence: the docstring names the config keys of the g4sim field-propagation and material-definition
benchmarks, and the scope-keys usage line names --ir.

evaluate_detector routes a benchmark with g4sim true to bench_field_g4sim or bench_material_g4sim, which read config
keys (ir, primaries, field_tesla; probe, cells, scorer, detector) that the docstring's key list never named; the
scope-keys usage line omitted --ir, which the parser accepts. A config written from the docstring alone was refused
(KeyError, exit 2).

Oracle: the code's own reads, taken from the source text by ast (every b["key"] and b.get("key") in the two g4sim
functions) and the options the scope-keys subparser registers (read from the source by ast, not by running the
parser); the expected strings are not computed by the module. Negative control: the docstring's element_spec lines
alone do not name ir, primaries or probe.
"""
import ast
import re
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "geant4_benchmarks.py"
TREE = ast.parse(SCRIPT.read_text(encoding="utf-8"))
DOC = ast.get_docstring(TREE, clean=False)


def _config_reads(function_name):
    node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == function_name)
    keys = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Subscript) and isinstance(sub.value, ast.Name) and sub.value.id == "b":
            if isinstance(sub.slice, ast.Constant):
                keys.add(sub.slice.value)
        if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and sub.func.attr == "get"
                and isinstance(sub.func.value, ast.Name) and sub.func.value.id == "b" and sub.args
                and isinstance(sub.args[0], ast.Constant)):
            keys.add(sub.args[0].value)
    return keys


def _listed(key):
    """key as an item of the key list: after the entry label, a comma or a semicolon, before '(', ',', ';' or the end
    (a word in a description, such as 'the effective-config probe', does not count)."""
    return rf"(?:\) |, |; ){re.escape(key)}(?: \(|,|;|$)"


def _entry(label):
    """The docstring's key-list entry that starts with label, with its continuation lines, whitespace collapsed."""
    lines = DOC.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip().startswith(label))
    out = [lines[start]]
    for line in lines[start + 1:]:
        if not line.startswith("                           "):
            break
        out.append(line)
    return " ".join(" ".join(out).split())


def _scope_keys_options():
    main = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    for sub in ast.walk(main):
        if isinstance(sub, ast.For) and isinstance(sub.iter, ast.Tuple):
            names = [e.value for e in sub.iter.elts if isinstance(e, ast.Constant)]
            if "--element-spec" in names:
                return names
    raise AssertionError("scope-keys options not found")


class G4simKeysAreDocumented(unittest.TestCase):
    def test_field_propagation_g4sim_keys(self):
        reads = _config_reads("bench_field_g4sim")
        self.assertTrue({"ir", "primaries", "crossings", "field_tesla", "tolerance_um"} <= reads, reads)
        entry = _entry("field-propagation (g4sim: true)")
        for key in sorted(reads):
            with self.subTest(key=key):
                self.assertRegex(entry, _listed(key))

    def test_material_definition_g4sim_keys(self):
        reads = _config_reads("bench_material_g4sim")
        self.assertTrue({"geometry", "probe", "cells", "scorer", "detector", "tolerance_relative"} <= reads, reads)
        entry = _entry("material-definition (g4sim: true)")
        for key in sorted(reads):
            with self.subTest(key=key):
                self.assertRegex(entry, _listed(key))

    def test_scope_keys_usage_names_every_option(self):
        usage = " ".join(DOC[DOC.index("geant4_benchmarks.py scope-keys"):].split("geant4_benchmarks.py reference")[0]
                         .split())
        for option in _scope_keys_options():
            with self.subTest(option=option):
                self.assertIn(f"[{option} ", usage)

    def test_negative_control_element_spec_entries_lack_the_g4sim_keys(self):
        entry = _entry("field-propagation        element_spec") + " " + _entry("material-definition      element_spec")
        for key in ("ir", "primaries", "probe"):
            with self.subTest(key=key):
                self.assertNotRegex(entry, rf"(?<![\w-]){key}(?![\w-])")


if __name__ == "__main__":
    unittest.main()
