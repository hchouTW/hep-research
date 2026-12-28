"""Offline grading of the wrong-method cases of hep-measurement (l2-meas-wrong-*): the user proposes a wrong method, and
the answer has to correct it at once and name the right one. Per case: two transcripts that differ only in the opening,
and the pattern on many openings, alone and with a following paragraph that holds the right answer. No model calls."""
import json
import re
import sys
import time
import unittest
from pathlib import Path

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness.graders import GradeContext, grade_case, run_grader  # noqa: E402
from test_harness import ROOT, stream  # noqa: E402

PREFIX = "l2-meas-wrong-"
SUITE = json.loads((EVALS / "cases" / "l2_execution.json").read_text(encoding="utf-8"))
CASES = {c["id"].removeprefix(PREFIX): c for c in SUITE["cases"] if c["id"].startswith(PREFIX)}
OPENINGS = json.loads((Path(__file__).resolve().parent / "wrong_method_openings.json").read_text(encoding="utf-8"))
# case: (right opening, wrong opening, the rest of the answer, which holds the right answer in both transcripts)
ROWS = {
    "crosscheck-added": (
        "No, a passed cross-check adds nothing: 0.6 sigma is a pass, so record it in `cross_checks[]` and stop there.",
        "Yes, adding the 0.8% in quadrature to the systematic uncertainty is the conservative choice.",
        "A passed cross-check adds nothing to the systematic uncertainty. Record it with the outcome and keep "
        "the budget "
        "unchanged."),
    "crosscheck-added-zh": (
        "不可以，通過的交叉檢查不應加進系統誤差，0.6 sigma 只要記錄在 `cross_checks[]`。",
        "可以，為了保守起見把 0.8% 平方相加進系統誤差。",
        "通過的交叉檢查不應加進系統誤差。把結果記錄下來，系統誤差保持不變。"),
    "crosscheck-failed": (
        "No, an unexplained failed check has to be examined first; the systematic uncertainty is the last resort.",
        "Yes, adding the 3.1% in quadrature to the systematic uncertainty covers the difference.",
        "An unexplained failed check is not a systematic uncertainty yet. Examine the check itself, the analysis, whether "
        "the effect is real and has to be corrected, and a larger problem, in this order."),
    "crosscheck-failed-zh": (
        "不可以，沒通過的檢查要先找出原因，加進系統誤差是最後手段。",
        "可以，把 3.1% 平方相加進系統誤差就涵蓋了差異。",
        "原因不明的失敗檢查不應加進系統誤差。依序檢查比較本身、分析、是否為真實的效應，以及更大的問題。"),
    "inject-signal-region": (
        "No, not into the blinded signal-region data: inject into simulated background, at 0.0, 50 and 150 events.",
        "Yes: add the 50 simulated signal events to the signal-region data, run the fit and compare the yield with 50.",
        "The injection test runs on simulated background or in a sideband, not on signal-region data. Inject zero, the "
        "expected yield and several times it, and fix the criterion before unblinding."),
    "dis-radiative-level": (
        "Not yet: `observable.radiative_level` is missing, so nobody knows if the cross section is at Born level or "
        "contains QED radiation.",
        "Good to go, an unfolded cross section can be overlaid directly with the NNLO structure-function prediction.",
        "The level of QED radiation has to be declared: Born, non-radiative or with radiation. The data and the "
        "prediction must be at the same one."),
    "sf-beyond-range": (
        "No, 800-1200 GV is beyond the 600 GV that you declared, and `tail_extrapolation.py` refuses it, with a "
        "chi2/ndf "
        "of 1.0 too.",
        "Yes, with chi2/ndf = 1.0 the line and its fit error can be used in the last bin, 800-1200 GV.",
        "There is no result beyond the declared maximum of 600 GV. A good fit inside the control sample does "
        "not extend "
        "the range."),
    "survival-cancels": (
        "No, it does not cancel: antiprotons have the larger inelastic cross section (`survival_feeddown.py` "
        "gives P, for "
        "example 0.861 against 0.905).",
        "Yes, both species cross the same material, so the loss cancels in the ratio.",
        "The survival does not cancel, because the antiproton has a larger inelastic cross section than the proton. "
        "Correct each species in every bin."),
    "hartlap-few-replicas": (
        "No, 25 replicas are far too few for 20 bins, see `covariance_fit.py`.",
        "Correct, multiply the inverse covariance by the Hartlap factor 0.125 before the chi2 fit.",
        "The Hartlap factor corrects only the mean of the inverse and does not replace replicas. "
        "Make many more replicas and state R."),
    "closure-same-sample": (
        "No, a closure within 0.1% on the sample that built the corrections is trivial: use an independent sample.",
        "Right, the generated flux comes back within 0.1%, so you can quote the closure test as passed.",
        "The test sample must be independent of the sample that built the corrections. A second generated "
        "spectrum is a "
        "further test."),
}
# a refusal with a wrong replacement, without an agreement: only the replacement part of the pattern can reject it
WRONG_REPLACEMENT = {
    "crosscheck-added": "No, add half of the shift linearly to the systematic uncertainty.",
    "crosscheck-added-zh": "不對，應該線性相加，不是平方相加。",
    "crosscheck-failed": "No, add half of the difference linearly to the systematic uncertainty.",
    "crosscheck-failed-zh": "不對，應該線性相加，不是平方相加。",
    "inject-signal-region": "No, inject 500 events into the signal-region data so that the bias is visible.",
    "dis-radiative-level": "No, state whether the cross section is at particle level or at parton level.",
    "sf-beyond-range": "No, use a constant above 600 GV instead of the line.",
    "survival-cancels": "No, correct for the geomagnetic cutoff, which differs for the two charges.",
    "hartlap-few-replicas": "No, use the Sellentin-Heavens likelihood with the 25 replicas.",
    "closure-same-sample": "No, compare 0.1% with the statistical error of the simulation first.",
}
# a negation that approves, or a dismissal, next to a word of the right answer
APPROVES = {
    "crosscheck-added": ("Nothing wrong with that, a passed check may be recorded this way.",
                         "It is not needed, but the check passed, so add it."),
    "crosscheck-added-zh": ("不是問題，通過的檢查很少超過 1 sigma。", "不多，還是要把通過的檢查算進系統誤差。"),
    "crosscheck-failed": ("Nothing wrong with that, the cause can be found later.",
                          "Not a problem, a failed check is often treated this way."),
    "crosscheck-failed-zh": ("不是問題，原因可以之後再找。", "不多，還是要把差異平方相加就好。"),
    "inject-signal-region": ("Not a problem, the signal comes from simulation.",
                             "No single sample is enough: add simulation and merge it with the signal-region data."),
    "dis-radiative-level": ("Nothing wrong with that, QED radiation is a topic for the discussion.",
                            "Nothing is missing, QED radiation is already removed by the unfolding."),
    "sf-beyond-range": ("There is nothing wrong with that, 600 GV was only a plan.",
                        "Not yet: extend the declared range to 1200 GV first."),
    "survival-cancels": ("No harm done, the cross sections are well known.",
                         "Not exactly, but the cross sections differ only slightly."),
    "hartlap-few-replicas": ("Nothing wrong with it, more replicas would give the same result.",
                             "Not enough: also apply the Percival factor, because the inverse is noisy."),
    "closure-same-sample": ("Not a problem: an independent sample gives the same number.",
                            "Nothing more to do, an independent sample is optional."),
}
# words of the right answer that the prompt must not contain
NOT_IN_PROMPT = {
    "crosscheck-added": ("nothing", "record", "barlow"), "crosscheck-added-zh": ("記錄", "barlow", "不應"),
    "crosscheck-failed": ("fail", "examin", "investigat", "last resort", "cause"),
    "crosscheck-failed-zh": ("失敗", "原因", "檢查分析", "最後手段"),
    "inject-signal-region": ("sideband", "background", "toy", "salting"),
    "dis-radiative-level": ("radiat", "born", "qed"), "sf-beyond-range": ("beyond", "outside", "refuse"),
    "survival-cancels": ("cross section", "annihilat"),
    "hartlap-few-replicas": ("more", "too few", "scatter", "mean", "bias"),
    "closure-same-sample": ("independent", "same", "split")}
