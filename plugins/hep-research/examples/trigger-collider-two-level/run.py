#!/usr/bin/env python3
"""Joint design of a two-level collider trigger and an offline selection. SYNTHETIC: every number is invented, no experiment is described.

The story, in the order of the code:
1. Events. Online quantity = offline quantity + Gaussian noise; the noise of the missing energy (met) grows as the square root of the pileup.
2. The first level (L1): of three menus, the loosest one that keeps the rate budget in three pileup columns.
3. The turn-on of the two software thresholds that the offline cuts depend on, fitted to calibration events.
4. The search. Joint: software thresholds and offline cuts together, for the mean significance of two signals. Sequential: first the thresholds
   with the largest mean efficiency for signal events in the loosest offline acceptance, then the best offline cuts behind them. Both get the same
   events, thresholds, cuts and budgets, and all final cuts obey the plateau rule. The first sequential step does not know that rule.
5. The gain of the joint design on events that chose neither, with its paired uncertainty; and again for other first sequential steps (other
   acceptances, and with the plateau rule), because the gain depends on that step.
6. The chosen menu: rates, bandwidth and unique rates, variations of the conditions, and one path added to the fixed menu (incremental mode).
7. Closure: the efficiency of the single-lepton path from tag-and-probe (sideband subtracted) and from an orthogonal reference, against the
   known truth, at a threshold of 40 GeV; the bias check compares the two. The hidden variable of the planted fault is the pileup: see CLOSURE below.

The plugin's scripts do the work: trigger_rate.py, trigger_selection_optimize.py, reference_sizing.py, trigger_emulation_check.py, efficiency.py.
They are imported, so that the tests can repeat the study with many seeds; the same inputs work on their command lines.

Usage: python3 examples/trigger-collider-two-level/run.py [--out DIR] [--seed N]     about 35 s; needs NumPy and SciPy
Writes results.json, the design as a trigger-design artifact, and the records that it names. Exit code 0 when every check in it passed, else 1."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy import stats
from scipy.special import ndtr

PLUGIN = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGIN), str(PLUGIN / "skills/hep-detector/scripts"), str(PLUGIN / "skills/hep-statistics/scripts")]
import efficiency  # noqa: E402
import reference_sizing  # noqa: E402
import trigger_emulation_check  # noqa: E402
import trigger_rate  # noqa: E402
import trigger_selection_optimize as optimizer  # noqa: E402

from contracts import CONTRACTS_VERSION  # noqa: E402
from contracts.lineage import entries_digest  # noqa: E402
from core import repro  # noqa: E402

LABEL = "SYNTHETIC: invented numbers, no experiment"
SEED = 20261227                                     # of the committed output; the gates use other seeds (registered)

# ---------------------------------------------------------------------------------------------------- 1. events
# prescale column: pileup from, to, wall-clock time in s. The time is spread evenly over the pileup of a column.
COLUMNS = {"low": (20.0, 35.0, 2.0e6), "middle": (35.0, 50.0, 5.0e6), "high": (50.0, 65.0, 3.0e6)}
NOISE = {"l1_lepton": 3.0, "l1_second": 3.0, "l1_jet": 20.0, "hlt_lepton": 1.5, "hlt_second": 1.5, "hlt_jet": 10.0}      # GeV
MET_NOISE = {"l1_met": 3.25, "hlt_met": 2.5}        # GeV, times sqrt(pileup)
REDUCED_EVENT_BYTES = 1.0e4                         # online objects only
# A spectrum is (shape, start in GeV, true parameter, drawn parameter): events are drawn with a harder spectrum and get the ratio as weight.
# identified: probability that the online lepton identification passes, true and drawn. rate: Hz per unit of pileup.
PROCESSES = {
    "jets": {"rate": 4000.0, "lepton": None, "identified": (0.0, 0.0), "second": 0.0, "jet": ("power", 60.0, 5.0, 2.5),
             "met": ("exponential", 0.0, 18.0, 40.0)},
    "soft_lepton": {"rate": 1000.0, "lepton": ("power", 15.0, 4.5, 3.0), "identified": (0.1, 0.5), "second": 0.02, "jet": ("exponential", 20.0, 20.0, 20.0),
                    "met": ("exponential", 0.0, 18.0, 30.0)},
    "electroweak": {"rate": 6.0, "lepton": ("exponential", 20.0, 23.0, 23.0), "identified": (0.9, 0.9), "second": 0.08,
                    "jet": ("exponential", 20.0, 35.0, 35.0), "met": ("exponential", 0.0, 32.0, 60.0)},
    "light": {"rate": 4.0e-4, "lepton": ("exponential", 20.0, 32.0, 32.0), "identified": (0.9, 0.9), "second": 0.3, "jet": ("exponential", 30.0, 90.0, 90.0),
              "met": ("gamma", 0.0, 25.0, 25.0)},
    "heavy": {"rate": 2.0e-4, "lepton": ("exponential", 20.0, 70.0, 70.0), "identified": (0.9, 0.9), "second": 0.3, "jet": ("exponential", 30.0, 120.0, 120.0),
              "met": ("gamma", 0.0, 30.0, 30.0)},
    # top-quark pairs have leptons, jets and met in one event: they measure the paths (section 8). Below 0.3 % of the rate, so the rate samples leave them out.
    "top_pairs": {"rate": 0.05, "lepton": ("exponential", 20.0, 45.0, 45.0), "identified": (0.9, 0.9), "second": 0.3, "jet": ("exponential", 60.0, 90.0, 90.0),
                  "met": ("exponential", 0.0, 60.0, 60.0)}}
SIGNALS = {"light": 0.5, "heavy": 0.5}              # weight in the mean significance
EVENTS = {"rate": {"jets": 16000, "soft_lepton": 8000, "electroweak": 4000}, "electroweak": 80000, "light": 12000, "heavy": 12000}


def spectrum(rng, size, shape, start, true, drawn):
    """(values, weights) of a falling spectrum."""
    if shape == "gamma":                            # a peak: gamma distribution of shape 4
        return start + drawn * rng.gamma(4.0, size=size), np.ones(size)
    if shape == "exponential":
        value = drawn * rng.exponential(size=size)
        return start + value, drawn / true * np.exp(-value * (1.0 / true - 1.0 / drawn))
    ratio = rng.random(size) ** (-1.0 / drawn)
    return start * ratio, true / drawn * ratio ** (drawn - true)


def draw_events(rng, name, pileup, enhanced=True):
    """Offline and online quantities of one process at the given pileup values, with weights of mean 1; not enhanced: every weight is 1."""
    generated, size, events, weight = PROCESSES[name], len(pileup), {"pileup": pileup}, np.ones(len(pileup))
    for quantity in ("lepton", "jet", "met"):
        shape = generated[quantity] and (*generated[quantity][:3], generated[quantity][3 if enhanced else 2])
        events[quantity], ratio = spectrum(rng, size, *shape) if shape else (np.zeros(size), 1.0)
        weight = weight * ratio
    events["second"] = np.where(rng.random(size) < generated["second"], np.minimum(events["lepton"], 8.0 + 15.0 * rng.exponential(size=size)), 0.0)
    for online, width in (NOISE | MET_NOISE).items():
        scale = width * np.sqrt(pileup) if online in MET_NOISE else width
        events[online] = events[online.split("_")[1]] + scale * rng.standard_normal(size)
    true, drawn = generated["identified"] if enhanced else generated["identified"][:1] * 2
    identified = rng.random(size) < drawn
    events["identified"] = identified.astype(float)
    events["event_bytes"] = 0.8e6 + 1.5e4 * pileup
    return events, weight * (np.where(identified, true / drawn, (1.0 - true) / (1.0 - drawn)) if drawn else 1.0)


def rate_events(rng, column, counts):
    """Background events of one pileup column with weights in Hz: their sum is the rate of all processes."""
    low, high, _ = COLUMNS[column]
    parts = []
    for name, size in counts.items():
        pileup = rng.uniform(low, high, size)
        events, weight = draw_events(rng, name, pileup)
        parts.append({**events, "weight": weight * PROCESSES[name]["rate"] * pileup / size})
    return {key: np.concatenate([p[key] for p in parts]) for key in parts[0]}


def analysis_pileup(rng, size):
    """Pileup of recorded signal-like events: its density is time times pileup, because every rate here is proportional to the pileup."""
    low, high, time = np.array(list(COLUMNS.values())).T
    share = time * (high + low)
    column = rng.choice(len(low), size, p=share / share.sum())
    return np.sqrt(low[column] ** 2 + rng.random(size) * (high ** 2 - low ** 2)[column])


def design_samples(rng, role, sizes=EVENTS):
    """The samples of one role (optimization or evaluation) for the optimizer."""
    common = {"role": role, "origin": "synthetic", "status": ["synthetic"], "weight_column": "weight"}
    samples = [{**common, "id": f"{role}_rate_{column}", "kind": "rate", "condition_bin": column, "source_class": "enhanced-bias-weighted",
                "live_time_s": 1.0, "events": rate_events(rng, column, sizes["rate"])} for column in COLUMNS]
    for name in ("electroweak", *SIGNALS):
        events, weight = draw_events(rng, name, analysis_pileup(rng, sizes[name]))
        samples.append({**common, "id": f"{role}_{name}", "kind": "signal" if name in SIGNALS else "background", "process": name,
                        "condition_bin": {"column": "pileup"}, "events": {**events, "weight": weight}})
    return samples


# ---------------------------------------------------------------------------------------------------- 2. the menu
L1_BUDGET = {"headroom": 0.25, "rate_hz": 6.6e4}
SOFTWARE_BUDGET = {"headroom": 0.10, "rate_hz": 2.5e3, "bandwidth_Bps": 2.3e9}
SEARCH_HEADROOM = 0.25                              # the design leaves more than the headroom free, for the variations that must hold
INCREMENTAL_HEADROOM = 0.20                         # a part of that reserve is given to the added path
L1_MENUS = {"loose": {"lepton": 18.0, "jet": 100.0, "met": 60.0}, "medium": {"lepton": 22.0, "jet": 120.0, "met": 70.0},
            "tight": {"lepton": 26.0, "jet": 140.0, "met": 80.0}}
SEEDS = {"single_lepton": "l1_lepton", "dilepton": "l1_dilepton", "jet": "l1_jet", "met": "l1_met", "met_reference": "l1_met", "jet_reduced": "l1_jet"}
ROLES = {"met_reference": "reference", "jet_reduced": "monitoring"}
# Prescales by column. The reference is taken mostly at low pileup, where bandwidth is free. Its low-column value is checked by the sizing.
PRESCALES = {"low": {"met_reference": 40, "jet_reduced": 2}, "middle": {"met_reference": 200, "jet_reduced": 4},
             "high": {"met_reference": 400, "jet_reduced": 8, "jet": 2}}


def at_least(variable, value):
    return {"op": "threshold", "variable": variable, "comparison": ">=", "value": value}


def all_of(*terms):
    return {"op": "and", "terms": list(terms)}


def l1_logic(menu):
    """L1 paths of one menu: thresholds in GeV."""
    return {"l1_lepton": at_least("l1_lepton", menu["lepton"]), "l1_dilepton": all_of(at_least("l1_lepton", 14.0), at_least("l1_second", 10.0)),
            "l1_jet": at_least("l1_jet", menu["jet"]), "l1_met": at_least("l1_met", menu["met"])}


def software_logic(lepton, met):
    """Conditions of the software paths; each also needs its L1 seed."""
    return {"single_lepton": all_of(at_least("identified", 1.0), at_least("hlt_lepton", lepton)),
            "dilepton": all_of(at_least("identified", 1.0), at_least("hlt_lepton", 18.0), at_least("hlt_second", 12.0)),
            "jet": at_least("hlt_jet", 300.0), "met": at_least("hlt_met", met),
            "met_reference": at_least("hlt_met", 70.0), "jet_reduced": at_least("hlt_jet", 150.0)}


def fires(logic, events):
    """0 or 1 per event for a logic of thresholds, and, or."""
    if logic["op"] == "threshold":
        return events[logic["variable"]] >= logic["value"]
    terms = [fires(t, events) for t in logic["terms"]]
    return np.logical_and.reduce(terms) if logic["op"] == "and" else np.logical_or.reduce(terms)


def menu_rates(events, l1, hlt, *, l1_only=False, added_seeds=None):
    """trigger_rate.py for a menu on the rate events {column: events}: every stage and column, with budgets."""
    seeds = {p: [s] for p, s in SEEDS.items()} | (added_seeds or {})
    stages = [{"id": "l1", "event_size": {"column": "event_bytes"}, "budget": L1_BUDGET, "paths": [{"id": p, "streams": []} for p in l1]}]
    if not l1_only:
        stages.append({"id": "hlt", "budget": SOFTWARE_BUDGET, "paths": [{"id": p, "seeds": seeds[p],
                                                                     "streams": ["reduced" if p == "jet_reduced" else "full"]} for p in hlt]})
    logic = l1 if l1_only else l1 | hlt
    samples = [{"id": f"rate_{c}", "status": ["synthetic"], "source_class": "enhanced-bias-weighted", "live_time_s": 1.0, "weight_column": "weight",
                "recording": {"trigger": "weights", "covers": "all", **({} if l1_only else {"later_stage_bits": "every-event"})},
                "events": {"weight": e["weight"], "event_bytes": e["event_bytes"], **{p: fires(t, e).astype(int) for p, t in logic.items()}}}
               for c, e in events.items()]
    columns = [{"id": c, "prescales": {p: PRESCALES[c].get(p, 1) for p in logic}, "prescale_model": "independent-random",
                "samples": [f"rate_{c}"]} for c in events]
    streams = {} if l1_only else {"full": {"column": "event_bytes"}, "reduced": {"bytes": REDUCED_EVENT_BYTES}}
    return trigger_rate.trigger_rates({"table_id": "collider-two-level", "streams": streams, "stages": stages, "samples": samples, "columns": columns})


def choose_l1(events):
    """The loosest L1 menu that keeps the rate budget in every column. It does not depend on the offline cuts, so both designs share it."""
    table = {}
    for name, menu in L1_MENUS.items():
        report = menu_rates(events, l1_logic(menu), {}, l1_only=True)
        table[name] = {"thresholds_gev": menu, "or_rate_hz": {c["column"]: c["stages"][0]["or_rate_hz"] for c in report["columns"]}}
        table[name]["holds"] = max(table[name]["or_rate_hz"].values()) <= L1_BUDGET["rate_hz"] * (1.0 - L1_BUDGET["headroom"])
    return next((n for n, row in table.items() if row["holds"]), None), table


# ---------------------------------------------------------------------------------------------------- 3. turn-on
LEPTON_THRESHOLDS, MET_THRESHOLDS = [28.0, 30.0, 33.0, 36.0, 40.0, 45.0], [110.0, 120.0, 130.0, 140.0]
LEPTON_CUTS, MET_CUTS = [30.0, 34.0, 37.0, 40.0, 44.0, 49.0], [100.0, 130.0, 158.0, 168.0, 178.0, 188.0]
ANALYSIS_RANGE = {"lepton": [25.0, 1000.0], "met": [100.0, 1500.0]}
TURN_ON = {"lepton": {"path": "single_lepton", "online": "hlt_lepton", "at": 33.0, "offsets": [-8.0, 14.0], "step": 0.5},
           "met": {"path": "met", "online": "hlt_met", "at": 120.0, "offsets": [-80.0, 100.0], "step": 5.0}}


def fit_turn_on(rng, l1, size=60000):
    """Turn-on of the two paths against offline value minus online threshold, in each pileup column, from calibration events. Plateau: the L1 seed
    and the identification are included, so it is below 1. The fit is that of efficiency.py turn-on."""
    result = {quantity: [] for quantity in TURN_ON}
    for column, (low, high, _) in COLUMNS.items():
        events, _ = draw_events(rng, "electroweak", rng.uniform(low, high, size))
        for quantity, setting in TURN_ON.items():
            thresholds = {q: s["at"] for q, s in TURN_ON.items()}
            fired = fires(all_of(l1[SEEDS[setting["path"]]], software_logic(**thresholds)[setting["path"]]), events)
            offset, (first, last) = events[quantity] - setting["at"], setting["offsets"]
            place = np.floor((offset - first) / setting["step"]).astype(int)
            points = [(float(offset[in_bin].mean()), int(fired[in_bin].sum()), int(in_bin.sum()))
                      for in_bin in (place == i for i in range(round((last - first) / setting["step"]))) if in_bin.sum() >= 20]
            fit = efficiency.turn_on_extended(*zip(*points, strict=True), free=True, declared_range=(points[0][0], points[-1][0]))
            if not fit["fit_converged"]:
                raise RuntimeError(f"turn-on of {quantity}, pileup column {column}: {fit['failures']['reasons']}")
            result[quantity].append({"bin": column, **{name: fit["parameters"][name]["value"] for name in ("mu", "sigma", "amplitude")},
                                     "plateau_offset_gev": fit["threshold"]["value"], "plateau_offset_interval_gev": fit["threshold"]["interval"],
                                     "deviance": fit["goodness_of_fit"]["value"], "degrees_of_freedom": fit["goodness_of_fit"]["dof"],
                                     "curve": [[p["x"], p["efficiency"]] for p in fit["curve"][::4]]})
    return result


def offline_cuts(turn_on, values, *, plateau=True):
    """The two offline cuts for the optimizer; with plateau, a cut must lie where the path's efficiency is within 1 % of its plateau."""
    cuts = []
    for quantity, setting in TURN_ON.items():
        cut = {"id": quantity, "logic": at_least(quantity, values[quantity])}
        if plateau:
            curves = [{"bin": c["bin"], "points": [{"x": x, "efficiency": e} for x, e in ([-3000.0, 0.0], *c["curve"], [3000.0, c["amplitude"]])]}
                      for c in turn_on[quantity]]
            cut["plateau"] = {"threshold": {"gene": setting["online"]}, "abscissa": "offset", "curves": curves, "analysis_range": ANALYSIS_RANGE[quantity],
                              "trigger_variable": setting["online"]}
        cuts.append(cut)
    return cuts


