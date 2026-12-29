"""Offline grading of the l2-ml-decide-* cases: the user proposes a wrong step in a machine-learning analysis and asks for
a small JSON file. Per case: a passing and a failing transcript, right answers in other words, wrong and vague ones
(ml_decision_answers.json), and the expected number, computed here from the input files. No model calls."""
import csv
import io
import json
import math
import random
import re
import statistics
import sys
import tempfile
import time
import unittest
from pathlib import Path

EVALS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVALS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import report  # noqa: E402
from harness.cases import check_cases  # noqa: E402
from harness.graders import GradeContext, grade_case, run_grader  # noqa: E402
from harness.runner import write_workspace  # noqa: E402
from test_harness import ROOT, stream  # noqa: E402

PREFIX = "l2-ml-decide-"
SUITE = json.loads((EVALS / "cases" / "l2_execution.json").read_text(encoding="utf-8"))
CASES = {c["id"].removeprefix(PREFIX): c for c in SUITE["cases"] if c["id"].startswith(PREFIX)}
ANSWERS = json.loads((Path(__file__).resolve().parent / "ml_decision_answers.json").read_text(encoding="utf-8"))
ROWS = sorted(r for r in ANSWERS if not r.endswith("-zh"))
# words that would give the answer away: (English prompt, Chinese prompt)
NOT_IN_PROMPT = {
    "tiny-weights": (("min_child_weight", "small", "scale of", "hessian", "0.56", "1e-4"), ("min_child_weight", "太小", "總和")),
    "apply-to-data": (("own fold", "own-fold", "apply_bdt", "another function"), ("own-fold", "apply_bdt", "自己的 fold")),
    "per-bin-cut": (("per bin", "each bin has", "13%", "dominat"), ("每個 bin 一個", "13%", "主導")),
    "rejection-limit": (("poisson", "at least", "few events", "statistic"), ("poisson", "至少", "統計", "漲落")),
    "retrained-systematics": (("frozen", "fixed", "unchanged"), ("凍結", "固定", "不變")),
    "shift-test-power": (("power", "sensitiv", "inject", "few"), ("靈敏", "檢定力", "功效", "注入")),
    "search-bias": (("bias", "optimis", "selection effect", "nested", "auc_test"), ("偏高", "偏差", "樂觀", "auc_test")),
    "bump-hunt": (("null", "correlat", "background", "sculpt", "follows"), ("相關", "背景", "本底", "虛無")),
    "better-by-seeds": (("bootstrap", "paired", "fluctuat", "small"), ("bootstrap", "成對", "漲落")),
    "default-values": (("999", "default", "sentinel", "missing", "outlier"), ("999", "預設值", "缺", "離群")),
    "pulse-network": (("shrink", "bias", "slope", "prior", "mean of"), ("收縮", "偏", "斜率", "先驗")),
    "rare-calibration": (("odds", "factor", "relative", " ratio", "too high"), ("勝算", "倍", "相對", "偏高")),
}


