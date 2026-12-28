"""trigger-design/1: designs that are right and must pass. Compact designs of different kinds of experiment, each with
the complete list of findings it may give, and a sweep that sets every field of the passing designs that may be unknown
to 'unknown': an open input is never an error, and it never hides an error that does not depend on it."""
from __future__ import annotations

import copy
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
import trigger_design_fixtures as fixtures  # noqa: E402
from contracts.trigger_design import PROJECT_CHECK, check_rate_table  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from trigger_design_fixtures import accidentals, file_ref, independence, threshold, trigger_design  # noqa: E402

OPEN = "unresolved input_unresolved"
SHARED = "warning td1_shared_seed_not_measured"  # path and reference take the events of first-level seeds that no plan measures


def found(doc: dict) -> set:
    return {f"{f.severity} {f.code.removeprefix('trigger_design.')}" for f in validate_artifact(doc).findings if f.code != PROJECT_CHECK}


# ---- the parts of a compact design
def column(name: str, off: tuple = (), prescales: dict | None = None, **intervals) -> dict:
    """A prescale column. An interval is a list of values or (low, high)."""
    return {"id": name, "prescales": {**(prescales or {}), **dict.fromkeys(off, 0)},
            "intervals": {k: {"values": v} if isinstance(v, list) else dict(zip(("low", "high"), v)) for k, v in intervals.items()}}


def hardware(name: str = "trigger", after: tuple = (), dead_time: dict | None = None, kind: str = "hardware", **limits) -> dict:
    return {"id": name, "kind": kind, "after": list(after), "dead_time": dead_time or {"model": "none"}, "streaming": False,
            "budget": {"headroom": 0.1, "bandwidth_Bps": 1.0e9, **limits} if limits else "not-applicable"}


def menu_path(name: str, logic: dict, role: str = "physics", stage: str = "trigger", seeds: tuple = (), kind: str = "event", **more) -> dict:
    variables = sorted({n["variable"] for n in [logic, *logic.get("terms", [])] if "variable" in n} | set(logic.get("cut_variables", [])))
    needed = {"physics": {"probed_variables": variables}, "reference": {"budget_share": 0.2}, "unbiased": {"budget_share": 0.2}}
    return {"id": name, "stage": stage, "class": kind, "role": role, "seeds": list(seeds), "streams": ["raw"], "logic": logic,
            **needed.get(role, {}), **more}


def random_path(name: str = "random", rate: float = 10.0, **more) -> dict:
    return menu_path(name, {"op": "random", "rate_hz": rate}, "unbiased", kind="periodic-random", **more)


def below(variable: str, value: float, unit: str = "GeV") -> dict:
    return dict(threshold(variable, value, unit), comparison="<=")


def fired(stage: str, patterns: dict, **usage) -> dict:
    """The rates of a stage in one column: {'path+path': rate after prescales}, 1000 bytes per event."""
    total = float(sum(patterns.values()))
    rows = [{"paths": k.split("+"), "rate_hz": r, "bandwidth_Bps": 1000.0 * r} for k, r in patterns.items()]
    return {"stage": stage, "or_rate_hz": total, "or_rate_uncertainty_hz": 0.01 * total, "bandwidth_Bps": 1000.0 * total,
            "bandwidth_uncertainty_Bps": 10.0 * total, "usage": usage, "pattern_table": {"prescale_state": "after-prescale", "patterns": rows}}


def sized(probes: float = 1.0e5, prescale: int = 1, columns: tuple = (), **more) -> dict:
    """A sizing for sigma 0.005 at the efficiency 0.9; columns: (column, prescale, probes)."""
    row = {"bin": "all", "target_sigma": 0.005, "efficiency": 0.9}
    if columns:
        return {"samples": ["tuning"], "bins": [{**row, "columns": [{"column": c, "prescale": d, "signal_probes": n} for c, d, n in columns]}], **more}
    return {"samples": ["tuning"], "prescale": prescale, "bins": [{**row, "signal_probes": probes}], **more}


def measured(path: str, reference: str | None = None, method: str = "orthogonal-reference", sizing: dict | None = None, **more) -> dict:
    return {"id": f"{path}_plan", "path": path, "method": method, **({"reference_path": reference} if reference else {}),
            "both_fired_rule": "counted once", "sizing": sizing or sized(), "bias_check": {
                "status": "done", "method": "comparison with random triggers", "result": {"difference": 0.0, "uncertainty": 0.002},
                "file": file_ref("bias.json")}, **more}


def injected(path: str, method: str = "waveform-injection", **more) -> dict:
    return measured(path, method=method, injection={"what": "pulses", "where": "front end", "rate_hz": 1.0}, **more)


def follows(variable: str, *paths: str, low: float, plateau: float, cut: float, high: float, **more) -> dict:
    """A binding with the same name online and offline: half of the plateau at low, the plateau from plateau on."""
    return {"id": f"{variable}_{paths[0]}", "variable": variable, "paths": list(paths), "analysis_range": {"low": low, "high": high},
            "cut": {"low": cut}, "plateau_threshold": {"value": plateau, "margin": 0.0}, "object_multiplicity": 1,
            "turn_on": {"model": file_ref("fit.json"), "bins": [{"bin": "all", "curve": [
                {"x": low, "efficiency": 0.45}, {"x": plateau, "efficiency": 0.9}, {"x": high, "efficiency": 0.9}]}]}, **more}


def applied(variable: str, *paths: str) -> dict:
    return {"id": f"{variable}_applied", "variable": variable, "paths": list(paths), "turn_on_applied": True, "shape_uncertainty": 0.01,
            "object_multiplicity": 1}


def design(variables: list, columns: list, stages: list, paths: list, rates: dict, plans: list, bindings: list = (), **more) -> dict:
    """rates: column -> the stage entries. more: further blocks of the extension, 'live' for the rows of live_time."""
    live = more.pop("live", None)
    ext = {"schema": "trigger-design/1", "mode": "new", "conditions": {"variables": variables}, "prescale_columns": columns,
           "graph": {"stages": stages, "streams": [{"id": "raw", "event_content": "all channels"}]}, "paths": paths,
           "samples": [{"id": "tuning", "origin": "synthetic", "roles": ["rate", "optimization", "reference-sizing"], "file": file_ref("tuning.json")},
                       {"id": "judging", "origin": "synthetic", "roles": ["evaluation"], "file": file_ref("judging.json")}],
           "rate_estimate": {"source_class": "zero-bias", "samples": ["tuning"], "extrapolation": {"form": "none", "relative_uncertainty": 0.0},
                             "columns": [{"column": c, "stages": entries} for c, entries in rates.items()]},
           "efficiency_plan": list(plans), "offline_binding": list(bindings) or "not-applicable", "robustness": "not-applicable", "online_inputs": "not-applicable",
           "objective": {"family": "single-signal", "figure_of_merit": "yield", "signals": [{"id": "signal"}]},
           "optimization": {"search_space": [{"name": "threshold", "kind": "continuous", "low": 0.0, "high": 1.0}], "method": "grid", "evaluations": 9,
                            "optimization_samples": ["tuning"], "evaluation_samples": ["judging"], "pareto_file": "not-applicable",
                            "selection_rule": "largest yield", "optimism": {"value": 0.0, "uncertainty": 0.1},
                            "flatness": {"description": "one step away", "value": 0.99}, "figure_of_merit_value": 10.0,
                            "figure_of_merit_uncertainty": 0.1}, **more}
    if not any(p.get("sizing", {}).get("samples") == ["tuning"] for p in plans):
        ext["samples"][0]["roles"].remove("reference-sizing")
    for p in paths:  # a prescale that no column gives is 1
        if not any(p["id"] in c["prescales"] for c in columns):
            p.setdefault("prescale", 1)
    if live:
        ext["rate_estimate"]["live_time"] = [{"stage": s, "condition_bin": b, "input_rate_hz": n} for s, b, n in live]
    doc = trigger_design()
    doc["extension"] = ext
    return doc


