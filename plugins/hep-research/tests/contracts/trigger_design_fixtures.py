#!/usr/bin/env python3
"""SYNTHETIC trigger-design fixtures (contracts 3.40.0, rules TD0 to TD13 of contracts/trigger_design.py). Every number is
a placeholder chosen so that the totals can be added up by hand; none is an experiment's.

trigger_design() is the design that passes every rule. VALID, INVALID, UNRESOLVED and WARNING hold one-defect variants for
the single-file rules; tests/contracts/make_fixtures.py writes them to contracts/fixtures/artifacts/. PROJECT_CASES holds
the project-level cases, each a small project folder with the files the design names.

Usage: python3 tests/contracts/trigger_design_fixtures.py   (rewrites contracts/fixtures/trigger_design/)
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from contracts import CONTRACTS_VERSION  # noqa: E402
OUT = ROOT / "contracts" / "fixtures" / "trigger_design"
SYN = "SYNTHETIC structural fixture; values are placeholders, not physics"
FILES = ("bias_check.json", "turn_on_fit.json", "independence_test.json", "pareto.json", "samples_a.json", "samples_b.json")
CAPABILITY = "measurement:trigger-design-v1"


def file_ref(name: str, digest: str = "") -> dict:
    """{ref, sha256}; without a digest, a placeholder that differs from file to file."""
    return {"ref": f"files/{name}", "sha256": digest or hashlib.sha256(name.encode()).hexdigest()}


def threshold(variable: str, value: float, unit: str = "GeV") -> dict:
    return {"op": "threshold", "variable": variable, "comparison": ">=", "value": value, "unit": unit}


def accidentals(**extra) -> dict:
    return {"rate_hz": 0.6, "treatment": "leading-order-formula", "window_convention": "first-hit-opens-window",
            "window_s": 1e-7, "retriggering": False, "validity_variable": 0.004, "within_validity": True,
            "relative_bound": 0.008, **extra}


def independence(refs=file_ref) -> dict:
    return {"assumption": "channels fire independently", "test": {"method": "delayed-windows", "result": 0.01, "uncertainty": 0.02,
                                                                  "file": refs("independence_test.json")}}


def rates(column: str, factor: float, tables: bool = True) -> dict:
    """Rates of one prescale column: factor 1 gives 1000 Hz after the hardware stage and 100 Hz after the software stage
    (1e6 and 1.1e5 B/s; the 10 Hz pattern of the software stage is written to two streams)."""
    def pattern(paths, rate, *streams):
        split = {"stream_bandwidth_Bps": dict.fromkeys(streams, 1000.0 * rate * factor)} if streams else {}
        return {"paths": paths, "rate_hz": rate * factor, "bandwidth_Bps": 1000.0 * rate * factor * (len(streams) or 1), **split}
    hardware = {"stage": "hardware", "or_rate_hz": 1000.0 * factor, "or_rate_uncertainty_hz": 10.0 * factor,
                "bandwidth_Bps": 1.0e6 * factor, "bandwidth_uncertainty_Bps": 1.0e4 * factor,
                "usage": {"latency_s": 3e-6},
                "pattern_table": {"prescale_state": "after-prescale", "patterns": [
                    pattern(["hw_muon"], 900.0), pattern(["hw_coincidence"], 80.0), pattern(["hw_random"], 10.0),
                    pattern(["hw_muon", "hw_coincidence"], 10.0)]}}
    software = {"stage": "software", "or_rate_hz": 100.0 * factor, "or_rate_uncertainty_hz": 1.0 * factor,
                "bandwidth_Bps": 1.1e5 * factor, "bandwidth_uncertainty_Bps": 1.1e3 * factor,
                "usage": {"input_rate_hz": 1000.0 * factor, "cpu_s_per_event": 0.015},
                "paths": [{"path": "sw_muon", "rate_hz": 90.0 * factor, "uncertainty_hz": 0.9, "unique_rate_hz": 60.0 * factor, "unique_uncertainty_hz": 0.6},
                          {"path": "sw_muon_tight", "rate_hz": 20.0 * factor, "uncertainty_hz": 0.2, "unique_rate_hz": 0.0,
                           "unique_uncertainty_hz": 0.1}],
                "pattern_table": {"prescale_state": "after-prescale", "patterns": [
                    pattern(["sw_muon"], 60.0), pattern(["sw_muon", "sw_muon_tight"], 20.0), pattern(["sw_muon_loose"], 8.0),
                    pattern(["sw_jet"], 2.0), pattern(["sw_muon", "sw_muon_loose"], 10.0, "main", "monitor"), pattern([], 900.0)]}}
    if not tables:
        for stage in (hardware, software):
            del stage["pattern_table"]
    return {"column": column, "stages": [hardware, software]}


def live_time(factor: float) -> list:
    return [{"stage": "hardware", "condition_bin": "low", "input_rate_hz": 1000.0 * factor},
            {"stage": "hardware", "condition_bin": "high", "input_rate_hz": 2000.0 * factor}]


def curve(plateau: float = 0.95) -> list:
    """Turn-on: 0 at 10, half the plateau at 25, the plateau from 30 to 200."""
    return [{"x": x, "efficiency": e} for x, e in ((10.0, 0.0), (25.0, 0.5 * plateau), (30.0, plateau), (200.0, plateau))]


def extension(refs=file_ref) -> dict:
    """The passing design. refs(name) gives the {ref, sha256} of a named file."""
    done = {"status": "done", "method": "comparison with the randomly triggered sample",
            "result": {"difference": 0.001, "uncertainty": 0.002}, "file": refs("bias_check.json")}

    def sizing(**extra):
        return {"samples": ["sample_a"], "prescale": 1, "weight_inflation": 1.0, "bins": [
            {"bin": "all", "target_sigma": 0.005, "efficiency": 0.95, "signal_probes": 1.0e4, "required_reference_events": 5000}], **extra}
    return {
        "schema": "trigger-design/1", "mode": "new",
        "conditions": {"variables": [{"name": "instantaneous_intensity", "unit": "arbitrary", "low": 0.0, "high": 20.0}],
                       "bins": [{"id": "low", "intervals": {"instantaneous_intensity": {"low": 0.0, "high": 10.0}}, "wall_clock_s": 1.0e6},
                                {"id": "high", "intervals": {"instantaneous_intensity": {"low": 10.0, "high": 20.0}}, "wall_clock_s": 1.0e6}]},
        "prescale_columns": [
            {"id": "low_intensity", "intervals": {"instantaneous_intensity": {"low": 0.0, "high": 10.0}}, "prescales": {"sw_muon_loose": 10}},
            {"id": "high_intensity", "intervals": {"instantaneous_intensity": {"low": 10.0, "high": 20.0}}, "prescales": {"sw_muon_loose": 20}}],
        "graph": {"stages": [
            {"id": "front_end", "kind": "front-end-self-trigger", "budget": "not-applicable", "dead_time": {"model": "none"},
             "unreduced_sample": {"kind": "random-trigger", "fraction": 0.01, "sizing_plan": "coincidence_injection"}},
            {"id": "hardware", "kind": "hardware", "after": ["front_end"],
             "inputs": [{"name": "muon segments", "kind": "primitive", "online_resolution": "coarse"}],
             "budget": {"headroom": 0.2, "rate_hz": 3000.0, "bandwidth_Bps": 3.0e6, "latency_s": 4e-6},
             "dead_time": {"model": "non-paralyzable", "tau_s": 1e-5, "live_fraction_target": 0.95}},
            {"id": "software", "kind": "software", "after": ["hardware"], "dead_time": {"model": "none"},
             "budget": {"headroom": 0.2, "rate_hz": 300.0, "bandwidth_Bps": 3.5e5, "cpu_s_per_event": 0.03, "farm_cores": 50.0}}],
            "streams": [{"id": "main", "event_content": "full event", "event_size_bytes": 1000.0},
                        {"id": "monitor", "event_content": "reduced event", "event_size_bytes": 1000.0}]},
        "paths": [
            {"id": "hw_muon", "stage": "hardware", "class": "event", "role": "physics", "prescale": 1, "logic": threshold("online_muon_pt", 20.0),
             "probed_variables": ["online_muon_pt"]},
            {"id": "hw_coincidence", "stage": "hardware", "class": "time-window-multiplicity", "role": "physics", "prescale": 1, "streams": ["main"],
             "logic": {"op": "k-of-n", "k": 2, "n": 8, "window_s": 1e-7, "cut_variables": ["time_difference"], "accidentals": accidentals(),
                       "channel_independence": independence(refs)}, "probed_variables": ["time_difference"]},
            {"id": "hw_random", "stage": "hardware", "class": "periodic-random", "role": "unbiased", "prescale": 1, "streams": ["monitor"],
             "logic": {"op": "random", "rate_hz": 10.0}, "budget_share": 0.01},
            {"id": "sw_muon", "stage": "software", "class": "event", "role": "physics", "prescale": 1, "seeds": ["hw_muon"], "streams": ["main"],
             "logic": threshold("online_muon_pt", 24.0), "probed_variables": ["online_muon_pt"]},
            {"id": "sw_muon_tight", "stage": "software", "class": "event", "role": "physics", "prescale": 1, "seeds": ["hw_muon"], "streams": ["main"],
             "logic": threshold("online_muon_pt", 28.0), "probed_variables": ["online_muon_pt"]},
            {"id": "sw_muon_loose", "stage": "software", "class": "event", "role": "reference", "seeds": ["hw_muon"], "streams": ["monitor"],
             "logic": threshold("online_muon_pt", 10.0), "budget_share": 0.3},
            {"id": "sw_jet", "stage": "software", "class": "event", "role": "reference", "prescale": 1, "seeds": ["hw_random"], "streams": ["monitor"],
             "logic": threshold("online_jet_et", 100.0), "budget_share": 0.02}],
        "samples": [
            {"id": "sample_a", "origin": "data", "roles": ["rate", "optimization", "reference-sizing", "online-input"], "file": refs("samples_a.json"),
             "release_id": "release-1", "observables_read": [{"variable": "cos_theta", "low": -1.0, "high": 0.5}], "regions_read": ["control"]},
            {"id": "sample_b", "origin": "data", "roles": ["evaluation"], "file": refs("samples_b.json"),
             "release_id": "release-2", "observables_read": [{"variable": "cos_theta", "low": -1.0, "high": 0.5}], "regions_read": ["control"]}],
        "rate_estimate": {"source_class": "enhanced-bias-weighted", "samples": ["sample_a"],
                          "extrapolation": {"form": "none: measured in every column", "relative_uncertainty": 0.0},
                          "columns": [rates("low_intensity", 1.0), rates("high_intensity", 2.0)], "live_time": live_time(1.0)},
        "efficiency_plan": [
            {"id": "muon_orthogonal", "path": "sw_muon", "method": "orthogonal-reference", "reference_path": "sw_jet",
             "both_fired_rule": "counted once, in the reference sample", "bias_check": copy.deepcopy(done), "sizing": sizing()},
            {"id": "tight_bootstrap", "path": "sw_muon_tight", "method": "bootstrap", "reference_path": "sw_muon_loose",
             "chain": {"variable": "online_muon_pt", "nested": True}, "both_fired_rule": "counted once, in the reference sample",
             "bias_check": copy.deepcopy(done),
             "sizing": {"samples": ["sample_a"], "prescale": 20, "weight_inflation": 1.0, "bins": [{"bin": "all", "target_sigma": 0.005, "efficiency": 0.9, "signal_probes": 4.0e5}]}},
            {"id": "hardware_tag_and_probe", "path": "hw_muon", "method": "tag-and-probe", "reference_path": "hw_muon",
             "tag_and_probe": {"tag": "tight muon matched to hw_muon", "probe": "second muon of the pair", "event_fired_by": "tag"},
             "bias_check": copy.deepcopy(done),
             "sizing": {"samples": ["sample_a"], "prescale": 1, "weight_inflation": 1.0, "background_estimate": "sideband", "sideband_width_ratio": 2.0,
                        "bins": [{"bin": "all", "target_sigma": 0.0035, "efficiency": 0.95, "signal_probes": 1.0e4,
                                  "background_pass": 500.0, "background_fail": 500.0}]}},
            {"id": "coincidence_injection", "path": "hw_coincidence", "method": "waveform-injection",
             "injection": {"what": "recorded pulse shape", "where": "front-end input", "rate_hz": 1.0},
             "bias_check": copy.deepcopy(done),
             "sizing": {"samples": "not-applicable", "unreduced_fraction": 0.01,
                        "bins": [{"bin": "all", "target_sigma": 0.005, "efficiency": 0.9, "signal_probes": 1.0e6}]}},
            {"id": "coincidence_unbiased", "path": "hw_coincidence", "method": "unbiased-stream", "reference_path": "hw_random",
             "both_fired_rule": "counted once, in the reference sample", "bias_check": copy.deepcopy(done), "sizing": sizing()}],
        "offline_binding": [
            {"id": "muon_pt", "variable": "offline_muon_pt", "unit": "GeV", "trigger_variables": ["online_muon_pt"], "paths": ["hw_muon", "sw_muon"],
             "analysis_range": {"low": 10.0, "high": 200.0}, "cut": {"low": 32.0},
             "turn_on": {"model": refs("turn_on_fit.json"), "bins": [{"bin": "central", "curve": curve()}, {"bin": "forward", "curve": curve(0.9)}]},
             "plateau_threshold": {"value": 30.0, "margin": 1.0}, "object_multiplicity": 2,
             "combination": {"built_from": "per-object-factors", "independence_assumption": "the two muons fire independently",
                             "independence_test": refs("independence_test.json")}},
            {"id": "time_difference", "variable": "offline_time_difference", "unit": "s", "trigger_variables": ["time_difference"],
             "paths": ["hw_coincidence"], "turn_on_applied": True, "shape_uncertainty": 0.01, "object_multiplicity": 1},
            {"id": "muon_pt_tight", "variable": "offline_muon_pt", "unit": "GeV", "trigger_variables": ["online_muon_pt"], "paths": ["sw_muon_tight"],
             "analysis_range": {"low": 10.0, "high": 200.0}, "cut": {"low": 38.0}, "object_multiplicity": 1,
             "turn_on": {"model": refs("turn_on_fit.json"), "bins": [{"bin": "all", "curve": [
                 {"x": x, "efficiency": e} for x, e in ((10.0, 0.0), (29.0, 0.45), (36.0, 0.9), (200.0, 0.9))]}]},
             "plateau_threshold": {"value": 36.0, "margin": 1.0}}],
        "objective": {"family": "single-signal", "figure_of_merit": "yield", "signals": [{"id": "signal", "weight": 1.0}],
                      "live_fraction": {"included": True, "evaluation": "summed-over-condition-bins", "rate": "input-rate", "time": "wall-clock",
                                        "within_bin_term": 0.0005},
                      "registration": {"ref": "decisions/objective.json", "sha256": "0" * 64}},
        "optimization": {"search_space": [{"name": "sw_muon threshold", "kind": "continuous", "low": 20.0, "high": 30.0}], "method": "grid",
                         "evaluations": 11, "optimization_samples": ["sample_a"], "evaluation_samples": ["sample_b"],
                         "search_run": {"ref": "artifacts/search_run.json", "sha256": "0" * 64}, "pareto_file": refs("pareto.json"),
                         "selection_rule": "largest yield within every budget", "optimism": {"value": 0.01, "uncertainty": 0.005},
                         "flatness": {"description": "yield 1 GeV from the optimum, relative to the optimum", "value": 0.99},
                         "figure_of_merit_value": 1.0, "figure_of_merit_uncertainty": 0.01},
        "online_inputs": {"data_model_agreement": [{"input": "online_muon_pt", "sample": "sample_a", "statistic": "Kolmogorov distance",
                                                    "value": 0.01, "uncertainty": 0.01, "file": refs("bias_check.json")}],
                          "emulator_agreement": [{"path": "sw_muon", "agreeing_events": 999, "events": 1000, "file": refs("bias_check.json")}]},
        "robustness": [
            {"id": "rate_up", "description": "all rates 10 percent higher", "must_hold": True,
             "columns": [rates("low_intensity", 1.1, tables=False), rates("high_intensity", 2.2, tables=False)], "live_time": live_time(1.1),
             "targets": [{"name": "signal efficiency", "value": 0.8, "minimum": 0.7}]}],
        "exposure_record": {"ref": "records/exposure.json", "sha256": "0" * 64}}


def open_places(node, place: str = "$.extension") -> list:
    """The full path of every 'unknown' of an extension."""
    if node == "unknown":
        return [place]
    pairs = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    return [p for key, child in pairs for p in open_places(child, f"{place}[{key}]" if isinstance(node, list) else f"{place}.{key}")]


def list_open(doc: dict) -> dict:
    """Replaces each entry of unresolved_inputs that is only the name of a field by the full paths of the unknown fields of this name."""
    named = {re.sub(r"(\[\d+\])+$", "", p).rsplit(".", 1)[-1]: [] for p in open_places(doc["extension"])}
    for p in open_places(doc["extension"]):
        named[re.sub(r"(\[\d+\])+$", "", p).rsplit(".", 1)[-1]].append(p)
    doc["unresolved_inputs"] = [p for entry in doc["unresolved_inputs"] for p in named.get(entry, [entry])]
    return doc


def trigger_design(mutate=None, status=("synthetic", "unvalidated"), unresolved=()) -> dict:
    """The passing trigger-design; mutate(document, extension) edits it in place to make one defect. An open input may be listed by the
    name of its field: list_open() writes the full paths."""
    doc = {"contract_version": CONTRACTS_VERSION, "artifact_id": "fixture-synthetic-trigger-design", "artifact_type": "trigger-design",
           "objective": SYN, "bindings": {"experiments": [], "theory": []},
           "versions": {"plugin": "0.89.0", "contracts": CONTRACTS_VERSION, "profiles": {}},
           "provenance": {"producer_skill": "hep-measurement", "created": "2026-12-25", "evidence_ids": []},
           "inputs": [], "outputs": [], "status": list(status), "unresolved_inputs": list(unresolved), "extension": extension()}
    if mutate:
        mutate(doc, doc["extension"])
    return list_open(doc)


def by_id(rows: list, name: str) -> dict:
    return next(r for r in rows if r["id"] == name)


def path(ext: dict, name: str) -> dict:
    return by_id(ext["paths"], name)


def stage(ext: dict, name: str) -> dict:
    return by_id(ext["graph"]["stages"], name)


def plan(ext: dict, name: str) -> dict:
    return by_id(ext["efficiency_plan"], name)


def rate_entry(ext: dict, column: int = 0, index: int = 1) -> dict:
    return ext["rate_estimate"]["columns"][column]["stages"][index]


def illustrative(doc: dict, ext: dict) -> None:
    """A structure-only encoding of a published menu: the graph, the paths and what they cost, with their evidence."""
    doc["status"] = ["illustrative"]
    for key in ("samples", "rate_estimate", "efficiency_plan", "offline_binding", "objective", "optimization", "online_inputs",
                "robustness", "exposure_record"):
        del ext[key]
    for block in (ext["conditions"], ext["graph"], *ext["prescale_columns"], *ext["paths"]):
        block["evidence_ids"] = ["arxiv:2610.00001"]


def silent(*paths: str) -> list:
    """The patterns of paths that never fired alone: a table names every path of its stage."""
    return [{"paths": [p], "rate_hz": 0.0, "bandwidth_Bps": 0.0} for p in paths]


def raw_bits(model: str):
    """The software stage of the first column as raw bits: 800 Hz of sw_muon_loose alone at prescale 10 give 80 Hz; the
    two-path pattern writes to two streams."""
    def edit(_doc: dict, ext: dict) -> None:
        entry = rate_entry(ext)
        entry["pattern_table"] = {"prescale_state": "raw", "prescale_model": model, "patterns": [
            {"paths": ["sw_muon"], "rate_hz": 50.0, "bandwidth_Bps": 5.0e4},
            {"paths": ["sw_muon_loose"], "rate_hz": 800.0, "bandwidth_Bps": 8.0e5},
            {"paths": ["sw_muon", "sw_muon_loose"], "rate_hz": 20.0, "bandwidth_Bps": 4.0e4,
             "stream_bandwidth_Bps": {"main": 2.0e4, "monitor": 2.0e4}},
            *silent("sw_muon_tight", "sw_jet")]}
        entry.update(or_rate_hz=150.0, bandwidth_Bps=1.52e5, paths=[
            {"path": "sw_muon", "rate_hz": 70.0, "uncertainty_hz": 0.7, "unique_rate_hz": 68.0, "unique_uncertainty_hz": 0.7},
            {"path": "sw_muon_loose", "rate_hz": 82.0, "uncertainty_hz": 0.8, "unique_rate_hz": 80.0, "unique_uncertainty_hz": 0.8}])
    return edit


def two_prescales(model: str, total: float):
    """One raw pattern of 100 Hz with prescales 2 and 5: 60 Hz with independent counters, 50 Hz when they are coherent."""
    def edit(_doc: dict, ext: dict) -> None:
        for column in ext["prescale_columns"]:
            column["prescales"].update(sw_muon=2, sw_muon_tight=5)
        rate_entry(ext).update(paths=[], or_rate_hz=total, bandwidth_Bps=1000.0 * total, pattern_table={
            "prescale_state": "raw", "prescale_model": model,
            "patterns": [{"paths": ["sw_muon", "sw_muon_tight"], "rate_hz": 100.0, "bandwidth_Bps": 1.0e5},
                         *silent("sw_muon_loose", "sw_jet")]})
    return edit


def incremental(_doc: dict, ext: dict) -> None:
    """sw_muon_tight is the new path of an otherwise fixed menu."""
    ext.update(mode="incremental", existing_menu={"name": "menu 1", "paths": [p["id"] for p in ext["paths"] if p["id"] != "sw_muon_tight"]})
    for column in ext["rate_estimate"]["columns"]:
        for entry in column["stages"]:
            entry["bandwidth_taken_from_existing_Bps"] = 0.0


def veto(_doc: dict, ext: dict) -> None:
    """hw_coincidence becomes a coincidence with a veto, with an exact accidental rate outside the formula's validity."""
    path(ext, "hw_coincidence")["logic"] = {
        "op": "coincidence-veto", "terms": [
            {"op": "external", "signal": f"counter {x}", "cut_variables": ["time_difference"]} for x in "AB"],
        "veto": {"op": "external", "signal": "counter C", "cut_variables": []}, "window_s": 1e-7, "random_veto_loss": 0.001, "veto_self_inefficiency": 0.002,
        "accidentals": accidentals(treatment="exact", validity_variable=0.05, within_validity=False, relative_bound=0.0),
        "channel_independence": independence()}


