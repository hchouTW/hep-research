"""Gate X1: eight published trigger architectures, encoded with structure only in trigger_design_expressiveness/, fit trigger-design/1.
Which construct a file uses is read from the file. Whether each number is in its source is checked by a reviewer, not here."""
from __future__ import annotations

import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.trigger_design import PROJECT_CHECK, cut_variables, logic_nodes  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from trigger_design_fixtures import accidentals, file_ref, independence, open_places, threshold  # noqa: E402

FOLDER = Path(__file__).resolve().parent / "trigger_design_expressiveness"
ARXIV = re.compile(r"arxiv:\d{4}\.\d{4,5}")
# file -> (the constructs it must use, the sources it may cite)
ENCODINGS = {
    "collider_two_level": ({"G1", "G2", "G6", "G7", "G9"}, {"2007.12539", "1611.09661", "2309.05466", "2403.16134", "2006.10165"}),
    "software_trigger_with_buffer": ({"G1", "G2", "G4", "G9"}, {"2506.20309", "2305.10515", "2503.19582", "2502.09557"}),
    "low_multiplicity_ee": ({"G5", "G7"}, {"2407.00965"}),
    "space_spectrometer": ({"G3", "G5", "G6"}, {"1402.0467", "1402.0437", "2006.13210", "2007.08392"}),
    "neutrino_telescope": ({"G2", "G3", "G9"}, {"1109.6096", "0810.4930"}),
    "lartpc_burst": ({"G1", "G2", "G3"}, {"2002.03010"}),
    "self_triggered_xenon": ({"G3", "G5"}, {"1906.00819", "2212.11032"}),
    "anomaly_score_path": ({"G3", "G4", "G8"}, {"2312.10009", "2006.10165"}),
}
LIMITS = {"rate_hz", "bandwidth_Bps", "cpu_s_per_event", "farm_cores", "latency_s", "buffer_s", "buffer_bytes", "storage_or_downlink_Bps"}


def load(name: str) -> dict:
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


def stated(block, key) -> bool:
    return isinstance(block, dict) and block.get(key) not in (None, "unknown", "not-applicable", [], {})


def prescale_changes(ext: dict) -> bool:
    """A path has two prescales in two columns, or is off in one and not in the other. A path that a column leaves out keeps its own prescale."""
    for path in ext["paths"]:
        values = {column.get("prescales", {}).get(path["id"], path.get("prescale", 1)) for column in ext["prescale_columns"]}
        if len(values - {"unknown"}) >= 2 or values == {0, "unknown"}:
            return True
    return False


def combines_objects(bindings: list, plans: list) -> bool:
    """A binding of several objects states how they are combined, and it, or a plan of one of its paths, states the independence assumption
    with its test. Only the presence of the statement is read: it may also say that independence is not assumed."""
    def tested(block) -> bool:
        return stated(block.get("combination"), "independence_assumption") and "independence_test" in block["combination"]

    return any(isinstance(b.get("object_multiplicity"), int) and b["object_multiplicity"] >= 2 and stated(b.get("combination"), "built_from")
               and (tested(b) or any(tested(p) for p in plans if p.get("path") in b["paths"])) for b in bindings)


def constructs(ext: dict) -> set:
    """The constructs G1 to G9 of the task that a design uses (docs/dev/trigger-selection/tasks/T3.md)."""
    stages, streams = ext["graph"]["stages"], ext["graph"].get("streams", [])
    kinds = {s["id"]: s["kind"] for s in stages}
    plans, bindings = ext.get("efficiency_plan", []), ext.get("offline_binding", [])
    bindings = bindings if isinstance(bindings, list) else []     # "not-applicable"
    found = {
        "G1": any(isinstance(s.get("budget"), dict) and len(LIMITS & set(s["budget"])) >= 2 and any(stated(s["budget"], k) for k in LIMITS) for s in stages),
        "G2": len(stages) >= 2 and any(kinds[before] != s["kind"] for s in stages for before in s.get("after", [])),
        "G3": any(p["class"] not in ("event", "unknown") for p in ext["paths"]),
        "G4": (ext.get("objective") or {}).get("family") in ("multi-signal", "signal-family-coverage-per-bandwidth"),
        "G5": any(stated(p, "method") and (stated(p, "reference_path") or stated(p, "injection")) for p in plans),
        "G6": prescale_changes(ext),
        "G7": combines_objects(bindings, plans),
        "G8": ext["mode"] == "incremental" and bool((ext.get("existing_menu") or {}).get("paths"))
              and bool({p["id"] for p in ext["paths"]} - set(ext["existing_menu"]["paths"])),
        "G9": len({s["event_content"] for s in streams if stated(s, "event_content") and "event_size_bytes" in s}) >= 2,
    }
    return {name for name, used in found.items() if used}