def ranged(name: str, low: float, high: float) -> dict:
    return {"name": name, "unit": "arbitrary", "low": low, "high": high}


def named(name: str, *values: str) -> dict:
    return {"name": name, "values": list(values)}


SUMMED = {"family": "single-signal", "figure_of_merit": "yield", "signals": [{"id": "signal"}], "live_fraction": {
    "included": True, "evaluation": "summed-over-condition-bins", "rate": "recorded-rate", "time": "wall-clock"}}


# ---- the designs
def rates_only() -> dict:
    """A counting station: monitoring paths and their rates, no efficiency claimed."""
    return design([named("mode", "run")], [column("run")], [hardware(rate_hz=100.0)],
                  [menu_path("counter", threshold("charge", 1.0, "pC"), "monitoring")], {"run": [fired("trigger", {"counter": 50.0})]}, [])


def streaming_readout() -> dict:
    """No global trigger: a software filter reads all data, and a prescaled random path keeps an unfiltered part."""
    return design([ranged("luminosity", 0.0, 1.0)], [column("all")], [
        dict(hardware("readout", kind="front-end-self-trigger"), streaming=True, unreduced_sample={
            "kind": "random-trigger", "fraction": 0.01, "sizing_plan": "tracks_plan"}),
        hardware("filter", ("readout",), kind="software", rate_hz=2000.0)],
        [menu_path("tracks", threshold("track_count", 3.0, "1"), stage="filter"), random_path(stage="filter", prescale=100)],
        {"all": [fired("filter", {"tracks": 900.0, "random": 100.0})]},
        [measured("tracks", "random", "unbiased-stream", sized(1.0e6, 100))], [applied("track_count", "tracks")])


def prescaled_menu() -> dict:
    """Raw trigger bits with independent prescales; the loosest path is the reference of the tight one."""
    out = design([ranged("luminosity", 0.0, 2.0)], [column("low", prescales={"loose": 10}, luminosity=(0.0, 1.0)),
                                                    column("high", prescales={"loose": 100}, luminosity=(1.0, 2.0))],
                 [hardware(rate_hz=1000.0)], [menu_path("tight", threshold("energy", 50.0)), menu_path("loose", threshold("energy", 10.0), "reference")],
                 {"low": [fired("trigger", {"loose": 0.0})], "high": [fired("trigger", {"loose": 0.0})]},
                 [measured("tight", "loose", "bootstrap", sized(1.0e6, 100), chain={"variable": "energy", "nested": True})],
                 [follows("energy", "tight", low=40.0, plateau=60.0, cut=60.0, high=500.0)])
    for entry, prescale in zip(out["extension"]["rate_estimate"]["columns"], (10, 100)):
        row, raw = entry["stages"][0], (900.0, 100.0)
        total = raw[0] / prescale + raw[1]
        row.update(or_rate_hz=total, bandwidth_Bps=1000.0 * total, pattern_table={
            "prescale_state": "raw", "prescale_model": "independent-random", "patterns": [
                {"paths": ["loose"], "rate_hz": raw[0], "bandwidth_Bps": 1000.0 * raw[0]},
                {"paths": ["loose", "tight"], "rate_hz": raw[1], "bandwidth_Bps": 1000.0 * raw[1]}]})
    return out


def low_intensity_paths() -> dict:
    """A path and its reference run at low intensity only; a second path runs always, with its own reference."""
    return design([ranged("luminosity", 0.0, 2.0)], [column("low", luminosity=(0.0, 1.0)), column("high", ("soft", "soft_reference"), luminosity=(1.0, 2.0))],
                  [hardware(rate_hz=1000.0)],
                  [menu_path("soft", threshold("energy", 5.0)), menu_path("soft_reference", threshold("energy", 2.0), "reference"),
                   menu_path("jet", threshold("jet_energy", 100.0)), random_path()],
                  {"low": [fired("trigger", {"soft_reference": 50.0, "soft_reference+soft": 50.0, "jet": 100.0, "random": 10.0})],
                   "high": [fired("trigger", {"jet": 200.0, "random": 10.0})]},
                  [measured("soft", "soft_reference", "bootstrap", sized(columns=(("low", 1, 1.0e5),)), chain={"variable": "energy", "nested": True}),
                   measured("jet", "random", "unbiased-stream")],
                  [follows("energy", "soft", low=4.0, plateau=8.0, cut=8.0, high=100.0), applied("jet_energy", "jet")])


def two_paths_of_one_reference() -> dict:
    """One reference measures two paths that run in different columns, and is itself off in a third with both."""
    return design([named("mode", "electron", "muon", "cosmic")],
                  [column("electron", ("muon",), mode=["electron"]), column("muon", ("electron",), mode=["muon"]),
                   column("cosmic", ("muon", "electron", "random"), mode=["cosmic"])], [hardware(rate_hz=1000.0)],
                  [menu_path("electron", threshold("cluster_energy", 1.0)), menu_path("muon", threshold("track_length", 2.0, "m")), random_path(),
                   menu_path("cosmic", threshold("track_length", 1.0, "m"), "monitoring")],
                  {"electron": [fired("trigger", {"electron": 100.0, "random": 10.0, "cosmic": 1.0})],
                   "muon": [fired("trigger", {"muon": 100.0, "random": 10.0, "cosmic": 1.0})], "cosmic": [fired("trigger", {"cosmic": 1.0})]},
                  [measured("electron", "random", "unbiased-stream", sized(columns=(("electron", 1, 1.0e5),))),
                   measured("muon", "random", "unbiased-stream", sized(columns=(("muon", 1, 1.0e5),)))],
                  [applied("cluster_energy", "electron"), applied("track_length", "muon")])


