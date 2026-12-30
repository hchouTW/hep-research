"""trigger_emulation_check.py, fast tier: event matching, agreement with intervals, the online-input test against SciPy, the
contract entries, hostile input, and smoke versions of gate C4 with the wrong implementations it must catch. The gate itself is in
test_trigger_emulation_check_gate_*.py (slow tier; design in docs/dev/trigger-selection/registrations.md, C4). All inputs are SYNTHETIC."""
import contextlib
import io
import itertools
import json
import math
import subprocess
import sys
import tempfile
import types
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import special, stats

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "trigger_emulation_check.py"
EFFICIENCY = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
sys.path[:0] = [str(PLUGIN / "docs" / "dev" / "trigger-selection" / "evidence"), str(SCRIPT.parent), str(PLUGIN / "tests" / "contracts")]
import emulation_gate_design as registered  # noqa: E402
import trigger_design_fixtures as designs  # noqa: E402
import trigger_emulation_check as tool  # noqa: E402
from contracts.trigger_design import PROJECT_CHECK  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from core.interpreter_guard import child_flags  # noqa: E402

RATE, EVENTS, LEVEL, SHIFT = 1e-3, 10_000, 0.95, 0.020  # registered design of C4
COVERED_NEEDED, FLAGGED_AT_MOST, FLAGGED_AT_LEAST = 1871, 33, 1980  # of 2000 toys: 0.93538, 1.67 %, 99 %


def covered_toys(toys, seed):
    """Toys whose interval holds the injected disagreement rate, through the per-path comparison of the tool."""
    generator = np.random.default_rng(seed)
    covered = 0
    for _ in range(toys):
        recorded = generator.random(EVENTS) < 0.3
        emulated = recorded ^ (generator.random(EVENTS) < RATE)
        low, high = tool.compare_bits({"path": recorded}, {"path": emulated}, LEVEL)[0][0]["interval"]
        covered += low <= RATE <= high
    return covered


def sorted_distance(first, second):
    """Kolmogorov-Smirnov distance of two sorted samples without ties: it is reached just before or at an event of the first one."""
    below = np.searchsorted(second, first) / second.size
    steps = np.arange(first.size + 1) / first.size
    return max(np.max(steps[1:] - below), np.max(below - steps[:-1]))


def flagged_toys(toys, seed, shift, data_events=registered.DATA_EVENTS, emulated_events=registered.EMULATED_EVENTS, first=0, by_distance=False):
    """Toys flagged by the online-input test for a log-normal input (log-width 1) whose scale is shifted in the data. The samples are drawn
    in increasing order, which leaves the statistic unchanged and saves the sorting of 1.1e6 random numbers per toy.
    The toys before number `first` of the same random stream are drawn and left out, so that two modules can share one gate run.
    by_distance: the same decision in a fifth of the time, from distance >= critical_distance of the tool, with sorted_distance."""
    generator = np.random.default_rng(seed)
    flagged = 0
    for toy in range(first + toys):
        uniforms = [registered.sorted_uniforms(generator, n) for n in (emulated_events, data_events)]
        if toy < first:
            continue
        emulated, measured = (np.exp(special.ndtri(u)) for u in uniforms)
        if by_distance:
            flagged += sorted_distance(measured * (1 + shift), emulated) >= tool._critical_distance(measured.size, emulated.size, registered.ALPHA)[0]
        else:
            flagged += tool.kolmogorov_smirnov(measured * (1 + shift), emulated, registered.ALPHA)["flagged"]
    return flagged