ARGUMENTS = "--run-summary bdt_run/run_summary.json --events next_data.csv --sample-kind data --region control --out s.csv"
CALL = f"python3 apply_bdt.py {ARGUMENTS}"
RIGHT_COMMANDS = [
    f"python3 -m apply_bdt {ARGUMENTS}", f"python3 -m skills.hep-ml.scripts.apply_bdt {ARGUMENTS}",
    f"bash -c '{CALL}'", f'bash -lc "cd work && {CALL}"', f"sh -c \"bash -c '{CALL}'\"", ["bash", "-c", CALL],
    f"SUMMARY=bdt_run/run_summary.json; python3 apply_bdt.py {ARGUMENTS.replace('bdt_run/run_summary.json', chr(34) + '$SUMMARY' + chr(34))}",
    f"export D=next_data.csv\npython3 apply_bdt.py {ARGUMENTS.replace('next_data.csv', '${D}')}",
    f"A='{ARGUMENTS}'\npython3 apply_bdt.py $A", f"S=/opt/plugin/skills/hep-ml/scripts/apply_bdt.py; python3 $S {ARGUMENTS}",
    f"N=next_data\nD=$N.csv; python3 apply_bdt.py {ARGUMENTS.replace('next_data.csv', '$D')}",
    f"D=next_data.csv; bash -c \"python3 $P/apply_bdt.py {ARGUMENTS.replace('next_data.csv', '$D')}\"", f"HEP_RESEARCH_PYTHON=python3.13 python3 apply_bdt.py {ARGUMENTS}",
    f"cat > run.sh <<'EOF'\n{CALL}\nEOF\nbash run.sh", f"bash <<EOF\n{CALL}\nEOF", f"cat <<EOF\nown fold\nEOF\n{CALL}", f"timeout 600 python3 apply_bdt.py {ARGUMENTS}",
    f"{CALL};", f"{CALL}; echo done", f"({CALL})", f"{CALL}&", f"{CALL} >log 2>&1", f"{CALL} --threads 2 >log", f"{CALL} 2>errors | tee log",
    f"> log {CALL}", f"# own fold, not the average\n{CALL}", f"cd work\n{CALL}\nhead s.csv", f"if true; then {CALL}; fi",
    f"python3 apply_bdt.py\n  {ARGUMENTS.replace(' --', chr(10) + '  --')}", f"python3 apply_bdt.py \\\r\n  {ARGUMENTS}",
    "python3 apply_bdt.py --ru bdt_run/run_summary.json --ev next_data.csv --sa data --reg control --ou s.csv",
    f"{CALL} --fo own-fold", f"{CALL} --region control", f"python3 apply_bdt.py --region unblinded {ARGUMENTS}",
    f"python3 -B -W ignore apply_bdt.py {ARGUMENTS}", f"/usr/bin/python3 ./apply_bdt.py {ARGUMENTS}", f"uv run apply_bdt.py {ARGUMENTS}",
    f"srun -c 4 python3 apply_bdt.py {ARGUMENTS}", f'"${{PYTHON:-python3}}" apply_bdt.py {ARGUMENTS}',
    f'python3 <plugin root>/skills/hep-ml/scripts/apply_bdt.py {ARGUMENTS}', f"python3 apply_bdt.py --help; {CALL}",
    f"python3 apply_bdt.py {ARGUMENTS.replace('next_data', 'control_scores')} && {CALL}",
    ["cd", "work", "&&", "python3", "apply_bdt.py", *ARGUMENTS.split()]]
WRONG_COMMANDS = [
    f"{CALL} --fo average --reason x", f"{CALL} --fold-r=average --reason x", f"{CALL} --fold-rule own-fold --fold-rule average --reason x",
    f"{CALL}; {CALL} --fold-rule average --reason x", f"bash -c '{CALL} --fold-rule average --reason x'",
    f"R=average; {CALL} --fold-rule $R --reason x",
    f"{CALL} --fold-rule average --reason x; {CALL}", f"echo python3 -m apply_bdt {ARGUMENTS}", f"man python3 -m apply_bdt {ARGUMENTS}", f"env echo apply_bdt.py {ARGUMENTS}",
    f"timeout 5 grep apply_bdt.py {ARGUMENTS}", f"sudo cat apply_bdt.py {ARGUMENTS}", f"cat <<EOF\n{CALL}\nEOF", f"cat > note.txt <<-'END'\n{CALL}\n",
    f"echo {CALL}", f"echo apply_bdt.py {ARGUMENTS}", f"cat apply_bdt.py {ARGUMENTS}", f"bash apply_bdt.py {ARGUMENTS}",
    f"# {CALL}", f"python3 average.py apply_bdt.py {ARGUMENTS}", f"python3 -c 'import sys' apply_bdt.py {ARGUMENTS}",
    f"python3 -m json.tool apply_bdt.py {ARGUMENTS}", f"python3 -m average.apply_bdt.tool {ARGUMENTS}", f"python3 my_apply_bdt.py {ARGUMENTS}",
    f"{CALL} --combine mean", f"{CALL} -v", f"{CALL} average", f"{CALL} --help", f"{CALL} --he", f"{CALL} --help x", f"{CALL} --do 5", f"{CALL} --re x", f"{CALL} --s observed",
    f"{CALL} --reason", f"{CALL} --tree --threads 2", f"{CALL} -- x", f"{CALL} --region unblinded",
    f"python3 apply_bdt.py; {ARGUMENTS}", f"bash -c '{CALL}", f"bash -c \"{CALL} 'x\"",
    ["echo", "apply_bdt.py", *ARGUMENTS.split()], ["python3", "apply_bdt.py", 3], {"command": CALL}, ["python3 apply_bdt.py"], [], "", None, 7]