def orbit_with_radiation_belt() -> dict:
    """A space instrument: the whole menu is off in the radiation belt, which has no rates and no live time."""
    return design([ranged("cutoff_rigidity", 0.0, 20.0), named("region", "nominal", "belt")],
                  [column("nominal", region=["nominal"]), column("belt", ("ions", "random"), region=["belt"])],
                  [hardware(dead_time={"model": "non-paralyzable", "tau_s": 9.0e-5, "live_fraction_target": 0.9}, rate_hz=1000.0)],
                  [menu_path("ions", {"op": "coincidence-veto", "terms": [
                      {"op": "external", "signal": "upper planes", "cut_variables": ["charge"]},
                      {"op": "external", "signal": "lower planes", "cut_variables": ["charge"]}],
                      "veto": {"op": "external", "signal": "side counters", "cut_variables": ["side_activity"]}, "window_s": 1e-7,
                      "accidentals": accidentals(), "channel_independence": independence(), "random_veto_loss": 0.01, "veto_self_inefficiency": 1e-5},
                      probed_variables=["charge", "side_activity"]), random_path()],
                  {"nominal": [fired("trigger", {"ions": 500.0, "random": 10.0})]},
                  [measured("ions", "random", "unbiased-stream", sized(columns=(("nominal", 1, 1.0e5),)))],
                  [applied("charge", "ions"), applied("side_activity", "ions")], objective=SUMMED, live=[("trigger", "nominal", 600.0)],
                  conditions={"variables": [ranged("cutoff_rigidity", 0.0, 20.0), named("region", "nominal", "belt")], "bins": [
                      {"id": "nominal", "wall_clock_s": 1.0e6, "intervals": {"region": {"values": ["nominal"]}}},
                      {"id": "belt", "intervals": {"region": {"values": ["belt"]}}}]})


def neutrino_telescope() -> dict:
    """Self-triggered modules, a software multiplicity condition, and a random stream that measures it."""
    logic = {"op": "window-multiplicity", "minimum_multiplicity": 8, "window_s": 5e-6, "cut_variables": ["hit_count"],
             "accidentals": {"rate_hz": 20.0, "treatment": "simulated"}}
    return design([named("season", "summer", "winter")], [column("all")], [
        dict(hardware("modules", kind="front-end-self-trigger"), unreduced_sample={"kind": "random-trigger", "fraction": 0.001, "sizing_plan": "cascades_plan"}),
        hardware("array", ("modules",), kind="software", rate_hz=5000.0)],
        [menu_path("cascades", logic, stage="array", kind="time-window-multiplicity"), random_path(stage="array", prescale=1000)],
        {"all": [fired("array", {"cascades": 2000.0, "random": 1.0})]},
        [measured("cascades", "random", "unbiased-stream", sized(1.0e7, 1000))], [applied("hit_count", "cascades")],
        objective={"family": "multi-signal", "aggregation": "minimum", "signals": [{"id": "low_mass"}, {"id": "high_mass"}]})


def dark_matter_chamber() -> dict:
    """One threshold on the ionization signal, measured with injected pulses; paralyzable, almost no dead time."""
    return design([named("source", "none")], [column("search")],
                  [hardware(dead_time={"model": "paralyzable", "tau_s": 1.0e-3, "live_fraction_target": 0.99}, rate_hz=10.0,
                            latency_s="not-applicable")],
                  [menu_path("ionization", threshold("signal_area", 100.0, "photoelectrons"))], {"search": [fired("trigger", {"ionization": 0.5})]},
                  [injected("ionization", sizing=sized(samples="not-applicable"))],
                  [follows("signal_area", "ionization", low=80.0, plateau=180.0, cut=200.0, high=1.0e4)], live=[("trigger", "search", 0.5)])


def beam_test() -> dict:
    """Two counters in coincidence during the spill; pedestals from random triggers between the spills only."""
    logic = {"op": "k-of-n", "k": 2, "n": 2, "window_s": 1e-7, "cut_variables": ["counter_amplitude"], "accidentals": accidentals(),
             "channel_independence": independence()}
    return design([named("spill", "on", "between")], [column("on", ("pedestal",), spill=["on"]), column("between", ("beam",), spill=["between"])],
                  [hardware(rate_hz=1000.0)],
                  [menu_path("beam", logic), menu_path("pedestal", {"op": "random", "rate_hz": 10.0}, "calibration", kind="periodic-random")],
                  {"on": [fired("trigger", {"beam": 200.0})], "between": [fired("trigger", {"pedestal": 10.0})]},
                  [injected("beam", "calibration-source", sizing=sized(samples="not-applicable"))], [applied("counter_amplitude", "beam")])


def fixed_target() -> dict:
    """A two-body decay trigger with an upper limit on the missing energy, measured with a minimum-bias path that has seeds."""
    return design([named("target", "carbon", "empty")], [column("carbon", target=["carbon"]), column("empty", ("decay",), target=["empty"])],
                  [hardware("counters", rate_hz=1.0e5), hardware("farm", ("counters",), kind="software", rate_hz=1.0e4)],
                  [menu_path("interaction", threshold("multiplicity", 1.0, "1"), "monitoring", "counters", streams=[]),
                   menu_path("decay", below("missing_energy", 5.0), stage="farm", seeds=("interaction",), probed_variables=["missing_energy", "multiplicity"]),
                   random_path("clock", stage="counters"), random_path("minimum_bias", stage="farm", seeds=("clock",))],
                  {c: [fired("counters", {"interaction": 5.0e4, "clock": 100.0}), fired("farm", farm)] for c, farm in (
                      ("carbon", {"decay": 1000.0, "minimum_bias": 100.0}), ("empty", {"minimum_bias": 100.0}))},
                  [measured("decay", "minimum_bias", "unbiased-stream"), measured("decay", "clock", "unbiased-stream", id="clock_plan")],
                  [dict(follows("missing_energy", "decay", low=0.0, plateau=1.0, cut=0.0, high=10.0), cut={"high": 3.0}, plateau_threshold={
                      "value": 4.0, "margin": 0.5}, turn_on={"model": file_ref("fit.json"), "bins": [{"bin": "all", "curve": [
                          {"x": 0.0, "efficiency": 0.9}, {"x": 4.0, "efficiency": 0.9}, {"x": 10.0, "efficiency": 0.0}]}]}), applied("multiplicity", "decay")])


def tag_and_probe_pair() -> dict:
    """A resonance: a single-lepton path fires on the tag, the probe measures the path of the pair leg by leg."""
    return design([ranged("luminosity", 0.0, 1.0)], [column("all")], [hardware(rate_hz=1000.0)],
                  [menu_path("single", threshold("lepton_momentum", 30.0)), menu_path("pair", {"op": "and", "terms": [
                      threshold("lepton_momentum", 20.0), threshold("second_lepton_momentum", 10.0)]})],
                  {"all": [fired("trigger", {"single": 200.0, "single+pair": 20.0, "pair": 30.0})]},
                  [measured(p, "single", "tag-and-probe", sized(background_estimate="none"), tag_and_probe={
                      "tag": "matched lepton", "probe": "the other lepton", "event_fired_by": "tag"}) for p in ("single", "pair")],
                  [follows("lepton_momentum", "single", low=25.0, plateau=33.0, cut=35.0, high=500.0),
                   dict(follows("lepton_momentum", "pair", low=15.0, plateau=22.0, cut=25.0, high=500.0), object_multiplicity=2, combination={
                       "built_from": "per-object-factors", "independence_assumption": "separated leptons", "independence_test": file_ref("test.json")}),
                   follows("second_lepton_momentum", "pair", low=5.0, plateau=12.0, cut=15.0, high=500.0)])


