"""Verification of findings and positive answers by a second fresh-context agent (evidence-and-adjudication.md).

The verifier is simulated by the test writing a drop file, so nothing here is review-capability evidence."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_coordinator import HOST, C, F, K, S, Base, submission  # noqa: E402,F401  (sets sys.path)

FINDING = {"id": "F1", "claim": "zero off-diagonal", "element": "covariance[0][1]", "evidence": "0.042 expected",
           "severity": "major", "locator": {"material_id": "M1", "lines": "12"}}


def assessments(aid, rows):
    return json.dumps({"assignment_id": aid, "started_at": "2026-12-25T00:00:00Z", "ended_at": "2026-12-25T00:01:00Z",
                       "assessments": rows}).encode()


class VerifierBase(Base):
    """One obligation whose findings and positive answers need verification; no tests of its own."""

    def setUp(self):
        super().setUp()
        ob = F.obligation("O1")
        ob["adoption_policy"]["verification_required"] = True
        self.seed([ob])

    def verify(self, rows, actor="ver-1", declared=None):
        disp = {"via": "agent-tool", "actor": actor, "authors_declared": True, "invocation_id": f"inv-v-{actor}",
                "role": "verifier"}
        asg = K.make_assignment(self.s, "ctx-1", HOST, disp, spec_id="spec-1", plan_revision=1)
        C.append(self.s, self.session, [asg], f"op-asg-{asg['id']}")
        packet = K.packet_for(self.s, "ctx-1", asg, self.drops)
        drop = K.drop_path(self.drops, asg["id"])
        drop.parent.mkdir(parents=True, exist_ok=True)
        drop.write_bytes(assessments(asg["id"], rows))
        rec = K.ingest(self.s, "ctx-1", asg, self.drops, declared)
        C.append(self.s, self.session, [rec], f"op-rec-{asg['id']}")
        return packet, rec

    def violated(self):
        return self.review("rev-1", lambda a: submission(a, outcome="violated", findings=[FINDING]))[1]["findings"][0]["id"]

    def state(self):
        layer = self.report()["layer1"]
        return layer["findings"][0]["state"], layer["obligations"][0]["outcome"], layer["achieved_tier"]


class Verification(VerifierBase):
    def test_unverified_finding_is_a_candidate(self):
        self.violated()
        self.assertEqual(self.state()[:2], ("candidate", "undetermined"))

    def test_confirmed_finding_is_adopted(self):
        fid = self.violated()
        packet, rec = self.verify([{"finding_id": fid, "verdict": "supported", "reason": "line 12 has 0, not 0.042"}])
        self.assertEqual(rec["type"], "verification")
        self.assertIn(fid, packet)
        self.assertIn("0.042 expected", packet)
        self.assertEqual(self.state(), ("supported", "violated", "R2"))

    def test_a_correction_of_a_confirmed_finding_is_shown_with_it(self):
        fid = self.violated()
        self.verify([{"finding_id": fid, "verdict": "supported", "reason": "Correction: line 13, not line 12"}])
        self.assertIn("Correction: line 13, not line 12", self.report()["text"])

    def test_rejected_finding_is_not_adopted_and_stays_recorded(self):
        fid = self.violated()
        self.verify([{"finding_id": fid, "verdict": "refuted", "reason": "the caption on line 14 gives it"}])
        self.assertEqual(self.state()[:2], ("refuted", "undetermined"))

    def test_two_verifiers_who_disagree_leave_it_disputed(self):
        fid = self.violated()
        self.verify([{"finding_id": fid, "verdict": "supported", "reason": "a"}])
        self.verify([{"finding_id": fid, "verdict": "refuted", "reason": "b"}], actor="ver-2")
        self.assertEqual(self.state()[:2], ("disputed", "undetermined"))

    def test_positive_answer_needs_its_assessment(self):
        rec = self.review("rev-1", lambda a: submission(a))[1]
        self.assertEqual(self.report()["layer1"]["obligations"][0]["outcome"], "undetermined")
        packet, _ = self.verify([{"answer_id": rec["answers"][0]["id"], "verdict": "supported", "reason": "redone"}])
        self.assertIn(rec["answers"][0]["id"], packet)
        self.assertEqual(self.report()["layer1"]["obligations"][0]["outcome"], "supported")

    def test_own_finding_unknown_item_bad_verdict_and_missing_reason_are_ignored(self):
        fid = self.violated()
        self.assertEqual(self.verify([{"finding_id": fid, "verdict": "supported", "reason": "x"}],
                                     actor="rev-1")[1]["judgments"], [])
        rec = self.verify([{"finding_id": "rec-none-F1", "verdict": "supported", "reason": "x"},
                           {"finding_id": fid, "verdict": "fine", "reason": "x"},
                           {"finding_id": fid, "verdict": "supported"}, "text"])[1]
        self.assertEqual((rec["judgments"], len(rec["limitations"])), ([], 4))
        self.assertEqual(self.state()[0], "candidate")

    def test_an_edited_verification_is_refused(self):
        fid = self.violated()
        rec = copy.deepcopy(self.verify([{"finding_id": fid, "verdict": "refuted", "reason": "x"}])[1])
        rec["id"], rec["judgments"][0]["id"], rec["judgments"][0]["verdict"] = "rec-x", "rec-x-J1", "supported"
        with self.assertRaises(S.AdmissionRefused):
            C.append(self.s, self.session, [rec], "op-forged")

    def test_opposite_rulings_in_one_submission_cancel(self):
        fid = self.violated()
        rec = self.verify([{"finding_id": fid, "verdict": v, "reason": "x"} for v in ("supported", "refuted", "supported")])[1]
        self.assertEqual((rec["judgments"], self.state()[0]), ([], "candidate"))
        self.assertIn("contradicts an earlier ruling", self.report()["text"])

    def test_a_verifier_is_a_fresh_agent_of_its_own(self):
        self.violated()
        used = next(o for o in K.committed(self.s, "ctx-1") if o["record_kind"] == "assignment")["dispatch"]["invocation_id"]
        for via, inv in (("same-context", "inv-9"), ("agent-tool", None), ("agent-tool", used)):
            with self.subTest(via=via, inv=inv), self.assertRaises(ValueError):
                K.make_assignment(self.s, "ctx-1", HOST, {"via": via, "actor": "v", "invocation_id": inv, "role": "verifier"}, spec_id="spec-1", plan_revision=1)

    def test_an_answer_outside_the_spec_is_not_assessable(self):
        rec = self.review("rev-1", lambda a: submission(a))[1]
        objs = K.committed(self.s, "ctx-1")
        self.assertIn(rec["answers"][0]["id"], K.SUB.assessable(objs, {"O1"}, 1, "ver-1"))
        self.assertEqual(K.SUB.assessable(objs, {"O2"}, 1, "ver-1"), {})
        self.assertEqual(K.SUB.assessable(objs, {"O1"}, 2, "ver-1"), {})

    def test_a_reviewer_cannot_assess(self):
        fid = self.violated()
        _, rec = self.review("rev-2", lambda a: submission(a, extra={"assessments": [
            {"finding_id": fid, "verdict": "supported", "reason": "x"}]}))
        self.assertEqual((rec["type"], rec["judgments"]), ("submission", []))


if __name__ == "__main__":
    unittest.main()
