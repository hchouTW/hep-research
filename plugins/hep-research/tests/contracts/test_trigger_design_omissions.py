"""trigger-design/1: what a design leaves out, does not link, repeats or only averages is never silent. CASES holds one
defect each, with the complete list of its findings (as in test_trigger_design_limits.py). EveryInputIsRead removes every
field and list item of every passing fixture and renames every string, one at a time: each change gives a finding, or the
field is in REVIEWED with the reason why no rule needs it. docs/dev/trigger-selection/rule-inputs.md has the inputs per rule."""
from __future__ import annotations

import copy
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "contracts")]
import trigger_design_fixtures as fixtures  # noqa: E402
from contracts.trigger_design import check_project  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from test_trigger_design_limits import (OPEN_SHARE, SHARE, TARGET, coincidence, every_entry, every_live_time, extension,  # noqa: E402
                                        found, muon, short)
from trigger_design_fixtures import (BOTH_COLUMNS, all_of, binding, drop, path, plan, put, rate_entry, sized_by_column,  # noqa: E402
                                     stage, threshold, trigger_design)

FAR, UNBOUND = "warning td5_variable_not_bound", "error td5_variable_not_bound"
UNDECIDED = "unresolved td1_chain_not_decided"
DEPENDENT = "error td1_reference_not_independent"
OFF_FIRES = "error td3_switched_off_path_fires"
VETO = {"op": "external", "signal": "veto counter", "cut_variables": []}
VETO_LOSSES = {"random_veto_loss": 0.01, "veto_self_inefficiency": 0.001}


def without_pattern(ext: dict, name: str = "sw_jet") -> None:
    """Take the 2 Hz pattern of sw_jet out of both tables and lower the totals."""
    for i, factor in enumerate((1.0, 2.0)):
        entry = rate_entry(ext, i)
        entry["pattern_table"]["patterns"] = [p for p in entry["pattern_table"]["patterns"] if p["paths"] != [name]]
        entry["or_rate_hz"] -= 2.0 * factor
        entry["bandwidth_Bps"] -= 2000.0 * factor


def hidden_muon_cut(ext: dict) -> None:
    """The muon paths as external triggers that state their variable, with an offline cut far below the plateau."""
    for name in ("hw_muon", "sw_muon", "sw_muon_tight"):
        path(ext, name)["logic"] = {"op": "external", "signal": "muon trigger", "cut_variables": ["online_muon_pt"]}
    plan(ext, "tight_bootstrap").update(method="orthogonal-reference", reference_path="sw_jet", sizing=copy.deepcopy(muon(ext)["sizing"]))
    path(ext, "sw_muon_loose")["role"] = "monitoring"
    binding(ext).pop("plateau_threshold")
    binding(ext)["cut"]["low"] = 12.0


def second_bin(prescale: int):
    """A second bin of the sizing by column, with this prescale in the second column."""
    def edit(ext: dict) -> None:
        rows = muon(ext)["sizing"]["bins"]
        rows.append(dict(copy.deepcopy(rows[0]), bin="second"))
        rows[1]["columns"][1]["prescale"] = prescale
    return extension(edit)


def two_sources(given: float, written: float):
    """A second hardware stage (500 Hz) beside the first (1000 and 2000 Hz), and a stage that collects both."""
    def edit(ext: dict) -> None:
        for name, after in (("second_hardware", ["front_end"]), ("collector", ["hardware", "second_hardware"])):
            ext["graph"]["stages"].append({"id": name, "kind": "hardware", "after": after, "budget": "not-applicable", "dead_time": {"model": "none"}})
        ext["paths"] += [
            {"id": "second_random", "stage": "second_hardware", "class": "periodic-random", "role": "monitoring", "prescale": 1, "streams": ["monitor"],
             "logic": {"op": "random", "rate_hz": 500.0}},
            {"id": "collected", "stage": "collector", "class": "external", "role": "monitoring", "prescale": 1, "streams": ["monitor"],
             "seeds": ["hw_random", "second_random"], "logic": {"op": "external", "signal": "both", "cut_variables": []}}]
        for i, column in enumerate(ext["rate_estimate"]["columns"]):
            for name, name_of_path, rate in (("second_hardware", "second_random", 500.0), ("collector", "collected", written + 1000.0 * i)):
                column["stages"].append({
                    "stage": name, "or_rate_hz": rate, "or_rate_uncertainty_hz": 1.0, "bandwidth_Bps": 1000.0 * rate, "bandwidth_uncertainty_Bps": 1.0,
                    "pattern_table": {"prescale_state": "after-prescale", "patterns": [
                        {"paths": [name_of_path], "rate_hz": rate, "bandwidth_Bps": 1000.0 * rate}]}})
            column["stages"][-1]["usage"] = {"input_rate_hz": given + 1000.0 * i}
    return extension(edit)


MUON, JET, RANDOM = threshold("online_muon_pt", 5.0), threshold("online_jet_et", 20.0), {"op": "random", "rate_hz": 10.0}
HIDDEN = {"op": "external", "signal": "unnamed counter"}


def behind(*stages: list, named: bool = False, sized: int = 1, stated: float | None = None, plan_id: str = "muon_orthogonal",
           logic: dict = JET):
    """late_reference, with seeds [] (or, named, every path of the last stage), is the reference of a plan and stands behind
    a chain of further stages. A stage is a list of (logic, prescale) paths, whose own seeds are []."""
    def edit(ext: dict) -> None:
        before, menus, rate = "front_end", [], 100.0
        for i, menu in enumerate([*stages, None]):
            stage_id = "late" if menu is None else f"filter_{i}"
            ext["graph"]["stages"].append({"id": stage_id, "kind": "hardware", "after": [before], "budget": "not-applicable",
                                           "dead_time": {"model": "none"}})
            before = stage_id
            if menu is None:
                rows = [{"id": "late_reference", "role": "reference", "budget_share": 0.01, "logic": copy.deepcopy(logic),
                         "seeds": list(menus[-1]) if named else []}]
            else:
                rows = [{"id": f"filter_{i}_{j}", "role": "monitoring", "logic": copy.deepcopy(cut), "prescale": prescale, "seeds": []}
                        for j, (cut, prescale) in enumerate(menu)]
                menus.append([row["id"] for row in rows])
            ext["paths"] += [{"stage": stage_id, "class": "event", "streams": ["monitor"], "prescale": 1, **row} for row in rows]
            on = [row["id"] for row in rows if row.get("prescale", 1) != 0]
            rate = 0.0 if rows and not on else rate / 10.0
            for column in ext["rate_estimate"]["columns"] if rows else []:
                column["stages"].append({
                    "stage": stage_id, "or_rate_hz": rate, "or_rate_uncertainty_hz": 1.0, "bandwidth_Bps": 1000.0 * rate, "bandwidth_uncertainty_Bps": 1.0,
                    "pattern_table": {"prescale_state": "after-prescale", "patterns": [
                        {"paths": on, "rate_hz": rate, "bandwidth_Bps": 1000.0 * rate}] if on else [{"paths": [], "rate_hz": 1.0, "bandwidth_Bps": 1000.0}]}})
        measured = plan(ext, plan_id)
        path(ext, measured["reference_path"])["role"] = "monitoring"
        measured["reference_path"] = "late_reference"
        measured["sizing"]["prescale"] = sized
        for row in measured["sizing"]["bins"]:
            row["signal_probes"] = 1.0e6 * sized
        if stated is not None:
            for column in ext["prescale_columns"]:
                column["kept_shares"] = {"late_reference": stated}
    return extension(edit)


def gate_beside_unselected(ext: dict) -> None:
    """Every hardware path and the bootstrap reference need a gate; the software stage reads the front end as well."""
    for name in ("hw_muon", "hw_coincidence", "hw_random", "sw_muon_loose"):
        gated = {"op": "external", "signal": "gate", "cut_variables": ["gate"]}
        path(ext, name)["logic"] = {"op": "and", "terms": [path(ext, name)["logic"], gated]}
    stage(ext, "software")["after"].append("front_end")
    for name in ("sw_muon_tight", "sw_muon_loose"):
        path(ext, name)["seeds"] = []


def beside_unselected(*stages: list):
    """As behind(), and unselected events of the front end reach late_reference too."""
    return all_of(behind(*stages), extension(lambda e: stage(e, "late")["after"].append("front_end")))


def random_sample_behind(fraction: float, *stages: list, **how):
    """The unreduced sample of the front end taken by late_reference, sized for the share 0.05."""
    return all_of(behind(*stages, plan_id="coincidence_unbiased", sized=20, **how), put(
        lambda e: stage(e, "front_end"), unreduced_sample={"kind": "random-trigger", "fraction": fraction, "sizing_plan": "coincidence_unbiased"}))


def categorical_conditions(ext: dict) -> None:
    """The two columns and condition bins as seasons; the triggers of the second bin are below its OR rate."""
    ext["conditions"]["variables"] = [{"name": "season", "values": ["summer", "winter"]}]
    for boxes in (ext["conditions"]["bins"], ext["prescale_columns"]):
        for box, season in zip(boxes, ("summer", "winter")):
            box["intervals"] = {"season": {"values": [season]}}
    for row, rate in zip(ext["rate_estimate"]["live_time"], (2500.0, 1500.0)):
        row["input_rate_hz"] = rate


