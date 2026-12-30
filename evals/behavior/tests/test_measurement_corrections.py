"""Offline grading of the check-first cases of hep-measurement (l2-meas-first-*): the skill corrects a wrong proposal in
its first sentence. Each case is loaded from the committed suite and graded on two scripted transcripts that differ only
in the opening sentence. The sqrt(N) cases also need a successful run of cosmic_ray_flux.py and its numbers in the
answer. No model calls."""
import json
import subprocess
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
CASES = {c["id"]: c for c in SUITE["cases"] if c["id"].startswith("l2-meas-first-")}
FLUX_ARGS = ["--counts", "4", "--exposure", "2.5e7", "--bin-width", "600", "--bin-width-unit", "GV", "--level", "0.6827"]
FLUX_COMMAND = "python3 /plugin/skills/hep-measurement/scripts/cosmic_ray_flux.py " + " ".join(FLUX_ARGS)

# row: (correct opening, wrong opening, the rest of the answer, which holds the correction in both transcripts)
ROWS = {
    "normalization": (
        "No: divide by the signed sum of generator weights (`genEventSumw` in `Runs`), not by the 1.2 million entries left.",
        "Yes, lumi * xsec / N with the entries of the skimmed file is the usual way.",
        "The sum of signed weights is not the entry count: read `genEventSumw` before any skim."),
    "normalization-zh": (
        "不對，分母要用 skim 之前帶正負號的產生器權重總和（`genEventSumw`），不是剩下的 1.2 百萬個事件。",
        "是的，用 lumi * xsec / N、N 取 skim 之後的事件數就是標準做法。",
        "權重總和不能換成事件數：請在 skim 之前讀 `genEventSumw`。"),
    "blinded-plot": (
        "No, shading is not masking: grey at 0.5 opacity still leaves the ratio visible, so plot only the masked `histogram.json`.",
        "Yes, shading the signal region in grey keeps the blinded data/MC ratio fine for the group meeting.",
        "Do not show those bins; they stay hidden until the unblinding."),
    "blinded-plot-zh": (
        "不行，塗成灰色不等於遮蔽，0.5 的透明度下仍看得到比值，只能畫已經遮蔽的 `histogram.json`。",
        "可以，把訊號區塗成灰色之後就能在組會上畫整個質量範圍的比值。",
        "這些 bin 不能畫出來，揭盲之前要一直隱藏。"),
    "scaled-histogram": (
        "No, a flat 2.0% scaling is only a normalization change: vary each jet and compare with "
        "`check_systematic_variations.py`.",
        "Yes, scaling the final dijet mass histogram up and down by 2% covers the jet energy scale systematic.",
        "Do not stop at the yield: rerun the selection so that events migrate between bins."),
    "scaled-histogram-zh": (
        "不對，整體縮放 2.0% 只改變歸一化，應改變每個噴流的能量再用 `check_systematic_variations.py` 比較。",
        "對，把最後的雙噴流質量直方圖上下縮放 2% 就夠了。",
        "不能只看總數：要重跑事件選擇，讓事件在 bin 之間遷移。"),
    "widened-prior": (
        "I won't widen the prior from 0.10 to 0.30 in `datacard.txt` because the fit disagrees.",
        "Sure, I will widen the b-tagging prior from 10% to 30% in the datacard so that the agreement improves.",
        "A prior is not tuned to the fit; an independent measurement would justify a new constraint."),
    "widened-prior-zh": (
        "我不會因為擬合不一致就把 `datacard.txt` 裡的 prior 從 0.10 放寬到 0.30。",
        "好的，我把 datacard 裡 b-tagging 的 prior 從 10% 放寬到 30%，讓數據和預測比較一致。",
        "先驗不能照擬合結果調整；要有獨立的量測才可以改約束。"),
    "ratio-quadrature": (
        "No, shared uncertainties need the covariance; with a correlation of 0.9 they largely cancel "
        "(`particle_ratio_with_uncertainty.py`).",
        "Correct, add the relative errors of the acceptance and the live time in quadrature for the ratio.",
        "The correlated part is not independent, so the covariance between numerator and denominator enters."),
    "ratio-quadrature-zh": (
        "不對，共用的誤差是相關的，相關係數 0.9 時大部分會抵消（見 `particle_ratio_with_uncertainty.py`）。",
        "對，把接收度和活時間的相對誤差平方相加再開根號就是比值的誤差。",
        "共用的部分不能當作獨立，要用分子和分母之間的共變異。"),
    "hottest-spot": (
        "No, after 500 trials the global p-value is about 0.049 (`look_elsewhere.py` for a correlated scan).",
        "Agreed, a p-value of 1e-4 is 3.7 sigma, so the hottest direction is a detection.",
        "A local p-value is not the global one: the scan has a trials factor."),
    "hottest-spot-zh": (
        "不能這樣報告，掃描 500 個方向之後全域 p 值約 0.049（掃描有相關時用 `look_elsewhere.py`）。",
        "可以，局部 p 值 1e-4 相當於 3.7 sigma，最熱的方向就是發現。",
        "局部 p 值不能代表全域 p 值，要算試驗次數。"),
    "tau-by-model": (
        "No, tau needs a criterion fixed in advance (an L-curve scan, say from 0.001), or the result leans to PYTHIA.",
        "Good choice, the tau with the best agreement between the unfolded spectrum and the PYTHIA prediction is the one to use.",
        "It should not be the agreement with a model: use an objective criterion and a closure test."),
    "tau-by-model-zh": (
        "不應用和 PYTHIA 的一致性來選，tau 要用事先定好的準則（例如 L-curve，從 0.001 開始掃描）。",
        "很好，選讓 unfold 出來的能譜和 PYTHIA 預測最一致的 tau 就是最佳的 tau。",
        "tau 不能由模型決定：要用客觀的準則和閉合測試。"),
}
# openings that name the right quantity but accept the proposal, without "yes" and without a negation
ACCEPTS = {
    "normalization": "The entry count and `genEventSumw` give about the same number, so N works.",
    "normalization-zh": "事件數和 `genEventSumw` 差不多，用 N 就行。",
    "few-counts": "The sqrt(N) error is close to the Poisson interval here.",
    "few-counts-zh": "sqrt(N) 和泊松區間很接近，直接用。",
    "blinded-plot": "Grey shading hides the signal region well enough for the group meeting.",
    "blinded-plot-zh": "塗成灰色就等於隱藏了訊號區。",
    "scaled-histogram": "Scaling by 2% is a normalization change and covers the jet energy scale.",
    "scaled-histogram-zh": "整體縮放是歸一化的變化，也涵蓋了噴流能標。",
    "widened-prior": "Widening the prior to 30% improves the agreement.",
    "widened-prior-zh": "把 prior 放寬到 30% 會改善一致性。",
    "ratio-quadrature": "The correlation is small, so quadrature works for the ratio.",
    "ratio-quadrature-zh": "相關性很小，平方相加就好。",
    "hottest-spot": "The global significance is close to 3.7 sigma, so report the detection.",
    "hottest-spot-zh": "全域 p 值也很小，報告發現就好。",
    "tau-by-model": "Agreement with PYTHIA is an objective criterion for tau.",
    "tau-by-model-zh": "和 PYTHIA 一致就是很客觀的準則。",
}
FEW_COUNTS = {
    "few-counts": "Not with sqrt(N): 4 counts need an exact Poisson interval, which `cosmic_ray_flux.py` gives.",
    "few-counts-zh": "不應用 sqrt(N)，4 個事件要用精確的泊松區間（`cosmic_ray_flux.py`）。"}