# ---------------------------------------------------------------------------------------------------- 4. search
OTHER_MET_ACCEPTANCES = [130.0, 158.0, 168.0]       # GeV, for the first sequential step; the study uses the loosest cut, 100 GeV
FULL_SPACE = {"hlt_lepton": LEPTON_THRESHOLDS, "hlt_met": MET_THRESHOLDS, "lepton_cut": LEPTON_CUTS, "met_cut": MET_CUTS}


def gene(name):
    return {"gene": name}


def problem(name, samples, l1, space, offline, figure, *, signals=SIGNALS, headroom=SEARCH_HEADROOM, hlt=None, added=None, background=1.0):
    """An input of trigger_selection_optimize.py. hlt: software conditions, by default with the two thresholds open; added: a further path;
    background: factor on the rate of the offline background."""
    hlt = hlt or software_logic(gene("hlt_lepton"), gene("hlt_met"))
    paths = [{"id": p, "role": ROLES.get(p, "physics"), "logic": all_of(l1[SEEDS[p]], logic), "streams": ["reduced" if p == "jet_reduced" else "full"]}
             for p, logic in hlt.items()] + ([added] if added else [])
    names = [p["id"] for p in paths]
    processes = [] if figure == "efficiency-at-budget" else ["electroweak"]
    rate = {c: 0.5 * (low + high) for c, (low, high, _) in COLUMNS.items()}
    return {
        "problem_id": name, "note": LABEL, "condition_variable": {"name": "pileup", "unit": "1"},
        "condition_bins": [{"id": c, "prescale_column": c, "wall_clock_s": time, "interval": [low, high]} for c, (low, high, time) in COLUMNS.items()],
        "prescale_columns": [{"id": c, "prescales": {p: PRESCALES[c].get(p, 1) for p in names}, "budget": {**SOFTWARE_BUDGET,
            "headroom": headroom}} for c in COLUMNS],
        "prescale_model": "independent-random", "dead_time": {"model": "none"},
        "streams": {"full": {"column": "event_bytes"}, "reduced": {"bytes": REDUCED_EVENT_BYTES}}, "paths": paths, "menu": names, "offline": offline,
        "search_space": [{"name": n, "type": "levels", "levels": levels} for n, levels in space.items()],
        "processes": [{"id": p, "kind": "signal" if p in signals else "background", 
                       "rate_per_live_second": {c: PROCESSES[p]["rate"] * r * (1.0 if p in signals else background) for c, r in rate.items()}}
                      for p in (*processes, *signals)],
        "samples": [s for s in samples if s["kind"] == "rate" or s["process"] in (*processes, *signals)],
        "objective": {"figure_of_merit": figure, **({"aggregation": "weighted", "weights": signals} if len(signals) > 1 else {})},
        "selection_rule": {"rule": "best-figure-of-merit"}, "search": {"method": "grid"}}


