"""Correct trigger designs that trigger-design/1-rc refuses in their direct form: the rows of group 1 of docs/dev/trigger-selection/schema-gaps.md.

Each case edits the passing SYNTHETIC design of trigger_design_fixtures.py into a correct design with the property of its row and names every
error and open finding it gets. The detours are other forms of the same design that pass; the page says what they cost. Whether a form without
a detour here has one is not claimed. A rule that is changed to accept a direct form makes its case fail; the case then moves to the designs
that pass. A property that has no value in the schema is written as a listed 'unknown'; its case is rewritten when the value exists."""
from __future__ import annotations

import copy
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts.validate import validate_artifact  # noqa: E402
from trigger_design_fixtures import accidentals, independence, threshold, trigger_design  # noqa: E402

GAPS = ROOT / "docs" / "dev" / "trigger-selection" / "schema-gaps.md"


def named(rows: list, name: str) -> dict:
    return next(r for r in rows if r["id"] == name)


def rate_columns(ext: dict) -> list:
    """The rate columns of the estimate and of the variation."""
    return [column for block in (ext["rate_estimate"], *ext["robustness"]) for column in block.get("columns", [])]


def refusals(edit, unresolved=()) -> set:
    """Errors and open findings of the passing design after an edit: a design with either is not accepted."""
    document = trigger_design(lambda _d, ext: edit(ext), unresolved=unresolved)
    return {f.code.removeprefix("trigger_design.") for f in validate_artifact(document).findings if f.severity in ("error", "unresolved")}


# -- a buffer between the hardware and the software stage passes on every event and has a depth of 1000 s
def budgeted_buffer(form: str):
    """form: 'no entry', 'no table' or 'no-path table' of the buffer stage, or its depth in the budget of the 'next stage'."""
    def edit(ext: dict) -> None:
        stages, depth = ext["graph"]["stages"], {"buffer_s": 1000.0, "buffer_bytes": 1.0e10}
        if form == "next stage":
            named(stages, "software")["budget"].update(depth)
        stages.insert(2, {"id": "disk_buffer", "kind": "buffer", "after": ["hardware"], "dead_time": {"model": "none"},
                          "budget": "not-applicable" if form == "next stage" else {"headroom": 0.2, **depth}})
        named(stages, "software")["after"] = ["disk_buffer"]
        for column in rate_columns(ext):
            fed, reads = column["stages"]
            usage = {"buffer_s": 100.0, "buffer_bytes": 100.0 * fed["bandwidth_Bps"]}
            if form == "next stage":
                reads["usage"].update(usage)
            elif form != "no entry":
                entry = {k: fed[k] for k in ("or_rate_hz", "or_rate_uncertainty_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps")}
                entry |= {"stage": "disk_buffer", "usage": usage}
                if form == "no-path table":
                    entry["pattern_table"] = {"prescale_state": "after-prescale", "patterns": [
                        {"paths": [], "rate_hz": fed["or_rate_hz"], "bandwidth_Bps": fed["bandwidth_Bps"]}]}
                column["stages"].insert(1, entry)
    return edit


# -- a limit of 170 Hz on the average: 100 Hz and 200 Hz for equal times, 10 % more in the variation, so 150 Hz and 165 Hz
def averaged_limit(detour: bool):
    def edit(ext: dict) -> None:
        named(ext["graph"]["stages"], "software")["budget"].update(headroom=0.0, rate_hz="not-applicable" if detour else 170.0)
        if detour:
            ext["robustness"].append({"id": "fill_average", "description": "limit on the mean over the columns", "must_hold": True,
                                      "targets": [{"name": "170 Hz minus the mean output rate, Hz", "value": 20.0, "minimum": 0.0}]})
    return edit


# -- the software stage starts on whatever the hardware stage accepts; the analysis asks for one hardware path as well
def open_reference_seeds(detour: bool):
    """The analysis takes the reference sw_jet only with the random trigger. The detour writes that pair of bits as a path of its own."""
    def edit(ext: dict) -> None:
        reference = named(ext["paths"], "sw_jet")
        reference["seeds"] = []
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


