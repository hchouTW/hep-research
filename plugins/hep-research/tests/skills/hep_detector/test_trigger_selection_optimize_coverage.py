"""trigger_selection_optimize.py: one rate sample for two prescale columns, the minimum live fraction as a condition of the search, the reported
hypervolume, the step of the flatness for a real gene, limits on held-out events, the start of the search for different seeds, limits with several
condition bins, repeated events, and links in the output folder. The expected values are calculated here. All events are SYNTHETIC."""
import copy
import itertools
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tests.skills.hep_detector import test_trigger_selection_optimize_toys as toys
from tests.skills.hep_detector import trigger_selection_gate_inputs as inputs
from tests.skills.hep_detector.test_trigger_selection_optimize import BIN_EDGES, by_hand, disagreement, fires, model, one_path_problem, run, small_problem, tool

SPACE = {"edge": (0.5, 1.0, 1.5, 2.0), "k": (2, 3), "cut": (0.5, 1.0, 1.5)}       # search space of small_problem


def use_by_hand(document, result):
    """Largest rate or bandwidth over its allowed value; budgets apply to each condition bin."""
    columns = {c["id"]: c["budget"] for c in document["prescale_columns"]}
    return max(result[name][b["id"]] / (columns[b["prescale_column"]][key] * (1.0 - columns[b["prescale_column"]]["headroom"]))
               for b in document["condition_bins"] for name, key in (("rate", "rate_hz"), ("bandwidth", "bandwidth_Bps")) if key in columns[b["prescale_column"]])


def below_every_threshold(document, sample_id):
    """The rate sample shows no event that a path accepts, so that its rate is only known to be small."""
    events = next(s for s in document["samples"] if s["id"] == sample_id)["events"]
    for name in "abc":
        events[name] = [v - 100.0 for v in events[name]]


def without_limits(document):
    for column in document["prescale_columns"]:
        del column["budget"]
    return document


class RateSamples(unittest.TestCase):
    def test_one_rate_sample_for_two_prescale_columns(self):
        """The same events give another rate in each prescale column. The event loop reads one copy of the sample per condition bin."""
        shared = small_problem()
        copies = [s for s in shared["samples"] if s["kind"] != "rate"]
        shared["samples"] = list(copies)
        for role in ("optimization", "evaluation"):
            sample = next(s for s in small_problem()["samples"] if s["id"] == f"{role}_rate_busy")
            shared["samples"].append({**sample, "condition_bin": list(BIN_EDGES)})
            copies += [{**sample, "condition_bin": name} for name in BIN_EDGES]
        reference = {**shared, "samples": [{**s, "id": f"sample_{i}"} for i, s in enumerate(copies)]}
        report = run(shared)
        for block, role in [(b, "optimization") for b in report["front"]] + [(report["chosen"][r], r) for r in ("optimization", "evaluation")]:
            rates = by_hand(reference, block["design"], role)["rate"]
            self.assertGreater(rates["busy"] / rates["peak"], 1.05)     # else the case would show nothing
            self.assertLess(disagreement(reference, block, role), 1e-12)


class LiveFraction(unittest.TestCase):
    def test_minimum_decides_in_the_search(self):
        """Without evaluation samples only the search can reject a design whose live fraction is too low."""
        candidates = [{"edge": 1.5, "k": 2, "cut": 1.0}, {"edge": 2.0, "k": 2, "cut": 1.0}]
        document = small_problem(roles=("optimization",), search={"method": "user-candidates", "candidates": candidates})
        better, other = (by_hand(document, c) for c in candidates)
        lowest = [min(r["live"].values()) for r in (better, other)]
        self.assertGreater(better["figure"], other["figure"])
        self.assertLess(lowest[0], lowest[1])
        self.assertLess(max(use_by_hand(document, r) for r in (better, other)), 1.0)            # the budgets allow both
        for minimum, wanted in ((lowest[0] - 1e-6, 0), (lowest[0] + 1e-6, 1), (lowest[1] - 1e-6, 1), (lowest[1] + 1e-6, None)):
            with self.subTest(minimum=minimum):
                document["dead_time"]["minimum_live_fraction"] = minimum
                report = run(document)
                self.assertEqual([c["optimization"]["within_constraints"] for c in report["candidates"]], [value >= minimum for value in lowest])
                if wanted is None:
                    self.assertEqual((report["status"], report["feasible"], report["chosen"]), ("failed", False, None))
                else:
                    self.assertEqual((report["status"], report["chosen"]["design"]), ("ok", candidates[wanted]))