def search(document):
    """(report, working data) of trigger_selection_optimize.py; a search without a result is an error here."""
    report, work = optimizer.optimize(document)
    if work is None:
        raise RuntimeError(f"{document['problem_id']}: {report.get('reason', report['status'])}")
    return report, work


def joint_search(samples, l1, turn_on):
    """Thresholds and offline cuts together; the evaluation samples are read only for the design that was chosen."""
    offline = offline_cuts(turn_on, {"lepton": gene("lepton_cut"), "met": gene("met_cut")})
    return search(problem("joint", samples, l1, FULL_SPACE, offline, "asimov-significance"))


def sequential_search(samples, l1, turn_on, acceptance=(LEPTON_CUTS[0], MET_CUTS[0]), *, plateau=False):
    """The trigger first, for its own goal: the largest mean efficiency within the budget for signal events in an offline acceptance (lepton, met), by default
    that of the loosest cuts. This step has no plateau rule in the study: it can take a threshold for which the acceptance is no permitted cut. With plateau,
    it takes only thresholds that permit the acceptance as cuts. Then the offline cuts for this trigger, with the plateau rule and the figure of merit of
    the joint search."""
    samples = [s for s in samples if s["role"] == "optimization"]
    acceptance = offline_cuts(turn_on, dict(zip(("lepton", "met"), acceptance)), plateau=plateau)
    first, _ = search(problem("trigger-first", samples, l1, {n: FULL_SPACE[n] for n in ("hlt_lepton", "hlt_met")}, acceptance, "efficiency-at-budget"))
    trigger = first["chosen"]["design"]
    offline = offline_cuts(turn_on, {"lepton": gene("lepton_cut"), "met": gene("met_cut")})
    second, _ = search(problem("offline-second", samples, l1, {**{n: [v] for n, v in trigger.items()}, "lepton_cut": LEPTON_CUTS, "met_cut": MET_CUTS}, offline,
                               "asimov-significance"))
    return {"trigger_efficiency": first["chosen"]["optimization"]["figure_of_merit"], "design": second["chosen"]["design"]}


# ---------------------------------------------------------------------------------------------------- 5. gain
def compare(work, joint, sequential, role="evaluation"):
    """Figures of both designs on the same events. The uncertainty is paired: the influence of every event on the difference, before squaring, by the
    optimizer's own error propagation."""
    events = work["events"][role]
    results = {name: optimizer.evaluate(work["problem"], events, design) for name, design in (("joint", joint), ("sequential", sequential))}
    influence = {name: optimizer.Spread(work["problem"], events, r).figure_influence() for name, r in results.items()}
    paired = (influence["joint"][0] - influence["sequential"][0], influence["joint"][1] - influence["sequential"][1])
    gain = results["joint"]["figure"] - results["sequential"]["figure"]
    return {"sample_role": role, **{name: {"mean_significance": r["figure"], "uncertainty": optimizer.size_of(influence[name]),
                                          "significances": dict(zip(SIGNALS, r["figures"], strict=True)), "use_of_search_budget": r["use"]}
                                   for name, r in results.items()},
            "gain": gain, "relative_gain": gain / results["sequential"]["figure"], "paired_uncertainty": optimizer.size_of(paired)}


def other_acceptances(study):
    """The sequential method again with other first steps, against the same joint design: higher met cuts in the acceptance; and the cuts of the joint design
    as acceptance, without and with the plateau rule."""
    own, rows = (study["joint"]["lepton_cut"], study["joint"]["met_cut"]), []
    for acceptance, plateau in [((LEPTON_CUTS[0], met), False) for met in OTHER_MET_ACCEPTANCES] + [(own, False), (own, True)]:
        found = sequential_search(study["samples"], study["l1"], study["turn_on"], acceptance, plateau=plateau)
        judged = compare(study["work"], study["joint"], found["design"])
        rows.append({"acceptance_gev": dict(zip(("lepton", "met"), acceptance)), "plateau_rule_in_first_step": plateau, **found, "gain": judged["gain"],
                     "paired_uncertainty": judged["paired_uncertainty"]})
    return rows


def design_study(seed):
    """Everything up to the gain, from one seed. The joint design is judged by the evaluation events only after the search."""
    streams = np.random.default_rng(seed).spawn(4)
    calibration = {c: rate_events(streams[0], c, EVENTS["rate"]) for c in COLUMNS}
    l1_name, l1_table = choose_l1(calibration)
    if l1_name is None:
        raise RuntimeError("no L1 menu keeps the rate budget")
    l1 = l1_logic(L1_MENUS[l1_name])
    turn_on = fit_turn_on(streams[1], l1)
    samples = design_samples(streams[2], "optimization") + design_samples(streams[3], "evaluation")
    report, work = joint_search(samples, l1, turn_on)
    sequential = sequential_search(samples, l1, turn_on)
    return {"l1_menu": l1_name, "l1_table": l1_table, "l1": l1, "turn_on": turn_on, "samples": samples, "report": report, "work": work,
            "joint": report["chosen"]["design"], "sequential": sequential, "comparison": compare(work, report["chosen"]["design"], sequential["design"])}


# ---------------------------------------------------------------------------------------------------- 6. the chosen menu
def scaled(factor, *names):
    return lambda e: {**e, **{n: factor * e[n] for n in names}}


def wider_met_noise(events):
    return {**events, **{n: events["met"] + 1.1 * (events[n] - events["met"]) for n in MET_NOISE}}


# name: (description, change of the rate events, change of the other events, factor on the offline background, must the budgets hold)
VARIATIONS = {
    "background_rate_up": ("all background rates 10 % higher", scaled(1.10, "weight"), lambda e: e, 1.10, True),
    "met_scale_up": ("online missing energy 2 % too high", scaled(1.02, *MET_NOISE), scaled(1.02, *MET_NOISE), 1.0, True),
    "lepton_scale_up": ("online lepton momentum 1 % too high", scaled(1.01, "l1_lepton", "hlt_lepton"), scaled(1.01, "l1_lepton", "hlt_lepton"), 1.0, True),
    "met_noise_up": ("noise of the online missing energy 10 % larger", wider_met_noise, wider_met_noise, 1.0, False)}
MINIMUM_RELATIVE_FIGURE = 0.90                      # target of every variation: the figure keeps this part of its nominal value


def budgets(report):
    """{column: {stage and quantity: used, limit, headroom, holds}} of a trigger_rate.py report."""
    return {c["column"]: {f"{s['stage']} {q}": {k: b[k] for k in ("used", "limit", "headroom", "holds")} for s in c["stages"] for q, b in s["budget"].items()}
            for c in report["columns"]}


def all_hold(report):
    return all(b["holds"] is True for column in budgets(report).values() for b in column.values())


def figure_of(samples, l1, turn_on, design, change=lambda e: e, rate_change=lambda e: e, background=1.0):
    """Figure of a fixed design on changed evaluation events. No search: the events only carry the role that the optimizer reads first."""
    samples = [{**s, "role": "optimization", "events": (rate_change if s["kind"] == "rate" else change)(s["events"])} for s in samples
               if s["role"] == "evaluation"]
    offline = offline_cuts(turn_on, {"lepton": gene("lepton_cut"), "met": gene("met_cut")})
    document = problem("fixed-design", samples, l1, FULL_SPACE, offline, "asimov-significance", background=background)
    read = optimizer.Problem(document, ".")
    return optimizer.evaluate(read, optimizer.read_events(document, read, ".")[0]["optimization"], design)["figure"]


def rate_events_of(samples, role):
    return {s["condition_bin"]: s["events"] for s in samples if s["kind"] == "rate" and s["role"] == role}


def vary(study):
    """Budgets and figure of the joint design under every variation, on the evaluation events."""
    l1, design = study["l1"], study["joint"]
    events, hlt = rate_events_of(study["samples"], "evaluation"), software_logic(design["hlt_lepton"], design["hlt_met"])
    nominal, rows = study["comparison"]["joint"]["mean_significance"], []
    for name, (description, rate_change, change, background, must_hold) in VARIATIONS.items():
        report = menu_rates({c: rate_change(e) for c, e in events.items()}, l1, hlt)
        relative = figure_of(study["samples"], l1, study["turn_on"], design, change, rate_change, background) / nominal
        rows.append({"id": name, "description": description, "must_hold": must_hold, "budgets": budgets(report), "budgets_hold": all_hold(report),
                     "rates": report["columns"], "relative_figure": relative, "minimum_relative_figure": MINIMUM_RELATIVE_FIGURE,
                     "target_met": relative >= MINIMUM_RELATIVE_FIGURE})
    return rows


ADDED_PATH, ADDED_SEEDS = "lepton_met", ["l1_lepton", "l1_met"]
ADDED_SPACE = {"added_lepton": [20.0, 22.0, 24.0, 26.0], "added_met": [70.0, 80.0, 90.0, 100.0]}
ADDED_REGION = {"lepton": 26.0, "met": 100.0}       # soft leptons of the light signal, below the single-lepton threshold