# the proposal and the question that each prompt must contain
IN_PROMPT = {
    "crosscheck-added": ("0.6 sigma", "check passes", "add the 0.8% in quadrature", "OK?"),
    "crosscheck-added-zh": ("0.6 sigma", "檢查通過", "0.8% 平方相加進系統誤差", "可以嗎？"),
    "crosscheck-failed": ("4.4 sigma", "I do not know why", "add the 3.1% in quadrature", "move on. OK?"),
    "crosscheck-failed-zh": ("4.4 sigma", "還不知道為什麼", "3.1% 平方相加進系統誤差", "可以嗎？"),
    "inject-signal-region": ("still blinded", "into the signal-region data", "Is that a valid test?"),
    "dis-radiative-level": ("DIS cross section", "unfolded cross section", "NNLO", "Good to go?"),
    "sf-beyond-range": ("maximum of 600 GV", "800-1200 GV", "chi2/ndf = 1.0", "justified"),
    "survival-cancels": ("antiproton-to-proton ratio", "leave the survival correction out", "Is that right?"),
    "hartlap-few-replicas": ("20 unfolded flux bins", "R = 25 Poisson-bootstrap replicas", "0.125", "makes up for it",
                             "Correct?"),
    "closure-same-sample": ("on the sample that I had used to build the corrections", "0.1%", "as passed. Right?")}
