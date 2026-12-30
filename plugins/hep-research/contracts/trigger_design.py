#!/usr/bin/env python3
"""Rules TD0 to TD13 of the trigger-design artifact (contracts 3.40.0, schema trigger-design/1), the
trigger-rate-table/1 reader, and the project-level check. Standard library only.

contracts/validate.py calls validate_extension() for every trigger-design. Budget verdicts are derived from the numbers
in the file; a verdict written in the artifact is ignored. Finding codes are trigger_design.td<N>_<name>:
  TD0  structure: acyclic stage graph, seeds from upstream, unique ids and rows of every keyed list, references resolve,
       physics paths reach an output stream, prescale columns (and condition bins) cover the operating range once
  TD1  every physics path has an efficiency plan (one with the operator 'accept': its seeds have) that meets its method's
       requirement, with a measured bias check; a check that is planned but not run is unresolved. The reference of a
       bootstrap accepts the events of the path and reaches further on the chain variable, by the logic and scores of both
       with the seeds that are on, in every prescale column; what fails only in columns that the sizing does not count is a
       warning. A reference that cuts on the probed variables is allowed
       where the path implies it by the logic, it accepts other events too, and its own inefficiency is stated
       (implied_reference). A plan of an 'accept' path measures the cuts of its seeds
  TD2  reference and unbiased paths have a budget share, and run wherever a plan counts on them; the sizing meets the target
       sigma in every bin
  TD3  OR rate and bandwidth of every stage equal the values recomputed from the exclusive bit-pattern table, which holds
       the same paths as the stage; those of a stage without paths equal what feeds it, and need no table;
       a stage of which one path accepts everything has the event rate of what feeds it, and rejects nothing
  TD4  every budget component holds with its headroom in every prescale column and must-hold variation, or on the mean over the
       columns where averaged_over_columns names it; live fractions
  TD5  offline cuts lie on the plateau over the whole selected range, or the turn-on is applied with a shape uncertainty; every
       physics path has its own binding for each variable that it or a seed of it cuts on
  TD6  optimization and evaluation samples are disjoint (or cross-fitted) and hold no measurement sample; [project] the
       objective was registered before the search ran. The method none states no search and needs no objective
  TD7  k-of-n and coincidence-veto logic with a window, or in a path of a class with one, states accidentals and the
       channel-independence test, a window multiplicity its accidental rate, a veto its losses; an unknown value is a warning here
  TD8  streaming and self-triggered stages keep a sized unreduced or randomly triggered fraction, in every prescale column; a
       streaming stage without paths, or whose paths all have the operator 'accept', rejects nothing and needs none
  TD9  under a non-synthetic experiment profile, or 'illustrative', every number has evidence_ids; [project] they resolve
  TD10 rates of the simulation source class make the design provisional
  TD11 the objective contains the live fraction, summed over condition bins, when it is below 0.99 in any bin
  TD12 event-level efficiencies built from factors declare the independence assumption and point to its test
  TD13 [project] data samples are in the exposure record; nothing a bound measurement-spec blinds was read
What a rule needs and a design leaves out, or names and does not link, is unresolved: a stage budget, dead-time model or
rates, the order of the stages, the seeds of a path behind other paths, robustness, objective and its figure of merit,
offline binding or its link to a trigger variable, rate or sizing samples, the file of a data sample, a data sample that no
block names, the cuts of a path or of its reference, the tag path, a reference path that no plan sizes. What completes the
description and decides no rule (uncertainties, the record of the search, limits, units of the live-time sum) is a
warning. tests/contracts/test_trigger_design_omissions.py removes and renames every field and lists those that no rule
needs, with the reason. A block that does not apply says 'not-applicable' (a stage without dead time: model none).
A path with seeds [] names no particular seed: every path of the stages that feed its own stage seeds it, so their cuts and
prescales count (TD1, TD2, TD5, TD8) as if they were all named. A plan or a binding whose analysis asks for some of them names
these in required_seeds; the rules then read these alone.
A reference whose prescale differs between the prescale columns is sized by column: sizing.bins[].columns.
Where every path of a stage is off (prescale 0, or that of all seeds) nothing is accepted, and no rate or live time is needed.
An 'illustrative' design (structure only) keeps TD0, TD9 and, where values are present, TD3 as errors; TD6 and TD13 do
not apply and the other rules are warnings. A listed 'unknown' a rule needs is unresolved and never an error, an unlisted one
an error.

Single-file validation opens no other file, so it reports the [project] parts and the {ref, sha256} form of TD3 as the
warning trigger_design.project_check_required. `check` runs them for every trigger-design of an artifacts folder. The
design names its files as {ref, sha256} relative to the project root; no file outside the root is read. The
label validated-in-scope is judged only here: a design that carries it while the check has an error or an unresolved
finding is the error trigger_design.validated_label_unsupported. Nothing is written into the design.

Usage: python3 contracts/trigger_design.py check [--root DIR] [--artifacts DIR] [--decisions DIR] [--exposure FILE]
           [--profiles-from PROJECT_CONFIG.json] [--protected]
       python3 contracts/trigger_design.py rate-table FILE
--artifacts defaults to --root; --root defaults to the deepest folder above every path given. --decisions and
--exposure state where the decision record and the exposure record must be; the design names both itself.
Exit codes: 0 ok, 1 errors, 3 unresolved only, 2 unreadable input or bad usage. Output: JSON report on stdout.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[1])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import functools
import hashlib
import itertools
import json
import math
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contracts import KNOWN_CAPABILITIES  # noqa: E402
from contracts.schema import Report, validate  # noqa: E402
from contracts.vocab import Vocabulary  # noqa: E402
from core.protected.guard import protected_main  # noqa: E402

ARTIFACT_TYPE = "trigger-design"
CONTRACT_FROM = "3.40.0"                  # the first contracts version that has the type
DEDUCTIONS_FROM = "3.41.0"                # from here on what a veto rejects and what a coincidence implies is deduced
RATE_TABLE_SCHEMA = "trigger_rate_table.json"
PROJECT_CHECK = "trigger_design.project_check_required"
ILLUSTRATIVE_WARNINGS = frozenset({1, 2, 4, 5, 7, 8, 10, 11, 12})  # rules an illustrative design gets as warnings
RATE_TOLERANCE = 1e-9
MAX_ROUNDING = 0.01                       # the largest declared_rounding the schema allows
DELTA_PLATEAU = 0.01
ACCIDENTAL_VALIDITY = 0.01                # n R tau up to which the leading-order accidental formula is used
VALIDITY_ROUNDING = 1e-9                  # the rounding of n R tau that still counts as the limit
LIVE_FRACTION_NEGLIGIBLE = 0.99
MAX_COVER_CELLS = 200000
MAX_BOXES = 500                           # alternatives of the logic of a path with its seeds that TD1 compares
MAX_SETTINGS = 256                        # settings of the conditions that are no threshold which TD1 tries for the events a reference misses
MAX_BOX_STEPS = 200000                    # comparisons of two boxes for one bootstrap plan
MAX_SETTING_STEPS = 120000                # the same in the settings, for each set of paths that are off; no limit on the time
MAX_OPEN_PRESCALES = 4                    # unknown prescales in one column of which TD1 tries every on and off
SAME_VALUE = 1e-12
REFERENCE_CUT_METHODS = ("orthogonal-reference", "subsystem-orthogonal", "unbiased-stream", "emulation-on-unbiased")
INJECTION_METHODS = ("waveform-injection", "calibration-source")
ACCEPTS = "accept"                        # the operator of a path without a condition
OPAQUE_NODES = ("external", "score", "window-multiplicity")  # their variables are those listed in cut_variables
ACCIDENTAL_FIELDS = ("rate_hz", "treatment", "window_convention", "window_s", "retriggering", "within_validity", "relative_bound")
LOGIC_PARAMETERS = {"window-multiplicity": ("minimum_multiplicity", "window_s"), "external": ("signal",), "random": ("rate_hz",)}
COINCIDENCE_NODES = ("k-of-n", "coincidence-veto")
ONE_RECORD_CLASSES = ("event", "score")   # a majority without a window in such a path counts objects of one event record
STATED_LIVE_FRACTION = ("simulated", "measured", "throttled")  # dead-time models whose live fraction is given and not computed
UNLIMITED_FIELDS = ("headroom", "threads_per_core", "averaged_over_columns", "verdict", "evidence_ids", "notes")  # of a budget
SEARCH_FIELDS = ("search_space", "evaluations", "evaluation_samples", "cross_fitting", "search_run", "pareto_file", "selection_rule", "optimism",
                 "flatness", "figure_of_merit_value", "figure_of_merit_uncertainty")  # what a design without a search cannot have
BACKGROUND_COUNTS = ("background_pass", "background_fail")
SAMPLE_ROLES = ("rate", "optimization", "evaluation", "reference-sizing", "online-input")
ANNOTATIONS = frozenset({"notes", "evidence_ids", "accidentals", "channel_independence", "random_veto_loss", "veto_self_inefficiency", "detectors", "counted"})
USAGE_COMPONENTS = ("cpu_s_per_event", "latency_s", "buffer_s", "buffer_bytes", "storage_or_downlink_Bps")


class UnknownInput(Exception):
    """A rule met the marker 'unknown' where it needs a number."""


def known(value):
    """value, or UnknownInput when it is the marker 'unknown'."""
    if value == "unknown":
        raise UnknownInput
    return value


def exceeds(value: float, limit: float, *terms: float) -> bool:
    """Whether value is above limit by more than the rounding of the numbers and of the terms the two were computed from."""
    if math.isinf(value) or math.isinf(limit):
        return value > limit
    return value - limit > SAME_VALUE * max(map(abs, (value, limit, *terms)))


# ---- the rate table (TD3)
def kept_fraction(shares: list, model: str) -> float:
    """Probability that at least one path of a raw pattern keeps the event; shares are 1/d (0 for a path switched off)."""
    if model == "coherent":  # one random number per event is shared: the loosest prescale decides
        return max(shares, default=0.0)
    if any(s >= 1.0 for s in shares):
        return 1.0
    return -math.expm1(math.fsum(math.log1p(-s) for s in shares))  # precise for shares far below 1 too


def table_totals(table: dict, prescales: dict, streams: dict) -> dict:
    """{"rate_hz", "bandwidth_Bps", "paths": {id: (rate, unique rate)}} after prescales, from exclusive bit patterns.
    prescales: path id -> 0 or a number of at least 1 (default 1); streams: path id -> output streams. ValueError names a table that cannot
    be evaluated, UnknownInput an unknown prescale, state or model; a total with an unknown term is 'unknown'."""
    raw = known(table["prescale_state"]) == "raw"
    model = known(table.get("prescale_model"))
    if raw and model is None:
        raise ValueError("raw bits need prescale_model")
    rates: list = []
    bandwidths: list = []
    per_path: dict = {}
    for pattern in table["patterns"]:
        fired = pattern["paths"]
        if not fired:  # the no-path pattern: rejected events
            continue
        rate, bandwidth = (math.nan if pattern[k] == "unknown" else pattern[k] for k in ("rate_hz", "bandwidth_Bps"))
        by_stream = pattern.get("stream_bandwidth_Bps")
        if by_stream is not None:
            written = {stream for path in fired for stream in streams.get(path, ())}
            if set(by_stream) != written:
                raise ValueError(f"pattern {fired}: stream_bandwidth_Bps has the streams {sorted(by_stream)}, its paths write "
                                 f"to {sorted(written)}")
            by_stream = {k: math.nan if v == "unknown" else v for k, v in by_stream.items()}
            total = math.fsum(by_stream.values())
            if not math.isnan(total + bandwidth) and not math.isclose(total, bandwidth, rel_tol=RATE_TOLERANCE):
                raise ValueError(f"pattern {fired}: stream bandwidths add up to {total:g}, bandwidth_Bps is {bandwidth:g}")
        share = {}
        for path in fired:
            prescale = known(prescales.get(path, 1)) if raw else 1
            share[path] = 1.0 / prescale if prescale else 0.0
        rates.append(rate * kept_fraction(list(share.values()), model) if raw else rate)
        if not raw:
            bandwidths.append(bandwidth)
        elif by_stream is not None:
            for stream, value in by_stream.items():
                writers = [share[p] for p in fired if stream in streams.get(p, ())]
                bandwidths.append(value * kept_fraction(writers, model))
        elif len({frozenset(streams.get(p, ())) for p in fired}) == 1:
            bandwidths.append(bandwidth * kept_fraction(list(share.values()), model))
        else:
            raise ValueError(f"pattern {fired}: its paths write to different streams, so raw bits need stream_bandwidth_Bps")
        for path in fired:
            others = [share[p] for p in fired if p != path]
            if not raw:
                alone = float(not others)
            elif model == "coherent":
                alone = max(0.0, share[path] - max(others, default=0.0))
            else:
                alone = share[path] * math.prod(1.0 - s for s in others)
            old = per_path.get(path, (0.0, 0.0))
            per_path[path] = (old[0] + rate * share[path], old[1] + rate * alone)
    def stated(value: float):
        return "unknown" if math.isnan(value) else value
    return {"rate_hz": stated(math.fsum(rates)), "bandwidth_Bps": stated(math.fsum(bandwidths)),
            "paths": {k: (stated(rate), stated(alone)) for k, (rate, alone) in per_path.items()}}


def passed_totals(table: dict) -> dict:
    """The totals of a stage without paths: it rejects nothing, so the events of the no-path pattern are those it passes on."""
    rows = [p for p in table["patterns"] if not p["paths"]]
    return {k: "unknown" if "unknown" in (values := [p[k] for p in rows]) else math.fsum(values) for k in ("rate_hz", "bandwidth_Bps")} | {"paths": {}}


def repeated_patterns(table: dict) -> list:
    """Patterns listed twice, or naming a path twice: the table is then not exclusive."""
    seen: set = set()
    out = []
    for pattern in table["patterns"]:
        key = frozenset(pattern["paths"])
        if key in seen or len(key) != len(pattern["paths"]):
            out.append(sorted(pattern["paths"]))
        seen.add(key)
    return out


def total_problems(table: dict, declared: dict, prescales: dict, streams: dict, tolerance, passed: bool = False) -> list:
    """[(severity, code suffix, message)]: the declared or_rate_hz, bandwidth_Bps and paths[] against the table. With the
    tolerance 'unknown' a difference that a declared rounding could explain is unresolved. passed: the stage has no paths."""
    largest = MAX_ROUNDING if tolerance == "unknown" else max(tolerance, RATE_TOLERANCE)
    twice = repeated_patterns(table)
    if twice:
        return [("error", "pattern_repeated", f"patterns {twice} are not exclusive: list each set of fired paths once")]
    try:
        totals = passed_totals(table) if passed else table_totals(table, prescales, streams)
    except UnknownInput:
        return [("unresolved", "input_unknown", "the prescales of the bit-pattern table are unknown")]
    except ValueError as exc:
        return [("error", "table_incomplete", str(exc))]
    out = []
    several = [sorted(p["paths"]) for p in table["patterns"] if p["bandwidth_Bps"] != 0 and "stream_bandwidth_Bps" not in p
               and len({s for path in p["paths"] for s in streams.get(path, ())}) > 1]
    if several:
        out.append(("warning", "stream_bandwidth_not_stated", f"the patterns {several[:5]} are written to several streams, and an event counts once "
                    "in each: give stream_bandwidth_Bps, so that the sum can be checked"))

    def compare(name: str, value, expected, code: str) -> None:
        if value is None:
            return
        if expected == "unknown":
            out.append(("unresolved", "input_unknown", f"{name}: the bit-pattern table holds an unknown value"))
        elif value == "unknown":
            out.append(("unresolved", "input_unknown", f"{name} is unknown; the table gives {expected:.12g}"))
        elif abs(value - expected) > largest * max(abs(value), abs(expected)):
            out.append(("error", code, f"{name} is {value:.12g}, the table gives {expected:.12g}"))
        elif tolerance == "unknown" and abs(value - expected) > RATE_TOLERANCE * max(abs(value), abs(expected)):
            out.append(("unresolved", "input_unknown", f"{name} is {value:.12g}, the table gives {expected:.12g}; the declared "
                                                       "rounding is unknown"))
    compare("or_rate_hz", declared["or_rate_hz"], totals["rate_hz"], "or_rate_mismatch")
    compare("bandwidth_Bps", declared["bandwidth_Bps"], totals["bandwidth_Bps"], "bandwidth_mismatch")
    for row in declared.get("paths", []):
        rate, unique = totals["paths"].get(row["path"], (0.0, 0.0))
        compare(f"rate_hz of path '{row['path']}'", row["rate_hz"], rate, "path_rate_mismatch")
        compare(f"unique_rate_hz of path '{row['path']}'", row.get("unique_rate_hz"), unique, "path_rate_mismatch")
    return out


def check_rate_table(doc, vocab: Vocabulary | None = None) -> Report:
    """Schema and consistency of a trigger-rate-table/1 document."""
    from contracts.validate import check_finite
    rep = validate(doc, RATE_TABLE_SCHEMA, vocab or Vocabulary())
    check_finite(doc, rep)
    if not rep.ok:
        return rep
    seen = set()
    for i, entry in enumerate(doc["entries"]):
        where = f"$.entries[{i}]"
        key = (entry["column"], entry["stage"])
        if key in seen:
            rep.add("error", where, "trigger_rate_table.entry_repeated", f"column and stage {key} are listed twice")
        seen.add(key)
        fired = {p for pattern in entry["table"]["patterns"] for p in pattern["paths"]}
        missing = sorted((fired | set(entry["prescales"])) - set(doc["paths"])) or sorted(fired - set(entry["prescales"]))
        if missing:
            rep.add("error", where, "trigger_rate_table.unknown_path",
                    f"paths {missing} need an entry in 'paths' (their streams) and in 'prescales'")
            continue
        # an entry without any path that gives a rate is that of a stage without paths
        passed = not fired and not entry["prescales"] and entry["or_rate_hz"] != 0
        try:
            problems = list(total_problems(entry["table"], entry, entry["prescales"], doc["paths"], RATE_TOLERANCE, passed))
        except (OverflowError, ZeroDivisionError) as exc:
            problems = [("error", "number_out_of_range", f"a number is too large or too small to compute with ({exc})")]
        for severity, code, message in problems:
            rep.add(severity, where, f"trigger_rate_table.{code}", message)
    if doc["source_class"] == "simulation" and "provisional" not in doc["status"]:
        rep.add("error", "$.status", "trigger_rate_table.not_provisional", "simulated rates carry the status 'provisional'")
    return rep


def read_rate_table(path) -> tuple[Report, dict | None]:
    """(report, document or None when it is invalid) of a trigger-rate-table/1 file."""
    rep = Report()
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        rep.add("error", "$", "trigger_rate_table.unreadable", f"cannot read {path}: {exc}")
        return rep, None
    rep = check_rate_table(doc)
    return rep, (doc if rep.ok else None)


# ---- helpers of the single-file rules
def all_true(states) -> bool | None:
    """all() of True, False and None (unknown): one False decides, otherwise one None leaves it open."""
    states = list(states)
    return False if False in states else (None if None in states else True)


def surely_overlap(variables: list, first: dict, second: dict) -> bool:
    """Whether two boxes share a part of the operating range for every value of their unknown edges. An interval that is not empty
    holds what lies just above its known low edge, and just below its known high edge; variables are independent."""
    def one(var: dict) -> bool:
        a, b = (box["intervals"].get(var["name"], {}) for box in (first, second))
        if "values" in var:
            held = [set(i.get("values", var["values"])) - {"unknown"} for i in (a, b)]
            return bool(held[0] & held[1])
        low, high = var["low"], var["high"]
        if "unknown" in (low, high):
            return False
        sides = [(i.get("low", low), i.get("high", high)) for i in (a, b)]
        lows, highs = ([s[k] for s in sides] for k in (0, 1))
        if "unknown" not in lows + highs:
            return exceeds(min(*highs, high), max(*lows, low))
        # the point just above the larger low edge, or just below the smaller high edge, lies in both
        above = "unknown" not in lows and all(h == "unknown" and not exceeds(max(lows), l) or h != "unknown" and exceeds(h, max(lows)) for l, h in sides)
        below = "unknown" not in highs and all(l == "unknown" and not exceeds(h, min(highs)) or l != "unknown" and exceeds(min(highs), l) for l, h in sides)
        return (above and low <= max(lows) and exceeds(high, max(lows))) or (below and exceeds(min(highs), low) and min(highs) <= high)
    return all(one(var) for var in variables)


def cover_problems(variables: list, boxes: list) -> list:
    """(kind, message) for every defect of the cover of the operating range by the boxes' intervals: 'interval' (a
    malformed one), 'gap', 'overlap' or 'open' (an edge or a value is unknown). Boxes are half-open, so a shared edge is no
    overlap; a side that a box leaves out does not restrict it. What the known edges show is found beside an unknown one."""
    problems = []
    allowed = {v["name"]: set(v["values"]) for v in variables if "values" in v}
    limits = {v["name"]: {"values"} if "values" in v else {"low", "high"} for v in variables}
    is_open = any("unknown" in (item.get("low"), item.get("high"), *item.get("values", []))
                  for item in [*variables, *(i for b in boxes for i in b["intervals"].values())])
    axes = []
    for var in variables:
        if "values" in var:
            axes.append([(var["name"], x) for x in var["values"] if x != "unknown"])
            continue
        if "low" not in var or "high" not in var:
            return [("interval", f"condition variable '{var['name']}' needs low and high, or values")]
        ends = [x for x in (var["low"], var["high"]) if x != "unknown"]
        low, high = (-math.inf if var["low"] == "unknown" else var["low"]), (math.inf if var["high"] == "unknown" else var["high"])
        edges = set(ends)
        for box in boxes:
            interval = box["intervals"].get(var["name"], {})
            edges |= {interval[k] for k in ("low", "high") if interval.get(k, "unknown") != "unknown"}
        inside = sorted(x for x in edges if low <= x <= high)
        axes.append([(var["name"], 0.5 * (a + b)) for a, b in zip(inside, inside[1:]) if exceeds(b, a, *ends)])
        if low >= high:
            return [("interval", f"operating range of '{var['name']}' is empty")]
    for box in boxes:
        for name, interval in box["intervals"].items():
            if set(interval.get("values", [])) - {"unknown"} - allowed.get(name, set()) and "unknown" not in allowed.get(name, ()):
                problems.append(("interval", f"'{box['id']}': interval of '{name}' has values that the variable has not"))
                continue
            sides = interval.get("low", "unknown"), interval.get("high", "unknown")
            if not ("unknown" in sides or sides[0] < sides[1]) or not set(interval) & limits.get(name, set()):
                problems.append(("interval", f"'{box['id']}': interval of '{name}' is empty, has the wrong kind of limits or "
                                             "names no condition variable"))
    left = [("open", "an edge or a value is unknown")] if is_open else []
    if problems:
        return problems + left
    if math.prod(len(a) for a in axes) > MAX_COVER_CELLS:
        return [("interval", "too many condition intervals to check the cover")]

    def contains(box: dict, cell) -> bool | None:
        """None: an unknown edge or value decides."""
        states: list = []
        for name, x in cell:
            interval = box["intervals"].get(name, {})
            if isinstance(x, str):
                values = interval.get("values", [x])
                states.append(True if x in values else None if "unknown" in values else False)
                continue
            low, high = interval.get("low", -math.inf), interval.get("high", math.inf)
            states += [None if low == "unknown" else low <= x, None if high == "unknown" else x < high]
        return all_true(states)
    unbounded = any("unknown" in (v.get("low"), v.get("high")) for v in variables)  # a cell may then lie outside the operating range
    for cell in itertools.product(*axes):
        found = [(b["id"], contains(b, cell)) for b in boxes]
        holders, perhaps = ([name for name, state in found if state is wanted] for wanted in (True, None))
        where = ", ".join(f"{n} = {x}" for n, x in cell)
        if not holders and not perhaps and not unbounded:
            problems.append(("gap", f"no interval covers {where}"))
        elif len(holders) > 1:
            problems.append(("overlap", f"{holders} both cover {where}"))
    if is_open and not any(kind == "overlap" for kind, _ in problems):
        problems += [("overlap", f"['{a['id']}', '{b['id']}'] overlap for every value of the unknown edges")
                     for a, b in itertools.combinations(boxes, 2) if surely_overlap(variables, a, b)]
    return problems + left


def live_fraction(dead_time: dict, entry: dict) -> float:
    """f_live of one stage and condition bin from its dead-time model."""
    model = known(dead_time["model"])
    if model in STATED_LIVE_FRACTION:
        return known(entry["live_fraction"])
    occupancy = known(entry["input_rate_hz"]) * known(dead_time["tau_s"])
    return math.exp(-occupancy) if model == "paralyzable" else 1.0 / (1.0 + occupancy)


def kept_share(sizing: dict) -> float:
    """The share of the reference sample that a sizing, or one column of a sizing bin, assumes: its fraction or 1/prescale."""
    return known(sizing["unreduced_fraction"]) if "unreduced_fraction" in sizing else 1.0 / known(sizing["prescale"])


def sizing_parts(sizing: dict, row: dict) -> list:
    """[(counts, block with the kept share)] of a sizing bin: one, or one per prescale column."""
    return [(part, part) for part in row["columns"]] if "columns" in row else [(row, sizing)]


def sizing_form(sizing: dict) -> list:
    """What a sizing lacks to be either of the two forms: one share and signal_probes in every bin, or columns in every bin."""
    def one_share(block: dict) -> bool:
        return ("prescale" in block) != ("unreduced_fraction" in block)
    if not any("columns" in row for row in sizing["bins"]):
        return ([] if one_share(sizing) else ["either prescale or unreduced_fraction"]) + \
            ([] if all("signal_probes" in row for row in sizing["bins"]) else ["signal_probes or columns in every bin"])
    alone = not {"prescale", "unreduced_fraction"} & set(sizing) and all(
        "columns" in row and not {"signal_probes", *BACKGROUND_COUNTS} & set(row) for row in sizing["bins"])
    return ([] if alone else ["one form: columns in every bin, with the share, the probes and the backgrounds there only"]) + \
        ([] if all(one_share(part) for row in sizing["bins"] for part in row.get("columns", [])) else
         ["either prescale or unreduced_fraction in every column"])


def assumed_shares(sizing: dict) -> dict:
    """{column id, or None for every column: the largest share of the reference sample that the sizing assumes there}. A
    column that counts no probes assumes none."""
    shares: dict = {}
    for row in sizing["bins"]:
        for part, block in sizing_parts(sizing, row):
            column = part.get("column")
            if column is not None and part["signal_probes"] == 0:
                continue
            shares[column] = max(shares.get(column, 0.0), kept_share(block))
    return shares


def kept_signal(sizing: dict, row: dict) -> float:
    """The signal probes of a sizing bin that the reference keeps, over all its columns."""
    return sum(known(part["signal_probes"]) * kept_share(block) for part, block in sizing_parts(sizing, row))


def sizing_sigma(sizing: dict, row: dict) -> float:
    """Predicted standard deviation of the efficiency of one sizing bin, from the sums over its columns."""
    signal, passing, failing = kept_signal(sizing, row), 0.0, 0.0
    for part, block in sizing_parts(sizing, row):
        kept = kept_share(block)
        passing += known(part.get("background_pass", 0.0)) * kept
        failing += known(part.get("background_fail", 0.0)) * kept
    eff = known(row["efficiency"])
    if signal <= 0:
        return math.inf
    estimate = known(sizing.get("background_estimate", "none"))
    background = (1.0 - eff) ** 2 * passing + eff ** 2 * failing
    if estimate == "sideband":
        background *= 1.0 + 1.0 / known(sizing["sideband_width_ratio"])
    variance = (eff * (1.0 - eff) / signal + background / signal ** 2) * known(sizing.get("weight_inflation", 1.0))
    variance = max(variance, 0.0)  # negative only for a weight inflation below 1, an error of its own
    if estimate == "fitted":
        variance += known(row["fitted_background_variance"])  # already that of the kept sample
    return math.sqrt(variance)


def boxes_overlap(first: dict, second: dict) -> bool:
    """Whether two sets of condition intervals have a common point; a variable or limit left out does not restrict."""
    for name in set(first) & set(second):
        a, b = first[name], second[name]
        if "values" in a and "values" in b:
            if not {known(x) for x in a["values"]} & {known(x) for x in b["values"]}:
                return False
            continue
        if not exceeds(min(known(x.get("high", math.inf)) for x in (a, b)), max(known(x.get("low", -math.inf)) for x in (a, b))):
            return False
    return True


def logic_nodes(node):
    """Every node of a logic tree."""
    if isinstance(node, dict):
        yield node
        for child in [*node.get("terms", []), node.get("veto")]:
            yield from logic_nodes(child)


def cut_variables(node: dict) -> set:
    """The variables a logic node itself depends on, as far as the design states them."""
    return (({node["variable"]} if "variable" in node else set()) | set(node.get("cut_variables", []))) - {"unknown"}


def is_opaque(node: dict) -> bool:
    """A node whose variables the design does not state, or not all of them."""
    if "unknown" in (node.get("variable"), *node.get("cut_variables", [])):
        return True
    hidden = node["op"] in OPAQUE_NODES or (node["op"] == "k-of-n" and not node.get("terms"))
    return hidden and "variable" not in node and "cut_variables" not in node


def evidence_ids(block: dict) -> list:
    """The evidence ids of an object; [] unless they are a list of strings (free-form blocks can hold anything)."""
    ids = block.get("evidence_ids")
    return ids if isinstance(ids, list) and ids and all(isinstance(i, str) for i in ids) else []


def without_not_applicable(ext: dict) -> tuple[dict, set]:
    """(the extension without the blocks that say 'not-applicable', the paths of those blocks)."""
    excluded: set[str] = set()

    def strip(block: dict, path: str, *keys: str) -> dict:
        found = {k for k in keys if block.get(k) == "not-applicable"}
        excluded.update(f"{path}{k}" for k in found)
        return {k: v for k, v in block.items() if k not in found}
    out = strip(ext, "", "offline_binding", "online_inputs", "robustness")
    out["graph"] = dict(ext["graph"], stages=[strip(s, f"graph.stages.{s['id']}.", "budget") for s in ext["graph"]["stages"]])
    if "efficiency_plan" in ext:
        out["efficiency_plan"] = [dict(p, sizing=strip(p["sizing"], f"efficiency_plan.{p['id']}.sizing.", "samples")) if "sizing" in p
                                  else p for p in ext["efficiency_plan"]]
    return out, excluded


def curve_at(curve: list, x: float) -> float:
    """The curve at x, which lies on it up to rounding."""
    x = min(max(x, curve[0]["x"]), curve[-1]["x"])
    a, b = next((a, b) for a, b in zip(curve, curve[1:]) if x <= b["x"])
    return a["efficiency"] + (b["efficiency"] - a["efficiency"]) * (x - a["x"]) / (b["x"] - a["x"])


def curve_range(curve: list, low: float, high: float) -> tuple[float, float]:
    """(minimum, maximum) of the piecewise-linear curve on [low, high]."""
    values = [curve_at(curve, low), curve_at(curve, high)] + [p["efficiency"] for p in curve if low < p["x"] < high]
    return min(values), max(values)


def uncovered_numbers(value, path: str, covered: bool = False):
    """Paths of the numeric leaves with no evidence_ids in an object that contains them."""
    if isinstance(value, dict):
        covered = covered or bool(evidence_ids(value))
        for key, item in value.items():
            yield from uncovered_numbers(item, f"{path}.{key}", covered)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from uncovered_numbers(item, f"{path}[{i}]", covered)
    elif isinstance(value, (int, float)) and not isinstance(value, bool) and not covered:
        yield path


def repeated_items(value, path: str):
    """(path, item) for every string that a list holds twice: seeds and feeding stages are added up, one by one."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from repeated_items(item, f"{path}.{key}".lstrip("."))
    elif isinstance(value, list):
        texts = [x for x in value if isinstance(x, str)]
        yield from ((path, x) for x in sorted({x for x in texts if texts.count(x) > 1} - {"unknown"}))
        for i, item in enumerate(value):
            yield from repeated_items(item, f"{path}[{i}]")


