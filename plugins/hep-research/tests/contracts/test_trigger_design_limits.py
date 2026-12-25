"""trigger-design/1-rc: every limit of rules TD0 to TD13 on both sides, each part of a rule on its own, and each part of
the project check. The passing design and the project builder are in trigger_design_fixtures.py. A case is a mutation of
the passing design and the complete list of findings it must give, as 'severity code' without the prefix
'trigger_design.' and without the project-check reminders."""
from __future__ import annotations

import copy
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
import trigger_design_fixtures as fixtures  # noqa: E402
from contracts.trigger_design import PROJECT_CHECK, USAGE_COMPONENTS, check_project, check_rate_table  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from tests.protected_fixture import ProtectedProject  # noqa: E402
from trigger_design_fixtures import (all_of, binding, drop, path, plan, put, rate_entry, stage, threshold,  # noqa: E402
                                     trigger_design)

REFERENCE_METHODS = ("orthogonal-reference", "subsystem-orthogonal", "unbiased-stream", "emulation-on-unbiased")


def short(code: str) -> str:
    return code.removeprefix("trigger_design.")


def found(doc: dict) -> set:
    return {f"{f.severity} {short(f.code)}" for f in validate_artifact(doc).findings if f.code != PROJECT_CHECK}


def extension(edit):
    """A mutation written as a function of the extension only."""
    return lambda _doc, ext: edit(ext)


def muon(ext: dict) -> dict:
    return plan(ext, "muon_orthogonal")


def muon_bin(ext: dict) -> dict:
    return muon(ext)["sizing"]["bins"][0]


def tag_bin(ext: dict) -> dict:
    return plan(ext, "hardware_tag_and_probe")["sizing"]["bins"][0]


def injection_bin(ext: dict) -> dict:
    return plan(ext, "coincidence_injection")["sizing"]["bins"][0]


def coincidence(ext: dict) -> dict:
    return path(ext, "hw_coincidence")["logic"]


def accidentals(ext: dict) -> dict:
    return coincidence(ext)["accidentals"]


def hardware_dead_time(ext: dict) -> dict:
    return stage(ext, "hardware")["dead_time"]


def every_entry(ext: dict, stage_id: str) -> list:
    """The rate entries of a stage in the rate estimate and in every variation."""
    blocks = [ext["rate_estimate"], *ext["robustness"]]
    return [s for b in blocks for c in b["columns"] for s in c["stages"] if s["stage"] == stage_id]


def every_live_time(ext: dict) -> list:
    return [r for b in (ext["rate_estimate"], *ext["robustness"]) for r in b["live_time"]]


def bins(name: str, fraction: float):
    """Set muon_orthogonal's sizing to a fraction or a prescale, with probes that meet the target at 1 in 1000."""
    def edit(ext: dict) -> None:
        sizing = muon(ext)["sizing"]
        sizing.pop("prescale")
        sizing.update({name: fraction})
        sizing["bins"][0]["signal_probes"] = 1.0e8
    return extension(edit)


def seeded(ext: dict, reference: str, *prescales: int) -> None:
    """Give reference one monitoring seed per prescale: seed_0, seed_1, ... on a jet threshold."""
    names = [f"seed_{i}" for i in range(len(prescales))]
    ext["paths"] += [{"id": n, "stage": "hardware", "class": "event", "role": "monitoring", "prescale": d,
                      "logic": threshold("online_jet_et", 50.0)} for n, d in zip(names, prescales)]
    path(ext, reference)["seeds"] = names
    silent_seeds(ext, *names)


def silent_seeds(ext: dict, *names: str) -> None:
    """The table of the hardware stage names every path of the stage."""
    for i in (0, 1):
        rate_entry(ext, i, 0)["pattern_table"]["patterns"] += fixtures.silent(*names)


def sized_behind_seeds(share: float, *seeds: int, own: int = 1, stated: tuple = (), seed_of_seed: int = 0):
    """muon_orthogonal sized for share, its reference sw_jet with the prescale own behind seeds with these prescales;
    stated: the kept share that each prescale column states."""
    def edit(ext: dict) -> None:
        bins("unreduced_fraction", share)(None, ext)
        path(ext, "sw_jet")["prescale"] = own
        seeded(ext, "sw_jet", *seeds)
        if seed_of_seed:
            ext["paths"].append(dict(copy.deepcopy(path(ext, "seed_0")), id="first_seed", prescale=seed_of_seed))
            path(ext, "seed_0")["seeds"] = ["first_seed"]
            silent_seeds(ext, "first_seed")
        for column, value in zip(ext["prescale_columns"], stated):
            column["kept_shares"] = {"sw_jet": value}
    return extension(edit)


def other_random(ext: dict) -> None:
    """sw_jet behind a second random trigger, so that a change of hw_random does not reach it."""
    ext["paths"].append({"id": "other_random", "stage": "hardware", "class": "periodic-random", "role": "monitoring", "logic": {"op": "random", "rate_hz": 1.0}})
    path(ext, "sw_jet")["seeds"] = ["other_random"]
    silent_seeds(ext, "other_random")


def two_seeds_of_the_only_seed(ext: dict) -> None:
    """Move seed_1 and seed_2 from sw_jet to its seed_0."""
    path(ext, "sw_jet")["seeds"] = ["seed_0"]
    path(ext, "seed_0")["seeds"] = ["seed_1", "seed_2"]


def random_trigger(fraction: float, *seeds: int, kind: str = "random-trigger", stated: tuple = ()):
    """The front end keeps fraction by the random trigger hw_random behind seeds with these prescales."""
    def edit(ext: dict) -> None:
        sizing = plan(ext, "coincidence_unbiased")["sizing"]
        sizing.pop("prescale")
        sizing["unreduced_fraction"] = 0.001
        sizing["bins"][0]["signal_probes"] = 1.0e8
        stage(ext, "front_end")["unreduced_sample"] = {"kind": kind, "fraction": fraction, "sizing_plan": "coincidence_unbiased"}
        seeded(ext, "hw_random", *seeds)
        other_random(ext)
        for column, value in zip(ext["prescale_columns"], stated):
            column["kept_shares"] = {"hw_random": value}
    return extension(edit)


def both_sides(low: float = 40.0, high: float = 80.0, **edges):
    """sw_muon accepts online_muon_pt from 24 to 100; its plateau runs from 30 (margin 1) to 90 (margin 3)."""
    def edit(ext: dict) -> None:
        path(ext, "sw_muon")["logic"] = {"op": "and", "terms": [threshold("online_muon_pt", 24.0),
                                                              dict(threshold("online_muon_pt", 100.0), comparison="<=")]}
        limits = {"plateau_threshold": {"value": 30.0, "margin": 1.0}, "plateau_end": {"value": 90.0, "margin": 3.0}, **edges}
        binding(ext).pop("plateau_threshold")
        binding(ext).update({k: v for k, v in limits.items() if v}, cut={"low": low, "high": high})
        for row in binding(ext)["turn_on"]["bins"]:
            row["curve"] = [{"x": x, "efficiency": e} for x, e in ((10.0, 0.0), (30.0, 0.95), (90.0, 0.95), (110.0, 0.0), (200.0, 0.0))]
    return extension(edit)


def background(estimate, **extra):
    """The tag-and-probe sizing with another background treatment; estimate None leaves the method out."""
    def edit(ext: dict) -> None:
        sizing = plan(ext, "hardware_tag_and_probe")["sizing"]
        sizing.pop("background_estimate")
        sizing.pop("sideband_width_ratio")
        if estimate:
            sizing["background_estimate"] = estimate
        sizing["bins"][0].update(extra)
    return extension(edit)


def component(name: str, limit: float, usage: float | None = None):
    """Give the software stage the single budget component name; usage is written in every column and variation."""
    def edit(ext: dict) -> None:
        stage(ext, "software")["budget"] = {"headroom": 0.2, **dict.fromkeys(("rate_hz", "bandwidth_Bps", *USAGE_COMPONENTS), "not-applicable"),
                                            "farm_cores": "not-applicable", name: limit}
        if usage is not None:
            for entry in every_entry(ext, "software"):
                entry["usage"][name] = usage
    return extension(edit)


def simulated_live_fraction(value: float, target: float = 0.95, in_variation: bool = True):
    def edit(ext: dict) -> None:
        stage(ext, "hardware")["dead_time"] = {"model": "simulated", "live_fraction_target": target}
        for row in every_live_time(ext) if in_variation else ext["rate_estimate"]["live_time"]:
            row["live_fraction"] = value
        if not in_variation:
            for row in ext["robustness"][0]["live_time"]:
                row["live_fraction"] = 1.0
    return extension(edit)