class SeveralConditionBins(unittest.TestCase):
    LIVE = {"model": "non-paralyzable", "tau_s": 0.01, "rate": "after-prescales", "minimum_live_fraction": 0.4}

    def test_lowest_live_fraction_decides(self):
        """On the evaluation events only the last of three bins is below the minimum."""
        document = without_limits(small_problem(dead_time=self.LIVE))
        next(s for s in document["samples"] if s["id"] == "evaluation_rate_peak")["live_time_s"] = 0.15
        report = run(document)
        live = by_hand(document, report["chosen"]["design"], "evaluation")["live"]
        self.assertEqual([b for b, value in live.items() if value < 0.4], ["peak"])
        row = report["chosen"]["evaluation"]["live_fraction"]
        self.assertEqual((row["condition_bin"], row["verdict"]), ("peak", "exceeded"))
        self.assertAlmostEqual(row["value"], live["peak"], delta=1e-12)
        self.assertEqual((report["status"], report["feasible"]), ("failed", False))

    def test_live_fraction_with_one_bin_without_data(self):
        """The lowest known live fraction holds, but the one of the last bin is not known."""
        document = without_limits(small_problem(dead_time=self.LIVE))
        below_every_threshold(document, "evaluation_rate_peak")
        report = run(document)
        self.assertGreater(report["chosen"]["evaluation"]["live_fraction"]["value"], 0.4)
        self.assertEqual(report["chosen"]["evaluation"]["live_fraction"]["verdict"], "unknown")
        self.assertEqual(report["chosen"]["evaluation"]["within_constraints"], "unknown")
        self.assertEqual((report["status"], report["feasible"]), ("incomplete", "unknown"))

    def test_budget_with_one_bin_without_data(self):
        """The bins quiet and busy share a prescale column and its budget; the rate of busy alone does not show that quiet keeps it."""
        document = small_problem()
        below_every_threshold(document, "evaluation_rate_quiet")
        report = run(document)
        low, high = (c["budget"] for c in report["chosen"]["evaluation"]["columns"])
        self.assertGreater(low["rate_hz"]["value"], 0.0)
        self.assertEqual([low["rate_hz"]["verdict"], low["bandwidth_Bps"]["verdict"], high["rate_hz"]["verdict"]], ["unknown", "unknown", "holds"])
        self.assertEqual((report["status"], report["feasible"]), ("incomplete", "unknown"))

    def test_column_that_is_switched_off(self):
        """With prescale 0 for every path the rate is 0 for certain, so its budget and live fraction hold."""
        document = small_problem(dead_time=self.LIVE)
        document["prescale_columns"][1]["prescales"] = dict.fromkeys(document["prescale_columns"][1]["prescales"], 0)
        report = run(document)
        for role in ("optimization", "evaluation"):
            block = report["chosen"][role]
            self.assertEqual(block["columns"][1]["rate_hz"], 0.0)
            self.assertEqual((block["columns"][1]["budget"]["rate_hz"]["verdict"], block["live_fraction"]["verdict"], block["within_constraints"]), ("holds", "holds", True))
        self.assertEqual((report["status"], report["feasible"]), ("ok", True))

    def test_unknown_rate_without_a_limit_on_it(self):
        """No limit depends on the rate: none is stated, or the live fraction follows from given rates."""
        given = without_limits(small_problem(dead_time={**self.LIVE, "rate": "given"}))
        for b in given["condition_bins"]:
            b["input_rate_hz"] = 10.0
        for document in (without_limits(small_problem()), given):
            for role in ("optimization", "evaluation"):
                below_every_threshold(document, f"{role}_rate_peak")
            report = run(document)
            self.assertEqual({b["within_constraints"] for b in (*report["front"], report["chosen"]["optimization"], report["chosen"]["evaluation"])}, {True})

    def test_label_of_a_menu_that_is_switched_off(self):
        """Only prescale 0 keeps the budget."""
        document = one_path_problem([0.5 + i / 50 for i in range(40)], [2.0 + i / 50 for i in range(40)], [1.0 + i / 50 for i in range(40)], objective={"figure_of_merit": "yield"},
                                    search_space=[{"name": "edge", "type": "levels", "levels": [0.0]}, {"name": "divide", "type": "levels", "levels": [0, 1]}])
        document["prescale_columns"][0].update(prescales={"only": {"gene": "divide"}}, budget={"headroom": 0.0, "rate_hz": 1.0})
        report = run(document)
        self.assertEqual((report["status"], report["feasible"], report["status_label"]), ("failed", False, "failed"))
        self.assertIn("failed", report["status_labels"])