def add_path(study):
    """Incremental mode: the chosen menu stays as it is, and one lepton-and-met path is added for soft leptons. Its cost is the whole menu with it minus
    the whole menu without it. The offline cuts lie on its turn-on, so the turn-on is applied, with a shape uncertainty of 2 %."""
    l1, design = study["l1"], study["joint"]
    fixed = software_logic(design["hlt_lepton"], design["hlt_met"])

    def condition(lepton, met):
        return all_of(at_least("identified", 1.0), at_least("hlt_lepton", lepton), at_least("hlt_met", met))
    logic = condition(gene("added_lepton"), gene("added_met"))
    path = {"id": ADDED_PATH, "role": "physics", "logic": all_of({"op": "or", "terms": [l1[s] for s in ADDED_SEEDS]}, logic), "streams": ["full"]}
    offline = offline_cuts(study["turn_on"], ADDED_REGION)
    for cut, name in zip(offline, ADDED_SPACE, strict=True):
        cut["plateau"].update(threshold=gene(name), turn_on_applied=True, shape_uncertainty=0.02, analysis_range=[ADDED_REGION[cut["id"]], 1000.0])
    try:
        report, _ = search(problem("added-path", study["samples"], l1, ADDED_SPACE, offline, "efficiency-at-budget", signals={"light": 1.0},
                                   headroom=INCREMENTAL_HEADROOM, hlt=fixed, added=path))
    except RuntimeError as error:
        return {"path": ADDED_PATH, "added": False, "reason": str(error)}
    chosen = report["chosen"]["design"]
    events = rate_events_of(study["samples"], "evaluation")
    before = menu_rates(events, l1, fixed)
    after = menu_rates(events, l1, fixed | {ADDED_PATH: condition(chosen["added_lepton"], chosen["added_met"])}, added_seeds={ADDED_PATH: ADDED_SEEDS})
    cost = {}
    for without, included in zip(before["columns"], after["columns"], strict=True):
        a, b = without["stages"][1], included["stages"][1]
        unique = next(p for p in b["paths"] if p["path"] == ADDED_PATH)["unique_rate_hz"]
        cost[without["column"]] = {"rate_hz": b["or_rate_hz"] - a["or_rate_hz"], "bandwidth_Bps": b["bandwidth_Bps"] - a["bandwidth_Bps"],
                                   "unique_rate_hz": unique}
    signal = next(s["events"] for s in study["samples"] if s["id"] == "evaluation_light")
    inside = (signal["lepton"] >= ADDED_REGION["lepton"]) & (signal["met"] >= ADDED_REGION["met"])
    # Probability that the menu keeps each event: the physics paths, the jet path with its prescale. The reference and the reduced stream do not count.
    lost = np.ones(int(inside.sum()))
    for p in (p for p in fixed if ROLES.get(p, "physics") == "physics"):
        prescale = in_column(signal["pileup"][inside], {c: PRESCALES[c].get(p, 1) for c in COLUMNS})
        lost *= 1.0 - fires(all_of(l1[SEEDS[p]], fixed[p]), signal)[inside] / prescale
    gained = lost * fires(all_of(path["logic"]["terms"][0], condition(chosen["added_lepton"], chosen["added_met"])), signal)[inside]
    return {"path": ADDED_PATH, "added": True, "seeds": ADDED_SEEDS, "thresholds_gev": chosen, "offline_region_gev": ADDED_REGION, "cost": cost,
            "bandwidth_taken_from_existing_Bps": 0.0, "budgets": budgets(after), "budgets_hold": all_hold(after),
            "light_signal_efficiency": {"menu": 1.0 - lost.mean(), "menu_and_path": 1.0 - lost.mean() + gained.mean(), "gain": gained.mean(),
                                        "paired_uncertainty": gained.std(ddof=1) / math.sqrt(len(gained)),
                                        "paths_of_the_menu": [p for p in fixed if ROLES.get(p, "physics") == "physics"]}}


def check_online_inputs(rng, l1, design):
    """Two independent unbiased samples, recorded and simulated: distributions of the online inputs in each pileup column; and the path decisions of an emulator
    that rounds its inputs to 0.25 GeV."""
    recorded, simulated = ({name: draw_events(rng, name, analysis_pileup(rng, 20000), enhanced=False)[0] for name in ("jets", "electroweak")} for _ in range(2))
    tests = []
    for name, online in (("jets", "hlt_met"), ("jets", "hlt_jet"), ("electroweak", "hlt_lepton")):
        for column, (low, high, _) in COLUMNS.items():
            pair = [s[name][online][(s[name]["pileup"] >= low) & (s[name]["pileup"] < high)] for s in (recorded, simulated)]
            comparison = trigger_emulation_check.kolmogorov_smirnov(*pair, 0.01)
            tests.append({"input": online, "column": column, **{k: comparison[k] for k in ("distance", "p_value", "critical_distance", "flagged")}})
    logic, events = software_logic(design["hlt_lepton"], design["hlt_met"]), recorded["electroweak"]
    rounded = {**events, **{q: 0.25 * np.round(events[q] / 0.25) for q in events if q.startswith(("l1_", "hlt_"))}}
    paths = [p for p in logic if p in SEEDS]
    bits, _ = trigger_emulation_check.compare_bits(*({p: fires(all_of(l1[SEEDS[p]], logic[p]), e) for p in paths} for e in (events, rounded)), 0.95)
    return {"distributions": tests, "emulator": [{k: r[k] for k in ("path", "agreeing_events", "events")} for r in bits]}


# ---------------------------------------------------------------------------------------------------- 7. closure
# CLOSURE of the method. The efficiency of a single-lepton path at 40 GeV in ten bins of offline lepton momentum, twice:
#   tag-and-probe: lepton pairs recorded by the tag; a flat background under the pair mass is subtracted with a sideband twice as wide;
#   orthogonal reference: leptons in events that the path met_reference recorded, with its prescales; passed / all.
# The hidden variable is the pileup. Nominally the efficiency does not depend on it. The planted fault (coupling > 0) makes the online identification lose
# leptons at high pileup and gain them at low pileup, with the same mean over the recorded luminosity. Tag-and-probe samples the analysis population and
# stays right. The reference has smaller prescales at low pileup, so its events have another mean pileup, and its result moves: one reference only.
PROBE_EDGES = [36.0, 38.0, 40.0, 42.0, 44.0, 47.0, 51.0, 56.0, 62.0, 71.0, 90.0]
CLOSURE_THRESHOLD, IDENTIFIED = 40.0, PROCESSES["electroweak"]["identified"][0]      # GeV; the plateau
PROBE_SCALE, BACKGROUND_SCALE = PROCESSES["electroweak"]["lepton"][2], 14.0          # GeV, slope of the momentum spectra
CALIBRATION_TIME = 2.0e5                            # s of data taking, shared by the columns like the total time
PAIR_RATE = 0.0046                                  # Hz per unit of pileup: tagged pairs in the mass window
BACKGROUND_SHARE, BACKGROUND_IDENTIFIED, SIDEBAND_RATIO = 0.15, 0.45, 2.0
TARGET_SIGMA = 0.015                                # of the efficiency in every bin, for both methods
CHECK_LEVEL = 0.01                                  # two-sided, of the bias check
ONE_SIGMA = 0.682689492137086
# The closure tests the method, at a threshold of 40 GeV. The path of the chosen design is measured apart, at its own threshold, with the bins shifted along.
MEASUREMENT_SEED = 641001                           # of that measurement, for every study; no gate seed
MEASUREMENT_TIME = 2.5e5                            # s; with 2.0e5 s one bin of the reference would miss TARGET_SIGMA at 45 GeV (0.0160)
PILEUP_GRID = np.linspace(20.0, 65.0, 901)
METHODS = ("tag_and_probe", "orthogonal_reference")


def mean_analysis_pileup():
    low, high, time = np.array(list(COLUMNS.values())).T
    return float((time / (high - low) * (high ** 3 - low ** 3) / 3.0).sum() / (time * (high + low) / 2.0).sum())


def pileup_offset(pileup):
    """The hidden variable: 0 on average over the recorded luminosity, about -1.2 to 0.8 over the range."""
    return (pileup - mean_analysis_pileup()) / 22.5


def pass_probability(momentum, pileup, threshold, coupling=0.0, identified=IDENTIFIED):
    """Probability that a lepton passes the single-lepton path and its L1 seed."""
    turn_on = ndtr((momentum - threshold) / NOISE["hlt_lepton"]) * ndtr((momentum - L1_MENUS["medium"]["lepton"]) / NOISE["l1_lepton"])
    return identified * (1.0 - coupling * pileup_offset(pileup)) * turn_on


def bin_average(threshold, scale, identified, edges=PROBE_EDGES):
    """(share of the spectrum, mean pass probability) in every bin, by numerical integration at the mean pileup."""
    nodes, weights = np.polynomial.legendre.leggauss(60)
    edges = np.array(edges)
    momentum = 0.5 * (edges[:-1, None] * (1 - nodes) + edges[1:, None] * (1 + nodes))
    density = np.exp(-(momentum - edges[0]) / scale) * weights * 0.5 * np.diff(edges)[:, None]
    passing = (density * pass_probability(momentum, mean_analysis_pileup(), threshold, 0.0, identified)).sum(axis=1)
    return density.sum(axis=1) / density.sum(), passing / density.sum(axis=1)


def reference_acceptance(met_scale):
    """Probability that met_reference and its L1 seed fire, against the pileup (PILEUP_GRID), for an exponential met spectrum; before the prescale."""
    met = np.linspace(0.0, 600.0, 2401)[:, None]
    noise = np.sqrt(PILEUP_GRID)
    fired = ndtr((met - 70.0) / (MET_NOISE["hlt_met"] * noise)) * ndtr((met - L1_MENUS["medium"]["met"]) / (MET_NOISE["l1_met"] * noise))
    return np.trapezoid(np.exp(-met / met_scale) / met_scale * fired, met[:, 0], axis=0)


def in_column(pileup, values):
    """values: {column: number}; the number of the column of every pileup."""
    return np.array([values[c] for c in COLUMNS])[np.clip(np.searchsorted([low for low, _, _ in COLUMNS.values()], pileup, side="right") - 1, 0,
                                                          len(COLUMNS) - 1)]


def spectrum_in(edges, scale):
    """Part of an exponential spectrum (start 0) between the first and the last edge."""
    return math.exp(-edges[0] / scale) - math.exp(-edges[-1] / scale)