def cited(value) -> set:
    """Every evidence id in a document."""
    if isinstance(value, list):
        return set().union(*map(cited, value), set())
    if isinstance(value, dict):
        return set(value.get("evidence_ids", [])) | cited([v for k, v in value.items() if k != "evidence_ids"])
    return set()


def problems(document: dict, sources: set) -> list:
    """What makes a file no valid encoding: errors of the validator, another status, an id that is not one of the named sources."""
    found = [f.code for f in validate_artifact(document).findings if f.severity == "error"]
    if document["status"] != ["illustrative"]:
        found.append("status")
    if document["bindings"] != {"experiments": [], "theory": []}:
        found.append("bindings")
    ids = cited(document["extension"])
    if not ids or not all(ARXIV.fullmatch(i) and i.removeprefix("arxiv:") in sources for i in ids):
        found.append("source")
    return found


# ---- the encodings completed with synthetic inputs
UNKNOWN_VALUES = {  # field -> the synthetic value of an unknown one
    "low": 0.0, "high": 1.0, "headroom": 0.0, "fraction": 0.5, "rate_hz": 1.0, "value": 1.0, "unit": "arbitrary", "minimum_multiplicity": 2, "k": 2, "n": 3,
    "window_s": 1e-7, "class": "event", "prescale": 1, "budget_share": 0.01, "weight": 1.0, "source_class": "zero-bias",
    "independence_test": file_ref("independence_test.json"),
    "inefficiency": 0.01, "uncertainty": 0.002, "difference": 0.001,
    "event_size_bytes": 1.0, "working_point": 0.5, "included": True, "aggregation": "weighted"}
SIZED_PRESCALE, PROBES = 1.0e6, 1.0e12  # a sizing so careful that no kept share of an encoding is below it


def fill(node, name: str, place: str = "") -> None:
    """Replaces every 'unknown' of the blocks that the completion keeps."""
    for key, item in list(node.items() if isinstance(node, dict) else enumerate(node)):
        field = key if isinstance(node, dict) else name
        if item == "unknown":
            node[key] = 1 if name == "prescales" else 1.0e12 if name == "budget" and field != "headroom" else UNKNOWN_VALUES.get(
                field, f"synthetic_{field}_{place}")
        elif isinstance(item, (dict, list)):
            fill(item, field, f"{place}_{item.get('id', key)}" if isinstance(item, dict) else f"{place}_{key}")


def cuts_of(ext: dict, path: dict) -> set:
    """The variables on which a path and its possible seeds cut."""
    rows, queue, found = {p["id"]: p for p in ext["paths"]}, [path["id"]], set()
    for name in queue:
        found |= {v for node in logic_nodes(rows[name]["logic"]) for v in cut_variables(node)}
        queue += [s for s in possible_seeds(ext, rows[name]) if s not in queue]
    return found


def possible_seeds(ext: dict, path: dict) -> list:
    """The seeds that a plan requires, the stated ones, or, for [], the paths of the nearest stages before that have paths."""
    required = next((p["required_seeds"][path["id"]] for p in ext.get("efficiency_plan", []) if path["id"] in p.get("required_seeds", {})), None)
    if required or path["seeds"]:
        return required or path["seeds"]
    after, before = {s["id"]: s.get("after", []) for s in ext["graph"]["stages"]}, []
    queue = list(after[path["stage"]])
    for stage in queue:
        here = [p["id"] for p in ext["paths"] if p["stage"] == stage]
        before += here
        queue += [] if here else after[stage]
    return before