class Hypervolume(unittest.TestCase):
    def test_reported_value_is_the_area_of_the_front(self):
        """Area between the front of all 24 designs, use 1 and half of the best figure: a sum of rectangles, from the event loop."""
        document = small_problem(seed=2, roles=("optimization",))
        results = [by_hand(document, dict(zip(SPACE, values, strict=True))) for values in itertools.product(*SPACE.values())]
        points = sorted((use_by_hand(document, r), r["figure"]) for r in results)
        points = [(use, figure) for use, figure in points if use <= 1.0]
        floor = max(figure for _, figure in points) / 2
        area, height, steps = 0.0, floor, 0
        for (use, figure), following in zip(points, [use for use, _ in points[1:]] + [1.0], strict=True):       # height: best figure up to this use
            steps += figure > height
            height = max(height, figure)
            area += (height - floor) * (following - use)
        self.assertGreaterEqual(steps, 3)
        for search in ({"method": "grid"}, {"method": "nsga2", "seed": 5, "max_evaluations": 400, "population": 20}):
            reported = run({**document, "search": search})["search"]["hypervolume"]
            self.assertAlmostEqual(reported["value"], area, delta=1e-12)
            self.assertAlmostEqual(reported["reference_point"][0], floor, delta=1e-12)
            self.assertEqual(reported["reference_point"][1], 1.0)
            if "history" in reported:
                self.assertAlmostEqual(reported["history"][-1]["hypervolume"], area, delta=1e-12)


class Flatness(unittest.TestCase):
    def test_step_of_a_real_gene(self):
        """The neighbours of a real gene lie one step of the range away, here [0.5, 2.5], and not outside the range."""
        for center, step, neighbours in ((1.5, None, [1.4, 1.6]), (1.5, 0.2, [1.1, 1.9]), (2.4, 0.1, [2.2, 2.5]), (0.5, 0.1, [0.7])):
            with self.subTest(center=center, step=step):
                document = small_problem(search={"method": "user-candidates", "candidates": [{"edge": center, "k": 3, "cut": 1.0}]})
                document["search_space"][0] = {"name": "edge", "type": "real", "low": 0.5, "high": 2.5}
                if step is not None:
                    document["flatness_step"] = step
                report = run(document)["flatness"]
                self.assertEqual(report["step"], 0.05 if step is None else step)
                rows = sorted((r for r in report["neighbours"] if r["gene"] == "edge"), key=lambda r: r["value"])
                self.assertEqual(len(rows), len(neighbours))
                figure = by_hand(document, {"edge": center, "k": 3, "cut": 1.0}, "evaluation")["figure"]
                for row, value in zip(rows, neighbours, strict=True):
                    self.assertAlmostEqual(row["value"], value, delta=1e-12)
                    expected = by_hand(document, {"edge": value, "k": 3, "cut": 1.0}, "evaluation")["figure"]
                    self.assertNotEqual(expected, figure)
                    self.assertAlmostEqual(row["figure_of_merit"], expected, delta=1e-12)
                    self.assertAlmostEqual(row["relative_figure"], expected / figure, delta=1e-12)