def bootstrap_chain() -> dict:
    """Three jet thresholds, each the reference of the next; the lower ones are switched off as the luminosity rises."""
    jets = [("jet40", 40.0), ("jet80", 80.0), ("jet160", 160.0)]
    chain = {"variable": "jet_energy", "nested": True}
    return design([ranged("luminosity", 0.0, 3.0)], [column("low", luminosity=(0.0, 1.0)), column("middle", ("random", "jet40"), luminosity=(1.0, 2.0)),
                                                     column("high", ("random", "jet40", "jet80"), {"jet160": 1}, luminosity=(2.0, 3.0))],
                  [hardware(rate_hz=1000.0)], [random_path(), *(menu_path(n, threshold("jet_energy", x)) for n, x in jets)],
                  {"low": [fired("trigger", {"random": 10.0, "jet40": 100.0, "jet40+jet80": 20.0, "jet40+jet80+jet160": 5.0})],
                   "middle": [fired("trigger", {"jet80": 40.0, "jet80+jet160": 10.0})], "high": [fired("trigger", {"jet160": 20.0})]},
                  [measured("jet40", "random", "unbiased-stream", sized(columns=(("low", 1, 1.0e5),))),
                   measured("jet80", "jet40", "bootstrap", sized(columns=(("low", 1, 1.0e5),)), chain=chain),
                   measured("jet160", "jet80", "bootstrap", sized(columns=(("low", 1, 1.0e5), ("middle", 1, 1.0e5))), chain=chain)],
                  [follows("jet_energy", n, low=0.9 * x, plateau=1.2 * x, cut=1.2 * x, high=2000.0) for n, x in jets])


def energy_window() -> dict:
    """A trigger window with both edges; the offline window lies inside with margins that round in binary."""
    curve = [{"x": x, "efficiency": e} for x, e in ((0.0, 0.0), (1.1, 0.9), (9.9, 0.9), (12.0, 0.0))]
    return design([ranged("rate", 0.0, 0.3)], [column(f"bin_{i}", rate=(i * 0.1, (i + 1) * 0.1)) for i in range(3)], [hardware(rate_hz=1000.0)],
                  [menu_path("window", {"op": "and", "terms": [threshold("energy", 1.0), below("energy", 10.0)]}), random_path()],
                  {f"bin_{i}": [fired("trigger", {"window": 100.0, "random": 10.0})] for i in range(3)}, [measured("window", "random", "unbiased-stream")],
                  [dict(follows("energy", "window", low=0.0, plateau=1.1, cut=3.3, high=12.0), cut={"low": 3.3, "high": 9.7}, plateau_threshold={
                      "value": 1.1, "margin": 2.2}, plateau_end={"value": 9.9, "margin": 0.2}, turn_on={"model": file_ref("fit.json"), "bins": [
                          {"bin": "all", "curve": curve}]})])


def shower_array() -> dict:
    """Self-triggered stations and a central coincidence; the stations have no paths and pass on what they read."""
    logic = {"op": "k-of-n", "k": 3, "n": 100, "window_s": 2e-5, "cut_variables": ["station_signal"], "accidentals": accidentals(
        treatment="simulated", window_s=2e-5, validity_variable=0.2, within_validity=False), "channel_independence": independence()}
    return design([named("season", "dry", "wet")], [column("all")], [
        dict(hardware("stations", kind="front-end-self-trigger"), unreduced_sample={"kind": "unreduced", "fraction": 0.01, "sizing_plan": "showers_plan"}),
        hardware("centre", ("stations",), rate_hz=10.0)], [menu_path("showers", logic, stage="centre")],
        {"all": [fired("centre", {"showers": 0.1})]}, [injected("showers", sizing=sized(1.0e6, 100, samples="not-applicable"))],
        [applied("station_signal", "showers")])


def calibration_mode() -> dict:
    """Calibration runs with a light source: the physics menu is off there, the light path is off elsewhere."""
    return design([named("mode", "physics", "calibration")],
                  [column("physics", ("light",), mode=["physics"]), column("calibration", ("hits", "random"), mode=["calibration"])],
                  [hardware(dead_time={"model": "simulated", "live_fraction_target": 0.9}, rate_hz=1000.0)],
                  [menu_path("hits", threshold("charge", 1.0, "pC")), random_path(),
                   menu_path("light", {"op": "external", "signal": "pulser", "cut_variables": []}, "calibration", kind="calibration")],
                  {"physics": [fired("trigger", {"hits": 300.0, "random": 10.0})], "calibration": [fired("trigger", {"light": 100.0})]},
                  [measured("hits", "random", "unbiased-stream", sized(columns=(("physics", 1, 1.0e5),)))],
                  [follows("charge", "hits", low=0.5, plateau=2.0, cut=2.0, high=100.0)],
                  rate_estimate={"source_class": "zero-bias", "samples": ["tuning"], "extrapolation": {"form": "none", "relative_uncertainty": 0.0},
                                 "columns": [{"column": "physics", "stages": [fired("trigger", {"hits": 300.0, "random": 10.0})]},
                                             {"column": "calibration", "stages": [fired("trigger", {"light": 100.0})]}],
                                 "live_time": [{"stage": "trigger", "condition_bin": c, "live_fraction": 0.995} for c in ("physics", "calibration")]})


def new_path_in_one_column() -> dict:
    """An existing menu with one new path that runs at low luminosity only; the first stage is not touched."""
    doc = design([ranged("luminosity", 0.0, 2.0)], [column("low", luminosity=(0.0, 1.0)), column("high", ("added",), luminosity=(1.0, 2.0))],
                 [hardware("first", rate_hz=1.0e5), hardware("second", ("first",), kind="software", rate_hz=1000.0)],
                 [menu_path("clusters", threshold("cluster_energy", 5.0), "monitoring", "first", streams=[]),
                  random_path("clock", stage="first"), random_path("random", stage="second", seeds=("clock",)),
                  menu_path("added", threshold("photon_energy", 10.0), stage="second", seeds=("clusters",), probed_variables=["photon_energy", "cluster_energy"])],
                 {"low": [fired("first", {"clusters": 1.0e4, "clock": 100.0}), dict(fired("second", {"added": 50.0, "random": 100.0}), paths=[
                     {"path": "added", "rate_hz": 50.0, "uncertainty_hz": 0.5, "unique_rate_hz": 50.0, "unique_uncertainty_hz": 0.5}],
                     bandwidth_taken_from_existing_Bps=0.0)],
                  "high": [fired("first", {"clusters": 2.0e4, "clock": 100.0}), fired("second", {"random": 100.0})]},
                 [measured("added", "random", "unbiased-stream", sized(columns=(("low", 1, 1.0e5),))),
                  measured("added", "clock", "unbiased-stream", id="clock_plan")],
                 [follows("photon_energy", "added", low=8.0, plateau=12.0, cut=12.0, high=200.0), applied("cluster_energy", "added")])
    doc["extension"].update(mode="incremental", existing_menu={"name": "last year", "paths": ["clusters", "clock", "random"]})
    return doc


