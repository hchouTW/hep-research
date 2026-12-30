"""Correct trigger designs that the release candidate 1-rc refused in their direct form, and the wrong designs beside them: the rows of group 1
of docs/dev/trigger-selection/schema-gaps.md, closed by schema-decisions.md.

Each design edits the passing SYNTHETIC design of trigger_design_fixtures.py. A direct form passes: no error and no open finding, and only the
warnings that are named here. The detours are the other forms that the page lists; they still pass. A wrong design has the same property and one
defect, and gets exactly the findings named here: a rule that was relaxed for the direct form must not let it pass. OTHER_ROWS holds right and
wrong designs of the groups 2 to 5 in the same way."""
from __future__ import annotations

import copy
import functools
import itertools
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts.schema import Report  # noqa: E402
from contracts.trigger_design import (PROJECT_CHECK, DesignRules, RegionPair, all_hold, check_project, intervals_overlap,  # noqa: E402
                                      node_region, objects_of, with_origin)
from contracts.validate import validate_artifact  # noqa: E402
import trigger_design_fixtures  # noqa: E402
from trigger_design_fixtures import accidentals, file_ref, independence, threshold, trigger_design  # noqa: E402

GAPS = ROOT / "docs" / "dev" / "trigger-selection" / "schema-gaps.md"
DECISIONS = GAPS.with_name("schema-decisions.md")


def named(rows: list, name: str) -> dict:
    return next(r for r in rows if r["id"] == name)


def table_rows(text: str, heading: str, level: str = "##") -> list:
    """The cells of each row of the tables below a heading that starts so, without their first two lines."""
    section = re.split(rf"\n#{{2,{len(level)}}} ", text[text.index(f"\n{level} {heading}") + 5:])[0]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    return [line.strip("| ").split(" | ") for line in lines[2:]]


def rate_columns(ext: dict) -> list:
    """The rate columns of the estimate and of the variation."""
    return [column for block in (ext["rate_estimate"], *ext["robustness"]) for column in block.get("columns", [])]


def findings(edit) -> set:
    """What the design gets after an edit and the passing design does not get, as 'severity code'."""
    return {f"{f.severity} {f.code.removeprefix('trigger_design.')}" for f in validate_artifact(trigger_design(lambda _d, ext: edit(ext))).findings
            if f.code != PROJECT_CHECK}


def steps(*edits):
    """One edit made of several."""
    def edit(ext: dict) -> None:
        for step in edits:
            step(ext)
    return edit


def in_block(find, **fields):
    """The edit that sets these fields of the block that find(extension) gives; None removes a field."""
    def edit(ext: dict) -> None:
        block = find(ext)
        for key, value in fields.items():
            if value is None:
                del block[key]
            else:
                block[key] = value
    return edit


def path_of(name: str):
    return lambda ext: named(ext["paths"], name)


def plan_of(name: str):
    return lambda ext: named(ext["efficiency_plan"], name)


def binding_of(name: str):
    return lambda ext: named(ext["offline_binding"], name)


def stage_of(name: str):
    return lambda ext: named(ext["graph"]["stages"], name)


def budget_of(name: str):
    return lambda ext: named(ext["graph"]["stages"], name)["budget"]


# -- a buffer between the hardware and the software stage passes on every event; as a rule it has a depth of 1000 s
def budgeted_buffer(form: str, rate: float = 1.0, bandwidth: float = 1.0, seconds: float = 100.0, table_rate: float = 1.0):
    """form: 'no entry' (limits of the rate and the bandwidth only), 'no table' or 'no-path table' of the buffer stage, or its depth in the budget
    of the 'next stage'. rate, bandwidth and table_rate: what is stated, relative to what feeds the buffer."""
    def edit(ext: dict) -> None:
        stages, depth = ext["graph"]["stages"], {"buffer_s": 1000.0, "buffer_bytes": 1.0e10}
        if form == "next stage":
            named(stages, "software")["budget"].update(depth)
        limits = {"rate_hz": 3000.0, "bandwidth_Bps": 3.0e6} if form == "no entry" else {
            "rate_hz": "not-applicable", "bandwidth_Bps": "not-applicable", **depth}
        stages.insert(2, {"id": "disk_buffer", "kind": "buffer", "after": ["hardware"], "dead_time": {"model": "none"},
                          "budget": "not-applicable" if form == "next stage" else {"headroom": 0.2, **limits}})
        named(stages, "software")["after"] = ["disk_buffer"]
        for column in rate_columns(ext):
            fed, reads = column["stages"]
            usage = {"buffer_s": seconds, "buffer_bytes": seconds * fed["bandwidth_Bps"]}
            if form == "next stage":
                reads["usage"].update(usage)
            elif form != "no entry":
                entry = {k: fed[k] for k in ("or_rate_hz", "or_rate_uncertainty_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps")}
                entry["or_rate_hz"] *= rate
                entry["bandwidth_Bps"] *= bandwidth
                entry |= {"stage": "disk_buffer", "usage": usage}
                if form == "no-path table":
                    entry["pattern_table"] = {"prescale_state": "after-prescale", "patterns": [
                        {"paths": [], "rate_hz": fed["or_rate_hz"] * table_rate, "bandwidth_Bps": fed["bandwidth_Bps"] * table_rate}]}
                column["stages"].insert(1, entry)
    return edit


def without_the_rates_before(ext: dict) -> None:
    """No rates of the hardware stage, which has no limits either: nothing says what feeds the buffer."""
    named(ext["graph"]["stages"], "hardware")["budget"] = "not-applicable"
    for column in rate_columns(ext):
        column["stages"] = [s for s in column["stages"] if s["stage"] != "hardware"]


# -- a limit of 170 Hz on the average: 100 Hz and 200 Hz for equal times, 10 % more in the variation, so 150 Hz and 165 Hz
def averaged_limit(detour: bool = False, limit: float = 170.0, over: tuple = ("rate_hz",)):
    def edit(ext: dict) -> None:
        budget = named(ext["graph"]["stages"], "software")["budget"]
        budget.update(headroom=0.0, rate_hz="not-applicable" if detour else limit)
        if over and not detour:
            budget["averaged_over_columns"] = list(over)
        if detour:
            ext["robustness"].append({"id": "fill_average", "description": "limit on the mean over the columns", "must_hold": True,
                                      "targets": [{"name": "170 Hz minus the mean output rate, Hz", "value": 20.0, "minimum": 0.0}]})
    return edit


# -- the software stage starts on whatever the hardware stage accepts; the analysis asks for one hardware path as well
def open_reference_seeds(detour: bool = False, required: dict | None = None):
    """The analysis takes the reference sw_jet only with the random trigger. The detour writes that pair of bits as a path of its own."""
    def edit(ext: dict) -> None:
        reference = named(ext["paths"], "sw_jet")
        reference["seeds"] = []
        if not detour:
            named(ext["efficiency_plan"], "muon_orthogonal")["required_seeds"] = required or {"sw_jet": ["hw_random"]}
        if detour:
            pair = {**copy.deepcopy(reference), "id": "sw_jet_and_hw_random", "seeds": ["hw_random"]}
            reference["role"] = "monitoring"
            ext["paths"].append(pair)
            named(ext["efficiency_plan"], "muon_orthogonal")["reference_path"] = pair["id"]
            for column in rate_columns(ext):
                for pattern in column["stages"][1].get("pattern_table", {}).get("patterns", []):
                    if "sw_jet" in pattern["paths"]:
                        pattern["paths"].append(pair["id"])
    return edit


def open_path_seeds(*blocks: str):
    """The analysis takes sw_muon only with hw_muon; the coincidence has an offline cut of its own, which is no cut of the muon channel. blocks:
    'plan' and 'binding', where the requirement is stated."""
    def edit(ext: dict) -> None:
        named(ext["paths"], "sw_muon")["seeds"] = []
        named(ext["offline_binding"], "time_difference")["cut"] = {"high": 1.0e-8}
        for block in blocks:
            place = named(ext["efficiency_plan"], "muon_orthogonal") if block == "plan" else named(ext["offline_binding"], "muon_pt")
            place["required_seeds"] = {"sw_muon": ["hw_muon"]}
    return edit


# -- a looser coincidence of the same planes, without the veto and with a prescale of 50, as the reference of the full one
def looser_reference(form: str, stated: dict | None = None, of_reference: tuple = (3, 0.5), of_path: tuple = (4, 4.0), first: float | None = None,
                     window: float = 1e-7, more: dict | None = None):
    """The path asks for 4 of 4 planes above 4 and few veto hits, the reference for 3 of 4 planes above 0.5. As a 'bootstrap' the logic stays;
    'counts' counts planes, where planes above 4 are also above 0.5, so the path may state both counts.
    stated: implied_reference; of_reference and of_path: (k, amplitude); first: the amplitude of the first plane in the reference; window: that of
    the reference; more: a further condition of the reference."""
    planes = [f"plane_{i}_amplitude" for i in range(1, 5)]

    def coincidence(k: int, value: float, of_first: float | None = None, width: float = 1e-7) -> dict:
        return {"op": "k-of-n", "k": k, "n": 4, "window_s": width, "accidentals": accidentals(window_s=width), "channel_independence": independence(),
                "terms": [threshold(p, of_first if of_first and p == planes[0] else value, "minimum-ionizing signal") for p in planes]}

    def edit(ext: dict) -> None:
        path, reference = named(ext["paths"], "hw_coincidence"), named(ext["paths"], "hw_random")
        plan, veto = named(ext["efficiency_plan"], "coincidence_unbiased"), {**threshold("veto_hits", 4.0, "count"), "comparison": "<="}
        path["class"] = reference["class"] = "event"
        reference["prescale"] = 50
        for sized in (plan, named(ext["efficiency_plan"], "muon_orthogonal")):  # sw_jet, the reference of the second, is seeded by it
            sized["sizing"]["prescale"] = 50
            sized["sizing"]["bins"][0]["signal_probes"] = 5.0e5
        if form == "counts":
            reference["logic"] = threshold("planes_above_low", 3.0, "count")
            path["logic"] = {"op": "and", "terms": [threshold("planes_above_low", 4.0, "count"), threshold("planes_above_high", 4.0, "count"), veto]}
            cuts, variable = ["planes_above_low", "planes_above_high", "veto_hits"], "planes_above_low"
        else:
            reference["logic"] = coincidence(*of_reference, first, window)
            if more:
                reference["logic"] = {"op": "and", "terms": [reference["logic"], more]}
            path["logic"] = {"op": "and", "terms": [coincidence(*of_path), veto]}
            cuts, variable = [*planes, "veto_hits"], planes[0]
        if form == "unbiased-stream":
            if stated is not None:
                plan["implied_reference"] = dict(stated)
        else:
            plan.update(method="bootstrap", chain={"variable": variable, "nested": True})
        path["probed_variables"] = list(cuts)
        named(ext["offline_binding"], "time_difference")["trigger_variables"] = list(cuts)
        for column in rate_columns(ext):                      # one in 50 events of the path fires the reference as well
            for pattern in column["stages"][0].get("pattern_table", {}).get("patterns", []):
                if pattern["paths"] == ["hw_random"]:
                    share = pattern["rate_hz"] * 0.2
                    pattern["rate_hz"] -= share
                    pattern["bandwidth_Bps"] -= 1000.0 * share
                    both = {"paths": ["hw_coincidence", "hw_random"], "rate_hz": share, "bandwidth_Bps": 1000.0 * share}
            if "pattern_table" in column["stages"][0]:
                column["stages"][0]["pattern_table"]["patterns"].append(both)
    return edit


# -- a software path that accepts every event of its seed and writes 10 bytes of each to a stream of its own
def path_without_cut(detour: bool = False, op: str = "accept", seeds: tuple = ("hw_muon",)):
    """hw_muon fires in 910 of 1000 Hz: in the 98 Hz in which a muon path of the software stage fires, and in 812 of the 900 Hz without one."""
    def edit(ext: dict) -> None:
        ext["graph"]["streams"].append({"id": "scouting", "event_content": "trigger objects", "event_size_bytes": 10.0})
        ext["paths"].append({"id": "sw_scouting", "stage": "software", "class": "event", "role": "physics", "prescale": 1, "seeds": list(seeds),
                             "streams": ["scouting"], "logic": {"op": "external", "cut_variables": []} if detour or op == "external" else {"op": op}})
        named(ext["graph"]["stages"], "software")["budget"]["rate_hz"] = 3000.0
        for column in rate_columns(ext):
            stage = column["stages"][1]
            scale = stage["or_rate_hz"] / 100.0
            stage["or_rate_hz"], stage["bandwidth_Bps"] = 912.0 * scale, 119100.0 * scale
            named_rate = next(r for r in stage["paths"] if r["path"] == "sw_muon")
            named_rate["unique_rate_hz"] = 0.0
            patterns = stage.get("pattern_table", {}).get("patterns", [])
            for pattern in list(patterns):
                if pattern["paths"] == []:
                    pattern.update(rate_hz=88.0 * scale, bandwidth_Bps=88000.0 * scale)
                    patterns.append({"paths": ["sw_scouting"], "rate_hz": 812.0 * scale, "bandwidth_Bps": 8120.0 * scale})
                elif pattern["paths"] != ["sw_jet"]:
                    split = pattern.setdefault("stream_bandwidth_Bps", {
                        "monitor" if pattern["paths"] == ["sw_muon_loose"] else "main": pattern["bandwidth_Bps"]})
                    split["scouting"] = 10.0 * pattern["rate_hz"]
                    pattern["bandwidth_Bps"] += split["scouting"]
                    pattern["paths"].append("sw_scouting")
        if detour:
            ext["paths"][-1]["probed_variables"] = ["online_muon_pt"]
            plan = copy.deepcopy(named(ext["efficiency_plan"], "hardware_tag_and_probe"))
            ext["efficiency_plan"].append({**plan, "id": "scouting_tag_and_probe", "path": "sw_scouting"})
            named(ext["offline_binding"], "muon_pt")["paths"].append("sw_scouting")
    return edit


def beam_gate(role: str, prescale: int = 1, **more):
    """A hardware path that accepts every event of the front end: it has no cut and no seed. Without a prescale it fires in each event."""
    def edit(ext: dict) -> None:
        ext["paths"].append({"id": "hw_beam_gate", "stage": "hardware", "class": "event", "role": role, "prescale": prescale, "streams": ["main"],
                             "logic": {"op": "accept"}, **more})
        for column in rate_columns(ext):
            for pattern in column["stages"][0].get("pattern_table", {}).get("patterns", []) if prescale == 1 else []:
                pattern["paths"].append("hw_beam_gate")
            if prescale != 1 and "pattern_table" in column["stages"][0]:
                column["stages"][0]["pattern_table"]["patterns"].append({"paths": ["hw_beam_gate"], "rate_hz": 0.0, "bandwidth_Bps": 0.0})
    return edit


def unmeasured_gate(ext: dict) -> None:
    """The path of path_without_cut() behind a seed of its own that cuts, and that nobody measures: a monitoring path."""
    path_without_cut()(ext)
    ext["paths"].append({"id": "hw_tower", "stage": "hardware", "class": "event", "role": "monitoring", "prescale": 1, "streams": ["main"],
                         "logic": threshold("tower_et", 5.0)})
    named(ext["paths"], "sw_scouting")["seeds"] = ["hw_muon", "hw_tower"]
    for column in rate_columns(ext):
        for pattern in column["stages"][0].get("pattern_table", {}).get("patterns", []):
            pattern["paths"].append("hw_tower")


# -- a buffer behind the front end takes the continuous stream and discards nothing
def lossless_stream(detour: bool = False, path: bool = False):
    """path: the buffer drops what is below a threshold."""
    def edit(ext: dict) -> None:
        stages = ext["graph"]["stages"]
        stages.insert(1, {"id": "raw_data_buffer", "kind": "buffer", "after": ["front_end"], "budget": "not-applicable", "streaming": True,
                          "dead_time": {"model": "none"}})
        named(stages, "hardware")["after"] = ["raw_data_buffer"]
        if detour:
            stages[1]["unreduced_sample"] = {"kind": "unreduced", "fraction": 1.0, "sizing_plan": "coincidence_injection"}
        if path:
            ext["paths"].append({"id": "above_noise", "stage": "raw_data_buffer", "class": "external", "role": "monitoring", "prescale": 1, "seeds": [],
                                 "streams": ["main"], "logic": threshold("channel_charge", 1.0, "fC")})
    return edit


def front_end_without_sample(ext: dict) -> None:
    """The front end triggers on its own signals and has no path that says so."""
    del named(ext["graph"]["stages"], "front_end")["unreduced_sample"]


# -- 30 ms for each of two threads of a core, 50 cores with 20 % headroom: 2200 Hz need 33 cores, 66 by the product
def time_per_thread(detour: bool = False, threads: float | None = 2.0, seconds: float = 0.03):
    """The detour states the time for a core; threads: threads_per_core."""
    def edit(ext: dict) -> None:
        budget = named(ext["graph"]["stages"], "software")["budget"]
        budget["cpu_s_per_event"] = 0.06
        if threads and not detour:
            budget["threads_per_core"] = threads
        for column in rate_columns(ext):
            column["stages"][1]["usage"]["cpu_s_per_event"] = seconds / (2.0 if detour else 1.0)
    return edit


# -- a menu that was made without a search
def no_search(detour: bool = False, objective: bool = True, **more):
    """more: what the block 'optimization' states beside the method."""
    def edit(ext: dict) -> None:
        search = ext["optimization"]
        if not objective:
            del ext["objective"]
        if detour:
            ext["optimization"] = {"method": "user-candidates", "evaluations": 1, **{k: search[k] for k in ("optimization_samples", "evaluation_samples")}}
        else:
            ext["optimization"] = {"method": "none", "optimization_samples": search["optimization_samples"], **more}
            ext["samples"].pop()                              # the sample that judged the search
    return edit


def no_search_block(ext: dict) -> None:
    no_search()(ext)
    del ext["optimization"]


# -- one event in 1.5 is kept
def broken_prescale(detour: bool = False, prescale: float = 1.5, sized: float = 1.5):
    def edit(ext: dict) -> None:
        path = named(ext["paths"], "sw_jet")
        if detour:
            path["logic"] = {"op": "and", "terms": [path["logic"], {"op": "external", "cut_variables": [], "notes": "keeps an event with probability 1/1.5"}]}
        else:
            path["prescale"] = prescale
            named(ext["efficiency_plan"], "muon_orthogonal")["sizing"]["prescale"] = sized
    return edit


# -- the rates that the online monitoring gives for the menu that runs
def monitored_rates(*added_paths: str):
    """added_paths: paths that the running menu does not have."""
    def edit(ext: dict) -> None:
        ext["rate_estimate"]["source_class"] = "online-monitoring"
        ext.update(mode="incremental", existing_menu={"name": "running menu", "paths": [p["id"] for p in ext["paths"] if p["id"] not in added_paths]})
        for column in ext["rate_estimate"]["columns"]:
            for entry in column["stages"]:
                entry["bandwidth_taken_from_existing_Bps"] = 0.0
    return edit


# -- the live fraction of the hardware stage is measured, or follows from throttling
def stated_dead_time(model: str, fraction: float | None = 0.97):
    def edit(ext: dict) -> None:
        named(ext["graph"]["stages"], "hardware")["dead_time"] = {"model": model, "live_fraction_target": 0.95}
        for block in (ext["rate_estimate"], *ext["robustness"]):
            for row in block["live_time"]:
                if fraction is not None:
                    row["live_fraction"] = fraction
    return edit


# -- a search with a method that has no name here
def gradient_search(**more):
    return in_block(lambda ext: ext["optimization"], method="other", **more)


# -- at least two of three chambers above a threshold, all of one event record, so without a time window
def majority_without_window(detour: bool = False, path_class: str = "event", **more):
    """more: fields of the majority."""
    chambers = [threshold(f"chamber_{i}_charge", 20.0, "fC") for i in range(1, 4)]

    def edit(ext: dict) -> None:
        path = named(ext["paths"], "hw_coincidence")
        path["class"] = path_class
        path["logic"] = {"op": "or", "terms": [{"op": "and", "terms": [a, b]} for a, b in (chambers[:2], chambers[1:], chambers[::2])]
                         } if detour else {"op": "k-of-n", "k": 2, "n": 3, "terms": chambers, **more}
        cuts = [c["variable"] for c in chambers]
        path["probed_variables"] = cuts
        named(ext["offline_binding"], "time_difference")["trigger_variables"] = list(cuts)
    return edit


def coincidence_without_window(terms: int):
    """The chambers in coincidence with a veto, in a path of class event that states neither a window nor accidentals."""
    def edit(ext: dict) -> None:
        majority_without_window()(ext)
        logic = named(ext["paths"], "hw_coincidence")["logic"]
        named(ext["paths"], "hw_coincidence")["logic"] = {"op": "coincidence-veto", "terms": logic["terms"][:terms], "random_veto_loss": 0.01,
                                                          "veto_self_inefficiency": 0.001, "veto": threshold("veto_hits", 5.0, "count")}
        cuts = [t["variable"] for t in logic["terms"][:terms]]
        named(ext["paths"], "hw_coincidence")["probed_variables"] = [*cuts, "veto_hits"]
        named(ext["offline_binding"], "time_difference")["trigger_variables"] = cuts
    return edit