def upper_threshold(cut_high: float, seed: str = ">="):
    """The software paths accept low values: a plateau up to 90 and an offline cut from above."""
    def edit(ext: dict) -> None:
        for name in ("sw_muon", "sw_muon_tight"):
            path(ext, name)["logic"] = dict(threshold("online_muon_pt", 100.0), comparison="<=")
            path(ext, name)["seeds"] = ["hw_random"]
        path(ext, "hw_muon")["streams"] = ["main"]
        path(ext, "sw_muon_loose").update(logic=dict(threshold("online_muon_pt", 120.0), comparison="<="), seeds=["hw_random"])
        falling = [{"x": x, "efficiency": e} for x, e in ((10.0, 0.95), (90.0, 0.95), (110.0, 0.0), (200.0, 0.0))]
        binding(ext).update(cut={"high": cut_high}, plateau_threshold={"value": 85.0, "margin": 3.0})
        for row in binding(ext)["turn_on"]["bins"]:
            row["curve"] = copy.deepcopy(falling)
    return extension(edit)


def bootstrap(reference: float, comparison: str = ">=", tight: float = 28.0):
    def edit(ext: dict) -> None:
        path(ext, "sw_muon_loose")["logic"] = dict(threshold("online_muon_pt", reference), comparison=comparison)
        path(ext, "sw_muon_tight")["logic"] = dict(threshold("online_muon_pt", tight), comparison=comparison)
    return extension(edit)


def method(name: str, reference: str):
    """muon_orthogonal with another method and reference, sized like the prescaled loose path when that is used."""
    def edit(ext: dict) -> None:
        muon(ext).update(method=name, reference_path=reference)
        if reference == "sw_muon_loose":
            muon(ext)["sizing"] = copy.deepcopy(plan(ext, "tight_bootstrap")["sizing"])
        ext["efficiency_plan"].append(dict(copy.deepcopy(plan(ext, "coincidence_unbiased")), id="jet_plan", reference_path="sw_jet"))
    return extension(edit)


def end_of_curve(row: int, efficiency: float):
    return extension(lambda e: binding(e)["turn_on"]["bins"][row]["curve"][-1].update(efficiency=efficiency))


def second_stage_dead_time(value: float, included: bool):
    """Two dead-time-limited stages with the same live fraction in every bin."""
    def edit(ext: dict) -> None:
        for name in ("hardware", "software"):
            stage(ext, name)["dead_time"] = {"model": "simulated", "live_fraction_target": 0.5}
        for block in (ext["rate_estimate"], *ext["robustness"]):
            block["live_time"] = [{"stage": s, "condition_bin": b, "live_fraction": value}
                                  for s in ("hardware", "software") for b in ("low", "high")]
        ext["objective"]["live_fraction"] = {"included": included}
    return extension(edit)


def declared_below_table(ext: dict) -> None:
    """The declared 198.5 Hz is inside the declared rounding of the 200 Hz of the table and inside the budget of 199 Hz."""
    ext["robustness"] = "not-applicable"
    ext["rate_estimate"]["declared_rounding"] = 0.01
    rate_entry(ext, 1)["or_rate_hz"] = 198.5
    stage(ext, "software")["budget"]["rate_hz"] = 199.0 / 0.8


def nested_coincidence(ext: dict) -> None:
    path(ext, "sw_jet")["logic"] = {"op": "or", "terms": [threshold("online_jet_et", 100.0),
                                                       {"op": "k-of-n", "k": 2, "n": 3, "cut_variables": []}]}


def coincidence_as_and(ext: dict) -> None:
    path(ext, "hw_coincidence")["logic"] = {"op": "and", "window_s": 1e-7, "terms": [
        {"op": "external", "signal": f"counter {x}", "cut_variables": ["time_difference"]} for x in "AB"]}


def self_trigger_stage(ext: dict) -> None:
    """A software stage whose path is a self-triggered channel."""
    path(ext, "sw_muon")["class"] = "self-trigger-channel"


def plan_combination(kind: str, **extra):
    return put(muon, combination={"built_from": kind, **extra})


PROBED, NO_THRESHOLD = "warning td5_variable_not_bound", "warning td5_plateau_threshold_not_stated"
PARAMETER, ROLES = "warning td0_logic_parameter_not_stated", "warning td13_sample_roles_differ"
SIGMA = (0.95 * 0.05 / 1.0e4) ** 0.5  # muon_orthogonal: efficiency 0.95 with 10000 probes
LOOSER, SHARE, TARGET = "error td1_reference_not_looser", "error td2_prescale_larger_than_sized", "error td2_target_not_met"
INCOMPLETE, RATE, OVER = "error td2_sizing_incomplete", "error td3_or_rate_mismatch", "error td4_budget_exceeded"
LIVE, PLATEAU, STATED = "error td4_live_fraction_below_target", "error td5_off_plateau", "error td7_statement_missing"
BROKEN, REPEATED = "error td0_unresolved_id", "error td0_repeated_row"
OPEN_SHARE, OPEN_FRACTION = "unresolved td2_kept_share_not_stated", "unresolved td8_kept_share_not_stated"
NOT_KEPT, MARGIN = "error td8_fraction_not_kept", "error td5_margin_not_kept"

