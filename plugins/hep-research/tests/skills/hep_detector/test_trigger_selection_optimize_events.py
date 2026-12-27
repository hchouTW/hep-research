"""trigger_selection_optimize.py: held-out values of the cross-fitting, events that are in several places, uncertainties against an event loop or a
bootstrap, limits of single condition bins, and small faults that a review found. All events are SYNTHETIC."""
import decimal
import hashlib
import json
import math
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from tests.skills.hep_detector.test_trigger_selection_optimize import (PLUGIN, SCRIPTS, by_hand, command, fires, knapsack_problem, model, one_path_problem, run,
                                                                       small_problem, threshold, tool)
from tests.skills.hep_detector.test_trigger_selection_optimize_toys import toy_problem

PLAN = {"folds": 5, "seed": 1, "minimum_effective_size": 1, "bootstrap_replicas": 0}


def yield_problem(signal, weights=None, **changes):
    """The yield of x > edge with 100 produced signal events."""
    document = one_path_problem([0.5] * 40, list(signal), [3.0] * 40, objective={"figure_of_merit": "yield"}, search_space=[{"name": "edge", "type": "levels", "levels": [0.5]}])
    if weights is not None:
        document["samples"][1].update(weight_column="w", events={"x": list(signal), "w": list(weights)})
    document["prescale_columns"][0]["budget"]["rate_hz"] = 1e6
    return {**document, **changes}


def bootstrap(document, design, quantity, replicas=600):
    """Spread of quantity(result) over resampled events of the optimization sample; every event is drawn once for all its places."""
    problem = model.Problem(document, ".")
    events, generator, values = tool.read_events(document, problem, ".")[0]["optimization"], np.random.default_rng(8), []
    for _ in range(replicas):
        copies = generator.poisson(1.0, 1 + max(int(s.ids.max()) for s in events.values()))
        values.append(quantity(problem, model.evaluate(problem, {k: s.resampled(copies, generator) for k, s in events.items()}, design)))
    return statistics.stdev(values), problem, events