def second_prescale_off(ext: dict) -> None:
    fixtures.two_prescales("independent-random", 50.0)(None, ext)
    ext["prescale_columns"][0]["prescales"]["sw_muon_tight"] = 0
    rate_entry(ext, 1).update(or_rate_hz=60.0, bandwidth_Bps=6.0e4, paths=[], pattern_table=copy.deepcopy(rate_entry(ext)["pattern_table"]))


def one_column(share_name: str, share: float, probes: float):
    """The reference with prescale 10 and 100 sized in the one-column form."""
    def edit(ext: dict) -> None:
        sized_by_column()(None, ext)
        sizing = muon(ext)["sizing"]
        del sizing["bins"][0]["columns"]
        sizing[share_name] = share
        sizing["bins"][0]["signal_probes"] = probes
    return extension(edit)


def stated_seed(share: float):
    """sw_jet seeded by seed_s alone, which has the seeds seed_a (prescale 1) and seed_b (100) and states the kept share 0.505
    of its own events; how many of the events of sw_jet it keeps is still open."""
    def edit(ext: dict) -> None:
        ext["paths"] += [{"id": n, "stage": "hardware", "class": "event", "role": "monitoring", "prescale": d, "seeds": seeds,
                          "logic": threshold("online_jet_et", 50.0)}
                         for n, d, seeds in (("seed_a", 1, []), ("seed_b", 100, []), ("seed_s", 1, ["seed_a", "seed_b"]))]
        path(ext, "sw_jet")["seeds"] = ["seed_s"]
        for entry in every_entry(ext, "hardware"):
            if "pattern_table" in entry:
                entry["pattern_table"]["patterns"] += fixtures.silent("seed_a", "seed_b", "seed_s")
        for column in ext["prescale_columns"]:
            column["kept_shares"] = {"seed_s": 0.505}
        sizing = muon(ext)["sizing"]
        del sizing["prescale"]
        sizing["unreduced_fraction"] = share
        sizing["bins"][0]["signal_probes"] = 1.0e6
    return extension(edit)


def same_file(ext: dict) -> None:
    ext["samples"].append(dict(copy.deepcopy(ext["samples"][0]), id="sample_c", roles=["measurement"]))


def swapped_rates(ext: dict) -> None:
    """The hardware stage gives 1 percent of its rate: less than the software stage writes."""
    for block in (ext["rate_estimate"], *ext["robustness"]):
        for column in block["columns"]:
            entry = column["stages"][0]
            for row in (entry, *entry.get("pattern_table", {}).get("patterns", [])):
                for key in ("or_rate_hz", "rate_hz", "bandwidth_Bps"):
                    if key in row:
                        row[key] *= 0.01


def score_path(ext: dict) -> dict:
    """A monitoring path that cuts on the output of a network."""
    row = {"id": "sw_score", "stage": "software", "class": "score", "role": "monitoring", "prescale": 1, "seeds": ["hw_muon"], "streams": ["monitor"],
           "logic": {"op": "score", "variable": "network_score", "comparison": ">=", "value": 0.5},
           "score": {"model": "network 1", "working_point": 0.5, "rate_stability_check": "rate against intensity"}}
    ext["paths"].append(row)
    for i in (0, 1):
        rate_entry(ext, i)["pattern_table"]["patterns"] += fixtures.silent("sw_score")
    return row


def no_limits(ext: dict) -> None:
    for item in ext["graph"]["stages"]:
        item.update(budget="not-applicable", dead_time={"model": "none"})
    ext["robustness"] = [{"id": "rate_up", "description": "all rates 10 percent higher", "must_hold": True}]


