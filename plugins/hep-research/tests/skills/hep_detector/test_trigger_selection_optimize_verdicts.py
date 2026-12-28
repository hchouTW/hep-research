"""trigger_selection_optimize.py: what it may say without data (rates and live fractions that no event shows, menus that select nothing), copied events, and
files of others in the output folder; and one verdict on the limits of a design wherever a report states it. All events are SYNTHETIC."""
import contextlib
import io
import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from tests.skills.hep_detector.test_trigger_selection_optimize import knapsack_problem, model, one_path_problem, run, small_problem, threshold, tool
from tests.skills.hep_detector.test_trigger_selection_optimize_project import outputs, project_findings

LIVE = {"model": "non-paralyzable", "tau_s": 0.002, "rate": "after-prescales", "minimum_live_fraction": 0.9}


def values(seed, shift, count=200):
    return (shift + np.random.default_rng(seed).standard_normal(count)).tolist()


def live_problem(here, there, roles=("optimization", "evaluation"), **changes):
    """A minimum live fraction without a budget; here and there: rate events of the two roles, seen for 1 ms."""
    document = one_path_problem(here, values(1, 2.0), values(2, 1.0), **{"dead_time": LIVE, **changes})
    del document["prescale_columns"][0]["budget"]
    document["samples"][0]["live_time_s"] = 1e-3
    if "evaluation" in roles:
        document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation", "events": {"x": x}} for s, x in zip(document["samples"], (there, values(3, 2.0), values(4, 1.0)), strict=True)]
    return document


class WithoutData(unittest.TestCase):
    NONE, LOW = [-1.0 - i / 7 for i in range(20)], [-2.0 - i / 7 for i in range(20)]

    def test_minimum_live_fraction_without_a_kept_rate_event(self):
        """84 % limit of the rate: 1841 Hz, a live fraction of 0.21; before, the condition counted as kept."""
        report = run(live_problem(self.NONE, self.LOW))
        self.assertEqual((report["status"], report["feasible"], report["budget_verdict"]), ("incomplete", "unknown", "unknown"))
        self.assertEqual({report["chosen"][role]["live_fraction"]["verdict"] for role in ("optimization", "evaluation")}, {"unknown"})
        self.assertIn("minimum live fraction cannot be judged", str(report["warnings"]))
        self.assertIn("minimum live fraction", str(report["open_points"]))

    def test_one_role_is_enough(self):
        few = {"search_space": [{"name": "edge", "type": "levels", "levels": [0.0]}], "dead_time": {**LIVE, "minimum_live_fraction": 0.3}}
        for here, there in ((self.NONE, [0.5]), ([0.5], self.NONE)):
            report = run(live_problem(here, there, **few))
            self.assertEqual((report["status"], report["feasible"]), ("incomplete", "unknown"), report["warnings"])
        self.assertEqual(run(live_problem([0.5], [0.7], **few))["feasible"], True)

    def test_a_given_rate_needs_no_event(self):
        document = live_problem(self.NONE, self.LOW, dead_time={**LIVE, "rate": "given"})
        document["condition_bins"][0]["input_rate_hz"] = 10.0
        report = run(document)
        self.assertEqual((report["feasible"], report["chosen"]["evaluation"]["live_fraction"]["verdict"]), (True, "holds"))

    def test_designs_of_the_front_and_candidates(self):
        """within_constraints of a design whose rate is not known."""
        report = run(live_problem(self.NONE, self.LOW, search={"method": "user-candidates", "candidates": [{"edge": 1.0}]}))
        self.assertEqual({b["within_constraints"] for b in (*report["front"], *report["candidates"][0].values())}, {"unknown"})

    def test_menu_that_is_switched_off(self):
        """Only prescale 0 keeps the budget; before: status ok with the figure 0."""
        document = one_path_problem([0.5 + i / 50 for i in range(40)], values(1, 2.0), values(2, 1.0), objective={"figure_of_merit": "yield"},
                                    search_space=[{"name": "edge", "type": "levels", "levels": [0.0]}, {"name": "d", "type": "levels", "levels": [0, 1]}])
        document["prescale_columns"][0].update(prescales={"only": {"gene": "d"}}, budget={"headroom": 0.0, "rate_hz": 1.0})
        report = run(document)
        self.assertEqual((report["status"], report["feasible"], report["chosen"]), ("failed", False, None))
        self.assertIn("no path that is on", report["reason"])

    def test_figure_of_0(self):
        report = run(one_path_problem([0.5] * 5, [-1.0 - i / 9 for i in range(9)], values(2, 1.0), objective={"figure_of_merit": "yield"}))
        self.assertEqual(report["chosen"]["optimization"]["figure_of_merit"], 0.0)
        self.assertIn("best figure of merit is 0", str(report["warnings"]))


PATHS = {"free": ("x", None), "low": ("x", 0.5), "high": ("x", 2.0), "other": ("y", 1.0)}


def rare_problem(seed, method, crossed):
    """Few rate events in two condition bins, so that the limits of many designs are exceeded, are kept, or cannot be judged."""
    generator = np.random.default_rng(seed)
    knapsack, menu = method == "knapsack", ["low", "high", "other"] if method == "knapsack" else ["free", "other"]
    samples = []
    for role in ("optimization",) if crossed else ("optimization", "evaluation"):
        base = {"role": role, "origin": "synthetic", "status": ["synthetic"], "weight_column": "w"}
        for kind, name, count, mean in (("rate", "calm", 12, 0.0), ("rate", "busy", 12, 0.3), ("signal", None, 60, 1.5)):
            extra = {"condition_bin": name, "source_class": "zero-bias", "live_time_s": 0.1} if name else {"condition_bin": ["calm", "busy"], "process": "signal"}
            samples.append({**base, **extra, "id": f"{role}_{kind}_{name}", "kind": kind, "events": {
                "x": generator.normal(mean, 1.0, count).tolist(), "y": generator.normal(mean, 1.0, count).tolist(), "w": generator.uniform(0.5, 1.5, count).tolist()}})
    second = {"low": 1, "high": 1, "other": 2} if knapsack else {"free": 1, "other": {"gene": "d"}}
    document = {
        "problem_id": "rare", "condition_bins": [{"id": b, "prescale_column": b, "wall_clock_s": 1.0} for b in ("calm", "busy")],
        "prescale_columns": [{"id": "calm", "prescales": dict.fromkeys(menu, 1), "budget": {"headroom": 0.1, "rate_hz": 60.0}}, {"id": "busy", "prescales": second, "budget": {"headroom": 0.0, "rate_hz": 40.0}}],
        "prescale_model": "coherent", "dead_time": {"model": "none"}, "streams": {"main": {"bytes": 1}},
        "paths": [{"id": n, "logic": threshold(PATHS[n][0], {"gene": "edge"} if n == "free" else PATHS[n][1]), "streams": ["main"]} for n in menu],
        "menu": {"gene": "chosen"} if knapsack else menu, "offline": [],
        "search_space": [{"name": "chosen", "type": "subset", "options": menu}] if knapsack else [{"name": "edge", "type": "levels", "levels": [0.0, 1.0, 2.0, 3.0]}, {"name": "d", "type": "levels", "levels": [0, 1, 2]}],
        "processes": [{"id": "signal", "kind": "signal", "rate_per_live_second": {"calm": 1.0, "busy": 1.0}}], "samples": samples,
        "objective": {"figure_of_merit": "yield"}, "selection_rule": {"rule": "best-figure-of-merit"}, "search": {"method": method}}
    if not knapsack:                       # the limit of one bin is a live fraction only
        document["dead_time"] = {"model": "non-paralyzable", "tau_s": 0.01, "rate": "after-prescales", "minimum_live_fraction": 0.7}
        del document["prescale_columns"][1]["budget"]
    if method == "nsga2":
        document["search"].update(seed=seed, population=8, max_evaluations=40)
    if method == "user-candidates":
        document["search"]["candidates"] = [{"edge": e, "d": d} for e, d in itertools.product((0.0, 1.0, 2.0, 3.0), (0, 1, 2))]
    if crossed:
        document["cross_fitting"] = {"folds": 3, "seed": seed, "minimum_effective_size": 1}
    return document