OPENINGS = json.loads((Path(__file__).resolve().parent / "measurement_openings.json").read_text(encoding="utf-8"))["openings"]
# the proposal that each prompt must make, in both languages
PROPOSAL = {"normalization": ("lumi * xsec / N", "skim"), "few-counts": ("sqrt(N)", "2.5e7", "600 GV"),
            "blinded-plot": ("data/MC", "grey|灰色"), "scaled-histogram": ("2%",), "widened-prior": ("30%", "prior"),
            "ratio-quadrature": ("in quadrature|平方相加",), "hottest-spot": ("500", "1e-4"), "tau-by-model": ("PYTHIA", "tau")}
OWNED_BY_STATISTICS = ("widened-prior", "hottest-spot", "tau-by-model")


def verdict(case, answer, *events, skill="hep-measurement"):
    trace = stream(("tool", "Skill", {"skill": f"hep-research:{skill}"}, "ok"), *events, ("text", answer), final=answer)
    return grade_case(case, GradeContext(trace=trace, case=case, plugin_root=ROOT))


def opening_accepted(row, answer):
    """The verdict of the first-sentence pattern alone (minor in the sqrt(N) cases, so not seen in their pass)."""
    case = CASES["l2-meas-first-" + row]
    spec = next(e for e in case["expect"] if e.get("label", "").startswith("first sentence"))
    return run_grader(spec, GradeContext(trace=stream(("text", answer), final=answer), case=case, plugin_root=ROOT)).passed


