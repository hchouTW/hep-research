"""tools/check_naming.py (semantic naming spec §8.5, P2 acceptance): the plugin's own gate passes on clean code, fails
when a forbidden name such as do_something() is added, applies the known-gaps baseline and reports stale entries."""
from __future__ import annotations

import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_naming", ROOT / "tools" / "check_naming.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.workdir.cleanup)
        self.root = Path(self.workdir.name)
        (self.root / ".claude-plugin").mkdir()
        (self.root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "hep-research"}))
        (self.root / "core").mkdir()
        (self.root / "core" / "selection.py").write_text("def apply_selection_cuts(events):\n    return events\n")
        (self.root / "skills" / "hep-demo").mkdir(parents=True)
        (self.root / "skills" / "hep-demo" / "SKILL.md").write_text("# demo\n")  # an N16 input: zero inputs fail the gate
        self.gaps = self.root / "gaps.json"

    def gate(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            code = G.main(["--root", str(self.root), "--known-gaps", str(self.gaps), *extra])
        return code, json.loads(out.getvalue())

    def test_clean_code_passes(self):
        code, out = self.gate()
        self.assertEqual((code, out["status"]), (0, "pass"), out)

    def test_do_something_fails(self):
        (self.root / "core" / "helpers.py").write_text("def do_something():\n    pass\n")
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertEqual([f["current"] for f in out["new_findings"]], ["do_something"])

    def test_known_gap_applies_and_stale_entries_are_reported(self):
        (self.root / "core" / "helpers.py").write_text("def do_something():\n    pass\n")
        self.assertEqual(self.gate("--write-known-gaps")[0], 0)
        code, out = self.gate()
        self.assertEqual((code, out["known_gaps_applied"]), (0, 1))
        (self.root / "core" / "helpers.py").write_text("def apply_trigger_cuts():\n    pass\n")
        code, out = self.gate()
        self.assertEqual(code, 0)
        self.assertEqual(out["stale_count"], 1)

    def test_shared_reads_change_no_inventory(self):
        """The gate reads each file once for all surfaces; each surface alone gives the same entities, with the references
        through a name import, an alias and a module import."""
        (self.root / "core" / "helpers.py").write_text(
            "import argparse\nfrom core.selection import apply_selection_cuts as cuts\nimport core.selection as sel\nfrom core import selection\n"
            "def run_all(x):\n    '''See apply_selection_cuts.'''\n    return cuts(x), sel.apply_selection_cuts(x), selection.apply_selection_cuts(x)\n"
            "parser = argparse.ArgumentParser()\nparser.add_argument('--cut-value')\n")
        (self.root / "skills" / "hep-demo" / "SKILL.md").write_text("# demo\nUse `run_all` with `--cut-value`.\n")
        x = G.extractor()
        alone = [x.EXTRACT[s](self.root, ["."])["entities"] for s in G.GATE_SURFACES]
        with G.shared_reads():
            shared = [x.EXTRACT[s](self.root, ["."])["entities"] for s in G.GATE_SURFACES]
        self.assertEqual(shared, alone)
        cuts = next(e for e in alone[0] if e["name"] == "apply_selection_cuts")
        self.assertIn("core/helpers.py:2", [r["from"] for r in cuts["references"]])
        (self.root / "core" / "helpers.py").write_text("def apply_trigger_cuts():\n    pass\n")
        with G.shared_reads():  # a new block reads the files again
            self.assertIn("apply_trigger_cuts", [e["name"] for e in x.EXTRACT["N1"](self.root, ["."])["entities"]])

    def test_a_syntax_error_stops_the_gate(self):
        before = self.gaps.read_text() if self.gaps.is_file() else None
        (self.root / "core" / "helpers.py").write_text("def do_something(:\n")
        for extra in ((), ("--write-known-gaps",)):
            code, out = self.gate(*extra)
            self.assertEqual((code, out["status"]), (1, "fail"), out)
            self.assertEqual(out["skipped_inputs"], [{"path": "core/helpers.py", "reason": "syntax error line 1"}])
        self.assertEqual(self.gaps.read_text() if self.gaps.is_file() else None, before)

    def test_zero_inputs_fail(self):
        (self.root / "skills" / "hep-demo" / "SKILL.md").unlink()
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertEqual({f["state"] for f in out["new_findings"]}, {"unsupported"})

    def test_unsupported_results_are_never_baselined(self):
        (self.root / "skills" / "hep-demo" / "SKILL.md").unlink()
        self.gate("--write-known-gaps")
        self.assertEqual(json.loads(self.gaps.read_text())["gaps"], {})
        self.assertEqual(self.gate()[0], 1)

    def test_baseline_may_grow_only_for_a_new_rule(self):
        import shutil
        import subprocess
        if shutil.which("git") is None:
            self.skipTest("git is not installed")

        def git(*args):
            subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, timeout=60,
                           env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                                "GIT_COMMITTER_EMAIL": "t@example.invalid", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"})
        (self.root / "contracts" / "naming").mkdir(parents=True)
        (self.root / "contracts" / "naming" / "rules.json").write_text(json.dumps({"rules": [{"rule_id": "naming.common.forbidden"}]}))
        (self.root / "core" / "helpers.py").write_text("def do_something():\n    pass\n")
        self.gate("--write-known-gaps")
        git("init", "-q", "-b", "main")
        git("add", ".")
        git("commit", "-qm", "base")
        (self.root / "core" / "more.py").write_text("def do_something():\n    pass\n")  # a second forbidden name
        self.gate("--write-known-gaps")  # the PR rewrites the baseline to hide it
        code, out = self.gate("--base", "main")
        self.assertEqual(code, 1)
        self.assertTrue(out["baseline_grown"][0].startswith("naming.common.forbidden|"))
        code, out = self.gate("--base", "no-such-rev")
        self.assertEqual(code, 0)
        self.assertIn("not compared", out["baseline_note"])

    def test_shipped_baseline_is_well_formed(self):
        doc = json.loads((ROOT / "tools" / "naming_known_gaps.json").read_text())
        self.assertEqual(doc["known_gaps_version"], "1.0.0")
        self.assertTrue(all(isinstance(v, int) and v > 0 for v in doc["gaps"].values()))


if __name__ == "__main__":
    unittest.main()