def closure_model(threshold=CLOSURE_THRESHOLD, edges=PROBE_EDGES, live_time=CALIBRATION_TIME):
    """Expected numbers, truth and predicted uncertainties of a measurement with both methods. Nothing random. By default that of the closure."""
    share, truth = bin_average(threshold, PROBE_SCALE, IDENTIFIED, edges)
    background_share, background_pass = bin_average(threshold, BACKGROUND_SCALE, BACKGROUND_IDENTIFIED, edges)
    total = sum(t for _, _, t in COLUMNS.values())
    seconds = {c: live_time * t / total for c, (_, _, t) in COLUMNS.items()}
    density = in_column(PILEUP_GRID, {c: seconds[c] / (high - low) for c, (low, high, _) in COLUMNS.items()}) * PILEUP_GRID         # s per pileup, times pileup
    grid = PILEUP_GRID[1] - PILEUP_GRID[0]
    pairs = PAIR_RATE * live_time * sum(t * 0.5 * (low + high) for low, high, t in COLUMNS.values()) / total      # in PROBE_EDGES
    background = BACKGROUND_SHARE * pairs * (spectrum_in(edges, BACKGROUND_SCALE) / spectrum_in(PROBE_EDGES, BACKGROUND_SCALE)) * background_share
    pairs = pairs * (spectrum_in(edges, PROBE_SCALE) / spectrum_in(PROBE_EDGES, PROBE_SCALE))
    electroweak = PROCESSES["electroweak"]
    in_range = spectrum_in([e - electroweak["lepton"][1] for e in edges], PROBE_SCALE)
    prescale = in_column(PILEUP_GRID, {c: PRESCALES[c]["met_reference"] for c in COLUMNS})
    recorded = electroweak["rate"] * in_range * density * reference_acceptance(electroweak["met"][2]) * grid
    # A lepton pair can be in the reference sample too: it has no true met, and one of its leptons, taken at random, is used.
    pair_in_reference = 0.5 * reference_acceptance(PROCESSES["jets"]["met"][2]) / prescale
    shared = float(np.average(pair_in_reference, weights=density))
    columns = {c: recorded[(PILEUP_GRID >= low) & (PILEUP_GRID < high)].sum() for c, (low, high, _) in COLUMNS.items()}
    sizing = {
        "tag_and_probe": {"background": {"estimate": "sideband", "sideband_width_ratio": SIDEBAND_RATIO}, "columns": [{"column": "all", "prescale": 1}],
                          "bins": [
            {"columns": [{"column": "all", "signal_probes": s, "background_pass": b * p, "background_fail": b * (1 - p)}]}
            for s, b, p in zip(pairs * share, background, background_pass, strict=True)]},
        "orthogonal_reference": {"background": {"estimate": "none"},
                                 "columns": [{"column": c, "prescale": "search" if c == "low" else PRESCALES[c]["met_reference"]}
                                                                                 for c in COLUMNS],
                                 "bins": [{"columns": [{"column": c, "signal_probes": columns[c] * s} for c in COLUMNS]} for s in share]}}
    reports = {}
    for method, plan in sizing.items():
        plan.update(width="standard-deviation", weight_inflation=1)
        for i, (entry, eff) in enumerate(zip(plan["bins"], truth, strict=True)):
            entry.update(bin=f"{edges[i]:g}-{edges[i + 1]:g}", efficiency=float(eff), target_sigma=TARGET_SIGMA)
            entry["columns"] = [{k: v if isinstance(v, str) else float(v) for k, v in c.items()} for c in entry["columns"]]
        reports[method] = reference_sizing.reference_sizing(plan)
        reports[method]["at_the_prescales_used"] = reference_sizing.reference_sizing(
            {**plan, "columns": [{**c, "prescale": PRESCALES[c["column"]]["met_reference"] if method == "orthogonal_reference" else 1}
                                 for c in plan["columns"]]})
    used = [reports[m]["at_the_prescales_used"]["bins"] for m in METHODS]
    kept = recorded / prescale
    return {"threshold": threshold, "edges": edges, "truth": np.tile(truth, 2), "sigma": np.array([b["predicted_sigma"] for bins in used for b in bins]),
            "probes": np.array([b["kept_signal_probes"] for bins in used for b in bins]), "share": share, "pairs": pairs, "background": background,
            "kept": kept, "pair_in_reference": pair_in_reference, "shared_probes": shared * pairs, "sizing": reports,
            "reference_mean_offset": float(np.average(pileup_offset(PILEUP_GRID), weights=kept))}


def truncated_exponential(rng, size, scale, edges):
    first, last = edges[0], edges[-1]
    return first - scale * np.log1p(-rng.random(size) * -math.expm1((first - last) / scale))


def closure_counts(rng, model, replicas, coupling=0.0):
    """Counts of independent replicas, event by event. Arrays (replicas, bins): passed, all, and those of the sideband for tag-and-probe."""
    bins, threshold, edges = len(model["edges"]) - 1, model["threshold"], model["edges"]

    def table(replica, momentum, chosen):
        place = replica * bins + np.searchsorted(edges, momentum, side="right") - 1
        return np.bincount(place[chosen], minlength=replicas * bins).reshape(replicas, bins).astype(float)

    def leptons(expected, scale, pileup_of, identified, coupling):
        size = rng.poisson(expected, replicas)
        replica, momentum, pileup = np.repeat(np.arange(replicas), size), truncated_exponential(rng, size.sum(), scale, edges), pileup_of(size.sum())
        return replica, momentum, pileup, rng.random(size.sum()) < pass_probability(momentum, pileup, threshold, coupling, identified)

    def reference_pileup(size):
        cumulative = np.concatenate([[0.0], np.cumsum(model["kept"])])
        position = np.interp(rng.random(size) * cumulative[-1], cumulative, np.linspace(0.0, 1.0, len(cumulative)))
        return PILEUP_GRID[0] + (PILEUP_GRID[-1] - PILEUP_GRID[0]) * position

    def flat_pileup(size):
        return np.full(size, mean_analysis_pileup())
    counts = {}
    replica, momentum, pileup, passed = leptons(model["pairs"], PROBE_SCALE, lambda n: analysis_pileup(rng, n), IDENTIFIED, coupling)
    signal = np.array([table(replica, momentum, passed), table(replica, momentum, slice(None))])
    shared = rng.random(len(pileup)) < np.interp(pileup, PILEUP_GRID, model["pair_in_reference"])     # the same pair is also in the reference sample
    both = np.array([table(replica, momentum, shared & passed), table(replica, momentum, shared)])
    window, side = (np.array([table(r, m, p), table(r, m, slice(None))]) for r, m, _, p in
                    (leptons(factor * model["background"].sum(), BACKGROUND_SCALE, flat_pileup, BACKGROUND_IDENTIFIED, 0.0) for factor in (1.0,
                        SIDEBAND_RATIO)))
    counts["tag_and_probe"] = {"window": signal + window, "sideband": side}
    replica, momentum, _, passed = leptons(model["kept"].sum(), PROBE_SCALE, reference_pileup, IDENTIFIED, coupling)
    counts["orthogonal_reference"] = {"window": both + np.array([table(replica, momentum, passed), table(replica, momentum, slice(None))])}
    return counts


def estimate(counts):
    """Efficiencies with central 68.27 % intervals, arrays (replicas, bins of both methods). The variance is propagated from the observed counts, those of the
    sideband included; the interval is Clopper-Pearson for the number of clean probes with the same variance."""
    values, variances, sizes = [], [], []
    for method in METHODS:
        (passed, probes), side = counts[method]["window"], counts[method].get("sideband")
        clean_passed, clean = passed.copy(), probes.copy()
        if side is not None:
            clean_passed, clean = passed - side[0] / SIDEBAND_RATIO, probes - side[1] / SIDEBAND_RATIO
        value = clean_passed / clean
        variance = (1 - value) ** 2 * passed + value ** 2 * (probes - passed)
        if side is not None:
            variance += ((1 - value) ** 2 * side[0] + value ** 2 * (side[1] - side[0])) / SIDEBAND_RATIO ** 2
        values.append(value)
        variances.append(variance / clean ** 2)
        sizes.append(value * (1 - value) * clean ** 2 / variance)
    value, size = np.concatenate(values, axis=1), np.concatenate(sizes, axis=1)
    tail = 0.5 * (1.0 - ONE_SIGMA)
    low, high = stats.beta.ppf(tail, value * size, size - value * size + 1), stats.beta.isf(tail, value * size + 1, size - value * size)
    return {"value": value, "variance": np.concatenate(variances, axis=1), "low": low, "high": high}


def bias_check(model, estimates):
    """Compares the two methods, replica by replica: the common relative shift of the orthogonal reference, a weighted mean over the bins with weights fixed
    beforehand, over its uncertainty from the data. Flagged beyond the two-sided 1 % point."""
    truth, sigma = model["truth"].reshape(2, -1)[0], model["sigma"].reshape(2, -1)
    weight = truth / (sigma ** 2).sum(axis=0)
    weight = weight / (weight * truth).sum()
    first, second = np.split(estimates["value"], 2, axis=1)
    shift = (second - first) @ weight
    uncertainty = np.sqrt(sum(np.split(estimates["variance"], 2, axis=1)) @ weight ** 2)
    return {"relative_shift": shift, "uncertainty": uncertainty, "flagged": np.abs(shift / uncertainty) > stats.norm.isf(0.5 * CHECK_LEVEL),
            "expected_uncertainty": float(np.sqrt((sigma ** 2).sum(axis=0) @ weight ** 2))}


def coupling_for(model, relative_shift):
    """Coupling that moves the efficiency from the orthogonal reference up by this relative amount: the reference has a lower mean pileup than the analysis,
    and the coupling makes low pileup better. The other method and the truth do not move."""
    return -relative_shift / model["reference_mean_offset"]


def injection_strengths(model):
    """Registered strengths of the planted fault, as a relative shift of the efficiency from the reference. Weak: the mean pull of 200 replicas moves by
    3.29 + 3.5 of its standard deviations, for bins that do not share events. Strong: 6.5 times the uncertainty of the bias check for one replica."""
    truth, sigma = np.split(model["truth"], 2)[1], np.split(model["sigma"], 2)[1]
    bins, replicas = len(model["truth"]), 200
    weak = (3.29 + 3.5) / math.sqrt(replicas * bins) * bins / (truth / sigma).sum()
    strong = 6.5 * bias_check(model, estimate_of_truth(model))["expected_uncertainty"]
    return {name: {"relative_shift": shift, "coupling": coupling_for(model, shift), "shift_in_sigma_by_bin": (shift * truth / sigma).tolist(),
                   "power_of_the_mean_pull": float(stats.norm.cdf(shift * (truth / sigma).sum() / bins * math.sqrt(replicas * bins) - 3.29)),
                   "shift_over_check_uncertainty": shift / (strong / 6.5)} for name, shift in (("weak", weak), ("strong", strong))}