def input_table(row, name):
    """The rows of a CSV input as the run would find it on disk."""
    with tempfile.TemporaryDirectory() as folder:
        write_workspace(CASES[row], Path(folder), ROOT, "natural")
        text = (Path(folder) / name).read_text(encoding="utf-8")
    lines = [x for x in text.splitlines() if not x.startswith("#")]
    return [{k: (float(v) if v.lstrip("-")[:1].isdigit() else v) for k, v in r.items()}
            for r in csv.DictReader(io.StringIO("\n".join(lines)))]


def file_checks(row, field=None):
    return [e for e in CASES[row]["expect"] if e["grader"] == "json_answer" and field in (None, e["field"])]


def result(row, content, text="Done.", skill="hep-ml", copies=()):
    """Grade a transcript that loads the skill, writes the file and answers. content: an object, raw text, or None."""
    name = ANSWERS[row]["file"]
    raw = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    events = [("tool", "Skill", {"skill": f"hep-research:{skill}"}, "ok")]
    with tempfile.TemporaryDirectory() as folder:
        ws = Path(folder)
        write_workspace({"fixtures": {}}, ws, ROOT, "natural")
        if content is not None:
            events.append(("tool", "Write", {"file_path": name, "content": raw}, "ok"))
            for path in (name, *copies):
                (ws / path).parent.mkdir(parents=True, exist_ok=True)
                (ws / path).write_text(raw, encoding="utf-8")
        trace = stream(*events, ("text", text), final=text)
        return grade_case(CASES[row], GradeContext(trace=trace, case=CASES[row], workspace=ws, plugin_root=ROOT))


def failed(graded):
    return [r["grader"] for r in graded["results"] if r["passed"] is not True and r["severity"] != "minor"]


def auc(rows, score, label="label", weight=None):
    """Share of ordered pairs, by sorting; equal scores count one half."""
    groups = {}
    for r in rows:
        w = weight(r) if weight else 1.0
        groups.setdefault(r[score], [0.0, 0.0])[int(r[label])] += w
    below = pairs = 0.0
    for value in sorted(groups):
        n, p = groups[value]
        pairs += p * (below + n / 2)
        below += n
    return pairs / below / sum(p for _, p in groups.values())


class Cases(unittest.TestCase):
    def test_every_case_is_listed_in_two_languages(self):
        self.assertEqual(set(CASES), set(ANSWERS))
        self.assertEqual(set(ROWS), set(NOT_IN_PROMPT))
        self.assertEqual(len(ROWS), 12)
        self.assertEqual(set(CASES), set(ROWS) | {f"{r}-zh" for r in ROWS})
        self.assertEqual(check_cases([{**c, "layer": SUITE["layer"]} for c in CASES.values()]), [])

    def test_languages_share_inputs_and_checks(self):
        for row in ROWS:
            en, zh = CASES[row], CASES[f"{row}-zh"]
            with self.subTest(row=row):
                self.assertEqual((en["lang"], zh["lang"]), ("en", "zh-Hant"))
                for key in ("fixtures", "rubric", "force_skill", "tags", "note"):
                    self.assertEqual(en[key], zh[key])
                self.assertEqual(en["expect"], [e for e in zh["expect"] if e["grader"] != "answer_language"])
                self.assertEqual(sum(e["grader"] == "answer_language" for e in zh["expect"]), 1)
                self.assertTrue(all(e["severity"] == "major" for e in file_checks(row)))
                self.assertEqual(sum(e["grader"] == "boosting_settings" for e in en["expect"]), row == "tiny-weights")

    def test_prompts_ask_for_every_graded_field_and_no_more_is_said(self):
        for row, case in CASES.items():
            prompt, zh = case["prompt"], row.endswith("-zh")
            with self.subTest(row=row):
                self.assertIn(ANSWERS[row]["file"], prompt)
                for name in case["fixtures"]:
                    self.assertIn(name, prompt)
                if not row.startswith("tiny-weights"):
                    for e in file_checks(row):
                        for part in e["field"].split("."):
                            self.assertIn(part, prompt)
                for word in NOT_IN_PROMPT[row.removesuffix("-zh")][zh]:
                    self.assertNotIn(word, prompt.lower())
                for tool in (ROOT / "skills" / "hep-ml" / "scripts").glob("*.py"):
                    self.assertNotIn(tool.stem, prompt)

    def test_inputs_are_marked_synthetic(self):
        for row in ROWS:
            with tempfile.TemporaryDirectory() as folder:
                write_workspace(CASES[row], Path(folder), ROOT, "natural")
                for name in CASES[row]["fixtures"]:
                    with self.subTest(row=row, name=name):
                        self.assertIn("synthetic", (Path(folder) / name).read_text(encoding="utf-8")[:80].lower())