def simulated(doc: dict, ext: dict) -> None:
    doc["status"].append("provisional")
    ext["rate_estimate"]["source_class"] = "simulation"
    ext["samples"][0]["origin"] = "simulation"


def wide_plateau(_doc: dict, ext: dict) -> None:
    ext["offline_binding"][0].update(delta_plateau=0.05, delta_plateau_reason="few events above the turn-on", shape_uncertainty=0.02)
    ext["offline_binding"][0]["cut"]["low"] = 31.0


def cross_fitted(_doc: dict, ext: dict) -> None:
    ext["optimization"].update(evaluation_samples=["sample_a"], cross_fitting={"folds": 5, "minimum_effective_size": 100.0, "effective_size": 400.0})
    ext["samples"][0]["roles"].append("evaluation")
    ext["samples"].pop()                                  # sample_b, which no block names any more


def sized_by_column(*rows: tuple, target: float = 0.003):
    """The reference sw_jet with prescale 10 and 100 in the two columns; muon_orthogonal sized column by column. rows:
    (column, prescale, signal probes). 1e5 probes in each column give 11000 kept probes and sigma 0.0021."""
    def edit(_doc: dict, ext: dict) -> None:
        for column, prescale in zip(ext["prescale_columns"], (10, 100)):
            column["prescales"]["sw_jet"] = prescale
        sizing = plan(ext, "muon_orthogonal")["sizing"]
        del sizing["prescale"], sizing["bins"][0]["signal_probes"]
        sizing["bins"][0].update(target_sigma=target, columns=[
            {"column": c, "prescale": d, "signal_probes": n} for c, d, n in rows])
    return edit