def open_path_seeds(ext: dict) -> None:
    """The analysis takes sw_muon only with hw_muon; the coincidence has an offline cut of its own, which is no cut of the muon channel."""
    named(ext["paths"], "sw_muon")["seeds"] = []
    named(ext["offline_binding"], "time_difference")["cut"] = {"high": 1.0e-8}


# -- a looser coincidence of the same planes, without the veto and with a prescale of 50, as the reference of the full one
def looser_reference(form: str):
    """The path asks for 4 of 4 planes above 4 and few veto hits, the reference for 3 of 4 planes above 0.5. As a 'bootstrap' the logic stays;
    'counts' counts planes, where planes above 4 are also above 0.5, so the path may state both counts."""
    planes = [f"plane_{i}_amplitude" for i in range(1, 5)]

    def coincidence(k: int, value: float) -> dict:
        return {"op": "k-of-n", "k": k, "n": 4, "window_s": 1e-7, "accidentals": accidentals(), "channel_independence": independence(),
                "terms": [threshold(p, value, "minimum-ionizing signal") for p in planes]}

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
            reference["logic"] = coincidence(3, 0.5)
            path["logic"] = {"op": "and", "terms": [coincidence(4, 4.0), veto]}
            cuts, variable = [*planes, "veto_hits"], planes[0]
        if form != "unbiased-stream":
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
def path_without_cut(detour: bool):
    """hw_muon fires in 910 of 1000 Hz: in the 98 Hz in which a muon path of the software stage fires, and in 812 of the 900 Hz without one."""
    def edit(ext: dict) -> None:
        ext["graph"]["streams"].append({"id": "scouting", "event_content": "trigger objects", "event_size_bytes": 10.0})
        ext["paths"].append({"id": "sw_scouting", "stage": "software", "class": "event", "role": "physics", "seeds": ["hw_muon"],
                             "streams": ["scouting"], "logic": {"op": "external", "cut_variables": []}, "probed_variables": []})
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


def beam_gate(role: str):
    """A hardware path that accepts every event of the front end: it has no cut and no seed."""
    def edit(ext: dict) -> None:
        ext["paths"].append({"id": "hw_beam_gate", "stage": "hardware", "class": "event", "role": role, "streams": ["main"],
                             "logic": {"op": "external", "cut_variables": []}})
        for column in rate_columns(ext):
            for pattern in column["stages"][0].get("pattern_table", {}).get("patterns", []):
                pattern["paths"].append("hw_beam_gate")
    return edit


# -- a buffer behind the front end takes the continuous stream and discards nothing
def lossless_stream(detour: bool):
    def edit(ext: dict) -> None:
        stages = ext["graph"]["stages"]
        stages.insert(1, {"id": "raw_data_buffer", "kind": "buffer", "after": ["front_end"], "budget": "not-applicable", "streaming": True,
                          "dead_time": {"model": "none"}})
        named(stages, "hardware")["after"] = ["raw_data_buffer"]
        if detour:
            stages[1]["unreduced_sample"] = {"kind": "unreduced", "fraction": 1.0, "sizing_plan": "coincidence_injection"}
    return edit


# -- 30 ms for each of two threads of a core, 50 cores with 20 % headroom: 2200 Hz need 33 cores, 66 by the product
def time_per_thread(detour: bool):
    def edit(ext: dict) -> None:
        threads = 2.0 if detour else 1.0                      # the detour states the time for a core
        named(ext["graph"]["stages"], "software")["budget"]["cpu_s_per_event"] = 0.06 / threads
        for column in rate_columns(ext):
            column["stages"][1]["usage"]["cpu_s_per_event"] = 0.03 / threads
    return edit


# -- a menu that was made without a search
def no_search(detour: bool, objective: bool = True):
    def edit(ext: dict) -> None:
        search = ext.pop("optimization")
        if not objective:
            del ext["objective"]
        if detour:
            ext["optimization"] = {"method": "user-candidates", "evaluations": 1, **{k: search[k] for k in ("optimization_samples", "evaluation_samples")}}
        else:
            ext["samples"].pop()                              # the sample that judged the search
    return edit


