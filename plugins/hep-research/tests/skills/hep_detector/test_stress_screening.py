"""stress_screening.py. Oracles: closed forms of the binomial limits, exact binomial sums, hand-computed changes, and
simulated units with a known repeatability; thresholds and seeds were registered before the tool was written. Each
negative control has a mutation that must fail the same check. Unlike channels and units: test_stress_screening_unlike_*.py;
rounded values calibrated per channel: ..._calibrated.py; values written with many digits: ..._fine_steps.py;
size of a significant change, units without others: ..._reach.py; long tails and unstable units: ..._own_runs.py. Full toy counts run with HEP_SLOW_TESTS=1. All inputs
are SYNTHETIC."""
import copy
import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import stats

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "stress_screening.py"
ASSETS = PLUGIN / "skills" / "hep-detector" / "assets"
EFFICIENCY = PLUGIN / "skills" / "hep-statistics" / "scripts" / "efficiency.py"
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"

spec = importlib.util.spec_from_file_location("stress_screening", SCRIPT)
screening = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screening)


def cli(command, doc, *extra, tolerances=None):
    with tempfile.TemporaryDirectory() as d:
        path, limits = Path(d) / "input.json", Path(d) / "limits.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        args = [sys.executable, "-B", str(SCRIPT), command, "--input", str(path), *extra]
        if tolerances is not None:
            limits.write_text(json.dumps(tolerances), encoding="utf-8")
            args += ["--tolerances", str(limits)]
        p = subprocess.run(args, capture_output=True, text=True, timeout=300)
    return p.returncode, json.loads(p.stdout)


def limits(quantities=1, **limit):
    return {"fixed_on": "2026-12-01", "quantities": {f"q{k}": limit or {"absolute": 1e6} for k in range(quantities)}}


def simulated(rng, units, channels, quantities=1, runs=2, correlation=0.0, spread="pooled", edit=None, noise=None):
    """units measured around 100 with repeatability 1; edit(unit, values[run, quantity, channel]) changes them in place"""
    out = []
    for u in range(units):
        x = noise(rng, (runs + 1, quantities, channels)) if noise else rng.normal(size=(runs + 1, quantities, channels))
        x = 100 + math.sqrt(1 - correlation) * x + math.sqrt(correlation) * rng.normal(size=(runs + 1, quantities, 1))
        if edit:
            edit(u, x)
        run = [{f"q{k}": x[r, k].tolist() for k in range(quantities)} for r in range(runs + 1)]
        out.append({"unit": f"U{u}", "before": run[:-1], "after": run[-1]})
    return {"units": out, "spread": spread}