BOTH_COLUMNS = (("low_intensity", 10, 1.0e5), ("high_intensity", 100, 1.0e5))


def complete(doc: dict, ext: dict) -> None:
    """Every field of the schema that the passing design leaves out, once (test_trigger_design_omissions.py)."""
    incremental(doc, ext)
    ext["existing_menu"]["paths"].append("sw_score")
    ext["conditions"]["variables"].append({"name": "season", "values": ["summer", "winter"]})
    ext["conditions"]["bins"][0]["intervals"]["season"] = {"values": ["summer", "winter"]}
    for column, share in zip(ext["prescale_columns"], (0.1, 0.05)):
        column["kept_shares"] = {"sw_muon_loose": share}
    stage(ext, "hardware")["budget"].update(buffer_s=1.0, buffer_bytes=1.0e6, storage_or_downlink_Bps=2.5e6, verdict="ignored",
                                            averaged_over_columns=["storage_or_downlink_Bps"])  # the mean is 1.65e6 B/s at most, 2e6 are allowed
    stage(ext, "software")["budget"].update(threads_per_core=2.0, farm_cores=25.0)
    stage(ext, "hardware")["dead_time"] = {"model": "simulated", "live_fraction_target": 0.95}
    stage(ext, "software")["streaming"] = False
    sample = stage(ext, "front_end")["unreduced_sample"]
    sample["columns"] = [{"column": c["id"], "fraction": sample["fraction"]} for c in ext["prescale_columns"]]
    del sample["fraction"]
    ext["paths"].append({
        "id": "sw_score", "stage": "software", "class": "score", "role": "monitoring", "seeds": ["hw_muon"], "prescale": 2, "streams": ["monitor"],
        "logic": {"op": "or", "terms": [
            {"op": "score", "variable": "network_score", "comparison": ">=", "value": 0.5},
            {"op": "window-multiplicity", "minimum_multiplicity": 5, "window_s": 1e-6, "cut_variables": ["hit_count"],
             "accidentals": {"rate_hz": 0.1, "treatment": "simulated", "window_convention": "sliding-window"},
             "channel_independence": {"assumption": "Poisson hits", "test": {
                 "method": "control-count", "result": 1.02, "uncertainty": 0.03, "file": file_ref("control_count.json")}}}]},
        "score": {"model": "network 1", "working_point": 0.5, "rate_stability_check": "rate against intensity"}})
    ext["rate_estimate"]["declared_rounding"] = 1e-9
    for block in (ext["rate_estimate"], *ext["robustness"]):
        for column in block["columns"]:
            column["source_class"] = "enhanced-bias-weighted"
            column["stages"][0]["usage"].update(buffer_s=0.5, buffer_bytes=5.0e5, storage_or_downlink_Bps=column["stages"][0]["bandwidth_Bps"])
            software = column["stages"][1]
            software["overlap_matrix"] = [[1.0, 0.2], [0.2, 1.0]]
            if "pattern_table" in software:
                software["pattern_table"]["patterns"] += silent("sw_score")
            for row in software["paths"]:
                row.update(bandwidth_Bps=1000.0 * row["rate_hz"])
        for row in block["live_time"]:
            row["live_fraction"] = 0.96
    ext["robustness"][0]["verdict"] = "ignored"
    plan(ext, "tight_bootstrap")["chain"].update(nested=False, non_nested_term={"value": 0.01, "uncertainty": 0.001})
    path(ext, "hw_random")["purpose"] = "efficiency"
    path(ext, "sw_jet").update(seeds=[], subsystems=["calorimeter"])  # the analysis takes it with the random trigger only
    path(ext, "sw_muon")["subsystems"] = ["muon_chambers"]
    plan(ext, "muon_orthogonal").update(method="subsystem-orthogonal", required_seeds={"sw_jet": ["hw_random"], "sw_muon": ["hw_muon"]})
    binding(ext)["required_seeds"] = {"sw_muon": ["hw_muon"]}
    ext["efficiency_plan"] += [
        {**copy.deepcopy(plan(ext, "tight_bootstrap")), "id": "tight_from_looser", "method": "unbiased-stream",
         "implied_reference": {"inefficiency": 0.01, "uncertainty": 0.002}},
        {**copy.deepcopy(plan(ext, "coincidence_injection")), "id": "coincidence_simulation", "method": "simulation",
         "result": {"value": 0.9, "uncertainty": 0.004, "process": "signal"}}]
    del plan(ext, "tight_from_looser")["chain"], plan(ext, "coincidence_simulation")["injection"]
    plan(ext, "coincidence_simulation")["bias_check"]["samples"] = ["sample_b"]
    plan(ext, "coincidence_unbiased")["combination"] = {"built_from": "event-level-measurement"}
    sizing = plan(ext, "hardware_tag_and_probe")["sizing"]
    del sizing["prescale"], sizing["sideband_width_ratio"], sizing["bins"][0]["signal_probes"]
    del sizing["bins"][0]["background_pass"], sizing["bins"][0]["background_fail"]
    sizing["background_estimate"] = "fitted"
    sizing["bins"][0].update(fitted_background_variance=1e-7, columns=[
        {"column": c["id"], "unreduced_fraction": 1.0, "signal_probes": 5000.0, "background_pass": 250.0, "background_fail": 250.0}
        for c in ext["prescale_columns"]])
    binding(ext).update(cut={"low": 32.0, "high": 180.0}, plateau_end={"value": 190.0, "margin": 5.0}, trigger_matching="within a cone")
    ext["objective"].update(family="multi-signal", aggregation="weighted", evaluator=file_ref("evaluator.json"))
    ext["optimization"].update(method="other", method_description="gradient search with restarts")
    ext["optimization"]["search_space"].append({"name": "isolation", "kind": "categorical", "values": ["loose", "tight"]})
    ext["experiment_fields"] = {"synthetic:operator": "night shift"}