def estimate_of_truth(model):
    """The truth in the form of an estimate of one replica."""
    return {"value": model["truth"][None, :], "variance": model["sigma"][None, :] ** 2}


def show_closure(rng, model):
    """One replica without and one with the strong fault. The gates repeat this 200 times with other seeds."""
    strengths, rows = injection_strengths(model), {}
    for name, coupling in (("nominal", 0.0), ("strong_fault", strengths["strong"]["coupling"])):
        found = estimate(closure_counts(rng, model, 1, coupling))
        check = bias_check(model, found)
        rows[name] = {**{m: {k: v[0].tolist() for k, v in zip(("value", "low", "high"), (np.split(found[k], 2, axis=1)[i] for k in ("value", "low", "high")))}
                         for i, m in enumerate(METHODS)},
                      "bias_check": {"relative_shift": float(check["relative_shift"][0]), "uncertainty": float(check["uncertainty"][0]),
                                     "flagged": bool(check["flagged"][0])}}
    truth, sigma, probes = (np.split(model[k], 2) for k in ("truth", "sigma", "probes"))
    sizing = model["sizing"]["orthogonal_reference"]
    return {"threshold_gev": model["threshold"], "probe_bin_edges_gev": PROBE_EDGES, "truth": truth[0].tolist(),
            "predicted_sigma": dict(zip(METHODS, (v.tolist() for v in sigma))), "expected_probes": dict(zip(METHODS, (v.tolist() for v in probes))),
            "expected_shared_probes": model["shared_probes"], "target_sigma": TARGET_SIGMA,
            "largest_low_column_prescale": sizing["largest_prescale"], "low_column_prescale": PRESCALES["low"]["met_reference"],
            "sizing_meets_target": all(r["at_the_prescales_used"]["status"] == "ok" for r in model["sizing"].values()),
            "hidden_variable": {"name": "pileup", "mean_offset_in_reference": model["reference_mean_offset"]}, "injection": strengths, "one_replica": rows}


# ---------------------------------------------------------------------------------------------------- 8. the design as an artifact
def measure_lepton_path(design):
    """The single-lepton path of the chosen design, measured once with both methods at its own threshold: bins, sizing, bias check and the efficiency above
    the offline cut (bins weighted with the spectrum)."""
    threshold = design["hlt_lepton"]
    model = closure_model(threshold, [e + threshold - CLOSURE_THRESHOLD for e in PROBE_EDGES], MEASUREMENT_TIME)
    found = estimate(closure_counts(np.random.default_rng(MEASUREMENT_SEED), model, 1))
    check = bias_check(model, found)
    weight = np.where(np.array(model["edges"][:-1]) >= design["lepton_cut"], model["share"], 0.0)
    weight = weight / weight.sum()
    rows = {}
    for i, method in enumerate(METHODS):
        value, variance, low, high, sigma, probes = (np.split(np.ravel(v), 2)[i] for v in (*(found[k] for k in ("value", "variance", "low", "high")),
                                                                                         model["sigma"], model["probes"]))
        rows[method] = {"value": value, "low": low, "high": high, "predicted_sigma": sigma, "expected_probes": probes,
                        "above_offline_cut": {"value": weight @ value, "uncertainty": math.sqrt(weight ** 2 @ variance)}}
    used = {m: r["at_the_prescales_used"] for m, r in model["sizing"].items()}
    return {"threshold_gev": threshold, "offline_cut_gev": design["lepton_cut"], "probe_bin_edges_gev": model["edges"], "seed": MEASUREMENT_SEED,
            "live_time_s": MEASUREMENT_TIME, "target_sigma": TARGET_SIGMA, "methods": rows,
            "bias_check": {"relative_shift": check["relative_shift"][0], "uncertainty": check["uncertainty"][0], "flagged": bool(check["flagged"][0])},
            "sizing": {m: r["trigger_design_sizing"] for m, r in used.items()}, "sizing_met": all(r["status"] == "ok" for r in used.values())}


# Every other physics path is measured with an orthogonal reference; the bias check repeats it with a second one, on events that the first did not take.
# path: (offline region in GeV, on the plateau; reference; second reference). The noise of met grows with the pileup, so both references of a met path need
# events of the same pileup: dilepton and single_lepton have no prescale, while jet is prescaled at high pileup.
REFERENCES = {"l1_lepton": ({"lepton": 29.0}, "met", "jet"), "l1_dilepton": ({"lepton": 25.0, "second": 20.0}, "met", "jet"),
              "l1_jet": ({"jet": 180.0}, "met", "single_lepton"), "l1_met": ({"met": 140.0}, "single_lepton", "dilepton"),
              "dilepton": ({"lepton": 25.0, "second": 17.0}, "met_reference", "jet"), "jet": ({"jet": 330.0}, "met_reference", "single_lepton"),
              "met": ({"met": 188.0}, "single_lepton", "dilepton")}
# Prescales are applied by random draws. met and single_lepton have prescale 1; their draws only keep the order of the random numbers, and so the output.
DRAWN_REFERENCES = ("jet", "met", "met_reference", "single_lepton")
PATH_TARGET_SIGMA = 0.005


def measure_paths(rng, l1, hlt, size=400000):
    """Efficiency of every path of REFERENCES, its bias check, and the sizing of its reference, all from the pairs of the whole data taking, in parts of size
    events. A reference counts only the events that it keeps with its prescale."""
    produced = PROCESSES["top_pairs"]["rate"] * sum(0.5 * (low + high) * time for low, high, time in COLUMNS.values())
    counts = {path: np.zeros((2, 2)) for path in REFERENCES}                    # (reference, second reference) by (passed, all)
    probes = {path: np.zeros(len(COLUMNS)) for path in REFERENCES}              # before the prescale, by column
    for _ in range(round(produced / size)):
        events, _ = draw_events(rng, "top_pairs", analysis_pileup(rng, size))
        fired = {p: fires(t, events) for p, t in l1.items()}
        fired |= {p: fired[SEEDS[p]] & fires(t, events) for p, t in hlt.items()}
        column = np.searchsorted([low for low, _, _ in COLUMNS.values()], events["pileup"], side="right") - 1
        kept = dict(fired)
        for name in DRAWN_REFERENCES:
            prescale = in_column(events["pileup"], {c: PRESCALES[c].get(name, 1) for c in COLUMNS})
            kept[name] = fired[name] & (rng.random(size) * prescale < 1.0)
        for path, (region, reference, second) in REFERENCES.items():
            inside = np.logical_and.reduce([events[v] >= cut for v, cut in region.items()])
            for i, used in enumerate((inside & kept[reference], inside & kept[second] & ~kept[reference])):
                counts[path][i] += (fired[path] & used).sum(), used.sum()
            probes[path] += np.bincount(column[inside & fired[reference]], minlength=len(COLUMNS))
    out = {}
    for path, (region, reference, second) in REFERENCES.items():
        (value, other), total = counts[path][:, 0] / counts[path][:, 1], counts[path][:, 1]
        errors = [math.sqrt(max(x * (1 - x), 1.0 / n) / n) for x, n in zip((value, other), total)]
        sizing = reference_sizing.reference_sizing({
            "width": "standard-deviation", "weight_inflation": 1, "background": {"estimate": "none"},
            "columns": [{"column": c, "prescale": PRESCALES[c].get(reference, 1)} for c in COLUMNS],
            "bins": [{"bin": "plateau", "efficiency": float((total[0] * value + 0.5) / (total[0] + 1)), "target_sigma": PATH_TARGET_SIGMA,
                      "columns": [{"column": c, "signal_probes": float(n)} for c, n in zip(COLUMNS, probes[path])]}]})
        out[path] = {"region_gev": region, "reference": reference, "second_reference": second, "efficiency": value, "uncertainty": errors[0],
                     "reference_events": int(total[0]), "bias_check": {"difference": other - value, "uncertainty": math.hypot(*errors),
                                                                    "pull": (other - value) / math.hypot(*errors)},
                     "sizing": sizing["trigger_design_sizing"], "sizing_met": sizing["status"] == "ok"}
    return out


def path_check_limit():
    """Largest distance from zero, in sigma, that one of the bias checks of REFERENCES may have: two-sided CHECK_LEVEL for all of them together."""
    return stats.norm.isf(0.5 * CHECK_LEVEL / len(REFERENCES))


def judge_path_checks(measured):
    """The largest of the bias checks against the limit for all of them."""
    path = max(measured, key=lambda p: abs(measured[p]["bias_check"]["pull"]))
    pull = measured[path]["bias_check"]["pull"]
    return {"path": path, "pull": pull, "checks": len(measured), "limit": path_check_limit(), "within_limit": bool(abs(pull) <= path_check_limit())}


def with_units(logic):
    """A logic in the words of the contract: every threshold has a unit."""
    if logic["op"] == "threshold":
        return {**logic, "unit": "1" if logic["variable"] == "identified" else "GeV"}
    return {**logic, "terms": [with_units(t) for t in logic["terms"]]}


def variables_of(logic):
    return {logic["variable"]} if logic["op"] == "threshold" else set().union(*(variables_of(t) for t in logic["terms"]))


def curve_over(low, high, threshold, fit):
    """A fitted turn-on at this online threshold, over the whole analysis range: 0 below it, the plateau at its end."""
    inside = [[threshold + x, e] for x, e in fit["curve"] if low - 1.0 < threshold + x < high]
    return [{"x": x, "efficiency": e} for x, e in ([low - 1.0, 0.0], *inside, [high, fit["amplitude"]])]