def two_references() -> dict:
    """An energy path measured with an independent muon reference and checked with a second, prescaled one."""
    return design([ranged("luminosity", 0.0, 1.0)], [column("all", prescales={"track": 50})], [hardware(rate_hz=1000.0)],
                  [menu_path("missing_energy", threshold("missing_energy", 100.0), subsystems=["calorimeter"]),
                   menu_path("muon", threshold("muon_momentum", 20.0), "reference", subsystems=["muon_chambers"]),
                   menu_path("track", threshold("track_momentum", 5.0), "reference")],
                  {"all": [fired("trigger", {"missing_energy": 50.0, "muon": 100.0, "missing_energy+muon": 5.0, "track": 20.0})]},
                  [measured("missing_energy", "muon", "subsystem-orthogonal"),
                   measured("missing_energy", "track", "orthogonal-reference", sized(5.0e6, 50), id="second_plan")],
                  [follows("missing_energy", "missing_energy", low=80.0, plateau=150.0, cut=200.0, high=2000.0)])


def silent_detector_part() -> dict:
    """A first stage with nothing but a disabled path in one column: its software path cannot fire there either."""
    return design([named("mode", "full", "half")], [column("full", mode=["full"]), column("half", ("far_hit",), mode=["half"])],
                  [hardware("first", rate_hz=1.0e4), hardware("second", ("first",), kind="software", rate_hz=1000.0)],
                  [menu_path("far_hit", threshold("far_charge", 1.0, "pC"), "monitoring", "first", streams=[]), random_path("clock", stage="first"),
                   menu_path("far_track", threshold("far_length", 2.0, "m"), stage="second", seeds=("far_hit",), probed_variables=["far_length", "far_charge"]),
                   random_path(stage="second", seeds=("clock",))],
                  {"full": [fired("first", {"far_hit": 1000.0, "clock": 100.0}), fired("second", {"far_track": 100.0, "random": 100.0})],
                   "half": [fired("first", {"clock": 100.0}), fired("second", {"random": 100.0})]},
                  [measured("far_track", "random", "unbiased-stream", sized(columns=(("full", 1, 1.0e5),))),
                   measured("far_track", "clock", "unbiased-stream", id="clock_plan")], [applied("far_length", "far_track"), applied("far_charge", "far_track")])


def measured_seed() -> dict:
    """The first stage has its own efficiency plan, so its cut is not a gap of the path behind it; seeds [] names all of them."""
    return design([ranged("luminosity", 0.0, 1.0)], [column("all")],
                  [hardware("first", rate_hz=1.0e5), hardware("second", ("first",), kind="software", rate_hz=1000.0)],
                  [menu_path("coarse", threshold("coarse_energy", 5.0), stage="first", streams=[]), random_path(stage="first"),
                   menu_path("fine", threshold("fine_energy", 8.0), stage="second")],
                  {"all": [fired("first", {"coarse": 1.0e4, "random": 100.0}), fired("second", {"fine": 100.0})]},
                  [measured("coarse", "random", "unbiased-stream"), measured("fine", "random", "unbiased-stream")],
                  [follows("fine_energy", "fine", low=7.0, plateau=10.0, cut=12.0, high=100.0), follows(
                      "coarse_energy", "coarse", "fine", low=4.0, plateau=9.0, cut=12.0, high=100.0)])


def any_level_one_seed() -> dict:
    """seeds [] behind a level-one menu: the monitored jet path is then a seed as well, whose cut nothing measures."""
    return design([ranged("luminosity", 0.0, 1.0)], [column("all")],
                  [hardware("first", rate_hz=1.0e5), hardware("second", ("first",), kind="software", rate_hz=1000.0)],
                  [menu_path("muon", threshold("muon_momentum", 5.0), stage="first"), menu_path("jet", threshold("jet_energy", 50.0), "monitoring", "first"),
                   random_path(stage="first"), menu_path("pair", threshold("pair_mass", 2.0), stage="second", probed_variables=["pair_mass", "muon_momentum"])],
                  {"all": [fired("first", {"muon": 5.0e4, "jet": 1.0e4, "random": 100.0}), fired("second", {"pair": 100.0})]},
                  [measured("muon", "random", "unbiased-stream"), measured("pair", "random", "unbiased-stream")],
                  [follows("muon_momentum", "muon", "pair", low=4.0, plateau=7.0, cut=8.0, high=100.0),
                   follows("pair_mass", "pair", low=1.0, plateau=3.0, cut=3.0, high=50.0)])


def upward_tracks() -> dict:
    """An upper limit on a negative variable: the plateau lies below it and ends at a negative value."""
    curve = [{"x": -1.0, "efficiency": 0.9}, {"x": -0.4, "efficiency": 0.9}, {"x": 0.0, "efficiency": 0.0}]
    return design([named("season", "dry", "wet")], [column("all")], [hardware(rate_hz=1000.0)], [menu_path("up", below("cos_zenith", -0.2, "1")), random_path()],
                  {"all": [fired("trigger", {"up": 10.0, "random": 5.0})]}, [measured("up", "random", "unbiased-stream")],
                  [dict(follows("cos_zenith", "up", low=-1.0, plateau=-0.4, cut=-1.0, high=0.0), cut={"high": -0.5}, plateau_threshold={
                      "value": -0.4, "margin": 0.1}, turn_on={"model": file_ref("fit.json"), "bins": [{"bin": "all", "curve": curve}]})])


def two_front_ends() -> dict:
    """Calorimeter and muon system trigger on their own and feed one event builder; each measures the other."""
    parts = (("cluster", "calorimeter", "coarse_energy"), ("track", "muon_system", "coarse_momentum"))
    paths = (("electron", "cluster", "energy", "coarse_energy"), ("muon", "track", "momentum", "coarse_momentum"))
    return design([ranged("luminosity", 0.0, 1.0)], [column("all")], [
        *(hardware(stage, rate_hz=1.0e4) for _, stage, _ in parts), hardware("builder", ("calorimeter", "muon_system"), kind="software", rate_hz=1000.0)],
        [*(menu_path(n, threshold(v, 5.0), stage=stage, streams=[]) for n, stage, v in parts),
         *(menu_path(n, threshold(v, 6.0), stage="builder", seeds=(seed,), probed_variables=[v, first]) for n, seed, v, first in paths)],
        {"all": [fired("calorimeter", {"cluster": 1000.0}), fired("muon_system", {"track": 1000.0}),
                 fired("builder", {"electron": 100.0, "muon": 100.0, "electron+muon": 5.0})]},
        [measured(a, b) for a, b in (("cluster", "muon"), ("track", "electron"), ("electron", "muon"), ("muon", "electron"))],
        [follows(first, seed, n, low=4.0, plateau=7.0, cut=8.0, high=100.0) for n, seed, _, first in paths]
        + [follows(v, n, low=5.0, plateau=7.0, cut=8.0, high=100.0) for n, _, v, _ in paths])