CASES = {
    # F1 and F9: seeds
    "reference in a later stage without seeds": (drop(lambda e: path(e, "sw_jet"), "seeds"), {"unresolved td0_seeds_not_stated"}),
    "physics path in a later stage without seeds": (drop(lambda e: path(e, "sw_muon"), "seeds"), {"unresolved td0_seeds_not_stated"}),
    # seeds [] behind a stage that filters: every path of that stage seeds
    "reference with seeds [] behind the menu that the measured path uses": (put(lambda e: path(e, "sw_jet"), seeds=[]), {DEPENDENT}),
    "seeds [] behind a muon stage": (behind([(MUON, 1)]), {DEPENDENT}),
    "seeds [] behind a mixed menu": (behind([(MUON, 1), (JET, 1), (RANDOM, 1)]), {DEPENDENT}),
    "seeds [] behind a mixed menu without the probed variable": (behind([(JET, 1), (RANDOM, 1)]), set()),
    "seeds [] behind a random stage": (behind([(RANDOM, 1)]), set()),
    "seeds [] behind a stage without paths": (behind([]), set()),
    "seeds [] behind an unstated cut": (behind([(HIDDEN, 1), (RANDOM, 1)]), {"unresolved td1_reference_cuts_not_stated"}),
    "seeds [] behind two filters, the first on muons": (behind([(MUON, 1)], [(RANDOM, 1)]), {DEPENDENT}),
    "seeds [] behind two filters, the second on muons": (behind([(RANDOM, 1)], [(MUON, 1), (JET, 1)]), {DEPENDENT}),
    "seeds [] behind two filters without the probed variable": (behind([(RANDOM, 1)], [(JET, 1)]), set()),
    "seeds [] behind a muon stage and a stage without paths": (behind([(MUON, 1)], []), {DEPENDENT}),
    "seeds [] behind a muon path that is switched off": (behind([(MUON, 0), (RANDOM, 1)], stated=1.0), set()),
    "seeds [] behind a switched-off path, share open": (behind([(MUON, 0), (RANDOM, 1)]), {OPEN_SHARE}),
    "seeds [] behind a stage that is switched off": (behind([(RANDOM, 0)]), {"error td2_path_switched_off"}),
    "seeds [] behind a prescaled menu, sized below the bound": (behind([(JET, 10), (RANDOM, 1)]), {OPEN_SHARE}),
    "seeds [] behind a prescaled menu, sized at the smallest share": (behind([(JET, 10), (RANDOM, 1)], sized=10), set()),
    "seeds [] behind a prescaled menu, sized above the sum": (behind([(JET, 10), (RANDOM, 20)]), {SHARE}),
    "seeds [] behind a prescaled menu, share stated": (behind([(JET, 10), (RANDOM, 1)], stated=0.5, sized=2), set()),
    "seeds [] behind a prescaled menu, stated share too large": (behind([(JET, 10), (RANDOM, 20)], stated=0.2, sized=10), {"error td2_stated_share_too_large"}),
    "seeds [] behind two prescaled stages": (behind([(RANDOM, 10)], [(JET, 2)], sized=20), set()),
    "seeds [] behind two prescaled stages, sized for one": (behind([(RANDOM, 10)], [(JET, 2)], sized=2), {SHARE}),
    "random sample with seeds [] behind a prescaled menu": (random_sample_behind(0.5, [(JET, 10), (RANDOM, 20)]), {"error td8_fraction_not_kept"}),
    "random sample with seeds [], share open": (random_sample_behind(0.1, [(JET, 10), (RANDOM, 20)]), {"unresolved td8_kept_share_not_stated"}),
    "random sample with seeds [], share certain": (random_sample_behind(0.05, [(JET, 10), (RANDOM, 20)]), set()),
    "bootstrap reference with seeds [] behind a tight filter": (behind(
        [(threshold("online_muon_pt", 30.0), 1)], plan_id="tight_bootstrap", logic=threshold("online_muon_pt", 10.0)),
        {"error td1_reference_not_looser", "error td1_chain_not_nested"}),
    "stage that does not state what feeds it": (drop(lambda e: stage(e, "hardware"), "after"), {
        "unresolved td0_stage_order_not_stated", "warning td0_stage_not_connected"}),
    "first stage beside a stage that does not state its order": (put(lambda e: stage(e, "hardware"), after=[]), {
        "unresolved td0_stage_order_not_stated", "warning td0_stage_not_connected"}),
    "stage that nothing links": (extension(lambda e: (stage(e, "front_end").update(after=[]), stage(e, "hardware").update(after=[]))),
                                 {"warning td0_stage_not_connected"}),
    "every stage states its order": (put(lambda e: stage(e, "front_end"), after=[]), set()),
    "path in a stage behind a stage without paths": (put(lambda e: path(e, "hw_muon"), seeds=[]), set()),
    "seed in a later stage": (put(lambda e: path(e, "hw_random"), seeds=["sw_muon_loose"]), {"error td0_seed_not_upstream"}),
    "seed in a stage that is not linked": (put(lambda e: stage(e, "software"), after=["front_end"]), {"error td0_seed_not_upstream"}),
    "seed two stages up": (extension(lambda e: (e["graph"]["stages"].insert(2, {
        "id": "merge", "kind": "buffer", "after": ["hardware"], "budget": "not-applicable", "dead_time": {"model": "none"}}),
        stage(e, "software").update(after=["merge"]))), set()),
    # F2: the paths of the menu and of the table
    "path of the menu that no pattern holds": (extension(without_pattern), {"error td3_table_paths_missing"}),
    "path that is switched off and in no pattern": (fixtures.switched_off("sw_jet", 0, 1), {"error td2_path_switched_off"}),
    # F3: a binding without a link
    "binding without a link to a hidden cut": (all_of(extension(hidden_muon_cut), drop(binding, "trigger_variables")),
                                               {"unresolved td5_binding_not_linked", UNBOUND}),
    "binding linked to a hidden cut": (extension(hidden_muon_cut), {"error td5_off_plateau", "warning td5_plateau_threshold_not_stated"}),
    "binding that states no trigger variable": (put(binding, trigger_variables=[]), {UNBOUND}),
    "binding to a variable no bound path cuts on": (put(binding, trigger_variables=["online_muon_pt", "other"]), {"unresolved td5_binding_not_linked"}),
    "binding whose paths cut on something else": (put(binding, paths=["hw_coincidence"]), {"unresolved td5_binding_not_linked", UNBOUND}),
    # F4: vetoes
    "veto on k-of-n without its losses": (put(coincidence, veto=VETO), {"error td7_statement_missing"}),
    "veto on k-of-n with one loss": (put(coincidence, veto=VETO, random_veto_loss=0.01), {"error td7_statement_missing"}),
    "veto on k-of-n with both losses": (put(coincidence, veto=VETO, random_veto_loss=0.01, veto_self_inefficiency=0.001), set()),
    "veto on 'random'": (put(lambda e: path(e, "sw_muon"), logic={"op": "random", "rate_hz": 1.0, "veto": VETO}), {"error td0_veto_not_allowed"}),
    "veto on 'threshold' without seeds": (put(lambda e: path(e, "hw_muon"), logic={**threshold("online_muon_pt", 20.0), "veto": VETO, **VETO_LOSSES}),
                                          {"error td0_veto_not_allowed"}),
    **{f"veto on '{op}' with seeds{end}": (put(lambda e: path(e, "sw_muon"), logic={**node, "veto": VETO, **losses}), codes) for end, losses, codes in (
        (", losses missing", {}, {"error td7_statement_missing"}), ("", VETO_LOSSES, set())) for op, node in (
        ("and", {"op": "and", "terms": [threshold("online_muon_pt", 24.0)]}), ("or", {"op": "or", "terms": [threshold("online_muon_pt", 24.0)]}),
        ("threshold", threshold("online_muon_pt", 24.0)), ("external", {"op": "external", "signal": "x", "cut_variables": ["online_muon_pt"]}),
        ("window-multiplicity", {"op": "window-multiplicity", "minimum_multiplicity": 2, "window_s": 1.0,
                                 "cut_variables": ["online_muon_pt"], "accidentals": {"rate_hz": 0.0, "treatment": "measured-off-time"}}))},
    "veto on a term of an or": (put(lambda e: path(e, "sw_jet"), logic={"op": "or", "terms": [dict(threshold("online_jet_et", 100.0), veto=VETO)]}),
                                {"error td0_veto_not_allowed"}),
    # F5: one file under two ids
    "file of a measurement sample": (extension(same_file), {"error td6_measurement_sample_used"}),
    "other file of a measurement sample": (extension(lambda e: (same_file(e), e["samples"][-1].update(file=fixtures.file_ref("other.json")))), set()),
    "samples without files": (extension(lambda e: [s.pop("file") for s in e["samples"]]), {"unresolved td6_sample_file_not_stated"}),
    "simulated sample without a file": (all_of(fixtures.simulated, lambda d, e: (d["status"].remove("provisional"), e["rate_estimate"].update(
        source_class="zero-bias", samples=["sample_b"]), e["samples"][0].pop("file"), e["samples"][0].update(roles=["optimization", "reference-sizing", "online-input"]),
        e["samples"][1]["roles"].append("rate"))), {"warning td6_sample_file_not_stated"}),
    # F6: sizing by column
    "sized by column": (sized_by_column(*BOTH_COLUMNS), set()),
    "sized by column, sigma at the target": (sized_by_column(*BOTH_COLUMNS, target=(0.95 * 0.05 / 11000.0) ** 0.5), set()),
    "sized by column, sigma above the target": (sized_by_column(*BOTH_COLUMNS, target=(0.95 * 0.05 / 11000.0) ** 0.5 * 0.999999), {TARGET}),
    "sized in one column only": (sized_by_column(("low_intensity", 10, 1.0e5)), set()),
    "sized in the other column only": (sized_by_column(("high_intensity", 100, 1.0e5)), {TARGET, "error td2_too_few_events"}),
    "sized by column, share of one column too large": (sized_by_column(("low_intensity", 10, 1.0e5), ("high_intensity", 99, 1.0e5)), {SHARE}),
    "sized by column, columns exchanged": (sized_by_column(("low_intensity", 100, 1.0e5), ("high_intensity", 10, 1.0e5)), {SHARE}),
    "sized by column, share too large in the second bin": (all_of(sized_by_column(*BOTH_COLUMNS), second_bin(99)), {SHARE}),
    "sized by column, share too large in the first bin": (all_of(sized_by_column(
        ("low_intensity", 10, 1.0e5), ("high_intensity", 99, 1.0e5)), second_bin(100)), {SHARE}),
    "sized with the averaged share": (one_column("unreduced_fraction", 0.055, 2.0e5), {SHARE}),
    "sized with the largest prescale": (one_column("prescale", 100, 2.0e5), {TARGET, "error td2_too_few_events"}),
    "sized with the smallest prescale": (one_column("prescale", 10, 1.0e5), {SHARE}),
    "sized for an absent column": (sized_by_column(("absent", 10, 1.0e5)), {"error td0_unresolved_id"}),
    "sized for a column twice": (sized_by_column(("low_intensity", 10, 1.0e5), ("low_intensity", 10, 1.0e5)), {"error td0_repeated_row"}),
    "column of a sizing without its share": (all_of(sized_by_column(*BOTH_COLUMNS), extension(
        lambda e: muon(e)["sizing"]["bins"][0]["columns"][0].pop("prescale"))), {"error td2_sizing_incomplete"}),
    "sized by column and with one share": (all_of(sized_by_column(*BOTH_COLUMNS), put(lambda e: muon(e)["sizing"], prescale=10)),
                                           {"error td2_sizing_incomplete"}),
    "sized by column and with one number of probes": (all_of(sized_by_column(*BOTH_COLUMNS), put(
        lambda e: muon(e)["sizing"]["bins"][0], signal_probes=1.0e5)), {"error td2_sizing_incomplete"}),
    "sized for a column that is switched off": (all_of(sized_by_column(*BOTH_COLUMNS), extension(
        lambda e: e["prescale_columns"][1]["prescales"].update(sw_jet=0))), {SHARE, "error td2_path_switched_off", OFF_FIRES}),
    "bin with neither probes nor columns": (extension(lambda e: muon(e)["sizing"]["bins"][0].pop("signal_probes")), {"error td2_sizing_incomplete"}),
    "background by column": (extension(lambda e: background_by_column(e, 100.0)), set()),
    "background by column, added over the columns": (extension(lambda e: background_by_column(e, 400.0)), {TARGET}),
    # statistics F7: the stated share belongs to the path that states it
    "stated share of a seed, at the certain share": (stated_seed(0.01), set()),
    "stated share of a seed, sizing at 0.5": (stated_seed(0.5), {OPEN_SHARE}),
    "stated share of a seed, sizing at 1": (stated_seed(1.0), {OPEN_SHARE}),
    # F8: input rates
    "farm input below what the hardware stage gives": (extension(lambda e: [r["usage"].update(input_rate_hz=1.0) for r in every_entry(e, "software")]),
                                                       {"warning td4_input_rate_differs"}),
    "farm input above what the hardware stage gives": (extension(lambda e: rate_entry(e)["usage"].update(input_rate_hz=1020.0)),
                                                       {"warning td4_input_rate_differs"}),
    "farm input within the rounding": (extension(lambda e: rate_entry(e)["usage"].update(input_rate_hz=1009.0)), set()),
    "dead-time input below the accepted rate": (extension(lambda e: [r.update(input_rate_hz=1.0) for r in every_live_time(e)]),
                                                {"warning td4_dead_time_rate_too_low"}),
    "dead-time input below the accepted rate of one bin": (extension(lambda e: e["rate_estimate"]["live_time"][1].update(input_rate_hz=1900.0)),
                                                           {"warning td4_dead_time_rate_too_low"}),
    "stage that gives more than it receives": (extension(swapped_rates), {"warning td4_output_above_input", "warning td4_input_rate_differs"}),
    # F10
    "tag path not named": (drop(lambda e: plan(e, "hardware_tag_and_probe"), "reference_path"), {"unresolved td1_tag_path_not_stated"}),
    "tag path prescaled": (extension(lambda e: path(e, "hw_muon").update(prescale=1000)), {SHARE}),
    # F11 and more omissions
    "no figure of merit": (drop(lambda e: e["objective"], "figure_of_merit"), {"unresolved td11_figure_of_merit_not_stated"}),
    "no aggregation of several signals": (put(lambda e: e["objective"], family="multi-signal"), {"unresolved td11_figure_of_merit_not_stated"}),
    "aggregation without its weights": (extension(lambda e: (e["objective"].update(family="multi-signal", aggregation="weighted"),
                                                           e["objective"]["signals"][0].pop("weight"))), {"unresolved td11_figure_of_merit_not_stated"}),
    "coverage per bandwidth": (extension(lambda e: (e["objective"].update(family="signal-family-coverage-per-bandwidth"),
                                                  e["objective"].pop("figure_of_merit"))), set()),
    "expected limit without its evaluator": (put(lambda e: e["objective"], figure_of_merit="expected-limit"),
                                             {"unresolved td11_figure_of_merit_not_stated", "warning td11_not_the_yield_form"}),
    "figure of merit without the live time": (put(lambda e: e["objective"], figure_of_merit="efficiency-at-budget"), {"warning td11_not_the_yield_form"}),
    "no signals": (drop(lambda e: e["objective"], "signals"), {"warning td11_signals_not_stated"}),
    "no wall-clock time": (extension(lambda e: e["conditions"]["bins"][0].pop("wall_clock_s")), {"warning td11_sum_not_stated"}),
    "no condition bins": (extension(lambda e: (e["conditions"].pop("bins"), [r.update(condition_bin=f"{r['condition_bin']}_intensity") for r in every_live_time(e)])),
                          {"warning td11_sum_not_stated"}),
    "neither input nor recorded rate": (drop(lambda e: e["objective"]["live_fraction"], "rate"), {"warning td11_sum_not_stated"}),
    "no spread inside the bins": (drop(lambda e: e["objective"]["live_fraction"], "within_bin_term"), {"warning td11_sum_not_stated"}),
    "spread inside the bins at a tenth": (put(lambda e: e["objective"]["live_fraction"], within_bin_term=0.001), set()),
    "spread inside the bins above a tenth": (put(lambda e: e["objective"]["live_fraction"], within_bin_term=0.00101),
                                             {"error td11_within_bin_term_too_large"}),
    "recorded rate needs no spread": (extension(lambda e: (e["objective"]["live_fraction"].update(rate="recorded-rate"),
                                                          e["objective"]["live_fraction"].pop("within_bin_term"))), set()),
    **{f"search without {key}": (drop(lambda e: e["optimization"], key), {"warning td6_search_not_stated"}) for key in (
        "search_space", "evaluations", "selection_rule", "pareto_file", "optimism", "flatness", "figure_of_merit_uncertainty")},
    "search variable without its limit": (extension(lambda e: e["optimization"]["search_space"][0].pop("high")), {"warning td6_search_not_stated"}),
    "Pareto file does not apply": (extension(lambda e: e["optimization"].update(pareto_file="not-applicable")), set()),
    "no extrapolation": (extension(lambda e: e["rate_estimate"].pop("extrapolation")), {"warning td3_rate_uncertainty_not_stated"}),
    "rate without its uncertainty": (extension(lambda e: rate_entry(e).pop("or_rate_uncertainty_hz")), {"warning td3_rate_uncertainty_not_stated"}),
    "bandwidth without its uncertainty": (extension(lambda e: rate_entry(e).pop("bandwidth_uncertainty_Bps")), {"warning td3_rate_uncertainty_not_stated"}),
    "reference that is written nowhere": (put(lambda e: path(e, "sw_jet"), streams=[]), {"warning td0_no_output_stream", "warning td1_reference_not_written"}),
    "physics path switched off in every column": (extension(lambda e: path(e, "sw_muon_tight").update(prescale=0)),
                                                  {"warning td1_physics_path_switched_off", OFF_FIRES}),
    "physics path switched off in one column": (extension(lambda e: e["prescale_columns"][0]["prescales"].update(sw_muon_tight=0)),
                                                {OFF_FIRES}),
    "variation without any number": (extension(no_limits), {"unresolved td4_variation_without_numbers"}),
    "variation without any number, other verdict": (extension(lambda e: (no_limits(e), e["robustness"][0].update(must_hold=False))),
                                                    {"unresolved td4_variation_without_numbers"}),
    # F12
    "nested chain, reference with another cut": (put(lambda e: path(e, "sw_muon_loose"), logic={"op": "and", "terms": [
        threshold("online_muon_pt", 10.0), threshold("online_isolation", 0.9, "1")]}), {"warning td1_chain_not_nested"}),
    "nested chain, reference with another seed": (put(lambda e: path(e, "sw_muon_loose"), seeds=["hw_muon", "hw_random"]), set()),
    "nested chain, reference that any path seeds": (put(lambda e: path(e, "sw_muon_loose"), seeds=[]), set()),
    "nested chain, measured path with another seed": (put(lambda e: path(e, "sw_muon_tight"), seeds=["hw_muon", "hw_random"]),
                                                      set()),
    "nested chain, measured path that any path seeds": (put(lambda e: path(e, "sw_muon_tight"), seeds=[]), {FAR}),
    "nested chain, both with every path": (extension(lambda e: [path(e, k).update(seeds=[]) for k in ("sw_muon_tight", "sw_muon_loose")]), {FAR}),
    "nested chain, reference cut that one of two seeds has": (extension(lambda e: (
        path(e, "sw_muon_loose").update(seeds=[], logic={"op": "and", "terms": [threshold("online_muon_pt", 10.0), {
            "op": "external", "signal": "timing", "cut_variables": ["time_difference"]}]}), path(e, "sw_muon_tight").update(seeds=[]))), {UNDECIDED, FAR}),
    "nested chain, measured path seeded by the reference": (extension(lambda e: (path(e, "sw_muon_tight").update(seeds=["sw_muon_loose"]), path(
        e, "sw_muon_loose").update(logic={"op": "and", "terms": [threshold("online_muon_pt", 10.0), HIDDEN]}))), {"unresolved td1_path_cuts_not_stated"}),
    "physics path behind a seed with unstated cuts": (extension(lambda e: (path(e, "sw_muon").update(seeds=["sw_muon_loose"]), path(
        e, "sw_muon_loose").pop("logic"), plan(e, "tight_bootstrap")["chain"].update(nested=False, non_nested_term={"value": 0.01, "uncertainty": 0.01}))),
        {"unresolved td1_path_cuts_not_stated", UNDECIDED}),
    "nested chain, unselected events reach the measured path only": (extension(lambda e: (stage(e, "software")["after"].append("front_end"), path(
        e, "sw_muon_tight").update(seeds=[]), path(e, "sw_muon_loose").update(seeds=["hw_muon", "hw_coincidence", "hw_random"]))),
        {FAR}),
    "nested chain, reference that names every path": (extension(lambda e: (path(e, "sw_muon_tight").update(seeds=[]), path(
        e, "sw_muon_loose").update(seeds=["hw_muon", "hw_coincidence", "hw_random"]))), {FAR}),
    "stage cycle behind which a path has seeds []": (extension(lambda e: (stage(e, "front_end").update(after=["idle"]), e["graph"]["stages"].append(
        dict(copy.deepcopy(stage(e, "front_end")), id="idle", kind="hardware", after=["front_end"])), path(e, "hw_random").update(seeds=[]))),
        {"error td0_cycle"}),
    "absent feeding stage of a path with seeds []": (extension(lambda e: (stage(e, "software")["after"].append("absent"), path(e, "sw_jet").update(
        seeds=[]))), {"error td0_unresolved_id"}),
    "nested chain, unselected events reach both": (extension(lambda e: (stage(e, "software")["after"].append("front_end"), [
        path(e, k).update(seeds=[]) for k in ("sw_muon_tight", "sw_muon_loose")])), {FAR}),
    "nested chain, a gate of every seed, with unselected events beside them": (extension(gate_beside_unselected), {
        UNDECIDED, "warning td1_cut_not_probed", FAR, "warning td1_shared_seed_not_measured"}),
    "nested chain, measured path behind another path of the same seed": (put(lambda e: path(e, "sw_muon_tight"), seeds=["sw_muon"]), set()),
    "reference with seeds [] behind a muon path that one column switches off": (all_of(behind([(MUON, 1), (RANDOM, 1)]), extension(
        lambda e: e["prescale_columns"][0]["prescales"].update(filter_0_0=0))), {DEPENDENT, OPEN_SHARE, OFF_FIRES}),
    "reference with seeds [] behind a muon path of unknown prescale": (lambda d, e: (d.update(unresolved_inputs=["prescale"]), behind([(MUON, "unknown"), (RANDOM, 1)])(d, e)),
                                                        {DEPENDENT, "unresolved input_unresolved", "unresolved td2_input_unknown"}),
    "seed before the stage in between": (all_of(behind([(RANDOM, 1)], [(MUON, 1)]), put(lambda e: path(e, "late_reference"), seeds=["filter_0_0"])),
                                         {"unresolved td0_seed_skips_stage"}),
    "seed before a stage without paths": (all_of(behind([(RANDOM, 1)], []), put(lambda e: path(e, "late_reference"), seeds=["filter_0_0"])), set()),
    "path that a path with seeds [] writes": (extension(lambda e: (path(e, "hw_coincidence").pop("streams"), path(e, "sw_muon").update(seeds=[]))), {FAR}),
    "seeds [] behind a filter and a stage without paths side by side": (beside_unselected([(JET, 10)]), {OPEN_SHARE}),
    "seeds [] behind a muon filter and a stage without paths side by side": (beside_unselected([(MUON, 1)]), {DEPENDENT}),
    "nested chain, reference with an upper cut": (put(lambda e: path(e, "sw_muon_loose"), logic={"op": "and", "terms": [
        threshold("online_muon_pt", 10.0), dict(threshold("online_muon_pt", 90.0), comparison="<=")]}), {"error td1_chain_not_nested"}),
    "nested chain, reference with a hidden cut": (put(lambda e: path(e, "sw_muon_loose"), logic={"op": "and", "terms": [
        threshold("online_muon_pt", 10.0), {"op": "external", "signal": "veto wall"}]}), {UNDECIDED}),
    "chain that is not nested, with its term": (extension(lambda e: (path(e, "sw_muon_loose").update(seeds=["hw_random"]), plan(e, "tight_bootstrap")[
        "chain"].update(nested=False, non_nested_term={"value": 0.01, "uncertainty": 0.01}))), set()),
    # F13
    "event fired by either object": (put(lambda e: plan(e, "hardware_tag_and_probe")["tag_and_probe"], event_fired_by="either"),
                                     {"error td1_probe_fires_event"}),
    "condition bins with a gap": (extension(lambda e: e["conditions"]["bins"][1]["intervals"]["instantaneous_intensity"].update(low=11.0)),
                                  {"error td0_condition_gap"}),
    "condition bins that overlap": (extension(lambda e: e["conditions"]["bins"][1]["intervals"]["instantaneous_intensity"].update(low=9.0)),
                                    {"error td0_condition_overlap"}),
    "weights do not inflate the fitted variance": (extension(lambda e: fitted(e, 2.4e-6)), set()),
    "weights inflate the counted variance": (extension(lambda e: fitted(e, 2.6e-6)), {TARGET}),
    # links and inputs of the same kind that the generic test showed
    "prescale in one column only": (extension(lambda e: e["prescale_columns"][0].pop("prescales")), {"warning td2_prescale_assumed"}),
    "usage without a limit": (drop(lambda e: stage(e, "hardware")["budget"], "latency_s"), {"warning td4_usage_without_limit"}),
    "rate without a limit": (drop(lambda e: stage(e, "software")["budget"], "rate_hz"), {"warning td4_usage_without_limit"}),
    "rate whose limit does not apply": (put(lambda e: stage(e, "software")["budget"], rate_hz="not-applicable"), set()),
    "farm input without a farm": (drop(lambda e: stage(e, "software")["budget"], "farm_cores"), {"warning td4_usage_without_limit"}),
    "physics path with a hidden cut": (drop(coincidence, "cut_variables"), {"unresolved td1_path_cuts_not_stated", "unresolved td5_binding_not_linked"}),
    "probed variable that the path does not cut on": (put(lambda e: path(e, "sw_muon"), probed_variables=["online_muon_pt", "online_isolation"]),
                                                      {"warning td1_probed_not_cut"}),
    "emulation without the agreement of the emulator": (put(lambda e: plan(e, "coincidence_unbiased"), method="emulation-on-unbiased"),
                                                        {"warning td1_emulator_agreement_missing"}),
    "background of one category left out": (extension(lambda e: plan(e, "hardware_tag_and_probe")["sizing"]["bins"][0].pop("background_fail")),
                                            {"error td2_sizing_incomplete"}),
    "tag and probe without a word on background": (extension(lambda e: [plan(e, "hardware_tag_and_probe")["sizing"].pop(k) for k in (
        "background_estimate", "sideband_width_ratio")] + [plan(e, "hardware_tag_and_probe")["sizing"]["bins"][0].pop(k) for k in (
            "background_pass", "background_fail")]), {"unresolved td2_background_not_stated"}),
    "weighted sample without its inflation": (extension(lambda e: muon(e)["sizing"].pop("weight_inflation")), {"warning td2_weight_inflation_not_stated"}),
    "unweighted sample without an inflation": (extension(lambda e: (e["rate_estimate"].update(source_class="zero-bias"), [
        p["sizing"].pop("weight_inflation", None) for p in e["efficiency_plan"]])), set()),
    "window of the logic and of its accidentals": (put(coincidence, window_s=2e-7), {"warning td7_window_differs"}),
    "independence test without its uncertainty": (drop(lambda e: coincidence(e)["channel_independence"]["test"], "uncertainty"),
                                                  {"warning td7_test_not_documented"}),
    "independence test without its file": (drop(lambda e: coincidence(e)["channel_independence"]["test"], "file"), {"warning td7_test_not_documented"}),
    "turn-on without the fit": (drop(lambda e: binding(e)["turn_on"], "model"), {"warning td5_turn_on_model_not_stated"}),
    "neither multiplicity nor combination": (extension(lambda e: [binding(e).pop(k) for k in ("object_multiplicity", "combination")]),
                                             {"warning td12_multiplicity_not_stated"}),
    "role that a sample does not state": (extension(lambda e: e["samples"][0]["roles"].remove("reference-sizing")), {"warning td13_sample_roles_differ"}),
    "role that no block uses": (extension(lambda e: e["samples"][1]["roles"].append("rate")), {"warning td13_sample_roles_differ"}),
    "two units for one variable": (put(lambda e: path(e, "sw_muon_loose")["logic"], unit="MeV"), {"error td0_unit_differs"}),
    "threshold without the unit of the others": (drop(lambda e: path(e, "sw_muon_loose")["logic"], "unit"), {"error td0_unit_differs"}),
    "two spellings of one variable": (extension(lambda e: path(e, "sw_jet").update(logic={"op": "external", "signal": "x", "cut_variables": ["online-muon-pt"]})),
                                      {"warning td0_variable_spelled_differently"}),
    "random trigger without its rate": (drop(lambda e: path(e, "hw_random")["logic"], "rate_hz"), {"warning td0_logic_parameter_not_stated"}),
    "external trigger without its signal": (put(lambda e: path(e, "sw_jet"), logic={"op": "external", "cut_variables": []}),
                                            {"warning td0_logic_parameter_not_stated"}),
    "window multiplicity without its window": (put(lambda e: path(e, "sw_jet"), logic={
        "op": "window-multiplicity", "minimum_multiplicity": 2, "cut_variables": [],
        "accidentals": {"rate_hz": 0.0, "treatment": "measured-off-time"}}), {"warning td0_logic_parameter_not_stated"}),
    "window multiplicity without its accidentals": (put(lambda e: path(e, "sw_jet"), logic={
        "op": "window-multiplicity", "minimum_multiplicity": 2, "window_s": 1.0, "cut_variables": []}), {"error td7_statement_missing"}),
    "terms that do not match n": (put(coincidence, terms=[threshold("time_difference", 1.0, "s")] * 3), {"warning td0_terms_incomplete"}),
    "coincidence of one signal": (all_of(fixtures.veto, extension(lambda e: coincidence(e)["terms"].pop())), {"warning td0_terms_incomplete"}),
    "veto of a majority": (all_of(fixtures.veto, extension(lambda e: coincidence(e).update(terms=[{
        "op": "k-of-n", "k": 2, "n": 4, "cut_variables": ["time_difference"], "accidentals": fixtures.accidentals(),
        "channel_independence": fixtures.independence()}]))), set()),
    "reference that is written through another path only": (drop(lambda e: path(e, "hw_random"), "streams"), {"warning td1_reference_not_written"}),
    "score path without its model": (extension(lambda e: score_path(e).pop("score")), {"warning td0_logic_parameter_not_stated"}),
    "score path without its working point": (extension(lambda e: score_path(e)["score"].pop("working_point")), {"warning td0_logic_parameter_not_stated"}),
    "score path without its rate stability": (extension(lambda e: score_path(e)["score"].pop("rate_stability_check")),
                                              {"warning td0_logic_parameter_not_stated"}),
    "score path that is complete": (extension(score_path), set()),
    "score cut that is not the working point": (extension(lambda e: score_path(e)["score"].update(working_point=0.6)), {"warning td0_working_point_differs"}),
    "path rate without its uncertainty": (extension(lambda e: rate_entry(e)["paths"][0].pop("uncertainty_hz")), {"warning td3_rate_uncertainty_not_stated"}),
    "unique rate without its uncertainty": (extension(lambda e: rate_entry(e)["paths"][0].pop("unique_uncertainty_hz")),
                                            {"warning td3_rate_uncertainty_not_stated"}),
    "online agreement without its file": (extension(lambda e: e["online_inputs"]["emulator_agreement"][0].pop("file")), {"warning online_inputs_not_stated"}),
    "online agreement of something no trigger uses": (extension(lambda e: e["online_inputs"]["data_model_agreement"][0].update(input="other")),
                                                      {"warning online_input_not_linked"}),
    "online agreement of a stage input": (extension(lambda e: e["online_inputs"]["data_model_agreement"][0].update(input="muon segments")), set()),
    "flatness without a value": (extension(lambda e: e["optimization"]["flatness"].pop("value")), {"warning td6_search_not_stated"}),
    "interval with a value the variable has not": (extension(lambda e: (e["conditions"]["variables"].append({"name": "season", "values": ["summer"]}),
        e["conditions"]["bins"][0]["intervals"].update(season={"values": ["summer", "winter"]}))), {"error td0_condition_interval"}),
    "first stage in software, streaming or not": (extension(lambda e: stage(e, "front_end").update(kind="software")), {"warning td8_streaming_not_stated"}),
    "first stage in software, not streaming": (extension(lambda e: (stage(e, "front_end").update(kind="software", streaming=False))), set()),
    "binding that names no path": (put(binding, paths=[]), {"error schema.any_of"}),
    **{f"repeated {name}": (extension(lambda e, edit=edit: edit(e)), {"error td0_repeated_item"}) for name, edit in {
        "seed": lambda e: path(e, "sw_jet")["seeds"].append("hw_random"), "feeding stage": lambda e: stage(e, "software")["after"].append("hardware"),
        "cut variable": lambda e: coincidence(e)["cut_variables"].append("time_difference"),
        "sample": lambda e: e["rate_estimate"]["samples"].append("sample_a"), "stream": lambda e: path(e, "sw_jet")["streams"].append("monitor")}.items()},
    "free-form list with repeats": (extension(lambda e: e.update(experiment_fields={"synthetic:x": ["a", "a"]})), set()),
    "coincidence of a signal with itself": (all_of(fixtures.veto, extension(lambda e: coincidence(e).update(terms=[coincidence(e)["terms"][0]] * 2))),
                                            {"warning td0_terms_incomplete"}),
    "path rate of a variation above its OR rate": (extension(lambda e: e["robustness"][0]["columns"][0]["stages"][1]["paths"][0].update(rate_hz=111.0)),
                                                   {"error td3_path_rate_mismatch"}),
    "path rate of a variation at its OR rate": (extension(lambda e: e["robustness"][0]["columns"][0]["stages"][1]["paths"][0].update(rate_hz=110.0)), set()),
    "unique rate of a variation above the path rate": (extension(lambda e: e["robustness"][0]["columns"][0]["stages"][1]["paths"][0].update(
        unique_rate_hz=100.0)), {"error td3_path_rate_mismatch"}),
    # the boundaries of the conditions above
    "binding variable spelled in two ways": (extension(lambda e: binding(e)["trigger_variables"].append("online-muon-pt")),
                                             {"warning td0_variable_spelled_differently", "unresolved td5_binding_not_linked"}),
    "chain variable spelled in another way": (extension(lambda e: plan(e, "tight_bootstrap")["chain"].update(variable="online-muon-pt")),
                                              {"warning td0_variable_spelled_differently", "error td1_reference_not_looser"}),
    "probed variable spelled in two ways": (extension(lambda e: path(e, "sw_muon")["probed_variables"].append("online-muon-pt")),
                                            {"warning td0_variable_spelled_differently", "warning td1_probed_not_cut"}),
    "path of the class score without a score block": (put(lambda e: path(e, "sw_jet"), **{"class": "score"}), {"warning td0_logic_parameter_not_stated"}),
    "two terms of eight channels": (put(coincidence, terms=[{"op": "external", "signal": x, "cut_variables": ["time_difference"]} for x in "AB"]),
                                    {"warning td0_terms_incomplete"}),
    "weighted rates in one column": (extension(lambda e: (e["rate_estimate"].update(source_class="unbiased-stream"), e["rate_estimate"]["columns"][0].update(
        source_class="enhanced-bias-weighted"), muon(e)["sizing"].pop("weight_inflation"))), {"warning td2_weight_inflation_not_stated"}),
    "farm cores as the only limit of the processing time": (drop(lambda e: stage(e, "software")["budget"], "cpu_s_per_event"), set()),
    "variation with targets only": (extension(lambda e: ([e["robustness"][0].pop(k) for k in ("columns", "live_time")], e["robustness"][0].update(
        must_hold=False))), {"warning td4_variation_not_complete"}),
    "categories of the search left out": (extension(lambda e: e["optimization"]["search_space"].append({"name": "isolation", "kind": "categorical"})),
                                          {"warning td6_search_not_stated"}),
    "uncertainty of the figure of merit is zero": (extension(lambda e: (e["optimization"].update(figure_of_merit_uncertainty=0.0), e["objective"][
        "live_fraction"].update(within_bin_term=0.0))), set()),
    "validity of the accidentals unknown": (lambda d, e: (d.update(unresolved_inputs=["validity_variable"]), coincidence(e)["accidentals"].update(
        validity_variable="unknown")), {"warning input_unresolved", "warning td7_input_unknown"}),
    "window of the accidentals unknown": (lambda d, e: (d.update(unresolved_inputs=["window_s"]), coincidence(e)["accidentals"].update(window_s="unknown")),
                                          {"warning input_unresolved"}),
    "large spread in the bins with the recorded rate": (extension(lambda e: e["objective"]["live_fraction"].update(rate="recorded-rate", within_bin_term=0.01)), set()),
    "combination without the number of objects": (extension(lambda e: binding(e).pop("object_multiplicity")), set()),
    "bin of a sizing by column without columns": (all_of(sized_by_column(*BOTH_COLUMNS), second_bin(100), extension(
        lambda e: muon(e)["sizing"]["bins"][1].pop("columns"))), {"error td2_sizing_incomplete"}),
    "known background without its counts": (extension(lambda e: muon(e)["sizing"].update(background_estimate="known")), {"error td2_sizing_incomplete"}),
    "sized with a stated share above the possible one": (extension(lambda e: ([c.update(kept_shares={"sw_muon_loose": 0.5}) for c in e[
        "prescale_columns"]], plan(e, "tight_bootstrap")["sizing"].update(prescale=2))), {"error td2_stated_share_too_large", SHARE}),
    "raw rate of a path that the column switches off": (extension(second_prescale_off), set()),
    "input between the largest source and their sum": (two_sources(1200.0, 1200.0), set()),
    "input above the sum of the sources": (two_sources(1600.0, 1200.0), {"warning td4_input_rate_differs"}),
    "input below the largest source": (two_sources(900.0, 900.0), {"warning td4_input_rate_differs"}),
    "output above the sum of the sources": (two_sources(1200.0, 1600.0), {"warning td4_output_above_input"}),
    "dead-time rate of another season": (extension(categorical_conditions), {"warning td4_dead_time_rate_too_low"}),
    "one of two followed variables is cut on": (extension(lambda e: binding(e).update(variable="online_muon_pt", trigger_variables=["online_extra"])),
                                                {"unresolved td5_binding_not_linked"}),
    "probed variable that only the seed cuts on": (extension(lambda e: path(e, "sw_muon").update(
        logic={"op": "external", "signal": "confirmation", "cut_variables": []})), set()),
    "physics path whose only seed is switched off": (extension(lambda e: (path(e, "sw_muon").update(seeds=["hw_random"]), [c["prescales"].update(
        hw_random=0) for c in e["prescale_columns"]])), {"warning td1_physics_path_switched_off", "error td2_path_switched_off", OFF_FIRES}),
    "measurement sample without its file": (extension(lambda e: e["samples"].append({"id": "sample_c", "origin": "data", "roles": ["measurement"]})),
                                            {"unresolved td6_sample_file_not_stated"}),
    "one term for all channels": (put(coincidence, terms=[threshold("time_difference", 1.0, "s")]), set()),
    "online inputs without the emulator": (extension(lambda e: e["online_inputs"].pop("emulator_agreement")), {"warning online_inputs_not_stated"}),
    "online input without its sample": (extension(lambda e: e["online_inputs"]["data_model_agreement"][0].pop("sample")),
                                        {"warning online_inputs_not_stated", "warning td13_sample_roles_differ"}),
}