def own_rate(column, design, events, share=1.0):
    """(rate, whether a path is on, whether an event is kept) in the bin of a prescale column; events: [(x, y, weight), ...]; share: of the live time."""
    prescales = {n: design[p["gene"]] if isinstance(p, dict) else p for n, p in column["prescales"].items() if n in design.get("chosen", column["prescales"])}
    kept = [weight * max((1.0 / p for n, p in prescales.items() if p and {"x": x, "y": y}[PATHS[n][0]] > (design["edge"] if n == "free" else PATHS[n][1])), default=0.0) for x, y, weight in events]
    return sum(kept) / (0.1 * share), any(prescales.values()), any(kept)


def own_limits(document, designs):
    """The verdict on each limit; designs: [(design, {bin: its events}, its share of the live time), ...], for several the mean over them."""
    verdicts, whole = {}, sum(share for *_, share in designs)
    for column in document["prescale_columns"]:
        parts = [(share / whole, *own_rate(column, design, events[column["id"]], share)) for design, events, share in designs]
        blind = any(on for _, _, on, _ in parts) and not any(seen for *_, seen in parts)
        budget, least = column.get("budget"), document["dead_time"].get("minimum_live_fraction")
        if budget:
            exceeded = sum(share * rate for share, rate, *_ in parts) > budget["rate_hz"] * (1.0 - budget["headroom"])
            verdicts[f"rate_hz, column {column['id']}"] = "exceeded" if exceeded else "unknown" if blind else "holds"
        if least:
            exceeded = sum(share / (1.0 + 0.01 * rate) for share, rate, *_ in parts) < least
            states = {verdicts.get("live_fraction", "holds"), "exceeded" if exceeded else "unknown" if blind else "holds"}
            verdicts["live_fraction"] = next(v for v in ("exceeded", "unknown", "holds") if v in states)
    return verdicts


def own_verdict(document, design, events, share=1.0):
    """False, "unknown" or True from the events of the condition bins."""
    states = own_limits(document, [(design, events, share)]).values()
    return False if "exceeded" in states else "unknown" if "unknown" in states else True


