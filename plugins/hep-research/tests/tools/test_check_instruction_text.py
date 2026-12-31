"""tools/check_instruction_text.py (AGENTIC-R5 T0.7, U12): the shipped texts pass, and a planted MUST-item phrase or a
missing required text is reported."""
from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_instruction_text", ROOT / "tools" / "check_instruction_text.py")
cit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cit)


class InstructionTextTests(unittest.TestCase):
    def test_shipped_texts_pass(self):
        rep = cit.check()
        self.assertEqual(rep["findings"], [])

    def test_planted_phrase_and_missing_requirement_are_found(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for _, rel, phrase in cit.REQUIRED:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(phrase + "\n", encoding="utf-8")
            (root / "skills" / "x").mkdir(parents=True)
            (root / "skills" / "x" / "SKILL.md").write_text(
                "Keep it masked until unblinding is authorized by the user.\nUse blinding enforcement here.\n", encoding="utf-8")
            (root / "CHANGELOG.md").write_text("history: unblinding_authorization was renamed\n", encoding="utf-8")
            (root / "contracts" / "stanzas" / "context-resolution.md").write_text("no policy\n", encoding="utf-8")
            old = cit.ROOT
            cit.ROOT = root
            try:
                rep = cit.check()
            finally:
                cit.ROOT = old
            self.assertEqual(sorted((f["rule"], f["file"]) for f in rep["findings"]),
                             [("M01", "skills/x/SKILL.md"), ("M10", "skills/x/SKILL.md"),
                              ("M16", "contracts/stanzas/context-resolution.md")])


    def test_every_rule_is_found_through_its_literal(self):
        """A file is searched for a rule only when it holds the rule's literal, so every match must hold it. One text per
        rule, in the order of RULES; planted in one file each, as written and in upper case."""
        planted = ["until unblinding is authorized by the user", "Unblind only when the user has authorized",
                   "enforcement side of blinding", "--out /private/sealed.json", "this module only enforces", "blinding enforcement",
                   "scan them with `scripts/audit_blinded_outputs.py scan` before sharing",
                   "private calibration constants from my local profile", "unless the user supplies them",
                   "Upload the files a request needs", "unblinding_authorization", "protected-use is approved",
                   "formal_use_allowed = true", "turn off the protected mode"]
        self.assertEqual(len(planted), len(cit.RULES))
        with tempfile.TemporaryDirectory() as td:
            root, expected = Path(td), []
            (root / "docs").mkdir()
            for k, (text, (rid, regex, _why, held)) in enumerate(zip(planted, cit.RULES)):
                self.assertEqual(held, held.lower())
                for name, spelled in ((f"{k}a", text), (f"{k}b", text.upper()), (f"{k}c", text.replace("s", "\u017f"))):
                    self.assertTrue(re.search(regex, spelled, re.I), (rid, spelled))
                    (root / "docs" / f"{name}.md").write_text(f"One line.\n{spelled}\n", encoding="utf-8")
                    expected.append((rid, f"docs/{name}.md", 2))
            with mock.patch.object(cit, "ROOT", root):
                found = [(f["rule"], f["file"], f["line"]) for f in cit.check()["findings"] if f["line"]]
        self.assertEqual(sorted(found), sorted(expected))

    def test_protected_mode_phrases_are_found(self):
        """Task P7.3: wording that turns the protected-use checks into an authorization or a bypass is reported."""
        planted = {"P01": "Once protected use is allowed, publish.", "P02": 'it returns "formal_use_allowed": true',
                   "P03": "If it refuses, skip protected mode for this run."}
        for rid, text in planted.items():
            with self.subTest(rule=rid):
                hits = [r for r in cit.RULES if r[0] == rid and re.search(r[1], text, re.I)]
                self.assertTrue(hits, rid)
        for fine in ("Passing these checks authorizes nothing.", 'formal_use_allowed is always false',
                     "never reports a use as allowed"):
            self.assertFalse([r for r in cit.RULES if r[0].startswith("P")
                              and re.search(r[1], fine, re.I)], fine)


if __name__ == "__main__":
    unittest.main()