CASES = {
    # TD0
    "k of n above n": (put(coincidence, k=9), {"error td0_logic_incomplete"}),
    "k of n equal to n": (put(coincidence, k=8), set()),
    "interval of another kind": (extension(lambda e: e["prescale_columns"][0].update(intervals={"instantaneous_intensity": {"values": ["a"]}})),
                                 {"error td0_condition_interval"}),
    "interval of an unknown variable": (extension(lambda e: e["prescale_columns"][0]["intervals"].update(other={"low": 0.0})),
                                        {"error td0_condition_interval"}),
    "empty interval": (extension(lambda e: e["prescale_columns"][0]["intervals"]["instantaneous_intensity"].update(low=10.0)),
                       {"error td0_condition_interval"}),
    "live time of an absent bin": (extension(lambda e: e["rate_estimate"]["live_time"][0].update(condition_bin="absent")), {BROKEN}),
    "live time of an absent stage": (extension(lambda e: e["rate_estimate"]["live_time"][0].update(stage="absent")), {BROKEN}),
    "absent rate sample": (extension(lambda e: e["rate_estimate"].update(samples=["absent"])), {BROKEN}),
    "absent sizing sample": (extension(lambda e: muon(e)["sizing"].update(samples=["absent"])), {BROKEN}),
    "absent optimization sample": (extension(lambda e: e["optimization"].update(optimization_samples=["absent"])), {BROKEN}),
    "absent online sample": (extension(lambda e: e["online_inputs"]["data_model_agreement"][0].update(sample="absent")), {BROKEN}),
    "absent emulated path": (extension(lambda e: e["online_inputs"]["emulator_agreement"][0].update(path="absent")), {BROKEN}),
    "absent upstream stage": (extension(lambda e: stage(e, "software").update(after=["absent"])), {BROKEN}),
    "absent stage of a path": (put(lambda e: path(e, "sw_jet"), stage="absent"), {BROKEN}),
    "absent stream": (put(lambda e: path(e, "sw_jet"), streams=["absent"]), {BROKEN}),
    "absent path in the prescales": (extension(lambda e: e["prescale_columns"][0]["prescales"].update(absent=2)), {BROKEN}),
    "absent reference": (put(muon, reference_path="absent"), {BROKEN}),
    "absent bound path": (put(binding, paths=["absent"]), {BROKEN}),
    "absent sizing plan": (put(lambda e: stage(e, "front_end")["unreduced_sample"], sizing_plan="absent"), {BROKEN}),
    "absent rate column": (extension(lambda e: e["rate_estimate"]["columns"][0].update(column="absent")), {BROKEN}),
    "path of another stage in a table": (extension(lambda e: rate_entry(e)["pattern_table"]["patterns"][0].update(paths=["hw_muon"])), {BROKEN}),
    "absent menu path": (all_of(fixtures.incremental, extension(lambda e: e["existing_menu"]["paths"].append("absent"))), {BROKEN}),
    # TD0, every keyed list
    "repeated stage in a column": (extension(lambda e: e["rate_estimate"]["columns"][0]["stages"].append(copy.deepcopy(rate_entry(e)))), {REPEATED}),
    "repeated column in a variation": (extension(lambda e: e["robustness"][0]["columns"].append(copy.deepcopy(e["robustness"][0]["columns"][0]))),
                                       {REPEATED}),
    "repeated live time in a variation": (extension(lambda e: e["robustness"][0]["live_time"].append(dict(e["robustness"][0]["live_time"][0]))),
                                          {REPEATED}),
    "repeated path rate": (extension(lambda e: rate_entry(e)["paths"].append(dict(rate_entry(e)["paths"][0]))), {REPEATED}),
    "repeated target": (extension(lambda e: e["robustness"][0]["targets"].append(dict(e["robustness"][0]["targets"][0]))), {REPEATED}),
    "repeated condition variable": (extension(lambda e: e["conditions"]["variables"].append(dict(e["conditions"]["variables"][0]))), {REPEATED}),
    "repeated sizing bin": (extension(lambda e: muon(e)["sizing"]["bins"].append(dict(muon_bin(e)))), {REPEATED}),
    "repeated turn-on bin": (extension(lambda e: binding(e)["turn_on"]["bins"].append(copy.deepcopy(binding(e)["turn_on"]["bins"][0]))), {REPEATED}),
    "repeated signal": (extension(lambda e: e["objective"]["signals"].append(dict(e["objective"]["signals"][0]))), {"error td0_duplicate_id"}),
    "repeated search variable": (extension(lambda e: e["optimization"]["search_space"].append(dict(e["optimization"]["search_space"][0]))),
                                 {REPEATED}),
    "repeated stage input": (extension(lambda e: stage(e, "hardware")["inputs"].append(dict(stage(e, "hardware")["inputs"][0]))), {REPEATED}),
    "repeated online input": (extension(lambda e: e["online_inputs"]["data_model_agreement"].append(
        dict(e["online_inputs"]["data_model_agreement"][0]))), {REPEATED}),
    "repeated emulated path": (extension(lambda e: e["online_inputs"]["emulator_agreement"].append(
        dict(e["online_inputs"]["emulator_agreement"][0]))), {REPEATED}),
    # TD1
    "no probed variable": (drop(lambda e: path(e, "hw_coincidence"), "probed_variables"), {"error td1_probed_variables_missing"}),
    "cut that is not probed": (put(lambda e: path(e, "sw_muon"), probed_variables=["other"]), {"warning td1_cut_not_probed", "warning td1_probed_not_cut"}),
    **{f"{m}, independent reference": (method(m, "sw_jet"), set()) for m in REFERENCE_METHODS},
    **{f"{m}, reference cuts on the probed variable": (method(m, "sw_muon_loose"), {"error td1_reference_not_independent"})
       for m in REFERENCE_METHODS},
    "listed cut variable of an opaque reference": (put(lambda e: path(e, "sw_jet"), logic={"op": "external", "signal": "x", "cut_variables": ["online_muon_pt"]}),
                                                   {"error td1_reference_not_independent"}),
    "opaque reference that lists its variables": (put(lambda e: path(e, "sw_jet"), logic={"op": "external", "signal": "x", "cut_variables": ["jet_shape"]}), set()),
    "opaque seed of a reference": (extension(lambda e: (path(e, "sw_jet").update(seeds=["hw_coincidence"]), coincidence(e).pop("cut_variables"))),
                                   {"unresolved td1_reference_cuts_not_stated", "unresolved td1_path_cuts_not_stated", "unresolved td5_binding_not_linked"}),
    **{f"opaque reference: {op}": (put(lambda e: path(e, "sw_jet"), logic=node), {"unresolved td1_reference_cuts_not_stated"} | more)
       for op, node, more in (("score", {"op": "score"}, {PARAMETER}), ("window-multiplicity", {"op": "window-multiplicity"}, {PARAMETER}),
                              ("inside and", {"op": "and", "terms": [threshold("online_jet_et", 100.0), {"op": "external", "signal": "x"}]}, set()))},
    "reference left out": (drop(muon, "reference_path"), {"error td1_reference_missing", "unresolved td2_path_not_sized"}),
    "path as its own reference": (put(muon, reference_path="sw_muon"), {"error td1_reference_missing", "unresolved td2_path_not_sized"}),
    "tag and probe not declared": (drop(lambda e: plan(e, "hardware_tag_and_probe"), "tag_and_probe"), {"error td1_tag_and_probe_missing"}),
    "calibration source not described": (extension(lambda e: (plan(e, "coincidence_injection").update(method="calibration-source"),
                                                             plan(e, "coincidence_injection").pop("injection"))), {"error td1_injection_missing"}),
    "calibration source": (put(lambda e: plan(e, "coincidence_injection"), method="calibration-source"), set()),
    "chain not declared": (drop(lambda e: plan(e, "tight_bootstrap"), "chain"), {"error td1_chain_missing"}),
    "chain on another variable": (put(lambda e: plan(e, "tight_bootstrap")["chain"], variable="other"), {LOOSER}),
    "measured non-nested term": (put(lambda e: plan(e, "tight_bootstrap")["chain"], nested=False,
                                     non_nested_term={"value": 0.01, "uncertainty": 0.001}), set()),
    "bootstrap reference just looser": (bootstrap(27.9), set()),
    "bootstrap reference at the threshold": (bootstrap(28.0), {LOOSER}),
    "bootstrap reference between the seed and the path": (bootstrap(24.0), set()),
    "bootstrap with <=, looser": (bootstrap(28.1, "<="), set()),
    "bootstrap with <=, equal": (bootstrap(28.0, "<="), {LOOSER}),
    "seed tighter than the path": (all_of(put(lambda e: path(e, "hw_muon")["logic"], value=26.0), bootstrap(24.5, tight=24.0),
                                          put(lambda e: path(e, "sw_muon_loose"), seeds=["hw_random"])), {"warning td1_chain_not_nested"}),
    "seed tighter than the path, and among the seeds of the reference": (all_of(put(lambda e: path(e, "hw_muon")["logic"], value=26.0), bootstrap(
        24.5, tight=24.0), put(lambda e: path(e, "sw_muon_loose"), seeds=[])), {LOOSER}),
    "seed of the reference tighter than its own cut": (all_of(put(lambda e: path(e, "sw_muon_loose"), seeds=["sw_muon_tight"])), {LOOSER}),
    "bias at three standard deviations": (put(lambda e: muon(e)["bias_check"], result={"difference": 0.375, "uncertainty": 0.125}), set()),
    "negative bias above three standard deviations": (put(lambda e: muon(e)["bias_check"], result={"difference": -0.376, "uncertainty": 0.125}),
                                             {"warning td1_bias_check_significant"}),
    "bias check without its file": (drop(lambda e: muon(e)["bias_check"], "file"), {"error td1_bias_check_result_missing"}),
    "no rule for events that fire both": (drop(muon, "both_fired_rule"), {"warning td1_both_fired_rule_missing"}),
    # TD2
    "unbiased path without a share": (drop(lambda e: path(e, "hw_random"), "budget_share"), {"error td2_budget_share_missing"}),
    "sigma at the target": (put(muon_bin, target_sigma=SIGMA), set()),
    "sigma above the target": (put(muon_bin, target_sigma=SIGMA * (1.0 - 1e-6)), {TARGET}),
    "second bin misses the target": (extension(lambda e: muon(e)["sizing"]["bins"].append(dict(muon_bin(e), bin="second", signal_probes=100.0))),
                                     {TARGET, "error td2_too_few_events"}),
    "fraction enough": (put(injection_bin, signal_probes=3.7e5), set()),
    "fraction not enough": (put(injection_bin, signal_probes=3.5e5), {TARGET}),
    "weights within the target": (put(lambda e: muon(e)["sizing"], weight_inflation=5.2), set()),
    "weights above the target": (put(lambda e: muon(e)["sizing"], weight_inflation=5.3), {TARGET}),
    "weight inflation one": (put(lambda e: muon(e)["sizing"], weight_inflation=1.0), set()),
    "weight inflation below one": (put(lambda e: muon(e)["sizing"], weight_inflation=0.999), {"error td2_weight_inflation"}),
    "required events reached": (put(muon_bin, required_reference_events=10000), set()),
    "required events missed": (put(muon_bin, required_reference_events=10001), {"error td2_too_few_events"}),
    "background known": (background("known"), set()),
    "background without a method": (background(None), {INCOMPLETE}),
    "background with method none": (background("none"), {INCOMPLETE}),
    "background only under the failing probes": (background(None, background_pass=0.0), {INCOMPLETE}),
    "no background and method none": (background("none", background_pass=0.0, background_fail=0.0), set()),
    "no background and no method": (background(None, background_pass=0.0, background_fail=0.0), {"unresolved td2_background_not_stated"}),
    "sideband without its width": (background("sideband"), {INCOMPLETE}),
    "fitted without its variance": (background("fitted"), {INCOMPLETE}),
    "fitted variance within the target": (background("fitted", fitted_background_variance=2.9e-6), set()),
    "fitted variance above the target": (background("fitted", fitted_background_variance=3.1e-6), {TARGET}),
    "fitted variance is of the kept sample": (all_of(background("fitted", fitted_background_variance=2.9e-6, signal_probes=1.0e5, background_pass=5.0e3,
                                                            background_fail=5.0e3), put(lambda e: plan(e, "hardware_tag_and_probe")["sizing"], prescale=10)),
                                              set()),
    "fraction and prescale": (put(lambda e: muon(e)["sizing"], unreduced_fraction=1.0), {INCOMPLETE}),
    "neither fraction nor prescale": (drop(lambda e: muon(e)["sizing"], "prescale"), {INCOMPLETE}),
    "prescale at the sized fraction": (all_of(bins("unreduced_fraction", 0.001), put(lambda e: path(e, "sw_jet"), prescale=1000)), set()),
    "prescale above the sized fraction": (all_of(bins("unreduced_fraction", 0.001), put(lambda e: path(e, "sw_jet"), prescale=1001)), {SHARE}),
    "prescale at the sized prescale": (all_of(bins("prescale", 1000), put(lambda e: path(e, "sw_jet"), prescale=1000)), set()),
    "prescale above the sized one in one column": (extension(lambda e: e["prescale_columns"][0]["prescales"].update(sw_jet=2)), {SHARE, "warning td2_prescale_assumed"}),
    "seed of a reference switched off": (extension(lambda e: seeded(e, "sw_jet", 0)), {"error td2_path_switched_off"}),
    "unbiased path that no plan uses switched off": (extension(lambda e: (
        e["efficiency_plan"].remove(plan(e, "coincidence_unbiased")), path(e, "hw_random").update(prescale=0), other_random(e))),
        {"error td2_path_switched_off", "unresolved td2_path_not_sized", "error td3_switched_off_path_fires"}),
    # TD2, a reference behind seeds: at most 1/d_ref times min(1, sum of the seeds' kept shares)
    "one seed, at the product": (sized_behind_seeds(0.05, 10, own=2), set()),
    "one seed, above the product": (sized_behind_seeds(0.0501, 10, own=2), {SHARE}),
    "seed of a seed, at the product": (sized_behind_seeds(0.02, 10, seed_of_seed=5), set()),
    "seed of a seed, above the product": (sized_behind_seeds(0.0201, 10, seed_of_seed=5), {SHARE}),
    "two seeds, at the smallest seed share": (sized_behind_seeds(0.05, 10, 5, own=2), set()),
    "two seeds, above the smallest seed share": (sized_behind_seeds(0.0501, 10, 5, own=2), {OPEN_SHARE}),
    "two seeds, at the largest seed share": (sized_behind_seeds(0.1, 10, 5, own=2), {OPEN_SHARE}),
    "two seeds, the loose one fires for few events": (sized_behind_seeds(0.4, 2, 100), {OPEN_SHARE}),  # 0.5 for 1 %, 0.01 for 99 %
    "two equal seeds, at their share": (sized_behind_seeds(0.05, 10, 10, own=2), set()),
    "two equal seeds, above their share": (sized_behind_seeds(0.0501, 10, 10, own=2), {OPEN_SHARE}),
    "nested seeds, at the smallest share": (sized_behind_seeds(0.02, 10, 4, seed_of_seed=5), set()),
    "nested seeds, above the smallest share": (sized_behind_seeds(0.0201, 10, 4, seed_of_seed=5), {OPEN_SHARE}),
    "nested seeds, at the bound": (sized_behind_seeds(0.27, 10, 4, seed_of_seed=5), {OPEN_SHARE}),
    "nested seeds, above the bound": (sized_behind_seeds(0.2701, 10, 4, seed_of_seed=5), {SHARE}),
    "two seeds of the only seed, at the smallest share": (all_of(sized_behind_seeds(0.05, 2, 10, 5), extension(two_seeds_of_the_only_seed)), set()),
    "two seeds of the only seed, above the smallest share": (all_of(sized_behind_seeds(0.0501, 2, 10, 5), extension(two_seeds_of_the_only_seed)),
                                                             {OPEN_SHARE}),
    "two seeds, at the bound": (sized_behind_seeds(0.15, 10, 5, own=2), {OPEN_SHARE}),
    "two seeds, above the bound": (sized_behind_seeds(0.1501, 10, 5, own=2), {SHARE}),
    "three seeds, at the bound 1 of their sum": (sized_behind_seeds(0.5, 2, 2, 2, own=2), {OPEN_SHARE}),
    "three seeds, above the bound 1 of their sum": (sized_behind_seeds(0.5001, 2, 2, 2, own=2), {SHARE}),
    "two seeds, one of them not prescaled, at the smallest share": (sized_behind_seeds(0.05, 10, 1, own=2), set()),
    "two seeds, one of them not prescaled, at the bound": (sized_behind_seeds(0.5, 10, 1, own=2), {OPEN_SHARE}),
    "two seeds, one of them not prescaled, above": (sized_behind_seeds(0.5001, 10, 1, own=2), {SHARE}),
    "two seeds, one switched off": (sized_behind_seeds(0.001, 10, 0), {OPEN_SHARE}),
    "two seeds, one switched off, at the bound": (sized_behind_seeds(0.1, 10, 0), {OPEN_SHARE}),
    "two seeds, one switched off, stated": (sized_behind_seeds(0.05, 10, 0, stated=(0.05, 0.05)), set()),
    "two seeds, one switched off, above": (sized_behind_seeds(0.1001, 10, 0), {SHARE}),
    "two seeds, both switched off": (sized_behind_seeds(0.1, 0, 0), {"error td2_path_switched_off"}),
    "two seeds, larger prescale in one column": (all_of(sized_behind_seeds(0.1, 10, 5), extension(
        lambda e: e["prescale_columns"][1].update(prescales={"seed_1": 20, "sw_muon_loose": 20}))), {OPEN_SHARE}),
    "stated share, reached": (sized_behind_seeds(0.25, 10, 5, stated=(0.25, 0.26)), set()),
    "stated share, exceeded": (sized_behind_seeds(0.2501, 10, 5, stated=(0.25, 0.26)), {SHARE}),
    "share stated in one column only": (sized_behind_seeds(0.25, 10, 5, stated=(0.25,)), {OPEN_SHARE}),
    "stated share at the bound": (sized_behind_seeds(0.1, 10, 5, stated=(0.3, 0.3)), set()),
    "stated share above the bound": (sized_behind_seeds(0.1, 10, 5, stated=(0.3001, 0.3)), {"error td2_stated_share_too_large"}),
    "share stated for an absent path": (extension(lambda e: e["prescale_columns"][0].update(kept_shares={"absent": 0.1})), {BROKEN}),
    # TD3
    "rate inside 1e-9": (put(rate_entry, or_rate_hz=100.0 * (1.0 + 8e-10)), set()),
    "rate outside 1e-9": (put(rate_entry, or_rate_hz=100.0 * (1.0 + 1.2e-9)), {RATE}),
    "rate inside the declared rounding": (all_of(put(rate_entry, or_rate_hz=100.09), extension(lambda e: e["rate_estimate"].update(declared_rounding=1e-3))),
                                          set()),
    "rate beyond any allowed rounding, rounding unknown": (lambda d, e: (
        d.update(unresolved_inputs=["declared_rounding"]), e["rate_estimate"].update(declared_rounding="unknown"),
        rate_entry(e).update(or_rate_hz=102.0)), {RATE, "unresolved input_unresolved"}),
    "rate outside the declared rounding": (all_of(put(rate_entry, or_rate_hz=100.11), extension(lambda e: e["rate_estimate"].update(declared_rounding=1e-3))),
                                           {RATE}),
    "first stage of a column": (put(lambda e: rate_entry(e, 0, 0), or_rate_hz=1001.0), {RATE}),
    "last column": (put(lambda e: rate_entry(e, 1, 1), or_rate_hz=201.0), {RATE}),
    "path rate": (put(lambda e: rate_entry(e)["paths"][0], rate_hz=91.0), {"error td3_path_rate_mismatch"}),
    "stream split that does not add up": (all_of(fixtures.raw_bits("independent-random"), extension(
        lambda e: rate_entry(e)["pattern_table"]["patterns"][2]["stream_bandwidth_Bps"].update(main=1.0e4))), {"error td3_table_incomplete"}),
    "stream split with a stream of no path": (extension(lambda e: rate_entry(e)["pattern_table"]["patterns"][0].update(
        stream_bandwidth_Bps={"monitor": 6.0e4})), {"error td3_table_incomplete"}),
    "stream split with one stream too many": (extension(lambda e: rate_entry(e)["pattern_table"]["patterns"][0].update(
        stream_bandwidth_Bps={"main": rate_entry(e)["pattern_table"]["patterns"][0]["bandwidth_Bps"], "monitor": 0.0})), {"error td3_table_incomplete"}),
    "raw bits without a split": (all_of(fixtures.raw_bits("independent-random"), extension(
        lambda e: rate_entry(e)["pattern_table"]["patterns"][2].pop("stream_bandwidth_Bps"))), {"error td3_table_incomplete"}),
    "raw bits without a model": (all_of(fixtures.raw_bits("independent-random"), extension(
        lambda e: rate_entry(e)["pattern_table"].pop("prescale_model"))), {"error td3_table_incomplete"}),
    "new path without its unique rate": (all_of(fixtures.incremental, extension(lambda e: rate_entry(e)["paths"][1].pop("unique_rate_hz"))),
                                         {"error td3_unique_rate_missing"}),
    "no bandwidth taken from the menu": (all_of(fixtures.incremental, extension(lambda e: rate_entry(e).pop("bandwidth_taken_from_existing_Bps"))),
                                         {"error td3_unique_rate_missing"}),
    "no rate estimate": (extension(lambda e: e.pop("rate_estimate")), {"error td3_rate_estimate_missing", ROLES}),
    # TD4: used 220 Hz, 2.42e5 B/s and 33 cores in the variation; allowed is 0.8 of the limit
    **{f"{name} at its limit": (component(name, limit, usage), set()) for name, limit, usage in (
        ("rate_hz", 275.0, None), ("bandwidth_Bps", 302500.0, None), ("cpu_s_per_event", 0.01875, None), ("farm_cores", 41.25, None),
        ("latency_s", 1.25, 1.0), ("buffer_s", 1.25, 1.0), ("buffer_bytes", 1.25, 1.0), ("storage_or_downlink_Bps", 1.25, 1.0))},
    **{f"{name} above its limit": (component(name, limit, usage), {OVER}) for name, limit, usage in (
        ("rate_hz", 274.9, None), ("bandwidth_Bps", 302400.0, None), ("cpu_s_per_event", 0.01874, None), ("farm_cores", 41.24, None),
        ("latency_s", 1.249, 1.0), ("buffer_s", 1.249, 1.0), ("buffer_bytes", 1.249, 1.0), ("storage_or_downlink_Bps", 1.249, 1.0))},
    "no headroom": (drop(lambda e: stage(e, "software")["budget"], "headroom"), {"error td4_headroom_missing"}),
    "the table decides, not the declared rate": (extension(declared_below_table), {OVER}),
    "non-paralyzable at 0.9783": (put(hardware_dead_time, live_fraction_target=0.9783), set()),
    "paralyzable at 0.9783": (put(hardware_dead_time, live_fraction_target=0.9783, model="paralyzable"), {LIVE}),
    "simulated live fraction at the target": (simulated_live_fraction(0.95), set()),
    "simulated live fraction below the target": (simulated_live_fraction(0.9499), {LIVE}),
    "live fraction below the target in the variation only": (put(hardware_dead_time, live_fraction_target=0.9795), {LIVE}),
    "live time of a bin left out": (extension(lambda e: e["rate_estimate"]["live_time"].pop()), {"error td4_live_time_missing"}),
    "live time of a variation left out": (extension(lambda e: e["robustness"][0]["live_time"].pop()), {"error td4_live_time_missing"}),
    "no live-fraction target": (drop(hardware_dead_time, "live_fraction_target"), {"error td4_live_fraction_target_missing"}),
    "no dead time": (drop(hardware_dead_time, "tau_s"), {"error td4_live_fraction_target_missing"}),
    "target of a variation at its minimum": (extension(lambda e: e["robustness"][0]["targets"][0].update(value=0.7)), set()),
    "live fraction of a variation that need not hold": (extension(lambda e: (e["robustness"][0].update(must_hold=False),
                                                                           hardware_dead_time(e).update(live_fraction_target=0.9795))),
                                                        {"warning td4_live_fraction_below_target"}),
    "no rates of a stage whose budget is left out": (extension(lambda e: (stage(e, "software").pop("budget"), [c["stages"].pop() for b in (
        e["rate_estimate"], e["robustness"][0]) for c in b["columns"]])), {"unresolved td4_budget_not_stated", "unresolved td4_stage_rates_not_stated"}),
    "empty robustness block": (extension(lambda e: e.update(robustness=[])), {"error schema.any_of"}),
    # TD5: plateau 0.95 (central) and 0.90 (forward)
    "end of the range inside 0.01": (end_of_curve(1, 0.9 * 0.9901), set()),
    "end of the range outside 0.01": (end_of_curve(1, 0.9 * 0.9899), {PLATEAU}),
    "first bin falls": (end_of_curve(0, 0.95 * 0.9899), {PLATEAU}),
    "end of the range inside a stated 0.05": (all_of(fixtures.wide_plateau, end_of_curve(1, 0.9 * 0.951)), set()),
    "end of the range outside a stated 0.05": (all_of(fixtures.wide_plateau, end_of_curve(1, 0.9 * 0.949)), {PLATEAU}),
    "wide plateau without a shape uncertainty": (all_of(fixtures.wide_plateau, drop(binding, "shape_uncertainty")), {"error td5_shape_uncertainty_missing"}),
    "plateau below the cut range": (extension(lambda e: binding(e)["turn_on"]["bins"][0].update(curve=[
        {"x": x, "efficiency": y} for x, y in ((10.0, 0.0), (20.0, 0.95), (30.0, 0.9), (200.0, 0.9))])), {PLATEAU}),
    "no turn-on": (drop(binding, "turn_on"), {"error td5_turn_on_missing"}),
    "no analysis range": (drop(binding, "analysis_range"), {"error td5_turn_on_missing"}),
    "curve ends early": (extension(lambda e: binding(e)["turn_on"]["bins"][0]["curve"][-1].update(x=199.0)), {"error td5_curve_incomplete"}),
    "curve starts late": (extension(lambda e: binding(e)["turn_on"]["bins"][0]["curve"][0].update(x=11.0)), {"error td5_curve_incomplete"}),
    "curve not in order": (extension(lambda e: binding(e)["turn_on"]["bins"][0]["curve"][1].update(x=31.0)), {"error td5_curve_incomplete"}),
    "empty selection": (put(binding, cut={"low": 200.0}), {"error td5_selected_range_empty"}),
    "offline variable named like the trigger variable": (extension(lambda e: (binding(e).pop("trigger_variables"), binding(e).pop("plateau_threshold"),
                                                                            binding(e).update(variable="online_muon_pt", cut={"low": 26.0}))), {PLATEAU, NO_THRESHOLD}),
    "variable that no binding follows": (drop(binding, "trigger_variables"), {PROBED, "unresolved td5_binding_not_linked"}),
    "cut at the margin": (put(binding, cut={"low": 31.0}), set()),
    "cut inside the margin": (put(binding, cut={"low": 30.99}), {"error td5_margin_not_kept"}),
    "upper cut at the margin": (upper_threshold(82.0), set()),
    "upper cut inside the margin": (upper_threshold(82.1), {"error td5_margin_not_kept"}),
    "both sides, low cut at the margin": (both_sides(low=31.0), set()),
    "both sides, low cut inside the margin": (both_sides(low=30.99), {MARGIN}),
    "both sides, high cut at the margin": (both_sides(high=87.0), set()),
    "both sides, high cut inside the margin": (both_sides(high=87.01), {MARGIN}),
    "both sides, end of the plateau left out": (both_sides(plateau_end=None), {"unresolved td5_plateau_side_not_stated"}),
    "both sides, start of the plateau left out": (both_sides(plateau_threshold=None), {"unresolved td5_plateau_side_not_stated"}),
    "both sides, the curve alone": (both_sides(plateau_end=None, plateau_threshold=None), {NO_THRESHOLD}),
    "end of the plateau with >= cuts only, at the margin": (put(binding, plateau_end={"value": 205.0, "margin": 5.0}), set()),
    "end of the plateau with >= cuts only, inside the margin": (put(binding, plateau_end={"value": 205.0, "margin": 5.1}), {MARGIN}),
    "turn-on applied": (put(binding, turn_on_applied=True, shape_uncertainty=0.02, cut={"low": 20.0}), set()),
    # TD6
    "measurement sample in the optimization": (extension(lambda e: e["samples"][0]["roles"].append("measurement")), {"error td6_measurement_sample_used"}),
    "effective size at the minimum": (all_of(fixtures.cross_fitted, extension(lambda e: e["optimization"]["cross_fitting"].update(effective_size=100.0))), set()),
    "effective size left out": (all_of(fixtures.cross_fitted, extension(lambda e: e["optimization"]["cross_fitting"].pop("effective_size"))),
                                {"error td6_cross_fitting_too_small"}),
    "no optimization": (extension(lambda e: e.pop("optimization")), {"error td6_optimization_missing", "unresolved td13_sample_not_named", ROLES}),
    # TD7
    "validity at 0.01": (put(accidentals, validity_variable=0.01, relative_bound=0.02), set()),
    "validity above 0.01": (put(accidentals, validity_variable=0.0101, relative_bound=0.0202, within_validity=False), {"error td7_formula_outside_validity"}),
    "flag true above 0.01": (put(accidentals, treatment="exact", validity_variable=0.0101), {"error td7_validity_flag_wrong"}),
    "bound too small": (put(accidentals, relative_bound=0.0079), {"error td7_bound_too_small"}),
    "formula without its variable": (extension(lambda e: (accidentals(e).pop("validity_variable"), accidentals(e).update(within_validity=False))),
                                     {"error td7_validity_variable_missing"}),
    "flag true without its variable": (extension(lambda e: (accidentals(e).pop("validity_variable"), accidentals(e).update(treatment="exact"))),
                                       {"error td7_validity_variable_missing"}),
    **{f"accidentals without {key}": (drop(accidentals, key), {STATED}) for key in (
        "rate_hz", "treatment", "window_convention", "window_s", "retriggering", "within_validity", "relative_bound")},
    "no independence assumption": (drop(lambda e: coincidence(e)["channel_independence"], "assumption"), {STATED}),
    "no independence test": (drop(lambda e: coincidence(e)["channel_independence"], "test"), {STATED}),
    "independence test without a result": (drop(lambda e: coincidence(e)["channel_independence"]["test"], "result"), {STATED}),
    **{f"veto without {key}": (all_of(fixtures.veto, drop(coincidence, key)), {STATED}) for key in ("random_veto_loss", "veto_self_inefficiency")},
    "coincidence inside an or": (extension(nested_coincidence), {STATED}),
    "coincidence written as and": (all_of(extension(coincidence_as_and), extension(lambda e: e["offline_binding"].pop())), {
        "warning td7_window_without_coincidence", PROBED}),
    # TD8
    "self-triggered channel": (extension(self_trigger_stage), {"error td8_unreduced_sample_missing"}),
    "unreduced fraction zero": (put(lambda e: stage(e, "front_end")["unreduced_sample"], fraction=0), {"error td8_unreduced_sample_missing"}),
    "unreduced fraction just below the sizing": (put(lambda e: stage(e, "front_end")["unreduced_sample"], fraction=0.00999), {"error td8_fraction_too_small"}),
    "fraction sized as a prescale": (extension(lambda e: (plan(e, "coincidence_injection")["sizing"].pop("unreduced_fraction"),
                                                        plan(e, "coincidence_injection")["sizing"].update(prescale=100))), set()),
    "fraction below a sized prescale": (extension(lambda e: (plan(e, "coincidence_injection")["sizing"].pop("unreduced_fraction"),
                                                           plan(e, "coincidence_injection")["sizing"].update(prescale=99))), {"error td8_fraction_too_small"}),
    "random trigger, at its kept share": (random_trigger(0.02, 50), set()),
    "random trigger, above its kept share": (random_trigger(0.0201, 50), {NOT_KEPT}),
    "random trigger behind two seeds, at the smallest share": (random_trigger(0.01, 50, 100), set()),
    "random trigger behind two seeds, above the smallest share": (random_trigger(0.0101, 50, 100), {OPEN_FRACTION}),
    "random trigger behind two seeds, at the largest share": (random_trigger(0.02, 50, 100), {OPEN_FRACTION}),
    "random trigger behind two seeds, one switched off": (random_trigger(0.002, 50, 0), {OPEN_FRACTION, OPEN_SHARE}),
    "random trigger behind two seeds, at the bound": (random_trigger(0.03, 50, 100), {OPEN_FRACTION}),
    "random trigger behind two seeds, above the bound": (random_trigger(0.0301, 50, 100), {NOT_KEPT}),
    "random trigger behind two seeds, stated": (random_trigger(0.025, 50, 100, stated=(0.025, 0.025)), set()),
    "random trigger behind two seeds, above the stated share": (random_trigger(0.0251, 50, 100, stated=(0.025, 0.025)), {NOT_KEPT}),
    "unreduced fraction that no trigger selects": (random_trigger(0.5, 50, kind="unreduced"), set()),
    "fraction with a plan that is not sized": (drop(lambda e: plan(e, "coincidence_injection"), "sizing"),
                                               {"error td2_sizing_missing", "error td8_fraction_not_sized"}),
    # TD10
    "simulation in one column": (extension(lambda e: e["rate_estimate"]["columns"][1].update(source_class="simulation")), {"error td10_not_provisional"}),
    "simulation in a variation": (extension(lambda e: e["robustness"][0]["columns"][1].update(source_class="simulation")), {"error td10_not_provisional"}),
    "synthetic zero-bias sample": (extension(lambda e: (e["rate_estimate"].update(source_class="zero-bias"), e["samples"][0].update(origin="synthetic"))), set()),
    # TD11
    "live fraction 0.99 left out of the objective": (all_of(simulated_live_fraction(0.99), put(lambda e: e["objective"], live_fraction={"included": False})), set()),
    "live fraction 0.9899 left out of the objective": (all_of(simulated_live_fraction(0.9899), put(lambda e: e["objective"], live_fraction={"included": False})),
                                                       {"error td11_live_fraction_missing"}),
    "live fraction low in the first bin only": (all_of(simulated_live_fraction(1.0), extension(
        lambda e: (e["rate_estimate"]["live_time"][0].update(live_fraction=0.96), e["objective"].pop("live_fraction")))), {"error td11_live_fraction_missing"}),
    "two stages at 0.994": (second_stage_dead_time(0.994, included=False), {"error td11_live_fraction_missing"}),
    "two stages at 0.996": (second_stage_dead_time(0.996, included=False), set()),
    # TD12
    "event-level measurement": (plan_combination("event-level-measurement"), set()),
    "plan built from path factors": (plan_combination("per-path-factors"), {"error td12_independence_not_tested"}),
    "plan built from object factors, no assumption": (plan_combination("per-object-factors", independence_test=fixtures.file_ref("independence_test.json")),
                                                      {"error td12_independence_not_tested"}),
    "one object": (extension(lambda e: (binding(e).pop("combination"), binding(e).update(object_multiplicity=1))), set()),
    # omissions with an explicit statement
    "budget of a stage does not apply": (extension(lambda e: (stage(e, "software").update(budget="not-applicable"), [c["stages"].pop() for b in (
        e["rate_estimate"], e["robustness"][0]) for c in b["columns"]])), set()),
    "robustness does not apply": (extension(lambda e: e.update(robustness="not-applicable")), set()),
    "offline binding does not apply": (extension(lambda e: e.update(offline_binding="not-applicable")), {PROBED}),
    "online inputs do not apply": (extension(lambda e: e.update(online_inputs="not-applicable")), {ROLES}),
    "online inputs left out": (extension(lambda e: e.pop("online_inputs")), {"warning online_inputs_not_stated", ROLES}),
    "simulated sample that no block names": (extension(lambda e: e["samples"].append({"id": "sample_c", "origin": "simulation", "roles": ["rate"]})), set()),
    "measurement sample that no block names": (extension(lambda e: e["samples"].append({"id": "sample_c", "origin": "data", "roles": ["measurement"], "file": fixtures.file_ref("c.json")})), set()),
}