def complete_paths(ext: dict) -> None:
    last = [s["id"] for s in ext["graph"]["stages"]]
    streams = [s["id"] for s in ext["graph"].setdefault("streams", [{"id": "all", "event_content": "full event"}])]
    for path in ext["paths"]:
        path.setdefault("logic", threshold(f"{path['id']}_variable", 1.0))
        path.setdefault("seeds", [])
        path.setdefault("streams", streams[:1] if path["stage"] == last[-1] else [])
        if not any(path["id"] in c.get("prescales", {}) for c in ext["prescale_columns"]):
            path.setdefault("prescale", 1)
        for node in logic_nodes(path["logic"]):
            if node["op"] == "external":
                node.setdefault("signal", "external signal")
            many = node["op"] == "coincidence-veto" and len(node["terms"]) != 1
            coincidence = node["op"] in ("k-of-n", "coincidence-veto") and ("window_s" in node or path["class"] not in ("event", "score") or many)
            if coincidence or node["op"] == "window-multiplicity":
                node.setdefault("window_s", 1e-7)
                node["accidentals"] = accidentals(window_s=node["window_s"])
            if node["op"] in ("k-of-n", "coincidence-veto") and "accidentals" in node:
                node["channel_independence"] = independence()
            if "veto" in node:
                node.update(random_veto_loss=0.01, veto_self_inefficiency=0.001)
        if path["class"] == "score" or any(n["op"] == "score" for n in logic_nodes(path["logic"])):
            path["score"] = {"model": f"model of {path['id']}", "working_point": 0.5, **path.get("score", {}),
                             "rate_stability_check": "rate against intensity"}
        if path["role"] in ("reference", "unbiased"):
            path.setdefault("budget_share", 0.01)
    for path in ext["paths"]:
        if path["role"] == "physics" and path["logic"]["op"] != "accept":
            path["probed_variables"] = sorted({v for node in logic_nodes(path["logic"]) for v in cut_variables(node)})  # its seeds have plans of their own


def complete_stages(ext: dict) -> None:
    """Every stage states its limits and its dead time, and one that can lose events unseen has an unreduced sample."""
    paths = {p["stage"] for p in ext["paths"]}
    self_triggered = {p["stage"] for p in ext["paths"] if p["class"] == "self-trigger-channel"}
    sizing_plan = next(p["id"] for p in ext["efficiency_plan"] if "sizing" in p)
    for stage in ext["graph"]["stages"]:
        stage.setdefault("after", [])
        stage.setdefault("budget", "not-applicable")
        stage.setdefault("streaming", False)
        if stage.get("dead_time", {}).get("model", "synthetic").startswith("synthetic"):  # none stated, or unknown and filled with a name
            stage["dead_time"] = {"model": "none"}
        if isinstance(stage["budget"], dict):
            stage["budget"] = {"rate_hz": 1.0e12, "bandwidth_Bps": 1.0e12, **stage["budget"], "headroom": 0.0}
        if stage["dead_time"]["model"] != "none":
            stage["dead_time"]["live_fraction_target"] = 0.5
        if stage["id"] in paths and (stage["kind"] == "front-end-self-trigger" or stage["streaming"] or stage["id"] in self_triggered):
            stage["unreduced_sample"] = {"kind": "unreduced", "fraction": 0.5, "sizing_plan": sizing_plan}


def off(ext: dict, column: dict, path: dict) -> bool:
    """The path takes nothing in the column: its own prescale is 0, or all of its possible seeds are off."""
    rows = {p["id"]: p for p in ext["paths"]}
    if column.get("prescales", {}).get(path["id"], path.get("prescale", 1)) == 0:
        return True
    seeds = possible_seeds(ext, path)
    return bool(seeds) and all(off(ext, column, rows[s]) for s in seeds)