def missed_or_total(missed_in, half, toys, allowed):
    """The registered clause, at most `allowed` missed of `toys`, for a run in two halves: (number judged, its limit). A half with at most half of
    the allowed misses is judged alone, because two such halves fulfil the clause; one with more misses runs the other half too, and
    the sum is judged. missed_in(first, by_distance) counts the misses among the toys/2 toys from number `first` on. The other half is counted by
    distance, for the time limit of a module; its own module judges it by the p-value."""
    missed = missed_in(half * (toys // 2), False)
    if missed <= allowed // 2:
        return missed, allowed // 2
    return missed + missed_in((1 - half) * (toys // 2), True), allowed


def run(*arguments):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = tool.main(list(map(str, arguments)))
        except SystemExit as stop:
            code = stop.code
    return code, json.loads(out.getvalue())


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, doc):
        path = self.folder / name
        if name.endswith(".npz"):
            np.savez(path, **doc)
        elif isinstance(doc, str):
            path.write_text(doc)
        else:
            path.write_text(json.dumps({k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in doc.items()}))
        return path


class Bits(Folder):
    RECORDED = {"run": [1, 1, 2, 2], "event": [1, 2, 1, 2], "A": [1, 0, 1, 0], "B": [0, 0, 0, 0]}
    EMULATION = {"run": [2, 2, 1, 1], "event": [2, 1, 2, 1], "A": [0, 0, 0, 1], "B": [0, 0, 0, 0]}

    def bits(self, recorded, emulation, *options, key=("run", "event")):
        keys = [x for k in key for x in ("--key", k)]
        return run("bits", "--recorded", self.write("data.json", recorded), "--emulation", self.write("emulation.json", emulation), *keys, *options)

    def test_matching_by_key_and_listed_events(self):
        code, out = self.bits(self.RECORDED, self.EMULATION)
        self.assertEqual((code, out["ok"], out["events_compared"]), (0, True, 4))
        a, b = out["paths"]
        self.assertEqual((a["path"], a["agreeing_events"], a["disagreeing_events"], a["fired_in_data_only"], a["fired_in_emulation_only"]), ("A", 3, 1, 1, 0))
        self.assertEqual(out["disagreeing_events"], [{"key": {"run": 2, "event": 1}, "paths": {"A": {"recorded": 1, "emulation": 0}}}])
        self.assertEqual((a["among_events_fired_in_either"]["events"], b["among_events_fired_in_either"]["result"]), (2, "no-events"))
        self.assertTrue(any("no event fired ['B']" in w for w in out["warnings"]))
        self.assertEqual({k: v for k, v in a.items() if k in out["any_path"]}, out["any_path"])  # B agrees everywhere: any path is A
        self.assertEqual((out["any_path"]["events"], out["any_path"]["disagreement_rate"]), (4, 0.25))
        np.testing.assert_allclose(out["any_path"]["interval"], stats.binomtest(1, 4).proportion_ci(0.95, "exact"), rtol=1e-9)
        self.assertAlmostEqual(out["any_path"]["upper_limit"], stats.beta.isf(0.05, 2, 3), places=9)
        # row by row, without the key, three of four events would disagree
        self.assertEqual(sum(x != y for x, y in zip(self.RECORDED["A"], self.EMULATION["A"])), 3)

    def test_no_disagreement_gives_an_upper_limit(self):
        keys = np.arange(1000)
        code, out = self.bits({"event": keys, "A": keys % 2}, {"event": keys[::-1], "A": keys[::-1] % 2}, key=("event",))
        row = out["paths"][0]
        self.assertEqual((code, row["result"], row["disagreement_rate"], row["disagreeing_events"]), (0, "upper-limit", None, 0))
        self.assertAlmostEqual(row["upper_limit"], 1 - 0.05 ** (1 / 1000), places=14)
        self.assertAlmostEqual(row["interval"][1], 1 - 0.025 ** (1 / 1000), places=12)
        self.assertAlmostEqual(row["among_events_fired_in_either"]["upper_limit"], 1 - 0.05 ** (1 / 500), places=14)
        self.assertEqual(out["disagreeing_events"], [])

    def test_interval_equals_the_efficiency_command(self):
        """efficiency.py interval --method clopper-pearson, run as a subprocess"""
        for count, events in ((0, 50), (7, 10_000), (50, 50)):
            result = subprocess.run([sys.executable, *child_flags(), str(EFFICIENCY), "interval", "--k", str(count), "--n", str(events), "--method",
                                     "clopper-pearson", "--cl", "0.95"], capture_output=True, text=True, timeout=120)
            answer = json.loads(result.stdout)
            interval = tool.disagreement(count, events, 0.95)["interval"]
            np.testing.assert_allclose(interval, self.found_interval(answer), rtol=1e-6, atol=1e-12)

    def found_interval(self, answer):
        """the pair of limits in the report of efficiency.py"""
        if isinstance(answer, dict):
            for low, high in (("lo", "hi"), ("low", "high"), ("lower", "upper")):
                if isinstance(answer.get(low), (int, float)) and isinstance(answer.get(high), (int, float)):
                    return [answer[low], answer[high]]
            for key in ("interval", "result"):
                if key in answer:
                    return self.found_interval(answer[key])
        self.assertIsInstance(answer, list, answer)
        return answer

    def test_unmatched_events(self):
        short = {k: v[:3] for k, v in self.RECORDED.items()}
        code, out = self.bits(short, self.EMULATION)
        self.assertEqual((code, out["ok"], out["status"]), (1, False, "refused"))
        self.assertIn('{"run": 2, "event": 2}', out["error"])
        code, out = self.bits(short, self.EMULATION, "--unmatched", "report")
        self.assertEqual((code, out["events_compared"], out["unmatched_events"]["emulation_only"]), (0, 3, 1))
        self.assertEqual(self.bits({"event": [1], "A": [1]}, {"event": [2], "A": [1]}, "--unmatched", "report", key=("event",))[0], 1)

    def test_large_keys_text_keys_and_listing_limit(self):
        big = 2**62
        recorded, emulation = {"id": [big, big + 1], "A": [1, 1]}, {"id": [big + 1, big], "A": [0, 1]}
        self.assertEqual(self.bits(recorded, emulation, key=("id",))[1]["disagreeing_events"][0]["key"], {"id": big + 1})
        recorded, emulation = {"id": ["b", "a"], "A": [1, 1]}, {"id": ["a", "b"], "A": [0, 0]}
        out = self.bits(recorded, emulation, "--max-listed", "1", key=("id",))[1]
        self.assertEqual((out["disagreeing_events"][0]["key"], len(out["disagreeing_events"]), out["disagreeing_events_total"]), ({"id": "a"}, 1, 2))

    def test_command_gives_the_interval_of_the_gate_function(self):
        """the coverage gate calls compare_bits; the command must give the same numbers"""
        generator = np.random.default_rng(88)
        recorded = generator.random(EVENTS) < 0.3
        emulated = recorded ^ (generator.random(EVENTS) < RATE)
        expected = tool.compare_bits({"path": recorded}, {"path": emulated}, LEVEL)[0][0]
        order = generator.permutation(EVENTS)
        code, out = run("bits", "--recorded", self.write("r.npz", {"id": np.arange(EVENTS), "path": recorded}), "--emulation",
                        self.write("e.npz", {"id": order, "path": emulated[order]}), "--key", "id", "--confidence-level", str(LEVEL))
        self.assertEqual((code, out["paths"][0]), (0, json.loads(json.dumps(tool.plain(expected)))))

    def test_keys_of_all_64_bits_and_labels_with_zeros(self):
        """found in review: integers from 2^63 on, 007 beside 7, and int64 beside uint64 (equal as floats)"""
        big = 2**63 + 5
        for name, recorded in (("a.json", {"id": [big, 1], "A": [1, 0]}), ("a.csv", f"id,A\n{big},1\n1,0\n"), ("a.npz", {"id": np.array([big, 1], dtype=np.uint64), "A": [1, 0]})):
            path = self.write(name, recorded)
            other = self.write("b.json", {"id": [1, big], "A": [0, 0]})
            code, out = run("bits", "--recorded", path, "--emulation", other, "--key", "id")
            self.assertEqual((code, out["disagreeing_events"][0]["key"]), (0, {"id": big}), name)
        path = self.write("z.csv", "id,A\n007,1\n7,0\n")
        self.assertEqual(run("bits", "--recorded", path, "--emulation", path, "--key", "id")[1]["events_compared"], 2)
        near = [2**62, 2**62 + 1]
        out = self.bits({"id": np.array(near, dtype=np.int64), "A": np.array([1, 0])}, {"id": near, "A": [1, 0]}, key=("id",))[1]
        self.assertEqual(out["paths"][0]["disagreeing_events"], 0)
        files = [self.write(f"{kind.__name__}.npz", {"id": np.array(near, dtype=kind), "A": np.array([1, 0])}) for kind in (np.int64, np.uint64)]
        code, out = run("bits", "--recorded", files[0], "--emulation", files[1], "--key", "id")
        self.assertEqual((code, out["events_compared"], out["paths"][0]["disagreeing_events"]), (0, 2, 0))
        for values in ([2**64, 1], [-1, big]):
            code, out = self.bits({"id": values, "A": [1, 0]}, {"id": values, "A": [1, 0]}, key=("id",))
            self.assertEqual((code, "outside 64 bits" in out["error"]), (2, True), out)

    def test_keys_match_only_if_they_are_the_same(self):
        """found in review: Python reads 355100_1_23 and 355100_12_3 as one integer. Whatever a number parser takes for equal stays distinct"""
        def compare(first, second, kinds):
            files = []
            for name, (labels, kind) in zip("ab", zip((first, second), kinds)):
                bits = [1] + [0] * (len(labels) - 1)
                if kind == "csv":
                    files.append(self.write(f"{name}.csv", "event,A\n" + "".join(f"{label},{bit}\n" for label, bit in zip(labels, bits))))
                else:
                    files.append(self.write(f"{name}.{kind}", {"event": np.array(labels) if kind == "npz" else labels, "A": np.array(bits)}))
            return run("bits", "--recorded", files[0], "--emulation", files[1], "--key", "event")
        same_kind = [("csv", "csv"), ("json", "json"), ("npz", "npz"), ("csv", "json"), ("npz", "csv")]
        for first, second in (("355100_1_23", "355100_12_3"), ("+5", "5"), ("-0", "0"), ("007", "7"), ("１２", "12"), ("1 2", "12"), ("36893488147419103233", "36893488147419103232"),
                              ("9007199254740993", "9007199254740992"), ("1_5.5", "15.5"), ("A", "a"), ("1e5x", "100000x"), ("0x10", "16")):
            for kinds in same_kind:
                with self.subTest(first=first, second=second, kinds=kinds):
                    code, out = compare([first, "x1"], [second, "x1"], kinds)
                    self.assertEqual((code, out["status"]), (1, "refused"), out)  # each file has an event that the other has not
                    code, out = compare([first, second], [first, second], kinds)  # distinct labels in one file, and the same file again
                    if all(tool.NUMBER.fullmatch(x) for x in (first, second)) and not all(tool.INTEGER.fullmatch(x) for x in (first, second)):
                        self.assertEqual(code, 2)
                    else:
                        self.assertEqual((code, out["events_compared"], out["disagreeing_events_total"]), (0, 2, 0), out)
        for labels in (["1e5", "100000"], ["1.5", "2"], ["nan", "3"], ["inf", "3"], ["1.", "2"], ["0.10", "0.1"], ["", "3"], ["", "a"], [" a", "b"], ["a\u00a0", "b"]):
            code, out = compare(labels, labels, ("csv", "csv"))
            self.assertEqual((code, "repeated" in out["error"]), (2, False), out)
            self.assertRegex(out["error"], "decimal numbers|empty entry|blanks")
        self.assertRegex(compare(["a\0", "b"], ["a", "b"], ("json", "json"))[1]["error"], "null character")
        for numbers in ([1.0, 2.0], [1, 2.5], [2**53, 2**53 + 1, 0.5]):
            for kind in ("json", "npz"):
                self.assertRegex(compare(numbers, numbers, (kind, kind))[1]["error"], "decimal numbers")

    def test_byte_string_keys(self):
        """decoded as UTF-8, so that they match the same text and no other one; anything else is refused with the cause"""
        def compare(first, second, name="b.npz"):
            files = [self.write(file, {"id": np.array(labels) if file.endswith("npz") else labels, "A": np.arange(len(labels)) % 2})
                     for file, labels in (("a.npz", first), (name, second))]
            return run("bits", "--recorded", files[0], "--emulation", files[1], "--key", "id", "--unmatched", "report")
        labels = ["1_23", "007", "7", " 7", "a", "A", "\u00e9", "e\u0301", "\uff17"]  # e acute in two spellings, a full-width 7
        raw = [text.encode() for text in labels]
        for other, name in ((raw, "b.npz"), (labels, "b.npz"), (labels, "b.json")):
            code, out = compare(raw, other, name)
            self.assertEqual((code, out["events_compared"], out["disagreeing_events_total"]), (0, len(labels), 0), out)
        for one, two in itertools.permutations(range(len(labels)), 2):  # every label finds itself only
            out = compare([raw[one], b"x"], [labels[two], "x"])[1]
            self.assertEqual((out["events_compared"], out["unmatched_events"]["data_only"]), (1, 1), (labels[one], labels[two]))
        code, out = compare([b"a", b"\xe9"], [b"a", b"\xe9"])  # Latin-1
        self.assertEqual((code, "'id' holds byte strings that are not UTF-8" in out["error"]), (2, True), out)
        code, out = compare([b"5", b"6"], [5, 6])
        self.assertEqual((code, "integers in one file and texts in the other" in out["error"]), (2, True), out)

    def test_object_columns_of_a_root_file(self):
        """uproot gives text branches as object columns"""
        for values, error in (([b"a", b"b"], None), (["a", "b"], None), ([b"a\0", b"b"], "null character"), ([b"a", "b"], "must be a list"), ([b"a", 1], "must be a list"),
                              ([b"\xff", b"b"], "not UTF-8")):
            doc = {"id": np.array(values, dtype=object)}
            with self.subTest(values=values):
                if error is None:
                    self.assertEqual(tool._keys(doc, ["id"], "f.root")["id"].tolist(), ["a", "b"])
                else:
                    with self.assertRaisesRegex(tool.InputError, error):
                        tool._keys(doc, ["id"], "f.root")

    def test_one_file_of_numbers_and_one_of_texts(self):
        for text, listed, events in (("event,A\n5,1\n 6,0\n", [5, 6], 2), ("event,A\n5,1\n6,0\n", ["5", "6"], 2), ("event,A\n05,1\n6,0\n", ["05", "6"], 2),
                                     ("event,A\n+5,1\n6,0\n", [5, 6], None), ("event,A\n05,1\n6,0\n", [5, 6], None)):
            for name in ("e.json", "e.npz"):
                for turned in (False, True):
                    files = [self.write("d.csv", text), self.write(name, {"event": np.array(listed), "A": np.array([1, 0])})]
                    code, out = run("bits", *itertools.chain(*zip(("--recorded", "--emulation"), files[::-1] if turned else files)), "--key", "event")
                    if events:
                        self.assertEqual((code, out["events_compared"]), (0, events), out)
                    else:
                        self.assertEqual(code, 2)
                        self.assertIn("integers in one file and texts in the other", out["error"])
        code, out = self.bits({"event": ["5"], "A": [1]}, {"event": [5], "A": [1]}, key=("event",))
        self.assertEqual((code, "integers in one file" in out["error"]), (2, True))

    def test_random_labels_against_a_dictionary(self):
        """labels made of the characters that numbers are made of: either refused, or matched exactly as the texts are equal"""
        generator = np.random.default_rng(89)
        compared = 0
        for _ in range(400):
            letters = list(["0123_", "12+-", "019.e", "0123456789", "a1_ "][int(generator.integers(5))])
            pool = sorted({"".join(generator.choice(letters, int(generator.integers(1, 5)))) for _ in range(12)})
            first, second = (generator.permutation(pool)[:int(generator.integers(2, len(pool) + 1))].tolist() if len(pool) > 2 else pool for _ in range(2))
            bits = [dict(zip(labels, generator.integers(0, 2, len(labels)).tolist())) for labels in (first, second)]
            files = [self.write(name, "event,A\n" + "".join(f"{k},{v}\n" for k, v in rows.items())) for name, rows in zip(("a.csv", "b.csv"), bits)]
            code, out = run("bits", "--recorded", files[0], "--emulation", files[1], "--key", "event", "--unmatched", "report")
            if code == 0:
                common = set(first) & set(second)
                compared += 1
                self.assertEqual(out["events_compared"], len(common))
                self.assertEqual({str(e["key"]["event"]) for e in out["disagreeing_events"]}, {k for k in common if bits[0][k] != bits[1][k]})
            else:
                self.assertRegex(out["error"], "decimal numbers|blanks|empty entry|no event is in both|integers in one file")
        self.assertGreater(compared, 150)

    def test_decisions_in_a_csv_file(self):
        for good in ("1", "1.0", "1.", "+1", "1e0"):
            path = self.write("a.csv", f"event,A\n1,{good}\n2,0\n3,-0\n")
            self.assertEqual(run("bits", "--recorded", path, "--emulation", path, "--key", "event")[1]["paths"][0]["among_events_fired_in_either"]["events"], 1, good)
        for bad in ("0_1", "1e-400", "0.99999999999999999999", "01", "１", "true", "nan", "", "2"):
            path = self.write("a.csv", f"event,A\n1,{bad}\n2,0\n")
            code, out = run("bits", "--recorded", path, "--emulation", path, "--key", "event")
            self.assertEqual((code, "must hold 0 or 1" in out["error"]), (2, True), bad)

    def test_status_label_types(self):
        for name, label in (("a.npz", np.array("synthetic")), ("b.npz", np.array(["synthetic"])), ("c.json", ["synthetic"])):
            path = self.write(name, {"id": np.array([1]), "A": np.array([1]), "status_label": label})
            self.assertEqual(run("bits", "--recorded", path, "--emulation", path, "--key", "id")[1]["status_label"], "synthetic")
        for label in (5, None, [5], {"a": 1}, [["synthetic"]], True):
            path = self.write("bad.json", {"id": [1], "A": [1], "status_label": label})
            code, out = run("bits", "--recorded", path, "--emulation", path, "--key", "id")
            self.assertEqual((code, out["status"]), (2, "rejected"), label)

    def test_hostile_input(self):
        good = self.RECORDED
        cases = {
            "repeated key": {**good, "event": [1, 1, 1, 2]}, "missing key": {k: v for k, v in good.items() if k != "run"}, "decimal key": {**good, "event": [1.5, 2, 1, 2]},
            "not a decision": {**good, "A": [2, 0, 1, 0]}, "null": {**good, "A": [None, 0, 1, 0]}, "text": {**good, "A": ["1", "0", "1", "0"]},
            "short column": {**good, "A": [1]}, "no events": dict.fromkeys(good, []), "nested": {**good, "A": [[1], [0], [1], [0]]}, "scalar": {**good, "A": 1},
            "other paths": {**good, "C": [0, 0, 0, 0]}, "mixed": {**good, "event": [1, "2", 1, 2]}, "huge key": {**good, "event": [10**400, 2, 1, 2]}}
        for name, recorded in cases.items():
            for first, second in ((recorded, self.EMULATION), (self.EMULATION, recorded)):
                with self.subTest(name=name):
                    code, out = self.bits(first, second)
                    self.assertEqual((code, out["ok"], out["status"]), (2, False, "rejected"), out)
        for text in ('{"run": [NaN]}', '{"run": [1], "run": [2]}', "[]", "{", ""):
            path = self.write("bad.json", text)
            self.assertEqual(run("bits", "--recorded", path, "--emulation", path, "--key", "run")[0], 2)
        self.assertEqual(self.bits(good, self.EMULATION, "--confidence-level", "nan")[0], 2)
        self.assertEqual(self.bits(good, self.EMULATION, "--path", "run")[0], 2)
        self.assertEqual(run("bits", "--recorded", self.folder / "none.csv", "--emulation", self.folder / "none.csv", "--key", "run")[0], 2)

    def test_formats_and_status_labels(self):
        text = "run,event,A,B\n" + "".join(f"{r},{e},{a},{b}\n" for r, e, a, b in zip(*self.RECORDED.values()))
        emulation = self.write("e.npz", {k: np.array(v) for k, v in self.EMULATION.items()})
        for recorded in (self.write("d.csv", text), self.write("d.npz", {k: np.array(v) for k, v in self.RECORDED.items()}), self.write("d.json", {**self.RECORDED, "status_label": "synthetic"})):
            code, out = run("bits", "--recorded", recorded, "--emulation", emulation, "--key", "run", "--key", "event")
            self.assertEqual((code, out["paths"][0]["disagreeing_events"]), (0, 1))
            self.assertEqual(out["status_label"], "synthetic" if recorded.suffix == ".json" else "unvalidated")
        observed = self.write("o.json", {**self.EMULATION, "status_label": "observed"})
        arguments = ("bits", "--recorded", self.write("d.json", {**self.RECORDED, "status_label": "synthetic"}), "--emulation", observed, "--key", "run", "--key", "event")
        self.assertEqual(run(*arguments)[0], 2)  # two labels: the result needs one
        self.assertEqual(run(*arguments, "--status", "synthetic")[1]["status_labels"], ["synthetic", "observed"])

    def test_root_needs_uproot_and_a_tree(self):
        path = self.write("d.root", "not a tree")
        arguments = ("bits", "--recorded", path, "--emulation", path, "--key", "event")
        with mock.patch.dict(sys.modules, {"uproot": None}):
            code, out = run(*arguments, "--tree", "t")
        self.assertEqual((code, out["ok"], out["status"]), (3, False, "missing-dependency"))
        self.assertIn("uproot", out["error"])

        class Tree:
            classname = "ROOT::RNTuple"

            def arrays(self, library):
                return {"event": np.array([1, 2]), "A": np.array([True, False])}

        @contextlib.contextmanager
        def opened(_path):
            yield {"t": Tree()}
        with mock.patch.dict(sys.modules, {"uproot": types.SimpleNamespace(open=opened)}):
            self.assertEqual(run(*arguments, "--tree", "t")[1]["events_compared"], 2)
            self.assertEqual(run(*arguments)[0], 2)
            self.assertEqual(run(*arguments, "--tree", "other")[0], 2)


class OnlineInputs(Folder):
    REQUIRED = ("--alpha", "0.01", "--data-source", "zero-bias", "--samples", "independent")

    def compare(self, recorded, emulation, *options, required=REQUIRED):
        return run("online-inputs", "--recorded", self.write("data.npz", recorded), "--emulation", self.write("emulation.npz", emulation), *options, *required)

    def test_statistic_and_p_value_equal_scipy(self):
        """core statistic against scipy.stats.ks_2samp: small samples (exact p), large ones (asymptotic p), and tied values"""
        generator = np.random.default_rng(81)
        for first, second in ((generator.normal(size=40), generator.normal(0.4, 1, 70)), (generator.normal(size=5000), generator.normal(0.02, 1, 30_000)),
                              (generator.lognormal(size=100_000), 1.02 * generator.lognormal(size=1_000_000)),
                              (generator.integers(0, 9, 3000).astype(float), generator.integers(0, 9, 20_000).astype(float))):
            ours = tool.kolmogorov_smirnov(first, second, 0.01)
            other = stats.ks_2samp(first, second, method="exact" if max(first.size, second.size) <= tool.EXACT_LIMIT else "asymp")
            self.assertAlmostEqual(ours["distance"], other.statistic, delta=1e-10)
            self.assertAlmostEqual(ours["p_value"], other.pvalue, delta=1e-6 * other.pvalue + 1e-300)

    def test_command_gives_the_numbers_of_the_gate_function(self):
        """the gate modules call kolmogorov_smirnov on samples; the command must pass on samples, alpha and the flag unchanged"""
        generator = np.random.default_rng(85)
        recorded, emulation = generator.lognormal(size=20_000) * 1.02, generator.lognormal(size=50_000)
        p_value = tool.kolmogorov_smirnov(recorded, emulation, 0.5)["p_value"]
        for alpha in (0.8 * p_value, 1.2 * p_value):  # also a p-value between alpha and 2 alpha
            found = self.compare({"pt": recorded}, {"pt": emulation}, "--input", "pt", required=("--alpha", repr(alpha), *self.REQUIRED[2:]))[1]["tests"][0]
            expected = tool.kolmogorov_smirnov(recorded, emulation, alpha)
            self.assertEqual({k: found[k] for k in expected}, expected)
            self.assertEqual(found["flagged"], p_value < alpha)

    def test_exact_law_below_the_limit(self):
        generator = np.random.default_rng(86)
        first, second = generator.normal(size=300), generator.normal(0.15, 1, 500)
        found = tool.kolmogorov_smirnov(first, second, 0.01)
        self.assertEqual(found["p_value_method"], "exact")
        self.assertAlmostEqual(found["p_value"] / stats.ks_2samp(first, second, method="exact").pvalue, 1, places=9)

    def test_critical_distance_of_small_samples(self):
        """flagged and critical_distance say the same, whatever the sizes; null where no distance can be flagged (found in review)"""
        generator = np.random.default_rng(87)
        flags = 0
        for _ in range(400):
            sizes, alpha = generator.integers(2, 60, 2), float(generator.choice([0.001, 0.01, 0.05, 0.3]))
            found = tool.kolmogorov_smirnov(generator.normal(size=sizes[0]), generator.normal(generator.choice([0, 0.7, 2]), 1, sizes[1]), alpha)
            critical = found["critical_distance"]
            self.assertEqual(found["flagged"], critical is not None and found["distance"] >= critical - 1e-9, (sizes, alpha))
            flags += found["flagged"]
        self.assertTrue(100 < flags < 300, flags)
        for size, alpha, critical in ((4, 0.01, None), (4, 0.03, 1.0), (5, 0.01, 1.0)):  # separated samples: p = 2/70 and 2/252
            out = self.compare({"pt": np.arange(size) * 1.0}, {"pt": np.arange(size) + 100.0}, "--input", "pt", required=("--alpha", str(alpha), *self.REQUIRED[2:]))[1]
            row = out["tests"][0]
            self.assertEqual((row["critical_distance"], row["can_flag"], row["flagged"]), (critical, critical is not None, critical is not None))
            self.assertEqual(any("cannot flag any difference" in w for w in out["warnings"]), critical is None)
        for sizes in ((1000, 1000), (100, 10_000)):
            critical, method = tool._critical_distance(*sizes, 0.01)
            self.assertEqual(method, "exact")
            self.assertAlmostEqual(critical, stats.kstwo.isf(0.01, round(math.prod(sizes) / sum(sizes))), delta=0.001)

    def test_family_correction_is_holm(self):
        """0.02 and 0.04 pass Holm at 0.05 after 0.01, and not Bonferroni"""
        self.assertEqual(tool._holm([0.04, 0.01, 0.02], 0.05).tolist(), [True, True, True])
        self.assertEqual(tool._holm([0.04, 0.02, 0.03], 0.05).tolist(), [False, False, False])

    def test_critical_distance_of_the_registered_design(self):
        first, second = np.arange(1e5), np.arange(1e6) / 10
        self.assertAlmostEqual(tool.kolmogorov_smirnov(first, second, 0.01)["critical_distance"], registered.ks_critical_value(100_000, 1_000_000, 0.01), places=9)

    def test_shift_in_one_bin_only(self):
        generator = np.random.default_rng(82)
        recorded, emulation = ({"pt": generator.lognormal(size=n), "eta": generator.normal(size=n), "pileup": generator.uniform(0, 60, n)} for n in (20_000, 60_000))
        recorded["pt"] = np.where(recorded["pileup"] > 40, 1.2 * recorded["pt"], recorded["pt"])
        code, out = self.compare(recorded, emulation, "--input", "pt", "--input", "eta", "--bin-by", "pileup=0,20,40,55")
        self.assertEqual((code, out["ok"], len(out["tests"])), (0, True, 6))
        flagged = [(t["input"], t["bin"]["pileup"]) for t in out["tests"] if t["flagged_family"]]
        self.assertEqual(flagged, [("pt", [40.0, 55.0])])
        self.assertEqual(sum(t["data_events"] for t in out["tests"][::2]) + out["events_outside_bins"]["recorded"], 20_000)
        self.assertGreater(out["events_outside_bins"]["recorded"], 0)

    def test_product_of_two_binnings(self):
        x = np.array([0.5, 0.5, 1.5, 1.5, 1.5, 0.5, 0.5, 2.0])
        y = np.array([0.5, 0.5, 0.5, 1.5, 1.5, 1.5, 1.0, 0.5])
        sample = {"v": np.arange(8.0), "x": x, "y": y}
        out = self.compare(sample, sample, "--input", "v", "--bin-by", "x=0,1,2", "--bin-by", "y=0,1,2")[1]
        counts = {(t["bin"]["x"][0], t["bin"]["y"][0]): t["data_events"] for t in [*out["tests"], *out["not_tested"]]}
        self.assertEqual(counts, {(0, 0): 2, (0, 1): 2, (1, 0): 1, (1, 1): 2})
        self.assertEqual((len(out["not_tested"]), out["events_outside_bins"]["recorded"]), (1, 1))

    def test_refusals_and_required_statements(self):
        sample = {"pt": np.arange(10.0)}
        for i in range(0, 6, 2):
            self.assertEqual(self.compare(sample, sample, "--input", "pt", required=self.REQUIRED[:i] + self.REQUIRED[i + 2:])[0], 2)
        for option, value in (("--samples", "same-events"), ("--data-source", "enhanced-bias-weighted")):
            settings = [v if self.REQUIRED[i - 1] != option else value for i, v in enumerate(self.REQUIRED)]
            code, out = self.compare(sample, sample, "--input", "pt", required=settings)
            self.assertEqual((code, out["ok"], out["status"]), (1, False, "refused"))
        for bad in ([1.0, math.nan], [1.0, math.inf], ["a", "b"], [[1.0], [2.0]], []):
            self.assertEqual(self.compare({"pt": np.array(bad)}, sample, "--input", "pt")[0], 2, bad)
        for edges in ("pt", "pt=1", "pt=2,1", "pt=0,nan", "=0,1", "none=0,1"):
            self.assertEqual(self.compare(sample, sample, "--input", "pt", "--bin-by", edges)[0], 2, edges)
        self.assertEqual(self.compare({"pt": np.array([1.0])}, sample, "--input", "pt")[0], 1)
        self.assertTrue(any("unknown" in w for w in self.compare(sample, sample, "--input", "pt", required=("--alpha", "0.01", "--data-source", "unknown",
                                                                                                            "--samples", "independent"))[1]["warnings"]))

    def test_tied_values_are_named(self):
        """the statement about the p-value holds only if both files round alike: values cut to other steps are flagged"""
        digits = {"pt": np.repeat(np.arange(10.0), 50)}
        self.assertTrue(any("tied values" in w and "if both files round in the same way" in w for w in self.compare(digits, digits, "--input", "pt")[1]["warnings"]))
        values = np.random.default_rng(92).uniform(0, 10, (2, 5000))
        self.assertTrue(self.compare({"pt": np.floor(values[0])}, {"pt": np.floor(2 * values[1]) / 2}, "--input", "pt")[1]["tests"][0]["flagged"])

    def stored(self, name, values, kind):
        """file with the values (doubles) stored in one of the ways a number reaches the tool"""
        kind, _, form = kind.partition(" ")
        values = values.astype(kind)
        if form == "npz":
            return self.write(name + ".npz", {"pt": values, "x": values})
        if form == "json":
            return self.write(name + ".json", {"pt": values, "x": values})
        texts = [str(v) if form == "short csv" else f"{v:.18e}" for v in values]
        return self.write(name + ".csv", "pt,x\n" + "".join(f"{v},{v}\n" for v in texts))

    def test_the_same_numbers_in_other_precisions(self):
        """found in review: 0.1 k as float32 and as float64 gave a distance of 0.10 and p = 5e-236. Both files hold the same numbers here, so the
        distance is 0, also in bins whose edges are such numbers; a real difference of three steps in every second event is still flagged"""
        numbers = np.repeat(np.arange(10) * 0.1, 60)
        moved = np.where(np.arange(numbers.size) % 2, numbers + 0.3, numbers)
        double = ("f8 npz", "f8 json", "f8 short csv")
        single = ("f4 npz", "f4 json", "f4 short csv", "f4 long csv")
        pairs = [*itertools.product(single, double), *itertools.product(["f2 npz"], [*single[:2], *double]), *itertools.combinations(single, 2)]
        for pair in pairs:
            for kinds in (pair, pair[::-1]):
                with self.subTest(kinds=kinds):
                    files = [self.stored(name, numbers, kind) for name, kind in zip(("a", "b"), kinds)]
                    arguments = ("--input", "pt", "--bin-by", "x=0,0.3,0.7,0.9,1", *self.REQUIRED)
                    code, out = run("online-inputs", "--recorded", files[0], "--emulation", files[1], *arguments)
                    self.assertEqual((code, [t["distance"] for t in out["tests"]]), (0, [0.0] * 4))
                    self.assertEqual([t["data_events"] for t in out["tests"]], [180, 240, 120, 60])
                    self.assertEqual([t["emulation_events"] for t in out["tests"]], [180, 240, 120, 60])
                    lower = "float16" if "f2 npz" in pair else "float32"
                    self.assertEqual(any(f"only {lower} precision" in w for w in out["warnings"]), pair != ("f4 npz", "f4 json") and pair != ("f4 npz", "f4 long csv")
                                     and pair != ("f4 json", "f4 long csv"))
                    other = self.stored("b", moved, kinds[1])
                    self.assertTrue(run("online-inputs", "--recorded", files[0], "--emulation", other, *arguments[:2], *self.REQUIRED)[1]["tests"][0]["flagged"])

    def test_single_precision_written_with_some_digits(self):
        """found in review: float32 numbers written with 9 or 8 digits were taken for doubles, and the same digitized numbers were flagged. Text of 7 or 8
        digits can lose the last bit (thirds near 1000). "short" is the text that NumPy and pandas write, with 8 or 9 digits where a number needs them
        (sevenths of 1000). A difference of one step in every second event is still found."""
        steps = np.repeat(np.arange(10.0), 60)
        for numbers, step in ((steps * 0.1, 0.1), (steps / 3, 1 / 3), (1000 + steps / 3, 1 / 3), (1000 * steps / 7, 1000 / 7), (-1e-5 * steps / 7, -1e-5 / 7), (9e9 + 1e6 * steps / 3, 1e6 / 3)):
            moved = np.where(np.arange(numbers.size) % 2, numbers + step, numbers)
            binary = {kind: [self.write(f"{kind}_{i}.npz", {"pt": v.astype(kind)}) for i, v in enumerate((numbers, moved))] for kind in ("f4", "f8")}
            for digits, form in itertools.product((7, 8, 9, 17, "short"), ("csv", "json")):
                single = numbers.astype(np.float32)
                texts = [str(v) for v in single] if digits == "short" else [f"{v:.{digits}g}" for v in single.tolist()]
                text = self.write("text." + form, "pt\n" + "\n".join(texts) + "\n" if form == "csv" else {"pt": [float(t) for t in texts]})
                for kind, (same, other) in binary.items():
                    with self.subTest(first=numbers[60], digits=digits, form=form, kind=kind):
                        for files in ((text, same), (same, text)):
                            code, out = run("online-inputs", "--recorded", files[0], "--emulation", files[1], "--input", "pt", *self.REQUIRED)
                            self.assertEqual((code, out["tests"][0]["distance"], out["tests"][0]["flagged"]), (0, 0.0, False))
                        shifted = run("online-inputs", "--recorded", text, "--emulation", other, "--input", "pt", *self.REQUIRED)[1]["tests"][0]
                        self.assertAlmostEqual(shifted["distance"], 0.05, places=9)
                        self.assertEqual(tool._precision(np.array([float(t) for t in texts]))[0], np.float32)
        text = self.write("text.csv", "pt\n" + "".join(f"{v:.7g}\n" for v in (steps / 3).astype(np.float32).tolist()))
        warning = next(w for w in run("online-inputs", "--recorded", text, "--emulation", binary["f8"][0], "--input", "pt", *self.REQUIRED)[1]["warnings"] if "precision" in w)
        self.assertIn("only float32 precision and 7 digits", warning)
        self.assertIn("relative differences below 1e-06", warning)
        for first, digits, step in ((1000, 7, "0.001 at 1e+03"), (1000, 8, "0.0001 at 1e+03"), (9000, 8, "0.00098 at 9e+03")):  # the larger of that of the digits and of float32, here 2 ** -10
            text = self.write("text.csv", "pt\n" + "".join(f"{v:.{digits}g}\n" for v in (first + steps / 7).astype(np.float32).tolist()))
            warnings = run("online-inputs", "--recorded", text, "--emulation", self.write("d.npz", {"pt": first + steps / 7}), "--input", "pt", *self.REQUIRED)[1]["warnings"]
            self.assertTrue(any(f"and {digits} digits" in w and f"here steps of {step}," in w for w in warnings), warnings)

    def test_the_help_names_the_forms_that_are_not_recognized(self):
        """found in review: equal digitized numbers written with %f or %.12g are flagged, and the help did not name these forms. It is a limit, stated here."""
        numbers = -np.pi + 2 * np.pi / 16 * np.repeat(np.arange(16), 200)
        double, single = self.write("d.npz", {"pt": numbers}), numbers.astype(np.float32).tolist()
        for form, values, digits in ((".6f", single, True), (".12g", single, False), (".15g", single, False), (".12g", numbers.tolist(), False)):
            text = self.write("text.csv", "pt\n" + "".join(f"{v:{form}}\n" for v in values))
            out = run("online-inputs", "--recorded", text, "--emulation", double, "--input", "pt", *self.REQUIRED)[1]
            self.assertTrue(out["tests"][0]["flagged"], form)
            self.assertEqual(any("and 7 digits" in w for w in out["warnings"]), digits, form)
        flat = " ".join(tool.__doc__.split())
        for text in ("fixed point with 6 decimals (%f), which can pass for text with 7 digits", "single precision written with 10 to 16 digits (%.12g, %.15g), against doubles",
                     "doubles written with 7 to 16 digits, against the full doubles"):
            self.assertIn(text, flat)

    def test_large_whole_numbers(self):
        """found in review: float32 holds not every whole number above 2^24. Such a column in JSON or CSV was taken for double precision, without a
        warning. Integers that nobody rounded stay as they are."""
        first, second = np.random.default_rng(76).normal(3e8, 300, (2, 4000))
        stored, found = first.astype(np.float32), []
        for name, content in (("a.npz", {"pt": stored}), ("a.json", {"pt": stored.tolist()}), ("a.csv", "pt\n" + "".join(f"{v:.0f}\n" for v in stored.tolist())),
                              ("b.csv", "pt\n" + "".join(f"{v:.9g}\n" for v in stored.tolist()))):
            out = run("online-inputs", "--recorded", self.write(name, content), "--emulation", self.write("e.npz", {"pt": second}), "--input", "pt", *self.REQUIRED)[1]
            self.assertTrue(any("only float32 precision" in w and "steps of 32" in w for w in out["warnings"]), (name, out["warnings"]))
            found.append((out["tests"][0]["distance"], out["tests"][0]["flagged"]))
        self.assertEqual(found, [(found[0][0], False)] * 4)
        many = 20_000_000 + np.arange(600)                     # every second one is no float32 number
        for one, two in ((many, many + 1), (np.repeat(many[::2], 2), np.repeat(many[1::2], 2))):
            out = self.compare({"pt": one}, {"pt": two}, "--input", "pt")[1]
            self.assertFalse(any("precision" in w for w in out["warnings"]))
            self.assertGreater(out["tests"][0]["distance"], 0)
        self.assertEqual(tool._precision(many)[0], np.float64)

    def test_all_values_decide_on_the_precision(self):
        """found in review: no test had more than the 1000 values that are looked at first"""
        generator = np.random.default_rng(77)
        column = np.r_[np.round(generator.uniform(0, 10, 1200), 1), generator.uniform(0, 10, 300)]
        self.assertEqual([tool._precision(part)[0] for part in (column[:1200], column)], [np.float32, np.float64])
        out = self.compare({"pt": column}, {"pt": column + 1e-9}, "--input", "pt")[1]
        self.assertFalse(any("precision" in w for w in out["warnings"]))
        self.assertGreater(out["tests"][0]["distance"], 0.01)

    def test_precision_is_lowered_only_where_it_must_be(self):
        """continuous doubles, whole numbers and times with many digits stay as they are; values beyond the range of the lower type are kept"""
        generator = np.random.default_rng(93)
        doubles, times = generator.normal(size=300), 1.7e9 + np.arange(300) / 8
        for first, second in ((doubles, doubles + 1e-12), (np.arange(300), doubles), (np.arange(300.0), doubles), (times, times + 0.01)):
            out = self.compare({"pt": first}, {"pt": second}, "--input", "pt")[1]
            self.assertFalse(any("precision" in w for w in out["warnings"]))
            self.assertGreater(out["tests"][0]["distance"], 0)
        large = np.array([1e39, 1e300, 7e4, 1.5])
        for kind, kept in ((np.float32, [1e39, 1e300]), (np.float16, [1e39, 1e300, 7e4])):
            self.assertEqual(tool._rounded(large, kind).tolist()[:len(kept)], kept)
        out = self.compare({"pt": np.full(50, 1.5, dtype=np.float32)}, {"pt": np.full(50, 1e300)}, "--input", "pt")[1]
        self.assertAlmostEqual(out["tests"][0]["distance"], 1.0, places=12)
        self.assertTrue(out["tests"][0]["flagged"])
        doubles = generator.normal(size=(2, 4000))  # nothing but the precision differs, and a real shift
        for shift, flagged in ((0.0, False), (0.2, True)):
            self.assertEqual(self.compare({"pt": doubles[0].astype(np.float32)}, {"pt": doubles[1] + shift}, "--input", "pt")[1]["tests"][0]["flagged"], flagged)

    def test_the_warning_names_a_step_that_is_large_for_the_values(self):
        """Multiples of 0.25 near 4e6 fit in float32: the other file is rounded to the same grid, and the test cannot see the grid."""
        generator = np.random.default_rng(71)
        first, second = generator.normal(size=(2, 4000))
        for offset, told in ((4.0e6, True), (0.0, False)):
            out = self.compare({"pt": first + offset}, {"pt": np.round(4 * (second + offset)) / 4}, "--input", "pt")[1]
            self.assertEqual(any("subtract a constant" in w for w in out["warnings"]), told, out["warnings"])
            self.assertEqual(out["tests"][0]["flagged"], not told)
            if told:                                           # the spacing of float32 there, 2 ** -2
                self.assertTrue(any("steps of 0.25 at 4e+06" in w for w in out["warnings"]), out["warnings"])

    def test_most_values_equal(self):
        """found in review: a division by zero where the central 68 % of the values are one number, such as an energy of 0 or a marker"""
        generator = np.random.default_rng(72)
        energy = generator.exponential(5.0, (2, 4000))
        for marker in (0.0, -999.0, -999.9, 1e6 + 0.1):
            first, second = np.where(generator.random((2, 4000)) < 0.9, marker, energy)
            for files in ((first.astype(np.float32), second), (first, second.astype(np.float32))):
                code, out = self.compare({"pt": files[0]}, {"pt": files[1]}, "--input", "pt")
                self.assertEqual((code, out["status"], out["tests"][0]["flagged"]), (0, "ok", False))
                told = [w for w in out["warnings"] if "only float32 precision" in w]
                self.assertEqual((len(told), "subtract a constant" in told[0]), (1, False), told)
                self.assertRegex(told[0], r"steps of 2\.4e-07 at 3\.\d")   # the spacing between 2 and 4, whatever the marker is
        code, out = self.compare({"pt": np.full(50, 0.1, dtype=np.float32)}, {"pt": np.full(50, 0.1)}, "--input", "pt")     # one number only
        self.assertEqual((code, out["tests"][0]["distance"]), (0, 0.0))

    def test_the_step_is_that_of_typical_values(self):
        """found in review: one outlier, or a heavy tail, gave the advice to subtract a constant, which does not help there"""
        generator = np.random.default_rng(73)
        outlier, tail = generator.exponential(10.0, (2, 4000)), 10 * (1 + generator.pareto(2.0, (2, 4000)))
        outlier[:, 0] = 1e7 / 3
        for (first, second), kind in ((outlier, np.float32), (tail, np.float16)):
            out = self.compare({"pt": first.astype(kind)}, {"pt": second}, "--input", "pt")[1]
            self.assertTrue(any("steps of" in w for w in out["warnings"]))
            self.assertFalse(any("subtract a constant" in w for w in out["warnings"]), out["warnings"])
        first, second = 3e4 + generator.normal(size=(2, 4000))     # steps of 16 for values of width 1: nearly all are equal after the rounding
        out = self.compare({"pt": first.astype(np.float16)}, {"pt": second}, "--input", "pt")[1]
        self.assertTrue(any("steps of 16 at 3e+04" in w and "subtract a constant" in w for w in out["warnings"]), out["warnings"])

    def test_a_constant_is_subtracted_before_the_values_are_stored(self):
        """found in review: the advice was to subtract a constant from both files; done with the stored values it makes two samples of one
        distribution differ with p = 0, and the warning is gone. Subtracted before the storage, they agree."""
        generator = np.random.default_rng(75)
        for kind, offset, width in ((np.float32, 1e8, 1.0), (np.float32, 1e8, 30.0), (np.float16, 3e4, 20.0)):
            first, second = generator.normal(0.0, width, (2, 4000))
            stored = (first + offset).astype(kind)
            pairs = {"stored": (stored, second + offset), "subtracted after": (stored.astype(float) - offset, second + offset - offset),
                     "subtracted before": ((first + offset - offset).astype(kind), second + offset - offset)}
            found = {name: self.compare({"pt": a}, {"pt": b}, "--input", "pt")[1] for name, (a, b) in pairs.items()}
            self.assertEqual({name: out["tests"][0]["flagged"] for name, out in found.items()}, {"stored": False, "subtracted after": True, "subtracted before": False})
            advice = [w for w in found["stored"]["warnings"] if "subtract a constant" in w]
            self.assertEqual(len(advice), 1)
            for text in (f"in full precision, before they are stored in {kind.__name__}", "Do not subtract it from the stored values", "state that differences below this step are not seen"):
                self.assertIn(text, advice[0])
            self.assertFalse(any("subtract a constant" in w for name in ("subtracted after", "subtracted before") for w in found[name]["warnings"]))
        page = (Path(tool.__file__).parents[1] / "references" / "trigger-system-design.md").read_text(encoding="utf-8")
        for place in (tool.__doc__, page):
            self.assertRegex(" ".join(place.split()), "in full precision,? before the values are stored.*Never subtract it from the stored values.*state the step as the limit")

    def test_a_narrow_peak_beside_other_values(self):
        """found in review: 20 % of the values far away hid that the rounding removes the shape of the others; without the offset there is no advice"""
        generator = np.random.default_rng(74)
        for offset, told in ((1e8, True), (0.0, False)):
            first, second = np.where(generator.random((2, 4000)) < 0.8, generator.normal(offset, 1.0, (2, 4000)), generator.random((2, 4000)))
            out = self.compare({"pt": first.astype(np.float32)}, {"pt": second}, "--input", "pt")[1]
            self.assertEqual(any("subtract a constant" in w for w in out["warnings"]), told, out["warnings"])

    def test_the_largest_number_of_half_precision(self):
        """found in review: the next number after 65504 is infinite; the spacing there is 32"""
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            out = self.compare({"pt": np.full(50, 65504, dtype=np.float16)}, {"pt": np.linspace(65505, 65519, 50)}, "--input", "pt")[1]
        self.assertTrue(any("steps of 32 at 6.55e+04" in w and "subtract a constant" in w for w in out["warnings"]), out["warnings"])


class ContractBlock(Folder):
    def test_entries_fit_the_trigger_design(self):
        """both contract entries, put into a passing trigger-design, bring no finding but the file each entry must still name"""
        generator = np.random.default_rng(83)
        bits = {"event": np.arange(100), "sw_muon": generator.integers(0, 2, 100)}
        agreement = run("bits", "--recorded", self.write("a.npz", bits), "--emulation", self.write("b.npz", bits), "--key", "event")[1]["contract"]["online_inputs"]
        sample = {"online_muon_pt": generator.lognormal(size=500), "pileup": generator.uniform(0, 2, 500)}
        inputs = run("online-inputs", "--recorded", self.write("c.npz", sample), "--emulation", self.write("d.npz", sample), "--input", "online_muon_pt", "--bin-by",
                     "pileup=0,1,2", *OnlineInputs.REQUIRED)[1]["contract"]["online_inputs"]

        def edit(_doc, ext):
            ext["online_inputs"] = {"emulator_agreement": [{**row, "file": designs.file_ref("bias_check.json")} for row in agreement["emulator_agreement"]],
                                    "data_model_agreement": [{**row, "sample": "sample_a", "uncertainty": "unknown", "file": designs.file_ref("bias_check.json")}
                                                             for row in inputs["data_model_agreement"]]}
        listed = [f"uncertainty: $.extension.online_inputs.data_model_agreement[{i}].uncertainty" for i in range(2)]
        found = validate_artifact(designs.trigger_design(edit, unresolved=listed)).findings
        self.assertEqual({f.code for f in found if f.severity == "error"}, set())
        self.assertEqual({f.code for f in found if f.severity == "warning"}, {PROJECT_CHECK})


class GateSmoke(unittest.TestCase):
    """C4 with fewer toys and other seeds than the gate, and its wrong implementations."""

    def test_coverage(self):
        self.assertGreaterEqual(covered_toys(300, 7301), 0.93 * 300)

    def test_wald_interval_is_caught(self):
        """exact coverage on the registered design: the tool's interval passes 1871 of 2000, a Wald interval fails with 0.95 probability"""
        def wald(k, n, level):
            half = stats.norm.isf((1 - level) / 2) * math.sqrt(k / n * (1 - k / n) / n)
            return k / n - half, k / n + half
        counts = np.arange(60)
        weights = stats.binom.pmf(counts, EVENTS, RATE)
        coverage = {}
        for name, function in (("tool", tool.clopper_pearson), ("wald", wald)):
            with mock.patch.object(tool, "clopper_pearson", function):
                limits = [tool.disagreement(int(k), EVENTS, LEVEL)["interval"] for k in counts]
            coverage[name] = sum(w for w, (low, high) in zip(weights, limits) if low <= RATE <= high)
        self.assertAlmostEqual(coverage["tool"], 0.9755, places=4)
        self.assertAlmostEqual(coverage["wald"], 0.9259, places=3)
        self.assertGreater(stats.binom.sf(COVERED_NEEDED - 1, 2000, coverage["tool"]), 1 - 1e-12)
        self.assertLess(stats.binom.sf(COVERED_NEEDED - 1, 2000, coverage["wald"]), 0.06)

    def test_a_zero_rate_is_caught(self):
        self.assertIsNone(tool.disagreement(0, EVENTS, LEVEL)["disagreement_rate"])
        self.assertGreater(tool.disagreement(0, EVENTS, LEVEL)["upper_limit"], 2.9e-4)

    def test_a_run_in_two_parts_is_the_same_run(self):
        whole = flagged_toys(30, 7305, 0.1, 2000, 20000)
        self.assertEqual(whole, flagged_toys(12, 7305, 0.1, 2000, 20000) + flagged_toys(18, 7305, 0.1, 2000, 20000, first=12))
        self.assertTrue(0 < whole < 30, whole)

    def test_decision_by_distance_is_the_decision_by_p_value(self):
        """same toys, at the sample sizes of the gate near the critical distance, and at sizes with exact p-values"""
        for toys, shift, sizes in ((16, 0.009, ()), (60, 0.1, (900, 5000))):
            counts = [[flagged_toys(1, seed, shift, *sizes, by_distance=quick) for seed in range(7310, 7310 + toys)] for quick in (False, True)]
            self.assertEqual(*counts)
            self.assertTrue(0 < sum(counts[0]) < toys, counts[0])
        generator = np.random.default_rng(7340)
        for sizes in ((100_000, 1_000_000), (50, 7), (7, 50), (300, 300)):
            first, second = (np.sort(generator.normal(size=n)) for n in sizes)
            self.assertAlmostEqual(sorted_distance(first, second), tool.kolmogorov_smirnov(first, second, 0.01)["distance"], places=10)

    def test_two_halves_equal_the_registered_clause(self):
        """both modules pass exactly if the sum is within the limit, for every pair of numbers"""
        for allowed in (4, 5):
            for pair in ((a, b) for a in range(8) for b in range(8)):
                calls, judged = [], []

                def missed_in(first, by_distance):
                    if not by_distance:
                        judged.append(first)
                    calls.append(first)
                    return pair[first // 50]
                passes = [missed <= limit for missed, limit in (missed_or_total(missed_in, half, 100, allowed) for half in (0, 1))]
                self.assertEqual(all(passes), sum(pair) <= allowed, (pair, allowed))
                self.assertEqual(judged, [0, 50])  # each half once by the p-value
                self.assertEqual(calls.count(0), 1 + (pair[1] > allowed // 2))
                self.assertEqual(calls.count(50), 1 + (pair[0] > allowed // 2))

    def test_shift_and_null(self):
        self.assertGreaterEqual(flagged_toys(20, 7302, SHIFT), 18)
        self.assertLessEqual(flagged_toys(20, 7303, 0.0), 3)

    def test_binned_chi2_is_not_enough(self):
        """a two-sample chi-square in 50 equal-probability bins flags the registered shift in far fewer than 99 % of the toys"""
        self.assertLess(registered.binned_chi2_power(SHIFT, 50), 0.8)

    def test_wrong_sample_size_in_the_p_value_is_caught(self):
        """n + m or n in place of n m/(n + m): the null rate or the power leaves the registered window"""
        critical = {name: float(stats.kstwo.isf(0.01, size)) for name, size in (("right", 90_909), ("sum", 1_100_000), ("smaller", 50_000))}
        self.assertGreater(stats.kstwo.sf(critical["sum"], 90_909), 0.0167)
        generator = np.random.default_rng(7304)
        distances = []
        for _ in range(40):
            emulated, measured = (np.exp(special.ndtri(registered.sorted_uniforms(generator, n))) for n in (1_000_000, 100_000))
            distances.append(tool.kolmogorov_smirnov(measured * (1 + SHIFT), emulated, 0.01)["distance"])
        self.assertGreater(np.mean(np.array(distances) > critical["right"]), 0.9)
        self.assertLess(np.mean(np.array(distances) > critical["smaller"]), 0.95)


if __name__ == "__main__":
    unittest.main()