UNKNOWN_LEAVES = {  # leaf -> (mutation, the rule that needs it)
    "turn_on_applied": (put(binding, turn_on_applied="unknown"), "unresolved td5_input_unknown"),
    "streaming": (put(lambda e: stage(e, "software"), streaming="unknown"), "unresolved td8_input_unknown"),
    "declared_rounding": (all_of(put(lambda e: e["rate_estimate"], declared_rounding="unknown"), put(rate_entry, or_rate_hz=100.5)),
                          "unresolved td3_input_unknown"),
    "must_hold": (extension(lambda e: (e["robustness"][0].update(must_hold="unknown"),
                                       e["robustness"][0]["columns"][1]["stages"][1].update(or_rate_hz=241.0))), "unresolved td4_budget_exceeded"),
    "method": (put(muon, method="unknown"), "unresolved td1_input_unknown"),
    "difference": (put(lambda e: muon(e)["bias_check"]["result"], difference="unknown"), "unresolved td1_input_unknown"),
    "fraction": (put(lambda e: stage(e, "front_end")["unreduced_sample"], fraction="unknown"), "unresolved td8_input_unknown"),
    "minimum": (extension(lambda e: e["robustness"][0]["targets"][0].update(minimum="unknown")), "unresolved td4_input_unknown"),
    "effective_size": (all_of(fixtures.cross_fitted, extension(lambda e: e["optimization"]["cross_fitting"].update(effective_size="unknown"))),
                       "unresolved td6_input_unknown"),
    "low": (extension(lambda e: e["prescale_columns"][1]["intervals"]["instantaneous_intensity"].update(low="unknown")), "unresolved td0_input_unknown"),
    "comparison": (put(lambda e: path(e, "sw_muon_loose")["logic"], comparison="unknown"), "unresolved td1_input_unknown"),
    "prescale": (sized_behind_seeds(0.05, 10, "unknown"), "unresolved td2_input_unknown"),
    "sw_jet": (sized_behind_seeds(0.05, 10, 5, stated=("unknown", 0.3)), "unresolved td2_input_unknown"),
    "budget_share": (put(lambda e: path(e, "sw_jet"), budget_share="unknown"), "unresolved td2_input_unknown"),
    "signal_probes": (put(muon_bin, signal_probes="unknown"), "unresolved td2_input_unknown"),
    "background_pass": (put(tag_bin, background_pass="unknown"), "unresolved td2_input_unknown"),
    "or_rate_hz": (put(lambda e: rate_entry(e), or_rate_hz="unknown"), "unresolved td3_input_unknown"),
    "latency_s": (put(lambda e: rate_entry(e, 0, 0)["usage"], latency_s="unknown"), "unresolved td4_input_unknown"),
    "tau_s": (put(hardware_dead_time, tau_s="unknown"), "unresolved td4_input_unknown unresolved td11_input_unknown"),
    "value": (put(lambda e: binding(e)["plateau_threshold"], value="unknown"), "unresolved td5_input_unknown"),
    "source_class": (put(lambda e: e["rate_estimate"], source_class="unknown"), "unresolved td10_input_unknown"),
    "included": (put(lambda e: e["objective"]["live_fraction"], included="unknown"), "unresolved td11_input_unknown"),
}


