"""trigger_emulation_check.py, fast tier: event matching, agreement with intervals, the online-input test against SciPy, the
contract entries, hostile input, and smoke versions of gate C4 with the wrong implementations it must catch. The gate itself is in
test_trigger_emulation_check_gate_*.py (slow tier; design in docs/dev/trigger-selection/registrations.md, C4). All inputs are SYNTHETIC."""
import contextlib
import io
import json
import math
import subprocess
import sys
import tempfile
import types
import unittest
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


def flagged_toys(toys, seed, shift, data_events=registered.DATA_EVENTS, emulated_events=registered.EMULATED_EVENTS, first=0):
    """Toys flagged by the online-input test for a log-normal input (log-width 1) whose scale is shifted in the data. The samples are drawn
    in increasing order, which leaves the statistic unchanged and saves the sorting of 1.1e6 random numbers per toy.
    The toys before number `first` of the same random stream are drawn and left out, so that two modules can share one gate run."""
    generator = np.random.default_rng(seed)
    flagged = 0
    for toy in range(first + toys):
        uniforms = [registered.sorted_uniforms(generator, n) for n in (emulated_events, data_events)]
        if toy < first:
            continue
        emulated, measured = (np.exp(special.ndtri(u)) for u in uniforms)
        flagged += tool.kolmogorov_smirnov(measured * (1 + shift), emulated, registered.ALPHA)["flagged"]
    return flagged


def missed_or_total(missed_in, half, toys, allowed):
    """The registered clause, at most `allowed` missed of `toys`, for a run in two halves: (number judged, its limit). A half with at most half of
    the allowed misses is judged alone, because two such halves fulfil the clause; one with more misses runs the other half too, and
    the sum is judged. missed_in(first) counts the misses among the toys/2 toys from number `first` on."""
    missed = missed_in(half * (toys // 2))
    if missed <= allowed // 2:
        return missed, allowed // 2
    return missed + missed_in((1 - half) * (toys // 2)), allowed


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
        self.assertEqual(out["any_path"]["disagreeing_events"], 1)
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
        digits = {"pt": np.repeat(np.arange(10.0), 50)}
        self.assertTrue(any("tied values" in w for w in self.compare(digits, digits, "--input", "pt")[1]["warnings"]))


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

    def test_two_halves_equal_the_registered_clause(self):
        """both modules pass exactly if the sum is within the limit, for every pair of numbers"""
        for allowed in (4, 5):
            for pair in ((a, b) for a in range(8) for b in range(8)):
                calls = []

                def missed_in(first):
                    calls.append(first)
                    return pair[first // 50]
                passes = [missed <= limit for missed, limit in (missed_or_total(missed_in, half, 100, allowed) for half in (0, 1))]
                self.assertEqual(all(passes), sum(pair) <= allowed, (pair, allowed))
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