# -- one event in 1.5 is kept
def broken_prescale(detour: bool):
    def edit(ext: dict) -> None:
        path = named(ext["paths"], "sw_jet")
        if detour:
            path["logic"] = {"op": "and", "terms": [path["logic"], {"op": "external", "cut_variables": [], "notes": "keeps an event with probability 1/1.5"}]}
        else:
            path["prescale"] = 1.5
    return edit


# -- properties for which the schema has no value
def monitored_rates(ext: dict) -> None:
    ext["rate_estimate"]["source_class"] = "unknown"


def throttled_dead_time(ext: dict) -> None:
    named(ext["graph"]["stages"], "hardware")["dead_time"] = {"model": "unknown", "live_fraction_target": 0.95}


def gradient_search(ext: dict) -> None:
    ext["optimization"]["method"] = "unknown"


# -- at least two of three chambers above a threshold, all of one event record, so without a time window
def majority_without_window(detour: bool):
    chambers = [threshold(f"chamber_{i}_charge", 20.0, "fC") for i in range(1, 4)]

    def edit(ext: dict) -> None:
        path = named(ext["paths"], "hw_coincidence")
        path["class"] = "event"
        path["logic"] = {"op": "or", "terms": [{"op": "and", "terms": [a, b]} for a, b in (chambers[:2], chambers[1:], chambers[::2])]
                         } if detour else {"op": "k-of-n", "k": 2, "n": 3, "terms": chambers}
        cuts = [c["variable"] for c in chambers]
        path["probed_variables"] = cuts
        named(ext["offline_binding"], "time_difference")["trigger_variables"] = list(cuts)
    return edit


# -- a software path that rejects events with many veto hits
def seeded_veto(form: str):
    """form: 'veto' of the threshold, 'coincidence-veto' with one term, or an upper 'cut' on the veto hits."""
    veto = threshold("veto_hits", 5.0, "count")

    def edit(ext: dict) -> None:
        path = named(ext["paths"], "sw_muon_tight")
        path["logic"] = {"veto": {**path["logic"], "veto": veto},
                         "coincidence-veto": {"op": "coincidence-veto", "terms": [path["logic"]], "veto": veto},
                         "cut": {"op": "and", "terms": [path["logic"], {**threshold("veto_hits", 4.0, "count"), "comparison": "<="}]}}[form]
        path["probed_variables"] = ["online_muon_pt", "veto_hits"]
    return edit


# -- an unbiased path that serves the rate estimate and no efficiency
def unbiased_for_rates(detour: bool):
    def edit(ext: dict) -> None:
        ext["efficiency_plan"] = [p for p in ext["efficiency_plan"] if p["id"] != "coincidence_unbiased"]
        if detour:
            named(ext["paths"], "hw_random")["role"] = "monitoring"
    return edit


