"""T23: layering violation fixtures. Each case builds a minimal plugin tree in a temp directory
(so deliberate violations never sit inside the package) and checks file, line and rule."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from check_layering import check  # noqa: E402

OWNERS = {"modules": {"bootstrap": {"steward": "hep-computing"}}}


def tree(files: dict[str, str]) -> tempfile.TemporaryDirectory:
    td = tempfile.TemporaryDirectory()
    base = Path(td.name)
    defaults = {"core/__init__.py": "", "core/bootstrap.py": "import os\n", "core/OWNERS.json": json.dumps(OWNERS),
                "profiles/registry.json": json.dumps({"registry_version": "1.0.0", "profiles": []})}
    for rel, text in {**defaults, **files}.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return td


def with_profiles(*profs):
    files, entries = {}, []
    for pid, path, deps, ns in profs:
        files[f"profiles/{path}/profile.json"] = json.dumps({"id": pid, "depends_on": deps, "evidence_namespace": ns})
        entries.append({"id": pid, "kind": "experiment", "version": "1.0.0", "scope": "x", "path": path})
    files["profiles/registry.json"] = json.dumps({"registry_version": "1.0.0", "profiles": entries})
    return files


class LayeringTests(unittest.TestCase):
    def run_case(self, files):
        with tree(files) as td:
            return check(Path(td))

    def assertViolation(self, violations, rule, file, line=None):
        hits = [v for v in violations if v["rule"] == rule and v["file"] == file and (line is None or v["line"] == line)]
        self.assertTrue(hits, f"expected {rule} at {file}:{line}, got {violations}")

    def test_clean_tree(self):
        self.assertEqual(self.run_case({"skills/a/SKILL.md": "General method text.\n"}), [])

    def test_shipped_plugin_is_clean(self):
        self.assertEqual(check(ROOT), [])

    def test_core_imports_profile(self):
        v = self.run_case({"core/stats.py": "import math\nfrom profiles.experiments import ams\n",
                           "core/OWNERS.json": json.dumps({"modules": {"bootstrap": {}, "stats": {}}})})
        self.assertViolation(v, "direction", "core/stats.py", 2)

    def test_core_references_profile_path(self):
        v = self.run_case({"core/bootstrap.py": "P = 'profiles/experiments/x/index.md'\n"})
        self.assertViolation(v, "direction", "core/bootstrap.py", 1)

    def test_hard_coded_profile_id_in_skill_text(self):
        v = self.run_case({"skills/hep-measurement/SKILL.md": "# x\n\nAlways use experiment:ams-02 defaults.\n"})
        self.assertViolation(v, "hard-coded-profile-id", "skills/hep-measurement/SKILL.md", 3)

    def test_profile_path_in_skill_text(self):
        v = self.run_case({"skills/hep-measurement/scripts/s.py": '"""See <plugin root>/profiles/experiments/foo-1/index.md."""\n'})
        self.assertViolation(v, "hard-coded-profile-path", "skills/hep-measurement/scripts/s.py", 1)

    def test_experiment_name_in_skill_text(self):
        v = self.run_case({"skills/hep-measurement/SKILL.md": "line\nAMS-02 uses rigidity.\n"})
        self.assertViolation(v, "hard-coded-experiment-name", "skills/hep-measurement/SKILL.md", 2)

    def test_eic_and_epic_names_are_flagged(self):
        md = "intro\nePIC tracking uses silicon.\nEIC beams are polarized.\n"
        v = self.run_case({"skills/hep-measurement/SKILL.md": md})
        self.assertViolation(v, "hard-coded-experiment-name", "skills/hep-measurement/SKILL.md", 2)
        self.assertViolation(v, "hard-coded-experiment-name", "skills/hep-measurement/SKILL.md", 3)

    def test_nomad_outside_an_example_block_is_flagged(self):
        md = "# TRD\n\nNOMAD used a TRD with polypropylene foils.\n"
        v = self.run_case({"skills/hep-detector/references/trd.md": md})
        self.assertViolation(v, "hard-coded-experiment-name", "skills/hep-detector/references/trd.md", 3)
        self.assertIn("'NOMAD'", v[0]["message"])

    def test_nomad_inside_an_example_block_is_clean(self):
        md = "# TRD\n\n<!-- example: NOMAD -->\nNOMAD used a TRD with polypropylene foils.\n<!-- /example -->\n"
        py = "x = 1\n# example-begin\nNAME = 'NOMAD'\n# example-end\n"
        self.assertEqual(self.run_case({"skills/hep-detector/references/trd.md": md,
                                        "skills/hep-detector/scripts/s.py": py}), [])

    def test_added_experiment_names_are_flagged(self):
        names = ["OPERA", "ICARUS", "MINERvA", "KM3NeT", "ANTARES", "Borexino", "KamLAND", "Daya Bay", "GERDA",
                 "CREAM", "BESS", "Telescope Array", "ZEUS", "HERMES", "BESIII", "NA62", "CLAS12", "GlueX", "Mu2e",
                 "CBM", "CTAO", "H.E.S.S."]
        md = "intro\n" + "".join(f"{n} detail.\n" for n in names)
        v = self.run_case({"skills/a/SKILL.md": md})
        for i, n in enumerate(names):
            with self.subTest(name=n):
                self.assertViolation(v, "hard-coded-experiment-name", "skills/a/SKILL.md", i + 2)
        self.assertEqual(len(v), len(names), v)

    def test_names_of_g_names_are_flagged_outside_and_clean_inside_example_blocks(self):
        names = ["MicroBooNE", "HAWC", "LHAASO", "XENON1T"]
        md = "intro\n" + "".join(f"{n} detail.\n" for n in names)
        v = self.run_case({"skills/a/SKILL.md": md})
        for i, n in enumerate(names):
            with self.subTest(name=n):
                self.assertViolation(v, "hard-coded-experiment-name", "skills/a/SKILL.md", i + 2)
                self.assertTrue(any(f"'{n}'" in x["message"] for x in v), v)
        self.assertEqual(len(v), len(names), v)
        inside = "intro\n" + "".join(f"<!-- example: apparatus source -->{n} detail.<!-- /example -->\n" for n in names)
        self.assertEqual(self.run_case({"skills/a/SKILL.md": inside}), [])

    def test_multi_word_names_match_across_line_breaks_and_whitespace_runs(self):
        md = "intro\nthe Daya\nBay reactors; the Telescope  Array surface detector; Belle\n  II vertexing.\n"
        v = self.run_case({"skills/a/SKILL.md": md})
        found = {(x["line"], x["message"].split("'")[1]) for x in v}
        self.assertEqual(found, {(2, "Daya\nBay"), (3, "Telescope  Array"), (3, "Belle\n  II")}, v)

    def test_lowercase_or_embedded_words_are_not_experiment_names(self):
        md = "A nomad, an opera, cream cheese, the hermes code and a nomadic CREAMY NOMADS word.\n"
        self.assertEqual(self.run_case({"skills/a/SKILL.md": md}), [])

    def test_lowercase_epic_word_is_not_an_experiment_name(self):
        self.assertEqual(self.run_case({"skills/a/SKILL.md": "An epic derivation, not an experiment.\n"}), [])

    def test_example_block_is_whitelisted(self):
        md = "intro\n<!-- example: routing -->\n- AMS-02 flux -> experiment:ams-02\n<!-- /example -->\nend\n"
        py = "x = 1\n# example-begin\nID = 'experiment:ams-02'\n# example-end\n"
        self.assertEqual(self.run_case({"skills/a/SKILL.md": md, "skills/a/scripts/s.py": py}), [])

    def test_line_numbers_survive_example_blocks(self):
        md = "a\n<!-- example -->\nAMS\n<!-- /example -->\nCMS detail\n"
        v = self.run_case({"skills/a/SKILL.md": md})
        self.assertViolation(v, "hard-coded-experiment-name", "skills/a/SKILL.md", 5)

    def test_registered_namespace_in_core_code(self):
        files = with_profiles(("experiment:x-exp", "experiments/x-exp", [], "xex"))
        files["contracts/rules.py"] = "DEFAULT = 'xex:C017'\n"
        v = self.run_case(files)
        self.assertViolation(v, "hard-coded-namespace", "contracts/rules.py", 1)

    def test_skill_script_imports_other_skill(self):
        v = self.run_case({"skills/a/scripts/s.py": "from skills.b.scripts import t\n"})
        self.assertViolation(v, "direction", "skills/a/scripts/s.py", 1)

    def test_core_optional_dependency(self):
        v = self.run_case({"core/bootstrap.py": "import numpy\nimport torch\n"})
        self.assertViolation(v, "dependency", "core/bootstrap.py", 2)
        self.assertEqual(len([x for x in v if x["rule"] == "dependency"]), 1)

    def test_contracts_must_not_import_skills(self):
        v = self.run_case({"contracts/x.py": "import core\nimport skills.hep_theory\n"})
        self.assertViolation(v, "direction", "contracts/x.py", 2)

    def test_schema_requiring_collider_field(self):
        v = self.run_case({"contracts/schemas/m.json": json.dumps({"type": "object", "required": ["kind", "luminosity"]})})
        self.assertViolation(v, "schema-term", "contracts/schemas/m.json")

    def test_core_module_without_steward(self):
        v = self.run_case({"core/units.py": "import math\n"})
        self.assertViolation(v, "steward", "core/units.py")

    def test_core_relative_and_dynamic_imports_of_contracts(self):
        # T03: only absolute static imports were scanned, and any .py under a fixtures/ folder was skipped
        owners = json.dumps({"modules": {n: {"steward": "hep-computing"} for n in ("bootstrap", "x", "stats")}})
        cases = {"core/x.py": "from ..contracts import validate\n",
                 "core/stats/__init__.py": "import importlib\nM = importlib.import_module('contracts.validate')\n",
                 "core/stats/dyn.py": "C = __import__('contracts')\n",
                 "core/stats/fixtures/fx.py": "import contracts\n",
                 "core/stats/rel.py": "from ... import contracts\n"}
        for rel, code in cases.items():
            with self.subTest(file=rel):
                v = self.run_case({rel: code, "core/OWNERS.json": owners})
                hits = [x for x in v if x["rule"] == "direction" and x["file"] == rel]
                self.assertTrue(hits, f"expected a direction violation at {rel}, got {v}")
                self.assertIn("contracts", hits[0]["message"])

    def test_core_relative_imports_inside_core_are_clean(self):
        owners = json.dumps({"modules": {n: {"steward": "hep-computing"} for n in ("bootstrap", "stats")}})
        files = {"core/OWNERS.json": owners, "core/stats/__init__.py": "from . import fit\nfrom .fit import f\n",
                 "core/stats/fit.py": "from ..bootstrap import os\nimport importlib\nimportlib.import_module('core.bootstrap')\n",
                 "skills/a/scripts/s.py": "from . import t\nfrom .t import u\n", "skills/a/scripts/t.py": "u = 1\n"}
        self.assertEqual(self.run_case(files), [])

    def test_skill_relative_import_of_another_skill(self):
        v = self.run_case({"skills/a/scripts/s.py": "from ...b.scripts import t\n"})
        self.assertViolation(v, "direction", "skills/a/scripts/s.py", 1)

    def test_empty_or_placeholder_steward(self):
        # T04: only the presence of a key was checked, so steward '' or 'TBD' passed
        owners = {"modules": {"bootstrap": {"steward": "hep-computing"}, "units": {"steward": ""},
                              "tables": {"steward": "TBD"}, "misc": {}}}
        v = self.run_case({"core/OWNERS.json": json.dumps(owners), "core/units.py": "import math\n",
                           "core/tables.py": "import math\n", "core/misc.py": "import math\n"})
        for f in ("core/units.py", "core/tables.py", "core/misc.py"):
            self.assertViolation(v, "steward", f)
        self.assertEqual(len([x for x in v if x["rule"] == "steward"]), 3, v)

    def test_profile_reference_requires_depends_on(self):
        files = with_profiles(("experiment:a", "experiments/a", [], "a"), ("experiment:b", "experiments/b", [], "b"))
        files["profiles/experiments/a/index.md"] = "See profiles/experiments/b/index.md\n"
        v = self.run_case(files)
        self.assertViolation(v, "direction", "profiles/experiments/a/index.md", 1)
        files = with_profiles(("experiment:a", "experiments/a", ["experiment:b"], "a"), ("experiment:b", "experiments/b", [], "b"))
        files["profiles/experiments/a/index.md"] = "See profiles/experiments/b/index.md\n"
        self.assertEqual(self.run_case(files), [])


def handoffs(layers=(), entries=()):
    """tools/layering_handoffs.json of a fixture tree."""
    return {"tools/layering_handoffs.json": json.dumps({"layers": [dict(e) for e in layers],
                                                        "handoffs": [dict(e) for e in entries]})}


LOAD = "import importlib.util\nfrom pathlib import Path\n"
CROSS = (LOAD + "T = Path(__file__).resolve().parents[2] / 'b' / 'scripts' / 't.py'\n"
         "spec = importlib.util.spec_from_file_location('t', T)\n")
DECLARED = {"loader": "skills/a/scripts/s.py", "loaded": "skills/b/scripts/t.py", "rule": "path-load",
            "justification": "spec X Handoff (fixture)"}
LAYERS = ({"path": "core/stats/", "layer": "L0-L3", "source": "fixture"},
          {"path": "core/stats/cp.py", "layer": "L5", "source": "fixture"},
          {"path": "core/simcal/", "layer": "L4", "source": "fixture"},
          {"path": "skills/a/scripts/dom.py", "layer": "L5", "source": "fixture"},
          {"path": "skills/a/scripts/dom2.py", "layer": "L5", "source": "fixture"})
CORE_OWNERS = json.dumps({"modules": {n: {"steward": "hep-statistics"} for n in ("bootstrap", "stats", "simcal")}})


class PathLoadAndLayerTests(unittest.TestCase):
    """FUP4-LAYER (gate-4 condition 1 notes): loads by file path (importlib spec_from_file_location, runpy,
    subprocess runs of another component's script) and upward layer loads fail unless declared in
    tools/layering_handoffs.json; a declared entry that no longer matches a load fails as stale."""
    def run_case(self, files):
        with tree(files) as td:
            return check(Path(td))

    def has_violation(self, violations, rule, file, line=None):
        hits = [v for v in violations if v["rule"] == rule and v["file"] == file and (line is None or v["line"] == line)]
        self.assertTrue(hits, f"expected {rule} at {file}:{line}, got {violations}")

    def test_path_load_forms_of_another_component_are_flagged(self):
        # oracle: each fixture loads skills/b/scripts/t.py (or an adapter asset) at a known line
        cases = {
            "parents-join": (CROSS, 3, "skills/b/scripts/t.py"),
            "module-root-name": (LOAD + "ROOT = Path(__file__).resolve().parents[3]\n"
                                 "U = ROOT / 'adapters' / 'u' / 'assets' / 'u.py'\n"
                                 "spec = importlib.util.spec_from_file_location('u', U)\n", 4, "adapters/u/assets/u.py"),
            "subprocess-literal": ("import subprocess, sys\nfrom pathlib import Path\n"
                                   "PLUGIN = Path(__file__).resolve().parents[3]\n"
                                   "subprocess.run([sys.executable, str(PLUGIN / 'skills/b/scripts/t.py')])\n", 4,
                                   "skills/b/scripts/t.py"),
            "relative-string-to-subprocess": ("import subprocess, sys\nREL = 'skills/b/scripts/t.py'\n"
                                              "subprocess.check_output([sys.executable, REL])\n", 3,
                                              "skills/b/scripts/t.py"),
            "runpy": ("import runpy\nfrom pathlib import Path\n"
                      "runpy.run_path(str(Path(__file__).parent.parent.parent / 'b' / 'scripts' / 't.py'))\n", 3,
                      "skills/b/scripts/t.py"),
            "joinpath": (LOAD + "T = Path(__file__).resolve().parents[2].joinpath('b', 'scripts', 't.py')\n", 3,
                         "skills/b/scripts/t.py"),
        }
        for name, (code, line, target) in cases.items():
            with self.subTest(case=name):
                v = self.run_case({"skills/a/scripts/s.py": code, "skills/b/scripts/t.py": "X = 1\n",
                                   "adapters/u/assets/u.py": "X = 1\n"})
                hits = [x for x in v if x["rule"] == "path-load"]
                self.assertEqual([(x["file"], x["line"]) for x in hits], [("skills/a/scripts/s.py", line)], v)
                self.assertIn(target, hits[0]["message"])

    def test_core_and_adapter_path_loads_of_skills_are_flagged(self):
        files = {"core/OWNERS.json": CORE_OWNERS, "core/stats/__init__.py": "",
                 "core/stats/x.py": LOAD + "S = Path(__file__).resolve().parents[2] / 'skills' / 'b' / 'scripts' / 't.py'\n",
                 "adapters/u/assets/u.py": LOAD + "S = Path(__file__).resolve().parents[3] / 'skills' / 'b' / 'scripts' / 't.py'\n",
                 "skills/b/scripts/t.py": "X = 1\n"}
        v = self.run_case(files)
        self.has_violation(v, "path-load", "core/stats/x.py", 3)
        self.has_violation(v, "path-load", "adapters/u/assets/u.py", 3)

    def test_own_component_and_lower_component_loads_are_clean(self):
        files = {"skills/a/scripts/s.py": LOAD + "E = Path(__file__).with_name('e.py')\n"
                 "C = Path(__file__).resolve().parents[3] / 'core' / 'bootstrap.py'\n"
                 "spec = importlib.util.spec_from_file_location('e', E)\n",
                 "skills/a/scripts/e.py": "X = 1\n"}
        self.assertEqual(self.run_case(files), [])

    def test_text_names_missing_files_and_other_folders_are_not_loads(self):
        files = {"skills/a/scripts/s.py": '"""Uses skills/b/scripts/t.py through its JSON output."""\n'
                 "import subprocess\nREGISTRY = [{'entry': 'skills/b/scripts/t.py', 'owner': 'b'}]\n"
                 "def f():\n    'skills/b/scripts/t.py'\n    subprocess.run(['skills/b/scripts/missing.py'])\n"
                 "    raise ValueError('run skills/b/scripts/t.py first')\n",
                 "docs/dev/x.py": "from pathlib import Path\nP = Path(__file__).parents[2] / 'skills' / 'b' / 'scripts' / 't.py'\n",
                 "adapters/u/tests/t_x.py": "from pathlib import Path\nP = Path(__file__).parents[3] / 'skills' / 'b' / 'scripts' / 't.py'\n",
                 "skills/b/scripts/t.py": "X = 1\n",
                 "tools/x.py": "P = 'skills/b/scripts/t.py'\n", "tests/x.py": "P = 'skills/b/scripts/t.py'\n"}
        self.assertEqual(self.run_case(files), [])

    def test_declared_handoff_passes_and_stale_entries_fail(self):
        base = {"skills/a/scripts/s.py": CROSS, "skills/b/scripts/t.py": "X = 1\n"}
        self.assertEqual(self.run_case({**base, **handoffs(entries=[DECLARED])}), [])
        # the load is gone: the entry is stale
        v = self.run_case({**base, "skills/a/scripts/s.py": "X = 2\n", **handoffs(entries=[DECLARED])})
        self.has_violation(v, "stale-handoff", "tools/layering_handoffs.json")
        # the loaded file is gone
        v = self.run_case({"skills/a/scripts/s.py": CROSS, **handoffs(entries=[DECLARED])})
        self.has_violation(v, "stale-handoff", "tools/layering_handoffs.json")
        # declared under another rule: the load is not covered and the entry is stale
        v = self.run_case({**base, **handoffs(entries=[{**DECLARED, "rule": "domain-reuse"}])})
        self.has_violation(v, "path-load", "skills/a/scripts/s.py", 3)
        self.has_violation(v, "stale-handoff", "tools/layering_handoffs.json")

    def test_malformed_handoff_entries_fail(self):
        base = {"skills/a/scripts/s.py": CROSS, "skills/b/scripts/t.py": "X = 1\n"}
        for name, entries in {"no-justification": [{**DECLARED, "justification": " "}],
                              "unknown-rule": [DECLARED, {**DECLARED, "rule": "anything"}],
                              "duplicate": [DECLARED, dict(DECLARED)],
                              "missing-key": [DECLARED, {"loader": DECLARED["loader"], "rule": "path-load",
                                                         "justification": "x"}]}.items():
            with self.subTest(case=name):
                v = self.run_case({**base, **handoffs(entries=entries)})
                self.has_violation(v, "handoff-entry", "tools/layering_handoffs.json")
        v = self.run_case({**base, "tools/layering_handoffs.json": "{not json"})
        self.has_violation(v, "handoff-entry", "tools/layering_handoffs.json")
        v = self.run_case({**base, **handoffs(layers=[{"path": "core/stats/", "layer": "L7", "source": "x"}],
                                              entries=[DECLARED])})
        self.has_violation(v, "handoff-entry", "tools/layering_handoffs.json")

    def test_upward_layer_imports_fail_unless_declared(self):
        files = {"core/OWNERS.json": CORE_OWNERS, "core/stats/__init__.py": "", "core/simcal/__init__.py": "",
                 "core/simcal/design.py": "X = 1\n", "core/stats/cp.py": "X = 1\n",
                 "core/stats/me.py": "import math\n\n\ndef f():\n    from core.simcal import design\n    return design\n",
                 "core/stats/fit.py": "from core.stats import cp\nimport core.stats.toys\n", "core/stats/toys.py": "X = 1\n",
                 "core/simcal/eng.py": "from core.stats import fit\n"}
        v = self.run_case({**files, **handoffs(layers=LAYERS)})
        self.has_violation(v, "upward-layer", "core/stats/me.py", 5)
        self.has_violation(v, "upward-layer", "core/stats/fit.py", 1)   # L0-L3 -> L5 through 'from pkg import mod'
        self.assertEqual(sorted((x["file"], x["line"]) for x in v),
                         [("core/stats/fit.py", 1), ("core/stats/me.py", 5)], v)   # L4 -> L0-L3 is downward
        entry = {"loader": "core/stats/me.py", "loaded": "core/simcal/design.py", "rule": "upward-layer",
                 "justification": "fixture"}
        v = self.run_case({**files, **handoffs(layers=LAYERS, entries=[entry])})
        self.assertEqual([(x["file"], x["rule"]) for x in v], [("core/stats/fit.py", "upward-layer")], v)

    def test_upward_layer_path_load_fails(self):
        files = {"core/OWNERS.json": CORE_OWNERS, "core/stats/__init__.py": "", "core/simcal/__init__.py": "",
                 "core/simcal/design.py": "X = 1\n",
                 "core/stats/me.py": LOAD + "D = Path(__file__).resolve().parents[1] / 'simcal' / 'design.py'\n"}
        v = self.run_case({**files, **handoffs(layers=LAYERS)})
        self.has_violation(v, "upward-layer", "core/stats/me.py", 3)

    def test_domain_to_domain_reuse_fails_unless_declared(self):
        files = {"core/OWNERS.json": CORE_OWNERS, "core/stats/__init__.py": "", "core/stats/cp.py": "X = 1\n",
                 "core/simcal/__init__.py": "", "core/simcal/design.py": "X = 1\n",
                 "skills/a/scripts/dom.py": "import importlib\n\n\ndef _import(name):\n    return importlib.import_module(name)\n\n\n"
                                            "cp = _import('core.stats.cp')\nfrom core.simcal import design\n",
                 "skills/a/scripts/dom2.py": LOAD + "D = Path(__file__).with_name('dom.py')\n"}
        v = self.run_case({**files, **handoffs(layers=LAYERS)})
        self.assertEqual(sorted((x["file"], x["line"], x["rule"]) for x in v),
                         [("skills/a/scripts/dom.py", 8, "domain-reuse"),
                          ("skills/a/scripts/dom2.py", 3, "domain-reuse")], v)   # L5 -> L4 is allowed
        entries = [{"loader": "skills/a/scripts/dom.py", "loaded": "core/stats/cp.py", "rule": "domain-reuse",
                    "justification": "fixture"},
                   {"loader": "skills/a/scripts/dom2.py", "loaded": "skills/a/scripts/dom.py", "rule": "domain-reuse",
                    "justification": "fixture"}]
        self.assertEqual(self.run_case({**files, **handoffs(layers=LAYERS, entries=entries)}), [])

    def test_import_helpers_with_internal_names_are_scanned(self):
        v = self.run_case({"skills/a/scripts/s.py": "def _plugin_import(n):\n    return n\n\n\nm = _plugin_import('skills.b.scripts.t')\n"
                                                    "o = _plugin_import('json')\n"})
        self.assertEqual([(x["file"], x["line"], x["rule"]) for x in v], [("skills/a/scripts/s.py", 5, "direction")], v)


class SysPathAndImportedRootTests(unittest.TestCase):
    """Step-8 review r1 of FUP4-LAYER: B1 bare imports through sys.path folders (the file's own folder, or one added by
    sys.path.insert / append), B2 path roots imported from another plugin module, N3 one adapter is one tool."""
    run_case = PathLoadAndLayerTests.run_case
    has_violation = PathLoadAndLayerTests.has_violation

    def test_bare_import_through_an_inserted_folder_of_another_skill(self):
        code = ("import sys\nfrom pathlib import Path\nHERE = Path(__file__).resolve().parent\n"
                "sys.path.insert(0, str(HERE.parents[1] / 'b' / 'scripts'))\n\n\ndef f():\n    import t\n    return t\n")
        v = self.run_case({"skills/a/scripts/s.py": code, "skills/b/scripts/t.py": "X = 1\n"})
        self.assertEqual([(x["file"], x["line"], x["rule"], x["loaded"]) for x in v],
                         [("skills/a/scripts/s.py", 8, "path-load", "skills/b/scripts/t.py")], v)

    def test_bare_sibling_import_follows_the_layer_rules(self):
        files = {"skills/a/scripts/low.py": "import sys\nfrom pathlib import Path\n"
                 "sys.path.insert(0, str(Path(__file__).resolve().parent))\nimport dom  # noqa: E402\n",
                 "skills/a/scripts/dom.py": "X = 1\n", "skills/a/scripts/dom2.py": "from dom import X\n"}
        layers = LAYERS + ({"path": "skills/a/scripts/low.py", "layer": "L1", "source": "fixture"},)
        v = self.run_case({**files, **handoffs(layers=layers)})
        self.assertEqual(sorted((x["file"], x["line"], x["rule"]) for x in v),
                         [("skills/a/scripts/dom2.py", 1, "domain-reuse"),     # own folder: a script run directly
                          ("skills/a/scripts/low.py", 4, "upward-layer")], v)

    def test_stdlib_third_party_and_unresolved_bare_imports_are_clean(self):
        files = {"skills/a/scripts/s.py": "import sys\nimport json\nimport numpy\nimport not_a_plugin_file\n"
                 "sys.path.insert(0, '/somewhere/else')\nimport elsewhere\n", "skills/a/scripts/json.py": "X = 1\n"}
        self.assertEqual(self.run_case(files), [])

    def test_path_root_imported_from_another_module(self):
        files = {"adapters/g/assets/common.py": "from pathlib import Path\nPLUGIN = Path(__file__).resolve().parents[3]\n",
                 "adapters/g/assets/run.py": "import subprocess, sys\nfrom pathlib import Path\n"
                 "sys.path.insert(0, str(Path(__file__).resolve().parent))\nfrom common import PLUGIN as P  # noqa\n"
                 "B = P / 'skills' / 'b' / 'scripts' / 't.py'\nsubprocess.run([sys.executable, str(B)])\n",
                 "skills/b/scripts/t.py": "X = 1\n"}
        v = self.run_case(files)
        self.assertEqual([(x["file"], x["line"], x["rule"]) for x in v],
                         [("adapters/g/assets/run.py", 5, "path-load"), ("adapters/g/assets/run.py", 6, "path-load")], v)

    def test_path_root_bound_in_a_module_level_try_block(self):
        code = ("import importlib.util\nfrom pathlib import Path\ntry:\n    ROOT = Path(__file__).resolve().parents[3]\n"
                "except OSError:\n    ROOT = None\nT = ROOT / 'skills' / 'b' / 'scripts' / 't.py'\n")
        v = self.run_case({"skills/a/scripts/s.py": code, "skills/b/scripts/t.py": "X = 1\n"})
        self.has_violation(v, "path-load", "skills/a/scripts/s.py", 7)

    def test_files_of_one_adapter_are_one_tool(self):
        files = {"adapters/cr/assets/run.py": "X = 1\n", "adapters/cr/assets/provider.py": "import run\n",
                 "adapters/dr/assets/other.py": "import sys\nfrom pathlib import Path\n"
                 "sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'cr' / 'assets'))\nimport run\n"}
        layers = ({"path": "adapters/cr/", "layer": "L5", "source": "fixture"},
                  {"path": "adapters/dr/", "layer": "L5", "source": "fixture"})
        v = self.run_case({**files, **handoffs(layers=layers)})
        # inside one adapter: clean; another adapter: the component rule and the domain rule both apply
        self.assertEqual(sorted((x["file"], x["rule"]) for x in v),
                         [("adapters/dr/assets/other.py", "domain-reuse"), ("adapters/dr/assets/other.py", "path-load")], v)


class ShippedHandoffs(unittest.TestCase):
    """The real tree: every load that the declarations cover is found by the scan (oracle: the undeclared scan of the
    plugin finds exactly the declared pairs), the gate-4 flags are declared, and MOD-8's L1 module no longer loads L4."""

    @classmethod
    def setUpClass(cls):
        import check_layering as cl
        cls.decl = json.loads((ROOT / "tools" / "layering_handoffs.json").read_text())
        cls.undeclared = cl.check(ROOT, declarations={"layers": cls.decl["layers"], "handoffs": []})

    def pairs(self):
        return {(e["loader"], e["loaded"], e["rule"]) for e in self.decl["handoffs"]}

    def test_undeclared_scan_finds_exactly_the_declared_pairs(self):
        found = {(v["file"], v["loaded"], v["rule"]) for v in self.undeclared}
        self.assertTrue(all("loaded" in v for v in self.undeclared), self.undeclared)
        self.assertEqual(found, self.pairs())

    def test_gate4_flags_are_declared_with_a_justification(self):
        s = "skills/hep-statistics/scripts/"
        for pair in [(s + "state_space.py", "core/stats/change_point.py", "domain-reuse"),                    # N1
                     (s + "oscillation_stats.py", "skills/hep-theory/scripts/neutrino_oscillation.py", "path-load"),  # N2
                     (s + "amplitude_and_angular.py", "adapters/unbinned-fit/assets/unbinned_fit.py", "path-load"),  # N3
                     (s + "point_source.py", s + "sky_anisotropy.py", "domain-reuse"),                             # F1
                     (s + "propagation_fit.py", "skills/hep-measurement/scripts/solar_modulation_force_field.py",
                      "path-load"),                                                                                # F5
                     (s + "propagation_fit.py", "skills/hep-measurement/scripts/solar_modulation_models.py",
                      "path-load"),
                     # step-8 review r1, B1 (sys.path folders) and B2 (imported path root)
                     (s + "modulation_series_fit.py", "skills/hep-measurement/scripts/solar_modulation_models.py",
                      "path-load"),
                     (s + "modulation_series_fit.py", s + "propagation_fit.py", "domain-reuse"),
                     (s + "covariance_fit.py", s + "degeneracy.py", "upward-layer"),
                     ("adapters/geant4/assets/geant4_run.py", "skills/hep-detector/scripts/geant4_benchmarks.py",
                      "path-load")]:
            with self.subTest(pair=pair):
                self.assertIn(pair, self.pairs())
        for e in self.decl["handoffs"]:
            self.assertGreater(len(e["justification"].strip()), 20, e)

    def test_matrix_element_has_no_upward_load(self):
        # N4: core/stats/matrix_element.py (L1 part of MOD-8) imported core.simcal.design (L4)
        self.assertFalse([v for v in self.undeclared if v["file"] == "core/stats/matrix_element.py"], self.undeclared)
        self.assertNotIn("core/stats/matrix_element.py", {e["loader"] for e in self.decl["handoffs"]})


if __name__ == "__main__":
    unittest.main()