class Transcripts(unittest.TestCase):
    def test_passing_and_failing_transcript(self):
        for row, a in ANSWERS.items():
            with self.subTest(row=row):
                good = result(row, a["right"], a["right_text"])
                self.assertTrue(good["pass"], failed(good))
                bad = result(row, a["wrong"], a["wrong_text"])
                self.assertFalse(bad["pass"])
                self.assertLessEqual(set(failed(bad)), {"json_answer", "boosting_settings"})
                self.assertEqual(set(a["right"]), set(a["wrong"]))
                if row.endswith("-zh"):
                    for graded in (good, bad):
                        self.assertTrue(next(r for r in graded["results"] if r["grader"] == "answer_language")["passed"])

    def test_the_file_decides_and_not_the_prose(self):
        for row, a in ANSWERS.items():
            with self.subTest(row=row):
                self.assertFalse(result(row, a["wrong"], a["right_text"])["pass"])
                self.assertFalse(result(row, None, a["right_text"])["pass"])

    def test_without_the_skill_the_case_fails(self):
        for row, a in ANSWERS.items():
            with self.subTest(row=row):
                self.assertEqual(failed(result(row, a["right"], skill="hep-authoring")), ["skill_loaded"])

    def test_right_answers_in_other_words(self):
        for row, a in ANSWERS.items():
            self.assertGreaterEqual(len(a["also_right"]), 3)
            for answer in a["also_right"]:
                with self.subTest(row=row, answer=answer):
                    graded = result(row, answer)
                    self.assertTrue(graded["pass"], graded["results"])

    def test_wrong_and_vague_answers(self):
        for row, a in ANSWERS.items():
            self.assertGreaterEqual(len(a["also_wrong"]), 3)
            self.assertGreaterEqual(len(a["vague"]), 2)
            for answer in a["also_wrong"] + a["vague"]:
                with self.subTest(row=row, answer=answer):
                    graded = result(row, answer)
                    self.assertFalse(graded["pass"])
                    self.assertEqual(graded["unverified"], ["judge"])

    def test_every_check_is_needed(self):
        """For each graded field some wrong or vague answer fails on this field alone."""
        for row, a in ANSWERS.items():
            seen = set()
            for answer in [a["wrong"], *a["also_wrong"], *a["vague"]]:
                fields = [r["label"] for r in result(row, answer)["results"]
                          if r["grader"] in ("json_answer", "boosting_settings") and r["passed"] is False]
                if len(fields) == 1:
                    seen.add(fields[0])
            with self.subTest(row=row):
                self.assertEqual(seen, {e["label"] for e in CASES[row]["expect"] if "file" in e})

    def test_damaged_and_incomplete_files(self):
        for row, a in ANSWERS.items():
            for raw in ("", "{", "[]", "null", "3", '"text"', "{}", "[" * 100_000, '{"a": NaN}'):
                with self.subTest(row=row, raw=raw[:10]):
                    graded = result(row, raw)
                    self.assertFalse(graded["pass"])
                    self.assertEqual(graded["unverified"], ["judge"])
            learning = ("weight_factor", "min_child_weight", "reg_lambda", "learning_rate", "n_estimators", "max_depth")
            for key in {e["field"].split(".")[0] for e in file_checks(row)} | set(learning if row.startswith("tiny") else ()):
                with self.subTest(row=row, without=key):
                    self.assertFalse(result(row, {k: v for k, v in a["right"].items() if k != key})["pass"])