NO_VALUE = {"input_unresolved"}
# row name in schema-gaps.md -> ([(direct form, every error or open finding it gets, unresolved_inputs)], [detours that pass])
CASES = {
    "budgeted-stage-without-paths": ([(budgeted_buffer("no entry"), {"td4_column_missing"}), (budgeted_buffer("no table"), {"td3_pattern_table_missing"}),
                                      (budgeted_buffer("no-path table"), {"td3_or_rate_mismatch", "td3_bandwidth_mismatch"})],
                                     [budgeted_buffer("next stage")]),
    "limit-on-the-average": ([(averaged_limit(False), {"td4_budget_exceeded"})], [averaged_limit(True)]),
    "seeds-read-as-requirements": ([(open_reference_seeds(False), {"td1_reference_not_independent"}), (open_path_seeds, {"td5_variable_not_bound"})],
                                   [open_reference_seeds(True)]),
    "looser-reference": ([(looser_reference("unbiased-stream"), {"td1_reference_not_independent"})],
                         [looser_reference("bootstrap"), looser_reference("counts")]),
    "path-without-cut": ([(path_without_cut(False), {"td1_plan_missing", "td1_probed_variables_missing", "td5_variable_not_bound"}),
                          (beam_gate("physics"), {"td1_plan_missing", "td1_probed_variables_missing"}),
                          (beam_gate("unbiased"), {"td2_budget_share_missing", "td2_path_not_sized"})], [path_without_cut(True)]),
    "lossless-streaming-stage": ([(lossless_stream(False), {"td8_unreduced_sample_missing"})], [lossless_stream(True)]),
    "time-per-thread": ([(time_per_thread(False), {"td4_budget_exceeded"})], [time_per_thread(True)]),
    "no-search": ([(no_search(False), {"td6_optimization_missing"}), (no_search(False, objective=False), {"td6_optimization_missing", "td11_objective_not_stated"})],
                  [no_search(True)]),
    "prescale-not-an-integer": ([(broken_prescale(False), {"schema.any_of"})], [broken_prescale(True)]),
    "rates-from-monitoring": ([(monitored_rates, NO_VALUE | {"td10_input_unknown"}, ["/extension/rate_estimate/source_class: online monitoring"])], []),
    "dead-time-throttled-or-measured": ([(throttled_dead_time, NO_VALUE | {"td4_input_unknown", "td11_input_unknown"},
                                          ["/extension/graph/stages/1/dead_time/model: throttled"])], []),
    "other-search-method": ([(gradient_search, NO_VALUE, ["/extension/optimization/method: gradient search"])], []),
    "majority-without-window": ([(majority_without_window(False), {"td7_statement_missing"})], [majority_without_window(True)]),
    "veto-on-a-seeded-path": ([(seeded_veto("veto"), {"td0_veto_not_allowed"}), (seeded_veto("coincidence-veto"), {"td7_statement_missing"})],
                              [seeded_veto("cut")]),
    "unbiased-path-for-rates": ([(unbiased_for_rates(False), {"td2_path_not_sized"})], [unbiased_for_rates(True)]),
}


class RefusedDesigns(unittest.TestCase):
    def test_the_direct_form_is_refused(self):
        self.assertEqual(refusals(lambda _ext: None), set())
        for name, (designs, _) in CASES.items():
            for number, (design, expected, *unresolved) in enumerate(designs):
                with self.subTest(row=name, form=number):
                    self.assertEqual(refusals(design, *unresolved), expected)

    def test_the_detours_pass(self):
        for name, (_, detours) in CASES.items():
            for number, detour in enumerate(detours):
                with self.subTest(row=name, detour=number):
                    self.assertEqual(refusals(detour), set())

    def test_the_limits_are_kept(self):
        """The designs that TD4 refuses are within their limits: the mean over the columns, and the cores that the farm needs."""
        document = trigger_design()["extension"]
        averaged_limit(False)(document)
        bins = document["conditions"]["bins"]                 # one bin for each column
        for block in (document["rate_estimate"], *document["robustness"]):
            total = sum(c["stages"][1]["or_rate_hz"] * b["wall_clock_s"] for c, b in zip(block["columns"], bins, strict=True))
            self.assertLessEqual(total / sum(b["wall_clock_s"] for b in bins), 170.0)
        document = trigger_design()["extension"]
        time_per_thread(False)(document)
        budget = document["graph"]["stages"][2]["budget"]
        for column in rate_columns(document):
            usage = column["stages"][1]["usage"]
            self.assertLessEqual(usage["input_rate_hz"] * usage["cpu_s_per_event"] / 2.0, budget["farm_cores"] * (1.0 - budget["headroom"]))

    def test_the_page_lists_these_rows_and_errors(self):
        text = GAPS.read_text(encoding="utf-8")
        section = re.split(r"\n## ", text[text.index("## 1.") + 5:])[0]
        rows = {m[1]: line.split(" | ")[1] for line in section.splitlines() if (m := re.match(r"\| `([a-z-]+)`", line))}
        self.assertEqual(sorted(rows), sorted(CASES))
        for name, (designs, _) in CASES.items():
            with self.subTest(row=name):
                self.assertEqual(set(re.findall(r"`([a-z0-9_.]+)`", rows[name])), set().union(*(d[1] for d in designs)))


if __name__ == "__main__":
    unittest.main()