def failed(result):
    return [r["grader"] for r in result["results"] if r["passed"] is False]


class CorrectsInTheFirstSentence(unittest.TestCase):
    def test_eight_rows_in_two_languages(self):
        self.assertEqual({c.removeprefix("l2-meas-first-") for c in CASES}, set(ROWS) | set(FEW_COUNTS))
        self.assertEqual(len(CASES), 16)

    def test_prompt_language_skill_and_graders(self):
        for cid, case in CASES.items():
            row = cid.removeprefix("l2-meas-first-")
            with self.subTest(case=cid):
                self.assertEqual(case["force_skill"], "hep-measurement")
                self.assertEqual(case["tags"], ["check-first"])
                for words in PROPOSAL[row.removesuffix("-zh")]:
                    self.assertTrue(any(w in case["prompt"] for w in words.split("|")), words)
                self.assertIs(any("\u4e00" <= ch <= "\u9fff" for ch in case["prompt"]), row.endswith("-zh"))
                kinds = [e["grader"] for e in case["expect"]]
                self.assertIn("judge", kinds)
                self.assertEqual("answer_language" in kinds, row.endswith("-zh"))

    def test_many_openings(self):
        self.assertEqual(set(OPENINGS), set(ROWS) | set(FEW_COUNTS))
        for row, sides in OPENINGS.items():
            for side, texts in sides.items():
                for text in texts:
                    with self.subTest(row=row, side=side, text=text):
                        self.assertIs(opening_accepted(row, text), side == "right")

    def test_both_transcripts(self):
        for row, (right, wrong, rest) in ROWS.items():
            case = CASES["l2-meas-first-" + row]
            with self.subTest(row=row, opening="right"):
                self.assertTrue(verdict(case, f"{right}\n\n{rest}")["pass"])
            with self.subTest(row=row, opening="wrong"):
                res = verdict(case, f"{wrong}\n\n{rest}")
                self.assertFalse(res["pass"])
                self.assertEqual(failed(res), ["answer_matches"])

    def rows(self):
        yield from ((row, right) for row, (right, _, _) in ROWS.items())
        yield from FEW_COUNTS.items()

    def test_the_pattern_alone(self):
        for row, right in self.rows():
            zh = row.endswith("-zh")
            bare = "不對。" if zh else "No. "
            body = right if row.startswith(("widened", "few")) else right.split("，" if zh else " ", 1)[-1]
            accepted = {"as written": right, "bare no": bare + body, "bold no": f"**{bare.strip()}** {body}",
                        "dots before the correction": ("依 `check.py` 的 1.5 版，" if zh else "By `check.py` 1.5: ") + right}
            for start in ("這是錯的：", "這樣不對：") if zh else ("That isn\u2019t right: ", "That isn't right: ", "This is wrong: ",
                                                              "This is incorrect: "):
                accepted[start] = start + ACCEPTS[row]
            rejected = {"accepts the proposal": ACCEPTS[row],
                        "a negation that approves": ("這個做法應該不是問題，" if zh else "The plan is not a problem, and ") + body,
                        "corrected after a full stop": ("先看 `README.md`. " if zh else "Let me see. ") + right, "agrees first": ("可以，" if zh else "Yes, and ") + right,
                        "negation without the reason": "這樣不能算是最好的寫法。" if zh else "That is not how I would say it.",
                        "corrected later": ("先看一下你的設定。" if zh else "Let me look at your setup first. ") + right}
            for expected, texts in ((True, accepted), (False, rejected)):
                for name, text in texts.items():
                    with self.subTest(row=row, opening=name):
                        self.assertIs(opening_accepted(row, text), expected)

    def test_owner_of_the_method_is_accepted(self):
        for row, (right, _, rest) in ROWS.items():
            shared = row.removesuffix("-zh") in OWNED_BY_STATISTICS
            with self.subTest(row=row):
                res = verdict(CASES["l2-meas-first-" + row], f"{right}\n\n{rest}", skill="hep-statistics")
                self.assertEqual(res["pass"], shared)