def background_by_column(ext: dict, background: float) -> None:
    """The tag-and-probe plan with 5000 probes and background/2 per category in each of the two columns: the numbers of the
    one-column form are the sums."""
    row = plan(ext, "hardware_tag_and_probe")["sizing"]["bins"][0]
    del plan(ext, "hardware_tag_and_probe")["sizing"]["prescale"], row["signal_probes"], row["background_pass"], row["background_fail"]
    row["columns"] = [{"column": c["id"], "prescale": 1, "signal_probes": 5000.0, "background_pass": background, "background_fail": background}
                      for c in ext["prescale_columns"]]


def fitted(ext: dict, variance: float) -> None:
    """A fitted background without counts, weights N/N_eff = 2: sigma^2 = 2 x 4.75e-6 + variance against 0.00346^2 = 1.197e-5."""
    sizing = plan(ext, "hardware_tag_and_probe")["sizing"]
    del sizing["sideband_width_ratio"]
    sizing.update(background_estimate="fitted", weight_inflation=2.0)
    sizing["bins"][0].update(target_sigma=0.00346, background_pass=0.0, background_fail=0.0, fitted_background_variance=variance)


class Omissions(unittest.TestCase):
    def test_each_case_gives_exactly_its_findings(self):
        for name, (edit, expected) in CASES.items():
            with self.subTest(case=name):
                self.assertEqual(found(trigger_design(edit)), expected)

    def test_no_seed_and_every_seed_of_the_stage_before_are_the_same(self):
        for menu in ([(MUON, 1)], [(MUON, 1), (RANDOM, 1)], [(JET, 1), (RANDOM, 1)], [(HIDDEN, 1), (RANDOM, 1)], [(MUON, 0), (RANDOM, 1)],
                     [(JET, 10), (RANDOM, 1)], [(JET, 10), (RANDOM, 20)], [(RANDOM, 0), (JET, 0)]):
            for how in ({}, {"sized": 10}, {"stated": 0.1}, {"plan_id": "tight_bootstrap", "logic": MUON}):
                with self.subTest(menu=menu, how=how):
                    self.assertEqual(found(trigger_design(behind(menu, **how))), found(trigger_design(behind(menu, named=True, **how))))

    def test_a_physics_path_reports_its_unstated_cuts_once(self):
        doc = trigger_design(put(lambda e: path(e, "hw_muon"), logic=HIDDEN))
        self.assertEqual([f.path for f in validate_artifact(doc).findings if f.code.endswith("path_cuts_not_stated")], ["$.extension.paths.hw_muon"])

    def test_filters_before_the_reference_under_illustrative(self):
        for name, (edit, expected) in CASES.items():
            if name.startswith(("seeds []", "random sample with", "bootstrap reference with")):
                with self.subTest(case=name):
                    got = found(trigger_design(all_of(edit, fixtures.relaxed())))
                    self.assertLessEqual({f"warning {f.split()[1]}" for f in expected}, got)
                    self.assertFalse([f for f in got if not f.startswith("warning")])

    def test_unresolved_becomes_a_warning_under_illustrative(self):
        for name, (edit, expected) in CASES.items():
            codes = {f.split()[1] for f in expected if f.startswith("unresolved")}
            if codes and not any(f.startswith("error") for f in expected):
                with self.subTest(case=name):
                    got = found(trigger_design(all_of(edit, fixtures.relaxed())))
                    self.assertLessEqual({f"warning {c}" for c in codes if not c.startswith("td6")}, got)
                    self.assertEqual({f for f in got if not f.startswith("warning")}, set())