def rate(units, seed, channels, quantities, spread, correlation=0.0, batch=10, runs=2, noise=None, flagged=True, resolution=None):
    """fraction of units with a significant change; flagged: units whose rate does not hold count too"""
    rng, found = np.random.default_rng(seed), 0
    for _ in range(units // batch):
        doc = simulated(rng, batch, channels, quantities, runs, correlation, spread, noise=noise)
        if resolution is not None:
            doc["resolution"] = {f"q{k}": resolution for k in range(quantities)}
        rows = screening.compare(doc, limits(quantities))[0]["units"]
        found += sum(bool(r["significant_change"]) and (flagged or r["noise_model"] != "rejected") for r in rows)
    return found / units


def small(after=None):
    """one unit with four channels; without 'after' the run after equals the mean of the runs before"""
    return {"units": [{"unit": "A", "before": [{"q0": [10.0, 11.0, 12.0, 13.0]}, {"q0": [10.2, 10.8, 12.2, 12.8]}],
                       "after": {"q0": after or [10.1, 10.9, 12.1, 12.9]}}]}


class Limits(unittest.TestCase):
    def verdict(self, doc, tolerance):
        return screening.compare(doc, tolerance)[0]["units"][0]

    def test_identical_files_pass(self):
        def check():
            rng = np.random.default_rng(5)
            doc = simulated(rng, 20, 16)
            for unit in doc["units"]:
                unit["after"] = copy.deepcopy(unit["before"][0])
                unit["before"][1] = copy.deepcopy(unit["before"][0])
            out, warnings = screening.compare(doc, limits(absolute=0.0))
            self.assertEqual((out["passed"], out["failed_units"]), (20, []))
            self.assertFalse(any(r["significant_change"] for r in out["units"]))
            self.assertTrue(any("no spread" in w for w in warnings))
        check()
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count("change = now - mean\n"), 1)
        broken = dict(screening.__dict__)
        exec(compile(source.replace("change = now - mean\n", "change = now - 0.999 * mean\n"), "mutant", "exec"), broken)
        with mock.patch.object(screening, "compare", broken["compare"]), self.assertRaises(AssertionError):
            check()

    def test_identical_runs_are_not_a_repeatability(self):
        value = [0.1 * k + 1e5 / 3 for k in range(9)]
        doc = {"units": [{"unit": "A", "before": [{"q0": value}] * 3, "after": {"q0": [v + 1e-6 for v in value]}}]}
        for spread in screening.SPREADS:
            row = self.verdict({**doc, "spread": spread}, limits())
            self.assertFalse(row["significant_change"], spread)

    def test_absolute_relative_low_high(self):
        doc = small([10.1, 10.9, 12.1, 14.0])  # last channel: mean 12.9, change 1.1, relative 0.0853
        for limit, failed in (({"absolute": 1.05}, [3]), ({"absolute": 1.15}, []), ({"relative": 0.085}, [3]), ({"relative": 0.086}, []),
                              ({"absolute": 2.0, "relative": 0.01}, [3]), ({"high": 13.9}, [3]), ({"high": 14.0}, []), ({"low": 10.5}, [0])):
            with self.subTest(limit=limit):
                row = self.verdict(doc, limits(**limit))
                self.assertEqual((row["failed_channels"], row["verdict"]), (failed, "fail" if failed else "pass"))

    def test_negative_reference(self):
        doc = {"units": [{"unit": "A", "before": [{"q0": [-10.0, -10.0]}, {"q0": [-10.0, -10.1]}], "after": {"q0": [-10.0, -12.0]}}]}
        self.assertEqual(self.verdict(doc, limits(relative=0.1))["failed_channels"], [1])
        self.assertEqual(self.verdict(doc, limits(relative=0.3))["failed_channels"], [])

    def test_missing_channel_is_a_failure(self):
        row = self.verdict(small([10.1, None, 12.1, 12.9]), limits())
        self.assertEqual((row["verdict"], row["failed_channels"], row["reasons"][0]["limit"]), ("fail", [1], "missing after the stress"))
        self.assertEqual(self.verdict(small([None] * 4), limits())["failed_channels"], [0, 1, 2, 3])

    def test_missing_results_before_the_stress(self):
        """channel 2 has no result in one run (or in both): the other run is its reference (or it is not passed)"""
        def judged(after, runs=(1,), **limit):
            doc = small([10.1, 10.9, after, 12.9])
            for run in runs:
                doc["units"][0]["before"][run]["q0"][2] = None
            out, warnings = screening.compare(doc, limits(**limit))
            return out["units"][0], out, " ".join(warnings)
        row, out, warned = judged(12.1)
        self.assertEqual((row["verdict"], row["result_missing_in_a_run_before"], out["passed"]), ("pass", [2], 1))
        self.assertIn("not tested for significance", warned)
        self.assertEqual(judged(None)[0]["failed_channels"], [2])
        self.assertEqual(judged(112.0, absolute=1.0)[0]["failed_channels"], [2])
        self.assertEqual(judged(None, (0, 1))[0]["reasons"][0]["limit"], "no result in any run")
        row, out, warned = judged(12.1, (0, 1))
        self.assertEqual((row["verdict"], row["without_reference"], out["passed"], out["incomplete_units"]), ("incomplete", [2], 0, ["A"]))
        self.assertIn("not passed", warned)
        doc = small([None] * 4)  # the whole repeat run failed, and the whole unit is dead afterwards
        doc["units"][0]["before"][1]["q0"] = [None] * 4
        self.assertEqual(self.verdict(doc, limits())["failed_channels"], [0, 1, 2, 3])

    def test_allowed_failed_channels(self):
        for allowed, verdict in ((0, "fail"), (1, "fail"), (2, "pass")):
            row = self.verdict(small([None, 10.9, 12.1, 20.0]), {**limits(absolute=1.0), "max_failed_channels": allowed})
            self.assertEqual((row["verdict"], row["failed_channels"]), (verdict, [0, 3]))

    def test_bad_input(self):
        bad = [(small(), {"quantities": {}}), (small(), limits(2)), (small(), {"quantities": {"other": {"absolute": 1}}}),
               (small(), limits(absolute=-1)), (small(), limits(low=2, high=1)), (small(), limits(typo=1)), ({"units": []}, limits()),
               (small([1.0]), limits()), (small(["x", 1, 2, 3]), limits()), (small([1e71, 1, 2, 3]), limits()), ({**small(), "spread": "guess"}, limits()),
               ({**small(), "false_alarm_rate": 0}, limits()), ({"units": small()["units"] * 2}, limits()),
               ({**small(), "false_alarm": 0.1}, limits()), (small(), {**limits(), "max_failed": 1}), (small(), {**limits(), "fixed_on": "before"})]
        one_run = small()
        one_run["units"][0]["before"].pop()
        for k, (doc, tolerance) in enumerate([*bad, (one_run, limits())]):
            with self.subTest(case=k), self.assertRaises(screening.InputError):
                screening.compare(doc, tolerance)


