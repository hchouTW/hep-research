"""trigger_selection_optimize.py: values against an event loop, figures of merit against hep-statistics, budgets, methods, refusals, labels, edge
cases, and planted faults of the mutation list. All events are SYNTHETIC."""
import contextlib
import copy
import dataclasses
import hashlib
import importlib.util
import json
import math
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-detector" / "scripts"
SCRIPT = SCRIPTS / "trigger_selection_optimize.py"
EXAMPLE = PLUGIN / "skills" / "hep-detector" / "assets" / "trigger-selection.example.json"


def load_tool():
    spec = importlib.util.spec_from_file_location("trigger_selection_optimize_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tool = load_tool()
model = sys.modules["trigger_selection_lib.model"]
BIN_EDGES = {"quiet": [0.0, 1.0], "busy": [1.0, 2.0], "peak": [2.0, 3.0]}


def threshold(variable, value, comparison=">"):
    return {"op": "threshold", "variable": variable, "comparison": comparison, "value": value}


def resampled(source, copies, generator):
    """An event set for a bootstrap; copies: how often each event of the role is drawn."""
    weight, (rest, mean) = source.weight * copies[source.ids], source.left_out()
    return dataclasses.replace(source, weight=weight, weighted_sizes={}, generated=float(weight.sum()) + mean * generator.poisson(rest / mean) if source.skimmed else source.generated)


def draw(generator, count, shift, intensity=(0.0, 3.0)):
    latent = generator.standard_normal(count)
    columns = {name: shift + 0.6 * latent + 0.8 * generator.standard_normal(count) for name in ("a", "b", "c")}
    columns.update(offline=shift + 0.6 * latent + 0.5 * generator.standard_normal(count), size=generator.uniform(100.0, 300.0, count),
                   weight=generator.uniform(0.5, 1.5, count), intensity=generator.uniform(*intensity, count))
    return {name: values.tolist() for name, values in columns.items()}


def small_problem(seed=1, count=300, roles=("optimization", "evaluation"), **changes):
    """Two paths that share a threshold and overlap, a majority path with a chosen k, three condition bins of which two share a prescale column."""
    generator = np.random.default_rng(seed)
    samples = []
    for role in roles:
        common = {"role": role, "origin": "synthetic", "status": ["synthetic"], "weight_column": "weight"}
        for name, (low, high) in BIN_EDGES.items():
            samples.append({**common, "id": f"{role}_rate_{name}", "kind": "rate", "condition_bin": name, "source_class": "zero-bias", "live_time_s": 2.5,
                            "events": draw(generator, count, 0.2 + 0.2 * low, (low, high))})
        samples.append({**common, "id": f"{role}_signal", "kind": "signal", "process": "signal", "condition_bin": list(BIN_EDGES), "events": draw(generator, count, 1.5)})
        samples.append({**common, "id": f"{role}_background", "kind": "background", "process": "background", "condition_bin": {"column": "intensity"}, "events": draw(generator, count, 0.7)})
    document = {
        "problem_id": "small", "note": "SYNTHETIC", "condition_variable": {"name": "intensity", "unit": "arbitrary"},
        "condition_bins": [{"id": name, "prescale_column": "low" if name != "peak" else "high", "wall_clock_s": 1.0e3 * (i + 1), "interval": edges} for i, (name, edges) in enumerate(BIN_EDGES.items())],
        "prescale_columns": [{"id": "low", "prescales": {"single": 1, "both": 1, "majority": 2}, "budget": {"headroom": 0.1, "rate_hz": 60.0, "bandwidth_Bps": 14000.0}},
                             {"id": "high", "prescales": {"single": 3, "both": 1, "majority": 4}, "budget": {"headroom": 0.2, "rate_hz": 60.0}}],
        "prescale_model": "independent-random", "budget_scope": "each-condition-bin", "dead_time": {"model": "non-paralyzable", "tau_s": 0.01, "rate": "after-prescales"},
        "streams": {"main": {"column": "size"}, "small": {"bytes": 20}},
        "paths": [{"id": "single", "logic": threshold("a", {"gene": "edge"}), "streams": ["main"]},
                  {"id": "both", "logic": {"op": "and", "terms": [threshold("a", 0.5), threshold("b", {"gene": "edge"})]}, "streams": ["main", "small"]},
                  {"id": "majority", "logic": {"op": "k-of-n", "k": {"gene": "k"}, "terms": [threshold(v, 0.8) for v in "abc"]}, "streams": ["small"]}],
        "menu": ["single", "both", "majority"], "offline": [{"id": "offline_cut", "logic": threshold("offline", {"gene": "cut"}, ">=")}],
        "search_space": [{"name": "edge", "type": "levels", "levels": [0.5, 1.0, 1.5, 2.0]}, {"name": "k", "type": "integer", "low": 2, "high": 3}, {"name": "cut", "type": "levels", "levels": [0.5, 1.0, 1.5]}],
        "processes": [{"id": "signal", "kind": "signal", "rate_per_live_second": {"quiet": 0.01, "busy": 0.005, "peak": 0.02}},
                      {"id": "background", "kind": "background", "rate_per_live_second": {"quiet": 0.02, "busy": 0.03, "peak": 0.04}}],
        "samples": samples, "objective": {"figure_of_merit": "asimov-significance"}, "selection_rule": {"rule": "best-figure-of-merit"}, "search": {"method": "grid"}}
    return {**document, **changes}


def fires(node, event, design):
    """Reference decision of one event."""
    def number(value):
        return design[value["gene"]] if isinstance(value, dict) else value
    if node["op"] == "threshold":
        value, edge = event[node["variable"]], number(node["value"])
        return {">": value > edge, ">=": value >= edge, "<": value < edge, "<=": value <= edge}[node["comparison"]]
    hits = [fires(t, event, design) for t in node["terms"]]
    return {"and": all(hits), "or": any(hits), "k-of-n": "k" in node and sum(hits) >= number(node["k"]), "coincidence-veto": "veto" in node and all(hits) and not fires(node["veto"], event, design)}[node["op"]]


def by_hand(document, design, role="optimization"):
    """Rates, yields and use of a design of small_problem, event by event."""
    paths, columns = document["paths"], {c["id"]: c for c in document["prescale_columns"]}

    def keep(event, prescales, stream=None, counted=None):
        shares = [1.0 / prescales[p["id"]] for p in paths if (counted is None or p["id"] in counted) and prescales[p["id"]] and (stream is None or stream in p["streams"]) and fires(p["logic"], event, design)]
        return (max(shares, default=0.0) if document["prescale_model"] == "coherent" else 1.0 - math.prod(1.0 - s for s in shares))
    def size(event, stream):
        return stream["bytes"] if "bytes" in stream else event[stream["column"]] * stream.get("factor", 1.0) + stream.get("offset_bytes", 0.0)

    def inside(sample, b):
        """The events of a sample in a condition bin, and its value of a quantity that can depend on the bin."""
        by_column = isinstance(sample["condition_bin"], dict)
        return [e for e in rows[sample["id"]] if not by_column or b["interval"][0] <= e["intensity"] < b["interval"][1]], lambda key: sample[key][b["id"]] if by_column else sample[key]
    physics = [p["id"] for p in paths if p.get("role", "physics") == "physics"]
    samples = [s for s in document["samples"] if s["role"] == role]
    rows = {s["id"]: [dict(zip(s["events"], row, strict=True)) for row in zip(*s["events"].values(), strict=True)] for s in samples}
    result, tau = {"rate": {}, "bandwidth": {}, "live": {}, "yields": {}}, document["dead_time"]["tau_s"]
    for b in document["condition_bins"]:
        sample = next(s for s in samples if s["kind"] == "rate" and (s["condition_bin"] == b["id"] or isinstance(s["condition_bin"], dict)))
        prescales = columns[b["prescale_column"]]["prescales"]
        events, of_bin = inside(sample, b)
        result["rate"][b["id"]] = sum(e["weight"] * keep(e, prescales) for e in events) / of_bin("live_time_s")
        result["bandwidth"][b["id"]] = sum(e["weight"] * size(e, stream) * keep(e, prescales, name) for e in events for name, stream in document["streams"].items()) / of_bin("live_time_s")
        result["live"][b["id"]] = 1.0 / (1.0 + tau * result["rate"][b["id"]])
    for physics_process in document["processes"]:
        sample, total = next(s for s in samples if s.get("process") == physics_process["id"]), 0.0
        for b in document["condition_bins"]:
            events, of_bin = inside(sample, b)
            passed = sum(e["weight"] * keep(e, columns[b["prescale_column"]]["prescales"], counted=physics_process.get("paths", physics)) * fires(document["offline"][0]["logic"], e, design) for e in events)
            total += passed / (of_bin("generated_weight") if "generated_weight" in sample else sum(e["weight"] for e in events)) * result["live"][b["id"]] * physics_process["rate_per_live_second"][b["id"]] * b["wall_clock_s"]
        result["yields"][physics_process["id"]] = total
    s, n = result["yields"]["signal"], result["yields"]["background"]
    result["figure"] = math.sqrt(2.0 * ((s + n) * math.log1p(s / n) - s))
    return result


def disagreement(document, block, role):
    """Largest relative difference between a reported design and the event loop."""
    expected = by_hand(document, block["design"], role)
    bins = {b["id"]: b for c in block["columns"] for b in c["condition_bins"]}
    pairs = [(bins[b][key], expected[name][b]) for name, key in (("rate", "rate_hz"), ("bandwidth", "bandwidth_Bps"), ("live", "live_fraction")) for b in bins]
    pairs += [(block["yields"][p], v) for p, v in expected["yields"].items()] + [(block["figure_of_merit"], expected["figure"])]
    return max(abs(a / b - 1.0) for a, b in pairs)


def run(document, base="."):
    return tool.optimize(document, base)[0]


def worst_disagreement(document):
    report = run(document)
    blocks = [(b, "optimization") for b in report["front"]] + [(report["chosen"][role], role) for role in ("optimization", "evaluation")]
    return max(disagreement(document, *pair) for pair in blocks)


def command(document, *options, folder=None):
    with tempfile.TemporaryDirectory() as made:
        path = Path(folder or made) / "problem.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        done = subprocess.run([sys.executable, str(SCRIPT), "--input", str(path), *options], capture_output=True, text=True, timeout=300, check=False)
    return done.returncode, json.loads(done.stdout)


def one_path_problem(rate_values, signal_values, background_values, **changes):
    """One path x > gene, no offline cut, one bin; for the edge cases."""
    def sample(kind, values, **extra):
        return {"id": f"{kind}_sample", "role": "optimization", "kind": kind, "condition_bin": "all", "origin": "synthetic", "status": ["synthetic"], "weight_column": None, "events": {"x": values}, **extra}
    document = {"problem_id": "one_path", "condition_bins": [{"id": "all", "prescale_column": "all", "wall_clock_s": 100.0}], "prescale_columns": [{"id": "all", "prescales": {"only": 1}, "budget": {"headroom": 0.0, "rate_hz": 10.0}}],
                "prescale_model": "coherent", "dead_time": {"model": "none"}, "streams": {"main": {"bytes": 10}}, "paths": [{"id": "only", "logic": threshold("x", {"gene": "edge"}), "streams": ["main"]}],
                "menu": ["only"], "offline": [], "search_space": [{"name": "edge", "type": "levels", "levels": [0.0, 1.0, 2.0]}],
                "processes": [{"id": k, "kind": k, "rate_per_live_second": {"all": 1.0}} for k in ("signal", "background")],
                "samples": [sample("rate", rate_values, source_class="zero-bias", live_time_s=1.0), sample("signal", signal_values, process="signal"), sample("background", background_values, process="background")],
                "objective": {"figure_of_merit": "asimov-significance"}, "selection_rule": {"rule": "best-figure-of-merit"}, "search": {"method": "grid"}}
    return {**document, **changes}


def varied_problem():
    """small_problem with the inputs that it leaves out: skims, sizes with a factor and an offset, a path that is not physics, live times per bin."""
    document = small_problem(streams={"main": {"column": "size", "factor": 1.5, "offset_bytes": 40}, "small": {"bytes": 20}})
    document["paths"][1]["role"] = "monitoring"
    samples = []
    for role in ("optimization", "evaluation"):
        rates = [s for s in document["samples"] if s["role"] == role and s["kind"] == "rate"]
        samples.append({**rates[0], "id": f"{role}_rate", "condition_bin": {"column": "intensity"}, "live_time_s": {"quiet": 2.0, "busy": 2.5, "peak": 4.0},
                        "events": {name: sum((s["events"][name] for s in rates), []) for name in rates[0]["events"]}})
    for sample in (s for s in document["samples"] if s["kind"] != "rate"):
        samples.append({**sample, "generated_weight": 900.0 if sample["kind"] == "signal" else {"quiet": 150.0, "busy": 200.0, "peak": 350.0}})
    return {**document, "samples": samples}


class Values(unittest.TestCase):
    def test_equal_to_an_event_loop(self):
        for prescales in ("independent-random", "coherent"):
            self.assertLess(worst_disagreement(small_problem(prescale_model=prescales)), 1e-12)

    def test_inputs_that_change_the_values(self):
        self.assertLess(worst_disagreement(varied_problem()), 1e-12)
        document = varied_problem()
        for change in (lambda d: [s.pop("generated_weight") for s in d["samples"] if s["kind"] == "signal"], lambda d: d["streams"]["main"].pop("offset_bytes"), lambda d: d["streams"]["main"].pop("factor"),
                       lambda d: d["paths"][1].pop("role"), lambda d: [s["live_time_s"].update(peak=2.0) for s in d["samples"] if s["kind"] == "rate"]):
            other = copy.deepcopy(document)
            change(other)                               # the comparison sees each of them
            block = run(document)["chosen"]["evaluation"]
            self.assertGreater(disagreement(other, block, "evaluation"), 1e-3)

    def test_largest_relative_change(self):
        """The largest change of the figure one step away, here a loss."""
        document = varied_problem()
        document["search_space"][0]["levels"] = [0.5, 1.0, 3.0]
        for column in document["prescale_columns"]:
            column["budget"] = {"headroom": 0.0, "rate_hz": 1e6}
        document["search"] = {"method": "user-candidates", "candidates": [{"edge": 1.0, "k": 2, "cut": 1.0}]}
        report = run(document)
        center = by_hand(document, {"edge": 1.0, "k": 2, "cut": 1.0}, "evaluation")["figure"]
        steps = [{"edge": 0.5}, {"edge": 3.0}, {"k": 3}, {"cut": 0.5}, {"cut": 1.5}]
        changes = [by_hand(document, {"edge": 1.0, "k": 2, "cut": 1.0, **step}, "evaluation")["figure"] / center - 1.0 for step in steps]
        self.assertGreater(-min(changes), 1.5 * max(changes))
        self.assertAlmostEqual(report["flatness"]["largest_relative_change"], -min(changes), delta=1e-12)

    def test_live_fraction_needs_each_bin(self):
        report = run(small_problem())
        bins = [b for c in report["chosen"]["optimization"]["columns"] for b in c["condition_bins"]]
        self.assertEqual(len({b["live_fraction"] for b in bins}), 3)
        for b in bins:
            self.assertAlmostEqual(b["live_fraction"], 1.0 / (1.0 + 0.01 * b["input_rate_hz"]), delta=1e-15)

    def test_other_dead_time_models(self):
        document = small_problem(dead_time={"model": "paralyzable", "tau_s": 0.01, "rate": "before-prescales"})
        report = run(document)
        raw = copy.deepcopy(document)
        for column in raw["prescale_columns"]:
            column["prescales"] = dict.fromkeys(column["prescales"], 1)
        raw["dead_time"]["model"] = "non-paralyzable"
        unscaled = by_hand(raw, report["chosen"]["design"])["rate"]
        for b in (b for c in report["chosen"]["optimization"]["columns"] for b in c["condition_bins"]):
            self.assertAlmostEqual(b["input_rate_hz"], unscaled[b["id"]], delta=1e-9)
            self.assertAlmostEqual(b["live_fraction"], math.exp(-0.01 * unscaled[b["id"]]), delta=1e-12)
        given = small_problem(dead_time={"model": "non-paralyzable", "tau_s": 0.01, "rate": "given", "minimum_live_fraction": 0.5})
        for b, rate in zip(given["condition_bins"], (10.0, 50.0, 200.0), strict=True):
            b["input_rate_hz"] = rate
        self.assertEqual(run(given)["status"], "failed")     # 1/(1 + 2) < 0.5 in the last bin
        given["condition_bins"][2]["input_rate_hz"] = 90.0
        self.assertEqual([b["live_fraction"] for c in run(given)["chosen"]["optimization"]["columns"] for b in c["condition_bins"]], [1 / 1.1, 1 / 1.5, 1 / 1.9])

    def test_float32_values_decide_as_in_double_precision(self):
        values = np.random.default_rng(3).integers(0, 40, 4000).astype(np.float32) / np.float32(10)
        generator = random.Random(4)
        for edge in [float(v) for v in values[:50]] + [round(generator.uniform(0, 4), 1) for _ in range(50)] + [1e300, -1e300]:
            for comparison, function in model.COMPARISONS.items():
                np.testing.assert_array_equal(model.compare(values, comparison, edge), function(values.astype(float), edge))

    def test_veto_and_dropped_events(self):
        """Events that no design can accept are dropped before the search; a veto turns the direction of the bound round."""
        document = small_problem()
        document["paths"][0]["logic"] = {"op": "coincidence-veto", "terms": [threshold("a", {"gene": "edge"})], "veto": threshold("b", {"gene": "edge"})}
        self.assertLess(worst_disagreement(document), 1e-12)
        problem = model.Problem(document, ".")
        dropped, all_kept = (model.read_sample(document["samples"][3], 3, problem, ".", cull=cull) for cull in (True, False))
        self.assertLess(dropped.parts["quiet"].reached, all_kept.parts["quiet"].reached)

    def test_time_average_scope(self):
        report = run(small_problem(budget_scope="time-average"))
        column = report["chosen"]["optimization"]["columns"][0]
        quiet, busy = (b["rate_hz"] for b in column["condition_bins"])
        self.assertAlmostEqual(column["rate_hz"], (1000 * quiet + 2000 * busy) / 3000, delta=1e-12)

    def test_prescale_zero_is_off_and_prescales_can_be_searched(self):
        document = small_problem()
        document["search_space"] = [{"name": "divide", "type": "integer", "low": 0, "high": 3}]
        document["prescale_columns"][0]["prescales"]["single"] = {"gene": "divide"}
        document.update(menu=["single"], paths=[{**document["paths"][0], "logic": threshold("a", 1.0)}], offline=[], search={"method": "user-candidates", "candidates": [{"divide": d} for d in range(4)]})
        for column in document["prescale_columns"]:
            column["prescales"] = {"single": column["prescales"]["single"]}
        rates = [c["optimization"]["columns"][0]["rate_hz"] for c in run(document)["candidates"]]
        self.assertEqual(rates[0], 0.0)
        for divide in (1, 2, 3):
            self.assertAlmostEqual(rates[divide] * divide, rates[1], delta=1e-12)


class PlantedFaults(unittest.TestCase):
    """Faults of the mutation list: with the fault the comparison above, or the report, must be wrong."""

    def caught(self, target, name, fault, document=None, wanted=1e-3):
        with mock.patch.object(target, name, fault):
            self.assertGreater(worst_disagreement(document or small_problem()), wanted)

    def test_dropped_live_fraction(self):
        self.caught(model, "live_fraction", lambda dead_time, rate: 1.0)

    def test_live_fraction_at_the_mean_input_rate(self):
        original, seen = model.evaluate, {}

        def at_mean_rate(problem, events, design):
            first = original(problem, events, design)
            clock = {b: e["wall_clock_s"] for b, e in problem.bins.items()}
            seen["rate"] = sum(t * first["bins"][b]["input_rate_hz"] for b, t in clock.items()) / sum(clock.values())
            with mock.patch.object(model, "live_fraction", lambda dead_time, rate: 1.0 / (1.0 + dead_time["tau_s"] * seen["rate"])):
                return original(problem, events, design)
        self.caught(tool, "evaluate", at_mean_rate, wanted=1e-2)

    def test_live_time_exposure_counts_the_live_fraction_twice(self):
        right = model.live_fraction
        self.caught(model, "live_fraction", lambda dead_time, rate: right(dead_time, rate) ** 2)
        document = small_problem()
        document["condition_bins"][0]["live_time_s"] = document["condition_bins"][0].pop("wall_clock_s")
        with self.assertRaisesRegex(model.InputError, "wall_clock_s"):
            run(document)

    def test_sum_of_path_rates_instead_of_the_or(self):
        def added(masks, shares, prescale_model):
            return sum(m * s for m, s in zip(masks, shares, strict=True)) if masks else None
        self.caught(model, "kept_probability", added)

    def test_product_of_path_efficiencies(self):
        """Each path as an independent accept with its mean efficiency, instead of the bit masks."""
        def factorized(masks, shares, prescale_model):
            lost = math.prod(1.0 - m.mean() * s for m, s in zip(masks, shares, strict=True))
            return np.full(masks[0].size, 1.0 - lost)
        self.caught(model, "kept_probability", factorized)

    def test_prescale_models_differ(self):
        right = model.kept_probability
        self.caught(model, "kept_probability", lambda masks, shares, prescale_model: right(masks, shares, "coherent"), wanted=1e-4)

    def test_missing_optimization_label(self):
        """The label test fails when the label is lost, or when it is on an evaluation value."""
        self.assertTrue(labels_are_right(run(small_problem())))
        right = tool.describe

        def without(problem, result, role):
            return {k: v for k, v in right(problem, result, role).items() if k != "optimization_label"}

        def everywhere(problem, result, role):
            return {**right(problem, result, role), "optimization_label": "optimization-biased"}
        for fault in (without, everywhere):
            with mock.patch.object(tool, "describe", fault):
                self.assertFalse(labels_are_right(run(small_problem())))

    def test_same_sample_in_both_roles(self):
        """Without the check the same events give an optimism of exactly 0; with it they are refused."""
        document = small_problem(roles=("optimization",))
        document["samples"] += [{**s, "id": f"again_{s['id']}", "role": "evaluation"} for s in document["samples"]]
        with self.assertRaisesRegex(model.Refusal, "share events"):
            run(document)
        with mock.patch.object(tool, "identify_events", lambda samples: []):
            self.assertEqual(run(document)["optimism"]["value"], 0.0)


def labels_are_right(report):
    text, biased = json.dumps(report), [*report["front"], report["chosen"]["optimization"]]
    return (all(b.get("optimization_label") == "optimization-biased" for b in biased) and text.count("optimization_label") == len(biased)
            and "optimization_label" not in json.dumps([report["chosen"].get("evaluation"), report.get("flatness"), report.get("cross_fitting")]))


class SharedEvents(unittest.TestCase):
    def test_partial_overlap_and_changed_digits(self):
        document = small_problem()
        optimization, evaluation = document["samples"][3]["events"], document["samples"][8]["events"]
        original = copy.deepcopy(evaluation)
        for text in (lambda v: float(np.float32(v)), lambda v: float(f"{v:.6g}"), lambda v: round(v, 4)):
            for name in optimization:                       # 60 of 300 events copied with fewer digits; then the whole file has them
                evaluation[name][:] = [text(v) for v in [*optimization[name][10:70], *original[name][60:]]]
            with self.assertRaisesRegex(model.Refusal, r"share events \(\d\d pairs"):
                run(document)
        for name in optimization:                           # a few copies are no proof without a key, but there is a warning
            evaluation[name][:] = [*optimization[name][10:13], *original[name][3:]]
        self.assertTrue(any("3 pairs of values in a, b, c, offline" in w for w in run(document)["warnings"]))

    def test_copied_events_with_another_weight(self):
        document = small_problem()
        document["samples"][8]["events"] = {**document["samples"][3]["events"], "weight": [2.0 * w for w in document["samples"][3]["events"]["weight"]]}
        with self.assertRaisesRegex(model.Refusal, "share events"):
            run(document)

    def coarse(self, seed):
        generator = np.random.default_rng(seed)
        return [{"x": generator.integers(0, 6, 2000).tolist()} for _ in range(2)]

    def with_two_roles(self, first, second, **changes):
        document = one_path_problem(first["x"], first["x"], first["x"], **changes)
        document["samples"] = [{**s, "events": first} for s in document["samples"]] + [{**s, "id": f"evaluation_{s['id']}", "role": "evaluation", "events": second} for s in document["samples"]]
        document["prescale_columns"][0]["budget"]["rate_hz"] = 1.0e6
        return document

    @staticmethod
    def shared(first, second):
        """What shared_events finds for two samples of value columns."""
        return model.shared_events(*(model.Sample({}, [], {}, None, None, {f"c{i}": np.asarray(c, float) for i, c in enumerate(columns)}, np.ones(len(columns[0]))) for columns in (first, second)), pairs=1)[0]

    def test_independent_digitized_samples_are_not_refused(self):
        """The stated rate is 1e-4; older tests refused 13 to 28 % of the pairs of the first four lines, and 12, 5 and 0.2 % of the inputs with the mixtures."""
        for levels, columns, events in ((128, 1, 8), (64, 2, 45), (32, 3, 120), (4096, 1, 100), (2, 1, 2000), (4, 1, 300), (65536, 1, 300), (256, 2, 300), (256, 1, 300), (128, 1, 120)):
            generator, found = np.random.default_rng([levels, columns, events]), []
            for _ in range(60):
                found.append(self.shared(*([(generator.integers(0, levels, events) + 0.5) / 16 for _ in range(columns)] for _ in range(2))))
            self.assertFalse({"rows", "some"} & set(found), (levels, columns, events))
        generator = np.random.default_rng(8)
        for draw_values, events in ((lambda: 1 / (1 + np.exp(-6 * generator.standard_normal(300))), 300), (lambda: generator.exponential(1.0, 8000), 30),
                                    (lambda: np.where(generator.random(3000) < 0.5, generator.standard_normal(3000), generator.normal(1000.0, 50.0, 3000)), 60),
                                    (lambda: np.where(generator.random(300) < 0.3, 1.0, generator.random(300)), 60)):
            self.assertFalse({"rows", "some"} & {self.shared([draw_values()], [draw_values()]) for _ in range(events)})

    def test_the_same_coarse_events_are_found(self):
        generator = np.random.default_rng(6)
        for values in (generator.integers(0, 2, 2000), generator.integers(0, 4, 2000), generator.integers(0, 8, 300), generator.poisson(4.0, 2000), generator.integers(0, 4096, 10)):
            self.assertEqual(self.shared([values], [values]), "rows")
        for values in (generator.integers(0, 8, 2000), generator.integers(0, 32, 300), generator.poisson(4.0, 2000), generator.random(40)):
            self.assertEqual(self.shared([values], [generator.permutation(values)]), "some")
        half = generator.integers(0, 4096, 300)
        self.assertEqual(self.shared([half], [np.concatenate([half[:150], generator.integers(0, 4096, 150)])]), "some")
        self.assertEqual(self.shared([[1, 2, 1]], [[2, 1, 1]]), "open")     # cannot be decided: a warning
        first = {"x": generator.integers(0, 4, 2000).tolist()}
        with self.assertRaisesRegex(model.Refusal, "share events"):
            run(self.with_two_roles(first, first))
        self.assertEqual(run(self.with_two_roles(*self.coarse(1)))["status"], "ok")

    def test_other_kinds_and_processes_are_compared(self):
        """Background events of the search that come back as the rate sample of the evaluation; with and without a key."""
        generator = np.random.default_rng(7)
        values = [{"x": generator.random(300).tolist(), "event": list(range(300 * i, 300 * i + 300))} for i in range(6)]
        for key in ({}, {"event_key": ["event"]}):
            document = self.with_two_roles(values[0], values[1], **key)
            for sample, events in zip(document["samples"], values, strict=True):
                sample["events"] = events
            self.assertEqual(run(document)["status"], "ok")
            document["samples"][3]["events"] = {**values[2], "x": values[2]["x"] if not key else values[3]["x"]}
            with self.assertRaisesRegex(model.Refusal, "background_sample .* and evaluation_rate_sample .* share events"):
                run(document)

    def test_event_key_decides(self):
        first, second = self.coarse(2)
        first["event"], second["event"] = list(range(2000)), list(range(2000, 4000))
        document = self.with_two_roles(first, second, event_key=["event"])
        self.assertEqual(run(document)["status"], "ok")
        second["event"][7] = 5
        with self.assertRaisesRegex(model.Refusal, "1 equal event keys"):
            run(document)

    def test_measurement_sample_is_refused_unread(self):
        document = small_problem()
        document["samples"].append({"id": "result", "role": "measurement", "file": "does_not_exist.npz"})
        code, report = command(document)
        self.assertEqual((code, report["status"]), (1, "refused"))
        self.assertIn("measurement", report["error"])


class Figures(unittest.TestCase):
    def reference(self, script, *arguments):
        done = subprocess.run([sys.executable, str(PLUGIN / "skills" / "hep-statistics" / "scripts" / script), *map(str, arguments)], capture_output=True, text=True, timeout=300, check=True)
        return json.loads(done.stdout)

    def test_asimov_against_hep_statistics(self):
        for signal, background, relative in ((5.0, 20.0, 0.0), (0.5, 100.0, 0.0), (30.0, 3.0, 0.0), (5.0, 20.0, 0.3)):
            extra = ("--sigma-b", relative * background) if relative else ()
            answer = self.reference("sensitivity_and_gof.py", "asimov-z", "--s", signal, "--b", background, *extra)
            expected = next(v for k, v in answer.items() if k.lower() in ("z", "z_asimov", "asimov_z", "significance", "z_a"))
            self.assertAlmostEqual(model.asimov_significance(signal, background, relative) / expected, 1.0, delta=1e-9)

    def test_asimov_small_signal_series(self):
        for ratio in (1.01e-4, 0.99e-4):   # both sides of the change of formula; exact: s/sqrt(b) (1 - r/6 + ...)
            self.assertAlmostEqual(model.asimov_significance(ratio * 1e6, 1e6) / (ratio * 1e3 * (1 - ratio / 6)), 1.0, delta=1e-8)

    def test_punzi_and_undefined_values(self):
        self.assertAlmostEqual(model.punzi_figure(0.4, 9.0, 3.0), 0.4 / 4.5, delta=1e-15)
        self.assertEqual(model.punzi_figure(0.4, 0.0, 3.0), 0.4 / 1.5)      # no background: still defined
        for value in (model.asimov_significance(1.0, 0.0), model.asimov_significance(-1.0, 2.0), model.punzi_figure(0.4, -1.0, 3.0)):
            self.assertIsNone(value)

    def several_signals(self, **objective):
        document = small_problem()
        second = {**document["processes"][0], "id": "second", "rate_per_live_second": {"quiet": 0.02, "busy": 0.001, "peak": 0.001}, "paths": ["both"]}
        document["processes"].append(second)
        document["samples"] += [{**s, "id": f"{s['id']}_second", "process": "second"} for s in document["samples"] if s["kind"] == "signal"]
        document["objective"] = {"figure_of_merit": "efficiency-at-budget", **objective}
        return document

    def test_aggregation(self):
        for name, combine in (("minimum", min), ("weighted", lambda f: 2.0 * f[0] + 0.5 * f[1])):
            weights = {"weights": {"signal": 2.0, "second": 0.5}} if name == "weighted" else {}
            block = run(self.several_signals(aggregation=name, **weights))["chosen"]["evaluation"]
            self.assertAlmostEqual(block["figure_of_merit"], combine(list(block["figures"].values())), delta=1e-15)
        document = self.several_signals(aggregation="pareto")
        document["selection_rule"] = {"rule": "best-figure-of-merit", "scalar": "minimum"}
        report = run(document)
        points = [(*b["figures"].values(), -b["use"]) for b in report["front"]]
        self.assertFalse(any(p != q and all(x >= y for x, y in zip(p, q, strict=True)) for p in points for q in points))
        self.assertEqual(report["search"]["hypervolume"]["axes"], ["signal", "second", "use"])

    def test_evaluator_table(self):
        """A table of median limits: the smaller figure wins, values between the points are linear, outside there is none."""
        table = {"schema": "figure-table/1", "quantity": "median limit", "better": "smaller", "status": ["synthetic", "projection"],
                 "signal_yield": [0.0, 60.0], "background_yield": [0.0, 200.0], "figure": [[4.0, 8.0], [1.0, 5.0]]}
        with tempfile.TemporaryDirectory() as folder:
            raw = json.dumps(table).encode()
            (Path(folder) / "limits.json").write_bytes(raw)
            document = small_problem(objective={"figure_of_merit": "evaluator", "evaluator": {"file": "limits.json", "sha256": hashlib.sha256(raw).hexdigest()}})
            document["search"] = {"method": "user-candidates", "candidates": [{"edge": e, "k": 3, "cut": 1.0} for e in (1.0, 1.5, 2.0)]}
            report = run(document, folder)
            self.assertEqual(report["better"], "smaller")
            self.assertIn("projection", report["status_labels"])
            for row in report["candidates"]:
                s, b = (row["evaluation"]["yields"][k] for k in ("signal", "background"))
                self.assertAlmostEqual(row["evaluation"]["figure_of_merit"], 4.0 - 3.0 * s / 60.0 + 4.0 * b / 200.0, delta=1e-12)
            allowed = [c["optimization"]["figure_of_merit"] for c in report["candidates"] if c["optimization"]["within_constraints"]]
            self.assertEqual(report["chosen"]["optimization"]["figure_of_merit"], min(allowed))
            document["objective"]["evaluator"]["sha256"] = "0" * 64
            with self.assertRaisesRegex(model.Refusal, "sha256"):
                run(document, folder)


class Budgets(unittest.TestCase):
    def test_every_column_and_quantity_counts(self):
        """A budget that only one column or one quantity breaks makes the design infeasible."""
        candidate = {"method": "user-candidates", "candidates": [{"edge": 1.5, "k": 3, "cut": 1.0}]}
        rates = by_hand(small_problem(), candidate["candidates"][0])
        for column, key, value in ((0, "rate_hz", max(rates["rate"]["quiet"], rates["rate"]["busy"])), (0, "bandwidth_Bps", max(rates["bandwidth"]["quiet"], rates["bandwidth"]["busy"])),
                                   (1, "rate_hz", rates["rate"]["peak"])):
            for factor, status in ((1.001, "ok"), (0.999, "failed")):
                document = small_problem(search=candidate, roles=("optimization",))
                for entry in document["prescale_columns"]:
                    entry["budget"] = {"headroom": 0.0, "rate_hz": 1e6, "bandwidth_Bps": 1e9}
                document["prescale_columns"][column]["budget"].update({key: value * factor / 0.75, "headroom": 0.25})
                report = run(document)
                self.assertEqual(report["status"], status)
                block = report["front"][0] if status == "ok" else report["nearest_design"]
                self.assertAlmostEqual(block["use"], 1.0 / factor, delta=1e-12)
        self.assertFalse(report["feasible"])
        self.assertIsNone(report["chosen"])

    def test_budget_broken_on_the_evaluation_sample(self):
        document = small_problem()
        for sample in document["samples"]:
            if sample["role"] == "evaluation" and sample["kind"] == "rate":
                sample["live_time_s"] = 0.5
        code, report = command(document)
        self.assertEqual((code, report["status"], report["feasible"]), (1, "failed", False))
        self.assertIn("EXCEEDED", report["budget_verdict"])
        self.assertTrue(report["chosen"]["optimization"]["within_constraints"])
        self.assertFalse(report["chosen"]["evaluation"]["within_constraints"])
        self.assertEqual(report["chosen"]["evaluation"]["budgets"], "exceeded")

    def test_margins(self):
        column = run(small_problem())["chosen"]["evaluation"]["columns"][1]
        budget = column["budget"]["rate_hz"]
        self.assertAlmostEqual(budget["allowed"], 48.0, delta=1e-12)
        self.assertAlmostEqual(budget["margin"], 48.0 - column["rate_hz"], delta=1e-12)
        self.assertAlmostEqual(budget["margin_in_uncertainties"], budget["margin"] / budget["uncertainty"], delta=1e-12)

    def test_no_evaluation_sample(self):
        report = run(small_problem(roles=("optimization",)))
        self.assertEqual(report["feasible"], "not-evaluated")
        self.assertNotIn("optimism", report)
        self.assertTrue(any("every figure is optimization-biased" in w for w in report["warnings"]))
        self.assertTrue(labels_are_right(report))


class Plateau(unittest.TestCase):
    CURVE = [{"x": -1.0, "efficiency": 0.0}, {"x": 0.0, "efficiency": 0.5}, {"x": 0.5, "efficiency": 0.97}, {"x": 1.0, "efficiency": 0.98}, {"x": 9.0, "efficiency": 0.98}]

    def problem(self, **extra):
        document = small_problem(roles=("optimization",))
        document["paths"][1]["logic"]["terms"][1]["value"] = 2.0
        document["offline"][0]["plateau"] = {"threshold": {"gene": "edge"}, "abscissa": "offset", "curves": [{"bin": "all", "points": self.CURVE}], "analysis_range": [0.0, 5.0], "trigger_variable": "a", **extra}
        document["search"] = {"method": "user-candidates", "candidates": [{"edge": e, "k": 3, "cut": c} for e in (0.5, 1.0) for c in (0.5, 1.0, 1.5)]}
        return document

    def test_cut_must_lie_on_the_plateau(self):
        """0.97 at 0.5 above the threshold is within 0.0102 of 0.98, not within 0.01."""
        for delta, wanted in ((0.02, {(0.5, 1.0), (0.5, 1.5), (1.0, 1.5)}), (0.01, {(0.5, 1.5)})):
            document = self.problem(delta_plateau=delta, **({"delta_plateau_reason": "few events", "shape_uncertainty": 0.1} if delta > 0.01 else {}))
            document["prescale_columns"][0]["budget"] = document["prescale_columns"][1]["budget"] = {"headroom": 0.0, "rate_hz": 1e6}
            allowed = {(c["optimization"]["design"]["edge"], c["optimization"]["design"]["cut"]) for c in run(document)["candidates"] if c["optimization"]["within_constraints"]}
            self.assertEqual(allowed, wanted)

    def test_applied_turn_on_lowers_the_signal(self):
        document = self.problem(turn_on_applied=True, shape_uncertainty=0.1)
        rows = [c["optimization"] for c in run(document)["candidates"]]
        on_turn_on, on_plateau = rows[0], rows[2]
        self.assertEqual(on_turn_on["signal_factor_from_turn_on_shape"], 0.9)
        self.assertNotIn("signal_factor_from_turn_on_shape", on_plateau)
        self.assertAlmostEqual(on_turn_on["figure_of_merit"], model.asimov_significance(0.9 * on_turn_on["yields"]["signal"], on_turn_on["yields"]["background"]), delta=1e-12)

    def test_curve_that_does_not_reach_the_range(self):
        document = self.problem()
        document["offline"][0]["plateau"]["analysis_range"] = [0.0, 50.0]
        self.assertEqual(run(document)["status"], "failed")


class Methods(unittest.TestCase):
    def test_nsga2_finds_the_grid_optimum(self):
        best = run(small_problem())["chosen"]["optimization"]["figure_of_merit"]
        document = small_problem(search={"method": "nsga2", "seed": 5, "max_evaluations": 400, "population": 20})
        first, again = run(document), run(document)
        self.assertEqual(first["chosen"], again["chosen"])
        self.assertAlmostEqual(first["chosen"]["optimization"]["figure_of_merit"], best, delta=1e-12)
        self.assertEqual(first["search"]["evaluations"], 400)
        self.assertLessEqual(first["search"]["distinct_candidates"], 24)
        history = first["search"]["hypervolume"]["history"]
        self.assertTrue(all(a["hypervolume"] <= b["hypervolume"] * (1 + 1e-12) for a, b in zip(history, history[1:], strict=False)))
        self.assertTrue(first["search"]["hypervolume"]["converged"])

    def test_early_stop(self):
        document = small_problem(search={"method": "nsga2", "seed": 5, "max_evaluations": 5000, "population": 20, "stopping": {"generations": 5, "minimum_gain": 1e-6}})
        report = run(document)["search"]
        self.assertEqual(report["stopped"], "hypervolume")
        self.assertLess(report["evaluations"], 1000)

    def test_front_comes_from_all_designs(self):
        document = small_problem()
        report = run(document)
        every = [by_hand(document, {"edge": e, "k": k, "cut": c}) for e in (0.5, 1.0, 1.5, 2.0) for k in (2, 3) for c in (0.5, 1.0, 1.5)]

        def use(r):
            return max(r["rate"]["quiet"] / 54.0, r["rate"]["busy"] / 54.0, r["rate"]["peak"] / 48.0, r["bandwidth"]["quiet"] / 12600.0, r["bandwidth"]["busy"] / 12600.0)
        points = [(r["figure"], use(r)) for r in every if use(r) <= 1.0]
        front = sorted(u for f, u in points if not any((g >= f and v <= u) and (g, v) != (f, u) for g, v in points))
        self.assertEqual(len(front), len(report["front"]))
        np.testing.assert_allclose([b["use"] for b in report["front"]], front, rtol=1e-12)

    def test_smallest_use_rule(self):
        report = run(small_problem(selection_rule={"rule": "smallest-use-within", "fraction": 0.9}))
        best = max(b["figure_of_merit"] for b in report["front"])
        allowed = [b["use"] for b in report["front"] if b["figure_of_merit"] >= 0.9 * best]
        self.assertEqual(report["chosen"]["optimization"]["use"], min(allowed))


def knapsack_problem(seed, paths=9, overlap=False, columns=2, events=400, tight=0.4):
    """A subset of paths; without overlap every event belongs to one path, so that rates and values add."""
    generator = np.random.default_rng(seed)
    names = [f"path_{i}" for i in range(paths)]
    logic = {n: threshold("latent", 0.3 * i) if overlap else {"op": "and", "terms": [threshold("topology", i, ">="), threshold("topology", i, "<=")]} for i, n in enumerate(names)}
    bins = [f"bin_{c}" for c in range(columns)]

    def table():
        return {"topology": generator.integers(0, paths, events).astype(float).tolist(), "latent": generator.exponential(1.0, events).tolist(), "weight": generator.uniform(0.1, 3.0, events).tolist()}
    base = {"role": "optimization", "origin": "synthetic", "status": ["synthetic"], "weight_column": "weight"}
    samples = [{**base, "id": f"rate_{b}", "kind": "rate", "condition_bin": b, "source_class": "zero-bias", "live_time_s": 1.0, "events": table()} for b in bins]
    samples.append({**base, "id": "signal", "kind": "signal", "process": "signal", "condition_bin": bins, "events": table()})
    return {"problem_id": "knapsack", "condition_bins": [{"id": b, "prescale_column": b, "wall_clock_s": 1.0} for b in bins],
            "prescale_columns": [{"id": b, "prescales": {n: int(generator.integers(1, 4)) for n in names}, "budget": {"headroom": 0.0, "rate_hz": tight * sum(samples[c]["events"]["weight"])}} for c, b in enumerate(bins)],
            "prescale_model": "coherent", "dead_time": {"model": "none"}, "streams": {"main": {"bytes": 1}}, "paths": [{"id": n, "logic": logic[n], "streams": ["main"]} for n in names],
            "menu": {"gene": "chosen"}, "offline": [], "search_space": [{"name": "chosen", "type": "subset", "options": names}],
            "processes": [{"id": "signal", "kind": "signal", "rate_per_live_second": dict.fromkeys(bins, 1.0)}], "samples": samples,
            "objective": {"figure_of_merit": "yield"}, "selection_rule": {"rule": "best-figure-of-merit"}, "search": {"method": "knapsack"}}


class Knapsack(unittest.TestCase):
    def test_against_all_subsets(self):
        exact = 0
        for seed in range(12):
            for overlap in (False, True):
                document = knapsack_problem(seed, overlap=overlap, columns=1 + seed % 3)
                report = run(document)
                best = run({**document, "search": {"method": "grid"}})["chosen"]["optimization"]["figure_of_merit"]
                value, bound = report["chosen"]["optimization"]["figure_of_merit"], report["search"]["knapsack"]
                self.assertLessEqual(report["chosen"]["optimization"]["use"], 1.0)
                self.assertGreaterEqual(bound["upper_bound"], best * (1 - 1e-12))
                self.assertAlmostEqual(bound["gap"], (bound["upper_bound"] - value) / bound["upper_bound"], delta=1e-15)
                self.assertEqual(bound["paths_add"], not overlap)
                if bound["exact"]:
                    exact += 1
                    self.assertAlmostEqual(value, best, delta=1e-9 * best)
                elif not overlap:
                    self.assertGreaterEqual(value, 0.97 * best)
        self.assertGreater(exact, 5)

    def test_never_overfills_with_coarse_steps(self):
        for steps in (3, 10, 50):
            report = run({**knapsack_problem(3), "search": {"method": "knapsack", "steps_per_budget": steps}})
            self.assertLessEqual(report["chosen"]["optimization"]["use"], 1.0)

    def test_greedy_fallback_says_that_it_is_not_exact(self):
        report = run(knapsack_problem(4, columns=5))
        bound = report["search"]["knapsack"]
        self.assertEqual(bound["solver"], "greedy")
        self.assertFalse(bound["exact"])
        self.assertTrue(any("not proved" in w for w in report["warnings"]))

    def test_everything_fits(self):
        report = run(knapsack_problem(5, tight=2.0))
        self.assertEqual(len(report["chosen"]["design"]["chosen"]), 9)
        self.assertTrue(report["search"]["knapsack"]["exact"])

    def test_what_a_knapsack_cannot_do(self):
        document = knapsack_problem(6)
        document["dead_time"] = {"model": "non-paralyzable", "tau_s": 1e-3, "rate": "after-prescales"}
        with self.assertRaisesRegex(model.InputError, "nsga2"):
            run(document)
        document = knapsack_problem(6)
        document["samples"][-1]["events"]["weight"][0] = -1.0
        with self.assertRaisesRegex(model.Refusal, "negative signal weights"):
            run(document)


class EdgeCases(unittest.TestCase):
    def status(self, document):
        code, report = command(document)
        return code, report["status"], report.get("error") or report.get("reason") or " ".join(report.get("open_points", []))

    def test_no_feasible_design(self):
        code, status, text = self.status(one_path_problem([3.0] * 50, [3.0] * 5, [3.0] * 5))
        self.assertEqual((code, status), (1, "failed"))
        self.assertIn("no evaluated design", text)

    def test_zero_background(self):
        code, status, text = self.status(one_path_problem([0.5] * 5, [3.0] * 5, [-1.0] * 5))
        self.assertEqual((code, status), (1, "failed"))
        self.assertIn("no background event", text)

    def test_zero_kept_rate_events_leave_the_budget_open(self):
        code, status, text = self.status(one_path_problem([-1.0] * 5, [3.0] * 5, [3.0] * 5))
        self.assertEqual((code, status), (3, "incomplete"))
        self.assertIn("cannot be judged", text)

    def test_no_events_and_no_weight(self):
        for signal in ([], [1.0]):
            document = one_path_problem([0.5], signal, [1.0])
            if signal:
                document["samples"][1].update(weight_column="w", events={"x": [1.0, 2.0], "w": [1.0, -1.0]})
            code, status, text = self.status(document)
            self.assertEqual((code, status), (1, "refused"))
            self.assertIn("efficiency is not defined", text)
        code, status, _ = self.status(one_path_problem([], [1.0], [1.0]))
        self.assertEqual((code, status), (3, "incomplete"))

    def test_one_event_samples_have_no_uncertainty(self):
        report = run(one_path_problem([0.5], [3.0], [3.0]))
        self.assertEqual(report["chosen"]["optimization"]["figure_of_merit_uncertainty"], "unknown")
        self.assertTrue(any("effective events" in w for w in report["warnings"]))

    def test_not_a_number(self):
        for bad in (math.nan, math.inf, None, "x"):
            code, status, _ = self.status(one_path_problem([0.5], [3.0, bad], [3.0]))
            self.assertEqual((code, status), (2, "rejected"))

    def test_negative_weights(self):
        document = one_path_problem([0.5, 0.6], [3.0] * 4, [3.0] * 4)
        document["samples"][0].update(weight_column="w", events={"x": [0.5, 0.6], "w": [1.0, -0.5]})
        self.assertEqual(self.status(document)[:2], (2, "rejected"))
        document = one_path_problem([0.5, 0.6], [3.0] * 4, [3.0] * 4)     # generator weights: allowed, the passed sum may be negative
        document["samples"][2].update(weight_column="w", events={"x": [3.0, 3.0, 0.5, -1.0], "w": [-1.0, -1.0, 1.0, 5.0]})
        code, status, text = self.status(document)
        self.assertEqual((code, status), (1, "failed"))
        self.assertIn("negative yield", text)

    def test_unknown_keys_and_genes(self):
        for change in ({"extra": 1}, {"menu": {"gene": "edge"}}, {"menu": ["other"]}, {"search": {"method": "nsga2"}}, {"prescale_model": "sum"}, {"budget_scope": "x"},
                       {"search": {"method": "user-candidates", "candidates": [{"edge": 0.5}]}}, {"search_space": []}, {"objective": {"figure_of_merit": "__import__('os')"}}):
            code, status, _ = self.status({**one_path_problem([0.5], [3.0], [3.0]), **change})
            self.assertEqual((code, status), (2, "rejected"), change)

    def test_missing_input_file(self):
        done = subprocess.run([sys.executable, str(SCRIPT), "--input", "does_not_exist.json"], capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual((done.returncode, json.loads(done.stdout)["status"]), (2, "rejected"))

    def test_status_labels(self):
        document = one_path_problem([0.5] * 5, [3.0] * 5, [3.0] * 5)
        document["samples"][0].update(origin="simulation", source_class="simulation", status=["preliminary"])
        document["samples"][1].update(origin="simulation", status=["preliminary"])
        self.assertEqual(set(run(document)["status_labels"]), {"preliminary", "synthetic", "provisional", "unvalidated"})     # no rate event: incomplete
        document["samples"][1]["origin"], document["samples"][1]["status"] = "synthetic", ["preliminary"]
        with self.assertRaisesRegex(model.InputError, "synthetic"):
            run(document)

    def test_example(self):
        code, report = command(json.loads(EXAMPLE.read_text(encoding="utf-8")))
        self.assertEqual((code, report["status"]), (0, "ok"), report)


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        unittest.main()