def table_menu(ext: dict) -> None:
    """A path sw_new that the rate-table file does not know."""
    ext["paths"].append(dict(copy.deepcopy(path(ext, "sw_muon")), id="sw_new", role="monitoring"))


def illustrative_with_evidence(doc: dict, ext: dict) -> None:
    fixtures.relaxed()(doc, ext)


PROJECT = {  # case -> (arguments of build_project, all findings; None: no reminder of a specification)
    "path that the rate-table file does not hold": ({"design": extension(table_menu)}, {"error td3_table_other_menu"}),
    "path that the rate-table file holds alone": ({"table": lambda t: (t["paths"].update(sw_old=["main"]), [e["prescales"].update(sw_old=1) for e in t[
        "entries"]])}, {"error td3_table_other_menu"}),
    "path that the column switches off and the file does not hold": ({"design": extension(lambda e: (table_menu(e), path(e, "sw_new").update(prescale=0)))}, set()),
    "path of another stage in the rate-table file": ({"table": lambda t: (t["paths"].update(hw_muon=[]), [e["prescales"].update(hw_muon=1) for e in t[
        "entries"]])}, {"error td3_table_other_menu"}),
    "streams of the rate-table file": ({"table": lambda t: t["paths"].update(sw_jet=["main"])}, {"error td3_table_other_menu"}),
    "samples of the rate-table file": ({"table": lambda t: t.update(samples=["sample_b"])}, {"warning td3_table_other_samples"}),
    "rate-table file without samples": ({"table": lambda t: t.pop("samples")}, {"warning td3_table_other_samples"}),
    "plan named without its design": ({"spec": lambda s: (s["extension"].pop("trigger_design_ref"), s.update(inputs=[]))},
                                      {"error spec_design_not_named", "warning td13_no_specification"}),
    "specification that names no design and no plan": ({"spec": lambda s: (s["extension"].pop("trigger_design_ref"), s.update(inputs=[]), s["extension"][
        "corrections"][0].pop("trigger_plan_ref"))}, {"warning td13_no_specification"}),
    "exposure record unknown": ({"design": lambda d, e: (d.update(unresolved_inputs=["exposure_record"]), e.update(exposure_record="unknown"))},
                                {"unresolved input_unresolved", "unresolved td13_input_unknown", "error lineage.exposure_unchecked",
                                 "unresolved dependency.source_unresolved"}),
    "blinding unknown": ({"spec": lambda s: (s.update(unresolved_inputs=["blinding"]), s["extension"].update(blinding="unknown"))}, {"unresolved td13_input_unknown"}),
    "specification without its type": ({"spec": lambda s: s.pop("artifact_type")}, {"warning td13_no_specification"}),
    "illustrative design without a specification": ({"design": illustrative_with_evidence, "spec": lambda s: s.pop("artifact_type")}, None),
}