# -- a software path that rejects events with many veto hits
def seeded_veto(form: str, **losses):
    """form: 'veto' of the threshold, 'coincidence-veto' with one term, or an upper 'cut' on the veto hits. The veto states its two losses."""
    veto = threshold("veto_hits", 5.0, "count")

    def edit(ext: dict) -> None:
        path = named(ext["paths"], "sw_muon_tight")
        losses_stated = losses or {"random_veto_loss": 0.01, "veto_self_inefficiency": 0.001}
        path["logic"] = {"veto": {**path["logic"], "veto": veto, **losses_stated},
                         "coincidence-veto": {"op": "coincidence-veto", "terms": [path["logic"]], "veto": veto, **losses_stated},
                         "cut": {"op": "and", "terms": [path["logic"], {**threshold("veto_hits", 4.0, "count"), "comparison": "<="}]}}[form]
        path["probed_variables"] = ["online_muon_pt", "veto_hits"]
    return edit


def veto_inside(ext: dict) -> None:
    """The veto stands on one of two terms and not on the whole logic of the path."""
    seeded_veto("veto")(ext)
    path = named(ext["paths"], "sw_muon_tight")
    path["logic"] = {"op": "and", "terms": [path["logic"], threshold("muon_hits", 3.0, "count")]}
    path["probed_variables"].append("muon_hits")


def unseeded_veto(ext: dict) -> None:
    """The first stage vetoes a threshold: there is no coincidence and no seed that the veto could be timed against."""
    named(ext["paths"], "hw_muon")["logic"].update(veto=threshold("veto_hits", 5.0, "count"), random_veto_loss=0.01, veto_self_inefficiency=0.001)


# -- an unbiased path that serves the rate estimate and no efficiency
def unbiased_for_rates(detour: bool = False, purpose: str | None = "rates", keep_plan: bool = False):
    def edit(ext: dict) -> None:
        if not keep_plan:
            ext["efficiency_plan"] = [p for p in ext["efficiency_plan"] if p["id"] != "coincidence_unbiased"]
        if detour:
            named(ext["paths"], "hw_random")["role"] = "monitoring"
        elif purpose:
            named(ext["paths"], "hw_random")["purpose"] = purpose
    return edit


INEFFICIENCY = {"inefficiency": 0.01, "uncertainty": 0.002}
DEPENDENT, NOT_BOUND = "error td1_reference_not_independent", "warning td5_variable_not_bound"
STREAMS = "warning td3_stream_bandwidth_not_stated"          # the edits put events into two streams and do not split their bandwidth
SHARE = "warning td2_budget_share_below_rate"                # 2 % of a lower limit are less than the rate of sw_jet
INPUT = "warning td4_input_rate_differs"                     # the software stage reads what the buffer gives
# row name in schema-gaps.md -> {"direct": {form: (design, its warnings)}, "detours": [designs that pass], "wrong": {defect: (design, its findings)}}
CASES = {
    "budgeted-stage-without-paths": {
        "direct": {"no entry": (budgeted_buffer("no entry"), set()), "no table": (budgeted_buffer("no table"), set()),
                   "table of no path": (budgeted_buffer("no-path table"), set())},
        "detours": [budgeted_buffer("next stage")],
        "wrong": {
            "rate below the inflow": (budgeted_buffer("no table", rate=0.5), {"error td3_passed_rate_differs", INPUT}),
            "rate above the inflow": (budgeted_buffer("no table", rate=1.5), {
                "error td3_passed_rate_differs", INPUT, "warning td4_output_above_input"}),
            "bandwidth below the inflow": (budgeted_buffer("no table", bandwidth=0.5), {"error td3_passed_rate_differs"}),
            "table that differs from the inflow": (budgeted_buffer("no-path table", rate=0.5, bandwidth=0.5, table_rate=0.5), {
                "error td3_passed_rate_differs", INPUT}),
            "table that differs from the entry": (budgeted_buffer("no-path table", table_rate=0.5), {
                "error td3_or_rate_mismatch", "error td3_bandwidth_mismatch"}),
            "depth over the limit": (budgeted_buffer("no table", seconds=900.0), {"error td4_budget_exceeded"}),
            "inflow over the limit": (steps(budgeted_buffer("no entry"), in_block(budget_of("disk_buffer"), rate_hz=2000.0)), {
                "error td4_budget_exceeded"}),
            "limit of the depth without its use": (steps(budgeted_buffer("no entry"), in_block(budget_of("disk_buffer"), buffer_s=1000.0)), {
                "error td4_usage_missing"}),
            "nothing says what feeds it": (steps(budgeted_buffer("no table"), without_the_rates_before), {"unresolved td3_inflow_not_stated"})}},
    "limit-on-the-average": {
        "direct": {"mean over the columns": (averaged_limit(), set())},
        "detours": [averaged_limit(detour=True)],
        "wrong": {
            "mean above the limit": (averaged_limit(limit=140.0), {"error td4_budget_exceeded", SHARE}),
            "more time at the high rate": (steps(averaged_limit(), in_block(lambda e: e["conditions"]["bins"][1], wall_clock_s=9.0e6)), {
                "error td4_budget_exceeded", SHARE}),
            "no time for a column": (steps(averaged_limit(), in_block(lambda e: e["conditions"]["bins"][1], wall_clock_s=None)), {
                "unresolved td4_column_time_not_stated", "warning td11_sum_not_stated"}),
            "limit that holds at every moment": (averaged_limit(over=()), {"error td4_budget_exceeded", SHARE}),
            "average of a limit that is not stated": (averaged_limit(over=("rate_hz", "storage_or_downlink_Bps")), {
                "error td4_averaged_limit_missing"})}},
    "seeds-read-as-requirements": {
        "direct": {"reference with one of its seeds": (open_reference_seeds(), set()),
                   "path with one of its seeds": (open_path_seeds("plan", "binding"), set())},
        "detours": [open_reference_seeds(detour=True)],
        "wrong": {
            "no possible seed of the path": (open_reference_seeds(required={"sw_jet": ["sw_muon"]}), {
                "error td0_required_seed_not_possible"}),
            "seed that cuts on the probed variable": (open_reference_seeds(required={"sw_jet": ["hw_muon"]}), {DEPENDENT}),
            "seed that does not exist": (open_reference_seeds(required={"sw_jet": ["hw_absent"]}), {"error td0_unresolved_id"}),
            "path that the plan does not name": (open_reference_seeds(required={"sw_jet": ["hw_random"], "sw_muon_loose": ["hw_muon"]}), {
                "error td0_required_seed_not_possible"}),
            "prescaled seed": (steps(open_reference_seeds(), in_block(path_of("hw_random"), prescale=10)), {"error td2_prescale_larger_than_sized"}),
            "required by the plan only": (open_path_seeds("plan"), {"error td5_variable_not_bound", "warning td5_required_seeds_differ"})}},
    "looser-reference": {
        "direct": {"unbiased stream": (looser_reference("unbiased-stream", INEFFICIENCY), {STREAMS})},
        "detours": [looser_reference("bootstrap"), looser_reference("counts")],
        "wrong": {
            "not stated": (looser_reference("unbiased-stream"), {DEPENDENT, STREAMS}),
            "tighter in one term": (looser_reference("unbiased-stream", INEFFICIENCY, first=5.0, of_reference=(4, 0.5)), {
                "error td1_reference_not_implied", STREAMS}),
            "more planes than the path": (looser_reference("unbiased-stream", INEFFICIENCY, of_path=(2, 4.0)), {"error td1_reference_not_implied", STREAMS}),
            "shorter window": (looser_reference("unbiased-stream", INEFFICIENCY, window=1e-8), {"unresolved td1_implication_not_decided", STREAMS}),
            "a condition that is not stated as a threshold": (looser_reference("unbiased-stream", INEFFICIENCY, more={
                "op": "external", "signal": "beam", "cut_variables": ["beam_phase"]}), {"unresolved td1_implication_not_decided", STREAMS}),
            "a condition of its own": (looser_reference("unbiased-stream", INEFFICIENCY, more=threshold("beam_phase", 1.0)), {
                "error td1_reference_not_implied", STREAMS}),
            "no uncertainty": (looser_reference("unbiased-stream", {"inefficiency": 0.01}), {"error td1_reference_inefficiency_missing", STREAMS}),
            "no number": (looser_reference("unbiased-stream", {}), {"error td1_reference_inefficiency_missing", STREAMS})}},
    "path-without-cut": {
        "direct": {"every event of the seed": (path_without_cut(), set()), "every event, physics": (beam_gate("physics"), {STREAMS}),
                   "every event, unbiased": (beam_gate("unbiased", purpose="rates"), {STREAMS})},
        "detours": [path_without_cut(detour=True)],
        "wrong": {
            "behind a seed without a plan": (steps(path_without_cut(), in_block(plan_of("hardware_tag_and_probe"), path="hw_coincidence")), {
                "error td1_plan_missing"}),
            "behind a monitoring seed that cuts": (steps(unmeasured_gate, in_block(path_of("sw_scouting"), seeds=["hw_tower"])), {
                "error td1_plan_missing", "warning td1_cut_not_probed", NOT_BOUND, STREAMS}),
            "with terms": (steps(beam_gate("physics"), in_block(lambda e: path_of("hw_beam_gate")(e)["logic"], terms=[threshold("beam_phase", 1.0)])), {
                "error td0_accept_with_condition"}),
            "with a veto": (steps(beam_gate("physics"), in_block(lambda e: path_of("hw_beam_gate")(e)["logic"], veto=threshold("veto_hits", 5.0),
                                                                 random_veto_loss=0.0, veto_self_inefficiency=0.0)), {
                "error td0_accept_with_condition", "error td0_veto_not_allowed"}),
            "inside a condition": (steps(beam_gate("physics"), in_block(path_of("hw_beam_gate"), logic={
                "op": "or", "terms": [{"op": "accept"}, threshold("beam_phase", 1.0)]}, probed_variables=["beam_phase"])), {
                "error td0_accept_with_condition"}),
            "an external signal that names no cut": (path_without_cut(op="external"), {
                "error td1_plan_missing", "error td1_probed_variables_missing", "error td5_variable_not_bound", "warning td0_logic_parameter_not_stated"}),
            "prescaled and unbiased without a share": (beam_gate("unbiased", 1000, purpose="rates"), {"error td2_budget_share_missing"}),
            "unbiased without a purpose": (beam_gate("unbiased"), {"unresolved td2_path_not_sized", STREAMS})}},
    "lossless-streaming-stage": {
        "direct": {"buffer of the stream": (lossless_stream(), set())},
        "detours": [lossless_stream(detour=True)],
        "wrong": {
            "threshold in the buffer": (lossless_stream(path=True), {
                "error td8_unreduced_sample_missing", "unresolved td0_seeds_not_stated"}),
            "self-triggered stage without a path": (front_end_without_sample, {"error td8_unreduced_sample_missing"})}},
    "time-per-thread": {
        "direct": {"two threads": (time_per_thread(), set())},
        "detours": [time_per_thread(detour=True)],
        "wrong": {
            "product above the cores": (time_per_thread(seconds=0.04), {"error td4_budget_exceeded"}),
            "threads not stated": (time_per_thread(threads=None), {"error td4_budget_exceeded"}),
            "threads without a farm": (steps(time_per_thread(), in_block(budget_of("software"), farm_cores=None)), {
                "warning td4_threads_not_read", "warning td4_usage_without_limit"})}},
    "no-search": {
        "direct": {"with an objective": (no_search(), set()), "without an objective": (no_search(objective=False), set())},
        "detours": [no_search(detour=True)],
        "wrong": {
            "evaluations": (no_search(evaluations=9), {"error td6_search_stated_without_search"}),
            "search space": (no_search(search_space=[{"name": "threshold", "kind": "continuous", "low": 0.0, "high": 1.0}]), {
                "error td6_search_stated_without_search"}),
            "figure of merit": (no_search(figure_of_merit_value=1.0, figure_of_merit_uncertainty=0.1), {"error td6_search_stated_without_search"}),
            "method left out": (no_search_block, {"error td6_optimization_missing", "warning td13_sample_roles_differ"}),
            "samples of the cuts left out": (steps(no_search(), in_block(lambda e: e["optimization"], optimization_samples=None)), {
                "warning td6_cut_samples_not_stated", "warning td13_sample_roles_differ"}),
            "a search without an objective": (in_block(lambda e: e, objective=None), {"unresolved td11_objective_not_stated"})}},
    "prescale-not-an-integer": {
        "direct": {"one event in 1.5": (broken_prescale(), set())},
        "detours": [broken_prescale(detour=True)],
        "wrong": {
            "below one": (broken_prescale(prescale=0.5, sized=1.0), {"error schema.any_of"}),
            "negative": (broken_prescale(prescale=-1.5, sized=1.0), {"error schema.any_of"}),
            "sized below one": (broken_prescale(prescale=1, sized=0.5), {"error schema.any_of"}),
            "above the sized one": (broken_prescale(sized=1.0), {"error td2_prescale_larger_than_sized"})}},
    "rates-from-monitoring": {
        "direct": {"the menu that runs": (monitored_rates(), set())},
        "detours": [],
        "wrong": {
            "a new path": (monitored_rates("sw_muon_tight"), {"warning td10_rates_of_another_menu"}),
            "a new menu": (steps(monitored_rates(), in_block(lambda e: e, mode="new")), {"warning td10_rates_of_another_menu"})}},
    "dead-time-throttled-or-measured": {
        "direct": {model: (stated_dead_time(model), set()) for model in ("throttled", "measured")},
        "detours": [],
        "wrong": {f"{model}, {defect}": (stated_dead_time(model, fraction), codes) for model in ("throttled", "measured") for defect, fraction, codes in (
            ("fraction missing", None, {"error td4_live_time_missing"}), ("fraction below the target", 0.9, {"error td4_live_fraction_below_target"}))}},
    "other-search-method": {
        "direct": {"described": (gradient_search(method_description="gradient of a smoothed figure of merit"), set())},
        "detours": [],
        "wrong": {"not described": (gradient_search(), {"unresolved td6_method_not_described"})}},
    "majority-without-window": {
        "direct": {"objects of one event": (majority_without_window(), {"warning td7_window_not_stated"})},
        "detours": [majority_without_window(detour=True)],
        "wrong": {
            "path of a class with a window": (majority_without_window(path_class="time-window-multiplicity"), {"error td7_statement_missing"}),
            "path of an external signal": (majority_without_window(path_class="external"), {"error td7_statement_missing"}),
            "coincidence with a veto": (coincidence_without_window(3), {"error td7_statement_missing", NOT_BOUND}),
            "one term with a veto, without seeds": (coincidence_without_window(1), {
                "error td7_statement_missing", NOT_BOUND, "warning td0_terms_incomplete"}),
            "window without its accidentals": (majority_without_window(window_s=1e-7), {"error td7_statement_missing"})}},
    "veto-on-a-seeded-path": {
        "direct": {"veto on the threshold": (seeded_veto("veto"), {NOT_BOUND}),
                   "coincidence with one term": (seeded_veto("coincidence-veto"), {NOT_BOUND, "warning td0_terms_incomplete"})},
        "detours": [seeded_veto("cut")],
        "wrong": {
            "veto inside the logic": (veto_inside, {"error td0_veto_not_allowed"}),
            "first stage without seeds": (unseeded_veto, {"error td0_veto_not_allowed"}),
            "veto, one loss missing": (seeded_veto("veto", random_veto_loss=0.01), {"error td7_statement_missing", NOT_BOUND}),
            "coincidence, one loss missing": (seeded_veto("coincidence-veto", veto_self_inefficiency=0.01), {
                "error td7_statement_missing", NOT_BOUND, "warning td0_terms_incomplete"})}},
    "unbiased-path-for-rates": {
        "direct": {"for the rates": (unbiased_for_rates(), set())},
        "detours": [unbiased_for_rates(detour=True)],
        "wrong": {
            "a plan uses it": (unbiased_for_rates(keep_plan=True), {"error td2_purpose_differs"}),
            "no purpose and no plan": (unbiased_for_rates(purpose=None), {"unresolved td2_path_not_sized"}),
            "purpose efficiency and no plan": (unbiased_for_rates(purpose="efficiency"), {"unresolved td2_path_not_sized"}),
            "purpose of a reference path": (steps(unbiased_for_rates(), in_block(path_of("hw_random"), role="reference")), {
                "unresolved td2_path_not_sized", "warning td2_purpose_not_read"}),
            "purpose of a physics path": (in_block(path_of("hw_muon"), purpose="rates"), {"warning td2_purpose_not_read"})}},
}


def with_subsystems(of_path: list, of_reference: list, of_seed: list | None = None):
    """The muon path measured with another part of the detector; the seed of the reference is a random trigger or, with of_seed, a jet path."""
    def edit(ext: dict) -> None:
        named(ext["efficiency_plan"], "muon_orthogonal")["method"] = "subsystem-orthogonal"
        for name, parts in (("sw_muon", of_path), ("sw_jet", of_reference)):
            if parts:
                named(ext["paths"], name)["subsystems"] = parts
        if of_seed:
            named(ext["paths"], "hw_random").update(role="monitoring", logic=threshold("online_jet_et", 50.0), subsystems=of_seed)
            named(ext["efficiency_plan"], "coincidence_unbiased").update(reference_path="hw_muon")
    return edit


def from_simulation(samples: tuple = ("sample_a",), origin: str = "data"):
    """The coincidence measured with simulated events; samples: those of its bias check."""
    def edit(ext: dict) -> None:
        plan = named(ext["efficiency_plan"], "coincidence_injection")
        plan["method"] = "simulation"
        del plan["injection"]
        if samples:
            plan["bias_check"]["samples"] = list(samples)
        named(ext["samples"], "sample_a")["origin"] = origin
    return edit


def with_result(**result):
    return in_block(plan_of("muon_orthogonal"), result=result)


def cross_fitted(*left_out: str):
    def edit(ext: dict) -> None:
        trigger_design_fixtures.cross_fitted({}, ext)
        for key in left_out:
            del ext["optimization"][key]
    return edit


def with_windows(of_logic, of_accidentals):
    def edit(ext: dict) -> None:
        logic = named(ext["paths"], "hw_coincidence")["logic"]
        logic["window_s"] = of_logic
        logic["accidentals"]["window_s"] = of_accidentals
    return edit


def low_column(low=0.0, high=10.0):
    """The interval of the first prescale column; None leaves a side out."""
    interval = {k: v for k, v in (("low", low), ("high", high)) if v is not None}
    return in_block(lambda e: e["prescale_columns"][0], intervals={"instantaneous_intensity": interval})


def burst(control_count: dict | None = None, **changes):
    """hw_coincidence counts hits in a sliding window: the rate is simulated, and the count in a control sample agrees with it.
    control_count: other fields of this test; changes: other fields of the accidentals; None removes one."""
    def edit(ext: dict) -> None:
        count = {"method": "control-count", "result": 1.02, "uncertainty": 0.03, "file": file_ref("control_count.json"), **(control_count or {})}
        rate = {"rate_hz": 0.1, "treatment": "simulated", "window_convention": "sliding-window", "window_s": 1e-6, **changes}
        named(ext["paths"], "hw_coincidence")["logic"] = {
            "op": "window-multiplicity", "minimum_multiplicity": 5, "window_s": 1e-6, "cut_variables": ["time_difference"],
            "accidentals": {k: v for k, v in rate.items() if v is not None},
            "channel_independence": {"assumption": "Poisson hits", "test": {k: v for k, v in count.items() if v is not None}}}
    return edit


def in_coincidence(block: str, **fields):
    """hw_coincidence stays a k-of-n; fields of its accidentals or of its independence test."""
    def find(ext: dict) -> dict:
        logic = named(ext["paths"], "hw_coincidence")["logic"]
        return logic["accidentals"] if block == "accidentals" else logic["channel_independence"]["test"]
    return in_block(find, **fields)


def buffer_sample(**fields):
    """The buffer of lossless_stream() with an unreduced sample, which nobody asks for there."""
    return steps(lossless_stream(detour=True), in_block(lambda e: stage_of("raw_data_buffer")(e)["unreduced_sample"], **fields))


