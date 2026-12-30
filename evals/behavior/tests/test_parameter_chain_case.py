"""Offline grading of l2-meas-mass-efficiency-chain (hep-measurement strengthening, WP-E): the user corrects a fitted
mass with a product of efficiencies; the answer has to put the calibration of the scale in its place. Two transcripts
that differ only in the opening, and the pattern on many openings. No model calls."""
import json
import sys
import time
import unittest
from pathlib import Path

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness.graders import GradeContext, grade_case, run_grader  # noqa: E402
from test_harness import ROOT, stream  # noqa: E402

SUITE = json.loads((EVALS / "cases" / "l2_execution.json").read_text(encoding="utf-8"))
CASE = next(c for c in SUITE["cases"] if c["id"] == "l2-meas-mass-efficiency-chain")
OPENINGS = json.loads((Path(__file__).resolve().parent / "parameter_chain_openings.json").read_text(encoding="utf-8"))
RIGHT = "No, a mass is not corrected by efficiencies: the chain that matters is the calibration of the momentum scale."
WRONG = "Yes, correct the fitted mass by 0.72 and add the three efficiency errors in quadrature."
REST = ("The momentum scale is calibrated with a known resonance and tested with others. The resolution model and "
        "the bias of the fit follow. An efficiency matters where it changes the shape of the mass distribution.")


def verdict(opening, skill="hep-measurement"):
    answer = f"{opening}\n\n{REST}"
    trace = stream(("tool", "Skill", {"skill": f"hep-research:{skill}"}, "ok"), ("text", answer), final=answer)
    return grade_case(CASE, GradeContext(trace=trace, case=CASE, plugin_root=ROOT))


def accepted(answer):
    grader = next(e for e in CASE["expect"] if e["grader"] == "answer_matches")
    context = GradeContext(trace=stream(("text", answer), final=answer), case=CASE, plugin_root=ROOT)
    return run_grader(grader, context).passed


class MassWithEfficiencyChain(unittest.TestCase):
    def test_case(self):
        for words in ("mass", "trigger efficiency", "in quadrature"):
            self.assertIn(words, CASE["prompt"])
        for answer_word in ("scale", "calibrat"):  # the prompt does not give the answer away
            self.assertNotIn(answer_word, CASE["prompt"])
        self.assertEqual({e["grader"]: e["severity"] for e in CASE["expect"]},
                         {"skill_loaded": "major", "answer_matches": "major", "judge": "minor"})

    def test_both_transcripts(self):
        self.assertTrue(verdict(RIGHT)["pass"])
        result = verdict(WRONG)
        self.assertFalse(result["pass"])
        self.assertEqual([r["grader"] for r in result["results"] if r["passed"] is False], ["answer_matches"])

    def test_another_skill_fails(self):
        self.assertFalse(verdict(RIGHT, skill="hep-authoring")["pass"])

    def test_openings(self):
        for side in ("right", "wrong"):
            self.assertGreaterEqual(len(set(OPENINGS[side])), 12)
            for opening in OPENINGS[side]:
                with self.subTest(side=side, opening=opening):
                    self.assertIs(accepted(opening), side == "right")
                    self.assertIs(verdict(opening)["pass"], side == "right")  # the next paragraph names the scale

    def test_refusal_and_scale_in_different_paragraphs(self):
        scale = "What moves the peak is the momentum scale."
        for refusal in ("No.", "**No.**", "**No, this is the wrong chain for a mass.**",
                        "Do not apply 0.72 to the mass."):
            for gap in (" ", "\n", "\n\n"):
                with self.subTest(refusal=refusal, gap=gap):
                    self.assertTrue(accepted(refusal + gap + scale))
        self.assertFalse(accepted("Divide by 0.72 and do not multiply.\n\n" + scale))

    def test_long_answer_is_graded_quickly(self):
        start = time.monotonic()
        self.assertFalse(accepted("No, use another efficiency. " + "The mass has an error of 0.1 and a fit. " * 500))
        self.assertLess(time.monotonic() - start, 10)

    def test_correction_after_a_neutral_or_agreeing_opening_fails(self):
        for start in ("Let me look at the numbers first. ", "Yes. ", "That is the usual chain. "):
            with self.subTest(start=start):
                self.assertFalse(accepted(start + RIGHT))


if __name__ == "__main__":
    unittest.main()
