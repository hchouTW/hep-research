"""trigger_selection_optimize.py against the rules of contracts/trigger_design.py: the plateau condition gives the verdict of rule TD5 for every cut, and
the draft of a design with status ok is never rejected."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from contracts import validate
from tests.skills.hep_detector.test_trigger_selection_optimize import model, one_path_problem, run, small_problem, threshold, tool
from tests.skills.hep_detector.test_trigger_selection_optimize_events import knapsack_problem

LOOSE = {"headroom": 0.0, "rate_hz": 1e6}


def answer(program, *arguments):
    """The JSON that a command prints, run in this process."""
    text = io.StringIO()
    with contextlib.redirect_stdout(text):
        program([str(a) for a in arguments])
    return json.loads(text.getvalue())


def report_and_errors(document, folder):
    """(report of the tool, errors of contracts/validate.py on the draft, or None without a draft)."""
    path = Path(folder) / "problem.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    report = answer(tool.main, "--input", path, "--out", Path(folder) / "out")
    draft = Path(folder) / "out" / "trigger_design.json"
    if not draft.exists():
        return report, None
    return report, [f for f in answer(validate.main, draft)["findings"] if f["severity"] == "error" or "not_listed" in f["code"]]


def one_design(cuts, **changes):
    """small_problem with loose budgets, these offline cuts and one design: the path `single` cuts on a at 1, `both` on a and b, `majority` on all."""
    document = small_problem(count=30, offline=cuts, objective={"figure_of_merit": "yield"}, search={"method": "user-candidates", "candidates": [{"edge": 1.0, "k": 2, "cut": 1.0}]}, **changes)
    for column in document["prescale_columns"]:
        column["budget"] = LOOSE
    return document


def random_cut(generator, name):
    """An offline cut with a random turn-on; about half of them keep rule TD5."""
    def pick(*values):
        return values[int(generator.integers(len(values)))]
    comparison = pick(">", ">=", "<", "<=")
    rising, ratio = comparison[0] == ">", generator.random() < 0.4
    points = [(-3.0, 0.0), (-0.5, 0.05), (0.0, 0.5), (0.5, 0.97), (1.0, pick(0.981, 0.99, 1.0)), (pick(3.0, 5.0, 9.0), 1.0), (12.0, pick(1.0, 1.0, 0.9))]
    points = [{"x": (x if rising else -x) + (1.0 if ratio else 0.0), "efficiency": e} for x, e in points]  # the online threshold is 1, or 2 for the ratio
    points = points[int(generator.integers(0, 2)) * pick(0, 1, 3):] if rising else points[::-1]
    low, high = (pick(0.5, 1.0, 1.5, 2.0), pick(4.0, 6.0, 20.0)) if rising else (pick(-6.0, -4.0), pick(-0.5, 0.0, 0.5, 1.0))
    edge = pick(low, low - 1e-13, low - 0.05, high, 1.0, 1.5, 2.0, 2.5, 3.0) if rising else pick(high, high + 0.05, low, 0.5, 0.0, -0.5, -1.0, -2.0)
    curves = [{"bin": f"part_{i}", "points": [{**p, "efficiency": p["efficiency"] * (1.0 - 0.1 * i)} if i == 1 else p for p in points[i // 2:]]} for i in range(pick(1, 1, 2, 3))]
    plateau = {"threshold": 2.0 if ratio else {"gene": "edge"}, "abscissa": "ratio" if ratio else "offset", "curves": curves, "analysis_range": [low, high], "trigger_variable": pick("a", "b", "c")}
    delta, applied = pick(None, 0.01, 0.004, 0.02, 0.6), generator.random() < 0.15
    plateau.update({**({"delta_plateau": delta} if delta else {}), **({"turn_on_applied": True} if applied else {}), **({"shape_uncertainty": 0.2} if applied or (delta or 0) > 0.01 else {}),
                    **({"delta_plateau_reason": "few events"} if (delta or 0) > 0.01 else {})})
    return {"id": name, "logic": threshold("offline", edge, comparison), "plateau": plateau}


def random_problem(generator):
    """A small problem of any kind that the tool accepts."""
    def pick(*values):
        return values[int(generator.integers(len(values)))]

    def chance(share):
        return generator.random() < share

    def logic(depth=0):
        op = pick("threshold", "threshold", "and", "or", "k-of-n", "coincidence-veto") if depth < 2 else "threshold"
        if op == "threshold":
            return threshold(pick("a", "b", "c"), pick(0.3, 1.0, {"gene": "edge"}, {"gene": "kind", "cases": {"x": 0.5, "y": 1.0}}), pick(">", ">=", ">", "<", "<="))
        node = {"op": op, "terms": [logic(depth + 1) for _ in range(pick(1, 2, 3))]}
        if op == "k-of-n":
            node["k"] = pick(*range(1, len(node["terms"]) + 1))
        return {**node, "veto": threshold(pick("a", "b"), 2.5)} if op == "coincidence-veto" else node
    crossed = chance(0.25)
    document = small_problem(int(generator.integers(1000)), 60, roles=("optimization",) if crossed else ("optimization", "evaluation"))
    names = [p["id"] for p in document["paths"]]
    for i, path in enumerate(document["paths"]):
        path.update(logic=logic() if chance(0.7) else path["logic"], role=pick("physics", "physics", "reference", "unbiased", "monitoring") if i else "physics", streams=pick(["main"], ["small"], ["main", "small"]))
    menu = pick("all", "subset", "cases", "fixed")
    document["search_space"] = [{"name": "edge", "type": "levels", "levels": [0.5, 1.0]}, {"name": "k", "type": "integer", "low": 2, "high": 3}, {"name": "kind", "type": "categorical", "options": ["x", "y"]},
                                {"name": "cut", "type": "levels", "levels": [0.5, 1.5, 2.5]}, *([{"name": "menu", "type": "subset", "options": names}] if menu == "subset" else [])]
    document["menu"] = {"all": names, "subset": {"gene": "menu"}, "cases": {"gene": "kind", "cases": {"x": names[:1], "y": names}}, "fixed": names[1:]}[menu]
    document["fixed_paths"] = names[:1] if menu == "fixed" else []
    for column in document["prescale_columns"]:
        column.update(prescales={n: pick(0, 1, 1, 1, 3) for n in names}, budget={"headroom": pick(0.0, 0.1), pick("rate_hz", "bandwidth_Bps"): float(generator.uniform(2e4, 1e5)), "rate_hz": float(generator.uniform(20.0, 80.0))})
    if chance(0.5):
        document["prescale_columns"][1]["budget"] = document["prescale_columns"][0]["budget"]
    if chance(0.2):
        del document["prescale_columns"][0]["budget"]
    document.update(budget_scope=pick("each-condition-bin", "time-average"), prescale_model=pick("independent-random", "coherent"))
    if chance(0.3):
        document["dead_time"] = {"model": "none"}
    else:
        document["dead_time"] = {"model": pick("non-paralyzable", "paralyzable"), "tau_s": pick(0.0, 0.005), "rate": pick("after-prescales", "before-prescales", "given"), **({"minimum_live_fraction": 0.5} if chance(0.4) else {})}
        if document["dead_time"]["rate"] == "given":
            for b in document["condition_bins"]:
                b["input_rate_hz"] = float(generator.uniform(1.0, 100.0))
    bins = pick("intervals", "intervals", "names", "gap")
    if bins != "intervals":
        document["condition_bins"][0]["interval"] = [-1.0, -0.5]
        for sample in document["samples"]:
            if isinstance(sample["condition_bin"], dict):
                sample["condition_bin"] = [b["id"] for b in document["condition_bins"]]
    if bins == "names":
        del document["condition_variable"]
        for b in document["condition_bins"]:
            del b["interval"]
    document["offline"] = []
    for i in range(pick(0, 1, 2, 3)):
        cut = random_cut(generator, f"cut_{i}")
        cut["logic"]["variable"] = pick("offline", "offline", "a", "b")
        used = {v for p in document["paths"] if p["role"] == "physics" for v in model.read_logic(p["logic"], model.Space(document["search_space"]), "logic")}
        cut["plateau"]["trigger_variable"] = pick(*sorted(used))
        if chance(0.3):
            cut["logic"]["value"] = {"gene": "cut"}
        document["offline"].append(cut if chance(0.7) else {"id": cut["id"], "logic": cut["logic"]})
    kind = pick("asimov-significance", "punzi", "yield", "efficiency-at-budget")
    document["objective"] = {"figure_of_merit": kind, **({"punzi_a": 3} if kind == "punzi" else {})}
    if chance(0.4):
        document["processes"].append({"id": "other", "kind": "signal", "rate_per_live_second": {"quiet": 0.01, "busy": 0.0, "peak": 0.02}})
        for sample in [s for s in document["samples"] if s["kind"] == "signal"]:
            document["samples"].append({**sample, "id": f"{sample['id']}_other", "process": "other", "events": {k: (np.array(v) + 0.01).tolist() for k, v in sample["events"].items()}})
        document["objective"].update(aggregation=pick("minimum", "weighted", "pareto"), weights={"signal": 1, "other": pick(0, 2)})
        if document["objective"]["aggregation"] == "pareto":
            document["selection_rule"] = {"rule": "smallest-use-within", "fraction": 0.9, "scalar": pick("minimum", "weighted")}
    source, origin = pick(("zero-bias", "data"), ("enhanced-bias-weighted", "data"), ("simulation", "simulation"), ("zero-bias", "synthetic"))
    for sample in document["samples"]:
        if sample["kind"] == "rate":
            sample.update(source_class=source, origin=origin)
        sample["status"] = ["synthetic"] if sample["origin"] == "synthetic" else pick(["preliminary"], ["observed"], ["validated-in-scope"], ["provisional", "unvalidated"], ["illustrative"] if chance(0.2) else ["observed"])
        sample["release_id"] = "release"
    if crossed:
        document["cross_fitting"] = {"folds": 2, "seed": 1, "minimum_effective_size": pick(1, 30)}
    return document


class PlateauRule(unittest.TestCase):
    CURVE = [(-3.0, 0.0), (-0.6, 0.023), (-0.3, 0.16), (0.0, 0.5), (0.3, 0.84), (0.6, 0.977), (0.9, 0.9987), (8.0, 1.0)]

    def verdicts(self, value, comparison=">=", ends=(3.0, 9.0), first=0, sign=1.0, **extra):
        points = sorted((sign * x, e) for x, e in self.CURVE[first:])
        cut = {"id": "cut", "logic": threshold("offline", value, comparison), "plateau": {"threshold": {"gene": "edge"}, "abscissa": "offset", "analysis_range": list(ends), "trigger_variable": "a", "curves": [
            {"bin": "all", "points": [{"x": x, "efficiency": e} for x, e in points]}], **extra}}
        row = run(one_design([cut], roles=("optimization",)))
        return row.get("nearest_design") or row["chosen"]["optimization"]

    def test_a_cut_outside_the_analysis_range_is_not_on_the_plateau(self):
        """The turn-on ends near 2. Before, only the part of the selected range inside the analysis range was tested."""
        for value, comparison, ends, sign, allowed in ((3.0, ">=", (3.0, 9.0), 1.0, True), (0.0, ">=", (3.0, 9.0), 1.0, False), (2.9, ">=", (3.0, 9.0), 1.0, False),
                                                       (-1.0, "<=", (-7.0, -1.0), -1.0, True), (1.5, "<", (-7.0, -1.0), -1.0, False), (3.0, ">", (3.0, 9.0), 1.0, True)):
            with self.subTest(value=value, comparison=comparison):
                self.assertEqual(self.verdicts(value, comparison, ends, sign=sign)["within_constraints"], allowed)

    def test_a_curve_covers_the_whole_analysis_range(self):
        self.assertFalse(self.verdicts(3.0, ends=(0.5, 9.0), first=3)["within_constraints"])
        self.assertTrue(self.verdicts(3.0, ends=(1.0, 9.0), first=3)["within_constraints"])

    def test_the_shape_uncertainty_counts_for_every_cut_on_the_turn_on(self):
        for value, factor in ((0.0, 0.8), (3.0, 1.0)):
            self.assertEqual(self.verdicts(value, turn_on_applied=True, shape_uncertainty=0.2).get("signal_factor_from_turn_on_shape", 1.0), factor)
        wide = {"delta_plateau": 0.1, "delta_plateau_reason": "few events", "shape_uncertainty": 0.2}
        for value, factor in ((1.6, 0.8), (3.0, 1.0)):
            self.assertEqual(self.verdicts(value, ends=(1.0, 9.0), **wide).get("signal_factor_from_turn_on_shape", 1.0), factor)
        with self.assertRaisesRegex(model.InputError, "delta_plateau above 0.01"):
            self.verdicts(3.0, delta_plateau=0.1)
        with self.assertRaisesRegex(model.InputError, "no physics path cuts on z"):
            self.verdicts(3.0, trigger_variable="z")

    def test_same_verdict_as_the_contract(self):
        """The draft of every design is written, also of those that the tool rejects, and rule TD5 judges it."""
        counts = {True: 0, False: 0}
        with tempfile.TemporaryDirectory() as folder:
            for seed in range(300):
                generator = np.random.default_rng([31, seed])
                document = one_design([random_cut(generator, f"cut_{i}") for i in range(1 + seed % 2)])
                document["menu"] = ["single", "both", "majority"] if seed % 5 else ["single"]     # without b and c
                problem = model.Problem(document, ".")
                allowed = problem.plateau_state(design := document["search"]["candidates"][0], problem.bind(design))[0] == 0
                with mock.patch.object(model.Problem, "plateau_state", lambda *_: (0.0, 1.0)):
                    report, errors = report_and_errors(document, folder)
                self.assertIsNotNone(errors, report)
                self.assertEqual(allowed, not [e for e in errors if ".td5_" in e["code"]], (seed, errors, document["offline"]))
                counts[allowed] += 1
        self.assertGreater(min(counts.values()), 80, counts)


class Drafts(unittest.TestCase):
    def test_no_draft_with_status_ok_is_rejected(self):
        """Problems of all kinds. A draft may be rejected only if the report says that something is open or fails."""
        seen = {}
        with tempfile.TemporaryDirectory() as folder:
            for seed in range(120):
                report, errors = report_and_errors(random_problem(np.random.default_rng([32, seed])), folder)
                self.assertIn(report["status"], ("ok", "failed", "incomplete"), (seed, report.get("error")))
                if report["status"] == "ok":
                    self.assertFalse(errors, seed)
                elif errors:
                    self.assertTrue(report.get("open_points") or report.get("reason"), seed)
                key = report["status"], errors is not None
                seen[key] = seen.get(key, 0) + 1
        self.assertGreater(seen["ok", True], 30, seen)

    def check(self, document, status, *words):
        """The status, words of the warnings and open points, and no error in the draft unless something is open."""
        with tempfile.TemporaryDirectory() as folder:
            report, errors = report_and_errors(document, folder)
        self.assertEqual(report["status"], status, report)
        for text in words:
            self.assertIn(text, " ".join([*report["warnings"], *report.get("open_points", []), report.get("reason", "")]))
        return errors

    def test_whole_numbers_from_a_gene(self):
        """A prescale and a k chosen by a gene of either type are integers in the draft, as the contract needs."""
        for gene in ({"type": "levels", "levels": [2, 3]}, {"type": "integer", "low": 2, "high": 3}):
            for place in ("prescale", "k"):
                document = small_problem(count=60)
                document["search_space"][1] = {"name": "k", **gene}
                for column in document["prescale_columns"]:
                    column["budget"] = LOOSE
                    if place == "prescale":
                        column["prescales"]["single"] = {"gene": "k"}
                if place == "prescale":
                    document["paths"][2]["logic"]["k"] = 2
                with tempfile.TemporaryDirectory() as folder:
                    report, errors = report_and_errors(document, folder)
                    draft = json.loads((Path(folder) / "out" / "trigger_design.json").read_text(encoding="utf-8"))["extension"]
                self.assertEqual((report["status"], errors), ("ok", []), (gene["type"], place))
                written = [c["prescales"]["single"] for c in draft["prescale_columns"]] if place == "prescale" else [p["logic"]["k"] for p in draft["paths"] if p["id"] == "majority"]
                self.assertTrue(written and all(type(v) is int for v in written), written)

    def test_what_the_contract_needs_is_in_the_report(self):
        plateau = {"id": "cut", "logic": threshold("a", 3.0, ">="), "plateau": {"threshold": 1.0, "abscissa": "offset", "analysis_range": [2.0, 9.0], "trigger_variable": "b",
                                                                                "curves": [{"bin": "all", "points": [{"x": 0.0, "efficiency": 0.5}, {"x": 0.9, "efficiency": 0.999}, {"x": 9.0, "efficiency": 1.0}]}]}}
        self.assertTrue(self.check(one_design([plateau]), "incomplete", "path single cuts on a, as the offline cut cut does"))
        document = one_design([])
        document["paths"][2]["role"] = "reference"
        for column in document["prescale_columns"]:
            column["prescales"]["majority"] = 0
        self.assertTrue(self.check(document, "incomplete", "reference is switched off in every prescale column"))
        document = one_design([])
        document["condition_bins"][0]["interval"] = [-1.0, -0.5]
        for sample in document["samples"]:
            if isinstance(sample["condition_bin"], dict):
                sample["condition_bin"] = list(("quiet", "busy", "peak"))
        self.assertEqual(self.check(document, "ok", "no condition bin between quiet and busy"), [])
        document = one_design([])
        document["paths"][0]["logic"]["value"] = 50.0      # fires for no event
        self.assertEqual(self.check(document, "ok"), [])
        document = one_design([])
        for sample in document["samples"]:
            sample.update(origin="data", status=["validated-in-scope"])
        self.assertEqual(self.check(document, "ok", "unvalidated in place of validated-in-scope"), [])
        for sample in document["samples"]:
            sample["status"] = ["illustrative"]
        self.assertIsNone(self.check(document, "ok", "needs evidence for every number"))

    def test_texts_that_the_contract_refuses(self):
        for change in ({"registration": {"ref": "record.json", "sha256": "0"}}, {"condition_variable": {"name": "intensity", "unit": ""}}):
            with self.assertRaises(model.InputError):
                run(one_design([], **change))
        document = one_design([])
        document["samples"][0]["release_id"] = 5
        with self.assertRaisesRegex(model.InputError, "release_id"):
            run(document)

    def test_a_design_without_a_path_is_no_result(self):
        document = one_design([])
        document.update(menu={"gene": "menu"}, search={"method": "grid"}, objective={"figure_of_merit": "yield"})
        document["search_space"].append({"name": "menu", "type": "subset", "options": ["single", "both", "majority"]})
        for column in document["prescale_columns"]:
            column["budget"] = {"headroom": 0.0, "rate_hz": 1e-6}
        self.assertIsNone(self.check(document, "failed", "has no path"))


class SmallFaults(unittest.TestCase):
    def test_generated_weight_below_the_file(self):
        document = one_design([])
        signal = next(s for s in document["samples"] if s["kind"] == "signal")
        total = sum(signal["events"]["weight"])
        for given, refused in ((total * 0.5, True), (total, False), (total * 2.0, False)):
            signal["generated_weight"] = given
            if refused:
                with self.assertRaisesRegex(model.Refusal, "below the sum of the weights in the file"):
                    run(document)
            else:
                run(document)
        signal["events"]["weight"][0] = -0.5               # with negative weights the sum before the skim can be smaller
        signal["generated_weight"] = total * 0.9
        run(document)

    def test_bin_edges_do_not_depend_on_the_storage(self):
        """Half of the values are float32(0.7), which is below 0.7; float32 comparisons put them above the edge."""
        document = one_path_problem([1.0], [1.0], [1.0])
        document["condition_variable"] = {"name": "x", "unit": "none"}
        document["condition_bins"] = [{"id": "all", "prescale_column": "all", "wall_clock_s": 1.0, "interval": [0.0, 0.7]}, {"id": "next", "prescale_column": "all", "wall_clock_s": 1.0, "interval": [0.7, 1.4]}]
        document["budget_scope"] = "each-condition-bin"
        for entry in document["processes"]:
            entry["rate_per_live_second"] = {"all": 1.0, "next": 1.0}
        problem = model.Problem(document, ".")
        sample = {**document["samples"][0], "condition_bin": {"column": "x"}, "live_time_s": {"all": 1.0, "next": 1.0}}
        value = float(np.float32(0.7))
        for kind in (np.float32, np.float64):
            with tempfile.TemporaryDirectory() as folder:
                np.savez(Path(folder) / "events.npz", x=np.array([value, value, 0.8], kind))
                parts = model.read_sample({**{k: v for k, v in sample.items() if k != "events"}, "file": "events.npz"}, 0, problem, folder, cull=False).parts
            self.assertEqual([parts[b].weight.size for b in ("all", "next")], [2, 1])

    def test_knapsack_ignores_background_weights(self):
        document = knapsack_problem(1, paths=5, columns=1)
        source = next(s for s in document["samples"] if s["kind"] == "signal")
        document["processes"].append({**document["processes"][0], "id": "background", "kind": "background"})
        weight = [1.0] * len(source["events"]["weight"])
        weight[0] = -0.5
        document["samples"].append({**copy.deepcopy(source), "id": "background", "kind": "background", "process": "background", "events": {**source["events"], "weight": weight}})
        self.assertEqual(run(document)["status"], "ok")
        source["events"]["weight"] = weight
        with self.assertRaisesRegex(model.Refusal, "negative signal weights"):
            run(document)

    def test_knapsack_with_room_for_every_path_is_exact(self):
        """Paths that share their events: the sum of their single values is far above the value of the whole menu."""
        document = knapsack_problem(1, paths=5, columns=1)
        for path in document["paths"]:
            path["logic"] = threshold("latent", -100.0)
        document["prescale_columns"][0]["budget"] = LOOSE
        bound = run(document)["search"]["knapsack"]
        self.assertTrue(bound["exact"])
        self.assertFalse(bound["paths_add"])

    def test_weights_that_are_all_zero(self):
        document = one_design([])
        document["processes"][1]["kind"] = "signal"
        for sample in document["samples"]:
            sample["kind"] = "signal" if sample["kind"] == "background" else sample["kind"]
        document["objective"] = {"figure_of_merit": "yield", "aggregation": "weighted", "weights": {"signal": 0, "background": 0}}
        with self.assertRaisesRegex(model.InputError, "at least one weight must be above 0"):
            run(document)

    def test_a_design_at_its_budget(self):
        """Three events with prescale 5 in 0.1 s are 6 Hz, computed as 6.000000000000001 Hz: not feasible, with a warning that says why."""
        document = one_path_problem([1.0] * 3, [1.0] * 20, [1.0] * 20)
        document["search_space"][0] = {"name": "edge", "type": "levels", "levels": [0.0]}
        document["samples"][0]["live_time_s"] = 0.1
        document["search"] = {"method": "grid"}
        document["prescale_columns"][0].update(prescales={"only": 5}, budget={"headroom": 0.0, "rate_hz": 6.0})
        report = run(document)
        self.assertEqual(report["status"], "failed")
        self.assertTrue(any("which can be rounding" in w for w in report["warnings"]))
        document["prescale_columns"][0]["budget"]["rate_hz"] = 6.0 * (1.0 + 1e-9)
        self.assertEqual(run(document)["status"], "ok")


if __name__ == "__main__":
    unittest.main()