def drop(table, key: str):
    """A mutation that deletes key from table(extension)."""
    return lambda _doc, ext: table(ext).pop(key)


def switched_off(name: str, *columns: int):
    """Switch a software path that never fires with another one off in these columns, and take its rate out of the tables."""
    def edit(_doc: dict, ext: dict) -> None:
        for i in columns:
            ext["prescale_columns"][i]["prescales"][name] = 0
            entry = rate_entry(ext, i)
            (row,) = [p for p in entry["pattern_table"]["patterns"] if name in p["paths"]]
            entry["pattern_table"]["patterns"].remove(row)
            entry["or_rate_hz"] -= row["rate_hz"]
            entry["bandwidth_Bps"] -= row["bandwidth_Bps"]
    return edit


def put(table, **values):
    """A mutation that updates table(extension) with values."""
    return lambda _doc, ext: table(ext).update(values)


def binding(ext: dict) -> dict:
    return ext["offline_binding"][0]


def all_of(*edits):
    def edit(doc: dict, ext: dict) -> None:
        for e in edits:
            e(doc, ext)
    return edit


VALID = {
    "trigger_design": trigger_design(),
    "trigger_design_illustrative": trigger_design(illustrative),
    "trigger_design_incremental": trigger_design(incremental),
    "trigger_design_raw_bits_independent": trigger_design(raw_bits("independent-random")),
    "trigger_design_raw_bits_coherent": trigger_design(two_prescales("coherent", 50.0)),
    "trigger_design_raw_bits_two_prescales": trigger_design(two_prescales("independent-random", 60.0)),
    "trigger_design_coincidence_veto": trigger_design(veto),
    "trigger_design_provisional": trigger_design(simulated),
    "trigger_design_wide_plateau_with_reason": trigger_design(wide_plateau),
    "trigger_design_cross_fitting": trigger_design(cross_fitted),
    "trigger_design_sized_by_column": trigger_design(sized_by_column(*BOTH_COLUMNS)),
    "trigger_design_complete": trigger_design(complete),
}