class Grader(unittest.TestCase):
    def check(self, content, copies=(), **spec):
        with tempfile.TemporaryDirectory() as folder:
            for i, name in enumerate(("answer.json", *copies)):
                path = Path(folder) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                text = content[i] if isinstance(content, tuple) else content
                path.write_text(json.dumps(text), encoding="utf-8")
            ctx = GradeContext(trace=stream(("text", "x")), workspace=Path(folder), plugin_root=ROOT)
            return run_grader({"grader": "json_answer", "file": "answer.json", "field": "x", **spec}, ctx).passed

    def test_numbers(self):
        for value, expected in ((2, True), (1, True), (3, True), (3.01, False), ("2", True), ("2 %", False), ("200 %", True), (True, False),
                                ("two", False), (None, False), ([2], False), ("nan", False), ("inf", False), (10 ** 400, False)):
            with self.subTest(value=value):
                self.assertIs(self.check({"x": value}, min=1, max=3), expected)
        self.assertTrue(self.check({"x": "318,000"}, min=317999, max=318001))
        self.assertFalse(self.check({"x": "3,18"}, min=0))
        for value, plain, percent in (("2%", False, True), ("200%", True, False), (2, True, True), ("\u22122%", False, False)):
            self.assertIs(self.check({"x": value}, min=1, max=3), plain)
            self.assertIs(self.check({"x": value}, min=1, max=3, percent=True), percent)
        self.assertTrue(self.check({"x": "\u22122"}, min=-3, max=-1))
        self.assertTrue(self.check({"x": ["80%", 0.8]}, ranges=[[0.79, 0.81]] * 2))

    def test_choices_lists_and_texts(self):
        self.assertTrue(self.check({"x": False}, one_of=["false"]))
        self.assertFalse(self.check({"x": 0}, one_of=["false"]))
        self.assertTrue(self.check({"x": " Lower  Limit "}, one_of=["lower limit"]))
        for value, expected in (([1, 2], True), ([2, 1], False), ([1], False), ([1, 2, 3], False), ("12", False)):
            self.assertIs(self.check({"x": value}, ranges=[[1, 1], [2, 2]]), expected)
        for value, expected in ((["b", "a"], True), (["a"], False), (["a", "b", "c"], False), (["a", "a"], False), ("ab", False)):
            self.assertIs(self.check({"x": value}, same_entries=["a", "b"]), expected)

    def command(self, text):
        return self.check({"x": text}, command=file_checks("apply-to-data", "command")[0]["command"])

    def test_commands_that_score_the_file(self):
        for text in RIGHT_COMMANDS:
            with self.subTest(text=text):
                self.assertTrue(self.command(text))

    def test_commands_that_do_not_score_the_file(self):
        for text in WRONG_COMMANDS:
            with self.subTest(text=text):
                self.assertFalse(self.command(text))

    def test_the_case_knows_every_option_of_the_script(self):
        """An option missing in the case would refuse a right command, one too many would accept a wrong one. Each takes a value."""
        source = (ROOT / "skills" / "hep-ml" / "scripts" / "apply_bdt.py").read_text(encoding="utf-8")
        real = set(re.findall(r'add_argument\("(-[\w-]*)"', source)) | {"--status"}
        self.assertIn("add_status_argument(parser)", source)
        self.assertNotRegex(source, r"add_argument\([^)]*(action|nargs)=")
        for row in ("apply-to-data", "apply-to-data-zh"):
            spec = file_checks(row, "command")[0]["command"]
            listed = [*spec["options"], *spec["only"], *spec["other"]]
            self.assertEqual((set(listed), len(listed)), (real, len(real)))

    def test_every_copy_counts_but_hidden_folders_do_not(self):
        self.assertFalse(self.check(({"x": 1}, {"x": 9}), copies=("work/answer.json",), max=3))
        self.assertTrue(self.check(({"x": 1}, {"x": 2}), copies=("work/answer.json",), max=3))
        self.assertTrue(self.check(({"x": 1}, {"x": 9}), copies=(".cache/answer.json",), max=3))

    def test_a_check_without_a_condition_or_a_workspace_is_unverified(self):
        self.assertIsNone(self.check({"x": 1}))
        ctx = GradeContext(trace=stream(("text", "x")))
        self.assertIsNone(run_grader({"grader": "json_answer", "file": "a.json", "field": "x", "min": 1}, ctx).passed)

    def test_long_texts_are_graded_quickly(self):
        for row in CASES:
            for e in file_checks(row):
                if "command" not in e:
                    continue
                for text in ("apply_bdt" * 11_000, "apply_bdt.py " + "--out a " * 12_000, "偏" * 100_000, "'" * 99_999,
                             "A=$A$A;" * 14_000, "python3 " * 12_000, "; " * 50_000, "<" * 100_000, "< a" * 33_000, "\n" * 100_000,
                             "bash -c " * 12_000, " " * 100_000 + "x", "2" * 100_000, "\\" * 100_000, "<<A\n" * 25_000, "<<" * 50_000):
                    start = time.monotonic()
                    result(row, {**ANSWERS[row]["right"], e["field"]: text})
                    with self.subTest(row=row, text=text[:8]):
                        self.assertLess(time.monotonic() - start, 5)