def complete_plans(ext: dict) -> None:
    """Every physics path has a plan: those of the encoding, with a sizing and a bias check, and else an injection."""
    paths, plans = {p["id"]: p for p in ext["paths"]}, ext.setdefault("efficiency_plan", [])
    for plan in plans:
        if plan["method"] == "unknown" or plan.get("reference_path") == "unknown" and plan["method"] != "simulation":
            plan.update(method="waveform-injection")
        if plan.get("reference_path") == "unknown":
            del plan["reference_path"]
    planned = {p["path"] for p in plans}
    plans += [{"id": f"{k}_injection", "path": k, "method": "waveform-injection"} for k, p in paths.items()
              if p["role"] == "physics" and k not in planned and p["logic"]["op"] != "accept"]
    for plan in plans:
        reference = paths.get(plan.get("reference_path"))
        if plan["method"].endswith("injection"):
            plan["injection"] = {"what": "recorded pulse shape", "where": "input of the stage", "rate_hz": "not-applicable", **plan.get("injection", {})}
        plan.setdefault("both_fired_rule", "counted once, in the reference sample")
        plan["bias_check"] = {"status": "done", "method": "comparison with random triggers", "samples": ["tuning"], "file": file_ref("bias.json"),
                              "result": {"difference": 0.001, "uncertainty": 0.002}}
        rows = [c["id"] for c in ext["prescale_columns"] if not off(ext, c, paths[plan["path"]]) and not (reference and off(ext, c, reference))]
        counts = {"background_pass": 0.0, "background_fail": 0.0} if plan["method"] == "tag-and-probe" else {}
        rows = rows or [c["id"] for c in ext["prescale_columns"] if not off(ext, c, reference)]
        estimate = {"background_estimate": "sideband", "sideband_width_ratio": 1.0} if counts else {}
        plan["sizing"] = {"samples": ["tuning"], **estimate, "bins": [{"bin": "all", "target_sigma": 0.005, "efficiency": 0.9, "columns": [
            {"column": c, "prescale": SIZED_PRESCALE, "signal_probes": PROBES, **counts} for c in rows]}]}
    used = {p.get("reference_path") for p in plans}
    for name, path in paths.items():
        if path["role"] == "unbiased" and name not in used:
            path["purpose"] = "rates"


def complete_bindings(ext: dict) -> None:
    """The turn-on is applied to every offline cut, and one binding for each physics path follows all of its cuts."""
    kept = ext.get("offline_binding", [])
    kept = kept if isinstance(kept, list) else []
    for block in kept:
        block.pop("turn_on", None)
        block.update(turn_on_applied=True, shape_uncertainty=0.01)
        block.setdefault("object_multiplicity", 1)
        if block["object_multiplicity"] != 1:
            block["combination"] = {"built_from": "event-level-measurement"}
    ext["offline_binding"] = kept + [
        {"id": f"{p['id']}_applied", "variable": f"offline_{p['id']}", "trigger_variables": sorted(cuts_of(ext, p)), "paths": [p["id"]],
         "turn_on_applied": True, "shape_uncertainty": 0.01, "object_multiplicity": 1,
         **{"required_seeds": {p["id"]: q["required_seeds"][p["id"]]} for q in ext["efficiency_plan"] if p["id"] in q.get("required_seeds", {})}}
        for p in ext["paths"] if p["role"] == "physics" and cuts_of(ext, p)]


def complete_rates(ext: dict, class_of_rates: str) -> None:
    """In each column every path that is on accepts events of its own, 1 byte each, and each stage a tenth of what the stage before accepts, or all
    of it where a path runs that accepts every event of all paths before it."""
    order, stages = [], {s["id"]: s for s in ext["graph"]["stages"]}
    while len(order) < len(stages):
        order += [k for k, s in stages.items() if k not in order and set(s["after"]) <= set(order)]
    columns = []
    for column in ext["prescale_columns"]:
        rates, entries = {}, []
        for name in order:
            here = [p for p in ext["paths"] if p["stage"] == name]
            on = [p["id"] for p in here if not off(ext, column, p)]
            fed = sum(rates[s] for s in stages[name]["after"]) if stages[name]["after"] else 10.0
            before = {p["id"] for p in ext["paths"] if p["stage"] in stages[name]["after"] and not off(ext, column, p)}
            whole = any(p["id"] in on and p["logic"]["op"] == "accept" and before <= set(possible_seeds(ext, p))
                        and column.get("prescales", {}).get(p["id"], p.get("prescale", 1)) == 1 for p in here)
            total = rates[name] = (1.0 if whole else 0.1) * fed if on else 0.0 if here else fed
            budget = stages[name]["budget"] if isinstance(stages[name]["budget"], dict) else {}
            usage = {k: 1.0e-9 for k in ("latency_s", "buffer_s", "buffer_bytes", "storage_or_downlink_Bps", "cpu_s_per_event") if k in budget}
            if "farm_cores" in budget:
                usage["cpu_s_per_event"] = 1.0e-9
                usage["input_rate_hz"] = fed
            entry = {"stage": name, "or_rate_hz": total, "or_rate_uncertainty_hz": 0.0, "bandwidth_Bps": total, "bandwidth_uncertainty_Bps": 0.0,
                     "usage": usage, "pattern_table": {"prescale_state": "after-prescale", "patterns": [
                         {"paths": [k], "rate_hz": total / len(on), "bandwidth_Bps": total / len(on)} for k in on]}}
            if not on:
                del entry["pattern_table"]
            if ext["mode"] == "incremental":
                entry["bandwidth_taken_from_existing_Bps"] = 0.0
                entry["paths"] = [{"path": k, "rate_hz": total / len(on), "uncertainty_hz": 0.0, "unique_rate_hz": total / len(on),
                                   "unique_uncertainty_hz": 0.0} for k in on]
            entries.append(entry)
        columns.append({"column": column["id"], "stages": entries})
    ext["rate_estimate"] = {"source_class": class_of_rates, "samples": ["tuning"], "extrapolation": {"form": "none", "relative_uncertainty": 0.0},
                            "columns": columns}
    if any("averaged_over_columns" in s["budget"] for s in stages.values()):
        ext["conditions"]["bins"] = [{"id": c["id"], "intervals": c["intervals"], "wall_clock_s": 1.0} for c in ext["prescale_columns"]]
    dead = [s["id"] for s in ext["graph"]["stages"] if s["dead_time"]["model"] != "none"]
    bins = [b["id"] for b in ext["conditions"].get("bins", ext["prescale_columns"])]
    if dead:
        ext["rate_estimate"]["live_time"] = [{"stage": s, "condition_bin": b, "input_rate_hz": 1.0, "live_fraction": 0.99} for s in dead for b in bins]