CODE = "trigger_design."
# name after "trigger_design_" -> (mutation, codes); one defect each
SINGLE_FILE = {
    "td0_duplicate_id": (lambda _d, e: e["paths"].append(copy.deepcopy(path(e, "sw_jet"))), [CODE + "td0_duplicate_id"]),
    "td0_unresolved_seed": (put(lambda e: path(e, "sw_muon"), seeds=["hw_absent"]), [CODE + "td0_unresolved_id"]),
    "td0_stage_cycle": (put(lambda e: stage(e, "front_end"), after=["software"]), [CODE + "td0_cycle"]),
    "td0_seed_cycle": (put(lambda e: path(e, "hw_muon"), seeds=["sw_muon"]), [CODE + "td0_cycle"]),
    "td0_no_output_stream": (drop(lambda e: path(e, "hw_coincidence"), "streams"), [CODE + "td0_no_output_stream"]),
    "td0_column_gap": (put(lambda e: e["prescale_columns"][1]["intervals"]["instantaneous_intensity"], low=11.0), [CODE + "td0_condition_gap"]),
    "td0_column_overlap": (put(lambda e: e["prescale_columns"][1]["intervals"]["instantaneous_intensity"], low=9.0), [CODE + "td0_condition_overlap"]),
    "td0_logic_incomplete": (drop(lambda e: path(e, "sw_jet")["logic"], "value"), [CODE + "td0_logic_incomplete"]),
    "td0_incremental_without_menu": (lambda _d, e: e.update(mode="incremental"), [CODE + "td0_existing_menu_missing"]),
    "td0_repeated_column": (lambda _d, e: e["rate_estimate"]["columns"].insert(0, rates("low_intensity", 10.0)), [CODE + "td0_repeated_row"]),
    "td0_repeated_live_time": (lambda _d, e: e["rate_estimate"]["live_time"].insert(
        0, {"stage": "hardware", "condition_bin": "high", "input_rate_hz": 1.0e7}), [CODE + "td0_repeated_row"]),
    "td0_illustrative_stage_cycle": (all_of(illustrative, put(lambda e: stage(e, "front_end"), after=["software"])), [CODE + "td0_cycle"]),
    "td1_plan_missing": (lambda _d, e: e["efficiency_plan"].remove(plan(e, "muon_orthogonal")), [CODE + "td1_plan_missing"]),
    "td1_reference_cuts_probed_variable": (lambda _d, e: plan(e, "muon_orthogonal").update(
        reference_path="sw_muon_loose", sizing=copy.deepcopy(plan(e, "tight_bootstrap")["sizing"])),
                                           [CODE + "td1_reference_not_independent"]),
    "td1_reference_seed_cuts_probed_variable": (put(lambda e: path(e, "sw_jet"), seeds=["hw_muon"]), [CODE + "td1_reference_not_independent"]),
    "td1_bootstrap_not_looser": (put(lambda e: path(e, "sw_muon_loose")["logic"], value=28.0), [CODE + "td1_reference_not_looser"]),
    "td1_bootstrap_looser_than_seed_only": (all_of(
        put(lambda e: path(e, "sw_muon_loose"), logic=threshold("online_muon_pt", 30.0), seeds=["hw_muon"]),
        drop(lambda e: path(e, "sw_muon_tight"), "seeds")), [CODE + "td1_reference_not_looser", CODE + "td1_chain_not_nested"]),
    "td1_not_nested": (put(lambda e: plan(e, "tight_bootstrap")["chain"], nested=False), [CODE + "td1_non_nested_term_missing"]),
    "td1_probe_fires_event": (put(lambda e: plan(e, "hardware_tag_and_probe")["tag_and_probe"], event_fired_by="probe"), [CODE + "td1_probe_fires_event"]),
    "td1_injection_missing": (drop(lambda e: plan(e, "coincidence_injection"), "injection"), [CODE + "td1_injection_missing"]),
    "td1_bias_check_missing": (drop(lambda e: plan(e, "muon_orthogonal"), "bias_check"), [CODE + "td1_bias_check_missing"]),
    "td1_bias_check_without_result": (drop(lambda e: plan(e, "muon_orthogonal")["bias_check"], "result"), [CODE + "td1_bias_check_result_missing"]),
    "td2_zero_budget_share": (put(lambda e: path(e, "sw_jet"), budget_share=0.0), [CODE + "td2_budget_share_missing"]),
    "td2_reference_switched_off": (switched_off("sw_jet", 1), [CODE + "td2_path_switched_off"]),
    "td2_sizing_missing": (drop(lambda e: plan(e, "muon_orthogonal"), "sizing"), [CODE + "td2_sizing_missing"]),
    "td2_target_not_met": (put(lambda e: plan(e, "muon_orthogonal")["sizing"]["bins"][0], target_sigma=0.002), [CODE + "td2_target_not_met"]),
    "td2_background_ignored": (put(lambda e: plan(e, "hardware_tag_and_probe")["sizing"]["bins"][0], target_sigma=0.0025), [CODE + "td2_target_not_met"]),
    "td2_prescale_not_sized": (put(lambda e: plan(e, "tight_bootstrap")["sizing"], prescale=10), [CODE + "td2_prescale_larger_than_sized"]),
    "td2_fraction_not_kept": (all_of(lambda _d, e: plan(e, "muon_orthogonal")["sizing"].pop("prescale"),
                                     put(lambda e: plan(e, "muon_orthogonal")["sizing"], unreduced_fraction=1.0),
                                     put(lambda e: path(e, "sw_jet"), prescale=1000)), [CODE + "td2_prescale_larger_than_sized"]),
    "td2_monitoring_reference_switched_off": (all_of(put(lambda e: path(e, "sw_jet"), role="monitoring"),
                                                     switched_off("sw_jet", 1)),
                                              [CODE + "td2_path_switched_off"]),
    "td2_background_without_estimate": (drop(lambda e: plan(e, "hardware_tag_and_probe")["sizing"], "background_estimate"),
                                        [CODE + "td2_sizing_incomplete"]),
    "td2_too_few_events": (put(lambda e: plan(e, "muon_orthogonal")["sizing"]["bins"][0], required_reference_events=20000),
                           [CODE + "td2_too_few_events"]),
    "td3_rate_sum_of_paths": (put(rate_entry, or_rate_hz=130.0), [CODE + "td3_or_rate_mismatch"]),
    "td3_bandwidth_one_stream": (put(rate_entry, bandwidth_Bps=1.0e5), [CODE + "td3_bandwidth_mismatch"]),
    "td3_unique_rate": (put(lambda e: rate_entry(e)["paths"][0], unique_rate_hz=70.0), [CODE + "td3_path_rate_mismatch"]),
    "td3_prescale_models_mixed": (two_prescales("independent-random", 50.0), [CODE + "td3_or_rate_mismatch", CODE + "td3_bandwidth_mismatch"]),
    "td3_pattern_repeated": (lambda _d, e: rate_entry(e)["pattern_table"]["patterns"].append(
        {"paths": ["sw_muon"], "rate_hz": 0.0, "bandwidth_Bps": 0.0}), [CODE + "td3_pattern_repeated"]),
    "td3_stream_split_incomplete": (all_of(raw_bits("independent-random"), lambda _d, e: rate_entry(e)["pattern_table"]["patterns"][2].update(
        stream_bandwidth_Bps={"main": 4.0e4})), [CODE + "td3_table_incomplete"]),
    "td3_pattern_table_missing": (drop(rate_entry, "pattern_table"), [CODE + "td3_pattern_table_missing"]),
    "td3_illustrative_rate_mismatch": (all_of(
        lambda d, e: e.update(kept=e["rate_estimate"]), illustrative, lambda d, e: (
            e.update(rate_estimate=e.pop("kept")), e["rate_estimate"].update(evidence_ids=["arxiv:2610.00001"]), e["rate_estimate"].pop("samples"),
            rate_entry(e).update(or_rate_hz=130.0))), [CODE + "td3_or_rate_mismatch"]),
    "td4_headroom_ignored": (put(lambda e: stage(e, "software")["budget"], rate_hz=240.0), [CODE + "td4_budget_exceeded"]),
    "td4_farm_too_small": (put(lambda e: stage(e, "software")["budget"], farm_cores=35.0), [CODE + "td4_budget_exceeded"]),
    "td4_must_hold_variation": (lambda _d, e: e["robustness"][0]["columns"][1]["stages"][1].update(or_rate_hz=241.0), [CODE + "td4_budget_exceeded"]),
    "td4_column_missing": (lambda _d, e: e["rate_estimate"]["columns"].pop(), [CODE + "td4_column_missing"]),
    "td4_usage_missing": (drop(lambda e: rate_entry(e, 0, 0)["usage"], "latency_s"), [CODE + "td4_usage_missing"]),
    "td4_live_fraction": (put(lambda e: stage(e, "hardware")["dead_time"], live_fraction_target=0.985), [CODE + "td4_live_fraction_below_target"]),
    "td4_target_not_met": (lambda _d, e: e["robustness"][0]["targets"][0].update(value=0.6), [CODE + "td4_target_not_met"]),
    "td5_off_plateau_low": (all_of(put(lambda e: binding(e)["cut"], low=26.0), drop(binding, "plateau_threshold")), [CODE + "td5_off_plateau"]),
    "td5_efficiency_falls_at_high_end": (lambda _d, e: binding(e)["turn_on"]["bins"][1]["curve"][-1].update(efficiency=0.8), [CODE + "td5_off_plateau"]),
    "td5_wide_plateau_without_reason": (put(binding, delta_plateau=0.05, shape_uncertainty=0.02), [CODE + "td5_delta_plateau_reason_missing"]),
    "td5_turn_on_applied_without_uncertainty": (put(binding, turn_on_applied=True), [CODE + "td5_shape_uncertainty_missing"]),
    "td5_margin_not_kept": (put(lambda e: binding(e)["cut"], low=30.5), [CODE + "td5_margin_not_kept"]),
    "td6_same_sample": (lambda _d, e: e["optimization"].update(evaluation_samples=["sample_a"]), [CODE + "td6_samples_not_disjoint"]),
    "td6_same_file": (lambda _d, e: e["samples"][1]["file"].update(sha256=e["samples"][0]["file"]["sha256"]), [CODE + "td6_samples_not_disjoint"]),
    "td6_measurement_sample": (lambda _d, e: e["samples"][1]["roles"].append("measurement"), [CODE + "td6_measurement_sample_used"]),
    "td6_cross_fitting_too_small": (all_of(cross_fitted, lambda _d, e: e["optimization"]["cross_fitting"].update(effective_size=50.0)),
                                    [CODE + "td6_cross_fitting_too_small"]),
    "td7_accidentals_missing": (drop(lambda e: path(e, "hw_coincidence")["logic"], "accidentals"), [CODE + "td7_statement_missing"]),
    "td7_treatment_missing": (lambda _d, e: [path(e, "hw_coincidence")["logic"]["accidentals"].pop(k) for k in ("treatment", "validity_variable")],
                              [CODE + "td7_statement_missing", CODE + "td7_validity_variable_missing"]),
    "td7_veto_losses_missing": (all_of(veto, drop(lambda e: path(e, "hw_coincidence")["logic"], "random_veto_loss")), [CODE + "td7_statement_missing"]),
    "td7_formula_outside_validity": (put(lambda e: path(e, "hw_coincidence")["logic"]["accidentals"], validity_variable=0.05,
                                         within_validity=False, relative_bound=0.1), [CODE + "td7_formula_outside_validity"]),
    "td7_validity_flag_wrong": (put(lambda e: path(e, "hw_coincidence")["logic"]["accidentals"], within_validity=False), [CODE + "td7_validity_flag_wrong"]),
    "td8_no_unreduced_sample": (drop(lambda e: stage(e, "front_end"), "unreduced_sample"), [CODE + "td8_unreduced_sample_missing"]),
    "td8_streaming_stage": (put(lambda e: stage(e, "software"), streaming=True), [CODE + "td8_unreduced_sample_missing"]),
    "td8_fraction_below_sizing": (put(lambda e: stage(e, "front_end")["unreduced_sample"], fraction=0.005), [CODE + "td8_fraction_too_small"]),
    "td9_no_evidence": (lambda d, _e: d["bindings"].update(experiments=[{"profile": "experiment:eic", "version": "0.6.2"}]),
                        [CODE + "td9_evidence_missing"]),
    "td9_illustrative_no_evidence": (all_of(illustrative, drop(lambda e: path(e, "sw_muon"), "evidence_ids")), [CODE + "td9_evidence_missing"]),
    "td10_not_provisional": (all_of(simulated, lambda d, _e: d["status"].remove("provisional")), [CODE + "td10_not_provisional"]),
    "td10_simulated_sample_other_class": (all_of(simulated, lambda _d, e: e["rate_estimate"].update(source_class="zero-bias")),
                                          [CODE + "td10_source_class_mismatch"]),
    "td11_live_fraction_left_out": (lambda _d, e: e["objective"].update(live_fraction={"included": False}), [CODE + "td11_live_fraction_missing"]),
    "td11_mean_rate": (lambda _d, e: e["objective"]["live_fraction"].update(evaluation="mean-rate"), [CODE + "td11_not_summed_over_bins"]),
    "td11_live_time_counted_twice": (lambda _d, e: e["objective"]["live_fraction"].update(time="live-time"), [CODE + "td11_live_time_counted_twice"]),
    "td12_independence_not_tested": (drop(lambda e: binding(e)["combination"], "independence_test"), [CODE + "td12_independence_not_tested"]),
    "td12_combination_missing": (drop(binding, "combination"), [CODE + "td12_combination_missing"]),
    "unknown_not_listed": (lambda _d, e: path(e, "sw_jet").update(budget_share="unknown"), [CODE + "unresolved_not_listed"]),
    "contract_too_old": (lambda d, _e: (d.update(contract_version="3.39.0"), d["versions"].update(contracts="3.39.0")), [CODE + "contract_too_old"]),
    "illustrative_observed": (all_of(illustrative, lambda d, _e: d["status"].append("observed")), ["status.conflict"]),
    "provisional_validated": (all_of(simulated, lambda d, _e: d.update(status=["provisional", "validated-in-scope"])), ["status.conflict"]),
    "validated_with_unresolved": (lambda d, e: (d.update(status=["validated-in-scope"]), plan(e, "muon_orthogonal")["bias_check"].update(status="planned")),
                                  [CODE + "validated_with_unresolved"]),
    "collider_field": (lambda _d, e: e.update(bunch_crossing_rate_hz=4.0e7), ["schema.additional"]),
}
INVALID = {f"trigger_design_{k}": (trigger_design(m), codes) for k, (m, codes) in SINGLE_FILE.items()}