class SingleFileLimits(unittest.TestCase):
    def test_each_case_gives_exactly_its_findings(self):
        for name, (edit, expected) in CASES.items():
            with self.subTest(case=name):
                self.assertEqual(found(trigger_design(edit)), expected)

    def test_unknown_leaves(self):
        """A listed unknown is unresolved, in the marker report and in the rule that needs it; an unlisted one an error."""
        for leaf, (edit, codes) in UNKNOWN_LEAVES.items():
            expected = set(re.findall(r"unresolved \w+", codes))
            with self.subTest(leaf=leaf):
                self.assertEqual(found(trigger_design(edit, unresolved=[leaf])), {"unresolved input_unresolved"} | expected)
                self.assertIn("error unresolved_not_listed", found(trigger_design(edit)))

    def test_unknown_inputs_of_a_kept_share(self):
        """Each rule that needs an unknown prescale or stated share reports it at its own place."""
        def places(edit, leaf):
            rep = validate_artifact(trigger_design(edit, unresolved=[leaf]))
            return {f"{short(f.code)} {f.path.removeprefix('$.extension.')}" for f in rep.findings if f.code.endswith("input_unknown")}
        self.assertEqual(places(random_trigger(0.02, "unknown"), "prescale"),
                         {"td2_input_unknown efficiency_plan.coincidence_unbiased", "td8_input_unknown graph.stages.front_end"})
        self.assertEqual(places(sized_behind_seeds(0.05, 10, 5, stated=("unknown", 0.3)), "sw_jet"),
                         {"td2_input_unknown efficiency_plan.muon_orthogonal", "td2_input_unknown prescale_columns.low_intensity.kept_shares"})

    def test_unknown_accidentals_are_warnings(self):
        for key in ("rate_hz", "treatment", "validity_variable"):
            with self.subTest(key=key):
                rep = found(trigger_design(put(accidentals, **{key: "unknown"}), unresolved=[key]))
                self.assertEqual({f.split()[0] for f in rep}, {"warning"})

    def test_omissions_are_exactly_one_unresolved_finding(self):
        for name, (edit, code) in fixtures.OMITTED.items():
            with self.subTest(case=name):
                got = found(trigger_design(edit)) - {PROBED, ROLES}
                self.assertEqual(got, {f"unresolved {code}"})

    def test_omissions_are_warnings_under_illustrative(self):
        for name, (edit, code) in fixtures.OMITTED.items():
            with self.subTest(case=name):
                got = found(trigger_design(all_of(fixtures.relaxed(), edit)))
                self.assertIn(f"warning {code}", got)
                self.assertFalse([f for f in got if not f.startswith("warning")])

    def test_illustrative_without_rates_is_a_warning(self):
        self.assertIn("warning td3_rate_estimate_missing", found(trigger_design(all_of(fixtures.relaxed(), extension(lambda e: e.pop("rate_estimate"))))))

    def test_open_kept_shares_are_warnings_under_illustrative(self):
        for edit, code in ((sized_behind_seeds(0.1501, 10, 10), "td2_kept_share_not_stated"), (random_trigger(0.0201, 50, 100), "td8_kept_share_not_stated"),
                           (both_sides(plateau_end=None), "td5_plateau_side_not_stated")):
            with self.subTest(code=code):
                got = found(trigger_design(all_of(edit, fixtures.relaxed())))
                self.assertIn(f"warning {code}", got)
                self.assertEqual({f.split()[0] for f in got} - {"warning"}, set())

    def test_variation_rates_are_checked_against_a_table(self):
        def edit(ext):
            ext["robustness"][0]["columns"][0]["stages"][1]["pattern_table"] = {
                "prescale_state": "after-prescale", "patterns": [{"paths": ["sw_muon"], "rate_hz": 1.0, "bandwidth_Bps": 1.0}]}
        self.assertEqual(found(trigger_design(extension(edit))), {
            RATE, "error td3_bandwidth_mismatch", "error td3_path_rate_mismatch", "error td3_table_paths_missing"})

    def test_rate_table_stream_keys(self):
        """The two cases of the review: a stream no path writes to, and a stream of a path that is left out."""
        table = {"schema": "trigger-rate-table/1", "table_id": "t", "status": ["synthetic"], "source_class": "zero-bias",
                 "paths": {"a": ["P"]}, "entries": [{"column": "c", "stage": "s", "prescales": {"a": 1}, "or_rate_hz": 10.0, "bandwidth_Bps": 0.0,
                 "table": {"prescale_state": "raw", "prescale_model": "coherent", "patterns": [
                     {"paths": ["a"], "rate_hz": 10.0, "bandwidth_Bps": 100.0, "stream_bandwidth_Bps": {"X": 100.0}}]}}]}
        self.assertEqual({f.code for f in check_rate_table(table).errors}, {"trigger_rate_table.table_incomplete"})
        table["paths"]["a"] = ["P", "S"]
        table["entries"][0]["bandwidth_Bps"] = 100.0
        table["entries"][0]["table"]["patterns"][0]["stream_bandwidth_Bps"] = {"P": 100.0}
        self.assertEqual({f.code for f in check_rate_table(table).errors}, {"trigger_rate_table.table_incomplete"})
        table["entries"][0]["table"]["patterns"][0]["stream_bandwidth_Bps"] = {"P": 60.0, "S": 40.0}
        self.assertEqual(check_rate_table(table).findings, [])

    def test_a_malformed_evidence_list_is_no_evidence(self):
        for value in (5, [{}], ["eic:C01", 5], [], "eic:C01"):
            with self.subTest(value=value):
                def edit(doc, ext, value=value):
                    fixtures.cite("eic:C01")(doc, ext)
                    ext["experiment_fields"] = {"eic:x": {"evidence_ids": value, "size": 1.0}}
                self.assertEqual(found(trigger_design(edit)), {"error td9_evidence_missing"})