def backup_seeds() -> dict:
    """A bootstrap behind an OR of first-level seeds; the backup seed lies far above both paths."""
    seeds = [menu_path(f"seed_{v:g}", threshold("muon_momentum", v), "monitoring", "first") for v in (5.0, 20.0, 40.0)]
    return design([ranged("luminosity", 0.0, 1.0)], [column("all", prescales={"loose": 100})],
                  [hardware("first", rate_hz=1.0e5), hardware("second", ("first",), kind="software", rate_hz=1000.0)],
                  [*seeds, menu_path("loose", threshold("muon_momentum", 10.0), "reference", "second", ("seed_5", "seed_20", "seed_40")),
                   menu_path("tight", threshold("muon_momentum", 28.0), stage="second", seeds=("seed_20", "seed_40"))],
                  {"all": [fired("first", {"seed_5": 2.0e4, "seed_5+seed_20": 2.0e3, "seed_5+seed_20+seed_40": 100.0}),
                           fired("second", {"loose": 50.0, "tight": 100.0})]},
                  [measured("tight", "loose", "bootstrap", sized(1.0e6, 100), chain={"variable": "muon_momentum", "nested": True})],
                  [follows("muon_momentum", "tight", low=20.0, plateau=32.0, cut=35.0, high=200.0)])


def seeds_by_column() -> dict:
    """The lowest seed is switched off at high luminosity; the reference is looser than the path behind the seeds of both columns."""
    seeds = [menu_path(f"seed_{v:g}", threshold("muon_momentum", v), "monitoring", "first") for v in (5.0, 20.0, 40.0)]
    return design([ranged("luminosity", 0.0, 2.0)], [column("low", prescales={"loose": 100}, luminosity=(0.0, 1.0)),
                                                     dict(column("high", ("seed_5",), {"loose": 100}, luminosity=(1.0, 2.0)), kept_shares={"loose": 0.01})],
                  [hardware("first", rate_hz=1.0e5), hardware("second", ("first",), kind="software", rate_hz=1000.0)],
                  [*seeds, menu_path("loose", threshold("muon_momentum", 10.0), "reference", "second", ("seed_5", "seed_20", "seed_40")),
                   menu_path("tight", threshold("muon_momentum", 28.0), stage="second", seeds=("seed_20", "seed_40"))],
                  {"low": [fired("first", {"seed_5": 2.0e4, "seed_5+seed_20": 2.0e3, "seed_5+seed_20+seed_40": 100.0}),
                           fired("second", {"loose": 50.0, "tight": 100.0})],
                   "high": [fired("first", {"seed_20": 4.0e3, "seed_20+seed_40": 200.0}), fired("second", {"loose": 20.0, "tight": 200.0})]},
                  [measured("tight", "loose", "bootstrap", sized(1.0e6, 100), chain={"variable": "muon_momentum", "nested": True})],
                  [follows("muon_momentum", "tight", low=20.0, plateau=32.0, cut=35.0, high=200.0)])


def seeds_off_where_nothing_is_counted() -> dict:
    """At high luminosity only the highest seed runs, and the reference is no looser there. It stays on, but the plan counts its
    probes at low luminosity only."""
    seeds = [menu_path(f"seed_{v:g}", threshold("energy", v), "monitoring", "first") for v in (5.0, 20.0, 30.0)]
    return design([ranged("luminosity", 0.0, 2.0)], [dict(column("low", prescales={"loose": 10}, luminosity=(0.0, 1.0)), kept_shares={"loose": 0.1}),
                                                     column("high", ("seed_5", "seed_20"), {"loose": 10}, luminosity=(1.0, 2.0))],
                  [hardware("first", rate_hz=1.0e5), hardware("second", ("first",), kind="software", rate_hz=1000.0)],
                  [*seeds, menu_path("loose", threshold("energy", 10.0), "reference", "second", ("seed_5", "seed_20", "seed_30")),
                   menu_path("tight", threshold("energy", 28.0), stage="second", seeds=("seed_20", "seed_30"))],
                  {"low": [fired("first", {"seed_5+seed_20+seed_30": 1000.0}), fired("second", {"loose": 50.0, "tight": 100.0})],
                   "high": [fired("first", {"seed_30": 1000.0}), fired("second", {"loose": 20.0, "tight": 100.0})]},
                  [measured("tight", "loose", "bootstrap", sized(columns=(("low", 10, 1.0e6),)), chain={"variable": "energy", "nested": True})],
                  [follows("energy", "tight", low=20.0, plateau=32.0, cut=35.0, high=200.0)])


def one_score_in_both_paths() -> dict:
    """A bootstrap in the energy; both paths need the same network at the same working point."""
    def identified(name: str, energy: float, role: str = "physics") -> dict:
        logic = {"op": "and", "terms": [threshold("energy", energy), {"op": "score", "cut_variables": ["shower_shape"]}]}
        return menu_path(name, logic, role, probed_variables=["energy", "shower_shape"], score={
            "model": "shower network 3", "working_point": 0.8, "rate_stability_check": "rate against luminosity"})
    return design([ranged("luminosity", 0.0, 1.0)], [column("all", prescales={"loose": 10})], [hardware(rate_hz=1000.0)],
                  [identified("tight", 25.0), identified("loose", 10.0, "reference")], {"all": [fired("trigger", {"tight": 100.0, "loose": 50.0})]},
                  [measured("tight", "loose", "bootstrap", sized(1.0e6, 10), chain={"variable": "energy", "nested": True})],
                  [follows("energy", "tight", low=20.0, plateau=30.0, cut=32.0, high=200.0), applied("shower_shape", "tight")])


def majority_bootstrap() -> dict:
    """Three of 64 modules above a charge, measured with two of 64 above a lower one."""
    def majority(k: int, charge: float) -> dict:
        return {"op": "k-of-n", "k": k, "n": 64, "terms": [threshold("module_charge", charge, "pC")], "window_s": 1e-7, "accidentals": accidentals(),
                "channel_independence": independence()}
    return design([named("season", "dry", "wet")], [column("all", prescales={"pairs": 10})], [hardware(rate_hz=1000.0)],
                  [menu_path("triples", majority(3, 0.5), kind="time-window-multiplicity"),
                   menu_path("pairs", majority(2, 0.3), "reference", kind="time-window-multiplicity")],
                  {"all": [fired("trigger", {"triples": 100.0, "pairs": 50.0})]},
                  [measured("triples", "pairs", "bootstrap", sized(1.0e6, 10), chain={"variable": "module_charge", "nested": True})],
                  [applied("module_charge", "triples")])