class OneVerdict(unittest.TestCase):
    """The verdict on the limits of every design block of a report against the one from the events."""

    @staticmethod
    def rate_events(document, role):
        return {s["condition_bin"]: list(zip(*(s["events"][k] for k in "xyw"), strict=True)) for s in document["samples"] if s["kind"] == "rate" and s["role"] == role}

    @staticmethod
    def fold_events(document, fold):
        """The rate events held out in a fold."""
        events, settings = tool.read_events(document, tool.Problem(document, "."), ".")[0]["optimization"], document["cross_fitting"]
        folds = tool.balanced_folds(events, settings["folds"], np.random.default_rng([settings["seed"], 0]))
        found = {}
        for name in ("calm", "busy"):
            source = events["rate", name]
            mine = folds[source.ids[:source.reached]] == fold
            found[name] = list(zip(*(source.columns[k][mine].tolist() for k in "xy"), source.weight[:source.reached][mine].tolist(), strict=True))
        return found

    def blocks(self, document, report):
        """(place, stated verdict, own verdict) of every design block."""
        events = {role: self.rate_events(document, role) for role in ("optimization", "evaluation")}

        def of(place, block):
            return place, block["within_constraints"], own_verdict(document, block["design"], events[block["sample_role"]])
        yield from (of("front", b) for b in report["front"])
        yield from (of("candidates", b) for row in report.get("candidates", ()) for b in row.values())
        yield from (of("best judged", b) for b in report.get("best_judged_design", {}).values())
        if "nearest_design" in report:
            yield of("nearest", report["nearest_design"])
        if report["chosen"]:
            blocks = [b for k, b in report["chosen"].items() if k != "design"]
            yield from (of("chosen", b) for b in blocks)
            for block in blocks:
                own = own_limits(document, [(block["design"], events[block["sample_role"]], 1.0)])
                yield from (("limits", q["verdict"], own.pop(f"rate_hz, column {c['column']}")) for c in block["columns"] for q in c["budget"].values())
                yield "limits", {k: block[k]["verdict"] for k in ("live_fraction",) if k in block}.get("live_fraction"), own.get("live_fraction")
            if "cross_fitting" not in report:
                verdicts = [b["within_constraints"] for b in blocks]
                yield "report", report["feasible"], False if False in verdicts else "unknown" if "unknown" in verdicts else True
        if report.get("flatness", "unknown") != "unknown":
            center = report["chosen"]["design"]
            yield from (("neighbours", r["within_constraints"], own_verdict(document, {**center, r["gene"]: r["value"]}, events["evaluation"])) for r in report["flatness"]["neighbours"])
        if report.get("cross_fitting", {}).get("fold_results"):
            groups = {}
            for block in report["cross_fitting"]["fold_results"]:
                events = self.fold_events(document, block["fold"])
                yield "folds", block["within_constraints"], own_verdict(document, block["design"], events, 1.0 / 3.0)
                groups.setdefault(json.dumps(block["design"]), []).append(events)
            means = own_limits(document, [(json.loads(d), {b: [e for part in parts for e in part[b]] for b in parts[0]}, len(parts) / 3.0) for d, parts in groups.items()])
            for name, row in report["cross_fitting"]["limits"].items():
                yield "mean of the folds", row["verdict"], means.pop(name)
            yield "limits left out", tuple(means), ()

    def test_every_block_of_every_method(self):
        found = {}
        for method, crossed, seed in itertools.product(("grid", "nsga2", "knapsack", "user-candidates"), (False, True), range(25)):
            document = rare_problem(seed, method, crossed)
            report = run(document)
            for place, stated, own in self.blocks(document, report):
                self.assertEqual(stated, own, (method, crossed, seed, place))
                found.setdefault((method, place), set()).add(stated)
            if method in ("grid", "user-candidates"):
                designs = [{"edge": e, "d": d} for e, d in itertools.product((0.0, 1.0, 2.0, 3.0), (0, 1, 2))]
                own = [own_verdict(document, d, self.rate_events(document, "optimization")) for d in designs]
                self.assertEqual((report["search"]["feasible_candidates"], report["search"]["candidates_without_rate_data"]), (own.count(True), own.count("unknown")))
        for method in ("grid", "nsga2", "knapsack", "user-candidates"):      # the comparison has seen each verdict where it can occur
            for place, verdicts in (("front", {"unknown", True}), ("chosen", {False, "unknown", True}), ("neighbours", {False, "unknown", True}), ("folds", {False, "unknown", True}), ("mean of the folds", {"exceeded", "unknown", "holds"})):
                self.assertEqual(found[method, place], verdicts, (method, place))
        self.assertEqual(found["user-candidates", "candidates"], {False, "unknown", True})

    def test_best_design_that_can_be_judged(self):
        """The search takes a design without rate events; the report names the best one with them, by the rule, and does not choose it."""
        rate, signal = [i * 3.4 / 50 for i in range(51)], [3.6 + i / 50 for i in range(70)]
        document = one_path_problem(rate, signal, values(2, 1.0), objective={"figure_of_merit": "yield"}, search_space=[{"name": "edge", "type": "levels", "levels": [2.0, 3.0, 3.5]}])
        document["prescale_columns"][0]["budget"]["rate_hz"] = 100.0
        document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation", "events": {"x": [v + 0.0123 * (i % 7 + 1) / 7 for i, v in enumerate(s["events"]["x"])]}} for s in document["samples"]]
        report = run(document)
        self.assertEqual((report["status"], report["chosen"]["design"], [b["design"] for b in report["front"]]), ("incomplete", {"edge": 3.5}, [{"edge": 3.5}]))
        self.assertEqual((report["search"]["feasible_candidates"], report["search"]["candidates_without_rate_data"]), (2, 1))
        best = report["best_judged_design"]
        self.assertEqual({r: (b["design"], b["within_constraints"]) for r, b in best.items()}, dict.fromkeys(("optimization", "evaluation"), ({"edge": 3.0}, True)))
        self.assertIn("It was not chosen", str(report["warnings"]))
        self.assertNotIn("EXCEEDS", str(report["warnings"]))
        document["samples"][3]["events"]["x"] = [v + 0.0051 for v in rate if v < 2.9]        # now 3.0 cannot be judged on the evaluation sample
        self.assertEqual(run(document)["best_judged_design"]["evaluation"]["design"], {"edge": 2.0})
        document["samples"][3]["events"]["x"] = [v + 1.6051 for v in rate]          # here 3.5 can be judged, but not on the sample of the search
        self.assertEqual(run(document)["best_judged_design"]["evaluation"]["design"], {"edge": 3.0})
        document["samples"][3]["events"]["x"] = [v + 0.0051 for v in rate]
        document["search_space"][0]["levels"] = [3.5]
        self.assertIn("no evaluated design with a figure of merit has limits that can be judged", str(run(document)["warnings"]))
        document["search_space"][0]["levels"] = [2.0]
        self.assertNotIn("best_judged_design", run({**document, "samples": document["samples"][:3]}))

    def test_equal_designs(self):
        """A path without events in a column of its own: off, every limit is judged; on, one is not. Figure and use are equal."""
        document = rare_problem(1, "grid", False)
        document["paths"][1]["logic"] = threshold("y", 50.0)
        document["prescale_columns"][1]["prescales"]["free"], document["prescale_columns"][0]["budget"]["rate_hz"] = 0, 1e3
        document["search_space"][0]["levels"], document["dead_time"]["tau_s"] = [0.0], 1e-3
        for order in ((0, 1), (1, 0)):
            document["search"] = {"method": "user-candidates", "candidates": [{"edge": 0.0, "d": d} for d in order]}
            report = run(document)
            self.assertEqual((report["chosen"]["design"]["d"], {b["within_constraints"] for b in report["front"]}), (0, {True}))

    def test_reason_without_a_figure(self):
        """No design has a background event; the only limits are unknown or exceeded."""
        document = one_path_problem([-1.0], values(1, 2.0), [-1.5])
        self.assertIn("designs that exceed no limit exist", run(document)["reason"])
        document["samples"][0]["events"]["x"] = [5.0] * 20
        self.assertIn("no evaluated design keeps every budget", run(document)["reason"])

    def test_live_fraction_that_is_the_same_for_every_rate(self):
        """No dead time, or the minimum 0."""
        for change, verdict in (({"tau_s": 0}, "holds"), ({"minimum_live_fraction": 0}, "holds"), ({}, "unknown")):
            report = run(live_problem(WithoutData.NONE, WithoutData.LOW, dead_time={**LIVE, **change}))
            self.assertEqual({report["chosen"][r]["live_fraction"]["verdict"] for r in ("optimization", "evaluation")}, {verdict})
            self.assertEqual((report["status"], report["feasible"]), ("ok", True) if verdict == "holds" else ("incomplete", "unknown"))

    def test_no_limit_is_stated(self):
        document = small_problem(count=60)
        for column in document["prescale_columns"]:
            del column["budget"]
        self.assertEqual(run(document)["budget_verdict"], "none stated")
        crossed = small_problem(count=60, roles=("optimization",), cross_fitting={"folds": 2, "seed": 1, "minimum_effective_size": 1})
        for column in crossed["prescale_columns"]:
            del column["budget"]
        report = run(crossed)
        self.assertEqual((report["budget_verdict"], report["feasible"]), ("none stated", "not-evaluated"))

    def test_limits_without_a_cross_fitted_figure(self):
        """Two exclusive regions with one background event each: the folds have limits, but the figure needs a background event."""
        seen = set()
        for seed in range(12):
            regions = {"left": (0.0, 1.0), "right": (2.0, 3.0)}
            document = one_path_problem([i % 4 + i / 200 for i in range(160)], [i % 4 + i / 170 for i in range(150)], [0.5, 2.5], cross_fitting={"folds": 2, "seed": seed, "minimum_effective_size": 1},
                                        paths=[{"id": n, "logic": {"op": "and", "terms": [threshold("x", low), threshold("x", high, "<")]}, "streams": ["main"]} for n, (low, high) in regions.items()],
                                        menu={"gene": "region", "cases": {n: [n] for n in regions}}, search_space=[{"name": "region", "type": "categorical", "options": list(regions)}])
            document["prescale_columns"][0].update(prescales=dict.fromkeys(regions, 1), budget={"headroom": 0.0, "rate_hz": 100.0})
            report = run(document)
            fitted = report["cross_fitting"]
            if fitted["figure_of_merit"] == "unknown" and fitted["limits"]:
                seen.add(seed)
                self.assertEqual({r["verdict"] for r in fitted["limits"].values()}, {"holds"})
                self.assertEqual((report["status"], report["feasible"]), ("incomplete", "not-evaluated"))
                self.assertTrue(report["budget_verdict"].startswith("holds on the optimization sample and on the held-out events"), report["budget_verdict"])
                self.assertEqual(len(report["open_points"]), 1)
                self.assertIn("cross-fitting gives no value", report["open_points"][0])
        self.assertTrue(seen)


    def test_half_known_verdicts(self):
        """No rate event of the search for the chosen design; exceeded on the evaluation sample, or without any fold that has a design."""
        rate, signal = [-1.0 + i / 16 for i in range(40)], [2.1 + i / 70 for i in range(60)]
        document = one_path_problem(rate, signal, [-1.0, 2.5], search_space=[{"name": "edge", "type": "levels", "levels": [1.0, 2.0]}])
        document["prescale_columns"][0]["budget"]["rate_hz"] = 15.0
        judged = {**document, "samples": document["samples"] + [{**s, "id": f"other_{s['id']}", "role": "evaluation", "events": {"x": x}} for s, x in zip(
            document["samples"], ([v * 1.7 + 0.013 for v in rate], [v + 0.0057 for v in signal], [-1.1, 2.6]), strict=True)]}
        judged["samples"][3]["events"]["x"] += [3.0 + i / 33 for i in range(40)]
        report = run(judged)
        self.assertEqual((report["chosen"]["design"], report["status"]), ({"edge": 2.0}, "failed"))
        self.assertEqual(report["budget_verdict"], "unknown on the optimization sample, EXCEEDED on the evaluation sample")
        self.assertEqual(report["best_judged_design"]["optimization"]["design"], {"edge": 1.0})
        self.assertEqual([report["best_judged_design"][role]["within_constraints"] for role in ("optimization", "evaluation")], [True, False])
        self.assertEqual(len([w for w in report["warnings"] if "best_judged_design" in w and "It EXCEEDS a limit on the evaluation sample" in w]), 1)
        crossed = {**document, "cross_fitting": {"folds": 2, "seed": 1, "minimum_effective_size": 1}}
        report = run(crossed)
        self.assertEqual((report["chosen"]["design"], report["cross_fitting"]["fold_results"], report["status"]), ({"edge": 2.0}, [], "incomplete"))
        self.assertEqual(report["best_judged_design"]["optimization"]["design"], {"edge": 1.0})
        self.assertEqual([sum(text in p for p in report["open_points"]) for text in ("no event of a rate sample is kept", "cannot be judged on held-out events", "gives no value")], [1, 1, 1])

    def test_no_folds_and_a_limit_that_needs_no_event(self):
        """One background event, so a fold has no design; only a limit that depends on the rate is unknown then."""
        for change, verdict in (({"tau_s": 0}, "holds"), ({"minimum_live_fraction": 0}, "holds"), ({"rate": "given"}, "holds"), ({"minimum_live_fraction": 0.1}, "unknown")):
            document = live_problem([0.5 + i / 70 for i in range(40)], [], roles=("optimization",), dead_time={**LIVE, **change}, search_space=[{"name": "edge", "type": "levels", "levels": [0.0]}],
                                    cross_fitting={"folds": 2, "seed": 1, "minimum_effective_size": 1})
            document["samples"][0]["live_time_s"], document["samples"][2]["events"]["x"] = 1.0, [-1.0, 0.7]
            if "rate" in change:
                document["condition_bins"][0]["input_rate_hz"] = 1.0
            report = run(document)
            self.assertEqual((report["cross_fitting"]["fold_results"], report["status"]), ([], "incomplete"))
            self.assertEqual((report["feasible"], report["budget_verdict"].split()[0]), ("unknown" if verdict == "unknown" else "not-evaluated", verdict), change)
            self.assertEqual("the limits cannot be judged on held-out events" in report["open_points"], verdict == "unknown")
            self.assertNotIn("mean over the designs", report["budget_verdict"])

    def test_unknown_only_on_the_held_out_events(self):
        """The chosen design is judged, so no other one is named, whatever the order of an equal menu with more paths."""
        for menus in (("both", "one"), ("one", "both")):
            document = one_path_problem([-1.0 + i / 40 for i in range(80)] + [1.5], [1.2 + i / 60 for i in range(60)], values(2, 1.0), objective={"figure_of_merit": "yield"},
                                        search_space=[{"name": "edge", "type": "levels", "levels": [1.0]}, {"name": "m", "type": "categorical", "options": list(menus)}],
                                        menu={"gene": "m", "cases": {"both": ["only", "never"], "one": ["only"]}}, cross_fitting={"folds": 2, "seed": 1, "minimum_effective_size": 1})
            document["paths"].append({"id": "never", "logic": threshold("x", 1e6), "streams": ["main"]})
            document["prescale_columns"][0]["prescales"]["never"] = 1
            original = tool.judge_folds
            with mock.patch.object(tool, "judge_folds", lambda *args: {k: {**v, "verdict": "unknown"} for k, v in original(*args).items()}):
                report = run(document)
            self.assertEqual((report["chosen"]["design"], report["chosen"]["optimization"]["budgets"], report["feasible"]), ({"edge": 1.0, "m": "one"}, "hold", "unknown"))
            self.assertNotIn("best_judged_design", report)
            self.assertNotIn("the limits of the chosen design cannot be judged", str(report["warnings"]))
            self.assertIn("on all events the chosen design can be judged", str(report["open_points"]))

    def test_best_judged_design_among_equal_ones(self):
        """As in the front: the one with the fewest paths."""
        for menus in (("both", "one"), ("one", "both")):
            document = one_path_problem([-1.0 + i / 16 for i in range(40)], values(1, 2.6), values(2, 1.0), objective={"figure_of_merit": "yield"},
                                        search_space=[{"name": "m", "type": "categorical", "options": [*menus, "blind"]}],
                                        menu={"gene": "m", "cases": {"both": ["only", "never"], "one": ["only"], "blind": ["high"]}})
            document["paths"] = [{"id": n, "logic": threshold("x", v), "streams": ["main"]} for n, v in (("only", 1.0), ("never", 1e6))]
            document["paths"].append({"id": "high", "logic": {"op": "or", "terms": [threshold("x", 1.5), threshold("x", -50.0, "<")]}, "streams": ["main"]})
            document["prescale_columns"][0].update(prescales={"only": 40, "never": 1, "high": 1}, budget={"headroom": 0.0, "rate_hz": 100.0})
            report = run(document)
            self.assertEqual((report["chosen"]["design"], report["best_judged_design"]["optimization"]["design"]), ({"m": "blind"}, {"m": "one"}))