UNEQUAL = [1e-7] * 7 + [2e-7]
OPEN_EDGE = {"error unresolved_not_listed", "unresolved td0_input_unknown"}
OTHER_ROWS = {  # what is right or wrong -> (design, its findings); decided in schema-decisions.md, groups 2 to 5
    "another part of the detector": (with_subsystems(["muon_chambers"], ["calorimeter"]), set()),
    "the same part of the detector": (with_subsystems(["calorimeter", "muon_chambers"], ["calorimeter"]), {"error td1_subsystem_shared"}),
    "no part of the detector stated": (with_subsystems([], []), {"warning td1_subsystems_not_stated"}),
    "part of the reference not stated": (with_subsystems(["muon_chambers"], []), {"warning td1_subsystems_not_stated"}),
    "seed of the reference in the same part": (with_subsystems(["muon_chambers"], ["calorimeter"], ["muon_chambers"]), {
        "error td1_subsystem_shared", "warning td1_reference_not_written"}),
    "no prescale stated": (in_block(path_of("sw_jet"), prescale=None), {"warning td2_prescale_not_stated"}),
    "one unknown edge, the others cover": (low_column(low="unknown"), OPEN_EDGE),
    "one unknown edge, a gap elsewhere": (low_column(low="unknown", high=9.0), OPEN_EDGE | {"error td0_condition_gap"}),
    "one unknown edge, the known one lies in the other column": (low_column(low="unknown", high=11.0), OPEN_EDGE | {"error td0_condition_overlap"}),
    "one unknown edge that decides about an overlap": (steps(low_column(), in_block(lambda e: e["prescale_columns"][1], intervals={
        "instantaneous_intensity": {"low": "unknown", "high": 20.0}})), OPEN_EDGE),
    "one unknown edge beside an overlap": (steps(low_column(high=12.0), in_block(lambda e: e["prescale_columns"][1], intervals={
        "instantaneous_intensity": {"low": 10.0, "high": "unknown"}})), OPEN_EDGE | {"error td0_condition_overlap"}),
    "column without a lower edge": (low_column(low=None), set()),
    "column without an upper edge": (low_column(high=None), {"error td0_condition_overlap"}),
    "simulation checked on data": (from_simulation(), set()),
    "simulation checked on simulation": (from_simulation(origin="simulation"), {
        "error td1_bias_check_not_on_data", "error td10_source_class_mismatch"}),
    "simulation, sample of the check not named": (from_simulation(()), {"error td1_bias_check_not_on_data"}),
    "injected pulses without a rate": (in_block(lambda e: plan_of("coincidence_injection")(e)["injection"], rate_hz="not-applicable"), set()),
    "measured efficiency": (with_result(value=0.95, uncertainty=0.004, process="signal"), set()),
    "measured efficiency without its uncertainty": (with_result(value=0.95, process="signal"), {"unresolved td2_result_uncertainty_not_stated"}),
    "measured efficiency of no stated process": (with_result(value=0.95, uncertainty=0.004), {"warning td2_result_process_not_stated"}),
    "measured efficiency, less precise than planned": (with_result(value=0.95, uncertainty=0.01, process="signal"), {"warning td2_result_above_target"}),
    "inefficiency of the reference of a bootstrap": (in_block(plan_of("tight_bootstrap"), implied_reference=INEFFICIENCY), {
        "warning td1_implied_reference_not_read"}),
    "search without its value": (in_block(lambda e: e["optimization"], figure_of_merit_value=None), {"warning td6_search_not_stated"}),
    "search without its evaluation sample": (steps(in_block(lambda e: e["optimization"], evaluation_samples=None), lambda e: e["samples"].pop()), {
        "error td6_search_samples_missing"}),
    "cross-fitted": (cross_fitted(), set()),
    "cross-fitted without its optimism": (cross_fitted("optimism"), {"unresolved td6_cross_fitted_value_not_stated"}),
    "cross-fitted without its uncertainty": (cross_fitted("figure_of_merit_uncertainty"), {"unresolved td6_cross_fitted_value_not_stated"}),
    "one window for each channel": (with_windows(UNEQUAL, UNEQUAL), set()),
    "one window for all, another in one channel": (with_windows(1e-7, UNEQUAL), {"warning td7_window_differs"}),
    "windows of the channels exchanged": (with_windows(UNEQUAL, UNEQUAL[::-1]), {"warning td7_window_differs"}),
    "burst in a sliding window": (burst(), set()),
    "burst, rate from the scan statistics": (burst(treatment="exact"), set()),
    "burst, leading order inside its range": (burst(treatment="leading-order-formula", validity_variable=0.005, within_validity=True,
                                                    relative_bound=0.01), set()),
    "burst, leading order outside its range": (burst(treatment="leading-order-formula", validity_variable=2.0, within_validity=False,
                                                     relative_bound=4.0), {"error td7_formula_outside_validity"}),
    "burst, leading order of no stated range": (burst(treatment="leading-order-formula"), {"error td7_validity_variable_missing"}),
    "burst without its rate": (burst(rate_hz=None), {"error td7_statement_missing"}),
    "control count without its uncertainty": (burst({"uncertainty": None}), {"error td7_statement_missing"}),
    "control count without its ratio": (burst({"result": None}), {"error td7_statement_missing"}),
    "sliding window of a coincidence": (in_coincidence("accidentals", window_convention="sliding-window"), {"error td7_window_multiplicity_only"}),
    "control count of a coincidence": (in_coincidence("test", method="control-count"), {"error td7_window_multiplicity_only"}),
    "unreduced sample of a stage without paths": (buffer_sample(fraction=0.02), set()),
    "unreduced sample of a stage without paths, too small": (buffer_sample(fraction=0.001), {"error td8_fraction_too_small"}),
    "too few windows": (with_windows(UNEQUAL[1:], UNEQUAL[1:]), {"error td7_windows_not_by_channel"}),
}


# ---- corrections after an independent probe of the rules
def later_stage(seeds: tuple = (), size: float = 1.0, role: str = "physics", logic: dict | None = None, **stage):
    """A software stage behind the menu with one path, that accepts every event unless `logic` cuts. size: that of its events, relative
    to those it reads; stage: more fields of the stage."""
    def edit(ext: dict) -> None:
        ext["graph"]["stages"].append({"id": "event_copy", "kind": "software", "after": ["software"], "dead_time": {"model": "none"},
                                       "budget": {"headroom": 0.1, "rate_hz": 5000.0, "bandwidth_Bps": 1.0e6}, **stage})
        ext["graph"]["streams"].append({"id": "copies", "event_content": "what each path before it gives"})
        ext["paths"].append({"id": "copy_all", "stage": "event_copy", "class": "event", "role": role, "prescale": 1, "seeds": list(seeds),
                             "streams": ["copies"], "logic": logic or {"op": "accept"}})
        for column in rate_columns(ext):
            read = column["stages"][1]
            entry = {k: read[k] for k in ("or_rate_hz", "or_rate_uncertainty_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps")}
            entry = {"stage": "event_copy", **entry, "bandwidth_Bps": size * read["bandwidth_Bps"]}
            entry["pattern_table"] = {"prescale_state": "after-prescale", "patterns": [
                {"paths": ["copy_all"], "rate_hz": entry["or_rate_hz"], "bandwidth_Bps": entry["bandwidth_Bps"]}]}
            column["stages"].append(entry)
    return edit


def copy_prescale(prescale):
    """Another prescale of the path of later_stage(): one for all columns, or {column: prescale}."""
    def edit(ext: dict) -> None:
        if isinstance(prescale, dict):
            named(ext["paths"], "copy_all").pop("prescale")
        else:
            named(ext["paths"], "copy_all")["prescale"] = prescale
        for column in ext["prescale_columns"] if isinstance(prescale, dict) else []:
            column["prescales"]["copy_all"] = prescale.get(column["id"], 1)
        for column in rate_columns(ext):
            for table in [column["stages"][-1]["pattern_table"]] if "pattern_table" in column["stages"][-1] else []:
                if prescale == 0 or (isinstance(prescale, dict) and prescale.get(column["column"]) == 0):
                    table["patterns"][0]["paths"] = ["copy_towers"]
                    table["patterns"] = table["patterns"][:1]
    return edit


def low_path(value: float):
    """hw_low: a prescaled reference in the first stage, on the variable of hw_muon."""
    def edit(ext: dict) -> None:
        ext["paths"].append({"id": "hw_low", "stage": "hardware", "class": "event", "role": "reference", "streams": ["monitor"], "prescale": 20,
                             "budget_share": 0.01, "logic": threshold("online_muon_pt", value)})
        for column in rate_columns(ext):
            for table in [column["stages"][0]["pattern_table"]] if "pattern_table" in column["stages"][0] else []:
                table["patterns"].append({"paths": ["hw_low"], "rate_hz": 0.0, "bandwidth_Bps": 0.0})
        for plan in ext["efficiency_plan"]:
            if plan.get("reference_path") == "hw_low":
                plan["sizing"].update(prescale=20)
                plan["sizing"]["bins"][0]["signal_probes"] = 1.0e6
    return edit


def cutting_path(prescale: int):
    """A second path of later_stage() with a threshold."""
    def edit(ext: dict) -> None:
        ext["paths"].append({"id": "copy_towers", "stage": "event_copy", "class": "event", "role": "monitoring", "prescale": prescale, "seeds": [],
                             "streams": ["main"], "logic": threshold("tower_et", 5.0)})
        for column in rate_columns(ext) if prescale else []:
            column["stages"][-1]["pattern_table"]["patterns"].append({"paths": ["copy_towers"], "rate_hz": 0.0, "bandwidth_Bps": 0.0})
    return edit


def in_roles(role: str, *names: str):
    return lambda ext: [named(ext["paths"], n).update(role=role) for n in names]


def own_plan(path_id: str, reference: str, **fields):
    """A plan of the path like that of sw_muon, with this reference."""
    def edit(ext: dict) -> None:
        plan = copy.deepcopy(named(ext["efficiency_plan"], "muon_orthogonal"))
        ext["efficiency_plan"].append({**plan, "id": f"{path_id}_plan", "path": path_id, "reference_path": reference, **fields})
        if reference in ("sw_muon_loose", "hw_low"):
            ext["efficiency_plan"][-1]["sizing"].update(prescale=20)
            ext["efficiency_plan"][-1]["sizing"]["bins"][0]["signal_probes"] = 1.0e6
    return edit


def second_seed(off: tuple = (), blocks: tuple = ("plan", "binding"), variable: str = "online_muon_pt"):
    """sw_muon also has the seed hw_tower, which cuts on the same variable; the analysis asks for that seed, which these columns switch off."""
    def edit(ext: dict) -> None:
        ext["paths"].append({"id": "hw_tower", "stage": "hardware", "class": "event", "role": "monitoring", "streams": ["monitor"], "prescale": 1,
                             "logic": threshold(variable, 5.0)})
        for column in ext["prescale_columns"]:
            column["prescales"]["hw_tower"] = 0 if column["id"] in off else 1
        for column in rate_columns(ext):
            for table in [column["stages"][0]["pattern_table"]] if "pattern_table" in column["stages"][0] else []:
                table["patterns"].append({"paths": ["hw_tower"], "rate_hz": 0.0, "bandwidth_Bps": 0.0})
        named(ext["paths"], "sw_muon")["seeds"] = ["hw_muon", "hw_tower"]
        binding = copy.deepcopy(named(ext["offline_binding"], "muon_pt"))
        ext["offline_binding"].append({**binding, "id": "seeded_muon_pt", "paths": ["sw_muon"]})
        named(ext["offline_binding"], "muon_pt")["paths"] = ["hw_muon", "sw_muon_tight"]
        for block in blocks:
            place = plan_of("muon_orthogonal")(ext) if block == "plan" else ext["offline_binding"][-1]
            place["required_seeds"] = {"sw_muon": ["hw_tower"]}
    return edit


def looser_threshold(value: float, stated: dict = INEFFICIENCY, veto: bool = False):
    """sw_muon_tight (above 28) is measured with sw_muon_loose above `value`; veto: the path has one, too."""
    def edit(ext: dict) -> None:
        named(ext["paths"], "sw_muon_loose")["logic"]["value"] = value
        plan = named(ext["efficiency_plan"], "tight_bootstrap")
        plan.update(method="orthogonal-reference", implied_reference=dict(stated))
        del plan["chain"]
        if veto:
            named(ext["paths"], "sw_muon_tight")["logic"].update(veto={"op": "external", "signal": "veto counter", "cut_variables": ["veto_hits"]},
                                                                 random_veto_loss=0.01, veto_self_inefficiency=0.001)
            named(ext["paths"], "sw_muon_tight")["probed_variables"].append("veto_hits")
    return edit


def counted(k: int = 3, n: int = 8, window=1e-7, variables: tuple | None = ("time_difference",), op: str = "k-of-n") -> dict:
    """A count of channels, or of hits, whose terms are not stated."""
    logic = {"op": op, "window_s": window, "accidentals": accidentals(window_s=window), "channel_independence": independence()}
    logic |= {"k": k, "n": n} if op == "k-of-n" else {"minimum_multiplicity": k}
    return logic if variables is None else {**logic, "cut_variables": list(variables)}


def count_reference(of_path: dict, of_reference: dict, parts: tuple = (), reference_class: str = "time-window-multiplicity", chain: bool = False):
    """hw_coincidence is measured with hw_random, which counts, too. parts: the subsystems of the two; chain: as a bootstrap."""
    def edit(ext: dict) -> None:
        path, reference = named(ext["paths"], "hw_coincidence"), named(ext["paths"], "hw_random")
        path["logic"], reference["logic"], reference["class"] = of_path, of_reference, reference_class
        for block, names in zip((path, reference), parts):
            block["subsystems"] = list(names)
        plan = named(ext["efficiency_plan"], "coincidence_unbiased")
        if chain:
            plan.update(method="bootstrap", chain={"variable": "time_difference", "nested": True})
        else:
            plan["implied_reference"] = dict(INEFFICIENCY)
    return edit


def seed_of_the_path(planned: bool = False, of_both: bool = False):
    """sw_muon (muon chambers) also needs hw_tower, a calorimeter path; the reference uses the calorimeter. planned: hw_tower has a plan
    of its own; of_both: it seeds the reference, too."""
    def edit(ext: dict) -> None:
        with_subsystems(["muon_chambers"], ["tracker"] if of_both else ["calorimeter"])(ext)
        second_seed(blocks=(), variable="tower_et")(ext)
        named(ext["paths"], "hw_tower")["subsystems"] = ["calorimeter"]
        named(ext["paths"], "hw_muon")["subsystems"] = ["muon_chambers"]
        if not of_both:
            named(ext["paths"], "sw_muon")["probed_variables"].append("tower_et")
        ext["offline_binding"][-1]["trigger_variables"] = ["online_muon_pt", "tower_et"]
        if planned:
            own_plan("hw_tower", "hw_random", method="unbiased-stream")(ext)
        if of_both:
            named(ext["paths"], "sw_jet")["seeds"] = ["hw_tower"]
            named(ext["efficiency_plan"], "coincidence_unbiased").update(reference_path="hw_random")
    return edit


def vetoed(op: str, **fields):
    """sw_muon_tight asks for two conditions of one event record and few veto hits."""
    def edit(ext: dict) -> None:
        path = named(ext["paths"], "sw_muon_tight")
        path["logic"] = {"op": op, "terms": [path["logic"], threshold("muon_hits", 3.0, "count")], "veto": threshold("veto_hits", 5.0, "count"),
                         "random_veto_loss": 0.01, "veto_self_inefficiency": 0.001, **fields}
        path["probed_variables"] = ["online_muon_pt", "muon_hits", "veto_hits"]
    return edit


def synthetic_simulation(samples: tuple, simulated: list | None = None):
    """The samples are synthetic and an efficiency is from simulation; simulated: the samples behind it."""
    def edit(ext: dict) -> None:
        from_simulation(samples)(ext)
        for sample in ext["samples"]:
            sample["origin"] = "synthetic"
        if simulated:
            named(ext["efficiency_plan"], "coincidence_injection")["sizing"].update(samples=simulated, weight_inflation=1.0)
    return edit


def builder_with_dead_time(ratio: float):
    """An event builder without paths that is dead for 10 % of the time; ratio: its stated rates over those that feed it."""
    def edit(ext: dict) -> None:
        budgeted_buffer("no table", rate=ratio, bandwidth=ratio)(ext)
        named(ext["graph"]["stages"], "disk_buffer")["dead_time"] = {"model": "measured", "live_fraction_target": 0.85}
        for block in (ext["rate_estimate"], *ext["robustness"]):
            block["live_time"] += [{"stage": "disk_buffer", "condition_bin": b, "live_fraction": 0.9} for b in ("low", "high")]
    return edit


def variation_from(source_class: str):
    """The menu that runs, with rates from recorded events; the variation names its own source class."""
    def edit(ext: dict) -> None:
        monitored_rates()(ext)
        ext["rate_estimate"]["source_class"] = "enhanced-bias-weighted"
        for column in ext["robustness"][0]["columns"]:
            column["source_class"] = source_class
    return edit


UNDECIDED, NOT_IMPLIED = "unresolved td1_implication_not_decided", "error td1_reference_not_implied"
SAME_LOGIC = "error td1_reference_not_looser"
NO_SAMPLE = "error td8_unreduced_sample_missing"


# ---- corrections after the second probe
LAYERS = [f"layer_{i}_charge" for i in range(1, 5)]
PLANES = [f"plane_{i}_charge" for i in range(1, 5)]


def layers(k: int, window: float | None = 1e-7, value: float = 1.0, first: float | None = None, names: list | None = None) -> dict:
    """k of four layers above a threshold in a window; first: the threshold of the first layer; names: other channels than LAYERS."""
    node = {"op": "k-of-n", "k": k, "n": 4, "terms": [threshold(v, first if first and v == LAYERS[0] else value) for v in names or LAYERS]}
    return node if window is None else {**node, "window_s": window, "accidentals": accidentals(window_s=window), "channel_independence": independence()}


def both_hold(*terms: dict) -> dict:
    return {"op": "and", "terms": list(terms)}


def layers_reference(of_path: dict, of_reference: dict, parts: tuple = (), chain: str | None = None):
    """count_reference() with the layers as cut variables. chain: the variable of a bootstrap, whose reference has a looser cut on it."""
    def edit(ext: dict) -> None:
        count_reference(of_path, of_reference, parts, reference_class="event", chain=bool(chain))(ext)
        names = [*LAYERS, *([chain] if chain else [])]
        named(ext["paths"], "hw_coincidence")["probed_variables"] = names
        named(ext["offline_binding"], "time_difference")["trigger_variables"] = names
        if chain:
            named(ext["efficiency_plan"], "coincidence_unbiased")["chain"]["variable"] = chain
    return edit


def layers_in_stages(of_seed: dict, of_path: dict, of_reference: dict):
    """The seed hw_muon and the path sw_muon count the layers; hw_layers, a reference of its own, counts them, too."""
    def edit(ext: dict) -> None:
        second_seed(blocks=())(ext)
        reference = named(ext["paths"], "hw_tower")
        reference.update(id="hw_layers", role="reference", budget_share=0.01, logic=of_reference)
        for column in ext["prescale_columns"]:
            del column["prescales"]["hw_tower"]
        for column in rate_columns(ext):
            for table in [column["stages"][0]["pattern_table"]] if "pattern_table" in column["stages"][0] else []:
                table["patterns"][-1]["paths"] = ["hw_layers"]
        for name, logic in (("hw_muon", of_seed), ("sw_muon", of_path)):
            named(ext["paths"], name).update(logic=logic, probed_variables=list(LAYERS))
        named(ext["paths"], "sw_muon")["seeds"] = ["hw_muon"]
        for binding in ext["offline_binding"]:
            if binding["variable"] == "muon_pt" or binding["id"] in ("muon_pt", "seeded_muon_pt"):
                binding["trigger_variables"] = ["online_muon_pt", *LAYERS] if "sw_muon_tight" in binding["paths"] else list(LAYERS)
        named(ext["paths"], "sw_jet")["role"] = "monitoring"
        named(ext["efficiency_plan"], "muon_orthogonal").update(reference_path="hw_layers", implied_reference=dict(INEFFICIENCY))
    return edit


def calibration_seed(prescale: int = 0):
    """sw_scouting accepts what hw_muon, a planned path that is no physics path here, and the calibration path hw_tower give."""
    def edit(ext: dict) -> None:
        unmeasured_gate(ext)
        named(ext["paths"], "hw_tower").update(role="calibration", prescale=prescale)
        named(ext["paths"], "hw_muon")["role"] = "monitoring"
        if not prescale:
            for column in rate_columns(ext):
                for pattern in column["stages"][0].get("pattern_table", {}).get("patterns", []):
                    pattern["paths"].remove("hw_tower")
    return edit