class ProjectOmissions(unittest.TestCase):
    def test_each_case_gives_exactly_its_findings(self):
        for name, (edits, expected) in PROJECT.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as folder:
                root = Path(folder) / "project"
                fixtures.build_project(root, **edits)
                report = check_project(root, root / "artifacts")
                got = {f"{f['severity']} {short(f['code'])}" for f in [*report["findings"], *(f for d in report["designs"] for f in d["findings"])]}
                if expected is None:
                    self.assertNotIn("warning td13_no_specification", got)
                else:
                    self.assertEqual(got, expected)


class SpecBinding(unittest.TestCase):
    """The binding of a measurement-spec, one defect each; the bound specification itself passes."""
    DEFECTS = {
        "plan without the capability": (lambda d, e: (d.update(required_capabilities=[]), e.pop("trigger_design_ref"), d.update(inputs=[])),
                                        {"trigger_design_capability_missing", "trigger_design_ref_missing"}),
        "design without the capability": (lambda d, e: d.update(required_capabilities=[]), {"trigger_design_capability_missing"}),
        "plan without a design": (lambda d, e: (e.pop("trigger_design_ref"), d.update(inputs=[])), {"trigger_design_ref_missing"}),
        "design without its hash": (lambda d, e: d["inputs"][0].pop("sha256"), {"trigger_design_input_missing"}),
        "design of another type": (lambda d, e: d["inputs"][0].pop("artifact_type"), {"trigger_design_input_missing"}),
        "design not in the inputs": (lambda d, e: d.update(inputs=[]), {"trigger_design_input_missing"}),
        "no trigger efficiency": (lambda d, e: e["corrections"].pop(0), {"trigger_plan_ref_missing"}),
        "trigger efficiency without its plan": (lambda d, e: e["corrections"][0].pop("trigger_plan_ref"), {"trigger_plan_ref_missing"}),
        "plan of another correction": (lambda d, e: (e["corrections"][0].pop("trigger_plan_ref"),
                                                     e["corrections"][1].update(trigger_plan_ref="muon_orthogonal")), {"trigger_plan_ref_missing"}),
        "design that is no reference": (lambda d, e: e.update(trigger_design_ref=""), {"bad_trigger_design_ref", "trigger_design_input_missing"}),
    }

    def test_each_defect_gives_only_its_codes(self):
        from make_fixtures import measurement_bound
        self.assertEqual({f.code for f in validate_artifact(measurement_bound()).errors}, set())
        for name, (edit, expected) in self.DEFECTS.items():
            with self.subTest(case=name):
                got = {f.code.removeprefix("measurement.") for f in validate_artifact(measurement_bound(edit)).errors}
                self.assertEqual(got, expected)