class Significance(unittest.TestCase):
    def test_false_alarms(self):
        units, limit = (4000, 0.065) if SLOW else (400, 0.09)
        cases = [(m, q, spread, 0.0) for m, q in ((1, 1), (8, 3), (128, 3), (1024, 1)) for spread in ("pooled", "robust")] + [(128, 3, "pooled", 0.5)]
        for k, (channels, quantities, spread, correlation) in enumerate(cases):
            with self.subTest(channels=channels, quantities=quantities, spread=spread, correlation=correlation):
                self.assertLessEqual(rate(units, [20261401, k], channels, quantities, spread, correlation), limit)

    def test_false_alarms_of_one_unit_alone(self):
        for k, channels in enumerate((1, 8)):
            self.assertLessEqual(rate(400, [20261401, 50 + k], channels, 1, "pooled", batch=1), 0.09)

        def normal(t, df):
            return 2 * stats.norm.sf(np.abs(t))
        with mock.patch.object(screening, "two_sided", normal):  # one repeat taken as a known sigma
            self.assertGreater(rate(400, [1, 1], 1, 1, "pooled", batch=1), 0.09)

    def test_correction_for_channels(self):
        with mock.patch.object(screening.multiplicity, "adjust", lambda p, method: list(p)):
            self.assertGreater(rate(100, [1, 2], 128, 3, "pooled"), 0.5)

    def found(self, seed, edit, spread="pooled", runs=100):
        rng, rows = np.random.default_rng(seed), []
        for _ in range(runs // 10):
            rows += screening.compare(simulated(rng, 10, 128, edit=edit, spread=spread), limits())[0]["units"]
        return rows

    def test_one_moved_channel(self):
        def moved(u, x):
            x[-1, 0, 17] += 8

        def moved_among_unstable(u, x):
            x[:, 0, 40:66] = 100 + 10 * (x[:, 0, 40:66] - 100)  # 20 % of the channels ten times less stable
            x[-1, 0, 17] += 8
        for edit, spread, least in ((moved, "pooled", 90), (moved, "robust", 90), (moved_among_unstable, "robust", 80)):
            with self.subTest(edit=edit.__name__, spread=spread):
                rows = self.found([20261402, least, len(spread)], edit, spread)
                self.assertGreaterEqual(sum(any(c["channel"] == 17 for c in r["changed_channels"]) for r in rows), least)
        self.assertLess(sum(any(c["channel"] == 17 for c in r["changed_channels"]) for r in self.found([3], moved_among_unstable)), 50)
        split = screening.separate

        def from_the_change(before, after, usable, spread):
            part = split(before, after, usable, spread)
            return {**part, "squares": part["rest"] ** 2 * (len(before) - 1)}
        with mock.patch.object(screening, "separate", from_the_change):
            for spread in screening.SPREADS:
                self.assertLess(sum(any(c["channel"] == 17 for c in r["changed_channels"]) for r in self.found([4], moved, spread)), 80, spread)

    def test_common_shift(self):
        def shifted(u, x):
            if u == 0:
                x[-1] += 3

        def check():
            rng, common, single, size = np.random.default_rng(20261403), 0, 0, []
            for _ in range(100):
                row = screening.compare(simulated(rng, 10, 128, edit=shifted), limits())[0]["units"][0]
                common += bool(row["common_shifts"])
                single += bool(row["changed_channels"])
                size += [c["shift"] for c in row["common_shifts"]]
            self.assertGreaterEqual(common, 99)
            self.assertLessEqual(single, 10)
            self.assertAlmostEqual(float(np.mean(size)), 3, delta=0.05)
        check()
        split = screening.separate

        def unsplit(before, after, usable, spread):
            part = split(before, after, usable, spread)
            return {**part, "rest": part["rest"] + part["shift"]}
        with mock.patch.object(screening, "separate", unsplit), self.assertRaises(AssertionError):
            check()

    def test_rounded_runs_that_agree(self):
        """all runs agree, step 1: a change of one step is no evidence, one of a thousand steps is"""
        def row(change):
            value = np.array([10.0, 11.0, 13.0, 16.0])
            doc = {"units": [{"unit": "A", "before": [{"q0": value.tolist()}] * 2, "after": {"q0": (value + change).tolist()}}]}
            out, warnings = screening.compare(doc, limits())  # no resolution given: not tested
            self.assertEqual((out["not_tested_for_significance"], out["units"][0]["significant_change"], out["units"][0]["noise_model"]), (["q0"], None, "not checked"))
            self.assertTrue(any("NOT tested" in w for w in warnings))
            per_unit = {"units": [{**doc["units"][0], "resolution": {"q0": [1, 1, 1, 1]}}]}
            a, b = (screening.compare(d, limits())[0]["units"][0] for d in ({**doc, "resolution": {"q0": 1}}, per_unit))
            self.assertEqual(a, b)
            return a
        self.assertFalse(row(np.ones(4))["significant_change"])
        self.assertFalse(row(np.array([0, 0, 1, 0]))["significant_change"])
        self.assertTrue(row(np.full(4, 1000))["common_shifts"])
        self.assertEqual([c["channel"] for c in row(np.array([0, 0, 1000, 0]))["changed_channels"]], [2])

    def test_size_of_a_common_shift_beyond_the_tolerance(self):
        def check(shift):
            def shifted(u, x):
                x[-1] += shift
            rows = screening.compare(simulated(np.random.default_rng([20261414, shift]), 100, 128, edit=shifted), limits(absolute=shift))[0]["units"]
            self.assertAlmostEqual(float(np.mean([c["shift"] for r in rows for c in r["common_shifts"]])) / shift, 1, delta=0.05)
        for shift in (3, 5, 8):
            check(shift)
        with mock.patch.object(screening, "OUTLIER", 0.0), self.assertRaises(AssertionError):
            check(5)

    def test_moved_channel_with_its_own_spread(self):
        def moved_among_unstable(u, x):
            x[:, 0, 40:66] = 100 + 10 * (x[:, 0, 40:66] - 100)
            x[-1, 0, 17] += 8
        rows = screening.compare(simulated(np.random.default_rng(20261435), 400, 128, runs=10, spread="channel", edit=moved_among_unstable), limits())[0]["units"]
        self.assertGreaterEqual(sum(any(c["channel"] == 17 for c in r["changed_channels"]) for r in rows), 320)
        self.assertEqual({r["noise_model"] for r in rows}, {"not rejected"})
        reach = stats.t.isf(0.05 / 4 / 128, 9) * math.sqrt(1.1)
        self.assertTrue(reach * math.sqrt(1 + 1 / 127) <= rows[0]["smallest_significant_change"]["q0"] < 1.01 * reach)

    def test_three_runs_by_hand(self):
        """contrasts (x1 - x2)/sqrt(2) and (x1 + x2 - 2 x3)/sqrt(6), change over sqrt(4/3), two degrees of freedom"""
        before, after = np.array([[10.0, 20.0], [10.3, 20.1], [9.8, 20.4]]), np.array([11.0, 24.0])
        contrast = np.array([(before[0] - before[1]) / math.sqrt(2), (before[0] + before[1] - 2 * before[2]) / math.sqrt(6)])
        change = after - before.mean(axis=0)
        s = math.sqrt((((contrast[:, 0] - contrast[:, 1]) / math.sqrt(2)) ** 2).sum() / 2)
        single = 2 * stats.t.sf(abs(change[0] - change[1]) / math.sqrt(2) / math.sqrt(4 / 3) / s, 2)
        common = 2 * stats.t.sf(change.mean() / math.sqrt(4 / 3) / math.sqrt((contrast.mean(axis=1) ** 2).sum() / 2), 2)
        for spread in ("channel", "pooled"):
            doc = {"units": [{"unit": "A", "before": [{"q0": b.tolist()} for b in before], "after": {"q0": after.tolist()}}], "false_alarm_rate": 0.9, "spread": spread}
            row = screening.compare(doc, limits())[0]["units"][0]
            self.assertAlmostEqual(row["changed_channels"][0]["adjusted_p"], 2 * single, places=9)
            self.assertAlmostEqual(row["changed_channels"][0]["change"], change[0], places=9)
            self.assertAlmostEqual(row["common_shifts"][0]["adjusted_p"], common, places=9)
            self.assertAlmostEqual(row["common_shifts"][0]["shift"], change.mean(), places=9)

    def test_by_hand(self):
        """two channels, two runs: contrasts (x1 - x2)/sqrt(2), change over sqrt(1.5), one degree of freedom each"""
        doc = {"units": [{"unit": "A", "before": [{"q0": [10.0, 20.0]}, {"q0": [10.3, 20.1]}], "after": {"q0": [11.0, 24.0]}}], "false_alarm_rate": 0.9}
        row = screening.compare(doc, limits())[0]["units"][0]
        change = np.array([11.0 - 10.15, 24.0 - 20.05])
        repeat = np.array([-0.3, -0.1]) / math.sqrt(2)
        t = (change - change.mean()) / math.sqrt(1.5) / (abs(repeat[0] - repeat[1]) / 2)
        p = 2 * stats.t.sf(abs(t[0]), 1)  # the same for both channels: Holm doubles it
        self.assertAlmostEqual(row["changed_channels"][0]["adjusted_p"], 2 * p, places=9)
        self.assertAlmostEqual(row["changed_channels"][1]["after_common_shift"], 1.55, places=9)
        common = 2 * stats.t.sf(change.mean() / math.sqrt(1.5) / abs(repeat.mean()), 1)
        self.assertAlmostEqual(row["common_shifts"][0]["adjusted_p"], common, places=9)
        self.assertAlmostEqual(row["common_shifts"][0]["shift"], 2.4, places=9)

    def test_common_weights_do_not_see_the_direction(self):
        """the basis of the exact rate: lines rotated into each other keep the weights; a median taken line by line changes"""
        rng = np.random.default_rng(2)
        for m in (1, 2, 3, 4, 7, 128):
            lines = rng.normal(size=(4, m)) * np.where(np.arange(m) % 3 == 1, 30, 1)
            rotation = np.linalg.qr(rng.normal(size=(4, 4)))[0]
            weights = screening.common_weights(lines)
            self.assertAlmostEqual(weights.sum(), 1, places=12)
            np.testing.assert_allclose(screening.common_weights(rotation @ lines), weights, atol=1e-9)
        lines = np.array([[0.0, 1.0, 2.0, 500.0], [0.0, 0.0, 1.0, 0.0]])
        self.assertLess(screening.common_weights(lines)[3], 1e-4)

    def test_own_spread_of_three_channels_by_hand(self):
        """two runs: repeat differences 0.3, 0.1, -0.2 and changes 0.85, 3.95, 0.1, each against the weighted mean of all"""
        doc = {"units": [{"unit": "A", "before": [{"q0": [10.0, 20.0, 30.0]}, {"q0": [10.3, 20.1, 29.8]}], "after": {"q0": [11.0, 24.0, 30.0]}}], "false_alarm_rate": 0.99}
        repeat, change = np.array([0.3, 0.1, -0.2]) / math.sqrt(2), np.array([0.85, 3.95, 0.1]) / math.sqrt(1.5)
        weights = screening.common_weights(np.array([repeat, change]))
        self.assertLess(weights[1], min(weights[0], weights[2]))
        p = np.sort(2 * stats.t.sf(np.abs((change - weights @ change) / (repeat - weights @ repeat)), 1))
        row = screening.compare(doc, limits())[0]["units"][0]
        found = sorted(c["adjusted_p"] for c in row["changed_channels"])
        self.assertAlmostEqual(found[0], 3 * p[0], places=9)
        self.assertAlmostEqual(row["common_shifts"][0]["adjusted_p"] if row["common_shifts"] else 1.0,
                               2 * stats.t.sf(abs(weights @ change) / abs(weights @ repeat), 1) if row["common_shifts"] else 1.0, places=9)

    def test_one_moved_channel_is_the_one_named(self):
        def moved(u, x):
            x[-1, 0, 2] += 100

        def check():
            rows = screening.compare(simulated(np.random.default_rng(20261425), 100, 4, runs=10, spread="channel", edit=moved), limits())[0]["units"]
            self.assertGreaterEqual(sum(any(c["channel"] == 2 for c in r["changed_channels"]) for r in rows), 95)
            self.assertLessEqual(sum(bool(r["common_shifts"]) or any(c["channel"] != 2 for c in r["changed_channels"]) for r in rows), 15)
        check()
        with mock.patch.object(screening, "common_weights", lambda lines: np.full(lines.shape[1], 1 / lines.shape[1])), self.assertRaises(AssertionError):
            check()

    def test_resolution_is_checked(self):
        for bad in (1, {"other": 1}, {"q0": 0}, {"q0": -1}, {"q0": [1, 1, 1, 1]}, {"q0": "1"}, {"q0": None}):
            with self.subTest(resolution=bad), self.assertRaises(screening.InputError):
                screening.compare({**small(), "resolution": bad}, limits())
        for bad in ({"q0": [1, 1]}, {"q0": []}, {"q0": [1, 1, 1, None]}, {"q0": [[1]]}):
            doc = small()
            doc["units"][0]["resolution"] = bad
            with self.subTest(resolution=bad), self.assertRaises(screening.InputError):
                screening.compare(doc, limits())

    def test_smallest_significant_changes(self):
        """just above the stated size a change is significant, just below it is not"""
        before = np.array([[10.0], [10.3], [9.9]]) + np.array([0, 50])
        before[:, 1] += [0.01, -0.02, 0.05]
        for channels in (1, 2):
            def row(after, runs=before[:, :channels]):
                doc = {"units": [{"unit": "A", "before": [{"q0": r.tolist()} for r in runs], "after": {"q0": after.tolist()}}]}
                return screening.compare(doc, limits())[0]["units"][0]
            mean = before[:, :channels].mean(axis=0)
            reach = row(mean)["smallest_significant_common_shift"]["q0"]
            self.assertTrue(row(mean + 1.001 * reach)["common_shifts"])
            self.assertFalse(row(mean + 0.999 * reach)["common_shifts"])

    def test_resolution_of_a_unit_replaces_the_common_one(self):
        def found(common, unit):
            doc = {"units": [{"unit": "A", "before": [{"q0": [10.0, 20.0]}] * 2, "after": {"q0": [1010.0, 1020.0]}, "resolution": {"q0": unit}}],
                   "resolution": {"q0": common}}
            return bool(screening.compare(doc, limits())[0]["units"][0]["common_shifts"])
        self.assertTrue(found(1000, 1))
        self.assertFalse(found(1, [1000, 1000]))

    def test_rounded_values_are_recognized(self):
        rng = np.random.default_rng(4)
        smooth, counts, gain = rng.normal(size=(4, 40)), rng.integers(100, 110, (4, 40)).astype(float), 1 + 0.1 * rng.normal(size=40)
        run = np.array([[0.123], [0.456], [0.789], [0.321]])  # another pedestal in every run
        step = np.round(0.3 * smooth)
        for name, x, rounded in (("smooth", smooth, False), ("counts", counts, True), ("gain", step * gain, True), ("offset", step + 7 * gain, True),
                                 ("pedestal per run", step + 7 * gain + run, True), ("constant channel", np.where(np.arange(40) == 3, 5.0, smooth), False)):
            with self.subTest(name=name):
                self.assertEqual(screening.looks_rounded([(x[:-1], x[-1])]), rounded)

    def test_long_tails_p(self):
        def parts(rng, runs, channels, noise):
            x = noise(rng, (runs + 1, channels))
            return [{"floor": np.zeros(channels), **screening.separate(x[:-1], x[-1], np.ones(channels, bool), "channel")}]
        for runs, tail in ((3, 1), (4, 3), (10, 3)):
            rng = np.random.default_rng([6, runs])
            p = np.array([screening.long_tails_p(parts(rng, runs, 200, lambda g, size: g.normal(size=size))) for _ in range(400)])
            self.assertAlmostEqual(p.mean(), 0.5, delta=0.07)
            self.assertAlmostEqual((p < 0.2).mean(), 0.2, delta=0.08)
            self.assertLess(screening.long_tails_p(parts(rng, runs, 2000, lambda g, size: g.standard_t(tail, size))), 1e-3)
        self.assertIsNone(screening.long_tails_p(parts(rng, 10, 19, lambda g, size: g.normal(size=size))))
        self.assertIsNone(screening.long_tails_p(parts(rng, 2, 200, lambda g, size: g.normal(size=size))))

    def test_pooled_common_shift(self):
        """a unit with an unstable reference is noticed; one unstable channel leaves R - 1 degrees of freedom; units of other sizes do not count"""
        rng = np.random.default_rng(9)

        def unstable_reference(u, x):
            x += (30 if u == 0 else 0.3) * rng.normal(size=(len(x), 1, 1))
        rows = screening.compare(simulated(rng, 10, 32, runs=5, edit=unstable_reference), limits())[0]["units"]
        self.assertEqual([r["noise_model"] == "rejected" for r in rows], [True] + [False] * 9)

        def part(channels, factor=1.0):
            x = rng.normal(size=(5, channels)) * np.where(np.arange(channels) == 0, factor, 1.0)
            return {"floor": np.zeros(channels), **screening.separate(x[:-1], x[-1], np.ones(channels, bool), "pooled")}
        normal = [part(32) for _ in range(9)]
        self.assertAlmostEqual(screening.common_repeatability([part(32, 1000.0), *normal], 0, "pooled")[1], 4, delta=1)
        self.assertGreater(screening.common_repeatability(normal, 0, "pooled")[1], 15)
        self.assertEqual(screening.common_repeatability([part(8), *normal], 0, "pooled")[1], 3)
        rounded = [{**p, "floor": np.full(32, 100.0)} for p in normal]
        self.assertAlmostEqual(screening.common_repeatability(rounded, 0, "pooled")[0], 100 / math.sqrt(32), places=9)

    def test_channel_beyond_a_limit_by_hand(self):
        """it does not count for the mean of the two others: variance 1 + 1/2 after the common shift, 1 - 1/2 for them"""
        doc = {"units": [{"unit": "A", "before": [{"q0": [10.0, 20.0, 30.0]}, {"q0": [10.3, 20.1, 30.0]}], "after": {"q0": [10.2, 20.1, 40.0]}}]}
        split = screening.separate(np.array([r["q0"] for r in doc["units"][0]["before"]]), np.array(doc["units"][0]["after"]["q0"]), np.array([True, True, False]), "pooled")
        repeat, change = np.array([-0.3, -0.1, 0.0]) / math.sqrt(2), np.array([0.05, 0.05, 10.0]) / math.sqrt(1.5)
        self.assertAlmostEqual(split["shift"], change[:2].mean(), places=9)
        np.testing.assert_allclose(split["rest"], (change - change[:2].mean()) / np.sqrt([0.5, 0.5, 1.5]), atol=1e-9)
        np.testing.assert_allclose(split["squares"], (repeat - repeat[:2].mean()) ** 2 / [0.5, 0.5, 1.5], atol=1e-9)

    def test_broken_channel_does_not_move_the_others(self):
        def broken(u, x):
            x[-1, 0, 5] += 1000
        rng = np.random.default_rng(8)
        rows = screening.compare(simulated(rng, 10, 32, edit=broken), limits(absolute=20))[0]["units"]
        self.assertEqual([r["failed_channels"] for r in rows], [[5]] * 10)
        self.assertFalse(any(r["common_shifts"] for r in rows))
        self.assertTrue(all([c["channel"] for c in r["changed_channels"]] == [5] for r in rows))

    def test_warnings(self):
        def warned(doc, tolerance, text):
            return any(text in w for w in screening.compare(doc, tolerance)[1])
        self.assertTrue(warned(simulated(np.random.default_rng(1), 1, 4), limits(), "degrees of freedom"))
        self.assertFalse(warned(simulated(np.random.default_rng(1), 10, 32), limits(), "degrees of freedom"))
        self.assertTrue(warned(small(), {"quantities": limits()["quantities"]}, "fixed_on"))

        def moved(u, x):
            x[-1, 0, 3] += 30
        self.assertTrue(warned(simulated(np.random.default_rng(1), 10, 16, edit=moved), limits(), "a finding"))

        def unstable(u, x):
            x[1, 0, 3] += 30
        doc = simulated(np.random.default_rng(1), 10, 64, edit=unstable)
        self.assertTrue(warned(doc, limits(), "not equally stable"))
        self.assertEqual(screening.compare(doc, limits())[0]["units"][0]["noise_model"], "rejected")
        self.assertEqual(screening.compare(simulated(np.random.default_rng(1), 1, 16), limits())[0]["units"][0]["noise_model"], "not checked")
        self.assertTrue(warned(simulated(np.random.default_rng(1), 1, 4, spread="channel"), limits(), "a single channel must change by"))
        self.assertTrue(warned(small(), limits(), "Gaussian noise"))
        self.assertEqual(screening.compare(doc, limits())[0]["units"][0]["unstable_channels"], [{"quantity": "q0", "channel": 3}])


class Yield(unittest.TestCase):
    def test_closed_forms(self):
        for n in (1, 20, 100, 2000):
            for cl in (0.68, 0.95):
                out = screening.screening_yield({"tested": n, "passed": n, "confidence_level": cl})[0]
                lo, hi = out["yield_interval"]["interval"]
                self.assertAlmostEqual(1 - lo, 1 - ((1 - cl) / 2) ** (1 / n), places=9)
                self.assertEqual(hi, 1.0)
                self.assertAlmostEqual(out["failure_probability_limit"]["value"], 1 - (1 - cl) ** (1 / n), places=9)
        out = screening.screening_yield({"tested": 10, "passed": 0, "confidence_level": 0.95})[0]
        self.assertEqual((out["yield_interval"]["interval"][0], out["failure_probability_limit"]["value"]), (0.0, 1.0))

    def coverage(self, n, p, cl):
        k = np.arange(n + 1)  # failures
        chance, central, bound = stats.binom.pmf(k, n, p), 0.0, 0.0
        for failures, weight in zip(k, chance):
            if weight > 1e-15:
                out = screening.screening_yield({"tested": n, "passed": n - int(failures), "confidence_level": cl})[0]
                lo, hi = out["yield_interval"]["interval"]
                central += weight * (lo <= 1 - p <= hi)
                bound += weight * (p <= out["failure_probability_limit"]["value"])
        return central, bound

    def test_exact_coverage(self):
        for n in (20, 100, 1000):
            for p in (0.001, 0.01, 0.05, 0.2):
                for cl in (0.68, 0.95):
                    with self.subTest(n=n, p=p, cl=cl):
                        self.assertTrue(all(c >= cl - 1e-9 for c in self.coverage(n, p, cl)))
        with mock.patch.object(screening.tail_estimation, "one_sided_upper", lambda k, n, cl: 1 - 0.32 ** (1 / n) if k == 0 else k / n):
            self.assertLess(self.coverage(100, 0.05, 0.95)[1], 0.95)
        exact = screening.tail_estimation.clopper_pearson
        with mock.patch.object(screening.tail_estimation, "clopper_pearson", lambda k, n, cl: exact(k, n, 2 * cl - 1)):  # two one-sided limits
            self.assertLess(self.coverage(1000, 0.05, 0.95)[0], 0.95)

    def test_agrees_with_hep_statistics(self):
        for passed, tested in ((97, 100), (50, 50), (0, 7)):
            ours = screening.screening_yield({"tested": tested, "passed": passed, "confidence_level": 0.95})[0]
            p = subprocess.run([sys.executable, "-B", str(EFFICIENCY), "interval", "--k", str(passed), "--n", str(tested), "--cl", "0.95",
                                "--method", "clopper-pearson"], capture_output=True, text=True, timeout=120)
            theirs = json.loads(p.stdout)
            numbers = []

            def collect(x, path=""):
                if isinstance(x, dict):
                    for key, v in x.items():
                        collect(v, f"{path}/{key}")
                elif isinstance(x, list):
                    for v in x:
                        collect(v, path)
                elif isinstance(x, float) or (isinstance(x, int) and not isinstance(x, bool)):
                    numbers.append((path, x))
            collect(theirs)
            for value in ours["yield_interval"]["interval"]:
                self.assertTrue(any(abs(v - value) < 1e-9 for path, v in numbers if "interval" in path or "lo" in path or "hi" in path), (value, numbers))
            if passed == tested:
                bound = 1 - ours["failure_probability_limit"]["value"]
                self.assertTrue(any("one_sided" in path and abs(v - bound) < 1e-9 for path, v in numbers), (bound, numbers))

    def test_batches(self):
        doc = {"tested": 200, "passed": 170, "confidence_level": 0.95, "batches": [{"name": "A", "tested": 100, "passed": 99}, {"name": "B", "tested": 100, "passed": 71}]}
        out, warnings = screening.screening_yield(doc)
        self.assertLess(out["batch_homogeneity_p"], 1e-6)
        self.assertTrue(any("batches differ" in w for w in warnings))
        for change in ({"tested": 201}, {"batches": []}, {"passed": 201}, {"batches": doc["batches"][:1] * 2}, {"confidence_level": 1}):
            with self.assertRaises(screening.InputError):
                screening.screening_yield({**doc, **change})
        with self.assertRaises(screening.InputError):
            screening.screening_yield({"tested": 5, "passed": 5})  # the level is never assumed


class CommandLine(unittest.TestCase):
    def test_example(self):
        doc, tolerance = (json.loads((ASSETS / f"stress-screening{s}.example.json").read_text(encoding="utf-8")) for s in ("", "-tolerances"))
        rc, out = cli("compare", doc, tolerances=tolerance)
        self.assertEqual((rc, out["status"], out["passed"], out["failed_units"]), (0, "ok", 1, ["H-002"]))
        self.assertEqual(out["units"][1]["failed_channels"], [2, 4])
        self.assertEqual(len(out["inputs"]["tolerances_sha256"]), 64)
        rc, out = cli("compare", doc, "--refuse-on-failure", tolerances=tolerance)
        self.assertEqual((rc, out["status"], len(out["units"])), (1, "refused", 2))
        rc, out = cli("yield", doc)
        self.assertEqual((rc, out["defaults_used"]), (0, {"status": "unvalidated"}))

    def test_defaults_and_exit_codes(self):
        rc, out = cli("compare", small(), tolerances=limits())
        self.assertEqual((rc, out["defaults_used"]), (0, {"false_alarm_rate": 0.05, "spread": "channel", "status": "unvalidated", "max_failed_channels": 0}))
        self.assertEqual(cli("compare", small(), "--refuse-on-failure", tolerances=limits())[0], 0)
        unknown = small()
        for run in unknown["units"][0]["before"]:
            run["q0"][2] = None
        rc, out = cli("compare", unknown, "--refuse-on-failure", tolerances=limits())
        self.assertEqual((rc, out["incomplete_units"], out["failed_units"]), (1, ["A"], []))
        self.assertEqual(cli("compare", small())[0], 2)  # no tolerance file
        self.assertEqual(cli("compare", small(), tolerances={"quantities": {"other": {"absolute": 1}}})[0], 2)
        self.assertEqual(cli("yield", {"tested": 3, "passed": 3, "confidence_level": 0.9}, "--refuse-on-failure")[0], 2)
        for text in ("[]", "{", "[" * 100000, '{"units": NaN}'):
            rc, out = cli("compare", text, tolerances=limits())
            self.assertEqual((rc, out["status"]), (2, "rejected"))
        huge = small([1e308, -1e308, 1e308, 1e308])
        rc, out = cli("compare", huge, tolerances=limits())
        self.assertIn((rc, out["status"]), ((0, "ok"), (2, "rejected")))


if __name__ == "__main__":
    unittest.main()