# what a design leaves out is unresolved (a warning under 'illustrative'), one code each
OMITTED = {
    "td1_physics_path_without_logic": (drop(lambda e: path(e, "sw_muon"), "logic"), "td1_path_logic_not_stated"),
    "td1_reference_without_logic": (drop(lambda e: path(e, "sw_jet"), "logic"), "td1_reference_cuts_not_stated"),
    "td1_opaque_reference": (put(lambda e: path(e, "sw_jet"), logic={"op": "external", "signal": "jet trigger"}), "td1_reference_cuts_not_stated"),
    "td2_reference_without_plan": (lambda _d, e: e["efficiency_plan"].remove(plan(e, "coincidence_unbiased")), "td2_path_not_sized"),
    "td2_sizing_without_samples": (drop(lambda e: plan(e, "muon_orthogonal")["sizing"], "samples"), "td2_sizing_samples_not_stated"),
    "td4_budget_omitted": (drop(lambda e: stage(e, "software"), "budget"), "td4_budget_not_stated"),
    "td4_dead_time_omitted": (drop(lambda e: stage(e, "hardware"), "dead_time"), "td4_dead_time_not_stated"),
    "td4_robustness_omitted": (lambda _d, e: e.pop("robustness"), "td4_robustness_not_stated"),
    "td5_offline_binding_omitted": (lambda _d, e: e.pop("offline_binding"), "td5_offline_binding_not_stated"),
    "td11_objective_omitted": (lambda _d, e: e.pop("objective"), "td11_objective_not_stated"),
    "td13_rate_samples_omitted": (lambda _d, e: e["rate_estimate"].pop("samples"), "td13_rate_samples_not_stated"),
    "td13_sample_not_named": (lambda _d, e: e["samples"].append(
        {"id": "sample_c", "origin": "data", "roles": ["reference-sizing"], "release_id": "release-1"}), "td13_sample_not_named"),
}
UNRESOLVED = {f"trigger_design_{k}": (trigger_design(m), [CODE + code]) for k, (m, code) in OMITTED.items()}
UNRESOLVED.update({
    "trigger_design_bias_check_planned": (trigger_design(lambda _d, e: plan(e, "muon_orthogonal").update(
        bias_check={"status": "planned", "method": "comparison with the randomly triggered sample"})), [CODE + "td1_bias_check_not_run"]),
    "trigger_design_unknown_listed": (trigger_design(lambda _d, e: path(e, "sw_jet").update(budget_share="unknown"),
                                                     unresolved=["budget share of sw_jet: $.extension.paths[6].budget_share"]),
                                      [CODE + "input_unresolved", CODE + "td2_input_unknown"]),
})