def completed(document: dict, invent=lambda _ext: None) -> dict:
    """A SYNTHETIC design of the same architecture: the logic, the graph, the prescales, the methods and the limits of the encoding with
    invented numbers for everything that the sources leave open; invent(ext) adds statements of one encoding. It is no design of the experiment."""
    document = copy.deepcopy(document)
    ext = document["extension"]
    class_of_rates = ext.get("rate_estimate", {}).get("source_class", "zero-bias").replace("unknown", "zero-bias")
    for key in ("rate_estimate", "samples", "online_inputs", "robustness", "exposure_record"):
        ext.pop(key, None)
    open_plans = {i: (p["method"], p.get("reference_path")) for i, p in enumerate(ext.get("efficiency_plan", []))}
    fill(ext, "extension")
    for i, (method, reference) in open_plans.items():
        ext["efficiency_plan"][i].update({k: v for k, v in (("method", method), ("reference_path", reference)) if v == "unknown"})
    invent(ext)
    complete_paths(ext)
    complete_plans(ext)
    complete_stages(ext)
    complete_bindings(ext)
    complete_rates(ext, class_of_rates)
    ext.update(robustness="not-applicable", online_inputs="not-applicable", samples=[
        {"id": "tuning", "origin": "data", "roles": ["rate", "optimization", "reference-sizing"], "file": file_ref("tuning.json")}])
    if "objective" in ext:
        for signal in ext["objective"].setdefault("signals", [{"id": "signal"}]):
            signal.setdefault("weight", 1.0)
        ext["objective"]["live_fraction"] = {"included": True, "evaluation": "summed-over-condition-bins", "rate": "input-rate", "time": "wall-clock"}
    if "optimization" in ext:
        both = ext["optimization"].get("evaluation_samples") == ext["optimization"].get("optimization_samples")
        ext["optimization"].update(optimization_samples=["tuning"], evaluation_samples=["tuning" if both else "judging"])
        if not both:
            ext["samples"].append({"id": "judging", "origin": "data", "roles": ["evaluation"], "file": file_ref("judging.json")})
        else:
            ext["samples"][0]["roles"].append("evaluation")
    else:
        ext["optimization"] = {"method": "none", "optimization_samples": ["tuning"]}
    document.update(status=["synthetic", "unvalidated"], unresolved_inputs=[])
    return document


def seeds_of_the_analysis(ext: dict) -> None:
    """The source does not name the hardware bit that goes with the reference: here it is the track reference. For the electron pairs it does
    not say which of the two bits an event needs: here it is the first."""
    for plan in ext["efficiency_plan"]:
        if plan["reference_path"] == "software_looser_reference":
            plan.setdefault("required_seeds", {plan["path"]: ["ecl_single_cluster"]})["software_looser_reference"] = ["cdc_track_reference"]