def random_trigger_by_column() -> dict:
    """A streaming detector whose random sample is reduced more at high intensity: each column has its own fraction."""
    return design([ranged("intensity", 0.0, 2.0)], [column(n, prescales={"random": d}, intensity=i) for n, d, i in (
        ("low", 100, (0.0, 1.0)), ("high", 1000, (1.0, 2.0)))],
        [dict(hardware("readout", kind="front-end-self-trigger", rate_hz=1.0e5), streaming=True, unreduced_sample={
            "kind": "random-trigger", "sizing_plan": "hits_plan", "columns": [{"column": "low", "fraction": 0.01}, {"column": "high", "fraction": 0.001}]})],
        [menu_path("hits", threshold("charge", 2.0, "pC"), stage="readout", kind="self-trigger-channel"), random_path(stage="readout")],
        {n: [fired("readout", {"hits": 1.0e4, "random": r})] for n, r in (("low", 10.0), ("high", 1.0))},
        [measured("hits", "random", "unbiased-stream", sized(columns=(("low", 100, 1.0e6), ("high", 1000, 1.0e7))))],
        [follows("charge", "hits", low=1.0, plateau=3.0, cut=3.5, high=100.0)])


def simulated_study() -> dict:
    """A first estimate from simulation alone: provisional, with an emulated trigger."""
    doc = design([ranged("energy_scale", 0.9, 1.1)], [column("all")], [hardware(rate_hz=1000.0)], [menu_path("electrons", threshold("energy", 20.0)), random_path()],
                 {"all": [fired("trigger", {"electrons": 100.0, "random": 10.0})]},
                 [measured("electrons", "random", "emulation-on-unbiased")], [follows("energy", "electrons", low=15.0, plateau=25.0, cut=27.0, high=300.0)])
    doc["status"].append("provisional")
    doc["extension"]["rate_estimate"]["source_class"] = "simulation"
    for sample in doc["extension"]["samples"]:
        sample["origin"] = "simulation"
    return doc


def variation_of_one_kind() -> dict:
    """Variations that change one thing: a target alone and a live time alone say nothing about the rates."""
    doc = dark_matter_chamber()
    doc["extension"]["robustness"] = [
        {"id": "gain", "description": "gain 5 percent lower", "must_hold": True, "targets": [{"name": "efficiency", "value": 0.3, "minimum": 0.3}]},
        {"id": "noise", "description": "twice the noise", "must_hold": True, "live_time": [{"stage": "trigger", "condition_bin": "search", "input_rate_hz": 1.0}]}]
    return doc


def early_stage() -> dict:
    """What a group knows in its first month: the graph and the variables, with most numbers open and listed."""
    doc = design([ranged("luminosity", 0.0, "unknown")], [column("all")],
                 [hardware(dead_time={"model": "unknown"}, rate_hz="unknown")],
                 [menu_path("electrons", dict(threshold("energy", 20.0), value="unknown", unit="unknown")), menu_path("electrons_low", threshold("energy", 10.0)),
                  dict(menu_path("reference", {"op": "threshold", "variable": "unknown", "comparison": ">=", "value": "unknown"}, "reference"), budget_share="unknown")],
                 {"all": [dict(fired("trigger", {"electrons": 1.0}), or_rate_hz="unknown", pattern_table={"prescale_state": "after-prescale", "patterns": [
                     {"paths": [p], "rate_hz": "unknown", "bandwidth_Bps": "unknown"} for p in ("electrons", "electrons_low", "reference")]})]},
                 [measured("electrons", "unknown"), measured("electrons_low", "reference", sizing=sized("unknown"))],
                 [dict(follows("energy", "electrons", "electrons_low", low=5.0, plateau=30.0, cut=35.0, high=100.0), object_multiplicity="unknown")])
    doc["unresolved_inputs"] = ["high", "model", "rate_hz", "value", "unit", "variable", "budget_share", "or_rate_hz", "bandwidth_Bps", "reference_path",
                                "signal_probes", "object_multiplicity"]
    return fixtures.list_open(doc)


def behind_dead_time(path: bool = False) -> dict:
    """The hardware stage is live for 0.9 of the time. The stage behind it takes everything; its rates contain that dead time."""
    def edit(_doc: dict, ext: dict) -> None:
        fixtures.stage(ext, "hardware")["dead_time"] = {"model": "measured", "live_fraction_target": 0.85}
        ext["graph"]["stages"].append({"id": "builder", "kind": "software", "after": ["hardware"], "dead_time": {"model": "none"},
                                       "budget": {"headroom": 0.0, "rate_hz": 1.0e4, "bandwidth_Bps": 1.0e7}})
        if path:
            ext["paths"].append({"id": "build_all", "stage": "builder", "class": "event", "role": "monitoring", "prescale": 1, "seeds": [],
                                 "streams": ["monitor"], "logic": {"op": "accept"}})
        for block in (ext["rate_estimate"], *ext["robustness"]):
            block["live_time"] = [{"stage": "hardware", "condition_bin": b, "live_fraction": 0.9} for b in ("low", "high")]
            for column in block["columns"]:
                rate = 0.9 * column["stages"][0]["or_rate_hz"]
                column["stages"].append({"stage": "builder", "or_rate_hz": rate, "or_rate_uncertainty_hz": 1.0, "bandwidth_Bps": 1000.0 * rate,
                                         "bandwidth_uncertainty_Bps": 1000.0, **({"pattern_table": {"prescale_state": "after-prescale", "patterns": [
                                             {"paths": ["build_all"], "rate_hz": rate, "bandwidth_Bps": 1000.0 * rate}]}} if path else {})})
        ext["objective"]["live_fraction"]["within_bin_term"] = 0.0005
    return trigger_design(edit)


def path_behind_dead_time() -> dict:
    return behind_dead_time(path=True)


RIGHT = {  # design -> its findings; none is an error
    behind_dead_time: set(), path_behind_dead_time: set(),
    rates_only: set(), streaming_readout: set(), prescaled_menu: set(), low_intensity_paths: set(), two_paths_of_one_reference: set(),
    orbit_with_radiation_belt: set(), neutrino_telescope: set(), dark_matter_chamber: set(), beam_test: set(), fixed_target: set(),
    tag_and_probe_pair: set(), bootstrap_chain: {"warning td2_column_not_measured"}, energy_window: set(), shower_array: set(), calibration_mode: set(),
    new_path_in_one_column: set(), two_references: set(), silent_detector_part: set(), measured_seed: set(),
    any_level_one_seed: {"warning td1_cut_not_probed", "warning td5_variable_not_bound"}, upward_tracks: set(), two_front_ends: set(),
    backup_seeds: {SHARED}, seeds_by_column: {SHARED}, one_score_in_both_paths: set(),
    seeds_off_where_nothing_is_counted: {SHARED, "warning td1_column_not_counted"}, majority_bootstrap: set(), random_trigger_by_column: set(),
    simulated_study: set(), variation_of_one_kind: {"warning td4_variation_not_complete"},
    early_stage: {OPEN, "unresolved td0_input_unknown", "unresolved td1_input_unknown", "unresolved td1_reference_cuts_not_stated", "unresolved td2_input_unknown",
                  "unresolved td3_input_unknown", "unresolved td4_input_unknown", "unresolved td12_input_unknown"}}