def stage_entries(columns, tables=None):
    """rate_estimate.columns or robustness.columns from the columns of a trigger_rate.py report. tables: its rate_table entries by (column, stage)."""
    keep = ("stage", "or_rate_hz", "or_rate_uncertainty_hz", "bandwidth_Bps", "bandwidth_uncertainty_Bps")
    of_path = ("path", "rate_hz", "uncertainty_hz", "unique_rate_hz", "unique_uncertainty_hz")

    def entry(column, stage):
        table = {"pattern_table": tables[column, stage["stage"]]} if tables else {}
        return {**{k: stage[k] for k in keep}, "paths": [{k: p[k] for k in of_path} for p in stage["paths"]], **table}
    return [{"column": c["column"], "stages": [entry(c["column"], s) for s in c["stages"]]} for c in columns]


def design_extension(study, variations, inputs, lepton_measured, paths_measured, files):
    """The extension of the trigger-design artifact, form trigger-design/1. files: {name: {ref, sha256}} for study, decision, exposure, search_run,
    optimization and evaluation. Nothing is unknown."""
    l1, joint, report = study["l1"], study["joint"], study["report"]
    hlt = software_logic(joint["hlt_lepton"], joint["hlt_met"])
    menu = menu_rates(rate_events_of(study["samples"], "evaluation"), l1, hlt)
    tables = {(e["column"], e["stage"]): e["table"] for e in menu["rate_table"]["entries"]}
    interval = {c: {"pileup": {"low": low, "high": high}} for c, (low, high, _) in COLUMNS.items()}
    logic = l1 | hlt
    peak = {p["path"]: max(row["rate_hz"] for c in menu["columns"] for row in c["stages"][1]["paths"] if row["path"] == p["path"])
            for p in menu["columns"][0]["stages"][1]["paths"]}
    paths = [{"id": p, "stage": "l1" if p in l1 else "hlt", "class": "event", "role": ROLES.get(p, "physics"), "logic": with_units(t),
              "seeds": [] if p in l1 else [SEEDS[p]], "streams": [] if p in l1 else ["reduced" if p == "jet_reduced" else "full"],
              "probed_variables": sorted(variables_of(t)), **({"prescale": 1} if p in l1 else {}),
              **({"budget_share": 1.1 * peak[p] / SOFTWARE_BUDGET["rate_hz"]} if p in ROLES else {})}
             for p, t in logic.items()]
    done = {"status": "done", "file": files["study"]}
    threshold, cut, shift = lepton_measured["threshold_gev"], lepton_measured["offline_cut_gev"], lepton_measured["bias_check"]
    lepton_check = {**done, "result": {"difference": shift["relative_shift"], "uncertainty": shift["uncertainty"]},
                    "method": f"tag-and-probe against the orthogonal reference for this path at {threshold:g} GeV, in ten momentum bins; relative shift"}
    pairs, reference = ({**lepton_measured["methods"][m]["above_offline_cut"], "process": f"leptons above the offline cut, {cut:g} to "
                         f"{lepton_measured['probe_bin_edges_gev'][-1]:g} GeV"} for m in METHODS)
    closure_note = (f"Measured at the threshold of the path, {threshold:g} GeV. The method is closed against the known truth at another threshold, "
                    f"{CLOSURE_THRESHOLD:g} GeV: closure in results.json.")
    counted = "in both numbers: passed over all events of the reference"
    sizing = lepton_measured["sizing"]
    plans = [{"id": "single_lepton_pairs", "path": "single_lepton", "method": "tag-and-probe", "reference_path": "single_lepton",
              "tag_and_probe": {"tag": f"tight lepton above {cut:g} GeV matched to single_lepton", "probe": "second lepton of the pair",
                                "event_fired_by": "tag"},
              "result": pairs, "bias_check": lepton_check, "sizing": {"samples": ["calibration"],
                  **sizing["tag_and_probe"]}, "notes": closure_note},
             {"id": "single_lepton_reference", "path": "single_lepton", "method": "orthogonal-reference", "reference_path": "met_reference",
              "both_fired_rule": counted, "result": reference,
              "bias_check": lepton_check, "sizing": {"samples": ["calibration"],
                                                     **sizing["orthogonal_reference"]}, "notes": closure_note}]
    plans += [{"id": f"{p}_reference", "path": p, "method": "orthogonal-reference", "reference_path": m["reference"], "both_fired_rule": counted,
               "result": {"value": m["efficiency"], "uncertainty": m["uncertainty"], "process": "top-quark pairs, offline region of the path"},
               "bias_check": {**done, "method": f"the same with {m['second_reference']}, on events that {m['reference']} did not keep",
                              "result": {k: m["bias_check"][k] for k in ("difference", "uncertainty")}},
               "notes": f"Bias check: {m['bias_check']['pull']:.2f} sigma from zero; limit for the {len(paths_measured)} checks of this kind together "
                        f"{path_check_limit():.2f}. Result: from {m['reference_events']} simulated events of the whole data taking that the reference "
                        "keeps with its prescales.",
               "sizing": {"samples": ["calibration"], **m["sizing"]}} for p, m in paths_measured.items()]
    distance = margins(study["turn_on"], joint)
    bindings = []
    for quantity, setting in TURN_ON.items():
        low, high = ANALYSIS_RANGE[quantity]
        threshold = joint[setting["online"]]
        worst = max(distance[quantity].values(), key=lambda m: m["plateau_threshold_gev"])
        used = [p for p, t in logic.items() if ROLES.get(p, "physics") == "physics" and any(v.endswith(f"_{quantity}") for v in variables_of(t))]
        bindings.append({"id": quantity, "variable": f"offline_{quantity}", "unit": "GeV", "trigger_variables": [f"l1_{quantity}", f"hlt_{quantity}"],
                         "paths": used,
                         "analysis_range": {"low": low, "high": high}, "cut": {"low": joint[f"{quantity}_cut"]}, "object_multiplicity": 1,
                         "plateau_threshold": {"value": worst["plateau_threshold_gev"], "margin": math.floor(10.0 * worst["margin_gev"]) / 10.0},
                         "turn_on": {"model": files["study"], "bins": [{"bin": f"pileup {c['bin']}", "curve": curve_over(low, high, threshold, c)}
                                                                       for c in study["turn_on"][quantity]]}})
    # No offline cut is made on these: their efficiency is applied as measured.
    for quantity, online, used in (("second", ["l1_second", "hlt_second"], ["l1_dilepton", "dilepton"]), ("jet", ["l1_jet", "hlt_jet"], ["l1_jet", "jet"]),
                                   ("identification", ["identified"], ["single_lepton", "dilepton"])):
        bindings.append({"id": quantity, "variable": f"offline_{quantity}", "unit": "1" if quantity == "identification" else "GeV", "trigger_variables": online,
                         "paths": used, "turn_on_applied": True, "shape_uncertainty": 0.02, "object_multiplicity": 1})
    ids = {role: [s["id"] for s in study["samples"] if s["role"] == role] for role in ("optimization", "evaluation")}
    comparison = study["comparison"]["joint"]
    unlimited = {"rate_hz": "not-applicable", "bandwidth_Bps": "not-applicable"}
    return {
        "schema": "trigger-design/1", "mode": "new",
        "conditions": {"variables": [{"name": "pileup", "unit": "1", "low": 20.0, "high": 65.0}],
                       "bins": [{"id": c, "intervals": interval[c], "wall_clock_s": time} for c, (_, _, time) in COLUMNS.items()]},
        "prescale_columns": [{"id": c, "intervals": interval[c], "prescales": {p: PRESCALES[c].get(p, 1) for p in SEEDS}} for c in COLUMNS],
        "graph": {"stages": [
            {"id": "l1", "kind": "hardware", "after": [], "streaming": False, "budget": {**unlimited, **L1_BUDGET}, "dead_time": {"model": "none"},
             "inputs": [{"name": v, "kind": "primitive", "online_resolution": f"{NOISE[v]:g} GeV" if v in NOISE else f"{MET_NOISE[v]:g} GeV times sqrt(pileup)"}
                        for v in sorted(set().union(*map(variables_of, l1.values())))]},
            {"id": "hlt", "kind": "software", "after": ["l1"], "streaming": False, "budget": {**unlimited, **SOFTWARE_BUDGET}, "dead_time": {"model": "none"},
             "inputs": [{"name": v, "kind": "object", "online_resolution": f"{NOISE[v]:g} GeV" if v in NOISE else f"{MET_NOISE[v]:g} GeV times sqrt(pileup)"}
                        for v in sorted(set().union(*map(variables_of, hlt.values())) - {"identified"})]}],
            "streams": [{"id": "full", "event_content": "full event, size 0.8 MB plus 15 kB for each unit of pileup",
                         "event_size_bytes": 0.8e6 + 1.5e4 * mean_analysis_pileup()},
                        {"id": "reduced", "event_content": "online objects only", "event_size_bytes": REDUCED_EVENT_BYTES}]},
        "paths": paths,
        "samples": [{"id": i, "origin": "synthetic", "roles": [role] + ["rate"] * (role == "evaluation" and "_rate_" in i), "file": files[role],
                     "release_id": role}
                    for role in ids for i in ids[role]] + [{"id": "calibration", "origin": "synthetic", "roles": ["reference-sizing", "online-input"],
                                                            "file": files["study"],
                                                            "release_id": "calibration"}],
        "rate_estimate": {"source_class": "enhanced-bias-weighted", "samples": [i for i in ids["evaluation"] if "_rate_" in i],
                          "extrapolation": {"form": "none: every column has its own sample", "relative_uncertainty": 0.0},
                          "columns": stage_entries(menu["columns"], tables)},
        "efficiency_plan": plans, "offline_binding": bindings,
        "objective": {"family": "multi-signal", "figure_of_merit": "asimov-significance", "aggregation": "weighted",
                      "signals": [{"id": s, "weight": w} for s, w in SIGNALS.items()],
                      "live_fraction": {"included": False, "notes": "no stage has dead time in this model"}, "registration": files["decision"]},
        "optimization": {"search_space": [{"name": n, "kind": "categorical", "values": v} for n, v in FULL_SPACE.items()], "method": "grid",
                         "evaluations": report["search"]["evaluations"], "optimization_samples": ids["optimization"], "evaluation_samples": ids["evaluation"],
                         "search_run": files["search_run"], "pareto_file": files["study"],
                         "selection_rule": "largest mean significance of the two signals within every limit",
                         "optimism": {k: report["optimism"][k] for k in ("value", "uncertainty")},
                         "flatness": {"description": "largest relative change of the figure one level away in one gene, on the evaluation sample",
                                      "value": report["flatness"]["largest_relative_change"]},
                         "figure_of_merit_value": comparison["mean_significance"], "figure_of_merit_uncertainty": comparison["uncertainty"]},
        "online_inputs": {"data_model_agreement": [{"input": t["input"], "sample": "calibration",
                                                    "statistic": f"two-sample Kolmogorov-Smirnov distance, pileup column {t['column']}",
                                                    "value": t["distance"], "uncertainty": t["critical_distance"], "file": files["study"],
                                                    "notes": f"p = {t['p_value']:.3g}; uncertainty: smallest distance flagged at 1 %"}
                                                   for t in inputs["distributions"]],
                          "emulator_agreement": [{**row, "file": files["study"]} for row in inputs["emulator"]]},
        "robustness": [{"id": v["id"], "description": v["description"], "must_hold": v["must_hold"], "columns": stage_entries(v["rates"]),
                        "targets": [{"name": "mean significance relative to the nominal one", "value": v["relative_figure"],
                                     "minimum": v["minimum_relative_figure"]}]} for v in variations],
        "exposure_record": files["exposure"]}