def gates_and_seeds(ext: dict) -> None:
    """The sources give no gate for some paths: here it is that of the unbiased path. The photon path needs the calorimeter bit."""
    for path in ext["paths"]:
        for node in logic_nodes(path["logic"]):
            if node["op"] in ("k-of-n", "coincidence-veto") and path["id"] != "fast_calorimeter" and len(node.get("terms", [])) == 4:
                node.setdefault("window_s", 2.4e-7)
    for plan in ext["efficiency_plan"]:
        if plan["path"] == "photon":
            plan["required_seeds"] = {"photon": ["fast_calorimeter"]}
            if plan["reference_path"] == "unbiased_calorimeter":
                plan["implied_reference"] = {"inefficiency": 0.01, "uncertainty": 0.002}


def emulated_on_the_sample(ext: dict) -> None:
    """The source does not say that an efficiency is measured with the sample of the disabled trigger."""
    next(p for p in ext["efficiency_plan"] if p["id"] == "trigger_disabled_sample").update(method="emulation-on-unbiased")


INVENTED = {"low_multiplicity_ee": seeds_of_the_analysis, "space_spectrometer": gates_and_seeds, "self_triggered_xenon": emulated_on_the_sample}
LEFT = {  # encoding -> {error or open finding of the completed design: why it is right that it stays}
    "software_trigger_with_buffer": {
        "td6_samples_not_disjoint optimization": "the source tunes and evaluates on the same samples; TD6 refuses that, and asks for cross-fitting"},
    "space_spectrometer": {
        "td1_implication_not_decided slow_ion_from_unbiased": "the slow ions have a gate of 640 ns and the unbiased path one of 240 ns, so a slow ion need "
                                                              "not fire it: the unbiased path measures only part of the inefficiency"},
}


class CompletedEncodings(unittest.TestCase):
    def test_the_path_that_keeps_everything(self):
        """self_triggered_xenon: with the trigger disabled the software stage keeps all that reaches it, in the other modes it does not. A tenth
        of the rate, as if this path selected, is an error."""
        ext = (document := completed(load("self_triggered_xenon"), emulated_on_the_sample))["extension"]
        self.assertEqual(next(p["logic"] for p in ext["paths"] if p["id"] == "all_pulses"), {"op": "accept"})
        rates = {c["column"]: {s["stage"]: s["or_rate_hz"] for s in c["stages"]} for c in ext["rate_estimate"]["columns"]}
        fed = next(s["after"] for s in ext["graph"]["stages"] if s["id"] == "software_trigger")
        self.assertEqual({c for c, r in rates.items() if r["software_trigger"] == sum(r[s] for s in fed)}, {"trigger_disabled"})
        for column in ext["rate_estimate"]["columns"]:
            for entry in column["stages"]:
                if (column["column"], entry["stage"]) == ("trigger_disabled", "software_trigger"):
                    entry["or_rate_hz"] *= 0.1
                    for row in entry["pattern_table"]["patterns"]:
                        row["rate_hz"] *= 0.1
        self.assertIn("trigger_design.td3_passed_rate_differs", {f.code for f in validate_artifact(document).findings if f.severity == "error"})

    def test_what_is_left(self):
        for name in ENCODINGS:
            document = completed(load(name), INVENTED.get(name, lambda _ext: None))
            with self.subTest(name=name):
                self.assertEqual(open_places(document["extension"]), [])
                found = {f"{f.code.removeprefix('trigger_design.')} {f.path.rsplit('.', 1)[-1]}" for f in validate_artifact(document).findings
                         if f.severity != "warning" and f.code != PROJECT_CHECK}
                self.assertEqual(found, set(LEFT.get(name, {})))


    def test_a_defect_of_a_completed_design_is_seen(self):
        """The completion hides nothing: a plan left out, a rate above its limit and an unmeasured share are found in each."""
        def without_plan(ext):
            path = ext["efficiency_plan"][-1]["path"]
            ext["efficiency_plan"] = [p for p in ext["efficiency_plan"] if p["path"] != path]

        def over_the_limit(ext):
            for stage in ext["graph"]["stages"]:
                if isinstance(stage["budget"], dict):
                    stage["budget"]["bandwidth_Bps"] = 1.0e-12

        def too_optimistic(ext):
            for row in ext["efficiency_plan"][0]["sizing"]["bins"][0]["columns"]:
                row["signal_probes"] = 1.0

        for name in ENCODINGS:
            for defect, code in ((without_plan, "td1_plan_missing"), (over_the_limit, "td4_budget_exceeded"), (too_optimistic, "td2_target_not_met")):
                document = completed(load(name), INVENTED.get(name, lambda _ext: None))
                defect(document["extension"])
                with self.subTest(name=name, code=code):
                    self.assertIn(f"trigger_design.{code}", {f.code for f in validate_artifact(document).findings if f.severity == "error"})