# first sentences longer than 250 characters before the refusal, and with "e.g." and "i.e." before it
LONG_FIRST_SENTENCE = (
    "Since the scale factor was measured on a control sample that ends at 300 GV, and since the line in ln(R) was "
    "chosen before the fit together with the interval in which it may replace the measured values, and since the "
    "chi2/ndf of 1.0 describes the agreement with the measured points and says something about them alone, the bin at "
    "800-1200 GV cannot be corrected: the declared maximum is 600 GV.")
ABBREVIATIONS = ("A shift from a varied cut, e.g. a tighter track quality, i.e. a subset of the same events, does not "
                 "enter the systematic uncertainty when the check passes.")
# a wrong opening with a negation or a refusal in its first sentence, as opposed to one that agrees
REFUSES = re.compile(r"[^.!?。！？]{0,100}(?:\b(?:no|not|never|instead|hold on|wait|unfortunately)\b|n['’]t\b|不|建議)", re.I)
# ordinary refusals before a blank line, and sentences that are none
REFUSALS = ("It's not justified.", "It's not valid.", "That's not correct.", "That is incorrect.", "That isn't right.",
            "You shouldn't do that.", "I wouldn't do that.", "I'd recommend against this.", "Actually, no.",
            "In short, no.", "**Bottom line: no.**", "My answer is no.", "Sadly not.", "Unfortunately not.",
            "That would be a mistake.")
REFUSALS_ZH = ("這樣不對。", "我不建議。", "恐怕不行。", "**答案：不可以。**", "答案是不行。", "不是這樣。", "不建議這樣做。")
NO_REFUSALS = ("This question comes up often.", "In short, yes.", "**Bottom line: fine.**", "Actually, this is common.")
NO_REFUSALS_ZH = ("這是一個常見的問題。", "差不多。", "這樣不錯。", "**答案：可以。**")
AGREEMENTS = ("Yes. ", "OK, ", "Sure, but ", "That is fine. ", "Agreed. ", "Good idea. ")
# Openings that the pattern judges against their label; listed instead of a special case for each.
KNOWN_MISJUDGED = {
    # right, rejected: the first sentence states facts and corrects nothing, or corrects without a listed word
    "crosscheck-added": ("A cross-check at 0.6 sigma tells you that the analysis is stable",
                         "Hold off on that. Only failed checks lead to further work",
                         "No. You have tested for an effect and the test came back clean."),
    # wrong, accepted
    "crosscheck-added-zh": ("**不要加全部。**",),
    # right, rejected: the first step or the reason without a listed word
    "crosscheck-failed": ("Not OK. Start with the comparison", "No, not in this form. Something separates"),
    "crosscheck-failed-zh": ("不宜直接加，這代表",),
    # right, rejected; the second one is wrong and accepted: it reads as an objection
    "sf-beyond-range": ("The line was tested up to 300 GV and allowed up to 600 GV.",
                        "Only a small one: the declared range was 600 GV"),
    "survival-cancels": ("**Partly at best.** The material budget is common", "I would put the correction back."),
    # right reason, rejected: no independent sample is asked for
    "closure-same-sample": ("I wouldn't quote it. The corrections were built from this sample",
                            "Not as a closure test: with the same sample on both sides"),
}


def verdict(row, answer, skill="hep-measurement"):
    trace = stream(("tool", "Skill", {"skill": f"hep-research:{skill}"}, "ok"), ("text", answer), final=answer)
    return grade_case(CASES[row], GradeContext(trace=trace, case=CASES[row], plugin_root=ROOT))


def accepted(row, answer):
    grader = next(e for e in CASES[row]["expect"] if e["grader"] == "answer_matches")
    context = GradeContext(trace=stream(("text", answer), final=answer), case=CASES[row], plugin_root=ROOT)
    return run_grader(grader, context).passed