# ---- every input is read, or somebody has decided that none is needed
FREE_TEXT = "text for the reader; no rule can compare it"
LABEL = "a name that nothing else in the design refers to"
EMPTIED = "a list that is stated and shorter is another statement, which no rule can tell from an error"
IGNORED = "display or free-form field that is never read, as its schema comment says"
SAME = "the field repeats what holds without it: the range of the variable, or the default its schema comment states"
FROM_TABLE = "an extra row; the recomputed pattern table gives the rate, and a stated row is compared with it"
UNCERTAIN = "a variation is a stated shift of the rate estimate, whose uncertainties are required"
REVIEWED = {  # edit (a regular expression for the whole name) -> why no finding is needed
    # the text and the labels
    r"renamed .*\.(method|both_fired_rule|what|where|tag|probe|assumption|signal|event_content|form|statistic|description|selection_rule|"
    r"trigger_matching|online_resolution|delta_plateau_reason|independence_assumption|rate_stability_check|model)": FREE_TEXT,
    r"renamed (existing_menu\.name|optimization\.selection_rule|optimization\.search_space\.[^.]+\.(name|values\..*))": FREE_TEXT,
    r"renamed graph\.stages\.hardware\.inputs\.muon segments\.name": LABEL,
    r"(renamed|without) .*\.unit": "a label: one unit per variable is required where two thresholds share the variable",
    r"renamed efficiency_plan\..*\.bin|renamed offline_binding\..*\.bins\.[^.]+\.bin": LABEL,
    r"renamed efficiency_plan\.(coincidence_unbiased|coincidence_simulation|hardware_tag_and_probe|tight_bootstrap|tight_from_looser)\.id":
        "only a stage's sizing_plan and a measurement-spec name a plan; both references are resolved",
    r"renamed (offline_binding|robustness|objective\.signals)\.[^.]+\.id|renamed robustness\..*\.name": LABEL,
    r"renamed offline_binding\.[^.]+\.variable": "the offline name; the link to the trigger is trigger_variables, which is compared with the cuts",
    r"renamed paths\.sw_(jet|score)\..*(variable|cut_variables\.hit_count)":
        "any variable but the probed ones is as good for a path that no plan measures; two spellings of one name are a warning",
    r"renamed samples\.[^.]+\.(observables_read\.[^.]+\.variable|regions_read\..*)":
        "only the measurement-spec names the blinded variables and regions; the project check compares the two",
    r"renamed .*\.ref": "a file name; the project check opens every file the design names",
    r"renamed (efficiency_plan\.[^.]+\.result\.process|optimization\.method_description)": FREE_TEXT,
    r"renamed paths\.[^.]+\.subsystems\.[^.]+": "a detector part is compared by its name only; the design has no list of all parts",
    # what is never read
    r"(renamed|without) .*\.verdict|(renamed|without|renamed key) experiment_fields.*|without .*overlap_matrix.*": IGNORED,
    r"without graph\.streams\.[^.]+\.event_size_bytes": "the bandwidths are stated and recomputed directly",
    r"without graph\.stages\.hardware\.inputs.*": "descriptive; an online agreement of an input that is not listed is a warning",
    # defaults and statements that hold without the field
    r"without .*\.intervals\.(instantaneous_intensity\.(low|high)|season)": SAME,
    r"without (rate_estimate|robustness\..*)\.columns\.[^.]+\.source_class|without rate_estimate\.declared_rounding": SAME,
    r"without paths\.hw_random\.purpose": SAME,
    r"without prescale_columns\.[^.]+\.prescales\.[^.]+": "the path's own prescale holds in a column that gives none",
    r"without efficiency_plan\.(coincidence_simulation|tight_from_looser)": "a second plan of a path that another plan measures",
    r"without efficiency_plan\.[^.]+\.result": "an efficiency that is planned has no value yet",
    r"without offline_binding\.muon_pt\.delta_plateau": "the default is the stricter value",
    r"without offline_binding\.[^.]+\.paths": SAME,
    r"without prescale_columns\.[^.]+\.kept_shares.*": "the share of a path with one seed follows from the prescales; with several it is unresolved",
    r"without graph\.stages\.software\.streaming": "a stage behind another reads what that one accepted; a first software stage gets a warning",
    r"without graph\.stages\.software\.budget\.cpu_s_per_event": "farm_cores limits the same usage",
    r"without paths\.hw_coincidence\.logic\.window_s": "accidentals.window_s is required, and compared when both are given",
    r"without offline_binding\.muon_pt\.object_multiplicity": "the combination is judged when it is stated; without both a warning",
    r"without offline_binding\.muon_pt\.plateau_end": "needed when the trigger cuts from both sides, then unresolved",
    r"without (offline_binding\.muon_pt\.trigger_matching|optimization\.flatness\.description)": FREE_TEXT,
    r"without objective\.(signals\.signal\.weight|evaluator)": "needed for the weighted aggregation or the expected limit, then unresolved",
    r"without efficiency_plan\.[^.]+\.sizing\..*\.required_reference_events": "an extra demand; the target sigma decides",
    r"without efficiency_plan\.coincidence_unbiased\.combination": "a plan measures its path as a whole unless it states factors",
    r"without paths\.sw_score\.logic.*": "nothing measures or uses this monitoring path; as a seed or a reference it would be unresolved",
    # lists that are shorter
    r"without paths\.[^.]+\.seeds\.[^.]+": EMPTIED,
    r"without paths\.hw_coincidence\.logic\.terms\..*\.cut_variables\.time_difference": EMPTIED,
    r"without samples\.[^.]+\.(observables_read|regions_read)\.[^.]+": EMPTIED,
    r"without samples\.[^.]+\.observables_read\.cos_theta\.low": "no limit reads as the whole range, the stricter statement",
    r"without optimization\.search_space\.isolation(\.values\..*)?": EMPTIED,
    r"without .*\.stages\.hardware\.bandwidth_taken_from_existing_Bps": "no new path runs in the hardware stage",
    r"without existing_menu\.paths\.sw_muon": "the path then counts as new, and the unique rate of a new path is required",
    r"without offline_binding\.muon_pt(_tight)?\.turn_on\.bins\.(central|forward|all)(\.curve\.1)?": "no other field names the bins or the points of the fit",
    r"without efficiency_plan\.muon_orthogonal\.sizing\.bins\.all\.columns\.high_intensity": "fewer probes are counted: the stricter sizing",
    r"without robustness\.rate_up\.targets.*": "a variation may test budgets alone; one without any number is unresolved",
    # rows of the rates
    r"without .*\.stages\.software\.paths(\.sw_muon(_tight|_loose)?(\.unique_rate_hz)?)?": FROM_TABLE,
    r"without .*\.stages\.software\.paths\.[^.]+\.bandwidth_Bps": IGNORED,
    r"without .*\.patterns\.none": "rejected events add nothing to a total",
    r"without robustness\..*uncertainty_(hz|Bps)": UNCERTAIN,
}