class HeldOutBudget(unittest.TestCase):
    PLAN = {**toys.CrossFitting.PLAN, "folds": 3, "seed": 1, "minimum_effective_size": 1}

    def problem(self):
        """Budget 10 Hz. One event of 12 Hz lies between the two thresholds, 0 and 2. The choice from all events sees it and takes the threshold 2, and so do
        two folds. The fold that holds it out takes the threshold 0, which has more signal, and its held-out events then exceed the budget."""
        document = one_path_problem([0.5] * 31 + [2.5] * 5, [1.5] * 200 + [2.5] * 50, [2.5] * 20 + [0.5] * 5 + [-1.0] * 100, cross_fitting=self.PLAN)
        rate = document["samples"][0]
        rate["events"]["w"], rate["weight_column"] = [12.0] + [0.1] * 30 + [1.0] * 5, "w"
        document["search_space"][0]["levels"] = [0.0, 2.0]
        return document

    def test_exceeded_budget_fails_the_run(self):
        report = run(self.problem())
        self.assertEqual(report["chosen"]["design"], {"edge": 2.0})
        self.assertLess(report["chosen"]["optimization"]["use"], 1.0)
        self.assertEqual(sorted(f["design"]["edge"] for f in report["cross_fitting"]["fold_results"]), [0.0, 2.0, 2.0])
        self.assertIn("exceeded", {row["verdict"] for row in report["cross_fitting"]["limits"].values()})
        self.assertEqual((report["status"], report["feasible"]), ("failed", False))

    def test_verdict_on_both_sides_of_a_limit(self):
        """A rate or bandwidth just above its allowed value (budget less headroom) is exceeded, just below it holds."""
        document = small_problem(roles=("optimization",))
        problem = model.Problem(document, ".")
        events = tool.read_events(document, problem, ".")[0]["optimization"]
        result = model.evaluate(problem, events, {"edge": 1.5, "k": 3, "cut": 1.0})
        for name, quantity, allowed in (("peak", "rate_hz", 48.0), ("busy", "rate_hz", 54.0), ("quiet", "bandwidth_Bps", 12600.0)):
            for factor in (0.999, 1.001):
                with self.subTest(condition_bin=name, quantity=quantity, factor=factor):
                    changed = copy.deepcopy(result["bins"])
                    changed[name][quantity] = factor * allowed
                    limits = tool.judge_folds(problem, [{"share": 1.0, "events": events, "result": {**result, "bins": changed}}])
                    exceeded = [key for key, row in limits.items() if row["verdict"] == "exceeded"]
                    self.assertEqual(exceeded, [f"{quantity}, column {'high' if name == 'peak' else 'low'}"] if factor > 1 else [])
                    self.assertEqual({row["verdict"] for key, row in limits.items() if key not in exceeded}, {"holds"})


def rates_of_an_event(document, event, design, prescales):
    """(rate, bandwidth) that one event stands for, in the whole live time; independent prescales, each stream written once."""
    def kept(paths):
        return 1.0 - math.prod(1.0 - 1.0 / prescales[p["id"]] for p in paths if fires(p["logic"], event, design))
    size = {name: stream["bytes"] if "bytes" in stream else event[stream["column"]] for name, stream in document["streams"].items()}
    return (event["weight"] * kept(document["paths"]) / 2.5,
            event["weight"] * sum(size[s] * kept([p for p in document["paths"] if s in p["streams"]]) for s in size) / 2.5)