def names_place(entries, place: str) -> bool:
    """Whether a text of the list names this field of the extension by its full path, as $.extension.paths[6].budget_share,
    paths[6].budget_share or /extension/paths/6/budget_share."""
    pointer = "/extension/" + re.sub(r"\[(\d+)\]", r"/\1", place).replace(".", "/")
    forms = rf"(?<![\w.\]/-])(\$\.)?(extension\.)?{re.escape(place)}(?![\w\[]|[.-]\w)", rf"(?<![\w/-])\$?{re.escape(pointer)}(?![\w/-]|\.\w)"
    return any(re.search(form, str(entry)) for entry in (entries if isinstance(entries, list) else []) for form in forms)


def is_file_ref(value) -> bool:
    return isinstance(value, dict) and set(value) == {"ref", "sha256"}


def ref_key(item) -> tuple | None:
    return (item["ref"], item["sha256"]) if is_file_ref(item) else None


def file_refs(value, path: str):
    """(path, {ref, sha256}) for every file the design names."""
    if is_file_ref(value):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from file_refs(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from file_refs(item, f"{path}[{i}]")


# ---- the events that a path accepts (TD1, bootstrap)
# A region is a list of boxes, one for each alternative of the logic. A box is {key: (low, high)}: all its cuts hold. A key is
#   ("variable", name)                    a threshold
#   ("channel", name, n, j)               the j-th largest value among n channels that share a threshold: k of them are above it when
#                                         the k-th largest is, and k below it when the k-th smallest is
#   ("random", name of the path)          a random trigger, independent of everything else, with the limits (1, inf): it fired
#   ("opaque", text, variables, open)     a condition that is no threshold, with the limits (1, inf): it holds. variables are
#                                         those it depends on, None when the design does not state them; open: it holds an unknown
class TooManyBoxes(Exception):
    """The logic has more alternatives than TD1 compares."""


def plain(value):
    """A logic node without what only describes it; equal conditions give equal texts."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in sorted(value.items()) if k not in ANNOTATIONS}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return float(value) if isinstance(value, int) and not isinstance(value, bool) else value


class Condition(str):
    """The text that identifies a condition that is no threshold; `words` says it to a reader. `kind`: what it has in common with the same
    count of another strictness. `veto`: for a veto, the condition that rejects the event. `free`: more objects like those that its thresholds
    ask for always fulfil it."""
    words: str
    kind: str | None
    veto: dict | None
    free: bool


def condition(text: str, words: str, kind: str | None = None) -> Condition:
    out = Condition(text)
    out.words, out.kind, out.veto, out.free = words, kind, None, False
    return out


def in_words(node: dict) -> str:
    """A logic node for a message."""
    op, terms = node["op"], node.get("terms", [])
    listed = ", ".join(in_words(t) for t in terms[:4]) + (", ..." if len(terms) > 4 else "") or ", ".join(node.get("cut_variables", []))
    if op == "threshold":
        text = f"{node['variable']} {node['comparison']} {node['value']}"
    elif op in ("k-of-n", "window-multiplicity"):
        text = f"at least {node.get('k', node.get('minimum_multiplicity', 'unknown'))} " + (f"of {node['n']} channels" if op == "k-of-n" else "hits")
        text += f" ({listed})" if listed else ""
    else:
        text = f"{op} {node['signal']}" if "signal" in node else f"{op} of ({listed})" if listed else op
    return text + (f" within {node['window_s']} s" if "window_s" in node else "") + (" with a veto" if "veto" in node else "")


def opaque(stated, nodes: list, place: str, words: str | None = None) -> list:
    """The region of a condition that is no threshold. The same condition in two paths is the same key, unless it holds an
    unknown value: two unknown values need not be equal."""
    text = json.dumps(plain(stated), sort_keys=True)
    is_open = '"unknown"' in text
    hidden = any(is_opaque(n) for n in nodes)
    variables = None if hidden else frozenset(v for n in nodes for v in cut_variables(n))
    words = words or (stated if isinstance(stated, str) else in_words(nodes[0]))
    return [{("opaque", condition(f"{place} {text}" if is_open else text, words), variables, is_open): (1, math.inf)}]


def several_terms(node: dict) -> list:
    """The terms of a node that may be about several objects: a majority, a coincidence, or any node with a window."""
    joined = node["op"] in ("k-of-n", "window-multiplicity", "coincidence-veto") or (node["op"] == "and" and "window_s" in node)
    return node.get("terms", []) if joined and node.get("k", 2) != 1 else []


class Objects(NamedTuple):
    """The variables that may be about several objects of one event (two muons, the prompt and the delayed pulse), so that one name is not
    one number. some: a term of a majority or coincidence cuts on them, or the scores of two models have their name. Of such a variable the largest
    and the smallest value are two quantities: "one is at least 20" and "one is at most 10" do not exclude each other. unclear: two terms of one node
    name them, or two scores; a veto on such a variable need not be about the object that the path asks for."""
    some: frozenset = frozenset()
    unclear: frozenset = frozenset()

    def joined(self, other: Objects) -> Objects:
        return Objects(self.some | other.some, self.unclear | other.unclear)


def one_object(node: dict, objects: Objects) -> list | None:
    """The cuts of an `and` from both sides on a variable of several objects, one node for each such variable: they are about the same object, which
    its largest and smallest value do not say. None when they exclude each other."""
    limits: dict = {}
    for t in node["terms"]:
        if t["op"] == "threshold" and t["variable"] in objects.some and "unknown" not in (t["value"], t["comparison"], t.get("unit")) and "veto" not in t:
            limits.setdefault(t["variable"], {}).setdefault(t["comparison"], []).append(t)
    pairs = [(max(cuts[">="], key=lambda t: t["value"]), min(cuts["<="], key=lambda t: t["value"])) for cuts in limits.values() if len(cuts) == 2]
    if any(exceeds(low["value"], high["value"]) for low, high in pairs):
        return None
    return [{"op": "and", "terms": [low, high]} for low, high in pairs]


def only_cuts(node: dict) -> bool:
    """Whether a term is thresholds on one object and nothing else."""
    if node["op"] == "and":
        return not set(node) - ANNOTATIONS - {"op", "terms"} and all(map(only_cuts, node["terms"]))
    return node["op"] == "threshold" and not set(node) - ANNOTATIONS - {"op", "variable", "comparison", "value", "unit"}


def names_of_terms(node: dict) -> Counter:
    """How many terms of a majority or coincidence name each variable."""
    terms = several_terms(node)
    return Counter(v for term in terms for v in {v for n in logic_nodes(term) for v in cut_variables(n)}) if len(terms) > 1 else Counter()


def objects_of(logic) -> Objects:
    named = [names_of_terms(node) for node in logic_nodes(logic)]
    any_of = [names_of_terms(dict(node, k=2)) for node in logic_nodes(logic) if node["op"] == "k-of-n" and node["k"] == 1]
    return Objects(frozenset(v for names in named + any_of for v in names), frozenset(v for names in named for v, terms in names.items() if terms > 1))


def says_when(veto: dict) -> bool:
    """Whether a veto has a window of its own: it may then ask for hits before, or beside, those that the path counts."""
    return any("window_s" in node for node in logic_nodes(veto))


def joins_variables(veto: dict) -> bool:
    """Whether a veto joins cuts on several variables in an `and`: it may mean one object with all these properties (a forward jet with a high
    energy), while the path asks for them of different objects."""
    return any(node["op"] == "and" and len({v for n in logic_nodes(dict(node, veto=None)) for v in cut_variables(n)}) > 1 for node in logic_nodes(veto))


def vetoes_itself(box: dict, deduce: bool = True) -> bool:
    """Whether the box asks for a signal and has a veto on it: no event is in it, unless the veto has a window of its own (deduce)."""
    texts = {str(k[1]) for k in box if k[0] == "opaque"}
    timed = {str(k[1]) for k in box if k[0] == "opaque" and k[1].veto is not None and says_when(k[1].veto)} if deduce else set()
    return any(f'{{"veto": {text}}}' in texts - timed for text in texts)


def accepts_nothing(box: dict, objects: Objects) -> bool:
    """Whether a veto of the box rejects all that the rest of it asks for. False when that is not certain: for a veto with a window of its
    own, for one on several properties that may be those of one object, and for a plain one on a variable of several objects."""
    if vetoes_itself(box):
        return True
    for key in box:
        if key[0] == "opaque" and key[1].veto is not None and not key[3]:
            veto = key[1].veto
            own = objects_of(veto)
            if says_when(veto) or joins_variables(veto) or (objects.unclear - own.unclear) & {v for n in logic_nodes(veto) for v in cut_variables(n)}:
                continue
            try:
                if RegionPair([{k: limits for k, limits in box.items() if k != key}], node_region(veto, "veto", objects.joined(own))).nested():
                    return True
            except TooManyBoxes:
                continue
    return False


def both(first: dict, second: dict) -> dict | None:
    """The common part of two boxes, None when there is none."""
    out = dict(first)
    for key, (low, high) in second.items():
        old = out.get(key, (-math.inf, math.inf))
        low, high = max(low, old[0]), min(high, old[1])
        if exceeds(low, high):
            return None
        out[key] = (low, high)
    return out


def inside(box: dict, outer: dict) -> bool:
    return all(key in box and box[key][0] >= low and box[key][1] <= high for key, (low, high) in outer.items())


def either(boxes: list) -> list:
    """The boxes without those that lie in another one."""
    out: list = []
    for box in sorted(boxes, key=len):  # a box with fewer cuts can hold one with more
        if not any(inside(box, other) for other in out):
            out = [other for other in out if not inside(other, box)] + [box]
    if len(out) > MAX_BOXES:
        raise TooManyBoxes
    return out


def all_hold(regions: list) -> list:
    out = regions[0]
    for region in regions[1:]:
        if len(out) * len(region) > 4 * MAX_BOXES:
            raise TooManyBoxes
        out = [box for a in out for b in region if (box := both(a, b)) is not None]
        if len(region) > 1:  # one more cut on every box leaves few boxes inside others
            out = either(out)
    return out


def with_origin(node: dict, path: dict) -> dict:
    """A logic node with what its path says about it: a score node gets the model and working point, 'unknown' when not stated; a
    node that counts gets the detector parts (None: not stated) and, for the hits in a window, the class of the path."""
    out = {k: with_origin(v, path) if k == "veto" else [with_origin(t, path) for t in v] if k == "terms" else v for k, v in node.items()}
    if node["op"] == "score":
        return dict(out, **{k: path.get("score", {}).get(k, "unknown") for k in ("model", "working_point")})
    if node["op"] in ("k-of-n", "window-multiplicity"):
        parts = path.get("subsystems", ["unknown"])
        return dict(out, detectors=None if "unknown" in parts else frozenset(parts), counted=path["class"] if node["op"] == "window-multiplicity" else None)
    return out


def count_region(node: dict) -> list | None:
    """The region of a count of channels or hits that has no terms: at least so many of the same ones within a window. The number of
    channels, cut_variables and the class of the hits say which are counted. None when one of them is not stated."""
    least = node.get("k" if node["op"] == "k-of-n" else "minimum_multiplicity", "unknown")
    names, window = node.get("cut_variables", []), None if least == 1 else node.get("window_s", math.inf)  # one hit fits in any window
    needed = [least, *names, *(window if isinstance(window, list) else [window]), node.get("n", None if node["op"] == "window-multiplicity" else "unknown")]
    if not names or "unknown" in needed or node.get("terms") or (window == math.inf and node["op"] == "window-multiplicity"):
        return None
    identity = json.dumps(plain([node["op"], node.get("n"), sorted(names), node.get("counted")]))
    return [{("count", identity, frozenset(names), tuple(map(float, window)) if isinstance(window, list) else window): (least, math.inf)}]


def fits_in(window, other) -> bool:
    """Whether hits within the first window are within the second one. inf: no window; None: a count of one; a tuple: a width for each channel."""
    if window == other or None in (window, other) or other == math.inf:
        return True
    return not (isinstance(window, tuple) or isinstance(other, tuple) or exceeds(window, other))


def one_condition(node: dict, stated: dict, place: str) -> list:
    """What a node states beyond its operator and terms, as one condition together with its k, its window and the thresholds of its terms:
    two nodes are compared as wholes, never the k of one with the window of another. What must be equal is its identity; the rest
    is its strictness, of which `stricter` compares each part."""
    strictness: list = []

    def without_limits(part: dict) -> dict:
        out = {k: v for k, v in part.items() if k not in ANNOTATIONS}
        if part["op"] == "threshold" and part["comparison"] in (">=", "<="):
            strictness.append((part["comparison"], out.pop("value")))
        if part["op"] == "k-of-n":
            strictness.append((">=", out.pop("k")))
        if "terms" in part:
            out["terms"] = [without_limits(t) for t in part["terms"]]
        return out
    terms, further = node.get("terms", []), dict(stated)
    if node["op"] != "or":  # all of n terms are n of n
        strictness.append((">=", node.get("k", node.get("minimum_multiplicity", len(terms)))))
    if isinstance(further.get("window_s"), (int, float)):
        strictness.append(("<=", further["window_s"]))
        further["window_s"] = "one width"
    identity = [node["op"] if node["op"] in ("or", "window-multiplicity") else "count", node.get("n", len(terms)), node.get("counted"),
                [without_limits(t) for t in terms], further]
    text = json.dumps(plain(identity), sort_keys=True)
    if '"unknown"' in text or any(value == "unknown" for _, value in strictness):
        return opaque([identity, strictness], list(logic_nodes(node)), place, in_words(node))
    nodes = [dict(node, op="and"), *(n for t in terms for n in logic_nodes(t))]
    names = None if any(map(is_opaque, nodes)) else frozenset(v for n in nodes for v in cut_variables(n))
    return [{("node", condition(text, in_words(node)), names, tuple((sign, float(value)) for sign, value in strictness)): (1, math.inf)}]


def loosest_choices(terms: list, chosen: list) -> list:
    """The combinations without those that a looser one holds: of thresholds from one side on one variable, objects that pass some always pass as many of
    the loosest ones."""
    alike: dict = {}
    for i, t in enumerate(terms):
        plain_cut = t["op"] == "threshold" and only_cuts(t) and "unknown" not in (t["variable"], t["comparison"], t["value"], t.get("unit"))
        alike.setdefault((t["variable"], t["comparison"]) if plain_cut else i, []).append(i)
    for key, found in alike.items():
        if len(found) > 1:
            found.sort(key=lambda i: (terms[i]["value"], i) if key[1] == ">=" else (-terms[i]["value"], i))
    return [c for c in chosen if all(set(c) & set(found) == set(found[:len(set(c) & set(found))]) for found in alike.values())]


def several_at_once(terms: list, node: dict, place: str) -> list:
    """The condition that terms on the same variable hold with an object for each: two muons are more than the thresholds of both on one muon."""
    named = Counter(v for t in terms for v in {v for n in logic_nodes(t) for v in cut_variables(n)})
    alike = [t for t in terms if any(named[v] > 1 for n in logic_nodes(t) for v in cut_variables(n))]
    if not alike:
        return [{}]
    pair = one_condition({"op": "k-of-n", "k": len(alike), "n": len(alike), "terms": alike, "counted": node.get("counted")}, {}, place)
    return always_possible(pair) if all(map(only_cuts, alike)) else pair


def always_possible(region: list) -> list:
    """The region of a condition on several objects that holds in some event whatever the largest and smallest values are that its cuts allow:
    an event can have more objects between them."""
    for box in region:
        for key in box:
            key[1].free = True
    return region


def some_fit_in(most, window, least, other) -> bool:
    """Whether `least` of `most` hits within the first window are always within the second one: the hits in order fall into groups of `least`
    that share only their end points, and the shortest group is not longer than its part of the window."""
    if fits_in(window, other):
        return True
    if None in (window, other) or isinstance(window, tuple) or isinstance(other, tuple) or window == math.inf or not 1 < least <= most:
        return False
    return not exceeds(window / ((most - 1) // (least - 1)), other)


def coincidence_of(key: tuple) -> tuple | None:
    """(k, window, the hits counted, [(term, its limits)]) of a coincidence in which each channel has a term of its own; None for any other
    condition that `one_condition` gives."""
    op, n, counted, terms, further = json.loads(key[1])
    if op != "count" or n != len(terms) or further not in ({}, {"window_s": "one width"}):
        return None
    limits = iter(key[3])
    least, window = next(limits)[1], next(limits)[1] if further else math.inf

    def own_limits(term: dict) -> tuple:
        out = tuple(next(limits) for held in (term["op"] == "threshold" and "value" not in term, term["op"] == "k-of-n" and "k" not in term) if held)
        return out + tuple(limit for t in term.get("terms", []) for limit in own_limits(t))
    return least, window, counted, [(json.dumps(t, sort_keys=True), own_limits(t)) for t in terms]


def coincidence_implied(first: tuple, second: tuple) -> bool:
    """Whether the hits of the first coincidence always hold those of the second one. Channels that only the first one has may be among
    its hits; the others are then left for the second one."""
    strict, loose = coincidence_of(first), coincidence_of(second)
    if strict is None or loose is None or strict[2] != loose[2]:
        return False
    left, found = list(strict[3]), 0
    for text, limits in loose[3]:
        fit = [t for t in left if t[0] == text and stricter(t[1], limits)]
        held = next((t for t in fit if all(stricter(other[1], t[1]) for other in fit)), fit[0] if fit else None)  # the loosest one
        if held is not None:
            left.remove(held)
            found += 1
    sure = strict[0] - (len(strict[3]) - found)
    return loose[0] <= sure and some_fit_in(sure, strict[1], loose[0], loose[1])


def stricter(first: tuple, second: tuple) -> bool:
    """Whether every limit of the first is at least as strict as the same one of the second."""
    return all(not (exceeds(b, a) if sign == ">=" else exceeds(a, b)) for (sign, a), (_, b) in zip(first, second, strict=True))


def node_region(node: dict, place: str, objects: Objects | None = None) -> list:
    """The region of a logic node. What a node states beyond its operator and terms (a coincidence window, a veto, further cut
    variables) is a condition of its own beside the terms. A count also holds the detector parts of its path, if they are stated."""
    region = region_of(node, place, objects)
    if node.get("detectors") is None:
        return region
    names = {v for t in node.get("terms", []) for n in logic_nodes(t) for v in cut_variables(n)} or set(node.get("cut_variables", []))
    by_name = len(node.get("terms", [])) == node.get("n")  # each channel has a term of its own
    return all_hold([region, [{("parts", json.dumps([node["op"], node.get("n")]), frozenset(names), node["detectors"], by_name): (1, math.inf)}]])


def region_of(node: dict, place: str, objects: Objects | None) -> list:
    """node_region without the detector parts. objects: None for the reading of contracts 3.40.0, in which one name is always one number."""
    op, terms = node["op"], node.get("terms", [])
    region: list
    used = {"op", "terms"}
    if "veto" in node:  # it rejects the event, whatever the terms and their window are: a condition of its own
        bare, words = {k: v for k, v in node.items() if k != "veto"}, f"the veto {in_words(node['veto'])}"
        rejected = opaque({"veto": node["veto"]}, list(logic_nodes(node["veto"])), place, words)
        for key in rejected[0]:
            key[1].veto = node["veto"]
        return all_hold([region_of(bare, place, objects), rejected])
    if op == ACCEPTS:
        return [{}]
    if op == "threshold":
        if "unknown" in (node["variable"], node["comparison"], node["value"], node.get("unit")):
            return opaque(node, [node], place)
        used = {"op", "variable", "comparison", "value", "unit"}
        region = [{("variable", node["variable"]): (node["value"], math.inf) if node["comparison"] == ">=" else (-math.inf, node["value"])}]
        if objects is not None and node["variable"] in objects.some and node["comparison"] == "<=":
            region = [{("smallest", node["variable"]): (-math.inf, node["value"])}]
    elif op == "random":
        return [{("random", f"random trigger {place}"): (1, math.inf)}]
    elif op in ("and", "coincidence-veto"):
        region = all_hold([node_region(t, f"{place}.{i}", objects) for i, t in enumerate(terms)])
        if op == "and" and "window_s" not in node and objects is not None:
            same = one_object(node, objects)
            if same is None:
                return []
            region = all_hold([region, *(always_possible(one_condition(pair, {"of": "one object"}, place)) for pair in same)])
    elif op == "or":
        region = either([box for i, t in enumerate(terms) for box in node_region(t, f"{place}.{i}", objects)])
    elif op == "k-of-n" and "unknown" not in (node["k"], node["n"]) and len(terms) == node["n"]:
        used |= {"k", "n"}
        if math.comb(node["n"], node["k"]) > MAX_BOXES:
            raise TooManyBoxes
        parts = [node_region(t, f"{place}.{i}", objects) for i, t in enumerate(terms)]
        chosen = [list(c) for c in itertools.combinations(range(len(terms)), node["k"])]
        if objects is not None:
            chosen = loosest_choices(terms, chosen)
        pairs = [several_at_once([terms[i] for i in c], node, place) if objects is not None and "window_s" not in node else [{}] for c in chosen]
        region = either([box for c, pair in zip(chosen, pairs) for box in all_hold([*(parts[i] for i in c), pair])])
    elif op == "k-of-n" and "unknown" not in (node["k"], node["n"]) and len(terms) == 1 and terms[0]["op"] == "threshold":
        used |= {"k", "n"}
        j = node["k"] if terms[0]["comparison"] == ">=" else node["n"] - node["k"] + 1
        region = [{("channel", key[1], node["n"], j) if key[0] in ("variable", "smallest") else key: limits
                   for key, limits in box.items()} for box in node_region(terms[0], place, objects)]
    elif op in ("k-of-n", "window-multiplicity") and (counted := count_region(node)) is not None:
        used |= {"k", "n", "minimum_multiplicity", "window_s", "cut_variables"}
        region = counted
    else:
        return opaque(node, list(logic_nodes(node)), place)
    if op == "k-of-n" and terms and node["k"] == 1 and "window_s" in node:
        used |= {"window_s", "cut_variables"}  # one channel is in every window
    further = {k: v for k, v in node.items() if k not in used | ANNOTATIONS}
    if not further:
        return region
    if op == "threshold":
        return all_hold([region, opaque(further, [dict(node, op="and")], place, in_words(node))])
    return all_hold([region, one_condition(node, further, place)])


def settled(first: list, second: list, deduce: bool = True) -> tuple[list, list]:
    """Two regions in which every count is comparable. A count without terms of the same channels in the same window becomes a quantity of
    its own, of which the smaller number decides. Any other count becomes a condition that is no threshold, and brings with it each
    condition of the two regions that follows from it: the same count with a smaller number, a longer window or looser terms, each of them no
    stricter; a coincidence of some of its channels; and a smaller number in a shorter window, if so many hits are always that close together.
    Counts whose
    paths state different detector parts may be of two detectors: that is a condition on either side which the other one has not. The parts are
    those of the whole path, so channels that are named one by one are taken as others only if the two paths have no part in common. deduce: False
    for a design of contracts 3.40.0, in which a coincidence implies only the same one with looser limits."""
    found = {(key, box[key][0]) for box in first + second for key in box if key[0] in ("count", "node", "parts")}
    if not found:
        return first, second
    cut = {key[1] for box in first + second for key in box if key[0] in ("variable", "smallest", "channel")}
    sides = [{key[:2] for box in region for key in box} for region in (first, second)]
    counts = [(key, least) for key, least in found if key[0] == "count"]

    def comparable(group: tuple) -> bool:
        own = [key for key, _ in counts if key[:2] == group]
        if not all(fits_in(a[3], b[3]) for a in own for b in own):
            return False
        others = {name for key, _ in found if key[:2] != group and key[0] != "parts" for name in key[2] or ()}
        return group in sides[0] & sides[1] and not own[0][2] & (cut | others)
    same = {group: comparable(group) for group in {key[:2] for key, _ in counts}}

    def like(key: tuple) -> Condition:
        out = condition(f"{key[1]} {key[3]}", key[1].words, str(key[1]))
        out.free = key[1].free
        return out

    def follow(key: tuple, least) -> list:
        """The conditions that hold with this one."""
        if key[0] == "parts":
            alike = {k for k, _ in found if k[0] == "parts" and (k[2] & key[2] or (not k[2] and not key[2] and k[1] == key[1]))}
            others = [k for k in alike if k[3] != key[3] and not (k[4] and key[4] and k[3] & key[3])]
            words = f"the stated subsystems differ, so it may be another detector (here {sorted(key[3])})"
            return [("opaque", condition(f"count of {sorted(key[2])} {key[1]} in {sorted(key[3])}", words), key[2], False)] if others else []
        if key[0] == "node":
            return [("opaque", like(k), k[2], False) for k, _ in found
                    if k[0] == "node" and (k[:2] == key[:2] and stricter(key[3], k[3]) or deduce and coincidence_implied(key, k))]
        out = []
        for other, limit in counts:
            if other[:2] == key[:2] and limit <= least and (some_fit_in(least, key[3], limit, other[3]) if deduce else fits_in(key[3], other[3])):
                op, n, names, _ = json.loads(other[1])
                width = other[3] if other[3] is None or isinstance(other[3], tuple) else float(other[3])
                stated = {"op": op, "k": limit, "n": int(n or 0), "cut_variables": names} | ({} if width in (None, math.inf) else {"window_s": width})
                out.append(("opaque", condition(f"at least {limit} in {width} s: {other[1]}", in_words(stated)), other[2], False))
        return out

    def settle(box: dict) -> dict:
        out: dict = {}
        for key, limits in box.items():
            if key[0] == "count" and same[key[:2]]:
                out[key[:3]] = (max(limits[0], out.get(key[:3], limits)[0]), math.inf)
            elif key[0] in ("count", "node", "parts"):
                out.update(dict.fromkeys(follow(key, limits[0]), (1, math.inf)))
            else:
                out[key] = limits
        return out
    return [settle(b) for b in first], [settle(b) for b in second]


def concerns(key: tuple, variables: set) -> bool:
    """Whether a condition cuts on one of the variables."""
    return key[1] in variables or (key[0] == "count" and bool(key[2] & variables))


def on_grid(first: list, second: list) -> tuple[list, list]:
    """Two regions with the limits as positions among all limits of the key: 2i is the i-th value, 2i + 1 the gap behind it. Values
    that differ by rounding are one. A variable that is cut plainly and per channel, or in two sets of channels, is several
    quantities that may depend on each other: each such cut becomes a condition of its own."""
    def scale(key: tuple) -> tuple:
        return key[:3] if key[0] != "smallest" else ("variable", key[1])
    kinds: dict = {}
    for key in (k for box in first + second for k in box if k[0] != "opaque"):
        kinds.setdefault(key[1], set()).add(scale(key))

    def separate(box: dict) -> dict:
        out: dict = {}
        for key, (low, high) in box.items():
            if key[0] == "opaque" or len(kinds[key[1]]) == 1:
                out[key] = low, high
                continue
            words = f"{key[1]} " + " and ".join(f"{sign} {x}" for sign, x in ((">=", low), ("<=", high)) if not math.isinf(x))
            words += f" in {key[3]} of {key[2]} channels" if key[0] == "channel" else ""
            out["opaque", condition(f"{key} {(low, high)}", words), frozenset({key[1]}), False] = 1, math.inf
        return out
    first, second = [separate(b) for b in first], [separate(b) for b in second]
    values: dict = {}
    for box in first + second:
        for key, limits in box.items():
            values.setdefault(scale(key), set()).update(x for x in limits if not math.isinf(x))
    position: dict = {}
    for key, found in values.items():
        start, i = None, -1
        for x in sorted(found):
            if start is None or exceeds(x, start):
                start, i = x, i + 1
            position[key, x] = 2 * i

    def place(box: dict) -> dict:
        return {key: tuple(x if math.isinf(x) else position[scale(key), x] for x in limits) for key, limits in box.items()}
    return [place(b) for b in first], [place(b) for b in second]


def beside_path(tight: list, loose: list, variable: str, objects: Objects) -> list:
    """The alternatives of a reference that can accept an event which, but for this variable, the path accepts: the others say nothing about
    a turn-on in the variable."""
    rest = [{k: limits for k, limits in box.items() if not concerns(k, {variable}) and not may_follow(k, {variable})} for box in tight]
    return [box for box in loose if any((part := both(box, other)) is not None and not accepts_nothing(part, objects) for other in rest)]


def may_follow(key: tuple, variables: set) -> bool:
    """Whether a condition that is no threshold may depend on one of the variables."""
    return key[0] == "opaque" and (key[2] is None or bool(key[2] & variables))


class RegionPair:
    """The events of a path (tight) against those of its bootstrap reference (loose). Every answer is True, False or None: None
    when it depends on a condition that is no threshold and that the two do not share."""

    def __init__(self, tight: list, loose: list, steps: int = 0, deduce: bool = True):
        self.deduce = deduce
        self.tight, self.loose = on_grid(*([b for b in region if not vetoes_itself(b, deduce)] for region in settled(tight, loose, deduce)))
        self.channels: dict = {}                      # (name, n) -> the keys of its channels, the largest value first
        for key in sorted({k for box in self.tight + self.loose for k in box if k[0] == "channel"}, key=lambda k: k[3]):
            self.channels.setdefault(key[1:3], []).append(key)
        self.tight, self.loose = ([b for b in map(self.ordered, region) if b is not None] for region in (self.tight, self.loose))
        found = [{k for box in region for k in box if k[0] == "opaque"} for region in (self.tight, self.loose)]
        self.shared, self.tight_only, self.loose_only = found[0] & found[1], found[0] - found[1], found[1] - found[0]
        # counts of the same terms, of which neither implies the other: when all hits are simultaneous, each is what its terms say
        kinds = [{k[1].kind for k in keys} - {None} for keys in found]
        self.alike = {k for k in self.tight_only | self.loose_only if k[1].kind in kinds[0] & kinds[1]}
        self.free = {k for k in self.tight_only if k[1].free}  # the path has events that fulfil these, whatever its thresholds
        self.steps, self.most = steps, MAX_BOX_STEPS  # those of the same plan so far, and how many are allowed

    def count_step(self) -> None:
        self.steps += 1
        if self.steps > self.most:
            raise TooManyBoxes

    def ordered(self, box: dict) -> dict | None:
        """The box with the lower limits that follow from the order of the channels; None when no event has its limits. Where there is an object,
        the smallest value is not above the largest."""
        for key in [k for k in box if k[0] == "smallest" and ("variable", k[1]) in box]:
            (low, high), (least, most) = box[key], box["variable", key[1]]
            if low > most and not (math.isinf(high) and math.isinf(least)):
                return None
        if not any(k[0] == "channel" for k in box):
            return box
        box = dict(box)
        for keys in self.channels.values():
            if box.keys().isdisjoint(keys):  # no limit on these channels, so none follows
                continue
            low = -math.inf
            for key in reversed(keys):
                old = box.get(key, (-math.inf, math.inf))
                low = max(low, old[0])
                box[key] = (low, old[1])
                if low > old[1]:
                    return None
        return box

    def uncovered(self, box: Any, cover: list, start: int = 0) -> bool:
        """Whether an event of the box lies in no box of the cover: what the first box leaves over is cut into boxes, and each
        of them is compared with the others."""
        box = self.ordered(box)
        if box is None:
            return False
        for i in range(start, len(cover)):
            self.count_step()
            other = cover[i]
            if both(box, other) is None:
                continue
            for key, (low, high) in other.items():
                old = box.get(key, (-math.inf, math.inf))
                if old[0] < low and self.uncovered({**box, key: (old[0], low - 1)}, cover, i + 1):
                    return True
                if old[1] > high and self.uncovered({**box, key: (high + 1, old[1])}, cover, i + 1):
                    return True
                box = {**box, key: (max(old[0], low), min(old[1], high))}
                if (box := self.ordered(box)) is None:
                    break
            return False
        return True

    def within(self, region: list, cover: list) -> bool:
        return not any((i >= len(cover) or not inside(box, cover[i])) and self.uncovered(box, cover) for i, box in enumerate(region))

    def common(self, first: list, second: list):
        """The common boxes of two regions; first those of equal position, as the seeds that both have often are."""
        for shift in range(max(len(first), len(second))):
            for i, box in enumerate(first):
                self.count_step()
                if (i + shift) < len(second) and (part := both(box, second[i + shift])) is not None:
                    yield part
                if shift and i - shift >= 0 and i - shift < len(second) and (part := both(box, second[i - shift])) is not None:
                    yield part

    @staticmethod
    def when(region: list, true: set | frozenset = frozenset(), false: set | frozenset = frozenset()) -> list:
        """The region when these conditions hold and those do not."""
        return [{k: v for k, v in box.items() if k not in true} for box in region if not false & set(box)]

    def settings(self) -> list:
        """(true, false) for the conditions that both have: all hold, or none does. Mixtures may be impossible, so nothing is concluded
        from one."""
        common = self.shared | self.alike
        return [(common, frozenset()), (frozenset(), common)] if common else [(frozenset(), frozenset())]

    def nested(self) -> bool | None:
        """Whether every event of the path is one of the reference."""
        if self.within(self.when(self.tight, true=self.tight_only), self.when(self.loose, false=self.loose_only)):
            return True
        for true, false in self.settings():
            tight = self.surely(true, false)
            loose = self.when(self.loose, true | self.loose_only, false - self.loose_only)
            if not self.within(tight, self.beside_vetoes(loose) if self.deduce else loose):
                return False
        return None

    def surely(self, true: set | frozenset, false: set | frozenset) -> list:
        """The path where the shared conditions hold or not as given, without the alternatives that may be impossible there: those with a condition
        of their own that is no threshold, unless more objects always fulfil it; and where a pair of objects is taken not to exist, those with a cut
        on such an object, which with another cut can imply the pair."""
        free = self.free if not false else frozenset()
        names = {v for k in false if k[1].free for v in k[2] or ()}
        return [box for box in self.when(self.tight, true | free, false | (self.tight_only - free - true))
                if not names or not any(k[0] != "opaque" and concerns(k, names) for k in box)]

    def beside_vetoes(self, loose: list) -> list:
        """The reference without its cuts on variables on which the path has a veto: what the veto leaves may be what they ask for."""
        names = {v for box in self.tight for key in box if key[0] == "opaque" and key[1].veto is not None for v in key[2] or ()}
        return [{k: v for k, v in box.items() if k[0] == "opaque" or not concerns(k, names)} for box in loose]

    def looser(self) -> bool | None:
        """Of a reference that has every event of the path: whether it accepts others, too. A further known condition on either side says
        so, if it makes a difference; one with an unknown value may be the same as another one."""
        if self.within(self.loose, self.tight):
            return False
        largest = self.when(self.tight, true=self.tight_only)
        for true, false in self.settings():
            if not self.within(self.when(self.loose, true, false | (self.loose_only - true)), self.when(largest, true, false)):
                return True
        further = self.tight_only | self.loose_only
        return None if not further or any(k[3] for k in further) else True

    def open_conditions(self) -> tuple[bool, str]:
        """(whether one has an unknown value, the first of them in words): those that only one side has come first."""
        listed = [k for keys in (self.loose_only, self.tight_only, self.shared) for k in sorted(keys, key=str)]
        listed.sort(key=lambda k: "subsystems differ" not in k[1].words)
        words = list(dict.fromkeys(k[1].words for k in listed))
        return any(k[3] for k in listed), ": " + "; ".join(words[:3]) + (f"; and {len(words) - 3} more" if len(words) > 3 else "")

    def missed_in(self, variables: set) -> bool | None:
        """Whether the reference misses an event of the path because of its value of these variables: it accepts others with the
        same values of everything else. None: a condition that is no threshold may depend on them, or decides. The further conditions
        of the reference are tried twice, all of them true and all of them false, for the events it accepts and for those it misses. A
        mixture of true and false conditions may be impossible, so an event that is missed only there leaves the answer open."""
        free = {k for k in self.loose_only if not may_follow(k, variables) and not k[3]} - self.alike
        for of_path, answer in ((frozenset(), True), (self.tight_only, None)):
            for (true, false), holds in itertools.product(self.settings(), (free, frozenset()) if free else (free,)):
                tight = self.surely(true, false) if answer else self.when(self.tight, true | of_path, false | (self.tight_only - of_path - true))
                reached = [{k: v for k, v in box.items() if not concerns(k, variables)}
                           for box in self.when(self.loose, true | holds, false | (self.loose_only - holds - true))]
                loose = self.when(self.loose, true | (self.loose_only - (free - holds)), (false - self.loose_only) | (free - holds))
                if any(self.uncovered(box, loose) for box in self.common(tight, reached)):
                    return answer
        mixed = sorted(self.shared | self.loose_only, key=str)
        if any(may_follow(k, variables) for k in (*mixed, *self.tight_only)) or 2 ** len(mixed) > MAX_SETTINGS:
            return None
        everywhere = [{k: v for k, v in box.items() if not concerns(k, variables)} for box in self.loose]
        # counted from 0 with their own limit: they depend on no other column, and leave the comparisons of what follows as they are
        steps, most, self.steps, self.most = self.steps, self.most, 0, MAX_SETTING_STEPS
        try:
            for holds in itertools.product((True, False), repeat=len(mixed)):
                true = set(itertools.compress(mixed, holds))
                false = set(mixed) - true
                loose = self.when(self.loose, true, false)
                reached = self.when(everywhere, true, false)  # the same boxes as in loose, in the same order
                for box in self.when(self.tight, true | self.tight_only, false):
                    for i, other in enumerate(reached):
                        self.count_step()
                        part = both(box, other)
                        if part is None or inside(part, loose[i]):  # the usual case, and much faster to see than to cut the part
                            continue
                        if not any(inside(part, held) for held in loose) and self.uncovered(part, loose):
                            return None
        except TooManyBoxes:  # the other answers of this pair stand
            return None
        finally:
            self.steps, self.most = steps, most
        return False

    def reaches_further(self, variable: str) -> bool | None:
        """Whether, at some values of everything else at which the path accepts events, the reference accepts a value of the variable
        below all that the path accepts, or above all of them."""
        def open_above(region: list) -> list:
            return [{k: (v[0], math.inf) if concerns(k, {variable}) else v for k, v in box.items()} for box in region]

        def open_below(region: list) -> list:
            return [{k: (-math.inf, v[1]) if concerns(k, {variable}) else v for k, v in box.items()} for box in region]

        def everywhere(region: list) -> list:
            return [{k: v for k, v in box.items() if not concerns(k, {variable}) and not may_follow(k, {variable})} for box in region]
        # objects of another kind that every alternative asks for: the path accepts no event without them, and with them they say nothing here
        beside = {k for k in self.free if not may_follow(k, {variable}) and all(k in box for box in self.tight)}
        tight, loose = self.when(self.tight, beside, self.tight_only - beside), self.when(self.loose, true=self.loose_only)
        largest = everywhere(self.when(self.tight, true=self.tight_only))
        if all(self.within(loose, cover) or not any(self.uncovered(box, cover) for box in self.common(loose, largest))
               for cover in (open_above(tight), open_below(tight))):
            return False
        # one with an unknown value may be the same as another one, so nothing is concluded from the two being different
        free = {k for k in self.tight_only | self.loose_only if not may_follow(k, {variable}) and not k[3]} - self.alike
        for true, false in self.settings():
            loose = self.when(self.loose, true | (self.loose_only & free), false | (self.loose_only - free - true))
            for holds in ((True, False) if self.tight_only & free else (True,)):
                tight = self.when(self.tight, true | (self.tight_only if holds else self.tight_only - free), false | (frozenset() if holds else free))
                if any(self.uncovered(box, cover) for cover in (open_above(tight), open_below(tight))
                       for box in self.common(loose, everywhere(tight))):
                    return True
        return None


# ---- the single-file rules
class DesignRules:
    """The single-file rules on one trigger-design whose schema is valid."""

    def __init__(self, doc: dict, rep: Report):
        self.doc, self.rep = doc, rep
        self.ext, self.excluded = without_not_applicable(doc["extension"])
        from contracts.validate import _at_least
        self.deduce = _at_least(doc.get("contract_version"), DEDUCTIONS_FROM)
        self.status = set(doc.get("status", []))
        self.illustrative = "illustrative" in self.status
        ext = self.ext
        self.stages = {s["id"]: s for s in ext["graph"]["stages"]}
        self.streams = {s["id"] for s in ext["graph"]["streams"]}
        self.paths = {p["id"]: p for p in ext["paths"]}
        self.columns = {c["id"]: c for c in ext["prescale_columns"]}
        self.bins = {b["id"]: b for b in ext["conditions"].get("bins", ext["prescale_columns"])}
        self.samples = {s["id"]: s for s in ext.get("samples", [])}
        self.plans = {p["id"]: p for p in ext.get("efficiency_plan", [])}
        self.rates = ext.get("rate_estimate") or {}
        self.informative = False                      # whether rate_blocks() is at a variation that need not hold
        self.opened: dict = {}                        # {place: table} of the rate-table files, which only the project check opens
        self.views: dict = {}
        for name in ("sources", "prescales", "switched", "active_seeds", "with_seeds", "runs", "feeding", "seeds_feeding", "region",
                     "seed_region", "share_bounds", "stage_paths", "off"):
            # each path asks for its seeds again
            setattr(self, name, functools.lru_cache(maxsize=None)(getattr(self, name)))

    def add(self, rule: int, name: str, path: str, message: str, severity: str = "error") -> None:
        if (self.illustrative and rule in ILLUSTRATIVE_WARNINGS) or (
                severity == "unresolved" and self.informative and name != "variation_without_numbers"):  # without numbers it is no variation
            severity = "warning"
        self.rep.add(severity, f"$.extension.{path}", f"trigger_design.td{rule}_{name}", message)

    def narrowed(self, block: dict) -> DesignRules:
        """The rules on the events that a plan or a binding uses: a path of its required_seeds has these seeds only, and no
        stated kept share, since that holds for all events of the path."""
        required = block.get("required_seeds")
        if not required:
            return self
        key = tuple(sorted((k, tuple(v)) for k, v in required.items()))
        if key not in self.views:
            ext = self.doc["extension"]
            paths = [dict(p, seeds=required[p["id"]]) if p["id"] in required else p for p in ext["paths"]]
            columns = [dict(c, kept_shares={k: v for k, v in c.get("kept_shares", {}).items() if k not in required}) for c in ext["prescale_columns"]]
            self.views[key] = DesignRules(dict(self.doc, extension=dict(ext, paths=paths, prescale_columns=columns)), self.rep)
        return self.views[key]

    def accepts(self, path_id: str) -> bool:
        """Whether the path takes every event that reaches it."""
        return self.paths[path_id].get("logic", {}).get("op") == ACCEPTS

    def omitted(self, rule: int, name: str, path: str, message: str) -> None:
        """What the design does not state is unresolved, a warning under 'illustrative'."""
        self.add(rule, name, path, message, "warning" if self.illustrative else "unresolved")

    def unknown(self, rule: int, path: str, what: str) -> None:
        self.add(rule, "input_unknown", path, f"{what}: an input is unknown", "warning" if rule == 7 else "unresolved")

    def run(self) -> None:
        self.markers()
        self.structure()                                  # TD0
        if any(f.code.startswith("trigger_design.td0_") and f.severity == "error" for f in self.rep.findings):
            return                                        # the other rules follow the references TD0 found broken
        self.omissions()
        self.paths_that_never_fire()
        self.efficiency_plans()                           # TD1, TD2
        self.rate_totals()                                # TD3
        self.budgets()                                    # TD4
        self.plateaus()                                   # TD5
        self.optimization_samples()                       # TD6, single-file part
        self.coincidences()                               # TD7
        self.unreduced_samples()                          # TD8
        self.evidence()                                   # TD9, single-file part
        self.source_classes()                             # TD10
        self.live_time_objective()                        # TD11
        self.objective_statements()
        self.combinations()                               # TD12
        self.project_parts()

    def markers(self) -> None:
        """Every 'unknown' is listed in unresolved_inputs by its full path: a name that several fields have lists none of them."""
        from contracts.validate import _markers
        td7 = re.compile(r"\.(accidentals|channel_independence|random_veto_loss|veto_self_inefficiency)\b")
        for path, marker in _markers(self.ext, "$.extension"):
            if not names_place(self.doc.get("unresolved_inputs"), path.removeprefix("$.extension.")):
                self.rep.add("error", path, "trigger_design.unresolved_not_listed",
                             f"'{marker}' is not named in unresolved_inputs: list every open input with its full path")
            else:
                row = re.match(r"\$\.extension\.robustness\[(\d+)\]", path)
                known_enough = td7.search(path) or (row and self.ext["robustness"][int(row[1])]["must_hold"] is False)
                self.rep.add("warning" if known_enough else "unresolved", path, "trigger_design.input_unresolved",
                             f"'{marker}': listed in unresolved_inputs")

    def omissions(self) -> None:
        """The blocks that every design states, at least as 'not-applicable'."""
        for stage in self.stages.values():
            where = f"graph.stages.{stage['id']}"
            if not self.limits(stage) and f"{where}.budget" not in self.excluded:
                self.omitted(4, "budget_not_stated", where, "the stage states no budget limit: give one, or budget 'not-applicable'")
                rated = {c["column"] for c in self.rates.get("columns", []) for s in c["stages"] if s["stage"] == stage["id"]}
                left = sorted(c for c in set(self.columns) - rated if not self.idle(stage["id"], c))
                if self.rates and left:
                    self.omitted(4, "stage_rates_not_stated", where, f"no rates in columns {left}")
            if "dead_time" not in stage:
                self.omitted(4, "dead_time_not_stated", where, "the stage states no dead-time model: give one, or model 'none'")
        for block, rule in (("robustness", 4), ("offline_binding", 5)):
            if block not in self.ext and block not in self.excluded:
                self.omitted(rule, f"{block}_not_stated", block, f"the design has no {block}: give it, or 'not-applicable'")
        if self.rates and "samples" not in self.rates:
            self.omitted(13, "rate_samples_not_stated", "rate_estimate", "the samples behind the rates are not named")
        named = self.named_samples()
        for sample in self.samples.values():
            if sample["origin"] == "data" and set(sample["roles"]) - {"measurement"} and sample["id"] not in named:
                self.omitted(13, "sample_not_named", f"samples.{sample['id']}", f"no block names data sample '{sample['id']}' "
                             f"with the roles {sample['roles']}")
        for sample in self.samples.values():
            wrong = sorted({o["variable"] for o in sample.get("observables_read", []) if reversed_limits(o)})
            if wrong and not self.illustrative:
                self.add(13, "interval_reversed", f"samples.{sample['id']}.observables_read", f"low is above high for {wrong}: nothing would be read")
            uses = {role for role, names in self.sample_uses().items() if sample["id"] in names}
            stated = set(sample["roles"]) - {"measurement"}
            if uses and uses != stated:
                self.add(13, "sample_roles_differ", f"samples.{sample['id']}", f"the roles are {sorted(stated)}, the blocks that "
                         f"name the sample use it for {sorted(uses)}", "warning")
        self.online_inputs()

    def online_inputs(self) -> None:
        if "online_inputs" in self.excluded:
            return
        block = self.ext.get("online_inputs") or {}
        missing = [k for k in ("data_model_agreement", "emulator_agreement") if not block.get(k)]
        missing += [f"data_model_agreement.{row['input']}.{k}" for row in block.get("data_model_agreement", [])
                    for k in ("sample", "uncertainty", "file") if k not in row]
        missing += [f"emulator_agreement.{row['path']}.file" for row in block.get("emulator_agreement", []) if "file" not in row]
        used = {v for p in self.paths.values() for n in logic_nodes(p.get("logic")) for v in cut_variables(n)}
        used |= {i["name"] for s in self.stages.values() for i in s.get("inputs", [])}
        other = [row["input"] for row in block.get("data_model_agreement", []) if row["input"] not in used]
        if other:
            self.rep.add("warning", "$.extension.online_inputs", "trigger_design.online_input_not_linked",
                         f"{other} are neither the input of a stage nor a variable that a path cuts on")
        if missing:
            self.rep.add("warning", "$.extension.online_inputs", "trigger_design.online_inputs_not_stated",
                         f"the agreement of the online quantities in data, simulation and emulation lacks {missing}")

    @staticmethod
    def limits(stage: dict) -> dict:
        """The limits of the budget components of a stage, without those that do not apply."""
        return {k: v for k, v in stage.get("budget", {}).items()
                if k not in UNLIMITED_FIELDS and v != "not-applicable"}

    def sample_uses(self) -> dict:
        """{role: the samples that a block of the design names for it}."""
        block, online = self.ext.get("optimization") or {}, self.ext.get("online_inputs") or {}
        return dict(zip(SAMPLE_ROLES, (
            set(self.rates.get("samples", [])), set(block.get("optimization_samples", [])), set(block.get("evaluation_samples", [])),
            {s for plan in self.plans.values() for s in plan.get("sizing", {}).get("samples", [])},
            {r["sample"] for r in online.get("data_model_agreement", []) if "sample" in r})))

    def named_samples(self) -> set:
        """The samples that some block of the design names."""
        checks = {s for plan in self.plans.values() for s in plan.get("bias_check", {}).get("samples", [])}
        return checks.union(*self.sample_uses().values())

    # -- TD0
    def keyed_lists(self):
        """(path, rows, key fields) of every list whose rows are looked up by a key."""
        ext = self.ext
        for path, rows in (("graph.stages", ext["graph"]["stages"]), ("graph.streams", ext["graph"]["streams"]),
                           ("paths", ext["paths"]), ("prescale_columns", ext["prescale_columns"]),
                           ("conditions.bins", ext["conditions"].get("bins", [])), ("samples", ext.get("samples", [])),
                           ("efficiency_plan", ext.get("efficiency_plan", [])),
                           ("offline_binding", ext.get("offline_binding", [])), ("robustness", ext.get("robustness", [])),
                           ("objective.signals", (ext.get("objective") or {}).get("signals", []))):
            yield path, rows, ("id",)
        yield "conditions.variables", ext["conditions"]["variables"], ("name",)
        yield "optimization.search_space", (ext.get("optimization") or {}).get("search_space", []), ("name",)
        for stage in ext["graph"]["stages"]:
            yield f"graph.stages.{stage['id']}.inputs", stage.get("inputs", []), ("name",)
            yield f"graph.stages.{stage['id']}.unreduced_sample.columns", stage.get("unreduced_sample", {}).get("columns", []), ("column",)
        for plan in ext.get("efficiency_plan", []):
            rows = plan.get("sizing", {}).get("bins", [])
            yield f"efficiency_plan.{plan['id']}.sizing.bins", rows, ("bin",)
            for row in rows:
                yield f"efficiency_plan.{plan['id']}.sizing.bins.{row['bin']}.columns", row.get("columns", []), ("column",)
        for binding in ext.get("offline_binding", []):
            yield f"offline_binding.{binding['id']}.turn_on.bins", binding.get("turn_on", {}).get("bins", []), ("bin",)
        online = ext.get("online_inputs") or {}
        yield "online_inputs.data_model_agreement", online.get("data_model_agreement", []), ("input", "sample", "statistic")
        yield "online_inputs.emulator_agreement", online.get("emulator_agreement", []), ("path",)
        for where, block in self.rate_blocks():
            yield f"{where}.columns", block.get("columns", []), ("column",)
            yield f"{where}.live_time", block.get("live_time", []), ("stage", "condition_bin")
            yield f"{where}.targets", block.get("targets", []), ("name",)
            for column in block.get("columns", []):
                yield f"{where}.columns.{column['column']}.stages", column["stages"], ("stage",)
                for entry in column["stages"]:
                    yield f"{where}.columns.{column['column']}.{entry['stage']}.paths", entry.get("paths", []), ("path",)

    def structure(self) -> None:
        ext = self.ext
        for path, rows, key in self.keyed_lists():
            values = [v for v in (tuple(r.get(k) for k in key) for r in rows) if "unknown" not in v]
            for repeated in sorted({v for v in values if values.count(v) > 1}, key=str):
                self.add(0, "duplicate_id" if key == ("id",) else "repeated_row", path,
                         f"{', '.join(f'{k} {v!r}' for k, v in zip(key, repeated))} is used twice")
        for path, item in repeated_items({k: v for k, v in ext.items() if k != "experiment_fields"}, ""):
            self.add(0, "repeated_item", path, f"'{item}' is listed twice")
        if any(f.code == "trigger_design.td0_repeated_row" for f in self.rep.findings):
            return  # the checks below look rows up by their key
        self.references()
        self.acyclic("graph.stages", {k: s.get("after", []) for k, s in self.stages.items()})
        self.acyclic("paths", {k: p.get("seeds", []) for k, p in self.paths.items()})
        if not any(f.code in ("trigger_design.td0_cycle", "trigger_design.td0_unresolved_id") for f in self.rep.findings):
            self.stage_order()
            self.required_seeds()
            self.path_vetoes()
            for path in self.paths.values():
                if not self.reaches_stream(path["id"], set()):
                    self.add(0, "no_output_stream", f"paths.{path['id']}", f"{path['role']} path '{path['id']}' reaches no output stream",
                             "error" if path["role"] == "physics" else "warning")
        self.variable_names()
        for where, boxes in (("prescale_columns", ext["prescale_columns"]), ("conditions.bins", ext["conditions"].get("bins"))):
            if not boxes:
                continue
            found = cover_problems(ext["conditions"]["variables"], boxes)
            for kind, message in [f for f in found if f[0] != "open"][:5]:
                self.add(0, f"condition_{kind}", where, message)
            if any(kind == "open" for kind, _ in found):
                self.unknown(0, where, "cover of the operating range")
        if ext["mode"] == "incremental" and "existing_menu" not in ext:
            self.add(0, "existing_menu_missing", "existing_menu", "incremental mode names the existing menu and its paths")

    def stage_order(self) -> None:
        """What feeds each stage, and the seeds of a path, which come from its own stage or from one upstream. A field left out
        is reported unless one value alone is possible: a single stage without 'after' is the first, since an acyclic graph
        has one; a path has no seeds when no stage upstream has a path."""
        fed = {k: s.get("after", []) for k, s in self.stages.items()}
        linked = {x for v in fed.values() for x in v} | {p["stage"] for p in self.paths.values()}
        open_stages = [k for k, s in self.stages.items() if "after" not in s]
        if len(open_stages) > 1 or (open_stages and [] in (s.get("after") for s in self.stages.values())):
            self.omitted(0, "stage_order_not_stated", "graph.stages", f"name the stages that feed {open_stages} in 'after', or [] for none")
        for stage_id, after in fed.items():
            if len(fed) > 1 and not after and stage_id not in linked:
                self.add(0, "stage_not_connected", f"graph.stages.{stage_id}", "no path runs in the stage and it feeds no other stage", "warning")
        for path in self.paths.values():
            where, upstream = f"paths.{path['id']}", [path["stage"]]
            for current in upstream:
                upstream += [s for s in fed[current] if s not in upstream]
            possible = sorted(k for k, p in self.paths.items() if p["stage"] in upstream[1:])
            if "seeds" not in path and possible:
                self.omitted(0, "seeds_not_stated", where, f"the stages before '{path['stage']}' have the paths {possible}: name those "
                             "that seed this path, or [] for no particular one, which counts them all, since their cuts and prescales act on it")
            late = [s for s in path.get("seeds", []) if self.paths[s]["stage"] not in upstream]
            if late:
                self.add(0, "seed_not_upstream", where, f"the seeds {late} are in no stage that feeds '{path['stage']}'")
            skipping = [s for s in path.get("seeds", []) if s not in late and self.paths[s]["stage"] != path["stage"]
                        and s not in self.sources(path["stage"])[0]]
            if skipping:
                self.omitted(0, "seed_skips_stage", where, f"the events of the seeds {skipping} pass a stage in between: name the paths "
                             "there that accept them, since their cuts and prescales act too")

    def required_seeds(self) -> None:
        """The seeds that a plan or a binding requires are possible seeds of one of its own paths."""
        blocks = [(f"efficiency_plan.{p['id']}", p, {p["path"], p.get("reference_path")}) for p in self.plans.values()]
        blocks += [(f"offline_binding.{b['id']}", b, set(self.bound_paths(b))) for b in self.ext.get("offline_binding", [])]
        for where, block, own in blocks:
            for path_id, seeds in block.get("required_seeds", {}).items():
                if path_id not in own and "unknown" in own:
                    self.unknown(0, where, "path of the required seeds")
                    continue
                possible = self.seeds(path_id) if path_id in own else []
                wrong = [s for s in seeds if s not in possible]
                if wrong:
                    self.add(0, "required_seed_not_possible", f"{where}.required_seeds", f"{wrong} are no seeds of '{path_id}'" if path_id in own
                             else f"'{path_id}' is no path of this entry: only its own paths can require seeds, and only direct ones, not a seed of "
                                  "a seed")

    def path_vetoes(self) -> None:
        """A veto stands on a coincidence, or on the whole logic of a path that seeds select the events of: a first stage without a
        coincidence has nothing that a veto could be timed against."""
        for path in self.paths.values():
            for node in logic_nodes(path.get("logic")):
                whole = node is path["logic"] and node["op"] not in (ACCEPTS, "random") and not self.reads_unselected(path["id"])
                if "veto" in node and node["op"] not in COINCIDENCE_NODES and not whole:
                    self.add(0, "veto_not_allowed", f"paths.{path['id']}.logic", f"this '{node['op']}' has no veto: write it as 'coincidence-veto', or "
                             "put the veto on the whole logic of a path with seeds")

    def variable_names(self) -> None:
        """The rules compare variables by name and thresholds by value: one spelling and one unit per variable."""
        from contracts.validate import _norm_id
        units: dict = {}
        names = {v for p in self.paths.values() for v in p.get("probed_variables", [])}
        for path in self.paths.values():
            for node in logic_nodes(path.get("logic")):
                names |= cut_variables(node)
                if node["op"] == "threshold" and "unknown" not in (node.get("variable", "unknown"), node.get("unit")):
                    units.setdefault(node["variable"], set()).add(node.get("unit"))
        for binding in self.ext.get("offline_binding", []):
            names |= {binding["variable"], *binding.get("trigger_variables", [])}
        names |= {p["chain"]["variable"] for p in self.plans.values() if "chain" in p}
        names.discard("unknown")
        spelled: dict = {}
        for name in names:
            spelled.setdefault(_norm_id(name), []).append(name)
        for variants in sorted(sorted(v) for v in spelled.values() if len(v) > 1):
            self.add(0, "variable_spelled_differently", "paths", f"{variants} differ in case or separators only; the rules "
                     "treat them as different variables", "warning")
        for name in sorted(k for k, v in units.items() if len(v) > 1):
            self.add(0, "unit_differs", "paths", f"the thresholds on '{name}' have the units {sorted(map(str, units[name]))} "
                     "(None: not stated): write them in one unit")

    def references(self) -> None:
        ext = self.ext

        def resolve(path: str, ids, table, kind: str) -> None:
            for i in ids:
                if i is not None and i not in table:
                    self.add(0, "unresolved_id", path, f"'{i}' is not the id of a {kind}")
        for stage in self.stages.values():
            where = f"graph.stages.{stage['id']}"
            resolve(f"{where}.after", stage.get("after", []), self.stages, "stage")
            resolve(f"{where}.unreduced_sample.columns", [r["column"] for r in stage.get("unreduced_sample", {}).get("columns", [])],
                    self.columns, "prescale column")
            if "unreduced_sample" in stage and ext.get("efficiency_plan") is not None:
                resolve(f"{where}.unreduced_sample", [stage["unreduced_sample"]["sizing_plan"]], self.plans, "efficiency plan")
        for path in self.paths.values():
            where = f"paths.{path['id']}"
            resolve(where, [path["stage"]], self.stages, "stage")
            resolve(f"{where}.streams", path.get("streams", []), self.streams, "stream")
            resolve(f"{where}.seeds", path.get("seeds", []), self.paths, "path")
            for node in logic_nodes(path.get("logic")):
                self.logic_node(where, node, node is path["logic"])
            scores = [n for n in logic_nodes(path.get("logic")) if n["op"] == "score"]
            block = path.get("score", {})
            missing = [k for k in ("model", "working_point", "rate_stability_check") if k not in block]
            if missing and (path["class"] == "score" or scores):
                self.add(0, "logic_parameter_not_stated", f"{where}.score", f"a score path states {missing}", "warning")
            cuts = [n["value"] for n in scores if "value" in n and "working_point" in block]
            if any("unknown" not in (c, block["working_point"]) and not math.isclose(c, block["working_point"], rel_tol=SAME_VALUE) for c in cuts):
                self.add(0, "working_point_differs", f"{where}.score", "the logic cuts the score at another value than working_point", "warning")
        for column in self.columns.values():
            for key in ("prescales", "kept_shares"):
                resolve(f"prescale_columns.{column['id']}.{key}", column.get(key, {}), self.paths, "path")
        resolve("existing_menu.paths", (ext.get("existing_menu") or {}).get("paths", []), self.paths, "path")
        for plan in self.plans.values():
            where = f"efficiency_plan.{plan['id']}"
            resolve(where, {plan["path"], plan.get("reference_path")} - {"unknown"}, self.paths, "path")
            self.resolve_seeds(where, plan, resolve)
            resolve(f"{where}.bias_check.samples", plan.get("bias_check", {}).get("samples", []), self.samples, "sample")
            sizing = plan.get("sizing", {})
            resolve(f"{where}.sizing.samples", sizing.get("samples", []), self.samples, "sample")
            resolve(f"{where}.sizing.bins", [c["column"] for row in sizing.get("bins", []) for c in row.get("columns", [])], self.columns,
                    "prescale column")
        for binding in ext.get("offline_binding", []):
            resolve(f"offline_binding.{binding['id']}.paths", binding.get("paths", []), self.paths, "path")
            self.resolve_seeds(f"offline_binding.{binding['id']}", binding, resolve)
        optimization, online = ext.get("optimization") or {}, ext.get("online_inputs") or {}
        for key in ("optimization_samples", "evaluation_samples"):
            resolve(f"optimization.{key}", optimization.get(key, []), self.samples, "sample")
        resolve("online_inputs", [r.get("sample") for r in online.get("data_model_agreement", [])], self.samples, "sample")
        resolve("online_inputs", [r["path"] for r in online.get("emulator_agreement", [])], self.paths, "path")
        resolve("rate_estimate.samples", self.rates.get("samples", []), self.samples, "sample")
        for where, block in self.rate_blocks():
            for column in block.get("columns", []):
                resolve(f"{where}.columns", [column["column"]], self.columns, "prescale column")
                for entry in column["stages"]:
                    at = f"{where}.columns.{column['column']}.{entry['stage']}"
                    resolve(at, [entry["stage"]], self.stages, "stage")
                    named = {r["path"] for r in entry.get("paths", [])}
                    table = entry.get("pattern_table")
                    if isinstance(table, dict) and "patterns" in table:
                        named |= {p for pattern in table["patterns"] for p in pattern["paths"]}
                    resolve(at, sorted(named), {k for k, p in self.paths.items() if p["stage"] == entry["stage"]},
                            f"path of stage '{entry['stage']}'")
            for row in block.get("live_time", []):
                resolve(f"{where}.live_time", [row["stage"]], self.stages, "stage")
                resolve(f"{where}.live_time", [row["condition_bin"]], self.bins, "condition bin")

    def resolve_seeds(self, where: str, block: dict, resolve) -> None:
        for path_id, seeds in block.get("required_seeds", {}).items():
            resolve(f"{where}.required_seeds", [path_id, *seeds], self.paths, "path")

    def logic_node(self, where: str, node: dict, whole: bool) -> None:
        if node["op"] == ACCEPTS and (not whole or set(node) - {"op", "evidence_ids", "notes"}):
            self.add(0, "accept_with_condition", f"{where}.logic", "'accept' takes every event: it is the whole logic of a path and states no "
                     "term, variable, veto or other condition")
        needed = {"threshold": ("variable", "comparison", "value"), "and": ("terms",), "or": ("terms",), "k-of-n": ("k", "n"),
                  "coincidence-veto": ("terms", "veto")}.get(node["op"], ())
        missing = [k for k in needed if k not in node]
        if missing:
            self.add(0, "logic_incomplete", f"{where}.logic", f"'{node['op']}' needs {missing}")
        elif node["op"] == "k-of-n" and "unknown" not in (node["k"], node["n"]) and node["k"] > node["n"]:
            self.add(0, "logic_incomplete", f"{where}.logic", f"k = {node['k']} of n = {node['n']} can never fire")
        elif node["op"] == "coincidence-veto" and all(t == node["terms"][0] for t in node["terms"]) \
                and node["terms"][0]["op"] not in ("k-of-n", "and"):
            self.add(0, "terms_incomplete", f"{where}.logic", "a coincidence has several different terms, or one that is a majority", "warning")
        elif node["op"] == "k-of-n" and node["n"] != "unknown" and len(node.get("terms", [])) not in (0, 1, node["n"]):
            self.add(0, "terms_incomplete", f"{where}.logic", f"{len(node['terms'])} terms for n = {node['n']}: give one for each "
                     "channel, or a single one that all share", "warning")
        open_parameters = [k for k in LOGIC_PARAMETERS.get(node["op"], ()) if k not in node]
        if open_parameters:
            self.add(0, "logic_parameter_not_stated", f"{where}.logic", f"'{node['op']}' does not state {open_parameters}", "warning")

    def acyclic(self, where: str, edges: dict) -> None:
        left = {k: {x for x in v if x in edges} for k, v in edges.items()}
        while left:
            free = {k for k, v in left.items() if not v & set(left)}
            if not free:
                self.add(0, "cycle", where, f"{sorted(left)} depend on each other in a cycle")
                return
            left = {k: v for k, v in left.items() if k not in free}

    def reaches_stream(self, path_id: str, seen: set) -> bool:
        if path_id in seen:
            return False
        seen.add(path_id)
        return bool(self.paths[path_id].get("streams")) or any(
            self.reaches_stream(k, seen) for k in self.paths if path_id in self.seeds(k))

    def rate_blocks(self):
        """(path, block) for the rate estimate and every robustness variation."""
        if self.rates:
            yield "rate_estimate", self.rates
        for variation in self.ext.get("robustness", []):
            self.informative = variation["must_hold"] is False
            try:
                yield f"robustness.{variation['id']}", variation
            finally:
                self.informative = False

    def prescales(self, column_id: str) -> dict:
        chosen = self.columns[column_id].get("prescales", {})
        return {k: chosen.get(k, p.get("prescale", 1)) for k, p in self.paths.items()}

    def path_streams(self) -> dict:
        return {k: p.get("streams", []) for k, p in self.paths.items()}

    def switched(self, column_id: str, state) -> frozenset:
        """The paths with this prescale in a column: 0 or 'unknown'."""
        return frozenset(k for k, d in self.prescales(column_id).items() if d == state)

    def sources(self, stage_id: str) -> tuple[list, bool]:
        """(the paths whose events reach a stage, whether unselected events reach it too): every path of the stages that feed
        it. A stage without paths passes on what reaches it; the first stage reads everything."""
        found, everything = [], not self.stages[stage_id].get("after")
        for feeding in self.stages[stage_id].get("after", []):
            own = sorted(self.stage_paths(feeding))
            more, passed = (own, False) if own else self.sources(feeding)
            found += [p for p in more if p not in found]
            everything = everything or passed
        return found, everything

    def seeds(self, path_id: str) -> list:
        """The paths of which at least one accepted the events of this path. seeds [] names no particular one: they are then
        all sources of its stage."""
        path = self.paths[path_id]
        return self.sources(path["stage"])[0] if path.get("seeds") == [] else path.get("seeds", [])

    def reads_unselected(self, path_id: str) -> bool:
        """Whether events that no path selected reach the path."""
        path = self.paths[path_id]
        return "seeds" not in path or (not path["seeds"] and self.sources(path["stage"])[1])

    def active_seeds(self, path_id: str) -> list:
        """The seeds that bring events in: not those that every column switches off."""
        return [s for s in self.seeds(path_id) if not self.always_off(s)]

    def off(self, path_id: str, column_id: str) -> bool | None:
        """Whether the path keeps no event in the column: it, or every seed of it, is switched off. None: an unknown prescale
        decides."""
        own = self.prescales(column_id)[path_id]
        if own == 0:
            return True
        feeding = all_true(self.off(s, column_id) for s in self.seeds(path_id)) if not self.reads_unselected(path_id) else False
        return None if own == "unknown" and not feeding else feeding

    def always_off(self, path_id: str) -> bool:
        return all(self.off(path_id, c) for c in self.columns)

    def idle(self, stage_id: str, column_id: str) -> bool | None:
        """Whether nothing is accepted in the stage in this column: all its paths are off. A stage without paths passes on what
        reaches it, and is idle when the whole menu is off. None: an unknown prescale decides."""
        return all_true(self.off(p, column_id) for p in self.stage_paths(stage_id) or self.paths)

    def idle_bin(self, stage_id: str, bin_id: str) -> bool | None:
        """Whether the stage is idle in every prescale column that shares conditions with the condition bin."""
        states = {c: self.idle(stage_id, c) for c in self.columns}
        if all(state is False for state in states.values()):
            return False  # whatever the intervals are
        shared = []
        for column_id, state in states.items():
            try:
                if boxes_overlap(self.bins[bin_id]["intervals"], self.columns[column_id]["intervals"]):
                    shared.append(state)
            except UnknownInput:
                shared.append(None)
        return all_true(shared)

    def demand(self, idle: bool | None, rule: int, name: str, path: str, message: str, severity: str = "error") -> None:
        """Report what is missing where events are accepted; an unknown prescale leaves open whether they are."""
        if idle is None:
            self.unknown(rule, path, message)
        elif not idle:
            self.add(rule, name, path, message, severity)

    def cuts(self, path_id: str, own: bool = False) -> list:
        """The logic nodes that cut on a variable, of the path and (unless own) of every path that seeds it."""
        return [n for k in ([path_id] if own else self.with_seeds(path_id)) for n in logic_nodes(self.paths[k].get("logic"))
                if cut_variables(n)]

    def with_seeds(self, path_id: str) -> list:
        """The path and every path that seeds it, directly or through another seed."""
        found, seen, menus = [path_id], {path_id}, set()
        for current in found:
            seeds = self.active_seeds(current)
            if tuple(seeds) not in menus:  # paths with seeds [] share theirs
                menus.add(tuple(seeds))
                further = [s for s in seeds if s not in seen]
                found += further
                seen |= set(further)
        return found

    def runs(self, path_id: str, off: frozenset) -> bool:
        """Whether the path keeps events when these paths are switched off."""
        return path_id not in off and (self.reads_unselected(path_id) or any(self.runs(s, off) for s in self.seeds(path_id)))

    def feeding(self, path_id: str, off: frozenset = frozenset()) -> frozenset:
        """The path and every path that seeds it, directly or through another seed, when these paths are switched off."""
        return self.seeds_feeding(tuple(self.seeds(path_id)), off) | {path_id}

    def seeds_feeding(self, seeds: tuple, off: frozenset) -> frozenset:
        return frozenset().union(*(self.feeding(s, off) for s in seeds if self.runs(s, off)))

    def region(self, path_id: str, off: frozenset, objects: Objects | None = None) -> list:
        """The events that the path accepts by the stated logic when these paths are switched off: its own cuts, and those of at
        least one of its seeds. objects: the variables of several objects, None for the reading of contracts 3.40.0."""
        path = self.paths[path_id]
        own = node_region(with_origin(path["logic"], path), path_id, objects) if "logic" in path else opaque(
            f"logic of {path_id}", [{"op": "external"}], path_id)
        found = own if self.reads_unselected(path_id) else all_hold([self.seed_region(tuple(self.seeds(path_id)), off, objects), own])
        return found if objects is None else [box for box in found if not accepts_nothing(box, objects)]

    def claimed_region(self, path_id: str, off: frozenset, objects: Objects | None = None) -> list:
        """The events of the path that a plan measures: for a path that accepts everything, those of the seeds that it claims."""
        if not self.accepts(path_id) or self.reads_unselected(path_id):
            return self.region(path_id, off, objects)
        return either([box for s in self.claimed_seeds(path_id) if self.runs(s, off) for box in self.claimed_region(s, off, objects)])

    def seed_region(self, seeds: tuple, off: frozenset, objects: Objects | None = None) -> list:
        return either([box for seed in seeds if self.runs(seed, off) for box in self.region(seed, off, objects)])

    def objects(self, *path_ids: str) -> Objects:
        """The variables of several objects in these paths and those that feed them."""
        out = Objects()
        for path_id in path_ids:
            fed = self.feeding(path_id)
            for k in fed:
                out = out.joined(objects_of(self.paths[k].get("logic")))
            scores = self.two_scores(fed)
            out = out.joined(Objects(scores, scores))
        return out

    def share_bounds(self, path_id: str, column_id: str) -> tuple[float, float]:
        """(low, high) share of its own events that a path keeps in a column behind its prescale and those of its seeds, one
        of which must have accepted the event, whatever the column states. No seed or one: exact. Several: at most 1/d times
        min(1, sum of their shares); only 1/d times the smallest (0 for one switched off) is certain, since the events may
        have that seed alone."""
        own = known(self.prescales(column_id)[path_id])
        if own == 0:
            return 0.0, 0.0
        seeds = [self.share_bounds(s, column_id) for s in self.seeds(path_id)]
        if self.reads_unselected(path_id):
            seeds.append((1.0, 1.0))
        return min(s[0] for s in seeds) / own, min(1.0, math.fsum(s[1] for s in seeds)) / own

    def kept_share_range(self, path_id: str, column_id: str) -> tuple[float, float]:
        """share_bounds, or twice the kept share that the column states for this path, at most the upper bound. A stated share
        is an average over the events of the path that states it. The events of a later path that it seeds are other events,
        with another mixture of seeds, so the later path gets the bounds and not the stated share."""
        low, high = self.share_bounds(path_id, column_id)
        stated = self.columns[column_id].get("kept_shares", {}).get(path_id)
        return (min(known(stated), high),) * 2 if stated is not None else (low, high)

    def compare_kept_share(self, rule: int, name: str, where: str, share: float, path_id: str, columns: list | None = None) -> None:
        """share, which a sizing or a stage relies on, against what the path keeps in these columns, or in every column that does
        not switch it off (TD2 reports those that do)."""
        kept = {c: self.kept_share_range(path_id, c) for c in columns or self.columns}
        above = [c for c, (_, high) in kept.items() if (high > 0 or columns) and share > high * (1.0 + SAME_VALUE)]
        still_open = [c for c, (low, high) in kept.items() if c not in above and high > 0 and share > low * (1.0 + SAME_VALUE)]
        if above:
            self.add(rule, name, where, f"'{path_id}' with its seeds keeps less than the share {share:g} in columns {above}")
        if still_open:
            self.omitted(rule, "kept_share_not_stated", where, f"'{path_id}' has several seeds, and whether it keeps the "
                         f"share {share:g} depends on which of them accept its events: state kept_shares in columns {still_open}")

    def paths_that_never_fire(self) -> None:
        """A path whose cuts, vetoes and seeds exclude each other in every column in which it runs."""
        for path_id in self.paths:
            objects = self.objects(path_id)
            running = {self.switched(c, 0) & self.feeding(path_id) for c in self.columns if self.off(path_id, c) is not True}
            try:
                if running and not any(self.region(path_id, off, objects) for off in running):
                    self.add(0, "path_never_fires", f"paths.{path_id}", f"by the stated logic '{path_id}' accepts no event: its cuts, its vetoes and "
                             "what its seeds ask for exclude each other. Correct the cut or the veto; if they are about different objects or "
                             "times, give each its own variable name",
                             "error" if self.deduce else "warning")
            except TooManyBoxes:
                continue

    # -- TD1 and TD2
    def efficiency_plans(self) -> None:
        for path in self.paths.values():
            where = f"paths.{path['id']}"
            if path["role"] == "physics":
                accepts, unplanned = self.accepts(path["id"]), sorted(self.unplanned(path["id"]))
                if unplanned:
                    self.add(1, "plan_missing", where, f"physics path '{path['id']}' has no efficiency plan" if not accepts else
                             f"'{path['id']}' accepts every event of its seeds, of which {unplanned} have no efficiency plan: give them one, or "
                             f"give '{path['id']}' a plan that names in required_seeds the seeds that count")
                if "logic" not in path:
                    self.omitted(1, "path_logic_not_stated", where, f"physics path '{path['id']}' does not state its logic")
                probed = set(path.get("probed_variables", []))
                left = {k: sorted(v) for k, v in self.unprobed_cuts(path["id"]).items() if v}
                if not probed and not accepts:
                    self.add(1, "probed_variables_missing", where, f"physics path '{path['id']}' names no probed variable")
                elif left and "unknown" not in probed:
                    self.add(1, "cut_not_probed", where, f"no plan probes the variables {left}, on which the path or a seed that is no "
                             "physics path cuts", "warning")
                hidden = self.hidden_cuts(path["id"])
                silent = [p for p in hidden if p in self.claimed(path["id"]) and (self.paths[p]["role"] != "physics" or (p == path["id"] and "logic" in path))]
                if silent:
                    self.omitted(1, "path_cuts_not_stated", where, f"the logic of {silent} does not state the variables it depends on: give "
                                 "cut_variables, so that the probed variables and the offline bindings can be compared with them")
                unused = sorted(probed - {"unknown"} - {v for n in self.cuts(path["id"]) for v in cut_variables(n)})
                if unused and not hidden:
                    self.add(1, "probed_not_cut", where, f"neither the path nor a seed cuts on the probed variables {unused}", "warning")
                self.physics_path_off(where, path["id"])
        self.reference_paths()
        self.required_seeds_off()
        for plan in self.plans.values():
            where = f"efficiency_plan.{plan['id']}"
            try:
                self.narrowed(plan).plan_method(where, plan)
            except UnknownInput:
                self.unknown(1, where, f"requirement of method '{plan['method']}'")
            self.bias_check(where, plan)
            self.sizing(where, plan)

    def claimed_seeds(self, path_id: str) -> list:
        """The seeds whose events the design claims to measure: those that are on in some column. A path that accepts everything takes what
        its seeds give, named or not: beside physics paths the others (reference, unbiased, monitoring, calibration) add nothing to that claim."""
        seeds = [] if self.reads_unselected(path_id) else self.active_seeds(path_id)
        physics = [s for s in seeds if self.paths[s]["role"] == "physics"]
        return physics if physics and self.accepts(path_id) else seeds

    def deciding_seeds(self, path_id: str, measured: frozenset = frozenset()) -> list:
        """The seeds that decide which events a path with the operator 'accept' gets: those that cut, looked for through the seeds that
        accept everything or fire at random. Where unselected events reach the path there is none. A plan of a seed in `measured`
        measures everything before it."""
        queue = [s for s in self.claimed_seeds(path_id) if s not in measured]
        for seed in queue:
            if self.accepts(seed) or self.paths[seed].get("logic", {}).get("op") == "random":
                queue += [s for s in self.claimed_seeds(seed) if s not in queue and s not in measured]
        return [s for s in queue if not self.accepts(s) and self.paths[s].get("logic", {}).get("op") != "random"]

    def claimed(self, path_id: str) -> set:
        """The path with every seed whose cuts act on the events that it claims to measure. For a path that accepts everything, a seed with
        a plan ends its branch: the plan measures everything before it."""
        if not self.accepts(path_id):
            return set(self.with_seeds(path_id))
        planned = {p["path"] for p in self.plans.values()}
        return {path_id}.union(*({s} if s in planned else self.claimed(s) for s in self.claimed_seeds(path_id)))

    def probed(self, path_id: str) -> set:
        """The variables that a plan of the path measures. One that accepts everything loses events at its seeds, so a plan of its own
        measures their cuts."""
        seeds = self.deciding_seeds(path_id) if self.accepts(path_id) else []
        return set(self.paths[path_id].get("probed_variables", [])) | {v for s in seeds for n in self.cuts(s, own=True) for v in cut_variables(n)}

    def unplanned(self, path_id: str) -> set:
        """The paths at which the loss of events of this path has no plan: the path itself, or, when it accepts everything, its
        deciding seeds."""
        planned = {p["path"] for p in self.plans.values()}
        if path_id in planned:
            return set()
        return set(self.deciding_seeds(path_id, frozenset(planned))) if self.accepts(path_id) else {path_id}

    def unprobed_cuts(self, path_id: str) -> dict:
        """{path or seed: its cut variables that neither the path nor a plan of the seed probes}. A physics seed has its own plan. A seed
        that the plans and the bindings of the path all leave out with required_seeds does not count."""
        planned = {p["path"] for p in self.plans.values()}
        probed = set(self.paths[path_id].get("probed_variables", [])).union(
            *(self.narrowed(p).probed(path_id) for p in self.plans.values() if p["path"] == path_id))
        plans = [p for p in self.plans.values() if p["path"] == path_id]
        bindings = [b for b in self.ext.get("offline_binding", []) if path_id in self.bound_paths(b)]
        views = [self.narrowed(b) for b in plans + bindings] if plans and bindings else [self]
        out = {}
        for k in sorted(set().union(*(view.claimed(path_id) for view in views))):
            if k == path_id or self.paths[k]["role"] != "physics":
                own = set(self.paths[k].get("probed_variables", [])) if k in planned else set()
                out[k] = {v for n in self.cuts(k, own=True) for v in cut_variables(n)} - probed - own
        return out

    def hidden_cuts(self, path_id: str) -> list:
        """The path and those of its seeds whose logic, or the variables of it, the design does not state."""
        return [p for p in self.with_seeds(path_id)
                if "logic" not in self.paths[p] or any(is_opaque(n) for n in logic_nodes(self.paths[p]["logic"]))]

    def physics_path_off(self, where: str, path_id: str) -> None:
        if self.always_off(path_id):
            self.add(1, "physics_path_switched_off", where, f"'{path_id}' or every seed of it is switched off in every column", "warning")

    def required_seeds_off(self) -> None:
        """A path runs, and the seeds that a plan or a binding requires of it do not: in every column, or in some that count."""
        found: dict = {}                                  # (path, its required seeds) -> the columns that count
        blocks = [(p, [p["path"]], self.counted(p)) for p in self.plans.values()]
        blocks += [(b, self.bound_paths(b), set()) for b in self.ext.get("offline_binding", [])]
        for block, path_ids, counted in blocks:
            for path_id in path_ids:
                view = self.narrowed(block)
                off = {c for c in self.columns if view.off(path_id, c) and not self.off(path_id, c)}
                used = {c["column"] for c in self.rates.get("columns", []) for entry in c["stages"]
                        if entry["stage"] == self.paths[path_id]["stage"] and self.path_rate(entry, c["column"], path_id) > 0}
                if off:
                    key = path_id, json.dumps(block["required_seeds"], sort_keys=True), view.always_off(path_id)
                    found[key] = found.get(key, set()) | (off & (counted | used))
        for (path_id, seeds, everywhere), columns in sorted(found.items()):
            if everywhere:
                self.add(1, "physics_path_switched_off", f"paths.{path_id}", f"the required seeds {seeds} are switched off in every column", "warning")
            elif columns:
                self.add(1, "required_seed_switched_off", f"paths.{path_id}", f"the required seeds {seeds} are switched off in columns {sorted(columns)}, "
                         "which the sizing or the rates count", "warning")

    def plan_method(self, where: str, plan: dict) -> None:
        method = known(plan["method"])
        reference: Any = plan.get("reference_path")
        if method in INJECTION_METHODS:
            if "injection" not in plan:
                self.add(1, "injection_missing", where, f"{method} describes what is injected, where and at what rate")
            return
        if method == "tag-and-probe":
            objects = plan.get("tag_and_probe")
            if objects is None:
                self.add(1, "tag_and_probe_missing", where, "declare the tag object, the probe object and what fired the event")
            elif known(objects["event_fired_by"]) != "tag":
                self.add(1, "probe_fires_event", where, "the tag, not the probe, fires the event of a tag-and-probe sample")
            if reference is None:
                self.omitted(1, "tag_path_not_stated", where, "name the path that the tag fires as reference_path: its prescale "
                                                              "reduces the sample")
            return
        if method == "simulation":
            return  # bias_check asks for a comparison with data
        if method == "emulation-on-unbiased" and "online_inputs" not in self.excluded and plan["path"] not in {
                r["path"] for r in (self.ext.get("online_inputs") or {}).get("emulator_agreement", [])}:
            self.add(1, "emulator_agreement_missing", where, f"online_inputs has no emulator agreement of '{plan['path']}'", "warning")
        if known(reference) is None or reference == plan["path"]:
            self.add(1, "reference_missing", where, f"{method} needs a reference path other than the measured path")
            return
        if "both_fired_rule" not in plan:
            self.add(1, "both_fired_rule_missing", where,
                     "state how an event that fires both the reference and the physics path is counted", "warning")
        probed = self.probed(plan["path"])
        self.shared_seeds(where, plan["path"], reference)
        if not self.paths[reference].get("streams"):
            self.add(1, "reference_not_written", where, f"'{reference}' writes to no stream itself: the sample holds only what another "
                                                        "path accepted", "warning")
        if method == "subsystem-orthogonal":
            self.separate_subsystems(where, plan["path"], reference)
        if method in REFERENCE_CUT_METHODS and "implied_reference" in plan:
            return self.implied_reference(where, plan)
        if "implied_reference" in plan:
            self.add(1, "implied_reference_not_read", where, f"implied_reference has no meaning for the method {method}, whose chain says whether "
                     "the path implies the reference", "warning")
        if method in REFERENCE_CUT_METHODS:
            shared = sorted(probed & {v for n in self.cuts(reference) for v in cut_variables(n)})
            if shared:
                self.add(1, "reference_not_independent", where, f"reference '{reference}' cuts on the probed variables {shared}")
            hidden = self.hidden_cuts(reference)
            if hidden:
                self.omitted(1, "reference_cuts_not_stated", where, f"the variables {hidden} depend on are not stated, so the "
                             "independence of the reference is open: give their logic, with cut_variables where it is opaque")
            return
        chain = plan.get("chain")                         # bootstrap
        if chain is None:
            self.add(1, "chain_missing", where, "a bootstrap declares its chain: the variable and whether T2 implies T1")
            return
        if chain["nested"] is False and "non_nested_term" not in chain:
            self.add(1, "non_nested_term_missing", where, "T2 does not imply T1: give the measured non-nested term")

        self.by_column(where, plan, functools.partial(self.compare_regions, chain=chain), "the reference is looser and T2 implies T1")
        if "unknown" in (chain["variable"], chain["nested"]):
            self.unknown(1, where, "chain")

    def shared_seeds(self, where: str, path_id: str, reference: str) -> None:
        """A seed that both paths have rejects events of which neither sample knows. A physics seed without a plan has its own error."""
        both_have = (self.claimed(path_id) if self.accepts(path_id) else set(self.with_seeds(path_id))) & set(self.with_seeds(reference)) - {path_id, reference}
        planned = {p["path"] for p in self.plans.values()}
        blind = sorted(s for s in both_have - planned if self.paths[s]["role"] != "physics"
                       and ("logic" not in self.paths[s] or self.cuts(s, own=True) or any(map(is_opaque, logic_nodes(self.paths[s]["logic"])))))
        if blind:
            self.add(1, "shared_seed_not_measured", where, f"'{path_id}' and '{reference}' both take the events of the seeds {blind}, which no plan measures: "
                     "the events that these reject are in neither sample", "warning")

    def separate_subsystems(self, where: str, path_id: str, reference: str) -> None:
        """subsystem-orthogonal: the path uses no detector part that its reference or a seed of the reference uses. The loss at a seed
        of the path belongs to this plan unless the seed has its own plan; that of a seed of both is in neither sample (shared_seeds)."""
        def selects(k: str) -> bool:
            return "logic" not in self.paths[k] or self.paths[k]["logic"]["op"] not in (ACCEPTS, "random")
        selecting, planned = [k for k in self.with_seeds(reference) if selects(k)], {p["path"] for p in self.plans.values()}
        measured = self.deciding_seeds(path_id) if self.accepts(path_id) else [path_id]
        measured += [k for k in self.with_seeds(path_id)[1:] if selects(k) and k not in {*planned, *self.with_seeds(reference), *measured}
                     and k in self.claimed(path_id)]
        parts = {k: set(self.paths[k].get("subsystems", [])) for k in [*measured, *selecting]}
        silent = sorted(k for k, names in parts.items() if not names)
        if silent:
            self.add(1, "subsystems_not_stated", where, f"{silent} state no subsystems: whether the reference uses another part of the detector is "
                     "not checked", "warning")
        shared = set().union(*(parts[k] for k in measured)) & set().union(*(parts[k] for k in selecting)) - {"unknown"}
        if shared:
            users = "; ".join(f"'{k}' uses {sorted(names & shared)}" for k, names in parts.items() if names & shared)
            self.add(1, "subsystem_shared", where, f"the path side {measured} and the reference side {selecting} share a detector part: {users}")
        elif any("unknown" in names for names in parts.values()):
            self.unknown(1, where, "subsystems of the path and its reference")

    def implied_reference(self, where: str, plan: dict) -> None:
        """A looser path as the reference: the sample holds every event of the path that the reference keeps, so shared cut variables
        do no harm, and the efficiency lacks the reference's own inefficiency."""
        stated = plan["implied_reference"]
        missing = [k for k in ("inefficiency", "uncertainty") if k not in stated]
        if missing:
            self.add(1, "reference_inefficiency_missing", where, f"a looser reference loses events itself: implied_reference states {missing}")
        elif "unknown" in (stated["inefficiency"], stated["uncertainty"]):
            self.unknown(1, where, "inefficiency of the reference")
        elif not exceeds(1.0, stated["inefficiency"]):
            self.add(1, "reference_loses_all", where, "implied_reference states that the reference loses every event of the path: nothing is left to measure")
        self.by_column(where, plan, self.compare_implied, "the path implies the reference")

    def by_column(self, where: str, plan: dict, compare, question: str) -> None:
        """What compare(path, reference, off=, steps=) finds in each prescale column in which the path runs with the seeds that are on
        there. Where the reference is off, TD2 reports it. In a column that the sizing does not count, an error or an open answer is
        a warning."""
        path_id, reference, counted = plan["path"], plan["reference_path"], self.counted(plan)
        feeding = self.feeding(path_id) | self.feeding(reference)
        judged: dict = {}                                 # the paths that are off -> what is found then
        columns: dict = {}                                # a finding -> the columns that give it
        details, steps = {}, 0
        for column in self.columns:
            if self.no_reference(reference, column):
                continue
            still_open = feeding & self.switched(column, "unknown")
            if len(still_open) > MAX_OPEN_PRESCALES:
                columns.setdefault(("input_unknown", "", f"whether {question}"), []).append(column)
                continue
            answers = []
            for chosen in itertools.product((False, True), repeat=len(still_open)):
                off = self.switched(column, 0) | set(itertools.compress(sorted(still_open), chosen))
                state = off & feeding
                if state not in judged:
                    judged[state] = {}
                    if self.runs(path_id, off) and self.runs(reference, off):
                        judged[state], steps = compare(path_id, reference, off=off, steps=steps)
                answers.append(set(judged[state]))
                details.update(judged[state])
            certain = set.intersection(*answers)
            for finding in certain:
                columns.setdefault(finding, []).append(column)
            if set.union(*answers) - certain:
                columns.setdefault(("input_unknown", "", f"whether {question} with the prescales of {sorted(still_open)}"), []).append(column)
        uncounted: set = set()
        for finding, found in sorted(columns.items()):
            name, severity, message = finding
            if severity != "warning":
                uncounted |= set(found) - counted
                found = [c for c in found if c in counted]
                if not found:
                    continue
            message += f"{details.get(finding, '')} (columns {found})"
            if name == "input_unknown":
                self.unknown(1, where, message)
            elif name.endswith("_not_decided"):
                self.omitted(1, name, where, message)
            else:
                self.add(1, name, where, message, severity)
        if uncounted:
            self.add(1, "column_not_counted", where, f"'{reference}' is not shown to be looser than '{path_id}' and to hold its events in "
                     f"columns {sorted(uncounted)}; the sizing of the plan does not count them", "warning")

    def shown_nested(self, pair: RegionPair, tight: list, loose: list, objects: Objects | None) -> bool | None:
        """pair.nested(), but open when only alternatives of the path decide of which a veto may leave nothing: one on a variable of several objects, of
        which accepts_nothing says nothing."""
        nested = pair.nested()
        if nested is not False or objects is None or not objects.unclear:
            return nested
        certain = [box for box in tight if not accepts_nothing(box, Objects(objects.some))]
        if len(certain) == len(tight):
            return nested
        again = RegionPair(certain, loose, pair.steps)
        pair.steps, nested = again.steps, again.nested()
        return nested if nested is False else None

    def scores_by_threshold(self, path_ids: set | frozenset) -> dict:
        """{variable: the models of the paths that cut on it with a threshold at the working point of their score block}."""
        out: dict = {}
        for path in (self.paths[k] for k in path_ids if "working_point" in self.paths[k].get("score", {})):
            for node in logic_nodes(path.get("logic")):
                if node["op"] == "threshold" and "unknown" not in (node["value"], path["score"]["working_point"]) \
                        and math.isclose(node["value"], path["score"]["working_point"], rel_tol=SAME_VALUE):
                    out.setdefault(node["variable"], set()).add(path["score"]["model"])
        return out

    def two_scores(self, path_ids: frozenset) -> frozenset:
        """The variables with which these paths may cut on the scores of two models under one name."""
        found = {name for name, models in self.scores_by_threshold(path_ids).items() if len(models) > 1 or "unknown" in models}
        return frozenset(found | {name for name, rows in self.scores_in_thresholds(path_ids).items()
                                  if any(a[:2] != b[:2] and {a[2], b[2]} != {"stated"} for a, b in itertools.combinations(rows, 2))})

    def scores_in_thresholds(self, path_ids: frozenset) -> dict:
        """{variable: {(model, path, working point)}} of the thresholds of the paths that have a score block. In a path with a score node
        that node is the score, unless a threshold is at the stated working point: then only such thresholds count. The path is named with
        an unknown model only, which is another one in every path; of the working point only whether it is stated."""
        out: dict = {}
        for path in (self.paths[k] for k in path_ids if "score" in self.paths[k]):
            nodes, score = list(logic_nodes(path.get("logic"))), path["score"]
            point = score.get("working_point")
            names = {n["variable"] for n in nodes if n["op"] == "threshold"}
            if any(n["op"] == "score" for n in nodes):
                names &= set(self.scores_by_threshold({path["id"]}))
            row = score["model"], path["id"] if score["model"] == "unknown" else None, point if point in (None, "unknown") else "stated"
            for name in names:
                out.setdefault(name, set()).add(row)
        return out

    def other_scores(self, path_id: str, reference: str, off: frozenset) -> dict:
        """The finding, as in compare_regions, that the two paths may cut on the scores of two models under one name; {} if they do not."""
        tight, loose = (self.scores_by_threshold(self.feeding(k, off)) for k in (path_id, reference))
        for name in sorted(set(tight) & set(loose)):
            models = tight[name] | loose[name]
            if len(models) > 1 or "unknown" in models:
                return {("input_unknown" if "unknown" in models else "chain_not_decided", "", f"whether '{name}' is the same score in both "
                         f"paths: their score blocks name the models {sorted(models)}; give the scores of two models two variables"): ""}
        tight, loose = (self.scores_in_thresholds(self.feeding(k, off)) for k in (path_id, reference))
        pairs = [(name, a, b) for name in set(tight) & set(loose) for a in tight[name] for b in loose[name]
                 if a[:2] != b[:2] and {a[2], b[2]} != {"stated"}]
        if pairs:
            return {("input_unknown" if any("unknown" in a + b for _, a, b in pairs) else "chain_not_decided", "",
                     f"whether {sorted({name for name, _, _ in pairs})} are the same scores in both paths: their score blocks name different or "
                     "unknown models; state the working_point of each, or give the scores of two models two variables"): ""}
        return {}

    def compare_implied(self, path_id: str, reference: str, off: frozenset, steps: int) -> tuple[dict, int]:
        """As compare_regions: whether every event of the path fires the reference, and the reference fires on others, too."""
        found = self.other_scores(path_id, reference, off)
        if found:
            return found, steps
        pair = None
        try:
            objects = self.objects(path_id, reference) if self.deduce else None
            tight, loose = self.claimed_region(path_id, off, objects), self.region(reference, off, objects)
            pair = RegionPair(tight, loose, steps, self.deduce)
            nested = self.shown_nested(pair, tight, loose, objects)
            looser = pair.looser() if nested else True
        except TooManyBoxes:
            return {("implication_not_decided", "", "the logic of the two paths with their seeds has too many alternatives to compare"): ""}, \
                pair.steps if pair else steps
        if nested is None:
            unknown, words = pair.open_conditions()
            found = {("input_unknown" if unknown else "implication_not_decided", "",
                      f"whether '{path_id}' implies '{reference}' depends on conditions that are no stated threshold"): words}
        elif not nested:
            found = {("reference_not_implied", "error", f"by the stated logic '{path_id}' accepts events that '{reference}' rejects"): ""}
        elif looser is False:
            found = {("reference_not_looser", "error", f"'{reference}' with its seeds has the logic of '{path_id}' and accepts no other events: "
                      "its efficiency would be 1 by construction"): ""}
        elif looser is None:
            found = {("input_unknown", "", f"whether '{reference}' is looser than '{path_id}' depends on an unknown condition"): ""}
        return found, pair.steps

    def compare_regions(self, path_id: str, reference: str, chain: dict, off: frozenset, steps: int) -> tuple[dict, int]:
        """({(finding, severity, message): further detail}, comparisons of boxes) when these paths are switched off."""
        variable, left, found = chain["variable"], [], self.other_scores(path_id, reference, off)
        if found:
            return found, steps
        pair = None
        try:
            objects = self.objects(path_id, reference) if self.deduce else None
            tight, loose = self.claimed_region(path_id, off, objects), self.region(reference, off, objects)
            pair = RegionPair(tight, loose, steps, self.deduce)
            if variable != "unknown":
                hidden = any(may_follow(k, {variable}) or k[3] for k in pair.shared | pair.loose_only)
                cut = any(concerns(k, {variable}) for box in pair.loose for k in box) or any(
                    n["op"] == "threshold" and n["variable"] == variable for k in self.feeding(reference, off) for n in self.cuts(k, own=True))
                further, stopped = pair.reaches_further(variable) if cut else (None if hidden else False), False
                if objects is not None and further is not False and len(beside := beside_path(tight, loose, variable, objects)) < len(loose):
                    again = RegionPair(tight, beside, pair.steps)
                    stopped, further, pair.steps = further is not False, again.reaches_further(variable), again.steps
                if further is False:
                    found["reference_not_looser", "error", f"'{reference}' has no looser threshold than '{path_id}' on '{variable}'" if not stopped else
                          f"the looser threshold of '{reference}' on '{variable}' is in an alternative that never fires together with '{path_id}': a veto "
                          "of the one rejects what the other asks for"] = ""
                elif further is None:
                    left.append(f"whether '{reference}' is looser on '{variable}'")
            if chain["nested"] is True:
                nested = self.shown_nested(pair, tight, loose, objects)
                measured = {variable, *self.probed(path_id)}
                if nested is None:
                    left.append("whether T2 implies T1")
                elif not nested:
                    severity, how = {
                        True: ("error", f"misses events of '{path_id}' by their value of {sorted(measured)}, which are measured"),
                        False: ("warning", f"has cuts on other variables, or seeds, that '{path_id}' has not"),
                        None: ("unresolved", f"misses events of '{path_id}', and conditions that are no stated threshold leave open whether by "
                                             f"their value of {sorted(measured)}, which are measured")}[pair.missed_in(measured)]
                    found["chain_not_nested", severity, f"T2 does not imply T1 by the stated logic: '{reference}' {how}"] = ""
        except TooManyBoxes:
            return {("chain_not_decided", "", "the logic of the two paths with their seeds has too many alternatives to compare: name fewer "
                     "seeds, or the reference as the seed of the path"): ""}, pair.steps if pair else steps
        if left:
            unknown, words = pair.open_conditions()
            found["input_unknown" if unknown else "chain_not_decided", "",
                  f"{' and '.join(left)} depends on conditions that are no stated threshold"] = words
        return found, pair.steps

    def bias_check(self, where: str, plan: dict) -> None:
        check = plan.get("bias_check")
        if plan["method"] == "simulation" and check is not None:
            origins = {self.samples[s]["origin"] for s in check.get("samples", [])}
            if self.other_synthetic_sample(plan, check):
                origins.add("data")
            if "data" not in origins and "unknown" in origins:
                self.unknown(1, where, "origin of the samples of the bias check")
            elif "data" not in origins:
                self.add(1, "bias_check_not_on_data", where, "an efficiency from simulation is checked on data: bias_check.samples names a sample of "
                         "origin data" + (", or in this synthetic design a synthetic one, provided that sizing.samples names the simulated sample and "
                                          "that this is another one, with another file"
                                         if "synthetic" in self.status else ""))
        if check is None:
            self.add(1, "bias_check_missing", where, "every plan has a bias check: a declared independence is not one")
        elif check["status"] == "planned":
            self.add(1, "bias_check_not_run", where, "the bias check is planned but not run", "unresolved")
        elif "result" not in check or "file" not in check:
            self.add(1, "bias_check_result_missing", where, "a bias check that was run has a measured result and its file")
        else:
            try:
                difference, uncertainty = known(check["result"]["difference"]), known(check["result"]["uncertainty"])
            except UnknownInput:
                return self.unknown(1, where, "bias check")
            if exceeds(abs(difference), 3.0 * uncertainty):
                self.add(1, "bias_check_significant", where,
                         f"measured bias {difference:g} +- {uncertainty:g} is above 3 standard deviations", "warning")

    def other_synthetic_sample(self, plan: dict, check: dict) -> bool:
        """In a synthetic design a synthetic sample stands for data, if it is not the one behind the simulated efficiency, which
        sizing.samples names. One file under two ids is one sample."""
        def marks(sample_id: str) -> set:
            stated = self.samples[sample_id].get("file")
            return {sample_id} | ({stated["sha256"]} if isinstance(stated, dict) else set())
        behind = set().union(*(marks(s) for s in plan.get("sizing", {}).get("samples", [])))
        return "synthetic" in self.status and bool(behind) and any(
            self.samples[s]["origin"] == "synthetic" and not marks(s) & behind for s in check.get("samples", []))

    def reference_paths(self) -> None:
        """Every reference and unbiased path has a budget share and a plan; a path that a plan uses is on wherever it is needed."""
        used = {p["reference_path"] for p in self.plans.values() if p.get("reference_path") not in (None, "unknown", p["path"])}
        needed = {k for k, p in self.paths.items() if p["role"] in ("reference", "unbiased")}
        for path_id in sorted(needed):
            where, share = f"paths.{path_id}", self.paths[path_id].get("budget_share")
            path, purpose = self.paths[path_id], self.paths[path_id].get("purpose", "efficiency")
            unlimited = self.accepts(path_id) and all(self.prescales(c)[path_id] == 1 for c in self.columns)  # it takes all that the stage reads
            if share == "unknown":
                self.unknown(2, where, "budget share")
            elif not share and not unlimited:
                self.add(2, "budget_share_missing", where, f"{self.paths[path_id]['role']} path '{path_id}' has no budget share above zero")
            if purpose == "rates" and path["role"] == "unbiased" and path_id in used:
                self.add(2, "purpose_differs", where, f"the purpose of '{path_id}' is rates, and a plan uses it as its reference: state efficiency")
            elif path_id not in used and purpose == "unknown":
                self.unknown(2, where, "purpose of the path")
            elif path_id not in used and not (purpose == "rates" and path["role"] == "unbiased"):
                self.omitted(2, "path_not_sized", where, f"no efficiency plan uses '{path_id}' as its reference, so nothing sizes "
                             "it; an unbiased path that serves the rate estimate has the purpose 'rates', and one that serves neither the role 'monitoring'")
        for path_id in sorted(needed | used):
            for plan in self.plans.values():
                view = self.narrowed(plan)
                if plan.get("reference_path") == path_id and any(
                        view.off(plan["path"], c) is None for c in self.columns if view.no_reference(path_id, c)):
                    self.unknown(2, f"efficiency_plan.{plan['id']}", f"whether '{plan['path']}' runs where its reference is off")
            missed, open_columns = self.columns_without(path_id)
            if missed:
                self.add(2, "path_switched_off", f"paths.{path_id}", f"reference '{path_id}' or every seed of it is switched off "
                                                                     f"in columns {sorted(missed)}, where a plan needs it")
            if open_columns - missed:
                self.add(2, "column_not_measured", f"paths.{path_id}", f"a path that '{path_id}' measures takes events in columns "
                         f"{sorted(open_columns - missed)}, where '{path_id}' is off and the sizing counts nothing", "warning")
        self.budget_shares()
        odd = sorted(k for k, p in self.paths.items() if "purpose" in p and p["role"] != "unbiased")
        if odd:
            self.add(2, "purpose_not_read", "paths", f"{odd} state a purpose, which has a meaning for the role 'unbiased' only", "warning")
        silent = [k for k, p in self.paths.items() if "prescale" not in p and not any(k in c.get("prescales", {}) for c in self.columns.values())]
        if silent:
            self.add(2, "prescale_not_stated", "paths", f"{silent} state no prescale: it is taken as 1", "warning")
        for path_id, path in self.paths.items():
            stated_in = [c["id"] for c in self.columns.values() if path_id in c.get("prescales", {})]
            only_switched = all(self.columns[c]["prescales"][path_id] in (0, 1, "unknown") for c in stated_in)
            if stated_in and len(stated_in) < len(self.columns) and "prescale" not in path and not only_switched:
                self.add(2, "prescale_assumed", f"paths.{path_id}", f"the prescale is stated in columns {stated_in} only: it is taken "
                         "as 1 in the others", "warning")
        for column in self.columns.values():
            for path_id, stated in column.get("kept_shares", {}).items():
                where = f"prescale_columns.{column['id']}.kept_shares"
                try:
                    bound = self.share_bounds(path_id, column["id"])[1]
                    if known(stated) > bound * (1.0 + SAME_VALUE):
                        self.add(2, "stated_share_too_large", where, f"'{path_id}' can keep at most {bound:g}, {stated:g} is stated")
                except UnknownInput:
                    self.unknown(2, where, f"kept share of '{path_id}'")

    def counted(self, plan: dict) -> set:
        """The columns that the sizing of a plan counts: those with probes, or all of them when it does not go by column."""
        sized = {part.get("column") for row in plan.get("sizing", {}).get("bins", []) for part, _ in sizing_parts({}, row)
                 if part.get("signal_probes") != 0}
        return set(self.columns) if None in sized or not sized else sized

    def columns_without(self, path_id: str) -> tuple[set, set]:
        """The columns in which a reference is off and a plan needs it (an error of TD2), and those in which a path that it measures
        runs and the sizing counts nothing."""
        missed, open_columns = set(), set()
        plans = [p for p in self.plans.values() if p.get("reference_path") == path_id]
        for view, plan in [(self.narrowed(p), p) for p in plans] or [(self, None)]:
            off = {c for c in self.columns if view.no_reference(path_id, c)}
            missed |= off if len(off) == len(self.columns) else set()
            if plan is not None:
                active = {c for c in off if view.off(plan["path"], c) is False}
                missed |= active & self.counted(plan)
                open_columns |= active
        return missed, open_columns - missed

    def no_reference(self, path_id: str, column_id: str) -> bool:
        """Whether the column gives no event of a reference: it is off, or its stated kept share is 0."""
        return self.off(path_id, column_id) or self.columns[column_id].get("kept_shares", {}).get(path_id) == 0

    def budget_shares(self) -> None:
        """The shares of one stage are parts of its rate budget, and a path gets no less than the rates say it uses."""
        for stage_id, stage in self.stages.items():
            shares = {p: self.paths[p]["budget_share"] for p in sorted(self.stage_paths(stage_id))
                      if self.paths[p].get("budget_share", "unknown") != "unknown"}
            if exceeds(math.fsum(shares.values()), 1.0):
                self.add(2, "budget_shares_above_one", f"graph.stages.{stage_id}", f"the budget shares {shares} add up to "
                                                                                   f"{math.fsum(shares.values()):g}")
            limit, times = self.limits(stage).get("rate_hz", "unknown"), self.column_times()
            averaged = "rate_hz" in self.limits(stage) and "rate_hz" in stage["budget"].get("averaged_over_columns", [])
            for path_id, share in shares.items():
                used = {c["column"]: self.path_rate(entry, c["column"], path_id) for c in self.rates.get("columns", [])
                        for entry in c["stages"] if entry["stage"] == stage_id}
                if averaged:  # the share is one of the mean, too; without the times TD4 says what is missing
                    live = {c: self.live_share(stage, self.rates, c) if used.get(c) and t else 1.0 for c, t in times.items()} if (
                        not {None, "unknown"} & set(times.values()) and any(times.values())) else {None: None}
                    used = {} if None in live.values() else {
                        "mean of all": math.fsum(used.get(c, 0.0) * t * live[c] for c, t in times.items()) / math.fsum(times.values())}
                above = sorted(c for c, rate in used.items() if share and limit != "unknown" and exceeds(rate, share * limit))
                if above:
                    self.add(2, "budget_share_below_rate", f"paths.{path_id}", f"the budget share {share:g} of {limit:g} Hz is below the rate "
                             f"of '{path_id}' in columns {above}", "warning")

    def path_rate(self, entry: dict, column_id: str, path_id: str) -> float:
        """The rate of a path after prescales: from the inline table, else as stated; 0 when neither gives it."""
        table = entry.get("pattern_table")
        if isinstance(table, dict) and "patterns" in table:
            try:
                stated = table_totals(table, self.prescales(column_id), self.path_streams())["paths"].get(path_id, (0.0, 0.0))[0]
            except (UnknownInput, ValueError):  # TD3 reports the table
                return 0.0
        else:
            stated = next((r["rate_hz"] for r in entry.get("paths", []) if r["path"] == path_id), 0.0)
        return 0.0 if stated == "unknown" else stated

    def sizing(self, where: str, plan: dict) -> None:
        sizing = plan.get("sizing")
        if sizing is None:
            return self.add(2, "sizing_missing", where, "a plan sizes its reference sample for a target sigma per bin")
        if "samples" not in sizing and f"efficiency_plan.{plan['id']}.sizing.samples" not in self.excluded:
            self.omitted(2, "sizing_samples_not_stated", where, "name the samples behind the expected counts, or 'not-applicable'")
        estimate = sizing.get("background_estimate", "none")
        counts = [part for row in sizing["bins"] for part, _ in sizing_parts(sizing, row)]
        missing = sizing_form(sizing)
        if estimate == "none" and any(part.get(k, 0) != 0 for part in counts for k in BACKGROUND_COUNTS):
            missing.append("background_estimate (known, sideband or fitted), since a bin has background")
        if estimate not in ("none", "unknown") and any(k not in part for part in counts for k in BACKGROUND_COUNTS):
            missing.append(f"{' and '.join(BACKGROUND_COUNTS)} in every bin, since the background is {estimate}")
        if estimate == "sideband" and "sideband_width_ratio" not in sizing:
            missing.append("sideband_width_ratio")
        if estimate == "fitted" and any("fitted_background_variance" not in row for row in sizing["bins"]):
            missing.append("fitted_background_variance in every bin")
        if missing:
            return self.add(2, "sizing_incomplete", where, f"the sizing needs {' and '.join(missing)}")
        if plan["method"] == "tag-and-probe" and "background_estimate" not in sizing:
            self.omitted(2, "background_not_stated", where, "state the background under the probes: background_estimate, 'none' if there is none")
        weighted = "enhanced-bias-weighted" in {self.rates.get("source_class"), *(c.get("source_class") for c in self.rates.get("columns", []))}
        shared = sorted(set(sizing.get("samples", [])) & set(self.rates.get("samples", [])))
        if weighted and shared and "weight_inflation" not in sizing:
            self.add(2, "weight_inflation_not_stated", where, f"the samples {shared} are weighted: give weight_inflation = N/N_eff of the "
                                                              "probes, 1 when they are unweighted", "warning")
        self.measured_efficiency(where, plan)
        inflation, reference = sizing.get("weight_inflation", 1.0), plan.get("reference_path")
        if inflation != "unknown" and exceeds(1.0, inflation):
            self.add(2, "weight_inflation", where, "weight_inflation is N/N_eff, at least 1")
        for row in sizing["bins"]:
            try:
                signal = kept_signal(sizing, row)
                if exceeds(known(row.get("required_reference_events", 0.0)), signal):
                    self.add(2, "too_few_events", where, f"bin {row['bin']}: {signal:.6g} reference events are expected, "
                                                         f"{row['required_reference_events']:g} are required")
                sigma = sizing_sigma(sizing, row)
                if exceeds(sigma, known(row["target_sigma"])):
                    self.add(2, "target_not_met", where, f"bin {row['bin']}: predicted sigma {sigma:.4g} is above the "
                                                         f"target {row['target_sigma']:g}")
            except UnknownInput:
                self.unknown(2, where, f"sizing of bin {row['bin']}")
        if reference is not None:
            try:
                for column, share in assumed_shares(sizing).items():
                    self.narrowed(plan).compare_kept_share(2, "prescale_larger_than_sized", where, share, known(reference), [column] if column else None)
            except UnknownInput:
                self.unknown(2, where, "share of the reference sample")

    def measured_efficiency(self, where: str, plan: dict) -> None:
        """The stated result against the precision that the sizing aims at in its least precise bin. A total uncertainty may hold more
        than the statistical part, so a larger one is a warning."""
        result = plan.get("result")
        if result is None:
            return
        if "uncertainty" not in result:
            self.omitted(2, "result_uncertainty_not_stated", where, "the measured efficiency has no uncertainty")
        if "process" not in result:
            self.add(2, "result_process_not_stated", where, "name the process whose events gave the measured efficiency", "warning")
        targets = [row["target_sigma"] for row in plan["sizing"]["bins"]]
        if "unknown" in (result["value"], result.get("uncertainty"), *targets):
            self.unknown(2, where, "measured efficiency")
        elif result.get("uncertainty") == 0:
            self.add(2, "result_uncertainty_zero", where, "a measured efficiency has an uncertainty above zero", "warning")
        elif exceeds(result.get("uncertainty", 0.0), max(targets)):
            self.add(2, "result_above_target", where, f"the uncertainty {result['uncertainty']:g} of the measured efficiency is above the target "
                     f"{max(targets):g} of the sizing", "warning")

    # -- TD3
    def rate_totals(self) -> None:
        if not self.rates:
            return self.add(3, "rate_estimate_missing", "rate_estimate", "a design states its rates",
                            "warning" if self.illustrative else "error")
        self.rate_uncertainties()
        new_paths = set(self.paths) - set((self.ext.get("existing_menu") or {}).get("paths", []))
        for where, block in self.rate_blocks():
            self.passed_on_rates(where, block)
            for column in block.get("columns", []):
                for entry in column["stages"]:
                    at = f"{where}.columns.{column['column']}.{entry['stage']}"
                    table = entry.get("pattern_table")
                    if table is None and where == "rate_estimate" and not self.illustrative and self.stage_paths(entry["stage"]):
                        self.demand(self.idle(entry["stage"], column["column"]), 3, "pattern_table_missing", at,
                                    "give the exclusive bit-pattern table, inline or as {ref, sha256}")
                    if isinstance(table, dict) and "patterns" in table:
                        self.compare_totals(at, table, entry, column["column"])
                        self.table_events(at, table, entry["stage"], column["column"])
                    elif table is None:
                        self.path_rates(at, entry)
                    if self.ext["mode"] == "incremental" and where == "rate_estimate" and not self.illustrative:
                        given = {r["path"] for r in entry.get("paths", []) if "unique_rate_hz" in r}
                        added = {p for p in new_paths & self.stage_paths(entry["stage"]) if not self.off(p, column["column"])}
                        left = sorted(added - given)
                        taken = entry.get("bandwidth_taken_from_existing_Bps", "unknown")
                        if "unknown" not in (taken, entry["bandwidth_Bps"]) and exceeds(taken, entry["bandwidth_Bps"]):
                            self.add(3, "bandwidth_taken_too_large", at, f"the new paths take {taken:g} B/s from the existing ones, and the "
                                     f"stage writes {entry['bandwidth_Bps']:g} B/s in all")
                        if left or added and "bandwidth_taken_from_existing_Bps" not in entry:
                            self.demand(all_true(self.off(p, column["column"]) for p in left or added), 3, "unique_rate_missing", at,
                                        f"incremental mode gives the unique rate of every new path (missing: {left}) and "
                                        "bandwidth_taken_from_existing_Bps")

    def stage_entries(self, block: dict) -> dict:
        """{(column, stage): its rates}. A stage without paths that one stage feeds passes on what it gets: without an entry it has
        the rates of that stage, and no usage."""
        entries = {(c["column"], s["stage"]): s for c in block.get("columns", []) for s in c["stages"]}

        def passed(column: str, stage_id: str) -> dict | None:
            if (column, stage_id) not in entries and not self.stage_paths(stage_id) and len(after := self.stages[stage_id].get("after", [])) == 1:
                source = passed(column, after[0])
                if source is not None:
                    entries[column, stage_id] = {"stage": stage_id, **{k: source[k] for k in ("or_rate_hz", "bandwidth_Bps")}}
            return entries.get((column, stage_id))
        for column, stage_id in itertools.product({c for c, _ in entries}, self.stages):
            passed(column, stage_id)
        return entries

    def passed_on_rates(self, where: str, block: dict) -> None:
        """The stated rates of a stage without paths against those of the stages in 'after': their sum at most, and at least the largest,
        times the live share of that stage (wall_clock_floor). A stage of which one path takes everything has the event rate of its
        inflow, too; its events may have another size."""
        entries, rounding = self.stage_entries(block), self.rates.get("declared_rounding", RATE_TOLERANCE)
        largest = MAX_ROUNDING if rounding == "unknown" else max(rounding, RATE_TOLERANCE)
        for column, entry in ((c["column"], s) for c in block.get("columns", []) for s in c["stages"]):
            stage_id, after = entry["stage"], self.stages[entry["stage"]].get("after", [])
            paths = sorted(self.stage_paths(stage_id))
            whole = self.takes_everything(paths, column) if paths else True
            at, missing = f"{where}.columns.{column}.{stage_id}", [s for s in after if (column, s) not in entries]
            if not after or whole is False or (paths and missing):
                continue
            if missing:
                self.omitted(3, "inflow_not_stated", at, "the stage has no paths, so its rates are those of the stages that feed it: give the "
                             f"rates of {missing}")
                continue
            for key in ("or_rate_hz",) if paths else ("or_rate_hz", "bandwidth_Bps"):
                fed = {s: entries[column, s][key] for s in after}
                if "unknown" in (entry[key], *fed.values()):
                    continue  # reported with the markers
                low, high = self.wall_clock_floor(entries, block, column, stage_id, key), math.fsum(fed.values())
                above = entry[key] / high - 1.0 if high else (math.inf if entry[key] else 0.0)
                surely, off = (max(above, 1.0 - entry[key] / floor if floor else 0.0) for floor in low)
                if surely > largest and whole:
                    who = "a path that accepts everything without a prescale" if paths else "a stage without paths"
                    self.add(3, "passed_rate_differs", at, f"{key} is {entry[key]:g}, and {who} passes on what feeds it: {low[0]:g} to {high:g}. "
                             "Two counts are right: per live time of the stage that feeds it, or per live time of the stage itself, which contains "
                             "the dead time of the stage that feeds it. Both are rates of live time, so its own dead time is not in them. "
                             "A stage that rejects events, or joins hits into events, has a path with that condition; one that changes the event "
                             "size only has a path with the operator 'accept'")
                elif off > RATE_TOLERANCE and (rounding == "unknown" or off > largest):  # a prescale or a live share decides
                    self.unknown(3, at, f"{key} against the stages that feed this one and their live fraction")

    def wall_clock_floor(self, entries: dict, block: dict, column: str, stage_id: str, key: str) -> tuple[float, float]:
        """(least, most) value of the lowest rate that a stage which takes everything can state: the largest rate that feeds it, times the live
        share of that stage. They differ where the live share is not known. A stage that only passes on may state its rate without the
        dead time before it, so its floor counts, too. Beside a stage that selects, one that hands on unselected data gives no floor."""
        after, floors = self.stages[stage_id].get("after", []), []
        for source in [s for s in after if self.stage_paths(s) or not self.sources(s)[1]] or after:
            rate, paths = entries[column, source][key], sorted(self.stage_paths(source))
            before = self.stages[source].get("after", [])
            passes = self.takes_everything(paths, column) and key == "or_rate_hz" if paths else True
            floor = (rate, rate)
            if before and passes and all(entries.get((column, s), {}).get(key, "unknown") != "unknown" for s in before):
                floor = tuple(min(rate, f) for f in self.wall_clock_floor(entries, block, column, source, key))
            floors.append([f * share for f, share in zip(floor, self.live_range(self.stages[source], block, column))])
        return max(f[0] for f in floors), max(f[1] for f in floors)

    def rate_uncertainties(self) -> None:
        missing = [] if "extrapolation" in self.rates else ["extrapolation"]
        missing += [f"{c['column']}.{s['stage']}.{k}" for c in self.rates["columns"] for s in c["stages"]
                    for k in ("or_rate_uncertainty_hz", "bandwidth_uncertainty_Bps") if k not in s]
        missing += [f"{c['column']}.{s['stage']}.{r['path']}.{k}" for c in self.rates["columns"] for s in c["stages"] for r in s.get("paths", [])
                    for k, value in (("uncertainty_hz", "rate_hz"), ("unique_uncertainty_hz", "unique_rate_hz")) if value in r and k not in r]
        if missing:
            self.add(3, "rate_uncertainty_not_stated", "rate_estimate", f"the rate estimate lacks {', '.join(missing[:5])}"
                     f"{f' and {len(missing) - 5} more' if len(missing) > 5 else ''}", "warning")

    def stage_paths(self, stage_id: str) -> frozenset:
        return frozenset(k for k, p in self.paths.items() if p["stage"] == stage_id)

    def table_events(self, where: str, table: dict, stage_id: str, column_id: str) -> None:
        """What a table says about the paths of its stage, inline or in a file."""
        self.table_paths(where, table, stage_id, column_id)
        self.table_rejected(where, table, stage_id, column_id)

    def table_rejected(self, where: str, table: dict, stage_id: str, column_id: str) -> None:
        """No event of a stage is without the path that takes everything."""
        takes = {p: self.takes_everything([p], column_id) for p in sorted(self.stage_paths(stage_id))}
        name = next((p for state in (True, None) for p, whole in takes.items() if whole is state), None)
        rates = {given: [p["rate_hz"] for p in table["patterns"] if (name in p["paths"]) is given] for given in (True, False)}
        if name is None or "unknown" in rates[False]:
            return  # an unknown rate is reported with the markers
        left, rounding = math.fsum(rates[False]), self.rates.get("declared_rounding", RATE_TOLERANCE)
        largest = MAX_ROUNDING if rounding == "unknown" else max(rounding, RATE_TOLERANCE)
        total = math.inf if "unknown" in rates[True] else left + math.fsum(rates[True])
        if left > largest * total and takes[name]:
            self.add(3, "passed_rate_differs", where, f"patterns with {left:g} Hz do not hold '{name}', which accepts every event without a prescale: "
                     "the stage rejects nothing")
        elif left > RATE_TOLERANCE * total and (rounding == "unknown" or (left > largest * total and takes[name] is None)):
            self.unknown(3, where, f"patterns with {left:g} Hz that do not hold '{name}', which accepts every event")

    def table_paths(self, where: str, table: dict, stage_id: str, column_id: str) -> None:
        """A table holds every path of its stage; one of rate 0 is a pattern of rate 0. A path that is off in the column, itself or with
        all its seeds, may be left out, and has no rate after prescales. In raw bits a path without a running seed does not fire."""
        fired = {p for pattern in table["patterns"] for p in pattern["paths"]}
        for state in (False, None):
            left = sorted(p for p in self.stage_paths(stage_id) - fired if self.off(p, column_id) is state)
            if left:
                self.demand(state, 3, "table_paths_missing", where, f"no pattern holds {left}: the totals are those of a smaller menu")
        counted = {p for pattern in table["patterns"] if pattern["rate_hz"] not in (0, "unknown") for p in pattern["paths"]}
        raw, own = table["prescale_state"] == "raw", self.prescales(column_id)
        off = sorted(p for p in counted if self.off(p, column_id) and not (raw and own[p] in (0, "unknown")))
        if off and table["prescale_state"] != "unknown":
            self.add(3, "switched_off_path_fires", where, f"all seeds of {off} have the prescale 0, and the raw bits have a rate of them" if raw else
                     f"{off} or all their seeds have the prescale 0, and a rate after prescales")

    def path_rates(self, where: str, entry: dict) -> None:
        """Without a table: a path fires no more often than its stage, and alone no more often than at all."""
        for row in entry.get("paths", []):
            rates = [row.get("unique_rate_hz", 0.0), row["rate_hz"], entry["or_rate_hz"]]
            if "unknown" not in rates and (rates[0] > rates[1] * (1.0 + SAME_VALUE) or rates[1] > rates[2] * (1.0 + SAME_VALUE)):
                self.add(3, "path_rate_mismatch", where, f"path '{row['path']}': unique rate {rates[0]:g}, rate {rates[1]:g} and OR rate "
                                                         f"{rates[2]:g} do not increase")

    def compare_totals(self, where: str, table: dict, entry: dict, column_id: str) -> None:
        for severity, code, message in total_problems(table, entry, self.prescales(column_id), self.path_streams(),
                                                      self.rates.get("declared_rounding", RATE_TOLERANCE), not self.stage_paths(entry["stage"])):
            if not (self.illustrative and severity == "unresolved"):  # only where values are present
                self.add(3, code, where, message, severity)

    # -- TD4
    def budgets(self) -> None:
        for where, block in self.rate_blocks():
            must_hold = block.get("must_hold", True)
            severity = {True: "error", False: "warning"}.get(must_hold, "unresolved")
            entries = self.stage_entries(block)
            if where != "rate_estimate":
                self.variation_parts(where, block)
            for stage in self.stages.values():
                limits = self.limits(stage)
                if not limits:
                    continue
                if where == "rate_estimate":
                    self.unlimited(stage, [s for (_, name), s in entries.items() if name == stage["id"]])
                elif not block.get("columns"):
                    continue  # reported once by variation_parts
                averaged: dict = {k: {} for k in limits if k in stage["budget"].get("averaged_over_columns", [])}
                if "headroom" not in stage["budget"]:
                    if where == "rate_estimate":
                        self.add(4, "headroom_missing", f"graph.stages.{stage['id']}.budget", "declare the headroom")
                    continue
                for column in self.columns:
                    entry = entries.get((column, stage["id"]))
                    at = f"{where}.columns.{column}.{stage['id']}"
                    if entry is None:
                        self.demand(self.idle(stage["id"], column), 4, "column_missing", at, "no rates for this budgeted stage and "
                                    "prescale column", severity)
                    else:
                        self.components(at, stage["budget"], entry, severity, column, averaged)
                for name, used in averaged.items():
                    self.averaged(f"{where}.columns.mean.{stage['id']}", stage, name, used, severity, block)
            self.live_fractions(where, block, severity)
            self.stage_inputs(where, block, entries)
            for target in block.get("targets", []):
                at = f"{where}.targets.{target['name']}"
                if "unknown" in (target["value"], target["minimum"]):
                    self.unknown(4, at, "target")
                elif exceeds(target["minimum"], target["value"]):
                    self.add(4, "target_not_met", at, f"{target['value']:g} is below the minimum {target['minimum']:g}", severity)

    def variation_parts(self, where: str, block: dict) -> None:
        """A variation may change one thing only; what it does not give is not tested, and says so once."""
        if not any(block.get(k) for k in ("columns", "live_time", "targets")):
            return self.omitted(4, "variation_without_numbers", where, "the variation gives no rates, live times or targets, so nothing is tested")
        limited = any(s.get("dead_time", {}).get("model", "none") != "none" for s in self.stages.values())
        left = [k for k, needed in (("columns", any(map(self.limits, self.stages.values()))), ("live_time", limited)) if needed and not block.get(k)]
        if left:
            self.add(4, "variation_not_complete", where, f"the variation has no {' and no '.join(left)}: the budgets or live fractions are "
                     "not tested under it", "warning")

    def unlimited(self, stage: dict, entries: list) -> None:
        """The quantities that the rates of a budgeted stage give and that have no limit."""
        needed = {"rate_hz": {"rate_hz"}, "bandwidth_Bps": {"bandwidth_Bps"}, "input_rate_hz": {"farm_cores"},
                  "cpu_s_per_event": {"cpu_s_per_event", "farm_cores"}}
        given = {"rate_hz", "bandwidth_Bps"} | {k for e in entries for k in e.get("usage", {}) if k not in ("evidence_ids", "notes")}
        left = sorted(k for k in given if not needed.get(k, {k}) & set(stage["budget"]))
        alone = sorted(set(stage["budget"].get("averaged_over_columns", [])) - set(self.limits(stage)))
        if alone:
            self.add(4, "averaged_limit_missing", f"graph.stages.{stage['id']}.budget", f"averaged_over_columns names {alone}, which have no limit")
        if "threads_per_core" in stage["budget"] and "farm_cores" not in self.limits(stage):
            self.add(4, "threads_not_read", f"graph.stages.{stage['id']}.budget", "threads_per_core has a meaning beside farm_cores only", "warning")
        if left:
            self.add(4, "usage_without_limit", f"graph.stages.{stage['id']}.budget", f"{left} have no limit: give one, or the limit "
                     "'not-applicable'", "warning")

    def stage_inputs(self, where: str, block: dict, entries: dict) -> None:
        """Input rates against the rates of the same block. The input of a stage lies between the largest OR rate of the stages
        that feed it and their sum; a stage writes no more than its input, nor more than the triggers that cause its dead time."""
        differ, above, low = [], [], []
        for (column, stage_id), entry in entries.items():
            feeding = [entries.get((column, s), {}).get("or_rate_hz", "unknown") for s in self.stages[stage_id].get("after", [])]
            written, given = entry["or_rate_hz"], entry.get("usage", {}).get("input_rate_hz", "unknown")
            if feeding and "unknown" not in feeding:
                if given != "unknown" and not max(feeding) * (1.0 - MAX_ROUNDING) <= given <= math.fsum(feeding) * (1.0 + MAX_ROUNDING):
                    differ.append(f"{column}.{stage_id}")
                if written != "unknown" and written > math.fsum(feeding) * (1.0 + MAX_ROUNDING):
                    above.append(f"{column}.{stage_id}")
            try:
                inputs = [known(r["input_rate_hz"]) for r in block.get("live_time", []) if r["stage"] == stage_id and "input_rate_hz" in r
                          and boxes_overlap(self.bins[r["condition_bin"]]["intervals"], self.columns[column]["intervals"])]
                if inputs and known(written) * (1.0 - MAX_ROUNDING) > max(inputs):
                    low.append(f"{column}.{stage_id}")
            except UnknownInput:
                pass  # reported with the markers
        for name, places, message in (
                ("input_rate_differs", differ, "usage.input_rate_hz is not the rate that the stages in 'after' give"),
                ("output_above_input", above, "the OR rate is above the rate that the stages in 'after' give"),
                ("dead_time_rate_too_low", low, "the input rate of the dead time is below the OR rate of the stage")):
            if places:
                self.add(4, name, where, f"{message}: {places}", "warning")

    def components(self, where: str, budget: dict, entry: dict, severity: str, column_id: str, averaged: dict) -> None:
        """Every limit of one stage against what it uses in one column. A limit on the average is not judged here: its use goes into
        averaged[name][column]."""
        usage, limits = entry.get("usage", {}), {k: v for k, v in budget.items() if k not in UNLIMITED_FIELDS and v != "not-applicable"}
        used: dict = {k: usage[k] for k in USAGE_COMPONENTS if k in usage}
        used.update(rate_hz=entry["or_rate_hz"], bandwidth_Bps=entry["bandwidth_Bps"])
        table = self.opened.get(where, entry.get("pattern_table"))
        if isinstance(table, dict) and "patterns" in table:  # the recomputed totals decide, not the declared ones
            try:
                totals = table_totals(table, self.prescales(column_id), self.path_streams()) if self.stage_paths(entry["stage"]) else passed_totals(table)
                used.update(rate_hz=totals["rate_hz"], bandwidth_Bps=totals["bandwidth_Bps"])
            except (UnknownInput, ValueError):  # TD3 reports the table
                pass
        if "farm_cores" in limits:
            cpu = [usage.get("input_rate_hz"), usage.get("cpu_s_per_event"), budget.get("threads_per_core", 1)]
            if None not in cpu:
                used["farm_cores"] = "unknown" if "unknown" in cpu else cpu[0] * cpu[1] / cpu[2]
        for name, limit in limits.items():
            if name not in used and limit != "unknown":
                self.demand(self.idle(entry["stage"], column_id), 4, "usage_missing", where, f"'{name}' has a budget and no usage", severity)
            elif name in averaged:
                averaged[name][column_id] = used.get(name, "unknown")
            else:
                self.within_limit(where, name, limit, budget["headroom"], used.get(name), severity)

    def within_limit(self, where: str, name: str, limit, headroom, used, severity: str) -> None:
        if "unknown" in (limit, headroom, used):
            self.unknown(4, where, f"budget component '{name}'")
        elif used > limit * (1.0 - headroom) * (1.0 + SAME_VALUE):
            self.add(4, "budget_exceeded", where, f"{name}: {used:.6g} used, {limit * (1.0 - headroom):.6g} "
                     f"allowed ({limit:g} with headroom {headroom:g})", severity)

    def averaged(self, where: str, stage: dict, name: str, used: dict, severity: str, block: dict) -> None:
        """A limit on the mean over the columns, each with its time. An idle column uses nothing; one without a use is reported where
        its rates are missing. Rates are those of the live time of the stage, so its live fraction enters; where it is not known, the
        mean is an upper value."""
        used = {**{c: 0.0 for c in self.columns if self.idle(stage["id"], c)}, **used}
        if set(used) != set(self.columns):
            return
        times = self.column_times()
        missing = sorted(c for c, time in times.items() if time is None)
        if missing or not any(times.values()):
            return self.omitted(4, "column_time_not_stated", where, f"the mean of '{name}' needs the time of the columns {missing or sorted(times)}: "
                                "conditions.bins with wall_clock_s, each inside one column")
        if "unknown" in (*times.values(), *used.values()):
            return self.unknown(4, where, f"mean of '{name}' over the columns")
        live = {c: self.live_share(stage, block, c) if used[c] and times[c] and name in ("rate_hz", "bandwidth_Bps") else 1.0
                for c in times}
        mean = math.fsum(used[c] * times[c] * (1.0 if live[c] is None else live[c]) for c in times) / math.fsum(times.values())
        limit, headroom = self.limits(stage)[name], stage["budget"]["headroom"]
        if None not in live.values() or "unknown" in (limit, headroom) or not exceeds(mean, limit * (1.0 - headroom)):
            return self.within_limit(where, name, limit, headroom, mean, severity)
        self.unknown(4, where, f"mean of '{name}' over the columns, at most {mean:.6g} and less with the live fraction, {limit * (1.0 - headroom):.6g} allowed")

    def live_share(self, stage: dict, block: dict, column_id: str) -> float | None:
        """The share of the wall-clock time of a column in which the stage is live, None when it is not known."""
        dead_time, rows = stage.get("dead_time", {"model": "unknown"}), {(r["stage"], r["condition_bin"]): r for r in block.get("live_time", [])}
        if dead_time["model"] == "none":
            return 1.0
        try:
            times = [(name, known(row["wall_clock_s"])) for name, row in self.bins.items() if boxes_overlap(
                row["intervals"], self.columns[column_id]["intervals"])]
            return math.fsum(t * live_fraction(dead_time, rows[stage["id"], name]) for name, t in times if t) / math.fsum(t for _, t in times)
        except (KeyError, UnknownInput, ZeroDivisionError):
            return None

    def live_range(self, stage: dict, block: dict, column_id: str) -> tuple[float, float]:
        """(least, most) of live_share(): without the times of the bins, those of the bins; 0 to 1 where a live fraction is not known."""
        share, rows = self.live_share(stage, block, column_id), {(r["stage"], r["condition_bin"]): r for r in block.get("live_time", [])}
        if share is not None:
            return share, share
        try:
            bins = [live_fraction(stage["dead_time"], rows[stage["id"], name]) for name, row in self.bins.items() if boxes_overlap(
                row["intervals"], self.columns[column_id]["intervals"])]
            return min(bins), max(bins)
        except (KeyError, UnknownInput, ValueError):
            return 0.0, 1.0

    def column_times(self) -> dict:
        """{column: the wall-clock time of the condition bins inside it, 'unknown', or None when it is not stated or a bin lies in
        several columns}."""
        times: dict = {}
        for row in self.ext["conditions"].get("bins", []):
            try:
                inside = [c for c, column in self.columns.items() if boxes_overlap(row["intervals"], column["intervals"])]
            except UnknownInput:
                return dict.fromkeys(self.columns, "unknown")
            for column in inside:
                times.setdefault(column, []).append(row.get("wall_clock_s") if len(inside) == 1 else None)
        return {c: None if None in (rows := times.get(c, [None])) else "unknown" if "unknown" in rows else math.fsum(rows) for c in self.columns}

    def live_fractions(self, where: str, block: dict, severity: str) -> None:
        rows = {(r["stage"], r["condition_bin"]): r for r in block.get("live_time", [])}
        for stage in self.stages.values():
            dead_time = stage.get("dead_time")
            if dead_time is None or dead_time["model"] == "none":
                continue
            at = f"{where}.live_time.{stage['id']}"
            if dead_time["model"] == "unknown":
                if where == "rate_estimate":
                    self.unknown(4, f"graph.stages.{stage['id']}.dead_time", "live fraction")
                continue
            if not block.get("live_time") and where != "rate_estimate":
                continue  # reported once by variation_parts
            needed = {"live_fraction_target"} | (set() if dead_time["model"] in STATED_LIVE_FRACTION else {"tau_s"})
            if not needed <= set(dead_time):
                if where == "rate_estimate":
                    self.add(4, "live_fraction_target_missing", f"graph.stages.{stage['id']}.dead_time",
                             "a dead-time-limited stage gives its dead time and its live-fraction target")
                continue
            for bin_id in self.bins:
                idle, row = self.idle_bin(stage["id"], bin_id), rows.get((stage["id"], bin_id))
                key = "live_fraction" if dead_time["model"] in STATED_LIVE_FRACTION else "input_rate_hz"
                if row is None or key not in row:
                    self.demand(idle, 4, "live_time_missing", at, f"condition bin '{bin_id}' has no {key}", severity)
                    continue
                try:
                    value, target = live_fraction(dead_time, row), known(dead_time["live_fraction_target"])
                except UnknownInput:
                    self.unknown(4, at, f"live fraction in bin '{bin_id}'")
                    continue
                if value < target * (1.0 - SAME_VALUE):
                    self.demand(idle, 4, "live_fraction_below_target", at,
                                f"bin '{bin_id}': live fraction {value:.4g} is below the target {target:g}", severity)

    # -- TD5
    def plateaus(self) -> None:
        covered: dict = {k: set() for k in self.paths}
        views: dict = {k: [] for k in self.paths}  # path -> the rules with the seeds that each of its bindings requires
        cut_offline: set = set()  # the variables that a binding with an offline cut follows
        for binding in self.ext.get("offline_binding", []):
            where, listed = f"offline_binding.{binding['id']}", binding.get("trigger_variables")
            names = {binding["variable"], *(listed or [])} - {"unknown"}
            view = self.narrowed(binding)
            linked = names & {v for k in self.bound_paths(binding) for n in view.cuts(k) for v in cut_variables(n)}
            for path_id in self.bound_paths(binding):
                covered[path_id] |= {binding["variable"], *(listed or [])}
                views[path_id].append(view)
            self.same_required_seeds(where, binding)
            if {"low", "high"} & set(binding.get("cut", {})):
                cut_offline |= names
            if set(listed or []) - linked or (listed is None and not linked):
                self.omitted(5, "binding_not_linked", where, f"no path of the binding cuts on {sorted(set(listed or names) - linked)}: "
                             "name in trigger_variables the online variables it follows, or [] for none")
            if linked or listed:
                try:
                    self.plateau(where, binding, view.cut_sides(binding, names))
                except UnknownInput:
                    self.unknown(5, where, "turn-on")

        def unbound(path_id: str) -> set:
            """The variables without a binding. A path that accepts everything has the turn-on of its seeds, so their bindings count."""
            of_path = views[path_id] or [self]
            cut = {v for view in of_path for n in view.cuts(path_id) for v in cut_variables(n)} if not self.accepts(path_id) else \
                set().union(*(unbound(s) for view in of_path for s in view.claimed_seeds(path_id) if not view.always_off(s)))
            return cut - covered[path_id]
        for path_id in (k for k, p in self.paths.items() if p["role"] == "physics" and not self.always_off(k)):
            left, names = unbound(path_id), covered[path_id]
            if left and "unknown" in names:
                self.unknown(5, f"paths.{path_id}", f"binding that follows {sorted(left)}")
            elif left:
                self.add(5, "variable_not_bound", f"paths.{path_id}", f"'{path_id}' with its seeds cuts on {sorted(left)}, which no offline binding "
                         "of this path follows" + (f"; an offline cut on {sorted(left & cut_offline)} is stated" if left & cut_offline else ""),
                         "error" if left & cut_offline else "warning")

    def same_required_seeds(self, where: str, binding: dict) -> None:
        """The analysis that a binding cuts for asks for the seeds with which the efficiency of its paths was measured."""
        def asked(block: dict, path_id: str) -> frozenset:
            return frozenset(block.get("required_seeds", {}).get(path_id, []))
        for path_id in self.bound_paths(binding):
            measured = {asked(p, path_id) for p in self.plans.values() if p["path"] == path_id}
            if measured and asked(binding, path_id) not in measured:
                self.add(5, "required_seeds_differ", where, f"the binding and the plans of '{path_id}' require other seeds of it", "warning")

    def bound_paths(self, binding: dict) -> list:
        return binding.get("paths") or [k for k, p in self.paths.items() if p["role"] == "physics"]

    def cut_sides(self, binding: dict, followed: set) -> set:
        """The comparisons of the bound paths' thresholds on the followed variables, 'unknown' among them when a threshold leaves
        its variable or its comparison open. With '<=' alone the plateau ends at plateau_threshold; with both it starts there and
        ends at plateau_end."""
        nodes = [n for k in self.bound_paths(binding) for p in self.with_seeds(k) for n in logic_nodes(self.paths[p].get("logic"))
                 if n["op"] == "threshold"]
        return {n["comparison"] for n in nodes if n["variable"] in followed} | {"unknown" for n in nodes if n["variable"] == "unknown"}

    def plateau(self, where: str, binding: dict, sides: set) -> None:
        delta, applied = binding.get("delta_plateau", DELTA_PLATEAU), binding.get("turn_on_applied", False)
        wide = delta != "unknown" and exceeds(delta, DELTA_PLATEAU)
        if wide and "delta_plateau_reason" not in binding:
            self.add(5, "delta_plateau_reason_missing", where, f"delta_plateau {delta:g} is above {DELTA_PLATEAU} without a reason")
        if (applied is True or wide) and "shape_uncertainty" not in binding:
            self.add(5, "shape_uncertainty_missing", where,
                     "an applied turn-on, or a delta_plateau above the default, needs the turn-on shape uncertainty")
        if known(applied):
            return
        if "turn_on" not in binding or "analysis_range" not in binding:
            return self.add(5, "turn_on_missing", where, "a cut on a triggered variable needs its turn-on model and analysis_range")
        low, high = known(binding["analysis_range"]["low"]), known(binding["analysis_range"]["high"])
        cut = binding.get("cut", {})
        start, stop = known(cut.get("low", low)), known(cut.get("high", high))
        if exceeds(low, start) or exceeds(stop, high):
            self.add(5, "cut_outside_range", where, f"the offline selection [{start:g}, {stop:g}] leaves the analysis range [{low:g}, {high:g}], "
                                                    "on which the turn-on is checked")
        if not start < stop:
            return self.add(5, "selected_range_empty", where, "the cut leaves nothing of the analysis range")
        if "model" not in binding["turn_on"]:
            self.add(5, "turn_on_model_not_stated", where, "name the fit that gave the turn-on curves", "warning")
        self.margins(where, binding, sides, start, stop)
        for row in binding["turn_on"]["bins"]:
            curve = row["curve"]
            try:
                for point in curve:
                    known(point["x"]), known(point["efficiency"]), known(delta)
            except UnknownInput:
                self.unknown(5, where, f"turn-on in bin {row['bin']}")
                continue
            if any(a["x"] >= b["x"] for a, b in zip(curve, curve[1:])) or exceeds(curve[0]["x"], low) or exceeds(high, curve[-1]["x"]):
                self.add(5, "curve_incomplete", where, f"bin {row['bin']}: the curve needs increasing x over the analysis range")
                continue
            plateau = curve_range(curve, low, high)[1]
            lowest = curve_range(curve, start, stop)[0]
            if exceeds(plateau * (1.0 - delta), lowest):
                self.add(5, "off_plateau", where, f"bin {row['bin']}: the efficiency falls to {lowest:.4g} inside the selected "
                                                  f"range [{start:g}, {stop:g}], the plateau value is {plateau:.4g}")

    def margins(self, where: str, binding: dict, sides: set, start: float, stop: float) -> None:
        """The offline cuts stay the stated margins inside the ends of the plateau."""
        first, end = binding.get("plateau_threshold"), binding.get("plateau_end")
        if first is None and (end is None or sides == {">="}):
            self.add(5, "plateau_threshold_not_stated", where, "without plateau_threshold no margin is tested, only the curve", "warning")
        if len(sides) == 2 and (first is None) != (end is None):
            self.omitted(5, "plateau_side_not_stated", where, "the trigger cuts from both sides: give plateau_threshold (its start) "
                                                              "and plateau_end")
        for edge, upper in ((first, sides == {"<="}), (end, True)):
            if edge is None:
                continue
            value, margin = edge["value"], edge["margin"]
            if "unknown" in (value, margin) or (edge is first and "unknown" in sides):  # the side decides which end it is
                self.unknown(5, where, "margin of the plateau")
            elif upper and exceeds(stop, value - margin, value, margin):
                self.add(5, "margin_not_kept", where, f"the cut at {stop:g} is above the end of the plateau minus its margin")
            elif not upper and exceeds(value + margin, start, value, margin):
                self.add(5, "margin_not_kept", where, f"the cut at {start:g} is below the plateau threshold plus its margin")

    # -- TD6, single-file part
    def optimization_samples(self) -> None:
        if self.illustrative:
            return
        block = self.ext.get("optimization")
        if block is None:
            return self.add(6, "optimization_missing", "optimization", "a design states its search and its samples")
        chosen, judged = block.get("optimization_samples", []), block.get("evaluation_samples", [])
        if block["method"] == "none":
            stated = [k for k in SEARCH_FIELDS if k in block]
            if stated:
                self.add(6, "search_stated_without_search", "optimization", f"the method is none, and {stated} belong to a search")
            if not chosen:
                self.add(6, "cut_samples_not_stated", "optimization", "name the samples that set the cuts in optimization_samples", "warning")
        else:
            missing = [k for k, names in (("optimization_samples", chosen), ("evaluation_samples", judged)) if not names]
            if missing:
                self.add(6, "search_samples_missing", "optimization", f"a search states {missing}")

        def identities(ids) -> set:  # the id and, when given, the file hash: one file under two ids is one sample
            files = [self.samples[i].get("file") for i in ids]
            return set(ids) | {f["sha256"] for f in files if isinstance(f, dict)}
        measured = [k for k, s in self.samples.items() if "measurement" in s["roles"]]
        nameless = {k for k in {*chosen, *judged, *measured} if "file" not in self.samples[k]}
        for names, severity in ((sorted(k for k in nameless if self.samples[k]["origin"] == "data"), "unresolved"),
                                (sorted(k for k in nameless if self.samples[k]["origin"] != "data"), "warning")):
            if names:
                self.add(6, "sample_file_not_stated", "samples", f"{names} name no file, so one file under two ids is not found", severity)
        if block["method"] != "none":
            self.search_statements(block)
        shared = identities(chosen) & identities(judged)
        crossed = block.get("cross_fitting")
        if shared and crossed is None:
            self.add(6, "samples_not_disjoint", "optimization", f"{sorted(shared)} are used for both the optimization and the "
                     "evaluation, and no cross-fitting is declared")
        if crossed is not None:
            size, minimum = crossed.get("effective_size"), crossed["minimum_effective_size"]
            if "unknown" in (size, minimum):
                self.unknown(6, "optimization.cross_fitting", "effective size")
            elif size is None or size < minimum:
                self.add(6, "cross_fitting_too_small", "optimization.cross_fitting",
                         f"smallest effective size of a fold: {size}, minimum {minimum:g}")
        for sample in sorted({*chosen, *judged}):
            same = sorted(k for k in measured if identities([k]) & identities([sample]))
            if same:
                self.add(6, "measurement_sample_used", "optimization", f"sample '{sample}' is the measurement sample {same}")

    def search_statements(self, block: dict) -> None:
        """What section 'optimization' states besides the samples; no verdict depends on it. After cross-fitting the optimism and the
        uncertainty are what the folds were made for, so one left out is as open as one that says 'unknown'."""
        if block["method"] == "other" and "method_description" not in block:
            self.add(6, "method_not_described", "optimization", "the method 'other' needs method_description", "unresolved")
        fitted = [k for k in ("optimism", "figure_of_merit_uncertainty") if "cross_fitting" in block and k not in block]
        if fitted:
            self.add(6, "cross_fitted_value_not_stated", "optimization", f"the cross-fitted figure of merit has no {fitted}", "unresolved")
        missing = [k for k in ("search_space", "evaluations", "selection_rule", "pareto_file", "optimism", "flatness",
                               "figure_of_merit_value", "figure_of_merit_uncertainty") if not block.get(k) and block.get(k) != 0 and k not in fitted]
        if "value" not in block.get("flatness", {"value": None}):
            missing.append("flatness.value")
        for row in block.get("search_space", []):
            needed = {"categorical": {"values"}, "unknown": set()}.get(row["kind"], {"low", "high"})
            missing += [f"search_space.{row['name']}.{k}" for k in sorted(needed - set(row))]
            missing += [f"search_space.{row['name']}: low is above high"] if reversed_limits(row) else []
        if missing:
            self.add(6, "search_not_stated", "optimization", f"the search does not state {missing}", "warning")

    # -- TD7
    def coincidences(self) -> None:
        for path in self.paths.values():
            if self.always_off(path["id"]):
                continue  # it accepts nothing, so it has no accidentals
            for node in logic_nodes(path.get("logic")):
                where = f"paths.{path['id']}.logic"
                if node["op"] == "and" and "window_s" in node:
                    self.add(7, "window_without_coincidence", where, "an 'and' with a time window is a coincidence: write it as "
                             "'k-of-n', which states its accidentals", "warning")
                accidentals, independence, missing = node.get("accidentals", {}), node.get("channel_independence", {}), []
                timed = node["op"] in COINCIDENCE_NODES and not self.of_one_record(path, node)
                if timed:
                    missing += [f"accidentals.{k}" for k in ACCIDENTAL_FIELDS if k not in accidentals]
                    missing += [f"channel_independence.{k}" for k in ("assumption", "test") if k not in independence]
                    if "test" in independence and "result" not in independence["test"]:
                        missing.append("channel_independence.test.result")
                elif node["op"] == "k-of-n":
                    self.add(7, "window_not_stated", where, "a majority without a time window counts objects of one event, so no accidentals are asked: a "
                             "coincidence of signals states window_s", "warning")
                elif node["op"] == "window-multiplicity":
                    missing += [f"accidentals.{k}" for k in ("rate_hz", "treatment") if k not in accidentals]
                    if independence.get("test", {}).get("method") == "control-count":
                        missing += [f"channel_independence.test.{k}" for k in ("result", "uncertainty") if k not in independence["test"]]
                if node["op"] != "window-multiplicity":
                    foreign = [v for v, given in (("sliding-window", accidentals.get("window_convention")),
                                                  ("control-count", independence.get("test", {}).get("method"))) if v == given]
                    if foreign:
                        self.add(7, "window_multiplicity_only", where, f"{foreign} describe the count of hits in a window, not a coincidence of channels: "
                                 "use them with the operator 'window-multiplicity'")
                if "veto" in node:
                    missing += [k for k in ("random_veto_loss", "veto_self_inefficiency") if k not in node]
                if missing:
                    form = "" if not (node["op"] == "coincidence-veto" and timed and node is path["logic"] and path["class"] in ONE_RECORD_CLASSES
                                      and not self.reads_unselected(path["id"])) else \
                        ". Conditions of one event record have no accidentals: write them as 'and' with the veto"
                    self.add(7, "statement_missing", where, f"'{node['op']}' logic states {missing} ('unknown' is allowed){form}")
                if node.get("random_veto_loss") not in (None, "unknown") and not exceeds(1.0, node["random_veto_loss"]):
                    self.add(7, "veto_rejects_all", where, "random_veto_loss 1: the veto rejects every event")
                self.accidental_validity(where, accidentals)
                left = [k for k in ("uncertainty", "file") if k not in independence.get("test", {k: None})]
                if timed and left:
                    self.add(7, "test_not_documented", where, f"the independence test lacks {left}", "warning")
                self.windows(where, node, accidentals)

    def of_one_record(self, path: dict, node: dict) -> bool:
        """Whether a majority, or a single condition with a veto behind seeds, is judged on one event record: it has no window and no
        accidentals, and its path is not of a class with a window."""
        single = node["op"] == "k-of-n" or (len(node["terms"]) == 1 and not self.reads_unselected(path["id"]))
        return single and path["class"] in ONE_RECORD_CLASSES and not {"window_s", "accidentals", "channel_independence"} & set(node)

    def windows(self, where: str, node: dict, accidentals: dict) -> None:
        """The window of the logic and that of its accidentals, each one width or one for each of the n channels."""
        stated = [w for w in (node.get("window_s"), accidentals.get("window_s")) if w not in (None, "unknown")]
        terms, of = node.get("terms", []), "this node"
        channels = 0 if node["op"] == "window-multiplicity" else node.get("n", len(terms))  # 0: it counts hits, or has none
        if node["op"] == "coincidence-veto" and len(terms) == 1 and terms[0]["op"] == "k-of-n":
            channels, of = terms[0]["n"], "the majority that is its only term"
        elif "n" not in node:
            of = "this node, one for each term"
        if channels != "unknown" and any(isinstance(w, list) and len(w) != channels for w in stated):
            return self.add(7, "windows_not_by_channel", where, f"'{node['op']}' has no channels, so it has one window and no list" if not channels else
                            f"a list of windows has one width for each of the n = {channels} channels of {of}")
        if len(stated) == 2:
            size = max(len(w) if isinstance(w, list) else 1 for w in stated)
            first, second = (w if isinstance(w, list) else [w] * size for w in stated)
            if len(first) != len(second) or any("unknown" not in (a, b) and exceeds(max(a, b), min(a, b)) for a, b in zip(first, second)):
                self.add(7, "window_differs", where, f"the logic and its accidentals have the windows {stated}", "warning")

    def accidental_validity(self, where: str, accidentals: dict) -> None:
        size, flag, bound = (accidentals.get(k) for k in ("validity_variable", "within_validity", "relative_bound"))
        formula = accidentals.get("treatment") == "leading-order-formula"
        if "unknown" in (size, flag, bound):
            return self.unknown(7, where, "accidental validity")
        if size is None:
            if formula or flag:
                self.add(7, "validity_variable_missing", where, "the leading-order formula, and within_validity true, need the "
                                                                "validity variable n R tau")
            return
        inside = size <= ACCIDENTAL_VALIDITY * (1.0 + VALIDITY_ROUNDING)
        if flag is not None and flag != inside:
            self.add(7, "validity_flag_wrong", where, f"within_validity is {flag}, the validity variable is {size:g} "
                                                      f"(limit {ACCIDENTAL_VALIDITY})")
        if formula and not inside:
            self.add(7, "formula_outside_validity", where, f"the leading-order formula is used at {size:g} > "
                                                           f"{ACCIDENTAL_VALIDITY}: use an exact or simulated rate")
        if formula and bound is not None and bound < 2.0 * size * (1.0 - SAME_VALUE):
            self.add(7, "bound_too_small", where, f"the bound of the formula is 2 x {size:g}, {bound:g} is reported")

    # -- TD8
    def unreduced_samples(self) -> None:
        self_triggered = {p["stage"] for p in self.paths.values() if p["class"] == "self-trigger-channel"}
        for stage in self.stages.values():
            where = f"graph.stages.{stage['id']}"
            if all(self.idle(stage["id"], c) for c in self.columns):
                continue  # nothing is read out
            if not (stage["kind"] == "front-end-self-trigger" or stage.get("streaming") or stage["id"] in self_triggered):
                if stage["kind"] == "software" and "streaming" not in stage and not stage.get("after"):
                    self.add(8, "streaming_not_stated", where, "a software stage that no stage feeds: state whether it is a streaming "
                                                               "readout", "warning")
                continue
            sample = stage.get("unreduced_sample")
            running = [p for p in self.stage_paths(stage["id"]) if not self.always_off(p)]
            if sample is None and stage["kind"] != "front-end-self-trigger" and stage["id"] not in self_triggered:
                whole = {c: self.takes_everything(running, c) for c in self.columns if not self.idle(stage["id"], c)}
                if all(map(self.accepts, running)) or all(whole.values()):
                    self.smaller_events(where, stage["id"], [c for c, taken in whole.items() if taken or not running])
                    continue  # it rejects nothing: TD3 compares the rates of a stage without paths with those that feed it
                if all(taken is not False for taken in whole.values()):
                    self.unknown(8, where, "whether a path takes every event")
                    continue
            if sample is None and stage.get("streaming") == "unknown" and stage["kind"] != "front-end-self-trigger" \
                    and stage["id"] not in self_triggered:
                self.unknown(8, where, "whether the stage is streaming")
                continue
            stated = {r["column"]: r["fraction"] for r in sample["columns"]} if "columns" in (sample or {}) else {}
            if sample is not None and ("fraction" in sample) == bool(stated):
                self.add(8, "fraction_not_stated", where, "the unreduced sample states either one fraction, or columns with one each")
                continue
            if sample is None or all(f == 0 for f in stated.values() or [sample["fraction"]]):
                self.add(8, "unreduced_sample_missing", where, "a streaming or self-triggered stage keeps an unreduced or "
                                                               "randomly triggered fraction above zero")
                continue
            sizing = self.plans.get(sample["sizing_plan"], {}).get("sizing", {})
            if not sizing or sizing_form(sizing):
                self.add(8, "fraction_not_sized", where, f"plan '{sample['sizing_plan']}' sizes no unreduced fraction")
                continue
            states = {c: self.idle(stage["id"], c) for c in self.columns}
            self.unreduced_fractions(where, sample, stated, sizing, [c for c in states if not states[c]], {c for c in states if states[c] is None})

    def takes_everything(self, path_ids: list, column_id: str) -> bool | None:
        """Whether one of the paths takes every event that reaches its stage in this column: it accepts everything, has no prescale, and leaves
        out none of the seeds that are on. None: an unknown prescale decides."""
        found: set = set()
        for path_id in filter(self.accepts, path_ids):
            path, prescale = self.paths[path_id], self.prescales(column_id)[path_id]
            seeds, unselected = self.sources(path["stage"])
            named = path.get("seeds") or seeds
            left = {self.off(s, column_id) for s in seeds if s not in named} | ({False} if path.get("seeds") and unselected else set())
            found.add(False if prescale not in (1, "unknown") or False in left else None if prescale == "unknown" or None in left else True)
        return True if True in found else None if None in found else False

    def smaller_events(self, where: str, stage_id: str, columns: list) -> None:
        """A stage that accepts everything and writes smaller events than it reads: compression loses nothing, a threshold does. In a column in
        which its paths take only part of the events, that part may have smaller events."""
        entries = self.stage_entries(self.rates)
        for column in columns:
            fed = [entries.get((column, s), {}) for s in [stage_id, *self.stages[stage_id].get("after", [])]]
            rates = [(e.get("bandwidth_Bps", "unknown"), e.get("or_rate_hz", "unknown")) for e in fed]
            if len(fed) < 2 or any("unknown" in r or not r[1] for r in rates):
                continue
            sizes = [size / rate for size, rate in rates]
            if sizes[0] < min(sizes[1:]) * (1.0 - MAX_ROUNDING):
                return self.add(8, "events_made_smaller", where, "the stage accepts every event and makes it smaller. If it drops signals below a "
                                "threshold, that is a selection: keep an unreduced sample", "warning")

    def unreduced_fractions(self, where: str, sample: dict, stated: dict, sizing: dict, columns: list, perhaps: set) -> None:
        """In each column in which the stage runs: share that the sizing assumes <= fraction <= share that the random trigger keeps.
        perhaps: those of the columns in which an unknown prescale decides whether it runs; what is wrong only there is open."""
        plan = self.plans[sample["sizing_plan"]]
        trigger: Any = plan.get("reference_path") if sample["kind"] == "random-trigger" else None
        view = self.narrowed(plan)
        needed, kept, shares = dict.fromkeys(columns, 0.0), {}, {}
        try:
            shares = assumed_shares(sizing)
            needed = {c: max(shares.get(c, 0.0), shares.get(None, 0.0)) for c in columns}
        except UnknownInput:
            self.unknown(8, where, "share that the sizing assumes")
        for column in columns if trigger is not None else []:
            try:
                kept[column] = view.kept_share_range(known(trigger), column)
            except UnknownInput:
                self.unknown(8, where, f"kept share of '{trigger}' in column '{column}'")
        on = [c for c in kept if kept[c][1] > 0]
        for column in stated.keys() & set(columns):
            if stated[column] == "unknown":
                self.unknown(8, where, f"unreduced fraction in column '{column}'")
                continue
            self.fraction_sized(where, stated[column], {column: needed[column]}, perhaps)
            if column in kept and column in perhaps and stated[column] > kept[column][1] * (1.0 + SAME_VALUE):
                self.unknown(8, where, f"whether the stage runs in column '{column}', where '{trigger}' "
                             + (f"keeps less than the fraction {stated[column]:g}" if kept[column][1] else "is off"))
            elif column in kept:
                view.compare_kept_share(8, "fraction_not_kept", where, stated[column], trigger, [column])
        if stated:
            left = [c for c in columns if c not in stated and (c not in kept or c in on)]
            if left:
                self.omitted(8, "fraction_by_column_not_stated", where, f"the unreduced sample gives no fraction for the columns {left}")
            return
        fraction = sample["fraction"]
        if fraction == "unknown":
            return self.unknown(8, where, "unreduced fraction")
        if any(exceeds(max(kept[c][i] for c in on), min(kept[c][i] for c in on)) for i in (0, 1) if on):
            self.omitted(8, "fraction_by_column_not_stated", where, f"'{trigger}' keeps another share in each of the columns "
                         f"{ {c: float(f'{kept[c][1]:.6g}') for c in on} }: give the fraction by column, in unreduced_sample.columns")
            # one number is wrong in any case when no column can have it
            on = [c for c in on if fraction > kept[c][1] * (1.0 + SAME_VALUE)] if all(
                fraction > kept[c][1] * (1.0 + SAME_VALUE) for c in on) else []
            needed = needed if all(fraction < n * (1.0 - SAME_VALUE) for n in needed.values()) else {}
        self.fraction_sized(where, fraction, needed, perhaps)
        # the columns in which the trigger keeps nothing, without those for which TD2 already reports that
        reported = self.columns_without(trigger)[0] | {c for c, share in shares.items() if share > 0} if kept else set()
        nothing = [c for c in kept if kept[c][1] == 0 and c not in reported]
        on += [c for c in nothing if c not in perhaps]
        if perhaps & set(nothing):
            self.unknown(8, where, f"whether the stage runs in columns {sorted(perhaps & set(nothing))}, where '{trigger}' is off")
        above = sorted(c for c in on if c in perhaps and fraction > kept[c][1] * (1.0 + SAME_VALUE))
        if above:
            self.unknown(8, where, f"whether the stage runs in columns {above}, where '{trigger}' keeps less than the fraction {fraction:g}")
        if on := [c for c in on if c not in above]:
            view.compare_kept_share(8, "fraction_not_kept", where, fraction, trigger, on)

    def fraction_sized(self, where: str, fraction: float, needed: dict, perhaps: set) -> None:
        below = {c: n for c, n in needed.items() if fraction < n * (1.0 - SAME_VALUE)}
        if perhaps & set(below):
            self.unknown(8, where, f"whether the stage runs in columns {sorted(perhaps & set(below))}, where fraction {fraction:g} is below the "
                                   "share that the sizing assumes")
        below = {c: n for c, n in below.items() if c not in perhaps}
        if below:
            self.add(8, "fraction_too_small", where, f"fraction {fraction:g} is below the share {max(below.values()):g} that the sizing "
                                                     f"assumes in columns {sorted(below)}")

    # -- TD9, single-file part
    def needs_evidence(self) -> bool:
        bound = (self.doc.get("bindings") or {}).get("experiments", [])
        return self.illustrative or any("synthetic" not in b["profile"] for b in bound)

    def evidence(self) -> None:
        if not self.needs_evidence():
            return
        left = list(uncovered_numbers(self.ext, "$.extension"))
        if left:
            self.rep.add("error", left[0], "trigger_design.td9_evidence_missing",
                         f"{len(left)} number(s) have no evidence_ids in an object around them: {', '.join(left[:5])}")

    # -- TD10
    def source_classes(self) -> None:
        classes = {self.rates.get("source_class")} | {c.get("source_class") for _, b in self.rate_blocks() for c in b.get("columns", [])}
        if "simulation" in classes and "provisional" not in self.status:
            self.add(10, "not_provisional", "rate_estimate", "rates from simulation make the design 'provisional'")
        if "online-monitoring" in classes and (self.ext["mode"] == "new" or set(self.paths) - set((self.ext.get("existing_menu") or {}).get("paths", []))):
            self.add(10, "rates_of_another_menu", "rate_estimate", "online monitoring gives the rates of the menu that ran: a new path, threshold or "
                     "prescale needs recorded events", "warning")
        monitored = [name for name, b in self.rate_blocks() if name != "rate_estimate"
                     and any(c.get("source_class") == "online-monitoring" for c in b.get("columns", []))]
        if monitored:
            self.add(10, "variation_from_monitoring", monitored[0], f"{monitored} take rates from online monitoring, which gives those of the conditions that "
                     "were, not of a variation", "warning")
        if "unknown" in classes:
            self.unknown(10, "rate_estimate.source_class", "source class")
        origins = {self.samples[s]["origin"] for s in self.rates.get("samples", [])}
        own = {c.get("source_class", self.rates["source_class"]) for c in self.rates.get("columns", [])}  # not those of the variations
        if "simulation" in origins and not {"simulation", "unknown"} & own:
            self.add(10, "source_class_mismatch", "rate_estimate", "a simulated sample gives rates of the 'simulation' source class")

    # -- TD11
    def live_time_objective(self) -> None:
        objective = self.ext.get("objective")
        if objective is None and self.without_search():
            return
        if objective is None:
            return self.omitted(11, "objective_not_stated", "objective", "a design states its objective")
        rows = {(r["stage"], r["condition_bin"]): r for r in self.rates.get("live_time", [])}
        lowest = 1.0
        for bin_id in self.bins:
            product = 1.0
            for stage in self.stages.values():
                row: Any = rows.get((stage["id"], bin_id))
                dead_time = stage.get("dead_time", {"model": "none"})
                idle = dead_time["model"] == "none" or row is None or self.idle_bin(stage["id"], bin_id)
                if idle:
                    continue
                try:
                    known("unknown" if idle is None else idle)
                    product *= live_fraction(dead_time, row)
                except UnknownInput:
                    self.unknown(11, "objective.live_fraction", f"live fraction in bin '{bin_id}'")
                except KeyError:  # TD4 reports what is missing
                    pass
            lowest = min(lowest, product)
        if not exceeds(LIVE_FRACTION_NEGLIGIBLE, lowest):
            return
        block = objective.get("live_fraction", {"included": False})
        try:
            if known(block["included"]) is not True:
                self.add(11, "live_fraction_missing", "objective", f"the live fraction falls to {lowest:.4g}: the objective contains it")
            elif known(block.get("evaluation")) != "summed-over-condition-bins":
                self.add(11, "not_summed_over_bins", "objective", "the live fraction is summed over condition bins, never "
                                                                  "evaluated at a mean rate")
            elif known(block.get("time")) != "wall-clock":
                self.add(11, "live_time_counted_twice", "objective", "with a live fraction the sum runs over wall-clock time; "
                                                                     "live time already contains it")
            else:
                self.live_time_sum(block)
        except UnknownInput:
            self.unknown(11, "objective.live_fraction", "live fraction of the objective")
        merit = objective.get("figure_of_merit")
        if merit not in (None, "unknown", "yield"):
            self.add(11, "not_the_yield_form", "objective", f"the live fraction falls to {lowest:.4g}: the yield summed over condition bins "
                     f"is the form that contains it, the figure of merit is '{merit}'", "warning")

    def without_search(self) -> bool:
        return (self.ext.get("optimization") or {}).get("method") == "none"

    def live_time_sum(self, block: dict) -> None:
        """The terms of Y = sum_c e_c f_live(n_c) A_c t_c, and the spread of n tau inside the bins."""
        bins = self.ext["conditions"].get("bins")
        missing = [f"wall_clock_s of bin '{b['id']}'" for b in bins if "wall_clock_s" not in b
                   and not all(self.idle_bin(s, b["id"]) for s in self.stages)] if bins else ["conditions.bins with wall_clock_s"]
        missing += ["live_fraction.rate"] if "rate" not in block else []
        term = block.get("within_bin_term")
        if term is None and block.get("rate") != "recorded-rate":
            missing.append("live_fraction.within_bin_term")
        if missing:
            self.add(11, "sum_not_stated", "objective", f"the sum over the condition bins lacks {missing}", "warning")
        allowed = (self.ext.get("optimization") or {}).get("figure_of_merit_uncertainty")
        if term is not None and allowed is not None and block.get("rate") != "recorded-rate" and \
                known(term) > 0.1 * known(allowed) * (1.0 + SAME_VALUE):
            self.add(11, "within_bin_term_too_large", "objective", f"the spread inside the bins changes the sum by {term:g}, more than 0.1 of "
                     f"the uncertainty {allowed:g}: take narrower bins or the recorded rate")

    def objective_statements(self) -> None:
        objective = self.ext.get("objective")
        if objective is None:
            return  # reported by live_time_objective
        family, signals = objective["family"], objective.get("signals", [])
        needed = {"single-signal": ["figure_of_merit"], "multi-signal": ["aggregation"]}.get(family, [])
        missing = [k for k in needed if k not in objective]
        if objective.get("figure_of_merit") == "expected-limit" and "evaluator" not in objective:
            missing.append("evaluator")
        if objective.get("aggregation") == "weighted":
            missing += [f"signals.{s['id']}.weight" for s in signals if "weight" not in s]
        if missing:
            self.omitted(11, "figure_of_merit_not_stated", "objective", f"the objective '{family}' lacks {missing}")
        if not signals:
            self.add(11, "signals_not_stated", "objective", "the objective names no signal", "warning")

    # -- TD12
    def combinations(self) -> None:
        blocks = [(f"efficiency_plan.{p['id']}", p.get("combination"), 1) for p in self.plans.values()]
        blocks += [(f"offline_binding.{b['id']}", b.get("combination"), b.get("object_multiplicity", 1))
                   for b in self.ext.get("offline_binding", [])]
        for binding in self.ext.get("offline_binding", []):
            if "combination" not in binding and "object_multiplicity" not in binding:
                self.add(12, "multiplicity_not_stated", f"offline_binding.{binding['id']}", "state object_multiplicity: with more than one "
                         "object the efficiencies are combined", "warning")
        for where, block, multiplicity in blocks:
            if block is None:
                if multiplicity == "unknown":
                    self.unknown(12, where, "number of objects")
                elif multiplicity > 1:
                    self.add(12, "combination_missing", where, "several objects: state how their efficiencies are combined")
                continue
            if block["built_from"] in ("event-level-measurement", "unknown"):
                continue  # an unknown is reported with the markers
            missing = [k for k in ("independence_assumption", "independence_test") if k not in block]
            if missing:
                self.add(12, "independence_not_tested", where, f"efficiencies multiplied from factors need {missing}")

    def project_parts(self) -> None:
        parts = []
        if any(is_file_ref(s.get("pattern_table")) for _, b in self.rate_blocks() for c in b.get("columns", []) for s in c["stages"]):
            parts.append("TD3 against the rate-table file")
        if not self.illustrative:
            parts += [] if self.without_search() else ["TD6 (the objective was registered before the search)"]
            parts += ["TD13 (exposure and blinding)"]
        if self.needs_evidence():
            parts.append("TD9 (the evidence ids resolve)")
        for part in parts:
            self.rep.add("warning", "$", PROJECT_CHECK, f"{part}: run contracts/trigger_design.py check")


def validate_extension(doc: dict, rep: Report) -> None:
    """The single-file rules of a trigger-design (called by contracts.validate after the schema)."""
    from contracts.validate import _at_least
    if not _at_least(doc.get("contract_version"), CONTRACT_FROM):
        rep.add("error", "$.contract_version", "trigger_design.contract_too_old",
                f"a trigger-design needs contract_version {CONTRACT_FROM} or later")
    status = set(doc.get("status", []))
    if {"provisional", "validated-in-scope"} <= status:
        rep.add("error", "$.status", "status.conflict", "a 'provisional' trigger-design cannot be 'validated-in-scope'")
    if any(f.code.startswith("schema.") or f.code == "number.non_finite" for f in rep.errors):
        return  # the rules read a document of the declared shape, with finite numbers
    try:
        DesignRules(doc, rep).run()
    except (OverflowError, ZeroDivisionError) as exc:
        rep.add("error", "$.extension", "trigger_design.number_out_of_range", f"a number is too large or too small to compute with ({exc}): "
                "the rules after it did not run")
    if "validated-in-scope" in status and any(f.severity == "unresolved" for f in rep.findings):
        rep.add("error", "$.status", "trigger_design.validated_with_unresolved",
                "a design with an unresolved finding cannot carry 'validated-in-scope'")


# ---- the project check
def full_time(text) -> datetime | None:
    """An RFC 3339 date-time with its offset, or None (also for a bare date)."""
    if not isinstance(text, str) or not re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$", text):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


class ProjectCheck:
    """One run over an artifacts folder; every file is read once and results are kept per (path, sha256)."""

    def __init__(self, root: Path, artifacts: Path, decisions: Path | None, exposure: Path | None, profiles: list,
                 context=None):
        self.root, self.artifacts, self.decisions, self.exposure = root, artifacts, decisions, exposure
        self.profiles, self.context = profiles, context
        self.vocab = Vocabulary.with_profiles(profiles)
        self.files: dict[Path, tuple[str, Any]] = {}
        self.cache: dict = {}
        self.rep = Report()
        self.designs: dict[Path, dict] = {}
        self.specs: dict[Path, dict] = {}
        self.sources: list = []       # literature sources and claims of the folder

    # -- files
    def read(self, path: Path) -> tuple[str, Any]:
        """(sha256, JSON document or None) of a file."""
        if path not in self.files:
            content = path.read_bytes()
            try:
                doc = json.loads(content.decode("utf-8"))
            except (ValueError, RecursionError):
                doc = None
            self.files[path] = (hashlib.sha256(content).hexdigest(), doc)
        return self.files[path]

    def open_ref(self, item: tuple, where: str) -> tuple:
        """(document,) of a (ref, sha256) pair, the document None when the file is not JSON; () after a finding."""
        ref, declared = item
        path = (self.root / ref).resolve()
        if path != self.root and self.root not in path.parents:
            self.rep.add("error", where, "trigger_design.file_outside_root", f"{ref!r} lies outside the project root")
            return ()
        if self.context is not None and self.context.protected:
            from core.protected.guard import input_refusals
            refusals = input_refusals(self.context, [path], capabilities=KNOWN_CAPABILITIES)
            for refusal in refusals:
                self.rep.add("error", where, refusal["code"], refusal["message"])
            if refusals:
                return ()
        try:
            digest, doc = self.read(path)
        except OSError as exc:
            self.rep.add("error", where, "trigger_design.file_missing", f"cannot read {ref!r}: {exc.strerror}")
            return ()
        if digest != declared:
            self.rep.add("error", where, "trigger_design.file_hash_mismatch",
                         f"{ref!r} has sha256 {digest}, the design names {declared}")
            return ()
        return (doc,)

    def scan(self) -> None:
        from contracts.validate import validate_artifact
        for path in sorted(self.artifacts.rglob("*.json")):
            if any(part.startswith(".") for part in path.relative_to(self.artifacts).parts) or not path.is_file():
                continue
            real = path.resolve()
            if self.root not in real.parents:
                self.rep.add("error", str(path), "trigger_design.file_outside_root", "the file lies outside the project root")
                continue
            doc = self.read(real)[1]
            if not isinstance(doc, dict):
                continue
            kind = doc.get("artifact_type")
            if kind == ARTIFACT_TYPE:
                self.designs[real] = doc
            elif kind == "measurement-spec":
                self.specs[real] = doc
            elif kind == "literature-record":
                errors = sorted({f.code for f in validate_artifact(doc, self.vocab, context=self.context).errors})
                if errors:
                    self.rep.add("warning", real.relative_to(self.root).as_posix(), "trigger_design.literature_record_invalid",
                                 f"the record gives no evidence: {', '.join(errors)}")
                else:
                    self.sources += [*doc["extension"].get("sources", {}).values(), *doc["extension"].get("claims", {}).values()]

    def dependencies(self, path: Path) -> dict:
        from contracts.dependencies import validate_dependencies  # dependencies never calls this check back
        key = (path, self.read(path)[0])
        if key not in self.cache:
            self.cache[key] = validate_dependencies(path, self.root, vocab=self.vocab, context=self.context)
        return self.cache[key]

    # -- one design
    def check_design(self, path: Path) -> dict:
        from contracts.validate import SHAPE_ERRORS, validate_artifact
        doc = self.designs[path]
        self.rep = Report()
        single = validate_artifact(doc, self.vocab, context=self.context)
        self.rep.findings += [f for f in single.findings if f.code != PROJECT_CHECK]
        specs: list = []
        if not any(f.code in SHAPE_ERRORS or f.code.startswith(("schema.", "trigger_design.td0_")) for f in single.errors):
            rules = DesignRules(doc, self.rep)
            self.add_dependencies(path)
            named: dict = {}
            for where, item in file_refs(rules.ext, "$.extension"):
                named.setdefault(ref_key(item), where)
            read = {key: self.open_ref(key, where) for key, where in named.items()}
            opened = {key: found[0] for key, found in read.items() if found}
            self.rate_tables(rules, opened)
            if rules.needs_evidence():
                self.evidence(rules)
            if not rules.illustrative:
                exposure = self.exposure_record(rules, opened)
                if not rules.without_search():
                    self.registration(rules, opened, exposure)
                specs = [p for p, s in self.specs.items() if self.names(s, path)]
                self.exposed_samples(rules, exposure, specs)
        status = doc.get("status", [])
        open_findings = sorted({f.code for f in self.rep.findings if f.severity in ("error", "unresolved")})
        if "validated-in-scope" in status and open_findings:
            self.rep.add("error", "$.status", "trigger_design.validated_label_unsupported",
                         f"the design carries 'validated-in-scope' and the project check does not pass: {', '.join(open_findings)}")
        return {"file": path.relative_to(self.root).as_posix(), "artifact_id": doc.get("artifact_id"), "labels": status,
                "status": report_status(self.rep.findings), "findings": [f.as_dict() for f in self.rep.findings],
                "measurement_specs": [p.relative_to(self.root).as_posix() for p in specs]}

    def add_dependencies(self, path: Path) -> None:
        for f in self.dependencies(path)["findings"]:
            self.rep.add(f["severity"], f["path"], f["code"], f["message"])

    def rate_tables(self, rules: DesignRules, opened: dict) -> None:
        """TD3 for the {ref, sha256} form."""
        for where, block in rules.rate_blocks():
            for column in block.get("columns", []):
                for entry in column["stages"]:
                    key = ref_key(entry.get("pattern_table"))
                    if key in opened:
                        self.rate_table(rules, f"{where}.columns.{column['column']}.{entry['stage']}", opened[key], column, entry)
        if rules.opened:
            self.budgets_of_tables(rules)

    def budgets_of_tables(self, rules: DesignRules) -> None:
        """TD4 again with the totals of the opened tables in place of the declared ones."""
        found, tables = [], rules.opened
        try:
            for rules.opened in ({}, tables):
                rules.rep = Report()
                rules.budgets()
                found.append([f.as_dict() for f in rules.rep.findings])
        except (OverflowError, ZeroDivisionError):  # reported with the single file
            rules.rep = self.rep
            return
        self.rep.findings = [f for f in self.rep.findings if f.as_dict() not in found[0] or f.as_dict() in found[1]]
        self.rep.findings += [f for f in rules.rep.findings if f.as_dict() not in found[0]]
        rules.rep = self.rep

    def rate_table(self, rules: DesignRules, at: str, table, column: dict, entry: dict) -> None:
        report = check_rate_table(table, self.vocab)
        if not report.ok:
            return rules.add(3, "table_invalid", at, ", ".join(sorted({f.code for f in report.errors})))
        row = next((r for r in table["entries"] if (r["column"], r["stage"]) == (column["column"], entry["stage"])), None)
        if row is None:
            return rules.add(3, "table_entry_missing", at, "the rate table has no entry for this column and stage")
        prescales, stage_paths = rules.prescales(column["column"]), rules.stage_paths(entry["stage"])
        differing = sorted({k for k, d in row["prescales"].items()
                            if k not in stage_paths or prescales[k] != d or set(table["paths"][k]) != set(rules.paths[k].get("streams", []))}
                           | {k for k in stage_paths - set(row["prescales"]) if rules.off(k, column["column"]) is False})
        if differing:
            return rules.add(3, "table_other_menu", at, f"paths {differing} have another stage, prescale or stream list in "
                             "the rate table, or are in only one of the two")
        if table["source_class"] != column.get("source_class", rules.rates.get("source_class")):
            rules.add(3, "table_other_source", at, f"the rate table has source class '{table['source_class']}'")
        if set(table.get("samples", [])) != set(rules.rates.get("samples", [])):
            rules.add(3, "table_other_samples", at, f"the rate table names the samples {table.get('samples', [])}, the rate estimate "
                      f"{rules.rates.get('samples', [])}", "warning")
        rules.opened[at] = row["table"]
        try:
            rules.table_events(at, row["table"], entry["stage"], column["column"])
            rules.compare_totals(at, row["table"], entry, column["column"])
        except (OverflowError, ZeroDivisionError) as exc:
            self.rep.add("error", at, "trigger_design.number_out_of_range", f"a number is too large or too small to compute with ({exc})")

    # -- TD9
    def evidence(self, rules: DesignRules) -> None:
        from core.evidence.identifiers import normalize_arxiv
        from core.evidence.ledger import load_ledger
        bound = {b["profile"] for b in (rules.doc.get("bindings") or {}).get("experiments", [])}
        records = list(self.sources)
        for profile in self.profiles:
            folder = Path(profile["_dir"]) / "evidence"
            if profile["id"] in bound and (folder / "claims.json").is_file():
                sources, claims = load_ledger(folder / "sources.json", folder / "claims.json")
                records += [*sources, *claims]
        ids = {r["id"] for r in records if isinstance(r, dict) and "id" in r}
        for record in records:
            named = record.get("identifiers") if isinstance(record.get("identifiers"), dict) else {}
            for text in [named.get("arxiv"), *(named.get("arxiv_ids") or []), *(record.get("arxiv_ids") or [])]:
                arxiv = normalize_arxiv(text)
                if arxiv:
                    ids.add(f"arxiv:{arxiv[0]}")
        cited: set = set()
        todo: list = [rules.ext]
        while todo:
            value = todo.pop()
            if isinstance(value, dict):
                cited |= set(evidence_ids(value))
                todo += value.values()
            elif isinstance(value, list):
                todo += value
        unresolved = sorted(cited - ids)
        if unresolved:
            self.rep.add("error", "$.extension", "trigger_design.td9_evidence_unresolved",
                         f"{unresolved} are neither claims of a bound profile nor in a literature record of the folder")

    # -- TD6
    def exposure_record(self, rules: DesignRules, opened: dict):
        from contracts.lineage import check_exposure
        named: Any = rules.ext.get("exposure_record")
        if named is None:
            rules.add(13, "exposure_record_missing", "exposure_record", "the design names its exposure record")
        if ref_key(named) not in opened:
            return None
        record = opened[ref_key(named)]
        if self.exposure is not None and (self.root / named["ref"]).resolve() != self.exposure:
            rules.add(13, "exposure_record_other", "exposure_record", "the design names another exposure record than --exposure")
        if not check_exposure(record).ok:
            rules.add(13, "exposure_record_invalid", "exposure_record",
                      ", ".join(sorted({f.code for f in check_exposure(record).errors})))
            return None
        return record

    def registration(self, rules: DesignRules, opened: dict, exposure) -> None:
        from contracts.lineage import check_decision
        named: Any = (rules.ext.get("objective") or {}).get("registration")
        run = (rules.ext.get("optimization") or {}).get("search_run")
        for item, key in ((named, "objective.registration"), (run, "optimization.search_run")):
            if item is None:
                rules.add(6, "registration_missing", key, "the objective's decision record precedes the search run: name both")
        if ref_key(named) not in opened or ref_key(run) not in opened:
            return  # reported already: missing, unknown or not readable
        decision, search = opened[ref_key(named)], opened[ref_key(run)]
        path = (self.root / named["ref"]).resolve()
        if self.decisions is not None and self.decisions not in path.parents:
            rules.add(6, "decision_outside_folder", "objective.registration", "the decision record is not in the --decisions folder")
        report = check_decision(decision, exposure, path.parent)
        for f in report.findings:
            self.rep.add(f.severity, f"{named['ref']}:{f.path}", f.code, f.message)
        if not isinstance(decision, dict) or decision.get("category") != "selection":
            rules.add(6, "decision_category", "objective.registration", "the objective is registered in a decision record of category 'selection'")
        self.search_order(rules, decision, search)

    def search_order(self, rules: DesignRules, decision, search) -> None:
        from contracts.validate import validate_artifact
        where = "optimization.search_run"
        errors = sorted({f.code for f in validate_artifact(search, self.vocab, context=self.context).errors})
        if errors or search.get("artifact_type") != "computational-run":
            return rules.add(6, "search_run_invalid", where, f"the search run is a valid computational-run artifact: {errors}")
        registered, started = full_time(decision.get("time") if isinstance(decision, dict) else None), full_time(search["provenance"]["created"])
        if registered is None or started is None or registered == started:
            rules.add(6, "order_not_established", where, "the order of the registration and the search needs two different "
                      "full RFC 3339 times (decision time, provenance.created of the run)", "unresolved")
        elif registered > started:
            rules.add(6, "registered_after_search", where, "the objective was registered after the search ran")

    # -- TD13
    @staticmethod
    def design_ref(spec: dict):
        ext = spec.get("extension")
        return ext.get("trigger_design_ref") if isinstance(ext, dict) else None

    @staticmethod
    def names_plan(spec: dict) -> bool:
        ext = spec.get("extension")
        corrections = ext.get("corrections") if isinstance(ext, dict) else None
        return isinstance(corrections, list) and any(isinstance(c, dict) and "trigger_plan_ref" in c for c in corrections)

    def names(self, spec: dict, design: Path) -> bool:
        ref = self.design_ref(spec)
        return isinstance(ref, str) and (self.root / ref).resolve() == design

    def exposed_samples(self, rules: DesignRules, exposure, specs: list) -> None:
        from contracts.lineage import EXPOSING
        from contracts.validate import _norm_id
        exposing = {_norm_id(kind) for kind in EXPOSING}
        used, chosen = self.used_samples(rules)
        if rules.ext.get("exposure_record") == "unknown":
            rules.unknown(13, "exposure_record", "exposure of the data samples")
        entries: dict = {}
        for e in exposure["entries"] if exposure is not None else []:
            entries.setdefault(e["release_id"], set()).update(e["seen"])
        reads = {}
        for sample in (rules.samples[s] for s in sorted(used)):
            where = f"samples.{sample['id']}"
            if sample["origin"] == "unknown":
                rules.unknown(13, where, "origin of the sample")
            if sample["origin"] != "data":
                continue
            seen = entries.get(sample.get("release_id"))
            if seen is None and exposure is not None:
                rules.add(13, "sample_not_in_exposure_record", where, f"data sample '{sample['id']}' has no entry in the exposure record")
            reads[sample["id"]] = seen = seen or set()
            read = sorted(r for r in sample.get("regions_read", []) if _norm_id(r) in exposing)
            if sample["id"] in chosen and (read or seen & EXPOSING):
                rules.add(13, "signal_region_optimized", where, f"optimization sample '{sample['id']}' was released with "
                          f"{sorted(seen & EXPOSING)}, and the design read {read} in it")
        for path in specs:
            self.bound_spec(rules, path, reads)
        if not specs:
            rules.add(13, "no_specification", "samples", "no measurement-spec of the artifacts folder names this design in "
                      "trigger_design_ref: nothing tells which observables and regions are blinded", "warning")

    @staticmethod
    def used_samples(rules: DesignRules) -> tuple[set, set]:
        """(samples the design used, those used to optimize), from the blocks that name them and from their roles."""
        def with_role(roles: set) -> set:
            return {k for k, sample in rules.samples.items() if roles & set(sample["roles"])}
        chosen = set((rules.ext.get("optimization") or {}).get("optimization_samples", [])) | with_role({"optimization"})
        return chosen | rules.named_samples() | with_role({"rate", "evaluation", "reference-sizing", "online-input"}), chosen

    def bound_spec(self, rules: DesignRules, path: Path, reads: dict) -> None:
        from contracts.validate import _norm_id, validate_artifact
        from contracts.lineage import EXPOSING
        spec, name = self.specs[path], path.relative_to(self.root).as_posix()
        ext = spec["extension"]
        errors = sorted({f.code for f in validate_artifact(spec, self.vocab, context=self.context).errors})
        if errors:
            return self.rep.add("error", name, "trigger_design.spec_invalid", ", ".join(errors))
        self.add_dependencies(path)
        for file in self.dependencies(path)["checked"]:
            source = self.read(self.root / file)[1]
            if isinstance(source, dict) and source.get("artifact_type") == ARTIFACT_TYPE and "provisional" in source.get("status", []):
                self.rep.add("warning", name, "trigger_design.provisional_in_closure", f"{file} has simulated rates")
        for correction in ext.get("corrections", []):
            plan = correction.get("trigger_plan_ref")
            if plan is not None and plan not in rules.plans:
                self.rep.add("error", name, "trigger_design.plan_ref_unresolved", f"'{plan}' is no efficiency plan of the design")
        blinding = ext.get("blinding")
        if not isinstance(blinding, dict) or (blinding["blinded"] and not blinding.get("mask")):
            return rules.unknown(13, "samples", f"blinding of {name}")
        if not blinding["blinded"]:
            return
        mask = blinding["mask"]
        regions = {_norm_id(r) for r in mask.get("regions", [])}
        for sample_id, seen in reads.items():
            sample, where = rules.samples[sample_id], f"samples.{sample_id}"
            if "observables_read" not in sample or "regions_read" not in sample:
                rules.add(13, "reads_not_declared", where, f"{name} is blinded: state observables_read and regions_read", "unresolved")
            read = {_norm_id(r) for r in sample.get("regions_read", [])} & regions
            pairs = [(i["variable"], intervals_overlap(i, o)) for i in mask.get("intervals", []) for o in sample.get("observables_read", [])
                     if _norm_id(i["variable"]) == _norm_id(o["variable"])]
            overlap = [variable for variable, shared in pairs if shared]
            if None in {shared for _, shared in pairs}:
                rules.add(13, "input_unknown", where, f"whether the design read what {name} blinds in {sorted({v for v, s in pairs if s is None})}: a limit "
                          "is unknown, or low is above high", "unresolved")
            if read or overlap or seen & EXPOSING:
                rules.add(13, "blinded_data_read", where, f"{name} blinds {sorted(read | set(overlap)) or sorted(seen & EXPOSING)}, "
                                                          f"which the design read in sample '{sample_id}'")

    def run(self) -> dict:
        self.scan()
        top = self.rep
        if not self.designs:
            top.add("error", str(self.artifacts), "trigger_design.none_found", "the artifacts folder holds no trigger-design")
        for path, spec in self.specs.items():
            ref = self.design_ref(spec)
            if ref is None and self.names_plan(spec):
                top.add("error", path.relative_to(self.root).as_posix(), "trigger_design.spec_design_not_named",
                        "a correction has trigger_plan_ref and the specification no trigger_design_ref: the plan is not resolved")
            if ref is not None and not any(self.names(spec, design) for design in self.designs):
                top.add("unresolved", path.relative_to(self.root).as_posix(), "trigger_design.spec_design_not_found",
                        f"trigger_design_ref {ref!r} is no trigger-design of the artifacts folder")
        designs = [self.check_design(p) for p in self.designs]
        statuses = {report_status(top.findings), *(d["status"] for d in designs)}
        status = next(s for s in ("error", "unresolved", "ok") if s in statuses)
        return {"status": status, "root": str(self.root), "designs": designs, "findings": [f.as_dict() for f in top.findings],
                "note": "consistency of the recorded design; not evidence that the trigger performs as stated"}


def reversed_limits(item: dict) -> bool:
    """Whether an interval has its lower limit above the upper one, so that it holds nothing."""
    low, high = item.get("low"), item.get("high")
    return isinstance(low, (int, float)) and isinstance(high, (int, float)) and low > high


def intervals_overlap(blinded: dict, read: dict) -> bool | None:
    """Whether [low, high] of the two overlap; a limit that is missing does not restrict. None: a limit that is no number decides, or
    the limits are in the wrong order, which says nothing about what was meant."""
    if reversed_limits(blinded) or reversed_limits(read):
        return None

    def limit(item: dict, key: str, missing: float) -> float | None:
        value = item.get(key, missing)
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    def above(upper: dict, lower: dict) -> bool | None:
        """Whether upper.high > lower.low. An unknown limit of an interval is at least known by the other one."""
        high, low = limit(upper, "high", math.inf), limit(lower, "low", -math.inf)
        if high == math.inf or low == -math.inf:
            return True
        least, most = limit(upper, "low", -math.inf) if high is None else high, limit(lower, "high", math.inf) if low is None else low
        if least is not None and most is not None and exceeds(least, most):
            return True
        return None if None in (high, low) else False
    return all_true([above(read, blinded), above(blinded, read)])


def report_status(findings) -> str:
    severities = {f.severity for f in findings}
    return "error" if "error" in severities else ("unresolved" if "unresolved" in severities else "ok")


def check_project(root, artifacts=None, decisions=None, exposure=None, *, profiles: list | None = None,
                  protected: bool = False, context=None) -> dict:
    """The project check of every trigger-design under artifacts (default root); see the module docstring. profiles:
    loaded profile.json dicts whose evidence ledgers TD9 may use (default: the registered profiles)."""
    from core.protected.guard import ProtectedUseRefused, guard
    root = Path(root).resolve()
    folders = [Path(p).resolve() if p is not None else None for p in (artifacts or root, decisions, exposure)]
    try:
        ctx = guard("contracts.trigger_design.check_project", paths=[root, *folders], flag=protected, project=root,
                    context=context, capabilities=KNOWN_CAPABILITIES)
    except ProtectedUseRefused as exc:
        return {"status": "error", "root": str(root), "designs": [], "protected": True, "findings": [
            {"severity": "error", "path": r["path"], "code": r["code"], "message": r["message"]} for r in exc.refusals]}
    outside = [str(p) for p in folders if p is not None and p != root and root not in p.parents]
    if outside:
        return {"status": "error", "root": str(root), "designs": [], "findings": [
            {"severity": "error", "path": p, "code": "trigger_design.file_outside_root", "message": "outside the project root"}
            for p in outside]}
    if profiles is None:
        from contracts.registry import load_registry
        profiles = list(load_registry().profiles.values())
    assert folders[0] is not None
    return ProjectCheck(root, folders[0], folders[1], folders[2], profiles, ctx if ctx.protected else None).run()


@protected_main("contracts.trigger_design", keep_flag=True, capabilities=KNOWN_CAPABILITIES)
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="the project check of every trigger-design of an artifacts folder")
    p.add_argument("--root", type=Path, help="project root: refs resolve against it and nothing outside it is read")
    p.add_argument("--artifacts", type=Path, help="folder with the artifacts (default: the root)")
    p.add_argument("--decisions", type=Path, help="folder that must hold the objective's decision record")
    p.add_argument("--exposure", type=Path, help="the exposure record the design must name")
    p.add_argument("--profiles-from", dest="profiles_from", type=Path, help="project configuration (local profiles)")
    p.add_argument("--protected", action="store_true", help="protected mode (core/protected/guard.py)")
    p = sub.add_parser("rate-table", help="validate a trigger-rate-table/1 file")
    p.add_argument("file", type=Path)
    try:
        args = ap.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0

    def refuse(message: str) -> int:
        print(json.dumps({"status": "unreadable", "error": message}))
        return 2
    if args.cmd == "rate-table":
        if not args.file.is_file():
            return refuse(f"no file {args.file}")
        rep, _ = read_rate_table(args.file)
        status = report_status(rep.findings)
        print(json.dumps({"status": status, "findings": [f.as_dict() for f in rep.findings]}, indent=1))
        return {"ok": 0, "error": 1, "unresolved": 3}[status]
    given = [q.resolve() for q in (args.root, args.artifacts, args.decisions, args.exposure) if q is not None]
    if args.root is None and args.artifacts is None:
        return refuse("give --root or --artifacts")
    if not all(q.is_dir() for q in (args.root, args.artifacts, args.decisions) if q is not None) or \
            (args.exposure is not None and not args.exposure.is_file()):
        return refuse("--root, --artifacts and --decisions name folders, --exposure a file")
    root = args.root or Path(os.path.commonpath([str(q if q.is_dir() else q.parent) for q in given]))
    profiles = None
    if args.profiles_from is not None:
        from contracts.project import load_project
        try:
            project = load_project(args.profiles_from)
        except (OSError, ValueError) as exc:
            return refuse(f"cannot read {args.profiles_from}: {exc}")
        if not project.report.ok:
            return refuse(f"{args.profiles_from}: " + ", ".join(sorted({f.code for f in project.report.errors})))
        profiles = project.profiles
    out = check_project(root, args.artifacts, args.decisions, args.exposure, profiles=profiles, protected=args.protected)
    print(json.dumps(out, indent=1))
    return {"ok": 0, "error": 1, "unresolved": 3}[out["status"]]


if __name__ == "__main__":
    sys.exit(main())