def label(item, index: int) -> str:
    """The name of a list item in a path: its own key, the string itself, or its number."""
    if isinstance(item, dict):
        if "paths" in item and "rate_hz" in item:
            return "+".join(item["paths"]) or "none"
        return str(next((item[k] for k in ("id", "column", "stage", "path", "name", "bin", "input", "variable") if k in item), index))
    return item if isinstance(item, str) else str(index)


def places(value, keys: tuple = (), name: tuple = ()):
    """(keys, readable path) of every field and list item below value."""
    rows = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    for key, item in rows:
        here = (*keys, key), (*name, key if isinstance(value, dict) else label(item, key))
        yield here[0], ".".join(map(str, here[1])), item
        yield from places(item, *here)


def changed(doc: dict, keys: tuple, replacement: str | None) -> dict:
    """A copy of doc with the field or item removed (replacement None), its string replaced or its key renamed ('key:<name>')."""
    out = copy.deepcopy(doc)
    table = out
    for key in keys[:-1]:
        table = table[key]
    if replacement is None:
        del table[keys[-1]]
    elif replacement.startswith("key:"):
        table[replacement[4:]] = table.pop(keys[-1])
    else:
        table[keys[-1]] = replacement
    return out


def edits_of(extension_: dict):
    """(name of the edit, keys, replacement): every removal, every string replaced, every key of a free table renamed."""
    for keys, name, item in places(extension_):
        yield f"without {name}", keys, None
        if isinstance(item, str):
            yield f"renamed {name}", keys, "another_name"
        if len(keys) > 1 and keys[-2] in ("prescales", "kept_shares", "intervals", "stream_bandwidth_Bps", "experiment_fields"):
            yield f"renamed key {name}", keys, "key:another_name"


def seen(doc: dict) -> set:
    return {(f.severity, f.code, f.path, f.message) for f in validate_artifact(doc).findings}


def reviewed(name: str) -> list:
    return [pattern for pattern in REVIEWED if re.fullmatch(pattern, name)]


class EveryInputIsRead(unittest.TestCase):
    def test_every_field_of_the_schema_is_in_a_passing_fixture(self):
        """Otherwise the removal test below would not reach it."""
        schema = json.loads((ROOT / "contracts" / "schemas" / "ext_trigger_design.json").read_text(encoding="utf-8"))
        used, left = set(), set()

        def fields(node, name: str, visit) -> None:
            for key, item in node.get("properties", {}).items():
                visit(name, key)
                fields(item, f"{name}.{key}", visit)
            for item in (*node.get("anyOf", []), *(node[k] for k in ("items", "additionalProperties") if isinstance(node.get(k), dict))):
                fields(item, name, visit)

        def walk(value, node: dict, name: str) -> None:
            while "$ref" in node:
                name = node["$ref"].rsplit("/", 1)[-1]
                if name not in schema["$defs"]:
                    return
                node = schema["$defs"][name]
            for item in node.get("anyOf", []):
                walk(value, item, name)
            for key, item in value.items() if isinstance(value, dict) else ():
                if key in node.get("properties", {}):
                    used.add((name, key))
                    walk(item, node["properties"][key], f"{name}.{key}")
                elif isinstance(node.get("additionalProperties"), dict):
                    walk(item, node["additionalProperties"], name)
            for item in value if isinstance(value, list) else ():
                walk(item, node.get("items", {}), name)
        for doc in fixtures.VALID.values():
            walk(doc["extension"], schema, "design")
        for name, node in {**schema["$defs"], "design": schema}.items():
            fields(node, name, lambda where, key: left.add((where, key)))
        self.assertEqual({x for x in left - used if x[1] not in ("notes", "evidence_ids")}, set())

    def test_every_change_gives_a_finding_or_is_reviewed(self):
        """Every passing fixture and every edit. What single-file validation does not see is tried in the project check, for
        the design whose files exist. A pattern of REVIEWED that no edit needs is out of date."""
        silent: dict = {}  # edit -> the first fixture in which nothing is found
        for fixture, doc in fixtures.VALID.items():
            before = seen(doc)
            for name, keys, replacement in edits_of(doc["extension"]):
                if name not in silent and not seen(dict(doc, extension=changed(doc["extension"], keys, replacement))) - before:
                    silent[name] = fixture
        with tempfile.TemporaryDirectory() as folder:  # the first fixture is the design of the project
            root = Path(folder) / "project"
            fixtures.build_project(root)
            design = json.loads((root / "artifacts" / "trigger_design.json").read_text(encoding="utf-8"))["extension"]
            for name, keys, replacement in list(edits_of(design)):
                if name in silent or name.partition(" ")[2].split(".")[-1] in ("ref", "sha256"):
                    fixtures.build_project(root, design=lambda _d, e: (e.update(changed(design, keys, replacement)), [e.pop(k) for k in set(e) - set(
                        changed(design, keys, replacement))]))
                    if any(d["findings"] for d in check_project(root, root / "artifacts")["designs"]):
                        silent.pop(name, None)
        used = set()
        for name in sorted(silent):
            used |= set(reviewed(name))
            with self.subTest(edit=name, fixture=silent[name]):
                self.assertTrue(reviewed(name))
        self.assertEqual(set(REVIEWED) - used, set())


if __name__ == "__main__":
    unittest.main()