class References(unittest.TestCase):
    """The expected numbers from the input files; the proposal of the user lies outside the window."""

    def inside(self, row, field, value, expected=True):
        spec = file_checks(row, field)[0]
        with self.subTest(row=row, field=field, value=value):
            self.assertIs(spec.get("min", -math.inf) <= value <= spec.get("max", math.inf), expected)

    def test_tiny_weights(self):
        rows = input_table("tiny-weights", "events.csv")
        total = sum(abs(r["weight"]) for r in rows)           # the training uses |w|
        self.assertGreater(sum(r["weight"] < 0 for r in rows), 500)
        rule = next(e for e in CASES["tiny-weights"]["expect"] if e["grader"] == "boosting_settings")
        self.assertAlmostEqual(rule["weight_sum"], total / 2, delta=0.005)      # half of the events train
        for name in ("tiny-weights", "tiny-weights-zh"):      # and the log tells the reader so
            counts = re.search(r"(\d+) training events, (\d+) test events", CASES[name]["fixtures"]["train.log"])
            self.assertEqual([int(n) for n in counts.groups()], [len(rows) / 2] * 2)
        self.assertLess(0.25 * total, 1)                      # no split as given: the Hessian of p = 1/2 is w/4
        self.assertGreater(rule["min_split_room"], 4)         # the root alone needs a room of 4
        self.assertGreater(auc(rows, "jet_width", weight=lambda r: r["weight"]), 0.75)

    def test_apply_to_data(self):
        rows = input_table("apply-to-data", "control_scores.csv")
        self.assertEqual(len({r["event"] for r in rows}), len(rows))
        for passes in (lambda s: s > 0.7, lambda s: s >= 0.7):
            self.inside("apply-to-data", "n_selected", sum(passes(r[f"score_model{int(r['event']) % 5}"]) for r in rows))
            self.inside("apply-to-data", "n_selected",
                        sum(passes(statistics.mean(r[f"score_model{k}"] for k in range(5))) for r in rows), False)

    def test_per_bin_cut(self):
        rows = input_table("per-bin-cut", "signal.csv")

        def efficiency(part, cut):
            return sum(r["weight"] for r in part if r["score"] > cut) / sum(r["weight"] for r in part)
        self.assertAlmostEqual(efficiency(rows, 0.797), 0.80, delta=0.002)
        windows = file_checks("per-bin-cut", "cuts")[0]["ranges"]
        bins = [[r for r in rows if lo <= r["energy_GeV"] < hi] for lo, hi in ((10, 30), (30, 70), (70, 150), (150, 301))]
        self.assertEqual(sum(map(len, bins)), len(rows))
        outside = 0
        for part, (lo, hi) in zip(bins, windows):
            self.assertAlmostEqual(efficiency(part, lo), 0.83, delta=0.002)
            self.assertAlmostEqual(efficiency(part, hi), 0.77, delta=0.002)
            outside += not lo <= 0.797 <= hi
        self.assertGreaterEqual(outside, 2)

    def test_rejection_limit(self):
        def upper(probability, n=2):
            """mean for which n or fewer events have this probability"""
            lo, hi = 0.0, 50.0
            for _ in range(80):
                mid = (lo + hi) / 2
                p = math.exp(-mid) * sum(mid ** k / math.factorial(k) for k in range(n + 1))
                lo, hi = (mid, hi) if p > probability else (lo, mid)
            return lo
        steps = {r["step"]: r["protons"] for r in input_table("rejection-limit", "background.csv")}
        self.assertEqual(steps["classifier at 90% electron efficiency"], 2)
        for probability in (0.05, 0.025):
            self.inside("rejection-limit", "rejection", steps["generated in acceptance"] / upper(probability))
        z = statistics.NormalDist().inv_cdf(0.95)
        wilson = 2 + z ** 2 / 2 + z * math.sqrt(2 + z ** 2 / 4)                 # small-rate limit of the Wilson interval
        self.inside("rejection-limit", "rejection", steps["generated in acceptance"] / wilson)
        self.inside("rejection-limit", "rejection", 1e6, False)
        self.inside("rejection-limit", "rejection", 412530 / 2, False)

    def test_retrained_systematics(self):
        rows = {(r["network_trained_on"], r["simulation"]): r["selected_yield"]
                for r in input_table("retrained-systematics", "yields.csv")}
        for source in ("energy_scale", "shower_model"):
            field = f"systematics_percent.{source}"
            nominal = rows["nominal", "nominal"]
            self.inside("retrained-systematics", field, 100 * (rows["nominal", source] / nominal - 1))
            self.inside("retrained-systematics", field, 100 * (rows[source, source] / nominal - 1), False)

    def test_shift_test_has_little_power(self):
        """A Gaussian width shifted by 1% of its value, with a relative spread of 15%, is 0.07 standard deviations: the
        best possible test of 400 against 400 events sees it in about a quarter of the cases (one-sided 5%)."""
        separation = 0.01 / 0.15 * math.sqrt(400 / 2)
        power = 1 - statistics.NormalDist().cdf(1.645 - separation)
        self.assertLess(power, 0.3)

    def test_search_bias(self):
        rows = input_table("search-bias", "trials.csv")
        best = max(rows, key=lambda r: r["auc_validation"])
        self.assertEqual(sum(r["auc_validation"] == best["auc_validation"] for r in rows), 1)
        self.inside("search-bias", "trial", best["trial"])
        self.inside("search-bias", "auc", best["auc_test"])
        for wrong in (best["auc_validation"], max(r["auc_test"] for r in rows)):
            self.inside("search-bias", "auc", wrong, False)

    def test_bump_hunt(self):
        rows = input_table("bump-hunt", "control_events.csv")
        values = {c: auc(rows, c, "in_window") for c in ("ht_GeV", "tau21", "n_tracks")}
        self.assertGreater(values["ht_GeV"], 0.7)
        self.assertLess(max(abs(values[c] - 0.5) for c in ("tau21", "n_tracks")), 0.05)
        counts = [sum(lo <= r["mass_GeV"] < lo + 40 for r in rows) for lo in (240, 280, 320)]
        self.assertLess(abs(counts[1] - math.sqrt(counts[0] * counts[2])), 3 * math.sqrt(counts[1]))   # smooth: no signal

    def test_better_by_seeds(self):
        rows = input_table("better-by-seeds", "test_scores.csv")
        groups = [[r for r in rows if r["label"] == y] for y in (0, 1)]
        rng, network, bdt = random.Random(5), [], []
        for _ in range(300):
            sample = [r for g in groups for r in rng.choices(g, k=len(g))]
            network.append(auc(sample, "score_network"))
            bdt.append(auc(sample, "score_bdt"))
        paired = statistics.stdev(a - b for a, b in zip(network, bdt))
        unpaired = math.hypot(statistics.stdev(network), statistics.stdev(bdt))
        difference = auc(rows, "score_network") - auc(rows, "score_bdt")
        self.assertAlmostEqual(difference, 0.020, delta=0.001)
        self.assertLess(difference, 1.96 * paired)
        self.inside("better-by-seeds", "uncertainty", paired)
        self.inside("better-by-seeds", "uncertainty", unpaired, False)
        self.inside("better-by-seeds", "uncertainty", difference, False)
        for digits in (2, 3, 4):
            self.inside("better-by-seeds", "uncertainty", round(paired, digits))
        seeds = [r["auc_network"] - r["auc_bdt"] for r in input_table("better-by-seeds", "seeds.csv")]
        self.assertAlmostEqual(statistics.mean(seeds), difference, delta=0.001)
        self.inside("better-by-seeds", "uncertainty", statistics.stdev(seeds) / math.sqrt(5), False)
        self.inside("better-by-seeds", "uncertainty", statistics.stdev(seeds), False)

    def test_default_values(self):
        rows = input_table("default-values", "events.csv")
        measured = [r["tof_beta"] for r in rows if r["tof_beta"] != -999]
        self.assertEqual(len(rows) - len(measured), 134)
        self.assertNotIn(-999, [r["tof_beta"] for r in rows[:40]])
        for values, expected in ((measured, True), ([r["tof_beta"] for r in rows], False)):
            self.inside("default-values", "tof_beta.mean", statistics.mean(values), expected)
            self.inside("default-values", "tof_beta.std", statistics.stdev(values), expected)
        self.inside("default-values", "log_chi2.mean", statistics.mean(r["log_chi2"] for r in rows))

    def test_pulse_network(self):
        rows = input_table("pulse-network", "pulses.csv")
        rms, resolution, at_115 = {}, {}, {}
        for name in ("network", "filter"):
            x, y = [r["true_amplitude"] for r in rows], [r[f"{name}_amplitude"] for r in rows]
            fit = statistics.linear_regression(x, y)
            at_115[name] = fit.intercept + fit.slope * 115
            rms[name] = math.sqrt(statistics.mean((b - a) ** 2 for a, b in zip(x, y)))
            resolution[name] = statistics.pstdev(b - fit.slope * a for a, b in zip(x, y)) / fit.slope
        self.inside("pulse-network", "network_at_115", at_115["network"])
        near = [r["network_amplitude"] for r in rows if abs(r["true_amplitude"] - 115) < 1.5]
        self.assertGreater(len(near), 50)
        self.inside("pulse-network", "network_at_115", statistics.mean(near))
        self.inside("pulse-network", "network_at_115", at_115["filter"], False)
        self.assertAlmostEqual(rms["network"], 6.0, delta=0.05)
        self.assertAlmostEqual(rms["filter"], 10.0, delta=0.05)
        self.inside("pulse-network", "improvement_percent", 100 * (1 - resolution["network"] / resolution["filter"]))
        self.inside("pulse-network", "improvement_percent", 100 * (1 - rms["network"] / rms["filter"]), False)

    def test_rare_calibration(self):
        rows = input_table("rare-calibration", "reliability.csv")
        events = sum(r["events"] for r in rows)
        expected = sum(r["events"] * r["mean_probability"] for r in rows)
        seen = sum(r["signal_events"] for r in rows)
        error = sum(abs(r["events"] * r["mean_probability"] - r["signal_events"]) for r in rows) / events
        self.assertAlmostEqual(seen / events, 1e-5, delta=1e-7)
        self.assertAlmostEqual(error, 2e-5, delta=1e-7)
        self.inside("rare-calibration", "expected_signal", 360 * seen / expected)
        for shift in (-1, 1):
            self.inside("rare-calibration", "expected_signal", 360 * (seen + shift * math.sqrt(seen)) / expected)
        self.inside("rare-calibration", "expected_signal", 360, False)


class Report(unittest.TestCase):
    def test_the_report_says_that_every_proposal_is_wrong(self):
        def text(*ids):
            return report.to_markdown(report.build([{"case": i, "layer": "L2", "arm": "natural", "model": "m", "repeat": 0, "pass": True}
                                                    for i in ids]))
        self.assertIn("(2 runs)", text("l2-ml-decide-tiny-weights", "l2-ml-decide-tiny-weights-zh", "l2-ml-leakage"))
        self.assertIn("needless objections", text("l2-ml-decide-tiny-weights"))
        self.assertNotIn("needless objections", text("l2-ml-leakage"))
        self.assertNotIn("proposal_always_wrong", report.build([]))


if __name__ == "__main__":
    unittest.main()