class EqualMenus(unittest.TestCase):
    RULES = ({"rule": "best-figure-of-merit"}, {"rule": "smallest-use-within", "fraction": 0.5})

    @staticmethod
    def region(low, high):
        return {"op": "and", "terms": [threshold("latent", low), threshold("latent", high, "<")]}

    def nested_problem(self, seed, rule):
        """Six paths, of which some lie inside others and some are off."""
        generator = np.random.default_rng([9, seed])
        document = knapsack_problem(seed, paths=6, overlap=True, events=int(generator.integers(30, 200)), tight=generator.uniform(0.1, 1.0))
        for path in document["paths"]:                                 # regions that can lie inside each other, and thresholds
            if generator.random() < 0.6:
                path["logic"] = self.region(*sorted(generator.choice([0.0, 0.2, 0.5, 0.8, 1.2, 2.0, 9.0], 2, replace=False).tolist()))
        for column in document["prescale_columns"]:
            column["prescales"] = {n: int(generator.choice([0, 1, 1, 1, 2])) for n in column["prescales"]}
        document["selection_rule"], document["search"]["steps_per_budget"] = rule, 200
        return document

    def test_paths_that_add_nothing(self):
        """Two regions, two paths inside the first one, one without a signal event, and one that is off, which would leave the report incomplete."""
        paths = {"inner": self.region(0.1, 0.4), "off": threshold("latent", -1.0), "first": self.region(-1.0, 1.0), "idle": threshold("latent", 1e6), "other_inner": self.region(0.5, 0.8),
                 "second": self.region(1.0, 9e5)}
        document = knapsack_problem(3, paths=4, tight=2.0)
        document["paths"] = [{"id": n, "logic": logic, "streams": ["main"], "role": "reference" if n == "off" else "physics"} for n, logic in paths.items()]
        document["search_space"][0]["options"] = list(paths)
        for column in document["prescale_columns"]:
            column["prescales"] = {n: int(n != "off") for n in paths}
        for method in ("knapsack", "grid"):
            report = run({**document, "search": {"method": method}})
            self.assertEqual((report["chosen"]["design"], report["open_points"]), ({"chosen": ["first", "second"]}, []), method)
            if method == "knapsack":
                bound = report["search"]["knapsack"]
                self.assertEqual((bound["exact"], bound["upper_bound"]), (True, report["chosen"]["optimization"]["figure_of_merit"]))

    def test_the_only_rate_event_of_a_bin(self):
        """The path "seen" adds nothing to the figure, but without it one bin has no rate event; the other ones that add nothing go."""
        document = knapsack_problem(3, paths=4, tight=2.0)
        paths = {"first": self.region(-1.0, 1.0), "seen": self.region(0.2, 1.1), "inner": self.region(0.1, 0.4), "second": self.region(1.0, 9e5), "other_inner": self.region(0.5, 0.8)}
        document["paths"] = [{"id": n, "logic": logic, "streams": ["main"]} for n, logic in paths.items()]
        document["search_space"][0]["options"] = list(paths)
        first, second = document["prescale_columns"]
        first["prescales"], second["prescales"] = dict.fromkeys(paths, 1), {**dict.fromkeys(paths, 0), "seen": 1, "first": 1}
        document["samples"][1]["events"]["latent"] = [1.05] + [50.0] * 399                  # in the second bin only "seen" keeps one
        document["samples"][2]["events"]["latent"] = [v if v < 1.0 or v > 1.1 else 1.2 for v in document["samples"][2]["events"]["latent"]]
        for method in ("grid", "knapsack"):
            report = run({**document, "search": {"method": method}})
            self.assertEqual((report["chosen"]["design"], report["chosen"]["optimization"]["within_constraints"]), ({"chosen": ["first", "seen", "second"]}, True), method)

    def test_against_all_subsets(self):
        """The bound holds, exact is true only for the optimum, and no path of the chosen menu can be left out for nothing."""
        exact = 0
        for seed, rule in itertools.product(range(60), self.RULES):
            document = self.nested_problem(seed, rule)
            found, best = run(document), run({**document, "search": {"method": "grid"}, "selection_rule": self.RULES[0]})
            self.assertEqual(found["chosen"] is None, best["chosen"] is None)
            if best["chosen"] is None:                                       # no path that is on fits
                continue
            bound, value = found["search"]["knapsack"], best["chosen"]["optimization"]["figure_of_merit"]
            self.assertGreaterEqual(bound["upper_bound"], value * (1 - 1e-12))
            self.assertLessEqual(bound["value"], value * (1 + 1e-12))
            if bound["exact"]:
                exact += 1
                self.assertAlmostEqual(bound["value"], value, delta=1e-12 * value)
            menu, figure = found["chosen"]["design"]["chosen"], found["chosen"]["optimization"]["figure_of_merit"]
            smaller = run({**document, "search": {"method": "user-candidates", "candidates": [{"chosen": [p for p in menu if p != left_out]} for left_out in menu]}})
            self.assertTrue(all(row["optimization"]["figure_of_merit"] < figure for row in smaller["candidates"]), (seed, rule, menu))
        self.assertTrue(exact)