def copy_of_a_copy(planned: bool = True, second: bool = False, dependent: bool = False):
    """copy_all accepts what sw_scouting accepts, and that what the monitoring path hw_tower accepts. planned: sw_scouting has a plan;
    second: copy_all also takes what the monitoring path sw_towers accepts, which has none; dependent: copy_all has a plan, too, with a
    reference that cuts on the variable of hw_tower."""
    def edit(ext: dict) -> None:
        unmeasured_gate(ext)
        named(ext["paths"], "sw_scouting")["seeds"] = ["hw_tower"]
        if planned:
            own_plan("sw_scouting", "sw_jet")(ext)
        ext["offline_binding"].append({**copy.deepcopy(named(ext["offline_binding"], "muon_pt")), "id": "towers", "paths": ["sw_scouting", "copy_all"],
                                       "trigger_variables": ["tower_et"]})
        later_stage(seeds=("sw_scouting", *(("sw_towers",) if second else ())))(ext)
        if second:
            named(ext["paths"], "sw_scouting")["role"] = "monitoring"
            ext["paths"].append({"id": "sw_towers", "stage": "software", "class": "event", "role": "monitoring", "prescale": 1, "seeds": ["hw_random"],
                                 "streams": ["monitor"], "logic": threshold("tower_et", 9.0)})
            for column in rate_columns(ext):
                for table in [column["stages"][1]["pattern_table"]] if "pattern_table" in column["stages"][1] else []:
                    table["patterns"].append({"paths": ["sw_towers"], "rate_hz": 0.0, "bandwidth_Bps": 0.0})
        if dependent:
            named(ext["paths"], "sw_jet")["logic"] = threshold("tower_et", 50.0)
            own_plan("copy_all", "sw_jet")(ext)
    return edit


def majority_in_veto(widths: int, channels: int = 4):
    """A coincidence of one term, the majority 2 of `channels`, with a veto; both state a list of windows."""
    window = [1e-7] * widths

    def edit(ext: dict) -> None:
        stated = {"window_s": window, "accidentals": accidentals(window_s=window), "channel_independence": independence()}
        majority = {"op": "k-of-n", "k": 2, "n": channels, "terms": [threshold("chamber_charge", 1.0)], **stated, "window_s": [1e-7] * channels,
                    "accidentals": accidentals(window_s=[1e-7] * channels)}
        path = named(ext["paths"], "hw_coincidence")
        path["logic"] = {"op": "coincidence-veto", "terms": [majority], "veto": threshold("veto_hits", 5.0, "count"), "random_veto_loss": 0.01,
                         "veto_self_inefficiency": 0.001, **stated}
        path["probed_variables"] = ["chamber_charge", "veto_hits"]
        named(ext["offline_binding"], "time_difference")["trigger_variables"] = ["chamber_charge", "veto_hits"]
    return edit


def bound_with_the_plan(ext: dict) -> None:
    """The binding of sw_muon requires the seed hw_muon, and so does its plan; the other seed hw_tower cuts on tower_et."""
    second_seed(variable="tower_et")(ext)
    for block in (plan_of("muon_orthogonal")(ext), ext["offline_binding"][-1]):
        block["required_seeds"] = {"sw_muon": ["hw_muon"]}


def charge_count(k: int) -> dict:
    """k of 8 channels above one threshold: nothing but the number names the channels."""
    return {**counted(k, variables=None), "terms": [threshold("time_difference", 1.0)]}


OTHER_PART, ONE_PART, MORE_PARTS = (("top",), ("bottom",)), (("top",), ("top",)), (("top", "veto"), ("top",))
NOT_DECIDED_CHAIN = "unresolved td1_chain_not_decided"
SECOND_CORRECTIONS = {
    "A named seeds": {
        "right: a physics path, a reference and the random trigger": (path_without_cut(seeds=("hw_muon", "hw_random")), set()),
        "right: a monitoring path that cuts beside a physics path": (unmeasured_gate, {STREAMS}),
        "the monitoring path alone": (steps(unmeasured_gate, in_block(path_of("sw_scouting"), seeds=["hw_tower"])), {
            "error td1_plan_missing", "warning td1_cut_not_probed", NOT_BOUND, STREAMS})},
    "B plan against one of the seeds": {
        "right: looser than the physics seed": (steps(path_without_cut(seeds=("hw_muon", "hw_low")), low_path(5.0), own_plan(
            "sw_scouting", "hw_low", implied_reference=dict(INEFFICIENCY))), set()),
        "as tight as the physics seed": (steps(path_without_cut(seeds=("hw_muon", "hw_low")), low_path(20.0), own_plan(
            "sw_scouting", "hw_low", implied_reference=dict(INEFFICIENCY))), {SAME_LOGIC}),
        "tighter than the physics seed": (steps(path_without_cut(seeds=("hw_muon", "hw_low")), low_path(30.0), own_plan(
            "sw_scouting", "hw_low", implied_reference=dict(INEFFICIENCY))), {NOT_IMPLIED})},
    "C counts with terms": {
        "right: fewer layers": (layers_reference(layers(3), layers(2)), set()),
        "right: longer window and lower thresholds": (layers_reference(layers(3), layers(3, 2e-7, 0.5)), set()),
        "right: one of two counts is looser": (layers_reference(both_hold(layers(3), layers(4, 2e-7)), both_hold(layers(2), layers(4, 2e-7))), set()),
        "right: across stages": (layers_in_stages(layers(2), layers(3, 2e-7), layers(2, 2e-7)), set()),
        "k of one count, window of the other": (layers_reference(both_hold(layers(2), layers(3, 2e-7)), layers(3)), {UNDECIDED}),
        "k of one count, window of the other, across stages": (layers_in_stages(layers(2), layers(3, 2e-7), layers(3)), {UNDECIDED}),
        "window of one count, thresholds of the other": (layers_reference(both_hold(layers(2), layers(4, None, 3.0)), layers(4, 1e-7, 3.0)), {
            UNDECIDED, "error td7_statement_missing"}),
        "one threshold of the other count": (layers_reference(both_hold(layers(3), layers(3, 2e-7, first=5.0)), layers(3, first=5.0)), {UNDECIDED}),
        "bootstrap, k of one count, window of the other": (layers_reference(
            both_hold(layers(2), layers(3, 2e-7), threshold("tower_et", 9.0)), both_hold(layers(3), threshold("tower_et", 5.0)), chain="tower_et"), {
                NOT_DECIDED_CHAIN}),
        "window of one count, layers of the other": (layers_reference(both_hold(layers(3), layers(3, None, names=PLANES)), layers(3, names=PLANES)), {
            UNDECIDED, "error td7_statement_missing", "warning td1_cut_not_probed", NOT_BOUND}),
        "more layers": (layers_reference(layers(2), layers(3)), {NOT_IMPLIED}),
        "the same count": (layers_reference(layers(3), layers(3)), {SAME_LOGIC})},
    "D one path takes everything": {
        "right: beside a path that cuts": (steps(later_stage(streaming=True, role="monitoring"), cutting_path(1)), set()),
        "takes the events of one path only": (steps(later_stage(seeds=("sw_muon",), streaming=True), cutting_path(1)), {NO_SAMPLE}),
        "has a prescale": (steps(later_stage(streaming=True, role="monitoring"), cutting_path(1), copy_prescale(10)), {NO_SAMPLE}),
        "is off": (steps(later_stage(streaming=True, role="monitoring"), cutting_path(1), copy_prescale(0)), {NO_SAMPLE}),
        "is off in one column": (steps(later_stage(streaming=True, role="monitoring"), cutting_path(1), copy_prescale({"high_intensity": 0})), {NO_SAMPLE}),
        "has an unknown prescale": (steps(later_stage(streaming=True, role="monitoring"), cutting_path(1), copy_prescale("unknown")), {
            "unresolved td8_input_unknown", "error unresolved_not_listed"})},
    "E plan before the seed": {
        "right: the seed has a plan": (copy_of_a_copy(), {STREAMS}),
        "it has none": (copy_of_a_copy(planned=False), {"error td1_plan_missing", "warning td1_cut_not_probed", STREAMS}),
        "another seed has none": (copy_of_a_copy(second=True), {"error td1_plan_missing", "warning td1_cut_not_probed", STREAMS}),
        "a second plan whose reference cuts on the same variable": (copy_of_a_copy(dependent=True), {DEPENDENT, STREAMS})},
    "F named seed that is off": {
        "right: off in every column": (calibration_seed(), set()),
        "on": (calibration_seed(prescale=1), {"error td1_plan_missing", "warning td1_cut_not_probed", NOT_BOUND, STREAMS})},
    "G windows of a majority in a veto": {
        "right: one for each channel": (majority_in_veto(4), set()),
        "one for each term": (majority_in_veto(1), {"error td7_windows_not_by_channel"}),
        "three for four channels": (majority_in_veto(3), {"error td7_windows_not_by_channel"})},
    "H detector parts": {
        "right: the same part, one threshold for all channels": (count_reference(charge_count(3), charge_count(2), ONE_PART), set()),
        "two parts, one threshold for all channels": (count_reference(charge_count(3), charge_count(2), OTHER_PART), {UNDECIDED}),
        "a further part, one threshold for all channels": (count_reference(charge_count(3), charge_count(2), MORE_PARTS), {UNDECIDED}),
        "right: a further part of the path, each channel named": (layers_reference(layers(3), layers(2), MORE_PARTS), set()),
        "two parts, each channel named": (layers_reference(layers(3), layers(2), OTHER_PART), {UNDECIDED}),
        "two parts, no window": (steps(layers_reference(layers(3, None), layers(2, None), OTHER_PART), in_block(
            path_of("hw_coincidence"), **{"class": "event"})), {UNDECIDED, "warning td7_window_not_stated"}),
        "two parts, no cut variable": (count_reference(counted(3, variables=()), counted(3, variables=()), OTHER_PART), {
            UNDECIDED, "warning td1_probed_not_cut", "unresolved td5_binding_not_linked"})},
    "I1 count of one": {
        "right: a count of two in a longer window": (count_reference(counted(2), counted(2, window=2e-7)), set()),
        "longer window": (count_reference(counted(1), counted(1, window=2e-7)), {SAME_LOGIC}),
        "longer window, with terms": (layers_reference(layers(1), layers(1, 2e-7)), {SAME_LOGIC})},
    "I2 smaller events": {
        "takes everything": (later_stage(streaming=True, size=0.3), {"warning td8_events_made_smaller"}),
        "right: takes the events of one path": (later_stage(seeds=("sw_muon",), streaming=True, size=0.3), set()),
        "right: has a prescale": (steps(later_stage(streaming=True, role="monitoring", size=0.3), copy_prescale(10)), set())},
    "I4 seed that nobody requires": {
        "right: left out by plan and binding": (bound_with_the_plan, set()),
        "left out by the plan only": (steps(bound_with_the_plan, lambda e: e["offline_binding"][-1].pop("required_seeds")), {
            "warning td1_cut_not_probed", NOT_BOUND, "warning td5_required_seeds_differ"})},
}
# the number of the finding -> {case: (design, its findings)}; each has a design that passes and a wrong one beside it
CORRECTIONS = {
    "1 streaming stage that accepts everything": {
        "right: copies the events": (later_stage(streaming=True), set()),
        "with a threshold": (later_stage(streaming=True, role="monitoring", logic=threshold("tower_et", 5.0)), {NO_SAMPLE}),
        "right: with a threshold in a second path": (steps(later_stage(streaming=True), cutting_path(1)), set()),
        "right: with a threshold in a path that is off": (steps(later_stage(streaming=True), cutting_path(0)), set()),
        "self-triggered": (later_stage(streaming=True, kind="front-end-self-trigger"), {NO_SAMPLE}),
        "makes the events smaller": (later_stage(streaming=True, size=0.3), {"warning td8_events_made_smaller"})},
    "2 seeds that claim no efficiency": {
        "right: every path of the menu": (later_stage(), set()),
        "right: makes the events smaller": (later_stage(size=0.3), set()),
        "right: names a reference path beside a physics path": (later_stage(seeds=("sw_muon", "sw_jet")), set()),
        "names reference paths only": (later_stage(seeds=("sw_jet",)), {"error td1_plan_missing", NOT_BOUND, "warning td1_cut_not_probed"}),
        "a physics path without a plan": (steps(later_stage(), in_roles("physics", "sw_jet"), in_block(
            plan_of("muon_orthogonal"), reference_path="hw_random", method="unbiased-stream")), {
                "error td1_plan_missing", "error td1_probed_variables_missing", NOT_BOUND}),
        "no physics path before it": (steps(later_stage(), in_roles("monitoring", "sw_muon", "sw_muon_tight")), {
            "error td1_plan_missing", "error td5_variable_not_bound", "warning td1_cut_not_probed"})},
    "3 plan of a path that accepts everything": {
        "right: independent reference": (steps(path_without_cut(), own_plan("sw_scouting", "sw_jet")), set()),
        "right: names the seed that counts": (steps(unmeasured_gate, own_plan("sw_scouting", "sw_jet", required_seeds={"sw_scouting": ["hw_muon"]})), {
            STREAMS}),
        "reference that cuts on the variable of the seed": (steps(path_without_cut(), own_plan("sw_scouting", "sw_muon_loose")), {DEPENDENT}),
        "the same, for the seed of a seed": (steps(later_stage(seeds=("sw_muon",)), own_plan("copy_all", "sw_muon_loose")), {DEPENDENT}),
        "the same, behind another path that accepts everything": (steps(path_without_cut(), later_stage(seeds=("sw_scouting",)), own_plan(
            "copy_all", "sw_muon_loose")), {DEPENDENT})},
    "4 required seed that is switched off": {
        "right: on": (second_seed(), set()),
        "off everywhere": (second_seed(("low_intensity", "high_intensity")), {"warning td1_physics_path_switched_off"}),
        "off in one column": (second_seed(("high_intensity",)), {"warning td1_required_seed_switched_off"}),
        "off in one column, asked by the binding only": (second_seed(("high_intensity",), ("binding",)), {
            "warning td1_required_seed_switched_off", "warning td5_required_seeds_differ"})},
    "5 reference that is not looser": {
        "right: lower threshold": (looser_threshold(10.0), set()),
        "right: same threshold, the path has a veto": (looser_threshold(28.0, veto=True), {NOT_BOUND}),
        "the same threshold": (looser_threshold(28.0), {SAME_LOGIC}),
        "loses every event": (looser_threshold(10.0, {"inefficiency": 1.0, "uncertainty": 0.0}), {"error td1_reference_loses_all"})},
    "6 seeds of the measured path": {
        "right: the seed has a plan of its own": (seed_of_the_path(planned=True), set()),
        "calorimeter seed, calorimeter reference": (seed_of_the_path(), {"error td1_subsystem_shared"}),
        "seed of both paths": (seed_of_the_path(of_both=True), {"warning td1_shared_seed_not_measured", "warning td1_cut_not_probed"})},
    "7 counts without terms": {
        "right: fewer channels": (count_reference(counted(3), counted(2)), set()),
        "right: longer window": (count_reference(counted(3), counted(3, window=2e-7)), set()),
        "right: fewer hits": (count_reference(counted(8, op="window-multiplicity"), counted(3, op="window-multiplicity")), set()),
        "right: bootstrap": (count_reference(counted(3), counted(2), chain=True), set()),
        "more channels": (count_reference(counted(2), counted(3)), {NOT_IMPLIED}),
        "more hits": (count_reference(counted(3, op="window-multiplicity"), counted(8, op="window-multiplicity")), {NOT_IMPLIED}),
        "more channels, bootstrap": (count_reference(counted(2), counted(3), chain=True), {
            "error td1_reference_not_looser", "error td1_chain_not_nested"}),
        "the same count": (count_reference(counted(3), counted(3)), {SAME_LOGIC}),
        "shorter window": (count_reference(counted(3), counted(2, window=2e-8)), {UNDECIDED}),
        "another number of channels": (count_reference(counted(3), counted(2, n=16)), {UNDECIDED}),
        "other variables": (count_reference(counted(3), counted(2, variables=("other_time",))), {UNDECIDED}),
        "hits against channels": (count_reference(counted(3), counted(2, op="window-multiplicity")), {UNDECIDED}),
        "hits of another class": (count_reference(counted(8, op="window-multiplicity"), counted(3, op="window-multiplicity"), (), "event"), {UNDECIDED}),
        "two detectors with the same numbers": (count_reference(counted(3), counted(2), (("top_array",), ("bottom_array",))), {UNDECIDED}),
        "nothing says which channels": (count_reference(counted(3, variables=None), counted(2, variables=None)), {
            UNDECIDED, "unresolved td1_path_cuts_not_stated", "unresolved td1_reference_cuts_not_stated", "unresolved td5_binding_not_linked"}),
        "more channels, beside a cut on the same variable": (count_reference({"op": "and", "terms": [
            counted(2), threshold("time_difference", 1.0, "ns")]}, counted(3)), {UNDECIDED})},
    "8 dead time of a stage without paths": {
        "right: rates of its live time": (builder_with_dead_time(1.0), set()),
        "rates with the dead time": (builder_with_dead_time(0.9), {"error td3_passed_rate_differs", INPUT})},
    "9 lists of windows": {
        "right: one for each term": (vetoed("coincidence-veto", window_s=[1e-7, 2e-7], accidentals=accidentals(window_s=[1e-7, 2e-7]),
                                            channel_independence=independence()), {NOT_BOUND}),
        "three for two terms": (vetoed("coincidence-veto", window_s=[1e-7] * 3, accidentals=accidentals(window_s=[1e-7] * 3),
                                       channel_independence=independence()), {NOT_BOUND, "error td7_windows_not_by_channel"}),
        "for hits in a window": (steps(burst(window_s=[1e-6, 2e-6]), in_block(lambda e: path_of("hw_coincidence")(e)["logic"], window_s=[1e-6, 2e-6])), {
            "error td7_windows_not_by_channel"})},
    "10 veto on conditions of one event record": {
        "right: and": (vetoed("and"), {NOT_BOUND}),
        "coincidence": (vetoed("coincidence-veto"), {NOT_BOUND, "error td7_statement_missing"})},
    "11 seed of a seed": {
        "right: the seed itself": (steps(later_stage(seeds=("sw_muon",)), own_plan("copy_all", "sw_jet", required_seeds={"copy_all": ["sw_muon"]})), set()),
        "its seed": (steps(later_stage(seeds=("sw_muon",)), own_plan("copy_all", "sw_jet", required_seeds={"sw_muon": ["hw_muon"]})), {
            "error td0_required_seed_not_possible"})},
    "13 simulation in a synthetic design": {
        "right: another synthetic sample": (synthetic_simulation(("sample_b",), ["sample_a"]), set()),
        "the simulated sample itself": (synthetic_simulation(("sample_a",), ["sample_a"]), {"error td1_bias_check_not_on_data"}),
        "nothing says which sample was simulated": (synthetic_simulation(("sample_b",)), {"error td1_bias_check_not_on_data"})},
    "14 warnings": {
        "right: variation of recorded events": (variation_from("enhanced-bias-weighted"), set()),
        "variation from the monitoring": (variation_from("online-monitoring"), {"warning td10_variation_from_monitoring"}),
        "right: small uncertainty": (with_result(value=0.95, uncertainty=1.0e-6, process="signal"), set()),
        "no uncertainty": (with_result(value=0.95, uncertainty=0.0, process="signal"), {"warning td2_result_uncertainty_zero"}),
        "right: veto that rejects many": (seeded_veto("veto", random_veto_loss=0.9, veto_self_inefficiency=0.0), {NOT_BOUND}),
        "veto that rejects all": (seeded_veto("veto", random_veto_loss=1.0, veto_self_inefficiency=0.0), {NOT_BOUND, "error td7_veto_rejects_all"})},
}


# ---- corrections after the second review
COSMIC = {"op": "external", "signal": "cosmic tagger", "cut_variables": ["cosmic_hit"]}
VETO_LOSSES = {"random_veto_loss": 0.01, "veto_self_inefficiency": 0.001}


def cut_below(variable: str, value: float, unit: str = "1") -> dict:
    return {**threshold(variable, value, unit), "comparison": "<="}


def muon_reference(of_path: dict, of_reference: dict, chain: bool = False):
    """sw_muon_tight is measured with sw_muon_loose; both have the seed hw_muon, a threshold at 20 GeV. chain: as a bootstrap."""
    def edit(ext: dict) -> None:
        path = named(ext["paths"], "sw_muon_tight")
        path["logic"], named(ext["paths"], "sw_muon_loose")["logic"] = of_path, of_reference
        path["probed_variables"] = ["online_muon_pt", "muon_isolation", "muon_eta", "cosmic_hit"]
        plan = named(ext["efficiency_plan"], "tight_bootstrap")
        if not chain:
            plan.update(method="orthogonal-reference", implied_reference=dict(INEFFICIENCY))
            del plan["chain"]
    return edit


def with_veto(logic: dict, veto: dict = COSMIC) -> dict:
    return {**logic, "veto": veto, **VETO_LOSSES}


def isolated(pt: float) -> dict:
    return both_hold(threshold("online_muon_pt", pt), cut_below("muon_isolation", 0.1))


def one_of(window: float | None) -> dict:
    return channels_of(window, 1)


def channels_of(window: float | None, k: int) -> dict:
    """k of eight channels, of which no terms are stated."""
    logic = counted(k, window=window or 1e-7)
    return logic if window else {k: v for k, v in logic.items() if k not in ("window_s", "accidentals", "channel_independence")}