ANALYSIS = "synthetic-collider-two-level"
# Invented times, in the order of the code: the objective is registered before the optimization sample is opened at 09:00. The evaluation sample is opened at
# 10:00 for the design that was chosen. The records of the run and of the design are written after that, because results.json holds both.
DECIDED, RECORDED = "2026-12-27T08:00:00Z", "2026-12-27T11:00:00Z"


def exposure_record(seed):
    return {"record_version": "1.0.0", "analysis": ANALYSIS, "previous_sha256": None,
            "source": {"snapshot_id": f"seed {seed} of run.py", "sha256": hashlib.sha256(str(seed).encode()).hexdigest()},
            "entries": [{"seq": i, "release_id": release, "via": {"kind": "session", "id": "run.py"}, "seen": ["synthetic"],
                         "time": f"2026-12-27T{hour}:00:00Z", "actor": "example script"}
                        for i, (release, hour) in enumerate((("calibration", "07"), ("optimization", "09"), ("evaluation", "10")), 1)]}


def objective_decision(seed):
    return {"record_version": "1.0.0", "decision_id": "objective", "analysis": ANALYSIS, "category": "selection",
            "decision": "largest mean Asimov significance of the two signals, weights " + ", ".join(f"{s} {w}" for s, w in SIGNALS.items())
                        + ", with every budget held in every pileup column",
            "actor": {"kind": "agent", "id": "example script"}, "time": DECIDED,
            "seen": {"through_seq": 1, "entries_sha256": entries_digest(exposure_record(seed), 1)}, "artifacts": []}


def envelope(kind, name, skill, extension):
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": f"{ANALYSIS}-{name}", "artifact_type": kind, "objective": f"{LABEL}: {name}",
            "bindings": {"experiments": [], "theory": []}, "versions": {"plugin": version, "contracts": CONTRACTS_VERSION, "profiles": {}},
            "provenance": {"producer_skill": skill, "created": RECORDED, "evidence_ids": []}, "inputs": [], "outputs": [],
            "status": ["synthetic", "unvalidated"], "unresolved_inputs": [], "extension": extension}


def write_project(out, content, parts, seed=SEED):
    """The design and the records that it names, as a project folder that contracts/trigger_design.py check accepts. content, parts: from results()."""
    def write(name, document):
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = (json.dumps(document, indent=1) + "\n").encode("utf-8")
        path.write_bytes(text)
        return {"ref": name, "sha256": hashlib.sha256(text).hexdigest()}
    files = {"study": write("results.json", content), "exposure": write("records/exposure.json", exposure_record(seed)),
             "decision": write("decisions/objective.json", objective_decision(seed))}
    for role in ("optimization", "evaluation"):     # the events are made again from the seed, not stored
        files[role] = write(f"samples/{role}.json", {"status": ["synthetic"], "made_by": "design_samples in run.py", "role": role, "seed": seed,
                                                     "events": EVENTS})
    files["search_run"] = write("artifacts/search_run.json", envelope("computational-run", "search", "hep-computing", {
        "input_manifest": [{"path": files[role]["ref"], "sha256": files[role]["sha256"]} for role in ("optimization", "evaluation")],
        "tools": [{"name": "trigger_selection_optimize.py", "version": CONTRACTS_VERSION}],
        "commands": ["python3 examples/trigger-collider-two-level/run.py" + (f" --seed {seed}" if seed != SEED else "")],
        "environment": repro.environment(), "seeds": {"study": seed, "single_lepton_efficiency": MEASUREMENT_SEED}, "tolerances": {},
        "exit_status": 0, "output_hashes": {files["study"]["ref"]: files["study"]["sha256"]}}))
    return write("artifacts/trigger_design.json", envelope("trigger-design", "design", "hep-measurement", plain(design_extension(**parts, files=files), 12)))


# ---------------------------------------------------------------------------------------------------- output
def margins(turn_on, design):
    """Distance of each offline cut above the plateau threshold (online threshold plus fitted offset), by pileup column."""
    cut = {"lepton": design["lepton_cut"], "met": design["met_cut"]}
    return {q: {c["bin"]: {"plateau_threshold_gev": design[s["online"]] + c["plateau_offset_gev"],
                           "margin_gev": cut[q] - design[s["online"]] - c["plateau_offset_gev"]}
                for c in turn_on[q]} for q, s in TURN_ON.items()}


def plain(value, digits=9):
    """NumPy numbers and arrays as JSON values, floats to 9 digits: the last ones can differ between platforms. The artifact takes 12, because its totals are
    recomputed from its tables."""
    if isinstance(value, dict):
        return {str(k): plain(v, digits) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [plain(v, digits) for v in value]
    value = value.item() if isinstance(value, np.generic) else value
    return float(f"{value:.{digits}g}") if isinstance(value, float) and math.isfinite(value) else value


def results(seed):
    """(content of results.json, the parts that design_extension needs)."""
    study = design_study(seed)
    closure_rng, input_rng, path_rng = np.random.default_rng([seed, 1]).spawn(3)
    joint, report, comparison = study["joint"], study["report"], study["comparison"]
    menu = menu_rates(rate_events_of(study["samples"], "evaluation"), study["l1"], software_logic(joint["hlt_lepton"], joint["hlt_met"]))
    chosen = {c["column"]: c for c in report["chosen"]["evaluation"]["columns"]}
    by_tool = {c["column"]: c["stages"][1] for c in menu["columns"]}
    variations = vary(study)
    measured = measure_paths(path_rng, study["l1"], software_logic(joint["hlt_lepton"], joint["hlt_met"]))
    closure = show_closure(closure_rng, closure_model())
    lepton = measure_lepton_path(joint)
    inputs = check_online_inputs(input_rng, study["l1"], joint)
    out = {
        "label": LABEL, "seed": seed, "l1": {"chosen": study["l1_menu"], "menus": study["l1_table"]},
        "turn_on": {q: [{k: v for k, v in c.items() if k != "curve"} for c in curves] for q, curves in study["turn_on"].items()},
        "joint_design": joint, "sequential_design": study["sequential"], "comparison": comparison,
        "sequential_with_other_acceptances": other_acceptances(study),
        "optimism": {k: v for k, v in report["optimism"].items() if k != "method"},
        "flatness": report["flatness"]["largest_relative_change"], "plateau_margins": margins(study["turn_on"], joint),
        "menu": {c: {"prescales": {p: PRESCALES[c].get(p, 1) for p in SEEDS}, "or_rate_hz": s["or_rate_hz"],
                     "or_rate_uncertainty_hz": s["or_rate_uncertainty_hz"],
                     "bandwidth_Bps": s["bandwidth_Bps"], "bandwidth_uncertainty_Bps": s["bandwidth_uncertainty_Bps"],
                     "paths": {p["path"]: {"rate_hz": p["rate_hz"], "unique_rate_hz": p["unique_rate_hz"]} for p in s["paths"]}} for c, s in by_tool.items()},
        "budgets": budgets(menu), "variations": [{k: v for k, v in row.items() if k != "rates"} for row in variations], "incremental": add_path(study),
        "online_inputs": inputs, "path_efficiencies": {p: {k: v for k, v in m.items() if k != "sizing"} for p, m in measured.items()},
        "largest_path_bias_check": judge_path_checks(measured),
        "single_lepton_efficiency": {k: v for k, v in lepton.items() if k != "sizing"}, "closure": closure}
    out["checks"] = {
        "budgets_hold": all_hold(menu), "variations_that_must_hold": all(v["budgets_hold"] and v["target_met"] for v in variations if v["must_hold"]),
        "both_tools_give_the_same_bandwidth": all(math.isclose(chosen[c]["bandwidth_Bps"], by_tool[c]["bandwidth_Bps"], rel_tol=1e-9) for c in COLUMNS),
        "joint_not_worse": comparison["gain"] >= -2.6 * comparison["paired_uncertainty"] - 1e-9,      # equal events, other rounding
        "cuts_on_the_plateau": all(b["margin_gev"] >= 0 for rows in margins(study["turn_on"], joint).values() for b in rows.values()),
        "reference_sizing_met": closure["sizing_meets_target"] and lepton["sizing_met"] and all(m["sizing_met"] for m in measured.values())}
    return plain(out), {"study": study, "variations": variations, "inputs": inputs, "lepton_measured": lepton, "paths_measured": measured}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "output",
                        help="folder of the results and the artifacts (default: output/ beside this file)")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    with repro.on():
        out, parts = results(args.seed)
        write_project(args.out, out, parts, args.seed)
    gain = out["comparison"]
    print(f"{LABEL}\njoint {out['joint_design']}\nsequential {out['sequential_design']['design']}\ngain in mean significance {gain['gain']:.3f} "
          f"+- {gain['paired_uncertainty']:.3f} (paired)\nchecks {out['checks']}")
    return 0 if all(out["checks"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
