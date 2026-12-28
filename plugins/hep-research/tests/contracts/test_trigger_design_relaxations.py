"""Relaxations of the trigger-design rules that no other test catches.

Each row of CASES edits the passing SYNTHETIC design of trigger_design_fixtures.py and names exactly the findings that it must get, so a rule
that is made weaker, or stricter for the right neighbour, fails here. The comment above a row says which relaxation it is made for."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
from contracts.trigger_design import PROJECT_CHECK, check_project  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from trigger_design_fixtures import (CODE, accidentals, build_project, file_ref, independence, path, plan, rate_table, stage,  # noqa: E402
                                     trigger_design, write)

INTENSITY = "instantaneous_intensity"


def findings(edit) -> set:
    """What the edited design gets, as 'severity code', without the notice that the project check is needed."""
    report = validate_artifact(trigger_design(lambda _doc, ext: edit(ext)))
    return {f"{f.severity} {f.code.removeprefix(CODE)}" for f in report.findings if f.code != PROJECT_CHECK}


def blocks(ext: dict) -> list:
    """The rate estimate and the variations."""
    return [ext["rate_estimate"], *ext["robustness"]]


def rate_columns(ext: dict) -> list:
    return [column for block in blocks(ext) for column in block["columns"]]


# ---- a limit on the mean: the software stage writes 100 Hz and 200 Hz, 10 % more in the variation
def mean_limit(limit: float, headroom: float = 0.0, times: tuple = (1.0e6, 1.0e6)):
    def edit(ext: dict) -> None:
        stage(ext, "software")["budget"].update(rate_hz=limit, headroom=headroom, averaged_over_columns=["rate_hz"])
        for row, time in zip(ext["conditions"]["bins"], times):
            row["wall_clock_s"] = time
    return edit


def second_column_off(limit: float):
    """Every path is off in the second column, which has no rates then and takes a tenth of the time; no sizing counts probes there."""
    def edit(ext: dict) -> None:
        mean_limit(limit, times=(9.0e6, 1.0e6))(ext)
        ext["prescale_columns"][1]["prescales"] = {p["id"]: 0 for p in ext["paths"]}
        for block in blocks(ext):
            del block["columns"][1], block["live_time"][1]
        path(ext, "sw_jet")["budget_share"] = 0.05
        for sizing in (p["sizing"] for p in ext["efficiency_plan"] if "prescale" in p["sizing"]):
            prescale = min(sizing.pop("prescale"), 10)
            for row in sizing["bins"]:
                counts = {k: row.pop(k) for k in ("signal_probes", "background_pass", "background_fail") if k in row}
                row["columns"] = [{"column": "low_intensity", "prescale": prescale, **counts}]
    return edit


def bin_edges(*edges: float):
    """Three condition bins with these inner edges; the prescale columns meet at 10."""
    def edit(ext: dict) -> None:
        mean_limit(300.0)(ext)
        limits = [0.0, *edges, 20.0]
        ext["conditions"]["bins"] = [{"id": name, "intervals": {INTENSITY: {"low": low, "high": high}}, "wall_clock_s": 1.0e6}
                                     for name, low, high in zip(("low", "middle", "high"), limits, limits[1:])]
        for block in blocks(ext):
            block["live_time"].append({**block["live_time"][1], "condition_bin": "middle"})
    return edit


def averaged(*names: str):
    """These limits of the hardware stage hold for the mean."""
    def edit(ext: dict) -> None:
        budget = stage(ext, "hardware")["budget"]
        budget.update(averaged_over_columns=list(names), buffer_s=1.0)
        for column in rate_columns(ext):
            column["stages"][0]["usage"]["buffer_s"] = 0.1
    return edit


def threads(number: float):
    """16.5 cores by the product of rate and time, 40 allowed: half a thread for each core would still fit."""
    return lambda ext: stage(ext, "software")["budget"].update(threads_per_core=number)


# ---- a store without paths that two stages feed
def store(entry: bool):
    def edit(ext: dict) -> None:
        ext["graph"]["stages"].append({"id": "store", "kind": "buffer", "after": ["software", "hardware"], "dead_time": {"model": "none"},
                                       "budget": {"headroom": 0.0, "rate_hz": 3000.0, "bandwidth_Bps": 3.0e6}})
        for column in rate_columns(ext) if entry else []:
            fed = column["stages"][0]
            column["stages"].append({**{k: v * 1.05 for k, v in fed.items() if k.startswith(("or_rate", "bandwidth"))}, "stage": "store"})
    return edit


# ---- a stage behind the menu whose path takes every event
def copy_stage(path_class: str):
    def edit(ext: dict) -> None:
        ext["graph"]["stages"].append({"id": "copy", "kind": "filter", "after": ["software"], "streaming": True, "dead_time": {"model": "none"},
                                       "budget": "not-applicable"})
        ext["paths"].append({"id": "copy_all", "stage": "copy", "class": path_class, "role": "monitoring", "prescale": 1, "seeds": [],
                             "streams": ["main"], "logic": {"op": "accept"}})
    return edit


# ---- hits in a sliding window
def burst(**accidentals):
    def edit(ext: dict) -> None:
        path(ext, "hw_coincidence")["logic"] = {"op": "window-multiplicity", "minimum_multiplicity": 5, "window_s": 1e-6,
                                                "cut_variables": ["time_difference"], "accidentals": accidentals}
    return edit


# ---- the reference sw_jet has two seeds, and the analysis asks for one of them
def reference_with_two_seeds(required: bool):
    """Over all its events sw_jet keeps half, since the second random trigger has a prescale of 100. With hw_random it keeps every event."""
    def edit(ext: dict) -> None:
        ext["paths"].append({**path(ext, "hw_random"), "id": "hw_random_low", "purpose": "rates", "prescale": 100})
        for column in ext["rate_estimate"]["columns"]:
            column["stages"][0]["pattern_table"]["patterns"].append({"paths": ["hw_random_low"], "rate_hz": 0.0, "bandwidth_Bps": 0.0})
        path(ext, "sw_jet")["seeds"] = ["hw_random", "hw_random_low"]
        for column in ext["prescale_columns"]:
            column["kept_shares"] = {"sw_jet": 0.5}
        if required:
            plan(ext, "muon_orthogonal")["required_seeds"] = {"sw_jet": ["hw_random"]}
    return edit


# ---- an efficiency from simulation in a synthetic design
def simulated_efficiency(file_of_check: str):
    """The bias check uses another id than the simulated sample of the sizing; file_of_check: the file of that id."""
    def edit(ext: dict) -> None:
        ext["samples"] += [{"id": name, "origin": "synthetic", "roles": ["reference-sizing"], "file": file_ref(file)}
                           for name, file in (("simulated", "simulated.json"), ("control", file_of_check))]
        row = plan(ext, "coincidence_injection")
        del row["injection"]
        row["method"], row["sizing"]["samples"], row["bias_check"]["samples"] = "simulation", ["simulated"], ["control"]
    return edit


# ---- a measured efficiency with two bins, whose targets are 0.005 and 0.05
def measured(uncertainty: float):
    def edit(ext: dict) -> None:
        row = plan(ext, "muon_orthogonal")
        row["sizing"]["bins"].append({"bin": "turn-on", "target_sigma": 0.05, "efficiency": 0.5, "signal_probes": 1.0e4})
        row["result"] = {"value": 0.95, "uncertainty": uncertainty, "process": "signal"}
    return edit


# ---- the mean and the live fraction of the stage: 0.9 of the rate and of the bandwidth, and nothing of the cores
def live_mean(stage_id: str, name: str, limit: float, of_estimate: float = 0.9):
    """The stage is live in 0.9 of the time in the variation. Its mean there is 1.65 times the use of the first column."""
    def edit(ext: dict) -> None:
        chosen = stage(ext, stage_id)
        chosen["dead_time"] = {"model": "measured", "live_fraction_target": 0.85}
        chosen["budget"].update({name: limit, "headroom": 0.0, "averaged_over_columns": [name]})
        path(ext, "hw_random")["budget_share"] = 0.02
        for block, live in zip(blocks(ext), (of_estimate, 0.9)):
            block["live_time"] = [{"stage": stage_id, "condition_bin": b, "input_rate_hz": 2200.0, "live_fraction": live} for b in ("low", "high")]
        if stage_id != "hardware":
            stage(ext, "hardware")["dead_time"] = {"model": "none"}
    return edit


# ---- event sizes in the last stage; the stream 'main' has 1000 bytes for an event
def sizes(monitor_bytes: float, jet_bytes: float, split: bool = True):
    """monitor_bytes: size of the events of 'monitor', as stated for the stream; jet_bytes: that of the few events of sw_jet alone."""
    def edit(ext: dict) -> None:
        ext["graph"]["streams"][1]["event_size_bytes"] = monitor_bytes
        stage(ext, "software")["budget"]["bandwidth_Bps"] = 1.0e8
        for column in ext["rate_estimate"]["columns"]:
            entry = column["stages"][1]
            for row in entry["pattern_table"]["patterns"]:
                rate, both = row["rate_hz"], "stream_bandwidth_Bps" in row
                if both:
                    row["stream_bandwidth_Bps"] = {"main": 1000.0 * rate, "monitor": monitor_bytes * rate}
                    row["bandwidth_Bps"] = (1000.0 + monitor_bytes) * rate
                    if not split:
                        del row["stream_bandwidth_Bps"]
                elif row["paths"] in (["sw_muon_loose"], ["sw_jet"]):
                    row["bandwidth_Bps"] = rate * (monitor_bytes if row["paths"] == ["sw_muon_loose"] else jet_bytes)
            entry["pattern_table"]["patterns"].sort(key=lambda row: row["paths"] == ["sw_jet"])  # the few large events come last
            entry["bandwidth_Bps"] = sum(row["bandwidth_Bps"] for row in entry["pattern_table"]["patterns"] if row["paths"])
    return edit


# ---- a stage that takes every event, and a table in which some events are without its path
def lost_events(share: float, rounding: float | None = None, passed: float | None = None):
    """passed: the part of the inflow that the path has, where the table does not add up to the inflow."""
    def edit(ext: dict) -> None:
        copy_stage("event")(ext)
        stage(ext, "copy")["budget"] = {"headroom": 0.0, "rate_hz": 1000.0, "bandwidth_Bps": 1.0e6}
        if rounding:
            ext["rate_estimate"]["declared_rounding"] = rounding
        for column in rate_columns(ext):
            fed = {k: v for k, v in column["stages"][1].items() if k.startswith(("or_rate", "bandwidth"))}
            kept = {k: v * (1.0 - share if passed is None else passed) for k, v in fed.items()}
            table = {"prescale_state": "after-prescale", "patterns": [
                {"paths": ["copy_all"], "rate_hz": kept["or_rate_hz"], "bandwidth_Bps": kept["bandwidth_Bps"]},
                {"paths": [], "rate_hz": share * fed["or_rate_hz"], "bandwidth_Bps": 0.0}]}
            column["stages"].append({**kept, "stage": "copy", "pattern_table": table})
    return edit


# ---- a stage whose dead-time model is not stated
def without_dead_time(limit: float):
    def edit(ext: dict) -> None:
        live_mean("hardware", "rate_hz", limit)(ext)
        del stage(ext, "hardware")["dead_time"]
    return edit


# ---- the reference of a bootstrap has a veto of its own
def vetoed_reference(variable: str, value: float):
    """The reference asks for 10 GeV. With a veto from 5 GeV on it accepts no muon, and the veto is a condition the rules do not evaluate."""
    def edit(ext: dict) -> None:
        path(ext, "sw_muon_loose")["logic"].update(random_veto_loss=0.01, veto_self_inefficiency=0.01, veto={
            "op": "threshold", "variable": variable, "comparison": ">=", "value": value, "unit": "GeV"})
        plan(ext, "tight_bootstrap")["chain"].update(nested=False, non_nested_term={"value": 0.01, "uncertainty": 0.001})
    return edit


# ---- a coincidence with one window for each channel, and a looser one as its implied reference
def windows_by_channel(of_reference: float):
    """3 of 8 channels in 100 ns, the last one in 200 ns; the reference asks for 2 of them, with its last window as given."""
    def count(k: int, last: float) -> dict:
        widths = [1e-7] * 7 + [last]
        return {"op": "k-of-n", "k": k, "n": 8, "window_s": widths, "cut_variables": ["time_difference"],
                "accidentals": accidentals(window_s=widths), "channel_independence": independence()}

    def edit(ext: dict) -> None:
        path(ext, "hw_coincidence")["logic"] = count(3, 2e-7)
        ext["paths"].append({"id": "hw_two_channels", "stage": "hardware", "class": "time-window-multiplicity", "role": "reference",
                             "prescale": 100, "streams": ["monitor"], "budget_share": 0.01, "logic": count(2, of_reference)})
        for column in ext["rate_estimate"]["columns"]:
            column["stages"][0]["pattern_table"]["patterns"].append({"paths": ["hw_two_channels"], "rate_hz": 0.0, "bandwidth_Bps": 0.0})
        row = plan(ext, "coincidence_unbiased")
        row.update(method="orthogonal-reference", reference_path="hw_two_channels", implied_reference={"inefficiency": 0.01, "uncertainty": 0.002})
        row["sizing"]["prescale"], row["sizing"]["bins"][0]["signal_probes"] = 100, 1.0e6
        path(ext, "hw_random")["purpose"] = "rates"
    return edit


def read_range(low: float, high: float):
    return lambda ext: ext["samples"][0]["observables_read"][0].update(low=low, high=high)


def searched_range(low: float, high: float):
    return lambda ext: ext["optimization"]["search_space"][0].update(low=low, high=high)


def without_search(ext: dict) -> None:
    """No search, so nothing that could have been registered before it."""
    ext["optimization"] = {"method": "none", "optimization_samples": ["sample_a"]}
    ext["samples"].pop()
    del ext["objective"]["registration"]


EXCEEDED = {"error td4_budget_exceeded"}
# relaxation -> {design: (edit, its findings)}
CASES = {
    "the headroom of a limit on the mean": {
        "150 Hz of 170 Hz with 20 % headroom": (mean_limit(170.0, headroom=0.2), EXCEEDED),
        "150 Hz of 220 Hz with 20 % headroom": (mean_limit(220.0, headroom=0.2), set())},
    "a column in which nothing runs counts in the mean, with rate 0": {
        "mean of 90 Hz above the limit": (second_column_off(75.0), EXCEEDED),
        "mean of 99 Hz in the variation, below the 110 Hz of the other column": (second_column_off(105.0), set())},
    "a condition bin in two columns gives neither its time": {
        "bin from 5 to 15": (bin_edges(5.0, 15.0), {"unresolved td4_column_time_not_stated"}),
        "bin from 10 to 15": (bin_edges(10.0, 15.0), set())},
    "only limits of a rate or a load have a mean": {
        "latency": (averaged("latency_s"), {"error schema.any_of"}),
        "depth of a buffer": (averaged("buffer_s"), {"error schema.any_of"}),
        "rate": (averaged("rate_hz"), set())},
    "less than one thread for a core": {
        "half a thread": (threads(0.5), {"error schema.any_of"}),
        "one thread": (threads(1), set())},
    "a stage without paths has the rates of the stage before only if there is one": {
        "two stages before, no rates": (store(entry=False), {"error td4_column_missing"}),
        "two stages before, rates stated": (store(entry=True), set())},
    "a self-triggered stage keeps an unreduced sample whatever its path accepts": {
        "self-triggered channels": (copy_stage("self-trigger-channel"), {"error td8_unreduced_sample_missing"}),
        "streaming stage that takes every event": (copy_stage("event"), set())},
    "the treatment of the accidentals of a window multiplicity": {
        "left out": (burst(rate_hz=0.1), {"error td7_statement_missing"}),
        "stated": (burst(rate_hz=0.1, treatment="simulated"), set())},
    "a kept share holds for all events of a path, not for those with the required seed": {
        "required seed": (reference_with_two_seeds(required=True), set()),
        "every seed": (reference_with_two_seeds(required=False), {"error td2_prescale_larger_than_sized"})},
    "one file under two ids is one sample": {
        "file of the simulated sample": (simulated_efficiency("simulated.json"), {"error td1_bias_check_not_on_data"}),
        "file of its own": (simulated_efficiency("control.json"), set())},
    "a measured efficiency is compared with the largest target": {
        "between the targets": (measured(0.02), set()),
        "above both": (measured(0.06), {"warning td2_result_above_target"})},
    "the live fraction enters the mean of the bandwidth": {
        "1.65e6 B/s while live, 1.485e6 on the average": (live_mean("hardware", "bandwidth_Bps", 1.55e6), set()),
        "above the limit with the live fraction": (live_mean("hardware", "bandwidth_Bps", 1.45e6), EXCEEDED)},
    "the live fraction does not enter the mean of the cores": {
        "24.75 cores, 22.3 with the live fraction": (live_mean("software", "farm_cores", 23.5), EXCEEDED),
        "enough cores": (live_mean("software", "farm_cores", 26.0), set())},
    "a variation has its own live fraction": {
        "0.9 in the variation, 0.995 in the estimate": (live_mean("hardware", "rate_hz", 1600.0, of_estimate=0.995), set()),
        "above the limit in both": (live_mean("hardware", "rate_hz", 1450.0, of_estimate=0.995), EXCEEDED)},
    "a stage without a dead-time model has an unknown live fraction": {
        "above the limit while live": (without_dead_time(1600.0), {"unresolved td4_dead_time_not_stated", "unresolved td4_input_unknown"}),
        "within the limit while live": (without_dead_time(1700.0), {"unresolved td4_dead_time_not_stated"})},
    "a veto of the reference may depend on the measured variable": {
        "it does": (vetoed_reference("online_muon_pt", 5.0), {"unresolved td1_chain_not_decided"}),
        "another variable": (vetoed_reference("online_jet_et", 5.0), set())},
    "the event size of a stream is that of all its patterns": {
        "a few large events": (sizes(1000.0, 1.0e4), set()),
        "large events that change the mean": (sizes(1000.0, 1.0e5), {"warning td3_event_size_differs"})},
    "bandwidth of several streams without a split says nothing about one of them": {
        "raw data in one of two streams, not split": (sizes(5.0e4, 5.0e4, split=False), {"warning td3_stream_bandwidth_not_stated"}),
        "split": (sizes(5.0e4, 5.0e4), set())},
    "beside a path that takes every event only the declared rounding may be lost": {
        "0.5 % lost": (lost_events(0.005), {"error td3_passed_rate_differs"}),
        "0.5 % with a rounding of 1 %": (lost_events(0.005, rounding=0.01), set()),
        "nothing lost": (lost_events(0.0), set()),
        "0.5 % more than what comes in, without the path": (lost_events(0.005, passed=1.0), {"error td3_passed_rate_differs"})},
    "windows by channel that differ are not compared": {
        "a shorter window in one channel of the reference": (windows_by_channel(1e-7), {"unresolved td1_implication_not_decided"}),
        "the same windows": (windows_by_channel(2e-7), set())},
    "a range that holds nothing": {
        "read, low above high": (read_range(0.5, -1.0), {"error td13_interval_reversed"}),
        "one value was read": (read_range(0.5, 0.5), set()),
        "searched, low above high": (searched_range(30.0, 20.0), {"warning td6_search_not_stated"}),
        "searched, low below high": (searched_range(20.0, 30.0), set())},
}


class Relaxations(unittest.TestCase):
    def test_the_passing_design(self):
        self.assertEqual(findings(lambda ext: None), set())

    def test_each_design_gets_its_findings(self):
        for relaxation, designs in CASES.items():
            for name, (edit, expected) in designs.items():
                with self.subTest(relaxation=relaxation, design=name):
                    self.assertEqual(findings(edit), expected)

    def test_the_notice_names_the_registration_of_a_search_only(self):
        for edit, wanted in ((lambda ext: None, True), (without_search, False)):
            report = validate_artifact(trigger_design(lambda _doc, ext: edit(ext)))
            notices = [f.message for f in report.findings if f.code == PROJECT_CHECK]
            self.assertEqual(any("TD6" in m for m in notices), wanted, notices)
            self.assertTrue(any("TD13" in m for m in notices), notices)

    def test_the_project_check_asks_a_search_only_for_its_registration(self):
        def codes(edit) -> set:
            with tempfile.TemporaryDirectory() as folder:
                build_project(Path(folder) / "p", design=lambda _doc, ext: edit(ext))
                got = check_project(Path(folder) / "p", Path(folder) / "p" / "artifacts")
            return {f["code"].removeprefix(CODE) for d in got["designs"] for f in d["findings"] if f["severity"] in ("error", "unresolved")}
        self.assertEqual(codes(without_search), set())
        self.assertEqual(codes(lambda ext: ext["objective"].pop("registration")), {"td6_registration_missing"})

    def test_events_without_a_path_whose_prescale_is_unknown(self):
        """The path takes every event if its prescale is 1, so the table may be right. Its other rates agree with the inflow."""
        def places(share: float) -> set:
            def edit(doc: dict, ext: dict) -> None:
                lost_events(share, passed=1.0)(ext)
                path(ext, "copy_all")["prescale"] = "unknown"
                doc["unresolved_inputs"] = [f"extension.paths[{len(ext['paths']) - 1}].prescale"]
            report = validate_artifact(trigger_design(edit))
            return {(f.severity, f.code.removeprefix(CODE), f.path.rpartition(".")[2]) for f in report.findings if f.code != PROJECT_CHECK}
        marker = ("unresolved", "input_unresolved", "prescale")
        self.assertEqual(places(0.0), {marker})
        self.assertEqual(places(0.005), {marker, ("unresolved", "td3_input_unknown", "copy")})

    def test_the_project_check_opens_the_tables_of_a_variation(self):
        """The first column of the variation has its table in a file. It holds 100 Hz in the passing design, and 110 Hz are declared."""
        def codes(factor: float) -> set:
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder) / "p"

                def edit(_doc: dict, ext: dict) -> None:
                    table = rate_table()
                    for entry in table["entries"]:
                        entry["or_rate_hz"], entry["bandwidth_Bps"] = factor * entry["or_rate_hz"], factor * entry["bandwidth_Bps"]
                        for row in entry["table"]["patterns"]:
                            row["rate_hz"], row["bandwidth_Bps"] = factor * row["rate_hz"], factor * row["bandwidth_Bps"]
                            row.update({"stream_bandwidth_Bps": {k: factor * v for k, v in row["stream_bandwidth_Bps"].items()}}
                                       if "stream_bandwidth_Bps" in row else {})
                    digest = write(root / "files" / "varied_table.json", table)
                    ext["robustness"][0]["columns"][0]["stages"][1]["pattern_table"] = file_ref("varied_table.json", digest)
                build_project(root, design=edit)
                got = check_project(root, root / "artifacts")
            return {f["code"].removeprefix(CODE) for d in got["designs"] for f in d["findings"] if f["severity"] in ("error", "unresolved")}
        self.assertEqual(codes(1.1), set())
        self.assertEqual(codes(4.0), {"td3_or_rate_mismatch", "td3_bandwidth_mismatch", "td3_path_rate_mismatch", "td4_budget_exceeded"})


if __name__ == "__main__":
    unittest.main()