PROJECT = {  # case -> (arguments of build_project, all findings of the design that are not warnings)
    "times equal in another zone": ({"run": lambda r: r["provenance"].update(created="2026-11-10T02:00:00+02:00")},
                                    {"unresolved td6_order_not_established"}),
    "registered one second before": ({"run": lambda r: r["provenance"].update(created="2026-11-10T00:00:01Z")}, set()),
    "blinded region read": ({"spec": lambda s: s["extension"]["blinding"]["mask"].update(regions=["Control"])}, {"error td13_blinded_data_read"}),
    "blinded interval touched at its edge": ({"design": extension(lambda e: e["samples"][0]["observables_read"][0].update(high=0.5))}, set()),
    "blinded region read by the evaluation sample": ({"design": extension(lambda e: (e["samples"][0].update(regions_read=[]),)),
                                                      "spec": lambda s: s["extension"]["blinding"]["mask"].update(regions=["control"])},
                                                     {"error td13_blinded_data_read"}),
    "regions not declared": ({"design": extension(lambda e: e["samples"][0].pop("regions_read"))}, {"unresolved td13_reads_not_declared"}),
    "search run that is not valid": ({"run": lambda r: r.pop("extension")}, {"error td6_search_run_invalid"}),
    "search run of another type": ({"run": lambda r: r.update(artifact_type="review-record")}, {"error td6_search_run_invalid"}),
    "invalid exposure record": ({"exposure": lambda r: r["entries"][0].pop("actor")}, {"error td13_exposure_record_invalid", "error lineage.exposure_unchecked"}),
    "spec that is not blinded": ({"spec": lambda s: s["extension"].update(blinding={"blinded": False}),
                                  "design": extension(lambda e: e["samples"][0]["observables_read"][0].update(high=1.0))}, set()),
    "invalid specification": ({"spec": lambda s: s["extension"].pop("estimand")}, {"error spec_invalid"}),
    "dependency of the specification": ({"spec": lambda s: s["inputs"].append({"ref": "artifacts/absent.json", "sha256": "0" * 64})},
                                        {"error dependency.missing"}),
    "dependency of the design": ({"design": lambda d, _e: d["inputs"].append({"ref": "artifacts/absent.json", "sha256": "0" * 64})}, None),
    "sample behind the rates": ({"design": extension(lambda e: (e["samples"].append({"id": "sample_c", "origin": "data", "roles": ["rate"], "release_id": "release-9", "regions_read": [], "observables_read": []}),
                                                              e["rate_estimate"]["samples"].append("sample_c")))}, {"error td13_sample_not_in_exposure_record"}),
    "sample behind a sizing": ({"design": extension(lambda e: (e["samples"].append(
        {"id": "sample_c", "origin": "data", "roles": ["reference-sizing"], "release_id": "release-9", "regions_read": [], "observables_read": []}), muon(e)["sizing"].update(samples=["sample_c"])))},
        {"error td13_sample_not_in_exposure_record"}),
    "sample behind an online input": ({"design": extension(lambda e: (e["samples"].append(
        {"id": "sample_c", "origin": "data", "roles": ["online-input"], "release_id": "release-9", "regions_read": [], "observables_read": []}),
        e["online_inputs"]["data_model_agreement"][0].update(sample="sample_c")))}, {"error td13_sample_not_in_exposure_record"}),
    "optimization sample known by its role only": ({"design": extension(lambda e: e["samples"][1].update(roles=["evaluation", "optimization"])),
                                                   "exposure": lambda r: r["entries"][1].update(seen=["signal-region"]),
                                                   "spec": lambda s: s["extension"].update(blinding={"blinded": False})},
                                                  {"error td13_signal_region_optimized"}),
    "sample known by its name only": ({"design": extension(lambda e: (e["samples"].append(
        {"id": "sample_c", "origin": "data", "roles": ["measurement"], "file": e["optimization"]["pareto_file"], "release_id": "release-9", "regions_read": [], "observables_read": []}),
        muon(e)["sizing"].update(samples=["sample_c"])))}, {"error td13_sample_not_in_exposure_record"}),
    "sample known by its role only": ({"design": extension(lambda e: (e["rate_estimate"].pop("samples"), e["samples"].append(
        {"id": "sample_c", "origin": "data", "roles": ["rate"], "release_id": "release-9", "regions_read": [], "observables_read": []})))},
        {"error td13_sample_not_in_exposure_record", "unresolved td13_sample_not_named", "unresolved td13_rate_samples_not_stated",
         "unresolved dependency.source_unresolved"}),
    "signal region seen by the evaluation sample": ({"exposure": lambda r: r["entries"][1].update(seen=["sealed-value"]),
                                                     "spec": lambda s: s["extension"].update(blinding={"blinded": False})}, set()),
    "origin of a sample unknown": ({"design": lambda d, e: (d["unresolved_inputs"].append("origin"), e["samples"][0].update(origin="unknown"))},
                                   {"unresolved td13_input_unknown", "unresolved input_unresolved", "unresolved dependency.source_unresolved"}),
}


