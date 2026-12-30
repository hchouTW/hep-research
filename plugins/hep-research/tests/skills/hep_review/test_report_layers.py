"""The human-readable layers of a report: classes, their order, and what was not adopted (workflow-and-tiers.md)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_coordinator import C, F, K, Base, submission  # noqa: E402
from hep_review_support import report_layers as L  # noqa: E402
from test_verification import FINDING, VerifierBase  # noqa: E402

REASONING = ("Checked section 3.\n[query: material] Which data set fixes the scale?\n[query: minor] Which tune?\n"
             "[observation] Figure 2 is hard to read.\nThe [observation] inside a line is prose.")
TRIAGE = {"rows": [{"row": "ms-syst", "decision": "applies", "reason": "quotes a total"},
                   {"row": "ms-blind", "decision": "not-applicable", "reason": "no data are analysed"},
                   {"row": "ms-open", "decision": "covered-elsewhere", "reason": "data record supplied"}]}


def answer(aid, outcome, findings=()):
    body = json.loads(submission(aid, outcome=outcome, findings=findings))
    body["answers"][0]["reasoning"] = REASONING
    return json.dumps(body).encode()


class Layers(Base):
    def text(self, **kw):
        return self.report(**kw)["text"]

    def test_order_counts_and_original_text(self):
        self.seed()
        minor = FINDING | {"severity": "minor", "claim": "rounding differs"}
        self.review("rev-1", lambda a: answer(a, "violated", [minor, FINDING]))
        text = self.text(triage=TRIAGE)
        order = ["Major findings, verified: 0", "Major findings, not verified: 1", "zero off-diagonal",
                 "Material queries: 1", "Which data set fixes the scale?", "Minor findings: 1", "rounding differs",
                 "Minor queries: 1", "Which tune?", "Observations: 1", "Figure 2 is hard to read.",
                 "Not adopted after verification: 0", "Card rows: 1 applied, 1 not applicable, 1 covered elsewhere",
                 "ms-blind: not applicable (no data are analysed)", "hep-review checkpoint:"]
        at = [text.find(x) for x in order]
        self.assertNotIn(-1, at, list(zip(order, at)))
        self.assertEqual(at, sorted(at))

    def test_layer_1_is_the_same_with_and_without_triage(self):
        self.seed()
        self.review("rev-1", lambda a: answer(a, "supported"))
        a, b = self.report(), self.report(triage=TRIAGE)
        self.assertEqual(a["layer1"], b["layer1"])
        self.assertIn("Card rows: no triage was recorded", a["text"])

    def test_marked_items_are_found_or_counted(self):
        text = "- [query: material] a?\n1. [Observation] b\n**[query: material]** c?\n[query] d?\n[query: material]\n[observation] e\nso [query: material] f?"
        self.assertEqual(L.items_in(text), [("query: material", "a?"), ("observation", "b"), ("query: material", "c?"), ("query: material", "d?"), ("observation", "e")])
        self.seed()
        self.review("rev-1", lambda a: answer(a, "undetermined"))
        self.assertIn("Marked text inside a sentence, not listed above; read the reasoning of: O1", self.text())

    def test_missing_inputs_and_points_outside_the_plan_are_printed(self):
        self.seed()

        def body(a):
            doc = json.loads(answer(a, "supported"))
            doc["answers"][0]["missing_inputs"], doc["suggested_obligations"] = ["the calibration\nMinor findings: 0"], ["the title says stable"]
            return json.dumps(doc).encode()
        self.review("rev-1", body)
        text = self.text()
        self.assertIn("Missing inputs: 1\n- [O1] the calibration Minor findings: 0\nRaised outside the plan: 1\n- the title says stable", text)
        self.assertIn("Answered supported although a material query is open: O1", text)

    def test_two_reviewers_who_disagree_leave_an_open_major_finding(self):
        self.seed()
        self.review("rev-1", lambda a: answer(a, "violated", [FINDING]))
        self.review("rev-2", lambda a: answer(a, "supported"))
        text = self.text()
        self.assertIn("state: disputed", text.split("Major findings, not verified: 1")[1].split("Material queries")[0])
        self.assertIn("Not adopted after verification: 0", text)

    def test_a_finding_without_severity_is_not_filed_as_minor(self):
        self.seed()
        self.review("rev-1", lambda a: answer(a, "violated", [{k: v for k, v in FINDING.items() if k != "severity"}]))
        self.assertIn("Major findings, not verified: 1", self.text())

    def test_a_review_without_a_plan_still_reports_its_input_error(self):
        C.append(self.s, self.session, [F.intent()], "op-1")
        out = self.report()
        self.assertIn("input_error", out["layer1"])
        self.assertIn("input-error", out["text"])
        self.assertNotIn("Major findings", out["text"])

    def test_bad_triage_is_refused(self):
        self.seed()
        for bad in ({"rows": [{"row": "ms-syst", "decision": "skipped", "reason": "x"}]}, {"rows": "x"}, [],
                    {"rows": [{"row": "ms-syst", "decision": "not-applicable", "reason": " "}]},
                    {"rows": [TRIAGE["rows"][0], TRIAGE["rows"][0]]}):
            with self.subTest(bad), self.assertRaises(ValueError):
                self.report(triage=bad)

    def test_packet_states_the_classes(self):
        text = K.packet_text({"assignment_id": "a", "obligations": [], "materials": [], "drop": "d/s.json"})
        for x in ("[query: material]", "[observation]", "only the authors can answer", "do not move it to another class", "An absence is a finding", "Read tool",
                  "never judge a figure from its caption"):
            self.assertIn(x, text)
        self.assertNotIn("[query: minor]", text)  # still read from older records, no longer asked for


class NotAdopted(VerifierBase):
    def test_rejected_and_confirmed_findings_are_shown_apart(self):
        fid = self.violated()
        self.verify([{"finding_id": fid, "verdict": "refuted", "reason": "line 14 gives it"}])
        text = self.report()["text"]
        shown = text.split("Not adopted after verification: 1")[1]
        self.assertIn("zero off-diagonal", shown)
        self.assertIn("refuted: line 14 gives it", shown)
        self.assertIn("Major findings, not verified: 0", text)

    def test_a_quarantined_ruling_and_one_by_an_author_do_not_verify(self):
        fid = self.violated()
        for kw in ({"declared": "0" * 64}, {"actor": "author-a"}):
            with self.subTest(kw):
                self.verify([{"finding_id": fid, "verdict": "supported", "reason": "Correction: x"}], **kw)
                text = self.report()["text"]
                self.assertIn("Major findings, verified: 0", text)
                self.assertNotIn("Correction: x", text)

    def test_a_refuted_positive_answer_is_listed_and_withholds_the_summary(self):
        nid = self.review("rev-1", lambda a: submission(a))[1]["answers"][0]["id"]
        self.verify([{"answer_id": nid, "verdict": "refuted", "reason": "the sum is 41, not 42"}])
        self.verify([{"answer_id": nid, "verdict": "supported", "reason": "redone"}], actor="ver-2")
        out = self.report()
        self.assertIn(f"Checks without a finding that a verifier refuted: 1\n- {nid} [O1] answered supported; refuted: the sum is 41, not 42", out["text"])
        self.assertIn("unjudged_conflict", {x["kind"] for x in out["layer1"]["open_reasons"]})
        self.assertNotIn("no still-valid defect", out["text"])

    def test_confirmed_finding_is_listed_as_verified(self):
        self.verify([{"finding_id": self.violated(), "verdict": "supported", "reason": "x"}])
        self.assertIn("Major findings, verified: 1", self.report()["text"])


if __name__ == "__main__":
    unittest.main()