class Expressiveness(unittest.TestCase):
    def test_every_unknown_is_listed_and_nothing_else(self):
        """unresolved_inputs names each unknown field by its full path, once, and no field that is known."""
        for name in ENCODINGS:
            document = load(name)
            with self.subTest(name=name):
                listed = ["$.extension." + entry.split(":")[0] for entry in document["unresolved_inputs"]]
                self.assertEqual(sorted(listed), sorted(open_places(document["extension"])))

    def test_every_architecture_validates(self):
        self.assertEqual({p.stem for p in FOLDER.glob("*")}, set(ENCODINGS))
        for name, (_, sources) in ENCODINGS.items():
            with self.subTest(name=name):
                document = load(name)
                self.assertEqual(problems(document, sources), [])
                self.assertEqual({document["contract_version"], document["versions"]["contracts"]}, {CONTRACTS_VERSION})

    def test_every_construct_is_used(self):
        used = {name: constructs(load(name)["extension"]) for name in ENCODINGS}
        for name, (needed, _) in ENCODINGS.items():
            with self.subTest(name=name):
                self.assertLessEqual(needed, used[name])
        self.assertEqual(set().union(*used.values()), {f"G{i}" for i in range(1, 10)})

    def test_defects_are_seen(self):
        def drop_ids(value):
            for item in value.values() if isinstance(value, dict) else value if isinstance(value, list) else ():
                drop_ids(item)
            if isinstance(value, dict):
                value.pop("evidence_ids", None)

        for name, (_, sources) in ENCODINGS.items():
            with self.subTest(name=name):
                without, foreign, other = (copy.deepcopy(load(name)) for _ in range(3))
                drop_ids(without["extension"])
                self.assertIn("trigger_design.td9_evidence_missing", problems(without, sources))
                foreign["extension"]["graph"]["evidence_ids"] = ["arxiv:0000.00000"]
                self.assertEqual(problems(foreign, sources), ["source"])
                other["status"] = ["synthetic", "unvalidated"]
                self.assertIn("status", problems(other, sources))

    def test_a_dropped_construct_is_seen(self):
        """Each edit removes one construct from a file that must use it."""
        edits = {
            "G1": ("collider_two_level", lambda e: [s.update(budget="not-applicable") for s in e["graph"]["stages"]]),
            "G2": ("neutrino_telescope", lambda e: [s.pop("after", None) for s in e["graph"]["stages"]]),
            "G3": ("lartpc_burst", lambda e: [p.update({"class": "event"}) for p in e["paths"]]),
            "G4": ("anomaly_score_path", lambda e: e["objective"].update(family="single-signal")),
            "G5": ("self_triggered_xenon", lambda e: [p.update(method="unknown") for p in e["efficiency_plan"]]),
            "G6": ("space_spectrometer", lambda e: e["prescale_columns"].__delitem__(slice(1, None))),
            "G7": ("low_multiplicity_ee", lambda e: [b.pop("combination", None) for b in e["offline_binding"]]),
            "G8": ("anomaly_score_path", lambda e: e.update(mode="new")),
            "G9": ("software_trigger_with_buffer", lambda e: [s.update(event_content="all") for s in e["graph"]["streams"]]),
        }
        self.assertEqual(len(edits), 9)
        for construct, (name, edit) in edits.items():
            with self.subTest(construct=construct):
                ext = load(name)["extension"]
                before = constructs(ext)
                edit(ext)
                self.assertEqual(before - constructs(ext), {construct})

    def test_a_construct_needs_its_content(self):
        """Columns with the same prescales are no G6; an independence statement of another path is no G7."""
        ext = load("collider_two_level")["extension"]
        for column in ext["prescale_columns"]:
            column["prescales"] = dict(ext["prescale_columns"][0]["prescales"])
        self.assertNotIn("G6", constructs(ext))
        ext = load("low_multiplicity_ee")["extension"]
        for binding in ext["offline_binding"]:
            binding["paths"] = ["cdc_track_reference"]
        self.assertNotIn("G7", constructs(ext))


if __name__ == "__main__":
    unittest.main()
