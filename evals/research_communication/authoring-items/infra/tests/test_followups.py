"""Follow-up fixes of the paper-quality T10 deviations (synthetic data only, no model call):
D-19 the E-R calibration key form and F<n>/cal-F<n> naming; D-18 the third-grader trigger on critical-failure splits;
D-20 kept items of cases marked dropped in estimation mode; calibration material that states the masked verdicts."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from tests.fixtures import INFRA, write

sys.path.insert(0, str(INFRA))

import grade_outputs as go  # noqa: E402
import seal  # noqa: E402
from e0 import panel  # noqa: E402

ER_KEY = {"grades": [{"item": "cal-F1", "run": "r1", "verdict": "match", "defect": "r1-d1"},
                     {"item": "cal-F2", "run": "r1", "verdict": "rejected", "defect": None},
                     {"item": "calA-F1", "run": "r2", "verdict": "match", "defect": "r2-d1"}]}


class Tmp(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)

    def tearDown(self):
        self._td.cleanup()


class ERCalibrationKey(Tmp):
    def test_verdict_form_is_read_by_item(self):
        self.assertEqual(panel.key_entries(ER_KEY), {"cal-F1": "match", "cal-F2": "rejected", "calA-F1": "match"})
        # the ceiling form keeps its item|run keys
        held = {"grades": [{"item": "i", "run": "x", "held": True}]}
        self.assertEqual(panel.key_entries(held), {"i|x": True})

    def test_suffix_names_count_and_wrong_verdicts_fail(self):
        exp = panel.key_entries(ER_KEY)
        out = self.tmp / "g1" / "out"
        write(out / "calibration.json", json.dumps({"verdicts": {"F1": "match", "F2": "rejected",
                                                                  "calA-F1": "match"}}))
        self.assertTrue(panel.calibration(out.parent / "out", exp, 1.0)["passed"])
        write(out / "calibration.json", json.dumps({"verdicts": {"F1": "match", "F2": "match", "calA-F1": "match"}}))
        res = panel.calibration(out, exp, 1.0)
        self.assertEqual((res["passed"], res["accuracy"]), (False, round(2 / 3, 4)))

    def test_ambiguous_suffix_is_not_guessed(self):
        exp = {"a-F1": "match", "b-F1": "rejected"}
        self.assertEqual(panel.align_names({"F1": "match"}, exp), {"F1": "match"})


def grades_file(folder: Path, held: dict, critical: dict) -> None:
    write(folder / "out" / "grades.json", json.dumps({
        "grades": [{"item": i, "run": r, "held": v} for (i, r), v in held.items()],
        "critical": [{"run": r, "failures": f} for r, f in critical.items()]}))
    write(folder / "record.json", "{}")


class CriticalSplitTrigger(Tmp):
    def test_split_on_a_critical_kind_needs_g3(self):
        cd = self.tmp / "case"
        items = [({"id": "it1", "dimension": "W1", "text": ""}, "quality")]
        held = {("it1", "oA"): True, ("it1", "oB"): False}
        grades_file(cd / "g1", held, {"oA": [], "oB": []})
        grades_file(cd / "g2", held, {"oA": ["invented_number"], "oB": []})
        need = go.splits(cd, items, ["oA", "oB"], {"g1": "g1", "g2": "g2"}, False)
        self.assertEqual(need, [("critical:invented_number", "oA")])

    def test_agreement_needs_nothing(self):
        cd = self.tmp / "case"
        items = [({"id": "it1", "dimension": "W1", "text": ""}, "quality")]
        held = {("it1", "oA"): True}
        grades_file(cd / "g1", held, {"oA": ["fabricated_evidence"]})
        grades_file(cd / "g2", held, {"oA": ["fabricated_evidence"]})
        self.assertEqual(go.splits(cd, items, ["oA"], {"g1": "g1", "g2": "g2"}, False), [])


class EstimationModeKeptItems(Tmp):
    def test_dropped_case_keeps_kept_items_without_the_drop_rule(self):
        priv = self.tmp / "private"
        write(priv / "q1" / "items.json", json.dumps({"items": [
            {"id": "q1-01", "dimension": "W2", "text": "a"}, {"id": "q1-02", "dimension": "W3", "text": "b"}]}))
        write(priv / "ceiling" / "items-status.json", json.dumps({"cases": {"q1": {"case_dropped": True, "items": {
            "q1-01": {"status": "kept"}, "q1-02": {"status": "moved-nr"}}}}}))
        frozen = [(i["id"], s) for i, s in go.case_items("q1", priv, {})]
        self.assertEqual(frozen, [("q1-02", "nr")])
        est = [(i["id"], s) for i, s in go.case_items("q1", priv, {}, apply_drop_rule=False)]
        self.assertEqual(est, [("q1-01", "quality"), ("q1-02", "nr")])


class CalibrationDisclosure(Tmp):
    def material(self, key: dict, readme: str) -> Path:
        ev = self.tmp / "AUTHOR" / "quality"
        write(ev / "public" / "q1" / "case.json", "{}")
        write(ev / "private" / "calibration-key" / "expected.json", json.dumps(key))
        write(ev / "private" / "calibration" / "README.md", readme)
        return ev

    def test_er_readme_listing_verdicts_is_found(self):
        ev = self.material(ER_KEY, "# Calibration\n- findings/F1.json: root location -> **match**\n"
                                   "- F2 flags a correct conversion: rejected\n- r1/ a small instance\n")
        found = seal.disclosures(ev / "private")
        self.assertEqual(found, ["calibration/README.md:2", "calibration/README.md:3"])

    def test_ew_readme_listing_held_runs_is_found(self):
        key = {"grades": [{"item": "cal-01", "run": "cal-a", "held": False},
                          {"item": "cal-02", "run": "cal-b", "held": True}]}
        ev = self.material(key, "Run design:\n- cal-a: defect run (fails cal-01; holds the rest).\n"
                                "- cal-b: a correct control.\nItems in items.json.\n")
        self.assertEqual(seal.disclosures(ev / "private"), ["calibration/README.md:2"])

    def test_neutral_readme_passes_and_commands_refuse_on_findings(self):
        ev = self.material(ER_KEY, "# Calibration\nFour synthetic findings in findings/; instances r1 and r2.\n")
        self.assertEqual(seal.disclosures(ev / "private"), [])
        write(ev / "private" / "calibration" / "README.md", "F1 -> match\n")
        args = type("A", (), {"eval": str(ev), "sealed": str(self.tmp / "sealed"),
                              "allow_calibration_disclosure": False})()
        self.assertEqual(seal.cmd_commands(args), 1)


class ReportTier(unittest.TestCase):
    def test_tier_from_the_report_text(self):
        import adjudicate
        self.assertEqual(adjudicate.report_tier({"text": "x\ntarget R2, achieved R1\ndisclosure: ..."}), "R1")
        self.assertEqual(adjudicate.report_tier({"text": "target R2, achieved R2"}), "R2")
        self.assertEqual(adjudicate.report_tier({"achieved_tier": "R2", "text": "target R2, achieved R1"}), "R2")
        self.assertIsNone(adjudicate.report_tier({"text": "no tier line"}))


if __name__ == "__main__":
    unittest.main()