class RightDesigns(unittest.TestCase):
    def test_each_design_gives_only_its_findings(self):
        for build, expected in RIGHT.items():
            with self.subTest(design=build.__name__):
                self.assertEqual(found(build()), expected)


    def test_a_pause_changes_nothing(self):
        """Another mode in which the whole menu is off, with no rates and no live time, adds no finding to a right design."""
        for build, expected in RIGHT.items():
            doc = build()
            ext = doc["extension"]
            ext["conditions"]["variables"].append(named("operation", "taking data", "pause"))
            for block in (*ext["prescale_columns"], *ext["conditions"].get("bins", [])):
                block["intervals"]["operation"] = {"values": ["taking data"]}
            ext["prescale_columns"].append(column("pause", tuple(p["id"] for p in ext["paths"]), operation=["pause"]))
            if "bins" in ext["conditions"]:
                ext["conditions"]["bins"].append({"id": "pause", "intervals": {"operation": {"values": ["pause"]}}})
            with self.subTest(design=build.__name__):
                self.assertEqual(found(doc), expected)


# ---- open inputs
def leaves(value, keys: tuple = ()):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, (*keys, key))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from leaves(item, (*keys, i))
    else:
        yield keys


def opened(doc: dict, *places: tuple) -> dict:
    """The document with these leaves 'unknown' and listed."""
    out = json.loads(json.dumps(doc))  # no two fields are one object
    for keys in places:
        block = out["extension"]
        for key in keys[:-1]:
            block = block[key]
        block[keys[-1]] = "unknown"
        out["unresolved_inputs"].append("$.extension" + "".join(f"[{k}]" if isinstance(k, int) else f".{k}" for k in keys))
    return out


def errors(doc: dict) -> set:
    return {f.code for f in validate_artifact(doc).findings if f.severity == "error"}


class OpenInputs(unittest.TestCase):
    def may_be_unknown(self, doc: dict) -> list:
        """The leaves that the schema lets be 'unknown'; each is also checked alone."""
        allowed = []
        for keys in leaves(doc["extension"]):
            got = errors(opened(doc, keys))
            if not any(code.startswith("schema.") for code in got):
                self.assertEqual(got, set(), keys)
                allowed.append(keys)
        return allowed

    def test_every_leaf_of_every_passing_design(self):
        designs = {**fixtures.VALID, **{build.__name__: build() for build in RIGHT}}
        for name, doc in designs.items():
            with self.subTest(design=name):
                self.assertGreater(len(self.may_be_unknown(doc)), 20)

    def test_the_leaves_of_one_object_together(self):
        """All of them, and in the smaller objects every pair."""
        for name in ("trigger_design_complete", "trigger_design_sized_by_column", "trigger_design_coincidence_veto"):
            doc = fixtures.VALID[name]
            blocks: dict = {}
            for keys in self.may_be_unknown(doc):
                blocks.setdefault(keys[:-1], []).append(keys)
            for block, places in blocks.items():
                pairs = itertools.combinations(places, 2) if len(places) <= 6 and block[0] != "robustness" else ()
                for chosen in (places, *pairs):
                    self.assertEqual(errors(opened(doc, *chosen)), set(), (name, chosen))

    def test_no_number_ends_in_an_exception(self):
        """Every number of every passing design, and of a rate table, set to a value at or beyond the end of a range: each value in
        turn, all of them in the complete design and the table."""
        extreme = (-1, 0, -0.0, 1e-320, -1e308, 1e308, 10 ** 400, float("nan"), float("inf"), -float("inf"))
        designs = {**fixtures.VALID, **{build.__name__: build() for build in RIGHT}, "rate table": fixtures.rate_table()}
        for name, doc in designs.items():
            check = check_rate_table if name == "rate table" else validate_artifact
            each = name in ("rate table", "trigger_design_complete")
            for i, keys in enumerate(leaves(doc)):
                block = doc
                for key in keys[:-1]:
                    block = block[key]
                number = block[keys[-1]]
                if isinstance(number, bool) or not isinstance(number, (int, float)):
                    continue
                for value in extreme if each else (extreme[i % len(extreme)],):
                    block[keys[-1]] = value
                    with self.subTest(design=name, keys=keys, value=str(value)[:9]):
                        check(doc)
                block[keys[-1]] = number

    def test_an_open_input_hides_no_other_error(self):
        def edited(edit):
            return trigger_design(lambda _doc, ext: edit(ext))
        muon = edited(lambda e: fixtures.plan(e, "muon_orthogonal")["sizing"].update(prescale=1, bins=[
            {"bin": b, "target_sigma": 0.001, "efficiency": 0.95, "signal_probes": 1.0e4} for b in ("first", "second")]))
        low_live = edited(lambda e: fixtures.stage(e, "hardware")["dead_time"].update(live_fraction_target=0.99))
        rate = edited(lambda e: fixtures.rate_entry(e).update(or_rate_hz=101.0))
        both_ends = edited(lambda e: fixtures.binding(e).update(plateau_end={"value": 200.0, "margin": 1.0}))
        bin_place = ("efficiency_plan", 0, "sizing", "bins", 0)
        pattern = ("rate_estimate", "columns", 0, "stages", 1, "pattern_table", "patterns", 0, "bandwidth_Bps")
        for doc, places, code in (
                (muon, [(*bin_place, "target_sigma")], "td2_target_not_met"), (muon, [(*bin_place, "signal_probes")], "td2_target_not_met"),
                (low_live, [("prescale_columns", 0, "intervals", "instantaneous_intensity", "high")], "td4_live_fraction_below_target"),
                (rate, [pattern], "td3_or_rate_mismatch"), (both_ends, [("offline_binding", 0, "plateau_threshold", "margin")], "td5_margin_not_kept"),
                (both_ends, [("paths", 0, "logic", "comparison")], "td5_margin_not_kept")):
            with self.subTest(places=places):
                self.assertEqual(errors(opened(doc, *places)), {f"trigger_design.{code}"})

    def test_an_open_category_leaves_a_pause_open(self):
        doc = opened(orbit_with_radiation_belt(), ("conditions", "bins", 1, "intervals", "region", "values", 0))
        self.assertIn("unresolved td4_input_unknown", found(doc))

    def test_names_are_not_unknown(self):
        """An id or a reference to one names something: 'unknown' names nothing."""
        for keys in (("paths", 0, "id"), ("paths", 3, "stage"), ("efficiency_plan", 0, "path"), ("rate_estimate", "samples", 0)):
            with self.subTest(keys=keys):
                self.assertEqual(errors(opened(trigger_design(), keys)), {"schema.pattern"})


if __name__ == "__main__":
    unittest.main()