def relaxed(*edits):
    """The passing design as 'illustrative', with evidence on every number and the given defects."""
    def edit(doc: dict, ext: dict) -> None:
        doc["status"] = ["illustrative"]
        for value in ext.values():
            for block in (value if isinstance(value, list) else [value]):
                if isinstance(block, dict) and set(block) != {"ref", "sha256"}:
                    block["evidence_ids"] = ["arxiv:2610.00001"]
        for e in edits:
            e(doc, ext)
    return edit


# one defect of every relaxed rule: a warning under 'illustrative', an error in SINGLE_FILE
RELAXED = {
    "td1_plan_missing": "td1_plan_missing", "td2_zero_budget_share": "td2_budget_share_missing", "td4_headroom_ignored": "td4_budget_exceeded",
    "td5_efficiency_falls_at_high_end": "td5_off_plateau", "td7_accidentals_missing": "td7_statement_missing",
    "td8_no_unreduced_sample": "td8_unreduced_sample_missing", "td10_simulated_sample_other_class": "td10_source_class_mismatch",
    "td11_mean_rate": "td11_not_summed_over_bins", "td12_combination_missing": "td12_combination_missing"}
WARNING = {f"trigger_design_illustrative_{k}": (trigger_design(relaxed(SINGLE_FILE[k][0], lambda d, _e: d.update(status=["illustrative"]))), [CODE + code])
           for k, code in RELAXED.items()}
WARNING["trigger_design_accidental_unknown"] = (
    trigger_design(lambda _d, e: path(e, "hw_coincidence")["logic"]["accidentals"].update(rate_hz="unknown"),
                   unresolved=["accidental rate: $.extension.paths[1].logic.accidentals.rate_hz"]), [CODE + "input_unresolved"])


# ---- project cases
def write(target: Path, doc) -> str:
    """Write a JSON document; its SHA-256."""
    target.parent.mkdir(parents=True, exist_ok=True)
    content = (json.dumps(doc, indent=1) + "\n").encode("utf-8")
    target.write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def rate_table() -> dict:
    """The two software-stage tables of the design as a trigger-rate-table/1 document."""
    entries = []
    for column, factor, prescale in (("low_intensity", 1.0, 10), ("high_intensity", 2.0, 20)):
        entry = rates(column, factor)["stages"][1]
        entries.append({"column": column, "stage": "software", "table": entry["pattern_table"], "or_rate_hz": entry["or_rate_hz"],
                        "bandwidth_Bps": entry["bandwidth_Bps"],
                        "prescales": {"sw_muon": 1, "sw_muon_tight": 1, "sw_muon_loose": prescale, "sw_jet": 1}})
    return {"schema": "trigger-rate-table/1", "table_id": "synthetic-software-stage", "status": ["synthetic"],
            "source_class": "enhanced-bias-weighted", "samples": ["sample_a"],
            "paths": {"sw_muon": ["main"], "sw_muon_tight": ["main"], "sw_muon_loose": ["monitor"], "sw_jet": ["monitor"]},
            "entries": entries, "notes": SYN}


def exposure_record() -> dict:
    return {"record_version": "1.0.0", "analysis": "synthetic-trigger", "source": {"snapshot_id": "synthetic", "sha256": "0" * 64},
            "previous_sha256": None, "entries": [
                {"seq": i, "release_id": f"release-{i}", "via": {"kind": "session", "id": "synthetic-session"}, "seen": ["control-region"],
                 "time": f"2026-11-0{i}T00:00:00Z", "actor": "synthetic actor"} for i in (1, 2)]}