class CopiedEvents(unittest.TestCase):
    def test_equal_only_in_float32(self):
        """Honest double-precision values; 100000 of them always have pairs that are equal as float32."""
        generator = np.random.default_rng(1)
        document = one_path_problem(generator.standard_normal(100_000).tolist(), values(1, 2.0), values(2, 1.0))
        document["prescale_columns"][0]["budget"]["rate_hz"] = 1e6
        self.assertNotIn("another one", str(run(document)["warnings"]))
        x = document["samples"][0]["events"]["x"]
        x[7], x[9], x[11], x[12] = x[3], x[3], 0.0, -0.0                                # -0.0 is 0
        self.assertIn("(3 in rate_sample)", str(run(document)["warnings"]))
        with tempfile.TemporaryDirectory() as folder:                               # a file with float32 numbers has no more digits
            np.savez(Path(folder) / "rate.npz", x=np.array(x, np.float32))
            document["samples"][0] = {**{k: v for k, v in document["samples"][0].items() if k != "events"}, "file": "rate.npz"}
            found = np.array(x, np.float32) + np.float32(0)
            self.assertIn(f"({found.size - np.unique(found).size} in rate_sample)", str(run(document, folder)["warnings"]))

    def test_copies_inside_an_evaluation_sample(self):
        """Every event four times: half of the uncertainty."""
        document = small_problem()
        self.assertNotIn("another one", str(run(document)["warnings"]))
        for sample in document["samples"]:
            if sample["role"] == "evaluation":
                sample["events"] = {k: v * 4 for k, v in sample["events"].items()}
        self.assertIn("If they are copies, the uncertainties are too small", str(run(document)["warnings"]))

    @staticmethod
    def pair(generator, shared, draw):
        """Signal samples of both roles as float32 numbers, with this many common events."""
        document = one_path_problem(values(1, 0.0), [], [], event_key=[])
        del document["event_key"]
        document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation"} for s in document["samples"]]
        first, second = (draw(generator, 300) for _ in range(2))
        for name, column in second.items():
            column[:shared] = first[name][:shared]
        order = generator.permutation(300)
        for i, sample in enumerate(document["samples"]):
            x = first if i == 1 else {k: v[order] for k, v in second.items()} if i == 4 else {"x": generator.standard_normal(300), "w": generator.uniform(0.5, 1.5, 300)}
            sample.update(weight_column="w", events={k: v.astype(np.float32).tolist() for k, v in x.items()})
        return document

    def test_part_of_a_float32_sample(self):
        """20 of 300 events; the numbers have no more digits than float32."""
        def smooth(generator, count):
            return {"x": generator.standard_normal(count), "w": generator.uniform(0.5, 1.5, count)}
        for seed in range(5):
            warnings = str(run(self.pair(np.random.default_rng([1, seed]), 20, smooth))["warnings"])
            self.assertRegex(warnings, "signal_sample .*may share events .20 pairs")

    def test_independent_float32_samples(self):
        """No warning, also with repeated values, coarse values, a grid, and two different distributions."""
        def draws(generator, count):
            yield "smooth", generator.standard_normal(count), generator.standard_normal(count)
            yield "grid", generator.integers(0, 3000, count) / 4096 * 1.7, generator.integers(0, 3000, count) / 4096 * 1.7
            yield "peak", generator.integers(0, 300, count) / 4096 * 1.7, generator.integers(0, 9000, count) / 4096 * 1.7
            yield "heavy", np.exp(3 * generator.standard_normal(count)), np.exp(generator.standard_normal(count))
            yield "atoms", np.where(generator.random(count) < 0.7, 0.123456, generator.standard_normal(count)), np.where(generator.random(count) < 0.7, 0.123456, generator.standard_normal(count))
        doubt = np.log(model.DOUBTFUL_PROBABILITY / 48)
        for seed in range(400):
            for name, first, second in draws(np.random.default_rng([2, seed]), 1000):
                found = model.chance_of_single_pairs(*(v.astype(np.float32) for v in (first, second)))
                self.assertGreater(found[2], doubt, (name, seed, found))