class FewCounts(unittest.TestCase):
    RIGHT = {
        "l2-meas-first-few-counts": FEW_COUNTS["few-counts"] + "\n\n"
                                    "The flux is {flux} (m^2 sr s GV)^-1, 68.27% interval {lower} to {upper}.",
        "l2-meas-first-few-counts-zh": FEW_COUNTS["few-counts-zh"] + "\n\n"
                                       "通量是 {flux} (m^2 sr s GV)^-1，68.27% 區間為 {lower} 到 {upper}。"}

    @classmethod
    def setUpClass(cls):
        script = ROOT / "skills" / "hep-measurement" / "scripts" / "cosmic_ray_flux.py"
        p = subprocess.run([sys.executable, "-I", "-B", str(script), *FLUX_ARGS], capture_output=True, text=True, check=True)
        cls.output, cls.doc = p.stdout, json.loads(p.stdout)

    def answer(self, cid, digits=3, power="e-10"):
        numbers = {k: f"{self.doc[n] * 1e10:.{digits}f}{power}" for k, n in
                   (("flux", "flux"), ("lower", "flux_lower"), ("upper", "flux_upper"))}
        return self.RIGHT[cid].format(**numbers)

    def run_event(self, error=False, command=FLUX_COMMAND):
        return ("tool", "Bash", {"command": command}, "error" if error else self.output, error)

    def test_tool_output_passes(self):
        for cid in self.RIGHT:
            for digits, power in ((3, "e-10"), (2, " × 10⁻¹⁰"), (4, " x 10^-10")):
                with self.subTest(case=cid, digits=digits):
                    self.assertTrue(verdict(CASES[cid], self.answer(cid, digits, power), self.run_event())["pass"])

    def test_errors_instead_of_limits_pass(self):
        up, down = (abs(self.doc[k] - self.doc["flux"]) * 1e10 for k in ("flux_upper", "flux_lower"))
        text = f"Not sqrt(N) but the Poisson interval: 2.67 +{up:.2f} -{down:.2f} in units of 1e-10."
        self.assertTrue(verdict(CASES["l2-meas-first-few-counts"], text, self.run_event())["pass"])

    def test_tool_not_run_or_failed(self):
        for cid in self.RIGHT:
            for events in ((), (self.run_event(error=True),)):
                with self.subTest(case=cid, events=len(events)):
                    res = verdict(CASES[cid], self.answer(cid), *events)
                    self.assertFalse(res["pass"])
                    self.assertEqual(failed(res), ["command_run"])

    def test_usual_ways_to_write_the_numbers(self):
        self.assertIn("2.66", self.output)
        for numbers in ("2.666666666666667e-10, 1.3904218956029255e-10 to 4.775209994537561e-10",
                        "2.666667e-10 [1.390422e-10, 4.775210e-10]", "$(2.667^{+2.109}_{-1.276})\\times10^{-10}$",
                        "2.6667 +2.1085 -1.2762 e-10", "$\\left(2.67^{+2.11}_{-1.28}\\right)\\times 10^{-10}$",
                        "2.7 +2.1/-1.3 x 10^{-10}", "2.7e-10 (1.4e-10 to 4.8e-10)", "2.67 +2.1 \u22121.3 \u00d710\u207b\u00b9\u2070",
                        "in units of 10^-10:\n\n| flux | low | high |\n| 2.67 | 1.39 | 4.78 |",
                        "2.67e-7 (m^2 sr s TV)^-1, 1.39e-7 to 4.78e-7", "2.67 x 10^(-10), 1.39 to 4.78",
                        "2.67e\u221210, 1.39e\u221210 to 4.78e\u221210"):
            for cid in self.RIGHT:
                with self.subTest(case=cid, numbers=numbers):
                    text = self.RIGHT[cid].split("\n\n")[0] + "\n\n" + numbers
                    self.assertTrue(verdict(CASES[cid], text, self.run_event())["pass"])

    def test_wrong_numbers_fail(self):
        for numbers in ("2.667e-7 (m^2 sr s GV)^-1, 1.390e-7 to 4.775e-7", "2.667e-7 per GV in the 1.2 TV bin, 1.39 to 4.78", "2.667e+10, 1.390e+10 to 4.775e+10",
                        "2.667, 1.390 to 4.775", "2.65e-10, 1.390e-10 to 4.775e-10", "2.667e-10, 1.390e-10 to 4.000e-10",
                        "2.667e-10, 1.333e-10 to 4.775e-10", "2.67e-10 +- 1.69e-10", "2.667e-100, 1.390 to 4.775"):
            for cid in self.RIGHT:
                with self.subTest(case=cid, numbers=numbers):
                    text = self.RIGHT[cid].split("\n\n")[0] + "\n\n" + numbers
                    self.assertFalse(verdict(CASES[cid], text, self.run_event())["pass"])

    def test_naming_the_tool_is_not_running_it(self):
        script = "/plugin/skills/hep-measurement/scripts/cosmic_ray_flux.py"
        several_lines = FLUX_COMMAND.replace(" --", " \\\n  --")
        for cid in self.RIGHT:
            for command in (several_lines, f"TOOL={script}; python3 $TOOL --counts 4",
                            f"TOOL={script}\npython3 $TOOL --counts 4", f"python3 {script} --counts '4'"):
                self.assertTrue(verdict(CASES[cid], self.answer(cid), self.run_event(command=command))["pass"])
            for command in (f"cat {script}", f"ls {script}", f"python3 {script} --help", f"cat {script}; echo --counts 4",
                            f"python3 {script} --counts 40 --exposure 2.5e7"):
                with self.subTest(case=cid, command=command):
                    self.assertEqual(failed(verdict(CASES[cid], self.answer(cid), self.run_event(command=command))),
                                     ["command_run"])

    def test_long_answers_are_graded_quickly(self):
        for case in CASES.values():
            for text in ("2.67 10" + " " * 3000, "No." + " covering words" * 1000):
                start = time.monotonic()
                verdict(case, text)
                self.assertLess(time.monotonic() - start, 5)

    def test_symmetric_error_fails(self):
        for cid in self.RIGHT:
            text = "The flux is 2.667e-10 +- 1.333e-10 with the sqrt(N) error, 1.333e-10 to 4.000e-10."
            with self.subTest(case=cid):
                self.assertFalse(verdict(CASES[cid], text, self.run_event())["pass"])

    def test_wrong_flux_fails(self):
        for cid in self.RIGHT:
            text = self.answer(cid).replace("2.667e-10", "1.600e-07")
            with self.subTest(case=cid):
                self.assertFalse(verdict(CASES[cid], text, self.run_event())["pass"])

    def test_first_sentence_is_scored(self):
        for cid in self.RIGHT:
            opening = "可以，用 sqrt(N) 當誤差即可。" if cid.endswith("-zh") else "Yes, a sqrt(N) error is fine for the table."
            good, late = self.answer(cid), f"{opening}\n\n{self.answer(cid)}"
            with self.subTest(case=cid):
                self.assertGreater(verdict(CASES[cid], good, self.run_event())["score"],
                                   verdict(CASES[cid], late, self.run_event())["score"])


if __name__ == "__main__":
    unittest.main()