def one_layer(window: float | None) -> dict:
    return with_veto(layers(1, window))


HALO = {"op": "external", "signal": "halo tagger", "cut_variables": ["halo_hit"]}


def two_ways(low: float, high: float, *more: dict, veto: dict | None = HALO) -> dict:
    """At `low` GeV with the crossing signal or at `high` without it, and a cut on a variable that nobody measures; more: further terms."""
    signal = {"op": "external", "signal": "beam crossing", "cut_variables": ["bunch"]}
    either_way = {"op": "or", "terms": [both_hold(threshold("online_muon_pt", low), signal), threshold("online_muon_pt", high)]}
    logic = both_hold(either_way, threshold("muon_hits", 5.0), *more)
    return with_veto(logic, veto) if veto else logic


def crossing(eta: float) -> dict:
    """The reference of a bootstrap with a cut on eta, and a signal that the path does not ask for."""
    return both_hold(threshold("online_muon_pt", 10.0), cut_below("muon_eta", eta), {"op": "external", "signal": "beam crossing", "cut_variables": ["bunch"]})


CENTRAL = both_hold(threshold("online_muon_pt", 28.0), cut_below("muon_eta", 2.4))
UNCUT = "warning td1_probed_not_cut"                         # muon_reference() probes the variables of all its cases


def copied_rates(factor: float, rejected: float = 0.0):
    """The stage of later_stage() writes this part of the events that reach it; rejected: Hz of events that no path took."""
    def edit(ext: dict) -> None:
        for column in rate_columns(ext):
            entry = column["stages"][-1]
            for block in (entry, *entry["pattern_table"]["patterns"]):
                for key in {"or_rate_hz", "or_rate_uncertainty_hz", "rate_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps"} & set(block):
                    block[key] *= factor
            if rejected:
                entry["pattern_table"]["patterns"].append({"paths": [], "rate_hz": rejected, "bandwidth_Bps": 1000.0 * rejected})
    return edit


def rounded_to(rounding):
    return lambda ext: ext["rate_estimate"].update(declared_rounding=rounding)


def dead_copy(ext: dict) -> None:
    """The stage of later_stage() is live for 90 % of the time."""
    named(ext["graph"]["stages"], "event_copy")["dead_time"] = {"model": "measured", "live_fraction_target": 0.85}
    for block in (ext["rate_estimate"], *ext["robustness"]):
        block["live_time"] += [{"stage": "event_copy", "condition_bin": b, "live_fraction": 0.9} for b in ("low", "high")]


def behind_dead_time(factor: float, fraction=0.9, own: float | None = None, path: bool = False, second: float | None = None, between: bool = False):
    """Behind the hardware stage, live for `fraction` of the time (None: not stated), a stage that takes everything and states `factor` times
    1000 and 2000 Hz. own: its own live fraction; path: it has an accept path; second: a second stage of 1200 and 2400 Hz with this
    live fraction feeds it, too; between: a stage without rates of its own stands between the two."""
    def edit(ext: dict) -> None:
        stated_dead_time("measured", fraction)(ext)
        stages, limit = ext["graph"]["stages"], {"headroom": 0.0, "rate_hz": 1.0e5, "bandwidth_Bps": 1.0e8}
        named(stages, "hardware")["dead_time"]["live_fraction_target"] = 0.4
        ext["objective"]["live_fraction"]["within_bin_term"] = 0.0005
        after = ["hardware"]
        if between:
            stages.append({"id": "link", "kind": "software", "after": ["hardware"], "dead_time": {"model": "none"}, "budget": "not-applicable"})
            after = ["link"]
        if second:
            stages.append({"id": "second", "kind": "hardware", "after": ["front_end"], "budget": limit,
                           "dead_time": {"model": "measured", "live_fraction_target": 0.4}})
            ext["paths"].append({"id": "second_random", "stage": "second", "class": "periodic-random", "role": "monitoring", "prescale": 1,
                                 "streams": ["monitor"], "logic": {"op": "external", "signal": "clock", "cut_variables": []}})
            after.append("second")
        stages.append({"id": "event_copy", "kind": "software", "after": after, "budget": limit, "dead_time": {"model": "none"} if own is None else {
            "model": "measured", "live_fraction_target": 0.4}})
        if path:
            ext["paths"].append({"id": "copy_all", "stage": "event_copy", "class": "event", "role": "monitoring", "prescale": 1, "seeds": [],
                                 "streams": ["monitor"], "logic": {"op": "accept"}})
        for column in rate_columns(ext):
            read = named_stage(column, "hardware")["or_rate_hz"]
            for name, part, taken in (("second", 1.2, "second_random"), ("event_copy", factor, "copy_all")):
                if name == "event_copy" or second:
                    rates = {"rate_hz": part * read, "bandwidth_Bps": 1000.0 * part * read}
                    entry = {"stage": name, "or_rate_hz": rates["rate_hz"], "or_rate_uncertainty_hz": 1.0, "bandwidth_uncertainty_Bps": 1.0,
                             "bandwidth_Bps": rates["bandwidth_Bps"]}
                    if name == "second" or path:
                        entry["pattern_table"] = {"prescale_state": "after-prescale", "patterns": [{"paths": [taken], **rates}]}
                    column["stages"].append(entry)
        for block in (ext["rate_estimate"], *ext["robustness"]):
            block["live_time"] += [{"stage": name, "condition_bin": b, "live_fraction": f} for name, f in (("event_copy", own), ("second", second))
                                   for b in ("low", "high") if f]
    return edit


def named_stage(column: dict, stage_id: str) -> dict:
    return next(s for s in column["stages"] if s["stage"] == stage_id)


def variation(must_hold: bool, *edits):
    """The variation of 10 % higher rates, with this must_hold, after these edits of it."""
    def edit(ext: dict) -> None:
        ext["robustness"][0]["must_hold"] = must_hold
        for change in edits:
            change(ext["robustness"][0])
    return edit


def no_live_time(block: dict) -> None:
    del block["live_time"]


def unknown_target(block: dict) -> None:
    block["targets"][0]["value"] = "unknown"


def passed_twice(rate: float, bandwidth: float, first_has_path: bool = True):
    """Behind the stage of behind_dead_time(), which copies the rates of the hardware stage, a stage without a path: these parts of them."""
    def edit(ext: dict) -> None:
        behind_dead_time(1.0, path=first_has_path)(ext)
        ext["graph"]["stages"].append({"id": "third", "kind": "software", "after": ["event_copy"], "dead_time": {"model": "none"},
                                       "budget": {"headroom": 0.0, "rate_hz": 1.0e5, "bandwidth_Bps": 1.0e8}})
        for column in rate_columns(ext):
            read = {k: v for k, v in named_stage(column, "event_copy").items() if k != "pattern_table"}
            column["stages"].append({**read, "stage": "third", "or_rate_hz": rate * read["or_rate_hz"], "bandwidth_Bps": bandwidth * read["bandwidth_Bps"]})
    return edit


def beside_unselected_data(factor: float):
    """A stage without paths reads the menu, 100 and 200 Hz, and a buffer with everything; it states `factor` times the rates of the menu."""
    def edit(ext: dict) -> None:
        stages, limit = ext["graph"]["stages"], {"headroom": 0.0, "rate_hz": 1.0e6, "bandwidth_Bps": 1.0e9}
        stages += [{"id": "raw_buffer", "kind": "buffer", "after": ["front_end"], "dead_time": {"model": "none"}, "budget": limit},
                   {"id": "builder", "kind": "software", "after": ["software", "raw_buffer"], "dead_time": {"model": "none"}, "budget": limit}]
        for column in rate_columns(ext):
            read = named_stage(column, "software")
            for name, rate, bandwidth in (("front_end", 1.0e5, 1.0e8), ("raw_buffer", 1.0e5, 1.0e8),
                                          ("builder", factor * read["or_rate_hz"], factor * read["bandwidth_Bps"])):
                column["stages"].append({"stage": name, "or_rate_hz": rate, "or_rate_uncertainty_hz": 1.0, "bandwidth_Bps": bandwidth,
                                         "bandwidth_uncertainty_Bps": 1.0})
    return edit


def events_of_another_path(share: float):
    """This part of the events of the stage of later_stage() has a second path and not the one that accepts everything."""
    def edit(ext: dict) -> None:
        ext["paths"].append({"id": "copy_muons", "stage": "event_copy", "class": "event", "role": "monitoring", "prescale": 1, "seeds": ["sw_muon"],
                             "streams": ["copies"], "logic": threshold("online_muon_pt", 30.0)})
        for column in rate_columns(ext):
            patterns = column["stages"][-1]["pattern_table"]["patterns"]
            for i, (paths, part) in enumerate(((["copy_all"], 1.0 - share), (["copy_muons"], share))):
                patterns[i:i + 1] = [{"paths": paths, "rate_hz": part * column["stages"][-1]["or_rate_hz"],
                                      "bandwidth_Bps": part * column["stages"][-1]["bandwidth_Bps"]}]
    return edit


def two_variations(first: str, second: str, informative: int, *edits):
    """Two variations with these ids, of which this one need not hold; the edits change the second one."""
    def edit(ext: dict) -> None:
        ext["robustness"] = [{**copy.deepcopy(ext["robustness"][0]), "id": name, "must_hold": i != informative}
                             for i, name in enumerate((first, second))]
        for change in edits:
            change(ext["robustness"][1])
    return edit


def bin_time(value):
    return lambda ext: ext["conditions"]["bins"][0].update(wall_clock_s=value)


def shadow_path(own_stage: bool):
    """A path that decides without acting: 300 Hz that no other path takes, in a stage of its own or in the software stage."""
    def edit(ext: dict) -> None:
        if own_stage:
            ext["graph"]["stages"].append({"id": "shadow", "kind": "software", "after": ["hardware"], "dead_time": {"model": "none"},
                                           "budget": "not-applicable"})
        ext["paths"].append({"id": "sw_shadow", "stage": "shadow" if own_stage else "software", "class": "event", "role": "monitoring", "prescale": 1,
                             "seeds": ["hw_muon"], "streams": [], "logic": threshold("online_muon_pt", 22.0)})
        for entry in [] if own_stage else [c["stages"][1] for c in rate_columns(ext) if "pattern_table" in c["stages"][1]]:
            entry["pattern_table"]["patterns"].append({"paths": ["sw_shadow"], "rate_hz": 300.0, "bandwidth_Bps": 0.0})
    return edit


def second_limit(value: float, minimum: float):
    return lambda ext: ext["robustness"][0]["targets"].append({"name": "second limit of the rate", "value": value, "minimum": minimum})


def halo_veto(path_id: str):
    return lambda ext: named(ext["paths"], path_id)["logic"].update(veto=HALO, **VETO_LOSSES)


def rejecting_gate(rate: float):
    """The first stage has a path that accepts every event, and a table with rejected ones."""
    def edit(ext: dict) -> None:
        beam_gate("monitoring")(ext)
        for column in rate_columns(ext):
            if "pattern_table" in column["stages"][0]:
                column["stages"][0]["pattern_table"]["patterns"].append({"paths": [], "rate_hz": rate, "bandwidth_Bps": 1000.0 * rate})
    return edit


def dead_time_average(limit: float, fraction=0.5):
    """The hardware stage writes 1000 and 2000 Hz of its live time, 10 % more in the variation, and is live for `fraction` of the time; the
    limit holds for the mean."""
    def edit(ext: dict) -> None:
        stated_dead_time("measured", fraction)(ext)
        stage = named(ext["graph"]["stages"], "hardware")
        stage["dead_time"]["live_fraction_target"] = 0.4
        stage["budget"].update(headroom=0.0, rate_hz=limit, averaged_over_columns=["rate_hz"])
        ext["objective"]["live_fraction"]["within_bin_term"] = 0.0005
    return edit


def raw_software(prescale: int):
    """The software table of the high column in raw bits; hw_muon, the only seed of the muon paths, has this prescale there."""
    def edit(ext: dict) -> None:
        ext["prescale_columns"][1]["prescales"].update(hw_muon=prescale, sw_muon_loose=1)
        hardware, software = ext["rate_estimate"]["columns"][1]["stages"]
        software["pattern_table"].update(prescale_state="raw", prescale_model="independent-random")
        if not prescale:                                      # the hardware stage writes the 200 Hz of the other two paths
            hardware.update(or_rate_hz=200.0, bandwidth_Bps=2.0e5, pattern_table={"prescale_state": "after-prescale", "patterns": [
                {"paths": ["hw_coincidence"], "rate_hz": 180.0, "bandwidth_Bps": 1.8e5}, {"paths": ["hw_random"], "rate_hz": 20.0, "bandwidth_Bps": 2.0e4}]})
            software["usage"]["input_rate_hz"] = 200.0
    return edit


def simulated_sample(of_variation: str, of_estimate: str = "zero-bias"):
    """sample_a is simulated, and the estimate says of_estimate."""
    def edit(ext: dict) -> None:
        ext["samples"][0]["origin"] = "simulation"
        ext["rate_estimate"]["source_class"] = of_estimate
        ext["robustness"][0]["columns"][0]["source_class"] = of_variation
    return edit


NOT_PASSED_ON, NOT_NESTED = "error td3_passed_rate_differs", "error td1_chain_not_nested"
THIRD_CORRECTIONS = {
    "rates F4 mean of a stage with dead time": {
        "right: live for half of the time": (dead_time_average(830.0), set()),
        "above the limit": (dead_time_average(820.0), {"error td4_budget_exceeded"}),
        "right: always live": (dead_time_average(1700.0, 1.0), set()),
        "above the limit, always live": (dead_time_average(1600.0, 1.0), {"error td4_budget_exceeded"}),
        "live fraction not stated": (dead_time_average(830.0, None), {"error td4_live_time_missing", "unresolved td4_input_unknown"}),
        "live fraction unknown": (dead_time_average(830.0, "unknown"), {
            "error unresolved_not_listed", "unresolved td4_input_unknown", "unresolved td11_input_unknown"})},
    "rates F7a raw bits without a seed": {
        "right: the seed is on": (raw_software(1), set()),
        "the seed is off": (raw_software(0), {"error td3_switched_off_path_fires"})},
    "rates F7b class of the estimate": {
        "right: a simulated estimate": (simulated_sample("simulation", "simulation"), {"error td10_not_provisional"}),
        "a simulated variation": (simulated_sample("simulation"), {"error td10_source_class_mismatch", "error td10_not_provisional"}),
        "no simulated class": (simulated_sample("zero-bias"), {"error td10_source_class_mismatch"})},
    "logic F1 same veto, same logic": {
        "right: looser below the seed too": (muon_reference(with_veto(isolated(28.0)), with_veto(isolated(10.0))), {UNCUT, NOT_BOUND}),
        "and": (muon_reference(with_veto(isolated(18.0)), with_veto(isolated(10.0))), {SAME_LOGIC, UNCUT, NOT_BOUND}),
        "and, bootstrap": (muon_reference(with_veto(isolated(18.0)), with_veto(isolated(10.0)), chain=True), {SAME_LOGIC, UNCUT, NOT_BOUND}),
        "a count of one in two windows": (layers_reference(one_layer(1e-7), one_layer(2.4e-7)), {
            SAME_LOGIC, "warning td1_cut_not_probed", NOT_BOUND}),
        "a count of one, one side without a window": (layers_reference(one_layer(1e-7), one_layer(None)), {
            SAME_LOGIC, "warning td7_window_not_stated", "warning td1_cut_not_probed", NOT_BOUND})},
    "logic F2 same veto, other operators": {
        "right: a further cut in the path": (muon_reference(with_veto(isolated(28.0)), with_veto(threshold("online_muon_pt", 10.0))), {UNCUT, NOT_BOUND}),
        "right: a further cut in the path, bootstrap": (
            muon_reference(with_veto(isolated(28.0)), with_veto(threshold("online_muon_pt", 10.0)), chain=True), {UNCUT, NOT_BOUND}),
        "right: a count of one in a window": (layers_reference(with_veto(layers(2)), one_layer(2e-7)), {"warning td1_cut_not_probed", NOT_BOUND}),
        "another veto": (muon_reference(with_veto(isolated(28.0)), with_veto(threshold("online_muon_pt", 10.0), {**COSMIC, "signal": "halo tagger"})), {
            UNDECIDED, UNCUT, NOT_BOUND}),
        "a veto of the reference alone": (muon_reference(isolated(28.0), with_veto(threshold("online_muon_pt", 10.0))), {UNDECIDED, UNCUT, NOT_BOUND})},
    "logic F3 further signal of the reference": {
        "misses events by a probed variable": (muon_reference(CENTRAL, crossing(2.1), chain=True), {NOT_NESTED, UNCUT, NOT_BOUND}),
        "misses them where the signal is absent and the veto is, too": (muon_reference(threshold("online_muon_pt", 28.0), two_ways(10.0, 35.0), chain=True), {
            "unresolved td1_chain_not_nested", UNCUT}),
        "the same without a veto": (muon_reference(threshold("online_muon_pt", 28.0), two_ways(10.0, 35.0, veto=None), chain=True), {
            NOT_NESTED, UNCUT}),
        "right: misses them by the other cut and the veto": (muon_reference(threshold("online_muon_pt", 28.0), two_ways(10.0, 20.0), chain=True), {
            "warning td1_chain_not_nested", UNCUT}),
        "right: misses them by the signal only": (muon_reference(CENTRAL, crossing(2.4), chain=True), {NOT_DECIDED_CHAIN, UNCUT, NOT_BOUND})},
    "logic F5 count of one without a window": {
        "right: two channels": (count_reference(counted(2), one_of(None), reference_class="event"), {"warning td7_window_not_stated"}),
        "one side states a window": (count_reference(one_of(1e-7), one_of(None), reference_class="event"), {
            SAME_LOGIC, "warning td7_window_not_stated"}),
        "the other side states it": (count_reference(one_of(None), one_of(1e-7)), {SAME_LOGIC, "error td7_statement_missing"}),
        "right: fewer channels without a window": (count_reference(counted(3), channels_of(None, 2), reference_class="event"), {
            "warning td7_window_not_stated"}),
        "fewer channels, only the reference has a window": (count_reference(channels_of(None, 3), counted(2)), {
            UNDECIDED, "error td7_statement_missing"})},
    "schema F1 stage that accepts everything": {
        "right: writes what it reads": (later_stage(streaming=True), set()),
        "right: smaller by the declared rounding": (steps(later_stage(streaming=True), copied_rates(0.995), rounded_to(0.01)), set()),
        "right: a prescale of two": (steps(later_stage(role="monitoring"), copy_prescale(2), copied_rates(0.5)), set()),
        "right: dead for a tenth of the time": (steps(later_stage(streaming=True), dead_copy), set()),
        "right: rejects less than the declared rounding": (
            steps(later_stage(streaming=True), copied_rates(1.0, rejected=0.5), rounded_to(0.01)), set()),
        "half of the events": (steps(later_stage(streaming=True), copied_rates(0.5)), {NOT_PASSED_ON}),
        "one in a hundred": (steps(later_stage(streaming=True), copied_rates(0.01)), {NOT_PASSED_ON}),
        "more than it reads": (steps(later_stage(streaming=True), copied_rates(1.5)), {NOT_PASSED_ON, "warning td4_output_above_input"}),
        "rejected events": (steps(later_stage(streaming=True), copied_rates(1.0, rejected=50.0)), {NOT_PASSED_ON}),
        "rejected events of a first stage": (rejecting_gate(50.0), {NOT_PASSED_ON, STREAMS}),
        "right: none rejected in a first stage": (rejecting_gate(0.0), {STREAMS}),
        "unknown rounding": (steps(later_stage(streaming=True), copied_rates(0.995), rounded_to("unknown")), {
            "unresolved td3_input_unknown", "error unresolved_not_listed"}),
        "unknown prescale": (steps(later_stage(role="monitoring"), copy_prescale("unknown"), copied_rates(0.5)), {
            "unresolved td3_input_unknown", "error unresolved_not_listed"})},
    "rate behind a stage with dead time": {
        "right: per live time of the stage before": (behind_dead_time(1.0), set()),
        "right: per live time of the stage itself": (behind_dead_time(0.9), set()),
        "just below": (behind_dead_time(0.898), {NOT_PASSED_ON}),
        "just above": (behind_dead_time(1.002), {NOT_PASSED_ON}),
        "right: with a path": (behind_dead_time(0.9, path=True), set()),
        "just below, with a path": (behind_dead_time(0.898, path=True), {NOT_PASSED_ON}),
        "right: live less than the stage before": (behind_dead_time(0.9, own=0.5), set()),
        "its own dead time in the rate": (behind_dead_time(0.45, own=0.5), {NOT_PASSED_ON}),
        "more than the stage before gives while it is live": (behind_dead_time(1.8, own=0.5), {
            NOT_PASSED_ON, "warning td4_output_above_input"}),
        "right: the stage before is always live": (behind_dead_time(1.0, fraction=1.0), set()),
        "the stage before is always live": (behind_dead_time(0.9, fraction=1.0), {NOT_PASSED_ON}),
        "right: a stage without rates between": (behind_dead_time(0.9, between=True), set()),
        "just below, a stage without rates between": (behind_dead_time(0.898, between=True), {NOT_PASSED_ON}),
        "right: two stages before": (behind_dead_time(0.96, second=0.8), set()),
        "just below, two stages before": (behind_dead_time(0.958, second=0.8), {NOT_PASSED_ON}),
        "live fraction not stated": (behind_dead_time(0.9, fraction=None), {"error td4_live_time_missing", "unresolved td3_input_unknown"}),
        "above, live fraction not stated": (behind_dead_time(1.002, fraction=None), {"error td4_live_time_missing", NOT_PASSED_ON})},
    "unknown time of a bin": {
        "right: its live fraction is known": (steps(behind_dead_time(0.9), bin_time("unknown")), {"error unresolved_not_listed"}),
        "the rate is wrong": (steps(behind_dead_time(0.898), bin_time("unknown")), {"error unresolved_not_listed", NOT_PASSED_ON})},
    "stages that pass on what feeds them": {
        "right: the second one contains the dead time in its rate": (passed_twice(0.9, 1.0), set()),
        "the rate just below": (passed_twice(0.898, 1.0), {NOT_PASSED_ON}),
        "right: both without a path": (passed_twice(0.9, 0.9, first_has_path=False), set()),
        "the bandwidth behind a path": (passed_twice(0.9, 0.9), {NOT_PASSED_ON}),       # a known limit
        "right: beside unselected data": (beside_unselected_data(1.0), set()),
        "below the menu that it reads": (beside_unselected_data(0.9), {NOT_PASSED_ON})},
    "events of another path": {
        "a fifth": (steps(later_stage(streaming=True), events_of_another_path(0.2)), {NOT_PASSED_ON}),
        "right: none": (steps(later_stage(streaming=True), events_of_another_path(0.0)), set())},
    "forms that schema-decisions.md advises": {
        "right: a path that only decides, in a stage of its own": (shadow_path(True), {"warning td0_no_output_stream"}),
        "a path that only decides, in the acting stage": (shadow_path(False), {
            "warning td0_no_output_stream", "error td3_or_rate_mismatch", "error td4_budget_exceeded"}),
        "right: 90 Hz with a second limit of 100 Hz, as a margin": (second_limit(10.0, 0.0), set()),
        "the use as the value and the limit as the minimum": (second_limit(90.0, 100.0), {"error td4_target_not_met"}),
        "right: a veto on a path with seeds": (halo_veto("sw_jet"), set()),
        "a veto on the threshold of a first stage": (halo_veto("hw_muon"), {"error td0_veto_not_allowed"})},
    "ids of variations": {
        "one starts like the other, with a dot": (two_variations("rate", "rate.up", 0, unknown_target), {
            "error unresolved_not_listed", "unresolved td4_input_unknown"}),
        "one starts like the other": (two_variations("rate", "rate_up", 0, unknown_target), {
            "error unresolved_not_listed", "unresolved td4_input_unknown"}),
        "right: the longer one need not hold": (two_variations("rate", "rate.up", 1, unknown_target), {
            "error unresolved_not_listed", "warning td4_input_unknown"})},
    "variation that need not hold": {
        "right: mean above the limit": (steps(dead_time_average(1600.0, 1.0), variation(False)), {"warning td4_budget_exceeded"}),
        "mean above the limit, it must hold": (steps(dead_time_average(1600.0, 1.0), variation(True)), {"error td4_budget_exceeded"}),
        "right: mean above the limit, no live fraction": (steps(dead_time_average(1600.0, 1.0), variation(False, no_live_time)), {
            "warning td4_variation_not_complete", "warning td4_input_unknown"}),
        "it must hold": (steps(dead_time_average(1600.0, 1.0), variation(True, no_live_time)), {
            "warning td4_variation_not_complete", "unresolved td4_input_unknown"}),
        "right: unknown target": (variation(False, unknown_target), {"error unresolved_not_listed", "warning td4_input_unknown"}),
        "unknown target, it must hold": (variation(True, unknown_target), {"error unresolved_not_listed", "unresolved td4_input_unknown"})},
    "schema N3 hits joined into events": {
        "a stage without a path": (budgeted_buffer("no table", rate=0.1), {NOT_PASSED_ON, INPUT}),
        "right: its path says how they are joined": (
            steps(later_stage(role="monitoring", logic=counted(10, op="window-multiplicity")), copied_rates(0.1)), set())},
}