class HeldOutLimits(unittest.TestCase):
    PLAN = HeldOutBudget.PLAN

    @staticmethod
    def run_with_folds(document, folds):
        """folds: the fold of each event, for the samples one after the other."""
        with mock.patch.object(tool, "balanced_folds", lambda events, count, generator: np.array(folds)):
            return run(document)

    def test_values_and_uncertainties(self):
        """Every event counts once, in the design of the fold that holds it out: the value is the sum of these events, the uncertainty the root of the sum
        of their squares. One design belongs to two folds and another one to the third."""
        for scope in ("each-condition-bin", "time-average"):
            document = small_problem(roles=("optimization",), cross_fitting=self.PLAN, budget_scope=scope)
            folds = np.random.default_rng(2).integers(0, 3, 1500)
            fitted = self.run_with_folds(document, folds)["cross_fitting"]
            designs = [f["design"] for f in fitted["fold_results"]]
            self.assertEqual(sorted(designs.count(d) for d in designs), [1, 2, 2])
            parts = {}
            for i, b in enumerate(document["condition_bins"]):
                sample, prescales = document["samples"][i], next(c for c in document["prescale_columns"] if c["id"] == b["prescale_column"])["prescales"]
                rows = [dict(zip(sample["events"], row, strict=True)) for row in zip(*sample["events"].values(), strict=True)]
                parts[b["id"]] = np.array([rates_of_an_event(document, e, designs[k], prescales) for e, k in zip(rows, folds[300 * i:300 * (i + 1)], strict=True)])
            low = [parts["quiet"], parts["busy"]]
            for name, column, quantity in (("rate_hz, column low", low, 0), ("bandwidth_Bps, column low", low, 1), ("rate_hz, column high", [parts["peak"]], 0)):
                with self.subTest(scope=scope, limit=name):
                    events = [p[:, quantity] for p in column]
                    if scope == "time-average" and len(events) == 2:
                        events = [np.concatenate([events[0] / 3, events[1] * 2 / 3])]                   # 1000 s and 2000 s
                    largest = max(events, key=np.sum)
                    self.assertAlmostEqual(fitted["limits"][name]["value"] / largest.sum(), 1.0, delta=1e-12)
                    self.assertAlmostEqual(fitted["limits"][name]["uncertainty"] / math.sqrt(largest @ largest), 1.0, delta=1e-12)

    def test_one_bin_without_a_kept_event(self):
        document = small_problem(roles=("optimization",), cross_fitting=self.PLAN, dead_time=SeveralConditionBins.LIVE)
        below_every_threshold(document, "optimization_rate_quiet")
        report = run(document)
        limits = report["cross_fitting"]["limits"]
        self.assertGreater(limits["rate_hz, column low"]["value"], 0.0)                                 # from the bin busy
        self.assertEqual({k: r["verdict"] for k, r in limits.items()},
                         {"rate_hz, column low": "unknown", "bandwidth_Bps, column low": "unknown", "rate_hz, column high": "holds", "live_fraction": "unknown"})
        self.assertEqual(limits["rate_hz, column low"]["uncertainty"], "unknown")
        self.assertEqual((report["status"], report["feasible"]), ("incomplete", "unknown"))

    def test_unknown_only_on_the_held_out_events(self):
        """The choice from all events, threshold 1, keeps the one rate event, so its budget holds. The fold that holds this event out also holds all signal
        between the thresholds, so it takes the threshold 2; the other folds do not see the event. No held-out event is kept."""
        document = one_path_problem([1.5], [1.5] * 30 + [2.5] * 60, [1.5] * 20 + [2.5] * 20, cross_fitting=self.PLAN)
        document["search_space"][0]["levels"] = [1.0, 2.0]
        report = self.run_with_folds(document, [0] + [0] * 30 + [1, 2] * 30 + [1, 2] * 10 + [0, 1, 2, 1] * 5)
        self.assertEqual([f["design"]["edge"] for f in report["cross_fitting"]["fold_results"]], [2.0, 1.0, 1.0])
        self.assertEqual((report["chosen"]["design"], report["chosen"]["optimization"]["budgets"]), ({"edge": 1.0}, "hold"))
        self.assertEqual(report["cross_fitting"]["limits"]["rate_hz, column all"]["verdict"], "unknown")
        self.assertEqual((report["status"], report["feasible"]), ("incomplete", "unknown"))

    def test_unknown_only_on_all_events(self):
        """The mirror case: the choice from all events, threshold 2, keeps no rate event. The fold that holds out all background between the thresholds,
        and the rate event, takes the threshold 1. The held-out rate is then known, but nothing is known about the chosen design."""
        document = one_path_problem([1.5], [1.5] * 10 + [2.5] * 60, [1.5] * 40 + [2.5] * 20, cross_fitting=self.PLAN)
        document["search_space"][0]["levels"] = [1.0, 2.0]
        report = self.run_with_folds(document, [0] + [1, 2] * 5 + [0, 1, 2] * 20 + [0] * 40 + [0, 1, 2, 1] * 5)
        self.assertEqual([f["design"]["edge"] for f in report["cross_fitting"]["fold_results"]], [1.0, 2.0, 2.0])
        self.assertEqual(report["cross_fitting"]["limits"]["rate_hz, column all"]["verdict"], "holds")
        self.assertEqual((report["chosen"]["design"], report["chosen"]["optimization"]["budgets"]), ({"edge": 2.0}, "unknown"))
        self.assertEqual((report["status"], report["feasible"], report["budget_verdict"]), ("incomplete", "unknown", "unknown"))

    def test_path_that_is_on_in_one_design_only(self):
        """Without a kept event the rate is unknown if the path is on in the design of any fold, and 0 if it is off in all."""
        document = one_path_problem([-1.0], [3.0] * 4, [3.0] * 4, search_space=[{"name": "divide", "type": "integer", "low": 0, "high": 1}])
        document["paths"][0]["logic"]["value"] = 0.0
        document["prescale_columns"][0]["prescales"]["only"] = {"gene": "divide"}
        problem = model.Problem(document, ".")
        events = tool.read_events(document, problem, ".")[0]["optimization"]
        for switches, verdict in (((0, 1), "unknown"), ((1, 0), "unknown"), ((1, 1), "unknown"), ((0, 0), "holds")):
            groups = [{"share": share, "events": events, "result": model.evaluate(problem, events, {"divide": d})} for share, d in zip((1 / 3, 2 / 3), switches, strict=True)]
            self.assertEqual(tool.judge_folds(problem, groups)["rate_hz, column all"]["verdict"], verdict, switches)