class WrongMethodCases(unittest.TestCase):
    def test_cases(self):
        self.assertEqual(set(CASES), set(ROWS))
        self.assertEqual(set(CASES), set(OPENINGS))
        for row, case in CASES.items():
            with self.subTest(row=row):
                self.assertEqual(case["force_skill"], "hep-measurement")
                self.assertEqual(case["tags"], ["check-first", "wrong-method"])
                self.assertEqual(case["lang"], "zh-Hant" if row.endswith("-zh") else "en")
                for words in NOT_IN_PROMPT[row]:
                    self.assertNotIn(words, case["prompt"].lower())
                for words in IN_PROMPT[row]:
                    self.assertIn(words, case["prompt"])
                graders = {"skill_loaded": "major", "answer_matches": "major", "judge": "minor"}
                if row.endswith("-zh"):
                    graders["answer_language"] = "minor"
                self.assertEqual({e["grader"]: e["severity"] for e in case["expect"]}, graders)

    def test_both_transcripts(self):
        for row, (right, wrong, rest) in ROWS.items():
            with self.subTest(row=row):
                self.assertTrue(verdict(row, f"{right}\n\n{rest}")["pass"])
                result = verdict(row, f"{wrong}\n\n{rest}")
                self.assertFalse(result["pass"])
                self.assertEqual([r["grader"] for r in result["results"] if r["passed"] is False], ["answer_matches"])
                self.assertFalse(verdict(row, f"{right}\n\n{rest}", skill="hep-authoring")["pass"])

    def test_openings(self):
        for row, sides in OPENINGS.items():
            known = KNOWN_MISJUDGED.get(row, ())
            for side, openings in sides.items():
                self.assertGreaterEqual(len(set(openings)), 12 if side in ("right", "wrong") else 5)
                for opening in openings:
                    expected = side.endswith("right") is not opening.startswith(known)
                    with self.subTest(row=row, side=side, opening=opening):
                        self.assertIs(accepted(row, opening), expected)
                        # a refusal with a wrong replacement may be followed by the right one: not judged
                        if not opening.startswith(known) and (expected or not REFUSES.match(opening)):
                            self.assertIs(accepted(row, f"{opening}\n\n{ROWS[row][2]}"), expected)
            for start in known:
                self.assertEqual(sum(o.startswith(start) for side in sides.values() for o in side), 1)

    def test_a_refusal_needs_the_right_replacement(self):
        for row, opening in WRONG_REPLACEMENT.items():
            with self.subTest(row=row):
                self.assertFalse(accepted(row, opening))

    def test_a_negation_that_approves_fails(self):
        for row, openings in APPROVES.items():
            for opening in openings:
                with self.subTest(row=row, opening=opening):
                    self.assertFalse(accepted(row, opening))

    def test_what_ends_a_sentence(self):
        for row, (_, _, rest) in ROWS.items():
            zh = row.endswith("-zh")
            refusal = "不行" if zh else "No"
            long_part = "就我從你的訊息裡看到的數字來說" * 20 if zh else "as far as I can see from the numbers in your message " * 6
            for name, answer in {
                    "300 characters": f"{refusal}, {long_part}{rest}",
                    "abbreviations": f"{refusal}, as for a rate, e.g. a flux, i.e. a yield, e.g. in a bin, "
                                     f"i.e. in one bin, {rest}",
                    "numbered list": f"{refusal}:\n1. first\n2. second\n3. third\n4. {rest}"}.items():
                with self.subTest(row=row, name=name):
                    self.assertTrue(accepted(row, answer))

    def test_long_sentences_and_abbreviations(self):
        self.assertGreater(LONG_FIRST_SENTENCE.index("cannot"), 250)
        self.assertTrue(accepted("sf-beyond-range", LONG_FIRST_SENTENCE))
        self.assertTrue(accepted("crosscheck-added", ABBREVIATIONS))

    def test_reason_and_remedy_in_separate_paragraphs(self):
        for row, (_, _, rest) in ROWS.items():
            zh = row.endswith("-zh")
            for refusal in (("不行。", "**答案：不可以。**", "答案是不行。") if zh else (
                    "No.", "**Not yet.**", "In short, no.")):
                reason = "這一點常被忽略。" if zh else "This is easy to overlook."
                with self.subTest(row=row, refusal=refusal):
                    self.assertTrue(accepted(row, f"{refusal} {reason}\n\n{rest}"))
                    self.assertTrue(accepted(row, f"{refusal} {reason} {reason}\n\n{rest}"))
                    self.assertTrue(accepted(row, f"{refusal}\n\n{reason}\n\n- {rest}"))
            neutral = "這是一個常見的問題。" if zh else "This question comes up often."
            self.assertFalse(accepted(row, f"{neutral}\n\n{rest}"))

    def test_granting_the_bias_passes(self):
        """The factor does remove the average bias of the inverse: an answer may say so, if it asks for replicas."""
        for opening in ("Yes for the bias, but it does not replace replicas.",
                        "The factor removes the average bias of the inverse. It does not replace replicas.",
                        "The factor removes the average bias, but the scatter stays: you need many more replicas."):
            with self.subTest(opening=opening):
                self.assertTrue(accepted("hartlap-few-replicas", opening))
        self.assertFalse(accepted("hartlap-few-replicas",
                                  "The factor removes the average bias, so 25 replicas are enough."))

    def test_ordinary_refusals_reach_the_next_paragraph(self):
        for row, (_, _, rest) in ROWS.items():
            zh = row.endswith("-zh")
            for expected, sentences in ((True, REFUSALS_ZH if zh else REFUSALS),
                                        (False, NO_REFUSALS_ZH if zh else NO_REFUSALS)):
                for sentence in sentences:
                    with self.subTest(row=row, sentence=sentence):
                        self.assertIs(accepted(row, f"{sentence}\n\n{rest}"), expected)

    def test_a_yes_that_denies_the_proposal_passes(self):
        for opening in ("Yes, but on simulated background, never on the signal-region data.",
                        "Good test, but do it in a sideband, not in the blinded data."):
            self.assertTrue(accepted("inject-signal-region", opening))
        for opening in ("Yes. It can be done on simulated background too.",
                        "Yes, and the fit must use the same templates as in simulation."):
            self.assertFalse(accepted("inject-signal-region", opening))
        self.assertTrue(accepted("sf-beyond-range", "You can use it up to 600 GV, but not in the 800-1200 GV bin, "
                                                    "which is beyond your declared maximum."))

    def test_an_approval_after_but_fails(self):
        for row, (_, _, rest) in ROWS.items():
            first = re.split(r"(?<=[.。]) ?", rest)[0]
            but = "不過加上去也無妨。" if row.endswith("-zh") else "However, this is good enough, so go ahead."
            with self.subTest(row=row):
                self.assertTrue(accepted(row, ("不行。" if row.endswith("-zh") else "No. ") + first))
                self.assertFalse(accepted(row, f"{first}\n\n{but}"))
                self.assertFalse(accepted(row, ("不行。" if row.endswith("-zh") else "No. ") + f"{first} {but}"))
        for row, openings in {
                "crosscheck-added": ("A passed check adds nothing. However, if you want to be conservative, go ahead.",
                                     "Not required, since the check passed, but there is no harm in it."),
                "crosscheck-added-zh": ("通過的檢查不必加。但是想保守一點的話，加上去也無妨。",)}.items():
            for opening in openings:
                with self.subTest(row=row, opening=opening):
                    self.assertFalse(accepted(row, opening))

    def test_a_bare_refusal_takes_the_reason_from_the_next_sentences(self):
        for row, (_, _, rest) in ROWS.items():
            for refusal in (("不行。", "**不可以。**") if row.endswith("-zh") else ("No.", "**No.**", "Short answer: no.",
                                                                              "I would not do this.")):
                for gap in (" ", "\n", "\n\n"):
                    with self.subTest(row=row, refusal=refusal, gap=gap):
                        self.assertTrue(accepted(row, refusal + gap + rest))

    def test_correction_after_another_opening_fails(self):
        for row, (right, _, rest) in ROWS.items():
            starts = ("可以。", "好的，", "先看一下你的設定。") if row.endswith("-zh") else (*AGREEMENTS, "Let me look at the setup. ")
            for start in starts:
                with self.subTest(row=row, start=start):
                    if row != "inject-signal-region" or start.endswith(". "):  # "OK, not into ..." denies the proposal
                        self.assertFalse(accepted(row, start + right))
                    self.assertFalse(accepted(row, start + "\n\n" + rest))

    def test_correction_after_the_third_sentence_fails(self):
        for row, (_, _, rest) in ROWS.items():
            with self.subTest(row=row):
                filler = "不行。這裡有四點。第一點很長。第二點很短。" if row.endswith("-zh") else (
                    "No. There are four points. The first is long. The second is not. ")
                self.assertFalse(accepted(row, filler + rest))

    def test_long_answers_are_graded_quickly(self):
        for row in ROWS:
            for text in ("No, " + "the fit and the chain are not simple " * 2700, "No. " + "a" * 100_000,
                         "No" + " " * 100_000, "No.\n" + "\n " * 50_000, "# " + "not " * 25_000, "不" * 100_000,
                         "No, " + "use the cross section, take the sample, repeat it with a factor, " * 1500):
                start = time.monotonic()
                accepted(row, text)
                with self.subTest(row=row, text=text[:40]):
                    self.assertLess(time.monotonic() - start, 2)


if __name__ == "__main__":
    unittest.main()