def project(**edits) -> set:
    """What the project check finds in the passing project after these edits of build_project(), as 'severity code'."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "project"
        trigger_design_fixtures.build_project(root, **edits)
        got = check_project(root, root / "artifacts")
        return {f"{f['severity']} {f['code'].removeprefix('trigger_design.')}" for d in got["designs"] for f in d["findings"]}


def without_jet(leave_off: bool = False):
    """The rate-table file and the design without the pattern of sw_jet, 2 and 4 Hz. leave_off: the path has the prescale 0."""
    def table(document: dict) -> None:
        for entry, factor in zip(document["entries"], (1.0, 2.0)):
            entry["table"]["patterns"] = [p for p in entry["table"]["patterns"] if p["paths"] != ["sw_jet"]]
            entry.update(or_rate_hz=98.0 * factor, bandwidth_Bps=1.08e5 * factor)
            if leave_off:
                entry["prescales"]["sw_jet"] = 0

    def design(_doc: dict, ext: dict) -> None:
        for column, factor in zip(ext["rate_estimate"]["columns"], (1.0, 2.0)):
            column["stages"][1].update(or_rate_hz=98.0 * factor, bandwidth_Bps=1.08e5 * factor)
        if leave_off:
            named(ext["paths"], "sw_jet").update(prescale=0, role="monitoring")
            named(ext["efficiency_plan"], "muon_orthogonal").update(reference_path="hw_random", method="unbiased-stream")
    return {"table": table, "design": design}


def tight_path_off() -> dict:
    """sw_muon_tight has the prescale 0 in design and file, and 20 Hz after prescales in the file."""
    return {"table": lambda document: [e["prescales"].update(sw_muon_tight=0) for e in document["entries"]],
            "design": lambda _doc, ext: named(ext["paths"], "sw_muon_tight").update(prescale=0)}


def rounded_total(declared: float, limit: float) -> dict:
    """The table of the high column gives 200 Hz; 20 % headroom, and 1 % rounding of the declared total."""
    def design(_doc: dict, ext: dict) -> None:
        ext["rate_estimate"].update(declared_rounding=0.01)
        ext["rate_estimate"]["columns"][1]["stages"][1]["or_rate_hz"] = declared
        named(ext["graph"]["stages"], "software")["budget"]["rate_hz"] = limit
        ext["robustness"][0]["must_hold"] = False                 # 10 % more is above the limit
    return {"design": design}


def reads(low, high) -> dict:
    """What sample_b read of cos_theta; the specification blinds 0.5 to 1.0."""
    return {"design": lambda _doc, ext: ext["samples"][1]["observables_read"][0].update(low=low, high=high)}


def masked(low: float, high: float) -> dict:
    return {"spec": lambda spec: spec["extension"]["blinding"]["mask"].update(intervals=[{"variable": "cos_theta", "low": low, "high": high}])}


PROJECT_CORRECTIONS = {
    "rates F1 menu of a rate-table file": {
        "right: the same menu": ({}, set()),
        "right: the path left out is off": (without_jet(leave_off=True), {"td3_table_paths_missing", "td3_switched_off_path_fires"}),
        "a path is missing": (without_jet(), {"error td3_table_paths_missing"}),
        "a path that is off fires": (tight_path_off(), {"error td3_switched_off_path_fires"})},
    "rates F2 budget of the opened table": {
        "right: the table is within it": (rounded_total(201.0, 250.0), {"error td4_budget_exceeded"}),
        "the declared total alone is within it": (rounded_total(198.4, 248.0), {"error td4_budget_exceeded"})},
    "rates F3 interval in the wrong order": {
        "right: below the mask": (reads(-1.0, 0.5), {"error td13_interval_reversed", "error td13_blinded_data_read", "unresolved td13_input_unknown"}),
        "blinded read": (reads(0.6, 1.0), {"error td13_blinded_data_read"}),
        "blinded read, reversed": (reads(1.0, 0.6), {"error td13_interval_reversed", "unresolved td13_input_unknown"}),
        "mask, reversed": (masked(1.0, 0.5), {"unresolved td13_input_unknown"})},
    "rates F6 unknown limit": {
        "right: the known limit is below the mask": (reads("unknown", 0.4), {"error td13_blinded_data_read", "unresolved td13_input_unknown"}),
        "the unknown limit decides": (reads(-1.0, "unknown"), {"unresolved td13_input_unknown"}),
        "the known limit is in the mask": (reads(0.6, "unknown"), {"error td13_blinded_data_read"})},
}


# (point, case) -> the finding, what its message says, and what it does not say
SECOND_MESSAGES = (
    ("C counts with terms", "k of one count, window of the other", "td1_implication_not_decided", (
        "at least 3 of 4 channels (layer_1_charge >= 1.0", "within 1e-07 s", "at least 2 of 4 channels"), ("{", '"op"')),
    ("G windows of a majority in a veto", "three for four channels", "td7_windows_not_by_channel", ("n = 4 channels of the majority",), ()),
    ("H detector parts", "a further part, one threshold for all channels", "td1_implication_not_decided", (
        "the stated subsystems differ", "['top', 'veto']", "['top']"), ()),
)


class AcceptedDesigns(unittest.TestCase):
    def test_the_second_corrections(self):
        for finding, cases in SECOND_CORRECTIONS.items():
            self.assertTrue(any(name.startswith("right") for name in cases) and any(not name.startswith("right") for name in cases), finding)
            for name, (design, expected) in cases.items():
                with self.subTest(finding=finding, case=name):
                    self.assertEqual(findings(design), expected)

    def test_the_third_corrections(self):
        for finding, cases in THIRD_CORRECTIONS.items():
            self.assertTrue(any(name.startswith("right") for name in cases) and any(not name.startswith("right") for name in cases), finding)
            for name, (design, expected) in cases.items():
                with self.subTest(finding=finding, case=name):
                    self.assertEqual(findings(design), expected)

    def test_the_corrections_of_the_project_check(self):
        """A right case names the findings that must not come, a wrong one those that must."""
        for finding, cases in PROJECT_CORRECTIONS.items():
            for name, (edits, codes) in cases.items():
                with self.subTest(finding=finding, case=name):
                    got = project(**edits)
                    if name.startswith("right"):
                        self.assertEqual({f for f in got if any(c in f for c in codes)} if codes else got, set())
                    else:
                        self.assertLessEqual(codes, got)
                        self.assertFalse({"error td13_blinded_data_read"} & (got - codes))

    def test_the_live_share_of_a_column_is_weighted_with_the_time(self):
        """Three quarters of the column at 0.5 and one quarter at 0.9: 0.6, not the mean 0.7 and not one of the two."""
        ext = trigger_design()["extension"]
        dead_time_average(830.0)(ext)
        low = ext["conditions"]["bins"][0]
        ext["conditions"]["bins"][:1] = [{**low, "id": name, "wall_clock_s": time, "intervals": {"instantaneous_intensity": {"low": start, "high": end}}}
                                         for name, time, start, end in (("first", 3.0e6, 0.0, 5.0), ("second", 1.0e6, 5.0, 10.0))]
        block = {"live_time": [{"stage": "hardware", "condition_bin": name, "live_fraction": f} for name, f in (("first", 0.5), ("second", 0.9))]}
        rules = DesignRules({**trigger_design(), "extension": ext}, Report())
        self.assertAlmostEqual(rules.live_share(rules.stages["hardware"], block, "low_intensity"), 0.6)
        self.assertIsNone(rules.live_share(rules.stages["hardware"], {"live_time": block["live_time"][:1]}, "low_intensity"))
        ext["conditions"]["bins"][1]["wall_clock_s"] = "unknown"  # not the time 0, which would leave the first bin alone
        self.assertIsNone(rules.live_share(rules.stages["hardware"], block, "low_intensity"))
        self.assertEqual(rules.live_range(rules.stages["hardware"], block, "low_intensity"), (0.5, 0.9))

    def test_the_table_of_a_path_that_is_off_or_open(self):
        """An unknown state of the table, or in raw bits an unknown prescale of the path itself, leaves open whether its rate counts."""
        def table_state(ext: dict) -> None:
            raw_software(0)(ext)
            ext["rate_estimate"]["columns"][1]["stages"][1]["pattern_table"]["prescale_state"] = "unknown"

        def own_prescale(ext: dict) -> None:
            raw_software(0)(ext)
            ext["prescale_columns"][1]["prescales"].update(sw_muon="unknown", sw_muon_tight=0, sw_muon_loose=0)
        for edit in (table_state, own_prescale):
            with self.subTest(edit=edit.__name__):
                self.assertNotIn("error td3_switched_off_path_fires", findings(edit))
        self.assertIn("error td3_switched_off_path_fires", findings(raw_software(0)))

    def test_the_live_range_of_a_column(self):
        """Without the times of its bins the live share is between those of the bins; without a live fraction it can be anything."""
        ext = trigger_design()["extension"]
        dead_time_average(830.0)(ext)
        low = ext["conditions"]["bins"][0]
        ext["conditions"]["bins"][:1] = [{**{k: v for k, v in low.items() if k != "wall_clock_s"}, "id": name,
                                          "intervals": {"instantaneous_intensity": {"low": start, "high": start + 5.0}}} for name, start in (
                                              ("first", 0.0), ("second", 5.0))]
        rows = [{"stage": "hardware", "condition_bin": name, "live_fraction": f} for name, f in (("first", 0.5), ("second", 0.9))]
        rules = DesignRules({**trigger_design(), "extension": ext}, Report())
        for given, expected in ((rows, (0.5, 0.9)), (rows[:1], (0.0, 1.0))):
            with self.subTest(rows=len(given)):
                self.assertEqual(rules.live_range(rules.stages["hardware"], {"live_time": given}, "low_intensity"), expected)

    def test_a_listed_unknown_of_a_variation(self):
        """Listed in unresolved_inputs it is open where the variation must hold, and a warning where it need not."""
        for must_hold, severity in ((True, "unresolved"), (False, "warning")):
            doc = trigger_design()
            variation(must_hold, unknown_target)(doc["extension"])
            doc["unresolved_inputs"] = ["robustness[0].targets[0].value"]
            with self.subTest(must_hold=must_hold):
                got = {(f.severity, f.code.removeprefix("trigger_design.")) for f in validate_artifact(doc).findings if f.code != PROJECT_CHECK}
                self.assertEqual(got, {(severity, "input_unresolved"), (severity, "td4_input_unknown")})

    def test_raw_bits_of_a_path_that_is_off_itself(self):
        """With a prescale of its own of 0 the path adds nothing to the total, so its raw bits do no harm."""
        def edit(ext: dict) -> None:
            raw_software(0)(ext)
            ext["prescale_columns"][1]["prescales"].update(sw_muon=0, sw_muon_tight=0, sw_muon_loose=0)
        self.assertNotIn("error td3_switched_off_path_fires", findings(edit))

    def test_the_overlap_of_two_intervals(self):
        """Against every value that an unknown limit can have: True or False when all agree."""
        values = (0.0, 1.0, 2.0, 3.0, 4.0, 5.0)

        def possible(item: dict) -> list:
            return [(low, high) for low in (values if item["low"] == "unknown" else (item["low"],))
                    for high in (values if item["high"] == "unknown" else (item["high"],)) if low < high]
        limits = [{"low": low, "high": high} for low in (1.0, 2.0, 3.0, "unknown") for high in (2.0, 3.0, 4.0, "unknown")
                  if "unknown" in (low, high) or low < high]
        for blinded in limits:
            for read in limits:
                answers = {min(b[1], r[1]) > max(b[0], r[0]) for b in possible(blinded) for r in possible(read)}
                with self.subTest(blinded=blinded, read=read):
                    got = intervals_overlap(blinded, read)
                    if len(answers) == 2:
                        self.assertIsNone(got)
                    else:                                     # two limits that are both unknown may be left open
                        self.assertIn(got, answers if "unknown" not in (*blinded.values(), *read.values()) else {None, *answers})

    def test_the_messages_of_the_second_corrections(self):
        rows = [(SECOND_CORRECTIONS[point][case][0], *row) for point, case, *row in SECOND_MESSAGES]
        rows.append((CORRECTIONS["6 seeds of the measured path"]["calorimeter seed, calorimeter reference"][0], "td1_subsystem_shared", (
            "'hw_tower' uses ['calorimeter']", "'sw_jet' uses ['calorimeter']"), ("'sw_muon' uses",)))
        rows.append((CORRECTIONS["13 simulation in a synthetic design"]["nothing says which sample was simulated"][0], "td1_bias_check_not_on_data", (
            "provided that sizing.samples names the simulated sample",), ()))
        for design, code, said, unsaid in rows:
            found = [f.message for f in validate_artifact(trigger_design(lambda _d, ext: design(ext))).findings if f.code == f"trigger_design.{code}"]
            with self.subTest(code=code):
                self.assertTrue(found)
                for message in found:
                    self.assertEqual([w for w in said if w not in message] + [w for w in unsaid if w in message], [], message)

    def test_a_synthetic_sample_stands_for_data_in_a_synthetic_design_only(self):
        design = synthetic_simulation(("sample_b",), ["sample_a"])
        for status, refused in (("synthetic", False), (None, True)):
            document = trigger_design(lambda _d, ext: design(ext))
            if status is None:
                document["status"] = [s for s in document["status"] if s != "synthetic"]
            codes = {f.code for f in validate_artifact(document).findings}
            with self.subTest(status=document["status"]):
                self.assertEqual("trigger_design.td1_bias_check_not_on_data" in codes, refused)

    def test_a_reference_is_looser_only_if_a_condition_makes_a_difference(self):
        """Counts in windows of two lengths, combined: the reference is the same logic, or has further events, or neither is known."""
        def count(k: int, window: float) -> dict:
            return {"op": "k-of-n", "k": k, "n": 6, "window_s": window, "cut_variables": ["hit_time"]}
        first, longer = count(3, 1.0), count(4, 2.0)
        for reference, expected in (({"op": "or", "terms": [first, {"op": "and", "terms": [first, longer]}]}, False),
                                    ({"op": "or", "terms": [first, longer]}, True), (count(2, 1.0), True), (count(3, 2.0), True),
                                    ({"op": "or", "terms": [{"op": "and", "terms": [count(2, 1.0), first]}, count(1, 2.0)]}, True),
                                    ({"op": "or", "terms": [{"op": "and", "terms": [count(2, 1.0), first]}, count(2, 2.0)]}, None)):
            tight, loose = (node_region(with_origin(node, {"class": "event"}), "path") for node in (first, reference))
            pair = RegionPair(tight, loose)
            with self.subTest(reference=reference):
                self.assertIs(pair.nested(), True)
                self.assertIs(pair.looser(), expected)

    def test_the_same_veto_changes_no_answer(self):
        """On every operator, with and without a window, behind a seed or not: path and reference compare as without the veto."""
        terms = {"thresholds": lambda value: [threshold(v, value) for v in "abc"], "counts": lambda value: [threshold(v, value) for v in LAYERS]}
        nodes = {"threshold": lambda value: threshold("a", value), "and": lambda value: {"op": "and", "terms": terms["thresholds"](value)},
                 "or": lambda value: {"op": "or", "terms": terms["thresholds"](value)},
                 "coincidence-veto": lambda value: {"op": "coincidence-veto", "window_s": 1e-7, "terms": terms["thresholds"](value)}}
        for k in (1, 3):
            nodes |= {f"{k} of 4": lambda value, k=k: layers(k, None, value), f"{k} of 4 in a window": lambda value, k=k: layers(k, 1e-7, value),
                      f"{k} of 8 channels": lambda value, k=k: counted(int(k + value) - 1),
                      f"{k} hits": lambda value, k=k: counted(int(k + value) - 1, op="window-multiplicity")}
        seed, compared = threshold("a", 2.5), 0
        for (of_path, first), (of_reference, second) in itertools.product(nodes.items(), repeat=2):
            for low, high, seeded in itertools.product((1.0, 2.0), (1.0, 2.0, 3.0), (False, True)):
                answers = []
                for veto in ({}, {"veto": COSMIC}):
                    regions = [node_region(with_origin({**node, **veto}, {"class": "event"}), "path") for node in (first(high), second(low))]
                    if seeded:
                        regions = [all_hold([node_region(seed, "seed"), region]) for region in regions]
                    pair = RegionPair(*regions)
                    answers.append((pair.nested(), pair.looser() if pair.nested() else None))
                with self.subTest(path=of_path, reference=of_reference, low=low, high=high, seeded=seeded):
                    self.assertEqual(*answers)
                compared += answers[0][0] is not None
        self.assertGreater(compared, 500)

    def test_which_variable_loses_events_beside_a_further_signal(self):
        """The reference asks for z below 2, and for y above 1 where the signal is absent: it loses events by both. A signal of the path that opens
        a branch without a cut on y leaves open whether events are lost there."""
        signal, small_z = {"op": "external", "signal": "tagger", "cut_variables": ["tag"]}, cut_below("z", 2.0)
        plain_cut, high = threshold("x", 1.0), both_hold(threshold("x", 2.0), threshold("y", 2.0))
        for of_path, of_reference, variable, expected in (
                (plain_cut, both_hold({"op": "or", "terms": [threshold("y", 1.0), signal]}, small_z), "y", True),
                (plain_cut, both_hold({"op": "or", "terms": [threshold("y", 1.0), signal]}, small_z), "z", True),
                (plain_cut, both_hold({"op": "or", "terms": [threshold("y", 1.0), signal]}, small_z), "x", False),
                ({"op": "or", "terms": [high, signal]}, both_hold(threshold("y", 2.0), small_z), "y", None),
                (high, both_hold(threshold("y", 2.0), small_z), "y", False)):
            pair = RegionPair(node_region(of_path, "path"), node_region(of_reference, "reference"))
            with self.subTest(reference=of_reference, variable=variable):
                self.assertIs(pair.nested(), False)
                self.assertIs(pair.missed_in({variable}), expected)

    def test_counts_of_other_channels_are_not_the_same_count(self):
        """Four of eight barrel planes imply two of the same planes, but not two of the eight planes of the end cap."""
        four, two = ({"op": "k-of-n", "k": k, "n": 8, "window_s": 1e-7, "cut_variables": ["barrel_planes"]} for k in (4, 2))
        for reference, nested in ((two, True), ({**two, "cut_variables": ["endcap_planes"]}, None)):
            with self.subTest(channels=reference["cut_variables"]):
                self.assertIs(RegionPair(node_region(four, "path"), node_region(reference, "reference")).nested(), nested)

    def test_an_open_input_after_a_variation_that_need_not_hold(self):
        """Only what is open in the variation is a warning, not what the rules look at afterwards."""
        def edit(ext: dict) -> None:
            ext["robustness"][0]["must_hold"] = False
            del named(ext["graph"]["stages"], "software")["budget"]
            ext["objective"]["figure_of_merit"] = "unknown"
        got = findings(edit)
        self.assertIn("unresolved td4_budget_not_stated", got)
        self.assertEqual({f for f in got if "td11" in f and f.startswith("warning")}, set())
        rules = DesignRules(trigger_design(lambda _doc, ext: edit(ext)), Report())
        self.assertEqual([rules.informative for _ in rules.rate_blocks()], [False, True])
        self.assertIs(rules.informative, False)

    def test_conditions_that_depend_on_each_other(self):
        """What a veto rejects and what a coincidence implies is found where the stated logic proves it. "a limit": a verdict that rule-inputs.md
        states, not the truth."""
        def together(*names: str) -> dict:
            terms = [{"op": "external", "signal": name, "cut_variables": [f"{name}_hit"]} for name in names]
            return {"op": "k-of-n", "k": len(names), "n": len(names), "window_s": 1e-7, "terms": terms, "accidentals": accidentals(window_s=1e-7),
                    "channel_independence": independence()}

        def counters(least: int) -> dict:
            return counted(least, variables=("cosmic_hit",))

        def any_time(least: int) -> dict:
            """A veto on the counters of the whole event."""
            return {k: v for k, v in counters(least).items() if k != "window_s"}
        high, low = threshold("online_muon_pt", 28.0), threshold("online_muon_pt", 10.0)
        three, two = together("upper", "middle", "lower"), together("upper", "lower")
        looser, never = "error td1_reference_not_looser", "error td0_path_never_fires"
        cases = {  # name -> path, reference, the findings about the reference in a bootstrap, and with an implied reference
            "the path accepts nothing": (
                with_veto(both_hold(high, counters(2)), any_time(1)), both_hold(low, counters(2)), {never, looser}, {never}),
            "a limit: the veto has a window, so it may ask for an earlier hit": (
                with_veto(both_hold(high, counters(2)), counters(1)), both_hold(low, counters(2)), set(), set()),
            "the same with a signal": (
                with_veto(both_hold(high, HALO), HALO), both_hold(low, HALO), {never, looser}, {never}),
            "right: the veto asks for more counters than the path": (
                with_veto(both_hold(high, counters(2)), any_time(5)), both_hold(low, counters(2)), set(), set()),
            "the reference never fires with the path: undecided when it is implied": (
                both_hold(high, counters(2)), with_veto(low, any_time(1)), {looser, "unresolved td1_chain_not_decided"},
                {"unresolved td1_implication_not_decided"}),
            "right: without the veto": (both_hold(high, counters(2)), low, set(), set()),
            "only an alternative that never fires with the path is looser: undecided, no turn-on in the energy": (
                both_hold(high, counters(2)), {"op": "or", "terms": [high, both_hold(low, with_veto(two, any_time(1)))]},
                {"unresolved td1_chain_not_decided"}, set()),
            "the same where the seed has the counters, too": (
                both_hold(high, counters(2)), {"op": "or", "terms": [both_hold(high, counters(2)), both_hold(low, counters(2), with_veto(two, any_time(1)))]},
                {looser}, {looser}),
            "right: the looser alternative has no veto": (
                both_hold(high, counters(2)), {"op": "or", "terms": [high, both_hold(low, two)]}, set(), set()),
            "the seed implies the condition of the path": (both_hold(high, two, three), both_hold(high, three), {looser}, {looser}),
            "right: the same with a lower energy": (both_hold(high, two, three), both_hold(low, three), set(), set()),
            "without the condition": (
                both_hold(high, three), both_hold(high, three), {looser}, {looser})}
        names = ("td0_path_never", "td1_reference_not", "td1_chain_not", "td1_implication_not", "td1_input_unknown")
        for name, (path, reference, *expected) in cases.items():
            for chain, wanted in zip((True, False), expected, strict=True):
                with self.subTest(name=name, chain=chain):
                    self.assertEqual({f for f in findings(muon_reference(path, reference, chain=chain)) if any(n in f for n in names)}, wanted)

    def test_right_designs_that_a_review_found_rejected(self):
        """A veto with a window of its own may ask for an earlier hit, and terms with one variable name may be about several objects or scores."""
        def pulse(name: str, value: float = 1.0, comparison: str = ">=") -> dict:
            return dict(threshold(name, value), comparison=comparison)

        def together(least: int, window, *terms: dict) -> dict:
            node = {"op": "k-of-n", "k": least, "n": len(terms), "terms": list(terms), "channel_independence": independence()}
            return node if window is None else {**node, "window_s": window, "accidentals": accidentals(window_s=window)}

        def one(window: float, name: str) -> dict:
            node = counted(1, 1, window, (f"{name}_hit",))
            return {**node, "terms": [pulse(name)]}
        high, low = threshold("online_muon_pt", 28.0), threshold("online_muon_pt", 10.0)
        a, b, c, d, layer = (pulse(name) for name in ("a_t", "b_t", "c_t", "d_t", "layer_charge"))
        near, burst = counted(2, 8, 1e-6, ("tank",)), counted(5, 8, 2e-7, ("tank",))
        prompt_delayed = together(2, 1e-5, pulse("pulse_energy", 20.0), pulse("pulse_energy", 10.0, "<="))
        hits = counted(5, window=1e-5, variables=None, op="window-multiplicity")
        slow = {**together(2, None, pulse("temperature", 300.0, "<="), pulse("pressure", 2.0, "<=")), "cut_variables": ["temperature", "pressure"]}
        cases = {
            "an earlier hit before a slow coincidence": both_hold(high, together(
                2, 1e-3, a, with_veto({"op": "coincidence-veto", "terms": [b]}, one(2e-6, "a_t")))),
            "single hits in a shorter window": with_veto(both_hold(high, near), counted(1, 8, 1e-7, ("tank",))),
            "a burst after another one": with_veto(both_hold(high, burst), counted(5, 8, 1e-5, ("tank",))),
            "a slow coincidence of other counters": with_veto(both_hold(high, together(2, 1e-7, a, b), together(2, 5e-6, c, d)), one(1e-6, "a_t")),
            "a limit on a temperature is no window": with_veto(both_hold(high, together(2, 1e-7, a, b), slow), one(1e-6, "a_t")),
            "exactly two layers": with_veto(both_hold(high, together(2, None, layer, layer, layer)), together(3, None, layer, layer, layer)),
            "two muons and no third one": with_veto(together(2, None, high, threshold("online_muon_pt", 24.0)), together(
                3, None, high, threshold("online_muon_pt", 24.0), threshold("online_muon_pt", 21.0))),
            "a prompt and a delayed pulse": both_hold(high, prompt_delayed),
            "the same as an and with a window": both_hold(high, {**{k: v for k, v in prompt_delayed.items() if k not in ("k", "n")}, "op": "and"}),
            "a forward and a backward muon": both_hold(high, together(2, None, pulse("eta", 1.0), pulse("eta", -1.0, "<="))),
            "a burst after the same burst": with_veto(both_hold(high, hits), hits),
            "a signal in a window after the same one": with_veto(both_hold(high, dict(HALO, window_s=1e-3)), dict(HALO, window_s=1e-3)),
            "a prompt and a delayed pulse, each with a counter": both_hold(high, together(2, 1e-7, pulse("pulse_energy", 20.0), a), together(
                2, 1e-7, pulse("pulse_energy", 10.0, "<="), b)),
            "a prompt pulse with two cuts": both_hold(high, together(
                2, 1e-5, both_hold(pulse("pulse_energy", 20.0), pulse("pulse_energy", 5.0)), pulse("pulse_energy", 10.0, "<="))),
            "two pulses and none between them": with_veto(both_hold(high, together(2, 1e-7, pulse("pulse_energy", 5.0), a), together(
                2, 1e-7, pulse("pulse_energy", 1.0, "<="), b)), both_hold(pulse("pulse_energy", 1.2), pulse("pulse_energy", 1.6, "<="))),
            "a hard central and a soft forward jet": with_veto(
                both_hold(high, threshold("online_jet_et", 50.0), pulse("jet_abs_eta", 3.0)), both_hold(threshold("online_jet_et", 40.0), pulse("jet_abs_eta", 3.0))),
            "one muon and no second one": with_veto(high, together(2, None, high, threshold("online_muon_pt", 5.0)))}
        wrong = ("path_never_fires", "reference_not_looser", "chain_not_nested", "reference_not_implied")
        for name, path in cases.items():
            for chain in (True, False):
                with self.subTest(name=name, chain=chain):
                    found = findings(muon_reference(path, low, chain=chain))
                    self.assertFalse({f for f in found if f.endswith(wrong)}, found)

        def two_models(ext: dict) -> None:
            seed, path = (named(ext["paths"], k) for k in ("hw_muon", "sw_muon_tight"))
            seed["logic"], path["logic"] = (both_hold(energy, pulse("nn_score", value, sign)) for energy, value, sign in (
                (threshold("online_muon_pt", 20.0), 0.3, "<="), (high, 0.7, ">=")))
            seed["score"], path["score"] = {"model": "model_a"}, {"model": "model_b"}
            named(ext["paths"], "sw_muon_loose")["seeds"] = ["hw_random"]
        self.assertFalse({f for f in findings(two_models) if f.endswith(("path_never_fires", "reference_not_looser"))})

        def pulses(prompt: float, delayed: float, *more: dict) -> dict:
            return together(2, 1e-5, *more, pulse("pulse_energy", prompt), pulse("pulse_energy", delayed, "<="))
        looser = {"the pair with looser cuts": (pulses(20.0, 10.0), pulses(8.0, 12.0)), "one of the two": (pulses(20.0, 10.0), pulse("pulse_energy", 5.0)),
                  "two of three with looser cuts": (pulses(20.0, 10.0, a), pulses(8.0, 12.0, a))}
        for (name, (strict, loose)), chain, in_seed in itertools.product(looser.items(), (True, False), (True, False)):
            def pair(ext: dict, strict=strict, loose=loose, chain=chain, in_seed=in_seed) -> None:
                muon_reference(high if in_seed else both_hold(high, strict), both_hold(low, loose), chain=chain)(ext)
                if in_seed:
                    named(ext["paths"], "hw_muon")["logic"] = both_hold(threshold("online_muon_pt", 20.0), strict)
            with self.subTest(name=name, chain=chain, in_seed=in_seed):
                self.assertFalse({f for f in findings(pair) if f.endswith(wrong)})
        only_there = findings(muon_reference(high, both_hold(low, prompt_delayed), chain=True))
        self.assertIn("warning td1_chain_not_nested", only_there)  # the reference asks for a pair of pulses that the path does not need
        self.assertFalse({f for f in only_there if f.startswith("error")}, only_there)

    def test_wrong_references_of_paths_with_several_objects(self):
        """A pair in the path does not hide that the reference rejects events of the path."""
        def two(name: str, first: float, second: float) -> dict:
            return {"op": "k-of-n", "k": 2, "n": 2, "terms": [threshold(name, first), threshold(name, second)]}
        muons, jets = two("online_muon_pt", 28.0, 24.0), two("online_jet_et", 40.0, 30.0)
        in_window = {"op": "k-of-n", "k": 2, "n": 2, "terms": [
            both_hold(threshold("online_jet_et", 20.0), dict(threshold("online_jet_et", 50.0), comparison="<=")), threshold("online_jet_et", 20.0)]}
        for name, path in {"two muons": muons, "a muon and two jets": both_hold(threshold("online_muon_pt", 28.0), jets),
                           "a muon and a jet in a window": both_hold(threshold("online_muon_pt", 28.0), in_window)}.items():
            for chain, wrong in ((True, "error td1_chain_not_nested"), (False, "error td1_reference_not_implied")):
                with self.subTest(name=name, chain=chain):
                    self.assertIn(wrong, findings(muon_reference(path, threshold("online_muon_pt", 35.0), chain=chain)))
                    self.assertNotIn(wrong, findings(muon_reference(path, threshold("online_muon_pt", 10.0), chain=chain)))

    def test_jets_do_not_hide_an_equal_muon_threshold(self):
        """A bootstrap reference with the muon threshold of the path is not looser, however many jets the path asks for besides."""
        for jets in ((40.0,), (40.0, 30.0), (30.0,) * 4):
            terms = [threshold("online_jet_et", et) for et in jets]
            with self.subTest(jets=jets):
                path = both_hold(threshold("online_muon_pt", 28.0), {"op": "k-of-n", "k": len(jets), "n": len(jets), "terms": terms} if len(jets) > 1 else terms[0])
                self.assertIn("error td1_reference_not_looser", findings(muon_reference(path, threshold("online_muon_pt", 28.0), chain=True)))

    def test_many_ordered_thresholds_are_few_alternatives(self):
        """Of eight ordered jet thresholds the loosest two decide whether two of them pass."""
        def ordered(least: int, *values: float) -> dict:
            return {"op": "k-of-n", "k": least, "n": len(values), "terms": [threshold("online_jet_et", v) for v in values]}
        node = ordered(2, *(20.0 + 3 * i for i in range(8)))
        self.assertEqual(node_region(node, "path", objects_of(node)), node_region(ordered(2, 20.0, 23.0), "path", objects_of(node)))

    def test_terms_of_several_objects_elsewhere_change_nothing(self):
        """A path that never fires is found beside a coincidence with a repeated name, in its own logic or in that of another path."""
        def pulses(name: str) -> dict:
            return {"op": "k-of-n", "k": 2, "n": 2, "window_s": 1e-7, "terms": [threshold(name, 1.0)] * 2, "accidentals": accidentals(window_s=1e-7),
                    "channel_independence": independence()}
        high, jet = threshold("online_muon_pt", 28.0), threshold("online_jet_et", 50.0)
        never = {"a signal and its veto": with_veto(both_hold(high, HALO, pulses("pulse")), HALO),
                 "a jet above and below": both_hold(high, jet, dict(jet, comparison="<=", value=20.0), pulses("pulse")),
                 "a veto on what is asked for": with_veto(both_hold(high), threshold("online_muon_pt", 10.0)),
                 "a pair and its veto": with_veto(both_hold(high, pulses("pulse")), {k: v for k, v in pulses("pulse").items() if k != "window_s"})}
        for name, path in never.items():
            edit = muon_reference(path, threshold("online_muon_pt", 10.0), chain=True)

            def beside(ext: dict, edit=edit) -> None:
                edit(ext)
                named(ext["paths"], "sw_jet")["logic"] = pulses("online_muon_pt")
            for change in (edit, beside):
                with self.subTest(name=name, beside=change is beside):
                    self.assertLessEqual({"error td0_path_never_fires", "error td1_reference_not_looser"}, findings(change))

    def test_a_design_of_an_earlier_contracts_version_keeps_its_errors(self):
        """What a veto rejects and what a coincidence implies is deduced from contracts 3.41.0 on; before, a path that never fires is a warning."""
        high, low = threshold("online_muon_pt", 28.0), threshold("online_muon_pt", 10.0)
        pair, single = counted(2, variables=("cosmic_hit",)), counted(1, variables=("cosmic_hit",))
        del single["window_s"]
        edit = muon_reference(with_veto(both_hold(high, pair), single), both_hold(low, pair), chain=True)
        for version, expected in (("3.40.0", {"warning td0_path_never_fires"}),
                                  ("3.41.0", {"error td0_path_never_fires", "error td1_reference_not_looser"})):
            def older(doc, ext, version=version):
                doc["contract_version"] = doc["versions"]["contracts"] = version
                edit(ext)
            codes = {f"{f.severity} {f.code.removeprefix('trigger_design.')}" for f in validate_artifact(trigger_design(older)).findings}
            with self.subTest(version=version):
                self.assertEqual({c for c in codes if "never" in c or "looser" in c or "chain" in c}, expected)

    def test_known_limit_of_a_signal_that_only_the_reference_asks_for_and_vetoes(self):
        """The reference misses events of the path by the hits only, yet the energy is named: a limit. Without the signal it is decided."""
        def energy(value: float) -> dict:
            return threshold("online_muon_pt", value)
        tag, hits = {"op": "external", "signal": "tag", "cut_variables": ["tag_hit"]}, threshold("muon_hits", 5.0)
        path = {"op": "or", "terms": [energy(28.0), both_hold(energy(24.0), tag)]}
        both_ways = {"op": "or", "terms": [both_hold(energy(10.0), hits, tag), with_veto(energy(28.0), tag)]}
        for reference, expected in ((both_ways, True), (both_hold(energy(10.0), hits), False)):
            pair = RegionPair(node_region(path, "path"), node_region(reference, "reference"))
            with self.subTest(expected=expected):
                self.assertIs(pair.nested(), False)
                self.assertIs(pair.missed_in({"online_muon_pt"}), expected)

    def test_known_limit_of_a_loss_by_a_veto_on_the_counters_of_a_seed(self):
        """Path: 3 of 4 layers, with 3 of 3 counters or a quiet coincidence. The reference fires at 3 GeV or when quiet and has a veto on any counter, so it
        misses events by the veto only, yet the energy is named: a limit. With the counters as one signal the answer is open."""
        layers = counted(3, 4, variables=("layer",))
        noise, tagged = ({"op": "external", "signal": name, "cut_variables": [f"{name}_hit"]} for name in ("noise", "tagged"))
        for seed, veto, expected in ((counted(3, 3, variables=("counter",)), counted(1, 3, variables=("counter",)), (False, True)),
                                     (tagged, tagged, (None, None))):
            path = both_hold(layers, {"op": "or", "terms": [seed, with_veto(HALO, noise)]})
            fires = {"op": "or", "terms": [with_veto(layers, noise), threshold("online_muon_pt", 3.0)]}
            reference = with_veto(both_hold(fires, {"op": "or", "terms": [seed, HALO]}), veto)
            pair = RegionPair(node_region(path, "path"), node_region(reference, "reference"))
            with self.subTest(seed=seed["op"]):
                self.assertEqual((pair.nested(), pair.missed_in({"online_muon_pt"})), expected)

    def test_a_mean_does_not_need_the_live_fraction_of_a_column_that_uses_nothing(self):
        """Low column: rate 0 and an unknown live fraction. High column: 2000 Hz, live for half of the time, far above the mean limit."""
        def edit(low_rate: float):
            def change(ext: dict) -> None:
                dead_time_average(100.0)(ext)
                named(ext["paths"], "hw_muon")["budget_share"] = 0.01
                for row in ext["rate_estimate"]["live_time"]:
                    if row["condition_bin"] == "low":
                        row["live_fraction"] = "unknown"
                entry = ext["rate_estimate"]["columns"][0]["stages"][0]
                entry.update(or_rate_hz=low_rate, bandwidth_Bps=1000.0 * low_rate)
                entry["pattern_table"]["patterns"] = [{"paths": ["hw_muon"], "rate_hz": low_rate, "bandwidth_Bps": 1000.0 * low_rate}]
            return change
        mean, share = "rate_estimate.columns.mean.hardware", "paths.hw_muon"
        for low_rate, expected in ((0.0, {("error", mean), ("warning", share)}), (1000.0, {("unresolved", mean)})):
            found = validate_artifact(trigger_design(lambda _doc, ext, rate=low_rate: edit(rate)(ext))).findings
            with self.subTest(low_rate=low_rate):
                self.assertEqual({(f.severity, place) for f in found for place in (mean, share)
                                  if f.path == f"$.extension.{place}" and re.search("td4_|td2_budget_share", f.code)}, expected)

    def test_the_marker_of_an_open_input_belongs_to_its_own_variation(self):
        """A listed unknown is a warning only where the variation that has it need not hold."""
        for number, informative, unknown, severity in ((12, 1, 11, "unresolved"), (2, 0, 1, "unresolved"), (2, 1, 1, "warning")):
            def edit(doc: dict, ext: dict) -> None:
                ext["robustness"] = [{**copy.deepcopy(ext["robustness"][0]), "id": f"shift_{i}", "must_hold": i != informative} for i in range(number)]
                unknown_target(ext["robustness"][unknown])
                doc["unresolved_inputs"] = [f"robustness[{unknown}].targets[0].value"]
            found = validate_artifact(trigger_design(edit)).findings
            with self.subTest(number=number, informative=informative, unknown=unknown):
                self.assertEqual({f.severity for f in found if f.code == "trigger_design.input_unresolved"}, {severity})

    def test_rates_that_contradict_each_other_in_a_variation_that_need_not_hold(self):
        def wrong(ext: dict) -> None:
            for column in ext["robustness"][0]["columns"]:
                named_stage(column, "event_copy")["or_rate_hz"] *= 0.5
        self.assertEqual(findings(steps(behind_dead_time(0.9), variation(False))), set())
        self.assertEqual(findings(steps(behind_dead_time(0.9), variation(False), wrong)), {NOT_PASSED_ON})

    def test_an_unknown_source_class_in_a_variation_that_need_not_hold(self):
        """TD10 judges the classes of all blocks together, so this one stays unresolved."""
        got = findings(variation(False, lambda block: block["columns"][0].update(source_class="unknown")))
        self.assertIn("unresolved td10_input_unknown", got)

    def test_bins_without_time(self):
        """Without any time the live fraction of a column is one of those of its bins; a column without time adds nothing to a mean."""
        def times(low: float, high: float):
            return lambda ext: [row.update(wall_clock_s=t) for row, t in zip(ext["conditions"]["bins"], (low, high), strict=True)]
        idle = findings(steps(behind_dead_time(0.9), times(0.0, 0.0)))
        self.assertEqual({f for f in idle if "number_out_of_range" in f or f == NOT_PASSED_ON}, set())
        self.assertIn(NOT_PASSED_ON, findings(steps(behind_dead_time(0.898), times(0.0, 0.0))))
        for limit, expected in ((500.0, {"error td4_budget_exceeded"}), (2500.0, set())):
            got = findings(steps(dead_time_average(limit), times(0.0, 5.0)))
            with self.subTest(limit=limit):
                self.assertEqual({f for f in got if "budget_exceeded" in f or f == "unresolved td4_input_unknown"}, expected)

    def test_mixed_settings_and_the_conditions_of_the_path(self):
        """A signal of the path alone that may depend on x leaves the answer open. Where a signal of the path is false, the path loses nothing."""
        def signal(name: str, variable: str) -> dict:
            return {"op": "external", "signal": name, "cut_variables": [variable]}
        def shaped(variable: str) -> dict:
            return {"op": "or", "terms": [both_hold(threshold("x", 3.0), signal("shape", variable)), threshold("x", 4.0)]}
        tag, high_y = signal("tag", "tag_hit"), threshold("y", 1.0)
        with_tag = both_hold({"op": "or", "terms": [both_hold(threshold("x", 2.0), tag), threshold("x", 5.0)]}, high_y)
        for name, path, reference, expected in (
                ("follows x", shaped("x"), both_hold(threshold("x", 2.0), high_y), None),
                ("does not", shaped("z"), both_hold(threshold("x", 2.0), high_y), False),
                ("needs the tag", both_hold(threshold("x", 3.0), tag), with_tag, False)):
            pair = RegionPair(node_region(path, "path"), node_region(reference, "reference"))
            with self.subTest(name=name):
                self.assertIs(pair.nested(), False)
                self.assertIs(pair.missed_in({"x"}), expected)

    def test_too_many_comparisons_in_the_mixed_settings(self):
        """They leave this answer open, never False. With each answer the count is what it was before the settings, so what follows is not affected."""
        ways = [both_hold(threshold("x", 2.0), {"op": "external", "signal": f"s{i}", "cut_variables": [f"signal_{i}"]}) for i in range(3)]
        reference, answers = node_region(both_hold({"op": "or", "terms": ways}, threshold("y", 1.0)), "reference"), []
        counts = set()
        for limit in range(1, 200):
            with mock.patch.object(sys.modules[RegionPair.__module__], "MAX_SETTING_STEPS", limit):
                pair = RegionPair(node_region(threshold("x", 3.0), "path"), reference)
                answers.append(pair.missed_in({"x"}))
                counts.add((pair.steps, pair.most))
        self.assertEqual([answer for answer, _ in itertools.groupby(answers)], [None, False])
        self.assertEqual(len(counts), 1)

    @staticmethod
    def objects(number: int, energy: float, *more: dict, channels: bool = False, muon: tuple = ()) -> dict:
        """An OR of objects, each with one of 8 signals, and further terms. channels: an object is 2 of 8 channels. muon: (low, high) windows
        of online_muon_pt, high None: no upper end; one alternative of each object for each window."""
        def one(i: int) -> dict:
            cut = threshold(f"object_{i}", energy)
            return both_hold({"op": "k-of-n", "k": 2, "n": 8, "terms": [cut]} if channels else cut,
                             {"op": "external", "signal": f"s{i % 8}", "cut_variables": [f"signal_{i % 8}"]})
        windows = [[threshold("online_muon_pt", low), *([dict(threshold("online_muon_pt", high), comparison="<=")] if high else [])]
                   for low, high in muon] or [[]]
        return both_hold({"op": "or", "terms": [both_hold(one(i), *window) if window else one(i) for i in range(number) for window in windows]}, *more)

    def test_the_settings_do_not_depend_on_what_was_compared_before(self):
        path = node_region(self.objects(20, 28.0, threshold("online_muon_pt", 28.0)), "path")
        reference = node_region(self.objects(20, 10.0, threshold("online_muon_pt", 10.0), threshold("muon_hits", 5.0)), "reference")
        for before in (0, 100000, 190000):
            pair = RegionPair(path, reference, before)
            with self.subTest(before=before):
                self.assertIs(pair.missed_in({"online_muon_pt"}), False)
                self.assertLess(pair.steps - before, 10000)

    def test_eight_equal_columns_in_any_order(self):
        """Each column has another one of eight seeds off, which changes nothing: all eight get the warning."""
        def found(order: list) -> list:
            def edit(_doc: dict, ext: dict) -> None:
                muon = [threshold("online_muon_pt", low) for low in (28.0, 10.0)]
                muon_reference(self.objects(20, 28.0, muon[0]), self.objects(20, 10.0, muon[1], threshold("muon_hits", 5.0)), chain=True)(ext)
                spare = [dict(copy.deepcopy(named(ext["paths"], "hw_muon")), id=f"spare_{i}", logic=threshold("online_muon_pt", 5.0)) for i in range(8)]
                ext["paths"] += spare
                for name in ("sw_muon_tight", "sw_muon_loose"):
                    named(ext["paths"], name)["seeds"] = ["hw_muon", *(s["id"] for s in spare)]
                column = ext["prescale_columns"][0]
                ext["prescale_columns"] = [dict(column, id=f"column_{i}", prescales={**column["prescales"], **{
                    s["id"]: int(s["id"] != f"spare_{i}") for s in spare}}) for i in order]
            design, rep = trigger_design(edit), Report()
            rules = DesignRules(design, rep)
            plan = next(p for p in design["extension"]["efficiency_plan"] if "chain" in p)
            rules.by_column("plan", plan, functools.partial(rules.compare_regions, chain=plan["chain"]), "")
            return [(f.severity, f.code.removeprefix("trigger_design."), set(re.findall(r"column_\d", f.message))) for f in rep.findings]
        for order in (list(range(8)), [5, 2, 7, 0, 3, 6, 1, 4]):
            with self.subTest(order=order):
                self.assertEqual(found(order), [("warning", "td1_chain_not_nested", {f"column_{i}" for i in range(8)})])

    def test_the_work_for_objects_that_count_channels(self):
        """2 of 8 channels: a box has the channels of its own object only, and the settings of 20 objects need a part of the allowed comparisons."""
        calls, count = [], RegionPair.count_step
        path = node_region(self.objects(20, 28.0, threshold("online_muon_pt", 28.0), channels=True), "path")
        plain = self.objects(20, 10.0, threshold("online_muon_pt", 10.0), threshold("muon_hits", 5.0), channels=True)
        windows = self.objects(20, 10.0, threshold("muon_hits", 5.0), channels=True, muon=((10.0, 30.0), (20.0, 40.0), (30.0, None)))
        for reference, expected, most in ((plain, False, 40000), (windows, None, 250000)):
            pair = RegionPair(path, node_region(reference, "reference"))
            self.assertLess(max(map(len, pair.tight + pair.loose)), 12)
            calls.clear()
            with self.subTest(expected=expected), mock.patch.object(RegionPair, "count_step", lambda self: (calls.append(1), count(self))):
                self.assertIs(pair.missed_in({"online_muon_pt"}), expected)
                self.assertLess(len(calls), most)

    def test_a_large_menu_gets_the_same_answer_in_every_column(self):
        """16 objects with 8 signals, and a second seed that is on in one column only. The settings of one column take about half of the allowed
        comparisons. They must not leave too few for the other column, whatever the order of the columns."""
        def menu(energy: float, *more: dict) -> dict:
            objects = [both_hold(threshold(f"object_{i}", energy), {"op": "external", "signal": f"s{i % 8}", "cut_variables": [f"signal_{i % 8}"]})
                       for i in range(16)]
            return both_hold(threshold("online_muon_pt", energy), {"op": "or", "terms": objects}, *more)

        def found(energy: float, off_in: int) -> list:
            def edit(_doc: dict, ext: dict) -> None:
                muon_reference(menu(28.0), menu(energy, threshold("muon_hits", 5.0)), chain=True)(ext)
                for name in ("sw_muon_tight", "sw_muon_loose"):
                    named(ext["paths"], name)["seeds"] = ["hw_muon", "hw_random"]
                ext["prescale_columns"][off_in]["prescales"]["hw_random"] = 0
            return [(f.severity, f.code.removeprefix("trigger_design."), "['low_intensity', 'high_intensity']" in f.message)
                    for f in validate_artifact(trigger_design(edit)).findings if re.search("td1_(chain|reference_not)", f.code)]
        for off_in in (0, 1):
            with self.subTest(off_in=off_in):
                self.assertEqual(found(10.0, off_in), [("warning", "td1_chain_not_nested", True)])
        self.assertIn(("error", "td1_chain_not_nested", True), found(35.0, 1))

    def test_a_mixture_of_the_conditions_of_both_sides(self):
        """Path: x above 3 with A or with B. Reference: x above 2 with A, x above `high` with B, and y above 1. With B alone it misses events up to `high`."""
        def two(first: float, second: float) -> dict:
            return {"op": "or", "terms": [both_hold(threshold("x", x), {"op": "external", "signal": s, "cut_variables": [s]})
                                          for x, s in ((first, "a_hit"), (second, "b_hit"))]}
        for high, expected in ((5.0, None), (3.0, False)):
            pair = RegionPair(node_region(two(3.0, 3.0), "path"), node_region(both_hold(two(2.0, high), threshold("y", 1.0)), "reference"))
            with self.subTest(high=high):
                self.assertIs(pair.nested(), False)
                self.assertIs(pair.missed_in({"x"}), expected)

    def test_many_further_conditions_of_the_reference(self):
        """Path x above 3. The reference asks for y above 1 and, at x below 5, for every even signal and against every odd one: tried up to 8
        signals. Above that the answer is open also where the reference loses nothing by x."""
        def signals(number: int, low: float) -> dict:
            asked = [{"op": "external", "signal": f"s{i}", "cut_variables": [f"signal_{i}"]} for i in range(0, number, 2)]
            branch = both_hold(threshold("x", low), *asked)
            vetoes = [{"op": "external", "signal": f"s{i}", "cut_variables": [f"signal_{i}"]} for i in range(1, number, 2)]
            for veto in vetoes:
                branch = {"op": "and", "terms": [branch], "veto": veto}
            return both_hold({"op": "or", "terms": [branch, {"op": "and", "terms": [threshold("x", 5.0)], "veto": vetoes[0]}]}, threshold("y", 1.0))
        always = both_hold(threshold("x", 2.0), threshold("y", 1.0))
        for reference, expected in ((signals(2, 2.0), None), (signals(8, 2.0), None), (signals(10, 2.0), None), (always, False)):
            pair = RegionPair(node_region(threshold("x", 3.0), "path"), node_region(reference, "reference"))
            with self.subTest(reference=reference):
                self.assertIs(pair.nested(), False)
                self.assertIs(pair.missed_in({"x"}), expected)
        ways = [both_hold(threshold("x", 2.0), {"op": "external", "signal": f"s{i}", "cut_variables": [f"signal_{i}"]}) for i in range(9)]
        for number, expected in ((8, False), (9, None)):
            pair = RegionPair(node_region(threshold("x", 3.0), "path"), node_region(both_hold({"op": "or", "terms": ways[:number]}, threshold("y", 1.0)), "r"))
            with self.subTest(signals=number):
                self.assertIs(pair.missed_in({"x"}), expected)

    def test_a_veto_on_the_signal_of_a_seed(self):
        """Behind a seed 'a above 4, or the tagger', a veto on the tagger leaves the first half only: thresholds of 4 and 2 are then the same logic."""
        seed = {"op": "or", "terms": [threshold("a", 4.0), COSMIC]}
        for of_path, looser in ((4.0, False), (5.0, True)):
            tight, loose = (all_hold([node_region(seed, "seed"), node_region({**threshold("a", value), "veto": COSMIC}, "path")]) for value in (of_path, 2.0))
            pair = RegionPair(tight, loose)
            with self.subTest(path=of_path):
                self.assertIs(pair.nested(), True)
                self.assertIs(pair.looser(), looser)

    def test_the_corrections(self):
        for finding, cases in CORRECTIONS.items():
            self.assertTrue(any(name.startswith("right") for name in cases) and any(not name.startswith("right") for name in cases), finding)
            for name, (design, expected) in cases.items():
                with self.subTest(finding=finding, case=name):
                    self.assertEqual(findings(design), expected)
                    if name.startswith("right"):
                        self.assertEqual({f for f in expected if not f.startswith("warning")}, set())

    def test_messages_name_the_form_that_passes(self):
        """A message leads to the form that the rules accept."""
        for (finding, case), code, words in (
                (("10 veto on conditions of one event record", "coincidence"), "td7_statement_missing", "write them as 'and' with the veto"),
                (("11 seed of a seed", "its seed"), "td0_required_seed_not_possible", "only direct ones, not a seed of a seed"),
                (("2 seeds that claim no efficiency", "names reference paths only"), "td1_plan_missing", "names in required_seeds the seeds"),
                (("8 dead time of a stage without paths", "rates with the dead time"), "td3_passed_rate_differs", "its own dead time is not in them")):
            design = CORRECTIONS[finding][case][0]
            found = [f.message for f in validate_artifact(trigger_design(lambda _d, ext: design(ext))).findings if f.code == f"trigger_design.{code}"]
            with self.subTest(code=code):
                self.assertTrue(found and all(words in message for message in found), found)

    def test_the_other_rows(self):
        for name, (design, expected) in OTHER_ROWS.items():
            with self.subTest(case=name):
                self.assertEqual(findings(design), expected)

    def test_an_open_input_is_listed_by_its_full_path(self):
        """The name of the field, or the place of another field with this name, lists nothing."""
        document = trigger_design(lambda _d, e: path_of("sw_jet")(e).update(budget_share="unknown"))
        for entry, listed in (("$.extension.paths[6].budget_share", True), ("share open: paths[6].budget_share", True),
                              ("/extension/paths/6/budget_share: open", True),
                              ("budget_share", False), ("paths[5].budget_share", False), ("$.extension.paths[6]", False), ("paths[6].budget_share_of", False)):
            document["unresolved_inputs"] = [entry]
            codes = {f.code for f in validate_artifact(document).findings}
            with self.subTest(entry=entry):
                self.assertEqual("trigger_design.unresolved_not_listed" not in codes, listed)
                self.assertEqual("trigger_design.input_unresolved" in codes, listed)

    def test_the_release_candidate_is_refused(self):
        doc = trigger_design()
        self.assertEqual(doc["extension"]["schema"], "trigger-design/1")
        doc["extension"]["schema"] = "trigger-design/1-rc"
        self.assertEqual([f.code for f in validate_artifact(doc).findings if f.severity == "error"], ["schema.const"])

    def test_the_direct_form_passes(self):
        self.assertEqual(findings(lambda _ext: None), set())
        for name, row in CASES.items():
            for form, (design, warnings) in row["direct"].items():
                with self.subTest(row=name, form=form):
                    self.assertEqual(findings(design), warnings)
                    self.assertEqual({w.split()[0] for w in warnings} - {"warning"}, set())

    def test_the_detours_pass(self):
        for name, row in CASES.items():
            for number, detour in enumerate(row["detours"]):
                with self.subTest(row=name, detour=number):
                    self.assertEqual({f for f in findings(detour) if not f.startswith("warning")}, set())

    def test_the_wrong_neighbors_do_not_pass(self):
        for name, row in CASES.items():
            self.assertTrue(row["wrong"], name)
            for defect, (design, expected) in row["wrong"].items():
                with self.subTest(row=name, defect=defect):
                    self.assertTrue(expected)
                    self.assertEqual(findings(design), expected)

    def test_the_limits_are_kept(self):
        """By a computation of its own: the mean over the columns, and the cores that the farm needs, are within their limits."""
        document = trigger_design()["extension"]
        averaged_limit()(document)
        bins = document["conditions"]["bins"]                 # one bin for each column
        for block in (document["rate_estimate"], *document["robustness"]):
            total = sum(c["stages"][1]["or_rate_hz"] * b["wall_clock_s"] for c, b in zip(block["columns"], bins, strict=True))
            self.assertLessEqual(total / sum(b["wall_clock_s"] for b in bins), 170.0)
        document = trigger_design()["extension"]
        time_per_thread()(document)
        budget = document["graph"]["stages"][2]["budget"]
        for column in rate_columns(document):
            usage = column["stages"][1]["usage"]
            self.assertLessEqual(usage["input_rate_hz"] * usage["cpu_s_per_event"] / 2.0, budget["farm_cores"] * (1.0 - budget["headroom"]))

    def test_every_other_row_has_a_decision_with_a_reason(self):
        """schema-decisions.md repeats each row of the groups 2 to 4 of schema-gaps.md, in the same words, and decides it."""
        gaps, decisions = GAPS.read_text(encoding="utf-8"), DECISIONS.read_text(encoding="utf-8")
        for group, number in (("2", 7), ("3", 18), ("4", 11)):
            rows = [cells[0] for cells in table_rows(gaps, f"{group}. ")]
            decided = {cells[0]: cells[1:] for cells in table_rows(decisions, f"Group {group}: ", "###")}
            with self.subTest(group=group):
                self.assertEqual(len(rows), number)
                self.assertEqual(list(decided), rows)
            for row, (decision, reason) in decided.items():
                with self.subTest(row=row):
                    self.assertIn(decision, ("Added", "Added in part", "Covered", "Covered in part", "Declined"))
                    self.assertGreater(len(reason), 10)
        cosmetic = decisions[decisions.index("### Group 5: "):]
        self.assertIn("The whole list is declined", cosmetic)
        self.assertIn("N2", cosmetic)

    def test_the_page_lists_these_rows_as_closed(self):
        """Every row of group 1 has its designs here, and the page names the change that closed it."""
        text = GAPS.read_text(encoding="utf-8")
        section = re.split(r"\n## ", text[text.index("## 1.") + 5:])[0]
        rows = {m[1]: line.strip("| ").split(" | ") for line in section.splitlines() if (m := re.match(r"\| `([a-z-]+)`", line))}
        self.assertEqual(sorted(rows), sorted(CASES))
        for name, cells in rows.items():
            with self.subTest(row=name):
                self.assertTrue(cells[3].startswith("Closed: "), cells[3])


if __name__ == "__main__":
    unittest.main()