class BestJudgedDesign(unittest.TestCase):
    def test_menu_that_is_switched_off(self):
        """The rate of the chosen design is not known. The only other one has prescale 0: its budget holds, but it is no design to propose."""
        document = one_path_problem([-1.0], [1.0] * 4, [1.0] * 4, objective={"figure_of_merit": "yield"}, search_space=[{"name": "divide", "type": "integer", "low": 0, "high": 1}])
        document["paths"][0]["logic"]["value"] = 0.0
        document["prescale_columns"][0]["prescales"]["only"] = {"gene": "divide"}
        report = run(document)
        self.assertEqual((report["chosen"]["design"], report["feasible"], report["search"]["feasible_candidates"]), ({"divide": 1}, "unknown", 1))
        self.assertNotIn("best_judged_design", report)

    def test_fraction_of_the_best_figure_that_can_be_judged(self):
        """Smallest use with at least 0.6 of the best yield. Yields 80, 60 and 40 for the designs blind, large and small; no rate event of the evaluation
        sample passes blind. Of the other two, small has less use and 0.67 of the yield of large, but only 0.5 of the yield of blind."""
        names, generator = ("blind", "large", "small"), np.random.default_rng(9)
        document = one_path_problem([], [], [], objective={"figure_of_merit": "yield"}, selection_rule={"rule": "smallest-use-within", "fraction": 0.6},
                                    search_space=[{"name": "design", "type": "categorical", "options": list(names)}])
        document["paths"][0]["logic"] = {"op": "threshold", "variable": {"gene": "design", "cases": {n: n for n in names}}, "comparison": ">", "value": 0.0}
        passing = {"rate": (1, 5, 3), "signal": (80, 60, 40), "background": (10, 10, 10)}
        samples = []
        for role in ("optimization", "evaluation"):
            for sample in document["samples"]:
                counts = (0, 5, 3) if (role, sample["kind"]) == ("evaluation", "rate") else passing[sample["kind"]]
                events = {n: np.where(np.arange(100) < count, 1.0, -1.0) * generator.uniform(1.0, 2.0, 100) for n, count in zip(names, counts, strict=True)}
                samples.append({**sample, "id": f"{role}_{sample['kind']}", "role": role, "events": {n: v.tolist() for n, v in events.items()}})
        report = run({**document, "samples": samples})
        self.assertEqual((report["chosen"]["design"], report["feasible"]), ({"design": "blind"}, "unknown"))
        self.assertEqual(report["best_judged_design"]["optimization"]["design"], {"design": "small"})
        self.assertEqual(report["best_judged_design"]["evaluation"]["within_constraints"], True)