def build_project(root: Path, *, design=None, table=None, exposure=None, decision=None, run=None, spec=None) -> None:
    """Write the passing project. Each argument edits one document in place before it is written and hashed:
    design(document, extension), table, exposure, decision, run and spec(document)."""
    from contracts.lineage import entries_digest
    from make_fixtures import envelope, measurement_v26
    if root.exists():
        shutil.rmtree(root)

    def edited(doc: dict, edit) -> dict:
        if edit:
            edit(doc)
        return doc
    digests = {name: write(root / "files" / name, {"note": f"{SYN}: {name}"}) for name in FILES}
    record = edited(exposure_record(), exposure)
    record_sha = write(root / "records" / "exposure.json", record)
    choice = edited({"record_version": "1.0.0", "decision_id": "objective", "analysis": "synthetic-trigger",
                     "decision": "SYNTHETIC: maximize the yield summed over condition bins", "category": "selection",
                     "actor": {"kind": "human", "id": "synthetic actor"}, "time": "2026-11-10T00:00:00Z",
                     "seen": {"through_seq": 2, "entries_sha256": entries_digest(record, 2)}, "artifacts": []}, decision)
    choice_sha = write(root / "decisions" / "objective.json", choice)
    search = envelope("computational-run", {
        "input_manifest": [{"path": "in.json", "sha256": "placeholder"}], "tools": [{"name": "python", "version": "3.13"}],
        "commands": ["placeholder"], "environment": {}, "seeds": {"search": 1}, "tolerances": {}, "exit_status": 0, "output_hashes": {}}, "hep-computing")
    search["provenance"]["created"] = "2026-11-11T00:00:00Z"
    run_sha = write(root / "artifacts" / "search_run.json", edited(search, run))
    table_sha = write(root / "files" / "rate_table.json", edited(rate_table(), table))
    doc = trigger_design()
    ext = doc["extension"] = extension(lambda name: file_ref(name, digests[name]))
    ext["objective"]["registration"]["sha256"] = choice_sha
    ext["optimization"]["search_run"]["sha256"] = run_sha
    ext["exposure_record"]["sha256"] = record_sha
    for i in (0, 1):
        rate_entry(ext, i)["pattern_table"] = file_ref("rate_table.json", table_sha)
    if design:
        design(doc, ext)
    design_sha = write(root / "artifacts" / "trigger_design.json", doc)

    def bind(document: dict, extension_: dict) -> None:
        document["required_capabilities"] = [CAPABILITY]
        document["inputs"] = [{"ref": "artifacts/trigger_design.json", "artifact_type": "trigger-design", "sha256": design_sha,
                               "status": doc["status"]}]
        extension_["trigger_design_ref"] = "artifacts/trigger_design.json"
        extension_["corrections"][0]["trigger_plan_ref"] = "muon_orthogonal"
    write(root / "artifacts" / "measurement_spec.json", edited(measurement_v26(bind), spec))


def cite(*ids: str):
    """Bind experiment:eic and give every block of the design the evidence ids."""
    def edit(doc: dict, ext: dict) -> None:
        relaxed()(doc, ext)
        doc["status"] = ["unvalidated"]
        doc["bindings"]["experiments"] = [{"profile": "experiment:eic", "version": eic_version()}]
        for value in ext.values():
            for block in (value if isinstance(value, list) else [value]):
                if isinstance(block, dict) and "evidence_ids" in block:
                    block["evidence_ids"] = list(ids)
    return edit


def eic_version() -> str:
    return json.loads((ROOT / "profiles" / "experiments" / "eic" / "profile.json").read_text(encoding="utf-8"))["version"]


def validated(doc: dict, _ext: dict) -> None:
    doc["status"] = ["validated-in-scope"]


# case -> (arguments of build_project, expected status, expected codes)
PROJECT_CASES = {
    "valid": ({}, "ok", []),
    "valid_bound_profile": ({"design": cite("eic:C01")}, "ok", []),
    "valid_validated_in_scope": ({"design": validated}, "ok", []),
    "td3_file_hash": ({"design": lambda _d, e: rate_entry(e)["pattern_table"].update(sha256="1" * 64)}, "error", [CODE + "file_hash_mismatch"]),
    "td3_total_differs_from_file": ({"design": lambda _d, e: rate_entry(e).update(or_rate_hz=130.0)}, "error", [CODE + "td3_or_rate_mismatch"]),
    "td3_other_prescale": ({"design": lambda _d, e: e["prescale_columns"][0]["prescales"].update(sw_muon_loose=5)}, "error",
                           [CODE + "td3_table_other_menu"]),
    "td3_entry_missing": ({"table": lambda t: t["entries"].pop()}, "error", [CODE + "td3_table_entry_missing"]),
    "td6_registered_after_search": ({"decision": lambda r: r.update(time="2026-11-12T00:00:00Z")}, "error", [CODE + "td6_registered_after_search"]),
    "td6_run_date_only": ({"run": lambda r: r["provenance"].update(created="2026-11-11")}, "unresolved", [CODE + "td6_order_not_established"]),
    "td6_other_category": ({"decision": lambda r: r.update(category="binning")}, "error", [CODE + "td6_decision_category"]),
    "td9_unresolved_evidence": ({"design": cite("eic:C01", "eic:C99999")}, "error", [CODE + "td9_evidence_unresolved"]),
    "td13_sample_not_in_record": ({"design": lambda _d, e: e["samples"][1].update(release_id="release-9")}, "error",
                                  [CODE + "td13_sample_not_in_exposure_record"]),
    "td13_blinded_interval_read": ({"design": lambda _d, e: e["samples"][0]["observables_read"][0].update(high=0.6)}, "error",
                                   [CODE + "td13_blinded_data_read"]),
    "td13_signal_region_optimized": ({"exposure": lambda r: r["entries"][0].update(seen=["signal-region"])}, "error",
                                     [CODE + "td13_signal_region_optimized", CODE + "td13_blinded_data_read"]),
    "td13_signal_region_read_unblinded": ({"design": lambda _d, e: e["samples"][0].update(regions_read=["control", "signal_region"]),
                                           "spec": lambda s: s["extension"].update(blinding={"blinded": False, "reason": "synthetic"})}, "error",
                                          [CODE + "td13_signal_region_optimized"]),
    "td13_signal_region_read_by_evaluation": ({"design": lambda _d, e: e["samples"][1].update(regions_read=["signal-region"]),
                                               "spec": lambda s: s["extension"].update(blinding={"blinded": False, "reason": "synthetic"})}, "ok", []),
    "td13_reads_not_declared": ({"design": lambda _d, e: e["samples"][0].pop("observables_read")}, "unresolved", [CODE + "td13_reads_not_declared"]),
    "spec_plan_not_in_design": ({"spec": lambda s: s["extension"]["corrections"][0].update(trigger_plan_ref="absent_plan")}, "error",
                                [CODE + "plan_ref_unresolved"]),
    "validated_label_unsupported": ({"design": all_of(validated, lambda _d, e: e["samples"][1].update(release_id="release-9"))}, "error",
                                    [CODE + "validated_label_unsupported", CODE + "td13_sample_not_in_exposure_record"]),
    "validated_label_with_open_order": ({"design": validated, "run": lambda r: r["provenance"].update(created="2026-11-11")}, "error",
                                        [CODE + "validated_label_unsupported", CODE + "td6_order_not_established"]),
}


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    for name, (edits, _, _) in PROJECT_CASES.items():
        build_project(OUT / name, **edits)
    write(OUT / "cases.json", {"note": SYN, "cases": {k: {"status": s, "codes": c} for k, (_, s, c) in PROJECT_CASES.items()}})
    print(f"wrote {len(PROJECT_CASES)} project cases to {OUT}")


if __name__ == "__main__":
    main()