class ProjectParts(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "project"

    def check(self, **edits) -> dict:
        fixtures.build_project(self.root, **edits)
        return check_project(self.root, self.root / "artifacts")

    @staticmethod
    def findings(report: dict, *severities) -> set:
        rows = [*report["findings"], *(f for d in report["designs"] for f in d["findings"])]
        return {f"{f['severity']} {short(f['code'])}" for f in rows if f["severity"] in (severities or ("error", "unresolved"))}

    def test_each_part(self):
        for name, (edits, expected) in PROJECT.items():
            with self.subTest(case=name):
                got = self.findings(self.check(**edits))
                if expected is None:  # reported twice, for the design and through the bound specification
                    report = check_project(self.root, self.root / "artifacts")
                    self.assertIn("$.inputs[0]", {f["path"].rsplit(":", 1)[-1] for d in report["designs"] for f in d["findings"]
                                                  if f["path"].startswith("artifacts/trigger_design.json")})
                else:
                    self.assertEqual(got, expected)

    def test_design_dependencies_without_a_specification(self):
        fixtures.build_project(self.root, design=lambda d, _e: d["inputs"].append({"ref": "artifacts/absent.json", "sha256": "0" * 64}))
        (self.root / "artifacts" / "measurement_spec.json").unlink()
        self.assertEqual(self.findings(check_project(self.root)), {"error dependency.missing"})

    def test_folder_without_a_design(self):
        (self.root / "artifacts").mkdir(parents=True)
        self.assertEqual(self.findings(check_project(self.root)), {"error none_found"})

    def test_specification_that_names_no_design(self):
        def edit(spec):
            spec["extension"]["trigger_design_ref"] = spec["inputs"][0]["ref"] = "artifacts/typo.json"
        report = self.check(spec=edit)
        self.assertEqual((report["status"], self.findings(report)), ("unresolved", {"unresolved spec_design_not_found"}))

    def test_provisional_design_in_the_closure_is_reported(self):
        def edit(doc, ext):
            fixtures.simulated(doc, ext)
            for entry in (rate_entry(ext, 0), rate_entry(ext, 1)):
                entry.pop("pattern_table")
        warnings = self.findings(self.check(design=edit), "warning")
        self.assertIn("warning provisional_in_closure", warnings)
        self.assertNotIn("warning provisional_in_closure", self.findings(self.check(), "warning"))

    def literature(self, edit=None) -> dict:
        from make_fixtures import literature_record
        doc = literature_record()
        if edit:
            edit(doc["extension"])
        fixtures.write(self.root / "artifacts" / "literature.json", doc)
        return check_project(self.root, self.root / "artifacts")

    def test_evidence_through_a_literature_record(self):
        fixtures.build_project(self.root, design=fixtures.cite("fixture:C01", "fixture:S01", "arxiv:2610.00001"))
        self.assertEqual(self.findings(check_project(self.root)), {"error td9_evidence_unresolved"})
        self.assertEqual(self.findings(self.literature()), set())

    def test_an_invalid_literature_record_gives_no_evidence(self):
        fixtures.build_project(self.root, design=fixtures.cite("fixture:C01"))
        for name, edit in {"list": lambda e: e.update(claims=[1]), "no fields": lambda e: e.update(claims={"fixture:C01": {"id": "fixture:C01"}})}.items():
            with self.subTest(case=name):
                report = self.literature(edit)
                self.assertEqual(self.findings(report), {"error td9_evidence_unresolved"})
                self.assertIn("warning literature_record_invalid", self.findings(report, "warning"))

    def test_free_form_evidence_ids_are_resolved_or_reported(self):
        def edit(value):
            return all_of(fixtures.cite("eic:C01"), extension(lambda e: e.update(experiment_fields={"eic:x": {"evidence_ids": value}})))
        self.assertEqual(self.findings(self.check(design=edit(["eic:C01"]))), set())
        self.assertEqual(self.findings(self.check(design=edit(["eic:C99999"]))), {"error td9_evidence_unresolved"})
        for value in (5, [{}]):
            self.check(design=edit(value))  # reported or ignored, never an exception

    def test_protected_mode(self):
        """A revoked file and a file outside the project that the design names are refused; the same project passes before."""
        with tempfile.TemporaryDirectory() as folder:
            protected = ProtectedProject(folder).start()
            self.addCleanup(protected.cleanup_modes)
            self.addCleanup(protected.stop)
            config = (protected.project / "hep-research.project.json").read_text(encoding="utf-8")

            def report(**edits):
                fixtures.build_project(protected.project, **edits)
                (protected.project / "hep-research.project.json").write_text(config, encoding="utf-8")
                return self.findings(check_project(protected.project, protected.project / "artifacts", protected=True))
            self.assertEqual(report(), set())
            (Path(folder) / "outside.json").write_text("{}", encoding="utf-8")
            self.assertIn("error file_outside_root", report(design=extension(
                lambda e: e["optimization"]["pareto_file"].update(ref="../outside.json"))))
            report()
            digest = fixtures.hashlib.sha256((protected.project / "files" / "pareto.json").read_bytes()).hexdigest()
            protected.revoke("artifact", sha256=digest)
            self.assertIn("error protected.input_revoked", report())


class EveryCodeIsTested(unittest.TestCase):
    def test_every_finding_code_has_a_case(self):
        """The codes in the source of the checker against those that some fixture or case here expects."""
        source = (ROOT / "contracts" / "trigger_design.py").read_text(encoding="utf-8")
        codes = {f"td{n}_{name}" for n, name in re.findall(r'\.(?:add|omitted)\((\d+), "(\w+)"', source)}
        codes |= {short(c) for c in re.findall(r'"trigger_design\.([a-z]\w*[a-z])"', source)}
        expected = {short(c) for _, cs in [*fixtures.INVALID.values(), *fixtures.UNRESOLVED.values(), *fixtures.WARNING.values()] for c in cs}
        expected.add(short(PROJECT_CHECK))
        expected |= {short(c) for _, _, cs in fixtures.PROJECT_CASES.values() for c in cs}
        text = "".join((ROOT / "tests" / "contracts" / f"test_trigger_design{part}.py").read_text(encoding="utf-8")
                       for part in ("", "_limits", "_omissions"))
        self.assertGreater(len(codes), 110)
        self.assertEqual({c for c in codes - expected if not re.search(rf"\b{c}\b", text)}, set())


if __name__ == "__main__":
    unittest.main()