class HeldOutEvents(unittest.TestCase):
    def test_repeated_values_do_not_shift_the_figure(self):
        """One design in the space: the cross-fitted yield is that of the whole sample, whatever the share of equal rows. Before: 57 for 35."""
        generator = np.random.default_rng(5)
        for share in (0.0, 0.2, 0.5, 0.95):
            for count, weighted in ((2000, False), (2000, True), (23, False), (23, True)):
                values = np.where(generator.random(count) < share, 0.0, generator.normal(1.0, 1.0, count))
                report = run(yield_problem(values, generator.exponential(1.0, count) if weighted else None, cross_fitting=PLAN))
                self.assertAlmostEqual(report["cross_fitting"]["figure_of_merit"], report["chosen"]["optimization"]["figure_of_merit"], delta=1e-9, msg=(share, count, weighted))
                self.assertEqual(any("copies of one event cannot be told" in w for w in report["warnings"]), True)      # the 40 equal rate events

    def test_uncertainty_with_repeated_values(self):
        """Toys: spread of the cross-fitted yield against the stated uncertainty, with half of the values equal and weights."""
        figures, stated = [], []
        for seed in range(150):
            generator = np.random.default_rng([51, seed])
            values = np.where(generator.random(200) < 0.5, 0.0, generator.normal(1.0, 1.0, 200))
            fitted = run(yield_problem(values, generator.exponential(1.0, 200), cross_fitting=PLAN))["cross_fitting"]
            figures.append(fitted["figure_of_merit"])
            stated.append(fitted["uncertainty_for_these_folds"])
        self.assertAlmostEqual(statistics.fmean(stated) / statistics.stdev(figures), 1.0, delta=0.25)

    def test_copies_of_an_event_stay_in_one_fold(self):
        document = yield_problem(np.random.default_rng(1).normal(1.0, 1.0, 60), cross_fitting=PLAN, event_key=["event"])
        for i, sample in enumerate(document["samples"]):
            count = len(sample["events"]["x"])
            sample["events"]["event"] = [1000 * i + n // 3 for n in range(count)]
        problem = model.Problem(document, ".")
        events = tool.read_events(document, problem, ".")[0]["optimization"]
        fold = tool.balanced_folds(events, 5, np.random.default_rng(2))
        source = events["signal", "all"]
        self.assertEqual(np.unique(source.ids).size, 20)
        sizes = np.bincount(fold[source.ids], minlength=5)
        self.assertEqual(sizes.tolist(), [12] * 5)
        self.assertFalse(any("cannot be told" in w for w in run(document)["warnings"]))

    def test_every_fold_is_evaluated_on_the_events_that_did_not_choose(self):
        """An own sum over the events that were not given to the search of a fold, for each fold and for all."""
        document = toy_problem(np.random.default_rng(3), roles=("optimization",), cross_fitting={**PLAN, "folds": 3})
        trained, right = [], tool.search

        def spy(problem, events, settings):
            record = right(problem, events, settings)
            trained.append((events, record.choose()["design"]["edge"]))
            return record
        with mock.patch.object(tool, "search", spy):
            fitted = run(document)["cross_fitting"]
        (whole, _), folds = trained[0], trained[1:]
        table = {s["kind"]: (np.asarray(s["events"]["x"]), np.asarray(s["events"]["w"])) for s in document["samples"]}
        clock, tau = 100.0, document["dead_time"]["tau_s"]

        def yields(members, edge):
            sums = {}
            for kind in ("rate", "signal", "background"):
                x, weight = table[kind]
                rows = np.arange(x.size) + whole[kind, "all"].ids.min()
                held = np.any([~np.isin(rows, folds[k][0][kind, "all"].ids) for k in members], axis=0)
                sums[kind] = float(weight[held & (x > edge)].sum())
            share = len(members) / 3
            live = 1.0 / (1.0 + tau * sums["rate"] / 2.0 / share)
            return [a * clock * live * sums[k] / (share * table[k][1].sum()) for k, a in (("signal", 0.1), ("background", 0.3))]
        for k, row in enumerate(fitted["fold_results"]):
            self.assertAlmostEqual(row["figure_of_merit"], model.asimov_significance(*yields([k], folds[k][1])), delta=1e-12)
        groups = {}
        for k, (_, edge) in enumerate(folds):
            groups.setdefault(edge, []).append(k)
        total = [math.fsum(len(m) / 3 * yields(m, edge)[i] for edge, m in groups.items()) for i in (0, 1)]
        self.assertAlmostEqual(fitted["figure_of_merit"], model.asimov_significance(*total), delta=1e-12)

    def test_live_fraction_and_budget_text(self):
        """The mean live fraction of the folds on held-out events decides; before, minimum_live_fraction was not looked at."""
        document = toy_problem(np.random.default_rng(4), roles=("optimization",), cross_fitting={**PLAN, "folds": 2}, levels=[0.0])
        found = run(document)["cross_fitting"]["fold_results"]
        value = statistics.fmean(f["columns"][0]["condition_bins"][0]["live_fraction"] for f in found)
        for shift in (-1e-3, 1e-3):
            document["dead_time"]["minimum_live_fraction"] = value + shift
            problem = model.Problem(document, ".")
            events = tool.read_events(document, problem, ".")[0]["optimization"]
            result = model.evaluate(problem, events, {"edge": 0.0})
            row = tool.judge_folds(problem, [{"share": 1.0, "events": events, "result": {**result, "bins": {"all": {**result["bins"]["all"], "live_fraction": value}}}}])["live_fraction"]
            self.assertEqual(row["verdict"], "holds" if shift < 0 else "exceeded")
        document["dead_time"]["minimum_live_fraction"] = 0.1
        report = run(document)
        self.assertEqual(report["cross_fitting"]["limits"]["live_fraction"]["verdict"], "holds")
        self.assertEqual(report["feasible"], "not-evaluated")
        self.assertNotIn("both", report["budget_verdict"])


class EventsInSeveralPlaces(unittest.TestCase):
    @staticmethod
    def two_bins(generator, form, same_rate=True):
        """The same events in two condition bins, as one entry with a list ("list") or as two entries ("entries")."""
        document = yield_problem(generator.random(200))
        values, rate = document["samples"][1]["events"]["x"], generator.random(200).tolist()
        document["condition_bins"] = [{"id": b, "prescale_column": "all", "wall_clock_s": 1.0} for b in ("one", "two")]
        document.update(budget_scope="time-average", processes=[{**document["processes"][0], "rate_per_live_second": {"one": 100.0, "two": 100.0}}])
        samples = [{**document["samples"][0], "events": {"x": rate}}, {**document["samples"][1], "events": {"x": values}}]
        document["samples"] = [{**s, "condition_bin": ["one", "two"]} for s in samples] if form == "list" else [
            {**s, "id": f"{s['id']}_{b}", "condition_bin": b} for s in samples for b in ("one", "two")]
        return document

    def test_two_entries_are_as_good_as_one(self):
        """Spread of the figure over samples, and the time-averaged rate; before, two entries were taken as independent: 4.99 for 7.0."""
        figures, stated, rates, stated_rates = [], [], [], []
        for seed in range(150):
            reports = [run(self.two_bins(np.random.default_rng([52, seed]), form))["chosen"]["optimization"] for form in ("list", "entries")]
            column = reports[0]["columns"][0]
            self.assertAlmostEqual(reports[0]["figure_of_merit_uncertainty"], reports[1]["figure_of_merit_uncertainty"], delta=1e-10)
            self.assertAlmostEqual(column["budget"]["rate_hz"]["uncertainty"], reports[1]["columns"][0]["budget"]["rate_hz"]["uncertainty"], delta=1e-10)
            figures.append(reports[1]["figure_of_merit"])
            stated.append(reports[1]["figure_of_merit_uncertainty"])
            rates.append(column["rate_hz"])
            stated_rates.append(column["budget"]["rate_hz"]["uncertainty"])
        self.assertAlmostEqual(statistics.fmean(stated) / statistics.stdev(figures), 1.0, delta=0.2)
        self.assertAlmostEqual(stated_rates[0], math.sqrt(rates[0]), delta=1e-9)           # unweighted events in 1 s, the same in both bins

    def test_events_that_cannot_be_matched_are_refused(self):
        document = self.two_bins(np.random.default_rng(1), "entries")
        document["samples"][3]["events"] = {"x": document["samples"][2]["events"]["x"][::-1]}
        with self.assertRaisesRegex(model.Refusal, "one entry with a list of condition bins"):
            run(document)

    def test_a_key_joins_events_of_two_processes(self):
        """The same events as two backgrounds: with a key, or in the same order, their effects are added; in another order there is a warning."""
        values = np.random.default_rng(2).random(200)
        single = run(yield_problem(values))["chosen"]["optimization"]["figure_of_merit_uncertainty"]
        for order, key in ((slice(None), False), (slice(None, None, -1), True), (slice(None, None, -1), False)):
            document = yield_problem(values, **({"event_key": ["event"]} if key else {}))
            document["processes"][1].update(kind="signal")
            document["samples"][2].update(kind="signal", events={"x": values[order].tolist()})
            document["objective"].update(aggregation="weighted", weights={"signal": 1.0, "background": 1.0})
            if key:
                for sample, number in zip(document["samples"], (np.arange(40) + 1000, np.arange(200), np.arange(200)[order]), strict=True):
                    sample["events"]["event"] = number.tolist()
            report = run(document)
            stated = report["chosen"]["optimization"]["figure_of_merit_uncertainty"]
            unknown_order = not key and order.step == -1
            self.assertAlmostEqual(stated / single, math.sqrt(2) if unknown_order else 2.0, delta=1e-9)
            self.assertEqual(any("treated as independent" in w for w in report["warnings"]), unknown_order)

    def test_draft_rate_uncertainty(self):
        with tempfile.TemporaryDirectory() as folder:
            document = self.two_bins(np.random.default_rng(3), "list")
            document["cross_fitting"] = {**PLAN, "folds": 2}
            code, report = command(document, "--out", folder)
            self.assertEqual(code, 0, report)
            stage = json.loads((Path(folder) / "trigger_design.json").read_text(encoding="utf-8"))["extension"]["rate_estimate"]["columns"][0]["stages"][0]
        self.assertAlmostEqual(stage["or_rate_uncertainty_hz"], math.sqrt(stage["or_rate_hz"]), delta=1e-9)
        self.assertAlmostEqual(stage["bandwidth_uncertainty_Bps"], 10 * math.sqrt(stage["or_rate_hz"]), delta=1e-8)


class Uncertainties(unittest.TestCase):
    DESIGN = {"edge": 1.0, "k": 2, "cut": 1.0}

    def test_rate_bandwidth_and_effective_events_against_the_event_loop(self):
        document = small_problem()
        report = run(document)["chosen"]["evaluation"]
        design, prescales = report["design"], {c["id"]: c["prescales"] for c in document["prescale_columns"]}
        for column in report["columns"]:
            for entry in column["condition_bins"]:
                table = next(s for s in document["samples"] if s["id"] == f"evaluation_rate_{entry['id']}")["events"]
                rate, bandwidth = [], []
                for row in zip(*table.values(), strict=True):
                    event = dict(zip(table, row, strict=True))
                    fired = [p for p in document["paths"] if fires(p["logic"], event, design)]
                    keep = {s: 1.0 - math.prod(1.0 - 1.0 / prescales[column["column"]][p["id"]] for p in fired if s in (None, *p["streams"])) for s in (None, "main", "small")}
                    rate.append(event["weight"] * keep[None])
                    bandwidth.append(event["weight"] * (keep["main"] * event["size"] + 20 * keep["small"]))
                squares = math.fsum(u * u for u in rate)
                self.assertAlmostEqual(entry["rate_uncertainty_hz"], math.sqrt(squares) / 2.5, delta=1e-10)
                self.assertAlmostEqual(entry["bandwidth_uncertainty_Bps"], math.sqrt(math.fsum(u * u for u in bandwidth)) / 2.5, delta=1e-8)
                self.assertAlmostEqual(entry["effective_rate_events"], math.fsum(rate) ** 2 / squares, delta=1e-8)

    def compare(self, document, quantity, stated, delta=0.12):
        spread, problem, events = bootstrap(document, self.DESIGN, quantity)
        self.assertAlmostEqual(stated(tool.describe_fully(problem, events, model.evaluate(problem, events, self.DESIGN), "optimization")[0]) / spread, 1.0, delta=delta)

    def test_yields_against_a_bootstrap(self):
        document = small_problem(roles=("optimization",))
        for name in ("signal", "background"):
            self.compare(document, lambda problem, result, name=name: result["yields"][name], lambda report, name=name: report["yield_uncertainties"][name])

    def test_shared_background_and_live_time_against_a_bootstrap(self):
        """The same background events in three equal bins dominate: bins in quadrature give 0.67 of the spread. Then the dead time dominates."""
        document = small_problem(roles=("optimization",))
        background = next(s for s in document["samples"] if s["kind"] == "background")
        background["condition_bin"] = ["quiet", "busy", "peak"]
        for i, entry in enumerate(document["processes"]):
            entry["rate_per_live_second"] = {b: 0.06 * (1 + i) / (k + 1) for k, b in enumerate(("quiet", "busy", "peak"))}
        document["dead_time"]["tau_s"] = 1e-4
        for name in ("a", "b", "c", "offline"):
            background["events"][name] = [v - 0.6 for v in background["events"][name]]
        for column in document["prescale_columns"]:
            column["prescales"] = {"single": 1, "both": 1, "majority": 1}
        self.compare(document, lambda problem, result: result["figure"], lambda report: report["figure_of_merit_uncertainty"])
        document = small_problem(roles=("optimization",))
        document["dead_time"]["tau_s"] = 0.5
        for sample in document["samples"]:
            if sample["kind"] == "rate":
                sample["events"] = {k: v[:60] for k, v in sample["events"].items()}
        self.compare(document, lambda problem, result: result["yields"]["signal"], lambda report: report["yield_uncertainties"]["signal"], delta=0.2)

    def test_flatness_uses_the_evaluation_events(self):
        document = small_problem()
        report = run(document)
        for row in report["flatness"]["neighbours"]:
            design = {**report["chosen"]["design"], row["gene"]: row["value"]}
            self.assertAlmostEqual(row["figure_of_merit"], by_hand(document, design, "evaluation")["figure"], delta=1e-12)

    def test_a_sample_that_passes_or_fails_completely(self):
        """All 60 events pass: the uncertainty was 0. The 84 % limit on what the sample does not show: 1.84 of 60 events."""
        report = run(yield_problem([1.0 + i / 60 for i in range(60)]))["chosen"]["optimization"]
        self.assertAlmostEqual(report["figure_of_merit_uncertainty"], 100 * 1.841 / 60, delta=1e-9)
        weights = [1.0, 3.0] * 30
        report = run(yield_problem([0.1] * 60, weights))["chosen"]["optimization"]
        self.assertEqual(report["figure_of_merit"], 0.0)
        self.assertAlmostEqual(report["figure_of_merit_uncertainty"], 100 * 1.841 * (300 / 120) / 120, delta=1e-9)
        off = yield_problem([1.0] * 60)
        off["prescale_columns"][0]["prescales"]["only"] = 0                      # 0 by construction
        self.assertEqual(run(off)["chosen"]["optimization"]["yield_uncertainties"]["signal"], 0.0)

    def test_coverage_near_full_efficiency(self):
        """True efficiency 0.98 with 60 events: the uncertainty is never 0, and the interval holds the truth in at least 68 % of the samples."""
        inside, generator = 0, np.random.default_rng(9)
        for _ in range(200):
            report = run(yield_problem(np.where(generator.random(60) < 0.98, 1.0, 0.0)))["chosen"]["optimization"]
            self.assertGreater(report["figure_of_merit_uncertainty"], 0.0)
            inside += abs(report["figure_of_merit"] - 98.0) <= report["figure_of_merit_uncertainty"]
        self.assertGreaterEqual(inside / 200, 0.68)

    def test_one_full_bin_of_several_and_other_results(self):
        """One bin passes completely; punzi with no background event kept; optimism, flatness, folds and bootstrap keep the added part."""
        document = EventsInSeveralPlaces.two_bins(np.random.default_rng(4), "entries")
        document["samples"][3]["events"] = {"x": [1.0 + i / 200 for i in range(200)]}
        report = run(document)["chosen"]["optimization"]
        eff = report["figure_of_merit"] / 100 - 1.0
        self.assertAlmostEqual(report["figure_of_merit_uncertainty"], 100 * math.hypot(math.sqrt(eff * (1 - eff) / 200), 1.841 / 200), delta=1e-9)
        document = one_path_problem([0.5 + i / 100 for i in range(40)], [3.0 + i / 100 for i in range(50)], [-3.0 - i / 100 for i in range(50)], objective={"figure_of_merit": "punzi", "punzi_a": 3})
        document["prescale_columns"][0]["budget"]["rate_hz"] = 100.0
        for key in ("optimization", "evaluation"):
            document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation", "events": {"x": [v + 1 / 3 for v in s["events"]["x"]]}} for s in document["samples"]] if key == "evaluation" else []
        report = run(document)
        missed = 100 * 1.841 / 50
        self.assertAlmostEqual(report["chosen"]["evaluation"]["figure_of_merit_uncertainty"], math.hypot(1.841 / 50 / 1.5, 1 / 1.5 - 1 / (1.5 + math.sqrt(missed))), delta=1e-9)
        self.assertGreater(report["optimism"]["uncertainty"], 0.0)
        self.assertTrue(all(r["relative_uncertainty"] > 0 for r in report["flatness"]["neighbours"]))
        fitted = run(yield_problem([1.0 + i / 60 for i in range(60)], cross_fitting={**PLAN, "bootstrap_replicas": 20}))["cross_fitting"]
        for key in ("uncertainty_for_these_folds", "figure_of_merit_uncertainty", "optimism_uncertainty"):
            self.assertAlmostEqual(fitted[key], 100 * 1.841 / 60, delta=1e-9)

    def test_no_rate_event_in_the_search(self):
        """The budgets of the search are unknown then, also if the evaluation sample has events."""
        document = one_path_problem([], [1.5, 2.5, 3.5], [1.6, 2.6, 3.6])
        document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation", "events": {"x": x}} for s, x in zip(document["samples"], ([0.5, 1.1, 2.2, 5.0], [1.7, 2.7, 3.7], [1.8, 2.8, 3.8]), strict=True)]
        report = run(document)
        self.assertEqual((report["budget_verdict"], report["feasible"], report["status"]), ("unknown", "unknown", "incomplete"))


class Limits(unittest.TestCase):
    def test_knapsack_has_one_limit_for_each_condition_bin(self):
        """A fixed path fills one bin, other paths the other one; the largest rate of the column does not add. Before: 0.667 as exact for 1.238."""
        document = two_bin_knapsack([40, 40, 5, 0, 0, 80], [20, 60, 60, 10, 30, 10], [1, 6, 7, 1, 6])
        best = run({**document, "search": {"method": "grid"}})["chosen"]["optimization"]["figure_of_merit"]
        report = run(document)
        self.assertGreaterEqual(report["search"]["knapsack"]["upper_bound"], best * (1 - 1e-12))
        self.assertAlmostEqual(report["chosen"]["optimization"]["figure_of_merit"], best, delta=1e-12)

    def test_knapsack_against_all_subsets_with_every_feature(self):
        """Random fixed paths, bins, scopes, prescales, streams, paths of a process, offline cuts, integer weights and steps."""
        exact = 0
        for seed in range(600):
            generator = np.random.default_rng([9, seed])
            if seed < 150:
                document = random_knapsack(generator)
            else:                                          # the kind of problem of the test above; the old bound was wrong for about 1 in 100
                loads = [[10 * int(v) for v in generator.integers(0, 8, 5)] for _ in range(2)]
                document = two_bin_knapsack([*loads[0], 80], [*loads[1], 10], generator.integers(1, 8, 5).tolist(), steps_per_budget=100)
            problem = model.Problem(document, ".")
            events = tool.read_events(document, problem, ".")[0]["optimization"]
            found, every = (tool.search(problem, events, tool.read_search(s, problem)) for s in (document["search"], {"method": "grid"}))
            best = every.choose()
            if best is None:
                self.assertIsNone(found.choose())
                continue
            value = found.choose()["figure"]
            self.assertLessEqual(found.choose()["use"], 1.0)
            self.assertGreaterEqual(found.bound["upper_bound"], best["figure"] * (1 - 1e-10), seed)
            if found.bound["exact"]:
                exact += 1
                self.assertGreaterEqual(value, best["figure"] * (1 - 1e-10), seed)
        self.assertGreater(exact, 40)

    def test_nsga2_searches_the_combined_figure(self):
        """Ten signals with weights, 2^10 menus; one objective per signal left the search far from the best one."""
        document = knapsack_problem(7, paths=10, columns=1)
        names = document["search_space"][0]["options"]
        signal = document["samples"].pop()
        document["processes"] = [{"id": f"signal_{i}", "kind": "signal", "rate_per_live_second": {"bin_0": 1.0}, "paths": [n]} for i, n in enumerate(names)]
        document["samples"] += [{**signal, "id": f"signal_{i}", "process": f"signal_{i}"} for i in range(10)]
        document["objective"] = {"figure_of_merit": "yield", "aggregation": "weighted", "weights": {f"signal_{i}": 1.0 + i / 10 for i in range(10)}}
        best = run({**document, "search": {"method": "grid"}})
        report = run({**document, "search": {"method": "nsga2", "seed": 1, "population": 20, "max_evaluations": 400}})
        self.assertGreaterEqual(report["chosen"]["optimization"]["figure_of_merit"], 0.99 * best["chosen"]["optimization"]["figure_of_merit"])
        self.assertEqual(report["search"]["hypervolume"]["axes"], ["figure_of_merit", "use"])
        points = [(b["figure_of_merit"], b["use"]) for b in best["front"]]
        self.assertFalse(any(p != q and p[0] >= q[0] and p[1] <= q[1] for p in points for q in points))

    def test_nsga2_does_not_repeat_known_designs_in_a_finite_space(self):
        """A population of 4 bred the same designs again and again, and ended as converged at a local optimum."""
        document = small_problem(roles=("optimization",))
        document["search_space"] = [{"name": "edge", "type": "levels", "levels": [i / 8 for i in range(17)]}, document["search_space"][1], {"name": "cut", "type": "levels", "levels": [i / 8 for i in range(17)]}]
        document["search"] = {"method": "nsga2", "seed": 3, "population": 4, "max_evaluations": 500}
        report = run(document)
        self.assertEqual(report["search"]["distinct_candidates"], 500)
        self.assertTrue(any("local optimum" in w for w in report["warnings"]))

    def test_settings_reach_the_search(self):
        """Default population 100, mutation 1/(number of genes), and the seed: another seed gives another run."""
        document = small_problem(roles=("optimization",), search={"method": "nsga2", "seed": 1, "max_evaluations": 300})
        document["search_space"][0] = {"name": "edge", "type": "real", "low": 0.5, "high": 2.0}
        with mock.patch.object(tool.nsga2, "run", side_effect=tool.nsga2.run) as library:
            histories = [run({**document, "search": {**document["search"], "seed": seed}})["search"]["hypervolume"]["history"] for seed in (1, 2)]
        for seed, call in zip((1, 2), library.call_args_list, strict=True):
            options = call.args[5]
            self.assertEqual((options["population"], len(call.args[1]), options["seed"]), (100, 100, seed))
            self.assertAlmostEqual(options["p_mutation"], 1 / 3, delta=1e-15)
        self.assertNotEqual(*histories)

    def test_left_out_events_change_no_design(self):
        """Every design of the space with and without the events that no design can accept; thresholds, k and a veto depend on genes."""
        document = small_problem(roles=("optimization",))
        document["paths"][0]["logic"] = {"op": "coincidence-veto", "terms": [threshold("a", {"gene": "edge"})], "veto": {"op": "or", "terms": [threshold("b", {"gene": "edge"}), threshold("c", {"gene": "cut"}, "<")]}}
        problem, right = model.Problem(document, "."), model.read_sample
        events = tool.read_events(document, problem, ".")[0]["optimization"]
        with mock.patch.object(tool, "read_sample", lambda *a: right(*a, cull=False)):
            whole = tool.read_events(document, problem, ".")[0]["optimization"]
        self.assertLess(events["signal", "quiet"].reached, whole["signal", "quiet"].reached)
        for edge in (0.5, 1.0, 1.5, 2.0):
            for k in (2, 3):
                for cut in (0.5, 1.0, 1.5):
                    first, second = (model.evaluate(problem, e, {"edge": edge, "k": k, "cut": cut}) for e in (events, whole))
                    self.assertAlmostEqual(first["figure"], second["figure"], delta=1e-12)
                    self.assertAlmostEqual(first["use"], second["use"], delta=1e-12)

    def test_a_front_larger_than_the_population_is_not_converged(self):
        document = small_problem(count=60, roles=("optimization",))
        signal = next(s for s in document["samples"] if s["kind"] == "signal")
        for i, path in enumerate(("both", "majority")):
            document["processes"].append({**document["processes"][0], "id": f"signal_{i}", "paths": [path]})
            document["samples"].append({**signal, "id": f"signal_{i}", "process": f"signal_{i}"})
        document["search_space"][0]["levels"] = [i / 4 for i in range(9)]
        document["search_space"][2]["levels"] = [i / 4 for i in range(9)]
        document.update(objective={"figure_of_merit": "asimov-significance", "aggregation": "pareto"}, selection_rule={"rule": "best-figure-of-merit", "scalar": "minimum"},
                        search={"method": "nsga2", "seed": 1, "population": 4, "max_evaluations": 160})
        report = run(document)
        self.assertGreater(len(report["front"]), 4)
        self.assertFalse(report["search"]["hypervolume"]["converged"])
        self.assertTrue(any("larger population" in w for w in report["warnings"]))


def two_bin_knapsack(first, second, values, **search):
    """Five paths without common events and a fixed one, with these rates in two bins of one column and these values; at most 100 Hz in each bin."""
    document = knapsack_problem(1, paths=6, columns=1)
    names, (rate, signal) = document["search_space"][0]["options"], document["samples"]
    document.update(fixed_paths=[names[5]], budget_scope="each-condition-bin", condition_bins=[{"id": b, "prescale_column": "bin_0", "wall_clock_s": 1.0} for b in ("bin_0", "bin_1")],
                    search={"method": "knapsack", **search})
    document["search_space"][0]["options"] = names[:5]
    document["prescale_columns"][0].update(prescales=dict.fromkeys(names, 1), budget={"headroom": 0.0, "rate_hz": 100.0})
    document["samples"] = [{**rate, "id": f"rate_{i}", "condition_bin": f"bin_{i}", "events": {"topology": [k for k, w in enumerate(load) if w], "weight": [w for w in load if w]}} for i, load in enumerate((first, second))]
    document["samples"].append({**signal, "condition_bin": ["bin_0", "bin_1"], "events": {"topology": [0, 1, 2, 3, 4], "weight": values}})
    document["processes"][0]["rate_per_live_second"] = {"bin_0": 1.0, "bin_1": 1.0}
    return document


def random_knapsack(generator):
    """A small knapsack problem with a random choice of all features; often a fixed path outside the menu fills one of the bins of a column."""
    count, bins = int(generator.integers(2, 7)), [f"bin_{i}" for i in range(int(generator.integers(1, 5)))]
    whole, outside = generator.random() < 0.5, generator.random() < 0.6
    if outside:
        bins = ["bin_0", "bin_1"]
    names, columns = [f"path_{i}" for i in range(count)], [f"column_{i}" for i in range(1 if outside else int(generator.integers(1, len(bins) + 1)))]
    overlap, uneven, size = generator.random() < 0.4, generator.random() < 0.7, int(generator.integers(3, 25))

    def table():
        topology, weight = generator.integers(0, count, size), generator.integers(1, 4, size) if generator.random() < 0.5 else generator.uniform(0.1, 3.0, size)
        if uneven:                                         # each path loads other condition bins
            weight = weight * np.exp(generator.normal(0.0, 1.5, count))[topology]
        return {"topology": topology.tolist(), "latent": generator.exponential(1.0, size).tolist(), "size": (50 * generator.integers(1, 4, size)).tolist(), "weight": weight.tolist()}
    base = {"role": "optimization", "origin": "synthetic", "status": ["synthetic"], "weight_column": "weight"}
    samples = [{**base, "id": f"rate_{b}", "kind": "rate", "condition_bin": b, "source_class": "zero-bias", "live_time_s": 1.0, "events": table()} for b in bins]
    samples.append({**base, "id": "signal", "kind": "signal", "process": "signal", "condition_bin": bins, "events": table()})
    logic = [threshold("latent", float(generator.uniform(0, 2))) if overlap else {"op": "and", "terms": [threshold("topology", i, ">="), threshold("topology", i, "<=")]} for i in range(count)]
    load = max(sum(s["events"]["weight"]) for s in samples[:-1])
    if outside:                                            # the fixed path fills most of the first bin
        samples[0]["events"] = {k: [*v, {"topology": count - 1, "latent": 1.9, "size": 50, "weight": 0.5 * load}[k]] for k, v in samples[0]["events"].items()}
    budgets = [{k: v * load * float(generator.uniform(0.5, 0.9)) for k, v in (("rate_hz", 1.0), ("bandwidth_Bps", 100.0)) if k == "rate_hz" or generator.random() < 0.3} for _ in columns]
    fixed = [names[-1]] if outside else [names[i] for i in generator.choice(count, int(generator.integers(0, 3)), replace=False)]
    return {"problem_id": "random", "condition_bins": [{"id": b, "prescale_column": columns[i] if i < len(columns) else str(generator.choice(columns)), "wall_clock_s": float(generator.uniform(1, 5))} for i, b in enumerate(bins)],
            "prescale_columns": [{"id": c, "prescales": {n: 1 if whole else int(generator.integers(0, 4)) for n in names}, "budget": {"headroom": float(generator.choice([0.0, 0.2])), **b}} for c, b in zip(columns, budgets, strict=True)],
            "prescale_model": str(generator.choice(["coherent", "independent-random"])), "budget_scope": "each-condition-bin" if generator.random() < 0.7 else "time-average", "dead_time": {"model": "none"},
            "streams": {"main": {"column": "size"}, "small": {"bytes": 20}}, "paths": [{"id": n, "logic": t, "streams": [["main"], ["small"], ["main", "small"]][int(generator.integers(3))]} for n, t in zip(names, logic, strict=True)],
            "menu": {"gene": "chosen"}, "fixed_paths": fixed, "offline": [{"id": "offline_cut", "logic": threshold("latent", 0.3)}] if generator.random() < 0.4 else [],
            "search_space": [{"name": "chosen", "type": "subset", "options": names[:-1] if outside else names}], "processes": [{"id": "signal", "kind": "signal", "rate_per_live_second": {b: float(generator.uniform(0.1, 2)) for b in bins},
                                                                                                         **({"paths": names[1:]} if generator.random() < 0.3 else {})}],
            "samples": samples, "objective": {"figure_of_merit": "yield"}, "selection_rule": {"rule": "best-figure-of-merit"}, "search": {"method": "knapsack", **({"steps_per_budget": int(generator.integers(3, 60))} if generator.random() < 0.3 else {})}}


class Labels(unittest.TestCase):
    def write(self, document, folder, code=0):
        found, report = command(document, "--out", str(folder))
        self.assertEqual(found, code, report)
        return report

    def test_cutflow_says_what_is_data(self):
        """Data stay data, mixed origins become two samples, and the blinding check of hep-statistics sees the data."""
        document = small_problem()
        extra = {**next(s for s in document["samples"] if s["id"] == "evaluation_background"), "id": "evaluation_background_simulated"}
        for sample in document["samples"]:
            if sample["kind"] != "signal":
                sample.update(origin="data", status=["observed"])
            else:
                sample.update(origin="simulation", status=["provisional", "preliminary"])
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            report = self.write(document, folder)
            self.assertEqual(set(report["status_labels"]), {"provisional", "preliminary"})      # the figure also uses simulation, the background yield only data
            cutflow = json.loads((folder / "cutflow.json").read_text(encoding="utf-8"))
            self.assertEqual({s["name"]: (s["kind"], s["status_label"]) for s in cutflow["samples"]}, {"signal": ("mc", "provisional"), "background": ("data", "observed")})
            self.assertIn("signal: status provisional, preliminary", cutflow["description"])
        document["samples"][-1]["condition_bin"] = ["quiet", "busy"]
        document["samples"].append({**extra, "condition_bin": "peak"})
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            self.write(document, folder)
            samples = json.loads((folder / "cutflow.json").read_text(encoding="utf-8"))["samples"]
            self.assertEqual({s["name"]: s["kind"] for s in samples}, {"signal": "mc", "background_data": "data", "background_mc": "mc"})
            project = folder / "hep-research.project.json"
            project.write_text(json.dumps({"blinding": {"blinded": ["trigger", "offline_cut"], "allowed_outputs": []}}), encoding="utf-8")

            def answer(script, *options):
                done = subprocess.run([sys.executable, str(script), *map(str, options)], capture_output=True, text=True, timeout=300, check=False)
                return done.returncode, json.loads(done.stdout)
            code, verdict = answer(PLUGIN / "contracts" / "cutflow.py", "validate", folder / "cutflow.json")
            self.assertEqual((code, verdict["findings"]), (0, []))
            code, refused = answer(PLUGIN / "skills" / "hep-statistics" / "scripts" / "cutflow_optimize.py", "holdout", "--cutflow", folder / "cutflow.json", "--candidates", "trigger,offline_cut", "--signal", "signal",
                                   "--background", "background_mc", "--data-sample", "background_data", "--project", project, "--fom", "asimov-z")
            self.assertEqual((code, refused["status"]), (1, "refused"), refused)
            self.assertIn("blinding.optimization_data_blinded", {f["code"] for f in refused["blinding_check"]["findings"]})

    def test_values_of_the_search_are_labelled(self):
        with tempfile.TemporaryDirectory() as name:
            report = self.write(knapsack_problem(3), Path(name))
            cutflow = json.loads((Path(name) / "cutflow.json").read_text(encoding="utf-8"))
            run_file = json.loads((Path(name) / "computational_run.json").read_text(encoding="utf-8"))
        self.assertEqual(report["search"]["knapsack"]["optimization_label"], "optimization-biased")
        self.assertIn("optimization-biased", cutflow["description"])
        hashes = run_file["extension"]["script_sha256"]
        used = SCRIPTS / "trigger_selection_lib" / "model.py"
        self.assertEqual(hashes[str(used)], hashlib.sha256(used.read_bytes()).hexdigest())

    def test_observed_with_synthetic(self):
        document = small_problem()
        document["samples"][0].update(origin="data", status=["observed"])
        with tempfile.TemporaryDirectory() as name:
            report = self.write(document, Path(name))
            self.assertEqual(report["status_labels"], ["synthetic"])
            self.assertTrue(any("observed is left out" in w for w in report["warnings"]))
            for file in ("computational_run", "trigger_design"):
                done = subprocess.run([sys.executable, str(PLUGIN / "contracts" / "validate.py"), str(Path(name) / f"{file}.json")], capture_output=True, text=True, timeout=300, check=False)
                self.assertNotIn("status.conflict", done.stdout)

    def test_a_failed_run_leaves_no_older_design(self):
        document = small_problem()
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            self.write(document, folder)
            (folder / "cutflow_notes.csv").write_text("of the user\n", encoding="utf-8")
            for column in document["prescale_columns"]:
                column["budget"] = {"headroom": 0.0, "rate_hz": 1e-9}
            self.write(document, folder, code=1)
            self.assertEqual([p.name for p in folder.iterdir()], ["cutflow_notes.csv"])


class SmallFaults(unittest.TestCase):
    def test_evaluator_with_negative_figures(self):
        table = {"schema": "figure-table/1", "quantity": "log ratio", "better": "larger", "status": ["synthetic"], "signal_yield": [0.0, 60.0], "background_yield": [0.0, 200.0], "figure": [[-4.0, -8.0], [-1.0, -5.0]]}
        with tempfile.TemporaryDirectory() as folder:
            raw = json.dumps(table).encode()
            (Path(folder) / "table.json").write_bytes(raw)
            document = small_problem(objective={"figure_of_merit": "evaluator", "evaluator": {"file": "table.json", "sha256": hashlib.sha256(raw).hexdigest()}}, selection_rule={"rule": "smallest-use-within", "fraction": 0.8})
            report = run(document, folder)
        best = max(b["figure_of_merit"] for b in report["front"])
        self.assertLess(best, 0.0)
        self.assertEqual(report["chosen"]["optimization"]["use"], min(b["use"] for b in report["front"] if b["figure_of_merit"] >= best / 0.8))
        self.assertAlmostEqual(report["search"]["hypervolume"]["reference_point"][0], 2 * best, delta=1e-12)
        self.assertGreater(report["search"]["hypervolume"]["value"], 0.0)

    def test_negative_prescale_through_a_gene(self):
        document = small_problem()
        document["search_space"].append({"name": "divide", "type": "integer", "low": -3, "high": 3})
        document["prescale_columns"][0]["prescales"]["single"] = {"gene": "divide"}
        with self.assertRaisesRegex(model.InputError, "negative"):
            run(document)

    def test_asimov_with_small_ratios(self):
        """Against the closed form with 80 digits; before, 0.9 % off at b = 1e8 and 2e-3 instead of 0 without a signal."""
        with decimal.localcontext(prec=80):
            for background in (10.0, 1e4, 1e8, 1e10):
                for relative in (1e-3, 0.1, 1.0):
                    for ratio in (1e-9, 1e-5, 0.01, 0.1, 0.499, 0.6):
                        signal = ratio * background
                        s, b = decimal.Decimal(signal), decimal.Decimal(background)
                        v = (decimal.Decimal(relative) * b) ** 2
                        exact = (2 * ((s + b) * ((s + b) * (b + v) / (b * b + (s + b) * v)).ln() - b * b / v * (1 + v * s / (b * (b + v))).ln())).sqrt()
                        self.assertAlmostEqual(model.asimov_significance(signal, background, relative) / float(exact), 1.0, delta=2e-5 if ratio > 0.5 else 1e-13)
        self.assertEqual(model.asimov_significance(0.0, 1e10, 1e-3), 0.0)

    def test_empty_bin_with_rate_0(self):
        document = small_problem()
        for sample in document["samples"]:
            if sample["kind"] == "background":
                sample["events"]["intensity"] = [v * 2.0 / 3.0 for v in sample["events"]["intensity"]]
        with self.assertRaisesRegex(model.Refusal, "condition bin peak: no events"):
            run(document)
        document["processes"][1]["rate_per_live_second"]["peak"] = 0.0
        self.assertIn(run(document)["status"], ("ok", "failed"))

    def test_small_margin_is_flagged(self):
        document = small_problem()
        column = run(document)["chosen"]["evaluation"]["columns"][1]["budget"]["rate_hz"]
        document["prescale_columns"][1]["budget"] = {"headroom": 0.0, "rate_hz": column["value"] + 0.5 * column["uncertainty"]}
        document["search"] = {"method": "user-candidates", "candidates": [run(small_problem())["chosen"]["design"]]}
        report = run(document)
        self.assertEqual(report["chosen"]["evaluation"]["budgets"], "hold")
        self.assertTrue(any("standard deviations of the evaluation sample" in w for w in report["warnings"]))


if __name__ == "__main__":
    unittest.main()