class RepeatedEvents(unittest.TestCase):
    @staticmethod
    def warned(document):
        return [w for w in run(document)["warnings"] if "copies" in w or "share events" in w]

    def test_weight_tells_events_apart(self):
        """Events with one of ten values of x: different weights make them different events, and copies have the same weight too."""
        generator = np.random.default_rng(6)
        document = one_path_problem([], [], [])
        for sample in document["samples"]:
            sample.update(weight_column="w", events={"x": (generator.integers(0, 10, 200) / 4).tolist(), "w": generator.uniform(0.5, 1.5, 200).tolist()})
        self.assertEqual(self.warned(document), [])
        signal = document["samples"][1]["events"]
        document["samples"][1]["events"] = {k: v + v[:30] for k, v in signal.items()}
        self.assertEqual(["30" in w and "signal_sample" in w for w in self.warned(document)], [True])

    def test_common_events_seen_by_their_weight(self):
        """20 of 300 events are in both roles, as float32 numbers. x has only ten values, so that the weight alone shows it."""
        generator = np.random.default_rng(8)
        document = one_path_problem([], [], [])
        document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation"} for s in document["samples"]]
        for sample in document["samples"]:
            sample.update(weight_column="w", events={"x": (generator.integers(0, 10, 300) / 4).tolist(), "w": generator.uniform(0.5, 1.5, 300).astype(np.float32).tolist()})
        self.assertEqual(self.warned(document), [])
        first, second = (document["samples"][i]["events"] for i in (1, 4))
        for name in first:
            second[name][100:120] = first[name][:20]
        self.assertEqual(["signal_sample" in w for w in self.warned(document)], [True])


class LinkInTheOutputFolder(unittest.TestCase):
    def test_dangling_link_stays(self):
        """A link to a file that does not exist: writing through it would make a file at another place."""
        for name in ("computational_run.json", "cutflow.json", "pareto.json", "trigger_design.json", "cutflow_notes.csv"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "artifacts").mkdir()
                (root / "artifacts" / name).symlink_to(root / "elsewhere")
                (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
                with self.assertRaises(SystemExit) as stopped, mock.patch("sys.stdout"), mock.patch("sys.stderr"):
                    tool.main(["--input", str(root / "problem.json"), "--out", str(root / "artifacts"), "--root", str(root)])
                self.assertEqual(stopped.exception.code, 2)
                self.assertEqual([p.name for p in (root / "artifacts").iterdir()], [name])
                self.assertTrue((root / "artifacts" / name).is_symlink())
                self.assertFalse((root / "elsewhere").exists())


class FirstPopulation(unittest.TestCase):
    def test_seeds_start_from_different_designs(self):
        """The first 100 designs that are evaluated, recorded outside the tool; the run stops after the first population."""
        document = small_problem(count=50, roles=("optimization",), search={"method": "nsga2", "max_evaluations": 100, "population": 100})
        document["search_space"][0] = {"name": "edge", "type": "real", "low": 0.5, "high": 2.0}
        first = []
        for seed in (1, 2, 3, 3):
            document["search"]["seed"] = seed
            with tempfile.TemporaryDirectory() as folder:
                _, report, record = inputs.run_recorded(document, folder)
            self.assertEqual((len(record["first_designs"]), report["search"]["evaluations"]), (100, 100))
            first.append(json.dumps(record["first_designs"]))
        self.assertEqual(len(set(first[:3])), 3, "different seeds must start from different designs")
        self.assertEqual(first[2], first[3])                             # the same seed repeats the run


if __name__ == "__main__":
    unittest.main()
