"""corpus.py on a synthetic trial: rows, card rows, images opened, graders' decision joined by finding id."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import corpus  # noqa: E402


def put(p, doc):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")


class Corpus(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        d = self.r / "out" / "q1__trial1"
        finding = {"id": "F1", "obligation_id": "ms-syst", "severity": "major", "claim": "c", "locator": {"material_id": "m.tex", "lines": "3"}}
        put(d / "store-export.json", {"commits": [{"objects": [{"id": "plan"}, {"id": "rec", "findings": [finding], "answers": [
            {"verdict": "violated", "finding_ids": ["F1"]}, {"verdict": "supported", "finding_ids": []}]}]}]})
        put(d / "record.json", {"status": "ok", "store_export": {"verify": "ok"}})
        put(d / "out" / "review-report.md", "x")
        put(d / "out" / "packets" / "a.json", {"figures": "fig.png"})
        lines = []
        for i, (path, shown) in enumerate((("/out/v/fig.png", "image"), ("/store/blobs/ab12", "image"), ("/case/no.png", "text"))):
            lines.append({"message": {"content": [{"type": "tool_use", "id": str(i), "name": "Read", "input": {"file_path": path}}]}})
            lines.append({"message": {"content": [{"type": "tool_result", "tool_use_id": str(i), "content": [{"type": shown}]}]}})
        put(d / "stream.jsonl", "".join(json.dumps(x) + "\n" for x in lines))
        put(self.r / "priv" / "q1" / "control.json", {})
        put(self.r / "priv" / "calibration-key" / "expected.json", {"verdicts": {"F1": "rejected"}})

    def grader(self, slot, verdict, calibration="rejected"):
        g = self.r / "grades" / "q1" / slot
        put(g / "record.json", {"status": "ok"})
        put(g / "out" / "calibration.json", {"verdicts": {"F1": calibration}})
        put(g / "out" / "adjudication.json", {"trials": {"trial1": {"defects": {}, "undetermined_named": False,
                                                                    "findings": {"F1": {"verdict": verdict, "severity": "minor", "defect": None}}}}})

    def run_it(self, *extra):
        with redirect_stdout(io.StringIO()) as o:
            code = corpus.main(["--outputs", str(self.r / "out"), "--private", str(self.r / "priv"), "--out", str(self.r / "c.jsonl"), *extra])
        return code, json.loads(o.getvalue()), [json.loads(x) for x in (self.r / "c.jsonl").read_text().splitlines()]

    def test_rows_and_facts(self):
        code, doc, rows = self.run_it()
        self.assertEqual((code, len(rows), rows[0]["card_row"], rows[0]["answer"], rows[0]["kind"]), (0, 1, "ms-syst", "violated", "control"))
        t = doc["trials"][0]
        self.assertEqual((t["images_opened"], t["packets_with_image_path"], t["answers"]), (["ab12", "fig.png"], 0, {"violated": 1, "supported": 1}))

    def test_isolation_and_interruptions_reach_the_trial_row(self):
        d = self.r / "out" / "q1__trial1"
        for n in ("interrupted-1", "infra-1"):
            put(self.r / "out" / f"q1__trial1.{n}" / "record.json", {})
        gate = {"mode": "api-only", "allowed": {"api.example:443": 2}, "allowed_hosts": ["api.example:443"]}
        for rec, want in (({}, False), ({"egress": gate}, True), ({"egress": gate, "token_leak": True}, False), ({"egress": {**gate, "allowed": {"x:443": 1}}}, False)):
            put(d / "record.json", {"status": "ok", "store_export": {"verify": "ok"}, **rec})
            self.run_it("--trials-out", str(self.r / "t.jsonl"))
            row = json.loads((self.r / "t.jsonl").read_text())
            self.assertEqual((row["isolated"], row["interruptions"]), (want, 2), rec)

    def test_verdict_needs_two_calibrated_graders(self):
        g = ("--grades", str(self.r / "grades"))
        self.grader("g1", "rejected")
        self.grader("g2", "rejected", calibration="matched")
        self.assertEqual(self.run_it(*g)[0], 3)
        self.grader("g2", "rejected")
        code, _, rows = self.run_it(*g)
        self.assertEqual((code, rows[0]["verdict"], rows[0]["how"]), (0, "rejected", "agree"))
        self.grader("g2", "valid-unplanted")
        self.assertEqual(self.run_it(*g)[0], 3)

    def test_queries_observations_and_verification_states(self):
        d = self.r / "out" / "q1__trial1"
        f = [{"id": f"F{i}", "obligation_id": "ms-syst", "severity": "major", "claim": "c"} for i in (1, 2, 3)]
        why = "Read all.\n[query: material] Which value of B entered?\n[query: minor] Which version?\n  [observation] Long sentence.\n[query] no flag\nsee [observation] inline"
        judge = [{"finding_id": x, "kind": "finding_assessment", "verdict": v} for x, v in (("F1", "supported"), ("F2", "refuted"))]
        put(d / "store-export.json", {"commits": [{"objects": [{"id": "rec", "findings": f, "answers": [{"id": "N1", "obligation_id": "ms-syst", "verdict": "violated", "finding_ids": ["F1", "F2", "F3"], "reasoning": why}]},
                                                                  {"id": "v", "type": "verification", "judgments": judge}]}]})
        put(d / "out" / "review-report.json", {"text": "Review report (target R2, achieved R1; R0-R3 = hep-review review tiers)"})
        put(d / "out" / "review-report.md", "**Achieved tier:** R1, in words of the session\n- finding F1: supported\n- finding F2: disputed\n- finding F3: candidate\n")
        put(d / "out" / "triage.json", {"rows": [{"row": "ms-blind", "decision": "not-applicable", "reason": "theory"}]})
        _, doc, rows = self.run_it("--trials-out", str(self.r / "t.jsonl"))
        got = {r["finding"]: (r["cls"], r["material_flag"], r["adoption"]) for r in rows}
        self.assertEqual(got, {"N1-i1": ("query", "material", "unverified"), "N1-i2": ("query", "minor", "unverified"), "N1-i3": ("observation", None, "unverified"), "N1-i4": ("query", "material", "unverified"),
                               "F1": ("finding", None, "verified"), "F2": ("finding", None, "not-adopted"), "F3": ("finding", None, "unverified")})
        t = json.loads((self.r / "t.jsonl").read_text())
        self.assertEqual((t["arm"], t["status"], t["tier"], t["triage"], t["images_shown"]), ("A", "ok", "R1", {"ms-blind": "not-applicable"}, 2))

    def test_two_arms_are_numbered_together_and_joined_only_in_the_trial_rows(self):
        import shutil
        for t in (1, 2, 3):
            for arm in "AB":
                if (arm, t) != ("B", 3):  # planned and never finished
                    shutil.copytree(self.r / "out/q1__trial1", self.r / arm / f"q1__trial{t}")
            put(self.r / "plan.json", {"plan": [{"case": "q1", "trial": x} for x in (1, 2, 3)]})
        r = self.r
        argv = ["--outputs", f"A={r / 'A'}", "--outputs", f"B={r / 'B'}", "--plan", f"A={r / 'plan.json'}", "--plan", f"B={r / 'plan.json'}", "--private", str(r / "priv"), "--out", str(r / "c.jsonl"), "--trials-out", str(r / "t.jsonl")]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(corpus.main(argv), 2)  # no seed
            self.assertEqual(corpus.main([*argv, "--seed", "s"]), 0)
        rows, trials = ([json.loads(x) for x in (r / n).read_text().splitlines()] for n in ("c.jsonl", "t.jsonl"))
        self.assertNotIn("arm", rows[0])
        self.assertEqual(sorted(t["trial"] for t in trials), [1, 2, 3, 4, 5, 6])
        lost = [t for t in trials if t["status"] == "failed"]
        self.assertEqual((len(lost), lost[0]["arm"]), (1, "B"))
        self.assertEqual({x["trial"] for x in rows}, set(range(1, 7)) - {lost[0]["trial"]})

    def test_markers_after_a_sentence_are_items_and_others_are_counted(self):
        import corpus as C
        found, loose = C.marked("Read all. [query: material] Which B? [observation] `x` is long.\nI wrote no [query: material] here.\n[observation] **bold** claim\n[observation]")
        self.assertEqual([(m[1] or m[3], m[4]) for m in found], [("query", "Which B?"), ("observation", "`x` is long."), ("observation", "**bold** claim")])
        self.assertEqual(loose, 2)

    def test_the_patterns_are_those_of_the_report(self):
        import corpus as C
        import importlib.util
        f = Path(C.__file__).resolve().parents[4] / "plugins/hep-research/skills/hep-review/scripts/hep_review_support/report_layers.py"
        spec = importlib.util.spec_from_file_location("report_layers", f)
        L = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(L)
        self.assertEqual([getattr(C, x).pattern for x in ("ITEM", "MARK", "AFTER_SENTENCE")], [getattr(L, x).pattern for x in ("ITEM", "MARK", "AFTER_SENTENCE")])

    def test_a_missing_vote_is_not_a_vote_against(self):
        import adjudicate as A
        def adj(**f):
            return {"trial1": {"defects": {}, "findings": {k: {"verdict": v, "defect": None, "severity": "minor"} for k, v in f.items()}, "undetermined_named": False}}
        got = A.decided({"g1": adj(), "g2": adj(b="rejected"), "g3": adj(a="rejected", b="valid-unplanted")}, [], False, per_item=True)[0]["trial1"]["findings"]
        self.assertEqual({k: v["verdict"] for k, v in got.items()}, {"a": "rejected", "b": "valid-unplanted"})
        alone = A.decided({"g1": adj(), "g2": adj(b="rejected")}, [], False, per_item=True)[0]["trial1"]["findings"]
        self.assertIsNone(alone["b"]["verdict"])

    def test_every_defect_class_of_the_catalogue_has_a_card_row(self):
        import mc_judged
        import mutate
        self.assertEqual(set(corpus.ROWS), set(mutate.NATURE) | set(mc_judged.NATURE))

    def test_card_rows(self):
        self.assertEqual([corpus.card_row(x) for x in ("ms-stat", "cit-Foo2020", "inf-x", "ms-statement")], ["ms-stat", "citation", "inf", "ms"])


if __name__ == "__main__":
    unittest.main()
