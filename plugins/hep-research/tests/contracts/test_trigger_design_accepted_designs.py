"""Correct trigger designs that the release candidate 1-rc refused in their direct form, and the wrong designs beside them: the rows of group 1
of docs/dev/trigger-selection/schema-gaps.md, closed by schema-decisions.md.

Each design edits the passing SYNTHETIC design of trigger_design_fixtures.py. A direct form passes: no error and no open finding, and only the
warnings that are named here. The detours are the other forms that the page lists; they still pass. A wrong design has the same property and one
defect, and gets exactly the findings named here: a rule that was relaxed for the direct form must not let it pass. OTHER_ROWS holds right and
wrong designs of the groups 2 to 5 in the same way."""
from __future__ import annotations

import copy
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts.trigger_design import PROJECT_CHECK  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
import trigger_design_fixtures  # noqa: E402
from trigger_design_fixtures import accidentals, file_ref, independence, threshold, trigger_design  # noqa: E402

GAPS = ROOT / "docs" / "dev" / "trigger-selection" / "schema-gaps.md"


def named(rows: list, name: str) -> dict:
    return next(r for r in rows if r["id"] == name)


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
            "behind a monitoring seed that cuts": (unmeasured_gate, {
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
    "one unknown edge that decides about an overlap": (low_column(low="unknown", high=11.0), OPEN_EDGE),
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


class AcceptedDesigns(unittest.TestCase):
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