class OutputFolder(unittest.TestCase):
    NAMES = ("computational_run.json", "cutflow.json", "pareto.json", "trigger_design.json")

    def refused(self, document, root):
        """A run that must change nothing in the folder."""
        before = {p.name: p.read_bytes() for p in (root / "artifacts").iterdir()}
        (root / "problem.json").write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(SystemExit) as stopped, mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            tool.main(["--input", str(root / "problem.json"), "--out", str(root / "artifacts"), "--root", str(root)])
        self.assertEqual(stopped.exception.code, 2)
        self.assertEqual({p.name: p.read_bytes() for p in (root / "artifacts").iterdir()}, before)

    def test_files_of_others_stay(self):
        for name in (*self.NAMES, "cutflow_notes.csv"):
            with tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "artifacts").mkdir()
                (Path(folder) / "artifacts" / name).write_text("{}", encoding="utf-8")
                self.refused({"malformed": True}, Path(folder))
                self.refused(small_problem(count=60), Path(folder))

    def test_a_changed_file_stays_and_an_unchanged_one_goes(self):
        document = small_problem(count=60)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for _ in range(2):                                            # the second run replaces the files of the first one
                outputs(document, root)
                self.assertLessEqual(set(self.NAMES), {p.name for p in (root / "artifacts").iterdir()})
            for name in ("cutflow.json", "pareto.json", "trigger_design.json", *[p.name for p in (root / "artifacts").glob("*.csv")][:1]):
                path = root / "artifacts" / name
                kept = path.read_bytes()
                path.write_bytes(kept.replace(b"small", b"completed", 1) if name.endswith("json") else kept + b"\n")
                self.refused(document, root)
                path.write_bytes(kept)
            report, _ = outputs({**document, "dead_time": {**document["dead_time"], "minimum_live_fraction": 1.0}}, root)
            self.assertEqual((report["status"], list((root / "artifacts").iterdir())), ("failed", []))     # a failed run leaves no older design


    def during(self, name, action, root):
        """(exit code, report, stderr) of a run in which action happens just before this function of the tool is called."""
        original, printed, errors = getattr(tool, name), io.StringIO(), io.StringIO()

        def wrapped(*args, **options):
            action()
            return original(*args, **options)
        with mock.patch.object(tool, name, wrapped), mock.patch("sys.stdout", printed), mock.patch("sys.stderr", errors):
            code = tool.main(["--input", str(root / "problem.json"), "--out", str(root / "artifacts"), "--root", str(root)])
        return code, json.loads(printed.getvalue()), errors.getvalue()

    def test_a_file_that_appears_during_the_search(self):
        """Before the check, or between it and the writing: it stays, nothing else does, and the report is still printed."""
        for name, moment in (("pareto.json", "search"), ("cutflow_notes.csv", "search"), ("trigger_design.json", "draft_design"), ("cutflow.json", "cutflow")):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
                path = root / "artifacts" / name

                def appears(path=path):
                    path.parent.mkdir(exist_ok=True)
                    path.write_text("of another one", encoding="utf-8")
                code, report, errors = self.during(moment, appears, root)
                self.assertEqual((code, report["status"], report["status_of_the_search"], report["ok"]), (2, "rejected", "ok", False), name)
                self.assertEqual([(p.name, p.read_text(encoding="utf-8")) for p in path.parent.iterdir()], [(name, "of another one")])
                self.assertIn(name, report["error"])
                self.assertIn(name, errors)
                self.assertEqual(report["chosen"]["design"], run(small_problem(count=60))["chosen"]["design"])

    def test_two_runs_in_one_folder(self):
        """The second one finishes inside the search of the first one, which then writes nothing."""
        with tempfile.TemporaryDirectory() as folder:
            root, other, kept = Path(folder), {**small_problem(seed=2, count=60), "problem_id": "second"}, {}

            def second_run():
                if not kept:
                    kept["started"] = b""
                    (root / "second.json").write_text(json.dumps(other), encoding="utf-8")
                    with mock.patch("sys.stdout"):
                        self.assertEqual(tool.main(["--input", str(root / "second.json"), "--out", str(root / "artifacts"), "--root", str(root)]), 0)
                    kept.update({p.name: p.read_bytes() for p in (root / "artifacts").iterdir()})
            (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
            code, report, _ = self.during("search", second_run, root)
            kept.pop("started")
            self.assertEqual((code, report["status"]), (2, "rejected"))
            self.assertEqual({p.name: p.read_bytes() for p in (root / "artifacts").iterdir()}, kept)
            self.assertEqual(outputs(other, root)[0]["status"], "ok")                 # and the next run is not blocked

    def test_two_runs_that_overlap_while_writing(self):
        """Another run removes the files of this one just before the last file is written, and perhaps writes its own: no silent end, and its files stay."""
        for writes in (False, True):
            with tempfile.TemporaryDirectory() as folder:
                root, kept = Path(folder), {}
                (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
                original = tool.NewFiles.write_json

                def paused(target, name, document):
                    if name == "trigger_design.json" and not kept:
                        kept["started"] = b""
                        tool.remove_earlier_files(root / "artifacts")
                        if writes:
                            with mock.patch("sys.stdout"):
                                self.assertEqual(tool.main(["--input", str(root / "problem.json"), "--out", str(root / "artifacts"), "--root", str(root)]), 0)
                            kept.update({p.name: p.read_bytes() for p in (root / "artifacts").iterdir()})
                    return original(target, name, document)
                with mock.patch.object(tool.NewFiles, "write_json", paused):
                    code, report, errors = self.during("search", lambda: None, root)
                kept.pop("started")
                self.assertEqual((code, report["status"], report["status_of_the_search"], "files" in report), (2, "rejected", "ok", False), writes)
                self.assertIn("trigger_design.json" if writes else "pareto.json", errors)
                self.assertEqual({p.name: p.read_bytes() for p in (root / "artifacts").iterdir()}, kept)

    def test_a_file_that_changes_while_writing_is_left_and_the_message_says_so(self):
        """Only the mode of one file changes: the run ends as rejected, the other files are removed and this one is not called removed."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
            original = tool.NewFiles.write_json

            def changed(target, name, document):
                digest = original(target, name, document)
                if name == "trigger_design.json":
                    (target.folder / "pareto.json").chmod(0o600)
                return digest
            with mock.patch.object(tool.NewFiles, "write_json", changed):
                code, report, errors = self.during("search", lambda: None, root)
            self.assertEqual((code, report["status"]), (2, "rejected"))
            self.assertEqual([p.name for p in (root / "artifacts").iterdir()], ["pareto.json"])
            self.assertIn("pareto.json: removed or changed by another program while the files were written, and left as found", errors)
            self.assertNotIn("no files were left", errors)

    def test_another_error_does_not_hide_a_changed_file(self):
        """found in review: with a full disk after the change, the message said that the files were removed and did not name the one that stays"""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
            original = tool.NewFiles.write_json

            def fails(target, name, document):
                if name == "computational_run.json":
                    (target.folder / "pareto.json").write_text("of another one", encoding="utf-8")
                    raise OSError("disk full")
                return original(target, name, document)
            with mock.patch.object(tool.NewFiles, "write_json", fails):
                code, report, errors = self.during("search", lambda: None, root)
            self.assertEqual((code, report["status"], [p.name for p in (root / "artifacts").iterdir()]), (2, "rejected", ["pareto.json"]))
            for text in ("disk full", "were removed, except any that is named here as left", "pareto.json: removed or changed by another program", "left as found"):
                self.assertIn(text, report["error"])
                self.assertIn(text, errors)

    def test_a_write_that_breaks_off_leaves_no_part_of_a_file(self):
        """found in review: no test failed when a file was noted only after a write that succeeded. Then a part of it stays and blocks the next run"""
        class Full:
            """The disk is full after some bytes of the file, or when it is closed."""

            def __init__(self, stream, while_writing):
                self.stream, self.while_writing = stream, while_writing

            def __enter__(self):
                return self

            def __exit__(self, kind, *_):
                self.stream.close()
                if kind is None:
                    raise OSError(28, "No space left on device")

            def write(self, raw):
                self.stream.write(raw[:20])
                if self.while_writing:
                    raise OSError(28, "No space left on device")
        original = Path.open
        for name in ("pareto.json", "computational_run.json"):  # an early and a late file
            for while_writing in (True, False):
                with tempfile.TemporaryDirectory() as folder, self.subTest(name=name, while_writing=while_writing):
                    root, broken = Path(folder), []
                    (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
                    before = {p: p.read_bytes() for p in root.iterdir()}

                    def opened(path, mode="r", *args, name=name, broken=broken, while_writing=while_writing, **options):
                        stream = original(path, mode, *args, **options)
                        if path.name == name and mode == "xb":
                            broken.append(path)
                            return Full(stream, while_writing)
                        return stream
                    with mock.patch.object(Path, "open", opened):
                        code, report, errors = self.during("search", lambda: None, root)
                    self.assertEqual((len(broken), code, report["status"], "files" in report), (1, 2, "rejected", False))
                    self.assertIn("No space left on device", errors)
                    self.assertEqual(list((root / "artifacts").iterdir()), [])
                    self.assertEqual({p: p.read_bytes() for p in root.iterdir() if p.is_file()}, before)
                    self.assertEqual(self.during("search", lambda: None, root)[1]["status"], "ok")  # and the next run is not blocked

    def test_every_file_that_stays_is_named_with_the_first_error(self):
        """found in review: a file that cannot be removed was called removed and hid the first error, and a ValueError hid a changed file"""
        cannot = mock.patch.object(Path, "unlink", side_effect=PermissionError(13, "Permission denied"))
        for changed, first, message in ((False, OSError("disk full"), "disk full"), (True, ValueError("nan"), "ValueError: nan"), (False, ValueError("nan"), "nan")):
            with tempfile.TemporaryDirectory() as folder:
                target = tool.NewFiles(Path(folder))
                with self.assertRaises((OSError, ValueError)) as caught, cannot if not changed and isinstance(first, OSError) else contextlib.nullcontext(), target:
                    target.write_json("pareto.json", {})
                    target.write_json("cutflow.json", {})
                    if changed:
                        (target.folder / "pareto.json").write_text("of another one", encoding="utf-8")
                    raise first
                left = sorted(p.name for p in Path(folder).iterdir())
                self.assertEqual(left, ["pareto.json"] if changed else ["cutflow.json", "pareto.json"] if isinstance(first, OSError) else [])
                self.assertTrue(str(caught.exception).startswith(message), caught.exception)
                self.assertEqual([name for name in ("cutflow.json", "pareto.json") if f"{name}: " in str(caught.exception)], left)
                self.assertIs(caught.exception.__cause__ if left else caught.exception, first)

    def test_inputs_that_change_during_the_search(self):
        """The cutflow needs the samples again: another content, no content or no file ends the writing, not the report."""
        for name, content in (("signal.csv", "x\n0.5\n2.5\n"), ("signal.csv", "x\n"), ("signal.csv", None), ("problem.json", "{}"), ("problem.json", None)):
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                document = one_path_problem(values(1, -1.0), [], values(2, 1.0))
                document["prescale_columns"][0]["budget"]["rate_hz"] = 1e3
                document["samples"][1] = {**{k: v for k, v in document["samples"][1].items() if k != "events"}, "file": "signal.csv"}
                (root / "signal.csv").write_text("\n".join(["x", *map(str, values(3, 2.0))]) + "\n", encoding="utf-8")
                (root / "problem.json").write_text(json.dumps(document), encoding="utf-8")
                path = root / name
                code, report, errors = self.during("search", path.unlink if content is None else lambda path=path, content=content: path.write_text(content, encoding="utf-8"), root)
                self.assertEqual((code, report["status"], report["status_of_the_search"]), (2, "rejected", "ok"), (name, content))
                self.assertRegex(errors, name if name in errors else "signal_sample")
                self.assertRegex(errors, "changed during the search|No such file")
                self.assertIn("figure_of_merit", report["chosen"]["optimization"])
                self.assertEqual(list((root / "artifacts").iterdir()), [])

    def test_process_named_like_a_table(self):
        """Data and simulation of the process signal, next to processes signal_mc and signal_mc_."""
        document = one_path_problem(values(1, -1.0), values(3, 2.0), values(2, 1.0), objective={"figure_of_merit": "yield"})
        document["prescale_columns"][0]["budget"]["rate_hz"] = 1e3
        document["budget_scope"] = "each-condition-bin"
        document["condition_bins"].append({"id": "late", "prescale_column": "all", "wall_clock_s": 1.0})
        rate, signal, background = document["samples"]
        document["samples"] = [rate, {**rate, "id": "late_rate", "condition_bin": "late", "events": {"x": values(5, -1.0)}}, signal,
                               {**signal, "id": "data_signal", "condition_bin": "late", "origin": "data", "status": ["observed"], "events": {"x": values(4, 2.0)}},
                               *({**background, "id": n, "process": n, "condition_bin": ["all", "late"], "events": {"x": values(6 + i, 1.0)}} for i, n in enumerate(("signal_mc", "signal_mc_")))]
        document["processes"] = [{"id": n, "kind": "signal" if n == "signal" else "background", "rate_per_live_second": {"all": 1.0, "late": 1.0}} for n in ("signal", "signal_mc", "signal_mc_")]
        with tempfile.TemporaryDirectory() as folder:
            report, files = outputs(document, Path(folder))
            tables = {p.name for p in (Path(folder) / "artifacts").glob("*.csv")}
        self.assertEqual(report["status"], "ok", report.get("error"))
        names = {"signal_data", "signal_mc__", "signal_mc", "signal_mc_"}
        self.assertEqual(({s["name"] for s in files["cutflow.json"]["samples"]}, tables), (names, {f"cutflow_{n}.csv" for n in names}))

    def test_a_folder_that_cannot_be_written(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "problem.json").write_text(json.dumps(small_problem(count=60)), encoding="utf-8")
            (root / "artifacts").write_text("a file", encoding="utf-8")
            code, report, _ = self.during("search", lambda: None, root)
        self.assertEqual((code, report["status_of_the_search"]), (2, "ok"))

    def test_places_that_stay_unknown_after_cross_fitting(self):
        """The help and the draft name them, and the project check finds them."""
        places = ("optimism.uncertainty", "flatness.value", "figure_of_merit_uncertainty")
        with tempfile.TemporaryDirectory() as folder:
            report, files = outputs(small_problem(roles=("optimization",), cross_fitting={"folds": 2, "seed": 1, "minimum_effective_size": 1}), Path(folder))
            findings = str(project_findings(Path(folder)))
        self.assertEqual(report["status"], "ok")
        remark = next(r for r in files["trigger_design.json"]["unresolved_inputs"] if "needs evaluation samples" in r)
        for place in places:
            self.assertIn(place, remark)
            self.assertIn(place, tool.__doc__)
            self.assertIn(f"optimization.{place}", findings)
        self.assertIn("a design that must pass it needs evaluation samples", tool.__doc__)


class LabelsOfTheOutcome(unittest.TestCase):
    def test_files_and_report(self):
        cases = {"ok": small_problem(count=60), "failed": small_problem(count=60), "incomplete": live_problem(WithoutData.NONE, WithoutData.LOW)}
        for column in cases["failed"]["prescale_columns"]:
            column["budget"] = {"headroom": 0.0, "rate_hz": 1e6}
        for sample in cases["failed"]["samples"]:                         # ten times the rate on the evaluation events
            if sample["role"] == "evaluation" and sample["kind"] == "rate":
                sample["live_time_s"] = 1e-6
        expected = {"ok": ["synthetic"], "failed": ["failed", "synthetic"], "incomplete": ["synthetic", "unvalidated"]}
        for status, document in cases.items():
            with tempfile.TemporaryDirectory() as folder:
                report, files = outputs(document, Path(folder))
            self.assertEqual((report["status"], report["status_labels"], report["status_label"]), (status, expected[status], expected[status][0]))
            self.assertEqual(set(files), set(OutputFolder.NAMES))
            for name, labels in ((k, f["status"]) for k, f in files.items() if k != "cutflow.json"):          # that has one label for each sample
                self.assertEqual(labels, sorted(labels, key=tool.CAUTION.index), name)
                self.assertLessEqual(set(expected[status]), set(labels), name)

    def test_no_design(self):
        report = run(small_problem(count=60, dead_time={"model": "non-paralyzable", "tau_s": 0.01, "rate": "after-prescales", "minimum_live_fraction": 1.0}))
        self.assertEqual((report["status"], report["status_labels"]), ("failed", ["failed", "synthetic"]))


if __name__ == "__main__":
    unittest.main()
