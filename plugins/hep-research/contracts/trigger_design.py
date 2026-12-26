#!/usr/bin/env python3
"""Rules TD0 to TD13 of the trigger-design artifact (contracts 3.38.0, schema trigger-design/1-rc), the
trigger-rate-table/1 reader, and the project-level check. Standard library only.

contracts/validate.py calls validate_extension() for every trigger-design. Budget verdicts are derived from the numbers
in the file; a verdict written in the artifact is ignored. Finding codes are trigger_design.td<N>_<name>:
  TD0  structure: acyclic stage graph, seeds from upstream, unique ids and rows of every keyed list, references resolve,
       physics paths reach an output stream, prescale columns (and condition bins) cover the operating range once
  TD1  every physics path has an efficiency plan that meets its method's requirement, with a measured bias check; a
       check that is planned but not run is unresolved
  TD2  reference and unbiased paths have a budget share, and run wherever a plan counts on them; the sizing meets the target
       sigma in every bin
  TD3  OR rate and bandwidth of every stage equal the values recomputed from the exclusive bit-pattern table, which holds
       the same paths as the stage
  TD4  every budget component holds with its headroom in every prescale column and must-hold variation; live fractions
  TD5  offline cuts lie on the plateau over the whole selected range, or the turn-on is applied with a shape uncertainty; every
       physics path has its own binding for each variable that it or a seed of it cuts on
  TD6  optimization and evaluation samples are disjoint (or cross-fitted) and hold no measurement sample; [project] the
       objective was registered before the search ran
  TD7  k-of-n and coincidence-veto logic states accidentals, the channel-independence test and the losses of a veto; an
       unknown value is a warning here
  TD8  streaming and self-triggered stages keep a sized unreduced or randomly triggered fraction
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
prescales count (TD1, TD2, TD5, TD8) as if they were all named.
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
from datetime import datetime
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from contracts import KNOWN_CAPABILITIES  # noqa: E402
from contracts.schema import Report, validate  # noqa: E402
from contracts.vocab import Vocabulary  # noqa: E402
from core.protected.guard import protected_main  # noqa: E402

ARTIFACT_TYPE = "trigger-design"
CONTRACT_FROM = "3.38.0"                  # the first contracts version that has the type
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
SAME_VALUE = 1e-12
REFERENCE_CUT_METHODS = ("orthogonal-reference", "subsystem-orthogonal", "unbiased-stream", "emulation-on-unbiased")
INJECTION_METHODS = ("waveform-injection", "calibration-source")
OPAQUE_NODES = ("external", "score", "window-multiplicity")  # their variables are those listed in cut_variables
ACCIDENTAL_FIELDS = ("rate_hz", "treatment", "window_convention", "window_s", "retriggering", "within_validity", "relative_bound")
LOGIC_PARAMETERS = {"window-multiplicity": ("minimum_multiplicity", "window_s"), "external": ("signal",), "random": ("rate_hz",)}
BACKGROUND_COUNTS = ("background_pass", "background_fail")
SAMPLE_ROLES = ("rate", "optimization", "evaluation", "reference-sizing", "online-input")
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
    return 1.0 - math.prod(1.0 - s for s in shares)


def table_totals(table: dict, prescales: dict, streams: dict) -> dict:
    """{"rate_hz", "bandwidth_Bps", "paths": {id: (rate, unique rate)}} after prescales, from exclusive bit patterns.
    prescales: path id -> integer (default 1); streams: path id -> output streams. ValueError names a table that cannot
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


def total_problems(table: dict, declared: dict, prescales: dict, streams: dict, tolerance) -> list:
    """[(severity, code suffix, message)]: the declared or_rate_hz, bandwidth_Bps and paths[] against the table. With the
    tolerance 'unknown' a difference that a declared rounding could explain is unresolved."""
    largest = MAX_ROUNDING if tolerance == "unknown" else max(tolerance, RATE_TOLERANCE)
    twice = repeated_patterns(table)
    if twice:
        return [("error", "pattern_repeated", f"patterns {twice} are not exclusive: list each set of fired paths once")]
    try:
        totals = table_totals(table, prescales, streams)
    except UnknownInput:
        return [("unresolved", "input_unknown", "the prescales of the bit-pattern table are unknown")]
    except ValueError as exc:
        return [("error", "table_incomplete", str(exc))]
    out = []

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
        for severity, code, message in total_problems(entry["table"], entry, entry["prescales"], doc["paths"], RATE_TOLERANCE):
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


def cover_problems(variables: list, boxes: list) -> list:
    """(kind, message) for every defect of the cover of the operating range by the boxes' intervals: 'interval' (a
    malformed one), 'gap' or 'overlap'. Boxes are half-open, so a shared edge is no overlap."""
    problems = []
    allowed = {v["name"]: {known(x) for x in v["values"]} for v in variables if "values" in v}
    limits = {v["name"]: {"values"} if "values" in v else {"low", "high"} for v in variables}
    axes = []
    for var in variables:
        if "values" in var:
            axes.append([(var["name"], x) for x in var["values"]])
            continue
        if "low" not in var or "high" not in var:
            return [("interval", f"condition variable '{var['name']}' needs low and high, or values")]
        low, high = known(var["low"]), known(var["high"])
        edges = {low, high}
        for box in boxes:
            interval = box["intervals"].get(var["name"], {})
            edges |= {known(interval[k]) for k in ("low", "high") if k in interval}
        inside = sorted(x for x in edges if low <= x <= high)
        axes.append([(var["name"], 0.5 * (a + b)) for a, b in zip(inside, inside[1:]) if exceeds(b, a, low, high)])
        if low >= high:
            return [("interval", f"operating range of '{var['name']}' is empty")]
    for box in boxes:
        for name, interval in box["intervals"].items():
            if {known(x) for x in interval.get("values", [])} - allowed.get(name, set()):
                problems.append(("interval", f"'{box['id']}': interval of '{name}' has values that the variable has not"))
                continue
            ordered = "low" not in interval or "high" not in interval or known(interval["low"]) < known(interval["high"])
            if not ordered or not set(interval) & limits.get(name, set()):
                problems.append(("interval", f"'{box['id']}': interval of '{name}' is empty, has the wrong kind of limits or "
                                             "names no condition variable"))
    if problems:
        return problems
    if math.prod(len(a) for a in axes) > MAX_COVER_CELLS:
        return [("interval", "too many condition intervals to check the cover")]

    def contains(box: dict, cell) -> bool:
        for name, x in cell:
            interval = box["intervals"].get(name, {})
            if isinstance(x, str):
                if "values" in interval and x not in interval["values"]:
                    return False
            elif not interval.get("low", -math.inf) <= x < interval.get("high", math.inf):
                return False
        return True
    for cell in itertools.product(*axes):
        holders = [b["id"] for b in boxes if contains(b, cell)]
        where = ", ".join(f"{n} = {x}" for n, x in cell)
        if not holders:
            problems.append(("gap", f"no interval covers {where}"))
        elif len(holders) > 1:
            problems.append(("overlap", f"{holders} both cover {where}"))
    return problems


def live_fraction(dead_time: dict, entry: dict) -> float:
    """f_live of one stage and condition bin from its dead-time model."""
    model = known(dead_time["model"])
    if model == "simulated":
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
    excluded = set()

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


class DesignRules:
    """The single-file rules on one trigger-design whose schema is valid."""

    def __init__(self, doc: dict, rep: Report):
        self.doc, self.rep = doc, rep
        self.ext, self.excluded = without_not_applicable(doc["extension"])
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
        for name in ("sources", "active_seeds", "with_seeds", "required", "share_bounds", "stage_paths", "off"):  # each path asks for its seeds again
            setattr(self, name, functools.lru_cache(maxsize=None)(getattr(self, name)))

    def add(self, rule: int, name: str, path: str, message: str, severity: str = "error") -> None:
        if self.illustrative and rule in ILLUSTRATIVE_WARNINGS:
            severity = "warning"
        self.rep.add(severity, f"$.extension.{path}", f"trigger_design.td{rule}_{name}", message)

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
        from contracts.validate import _listed, _markers
        td7 = re.compile(r"\.(accidentals|channel_independence|random_veto_loss|veto_self_inefficiency)\b")
        for path, marker in _markers(self.ext, "$.extension"):
            if not _listed(path, self.doc.get("unresolved_inputs")):
                self.rep.add("error", path, "trigger_design.unresolved_not_listed",
                             f"'{marker}' is not named in unresolved_inputs: list every open input explicitly")
            else:
                self.rep.add("warning" if td7.search(path) else "unresolved", path, "trigger_design.input_unresolved",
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
                if k not in ("headroom", "verdict", "evidence_ids", "notes") and v != "not-applicable"}

    def sample_uses(self) -> dict:
        """{role: the samples that a block of the design names for it}."""
        block, online = self.ext.get("optimization") or {}, self.ext.get("online_inputs") or {}
        return dict(zip(SAMPLE_ROLES, (
            set(self.rates.get("samples", [])), set(block.get("optimization_samples", [])), set(block.get("evaluation_samples", [])),
            {s for plan in self.plans.values() for s in plan.get("sizing", {}).get("samples", [])},
            {r["sample"] for r in online.get("data_model_agreement", []) if "sample" in r})))

    def named_samples(self) -> set:
        """The samples that some block of the design names."""
        return set().union(*self.sample_uses().values())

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
            for path in self.paths.values():
                if not self.reaches_stream(path["id"], set()):
                    self.add(0, "no_output_stream", f"paths.{path['id']}", f"{path['role']} path '{path['id']}' reaches no output stream",
                             "error" if path["role"] == "physics" else "warning")
        self.variable_names()
        for where, boxes in (("prescale_columns", ext["prescale_columns"]), ("conditions.bins", ext["conditions"].get("bins"))):
            if not boxes:
                continue
            try:
                for kind, message in cover_problems(ext["conditions"]["variables"], boxes)[:5]:
                    self.add(0, f"condition_{kind}", where, message)
            except UnknownInput:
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
            if "unreduced_sample" in stage and ext.get("efficiency_plan") is not None:
                resolve(f"{where}.unreduced_sample", [stage["unreduced_sample"]["sizing_plan"]], self.plans, "efficiency plan")
        for path in self.paths.values():
            where = f"paths.{path['id']}"
            resolve(where, [path["stage"]], self.stages, "stage")
            resolve(f"{where}.streams", path.get("streams", []), self.streams, "stream")
            resolve(f"{where}.seeds", path.get("seeds", []), self.paths, "path")
            for node in logic_nodes(path.get("logic")):
                self.logic_node(where, node)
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
            sizing = plan.get("sizing", {})
            resolve(f"{where}.sizing.samples", sizing.get("samples", []), self.samples, "sample")
            resolve(f"{where}.sizing.bins", [c["column"] for row in sizing.get("bins", []) for c in row.get("columns", [])], self.columns,
                    "prescale column")
        for binding in ext.get("offline_binding", []):
            resolve(f"offline_binding.{binding['id']}.paths", binding.get("paths", []), self.paths, "path")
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

    def logic_node(self, where: str, node: dict) -> None:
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
        if "veto" in node and node["op"] not in ("k-of-n", "coincidence-veto"):
            self.add(0, "veto_not_allowed", f"{where}.logic", f"'{node['op']}' has no veto: write it as 'coincidence-veto', which "
                                                              "states the veto losses")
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
            yield f"robustness.{variation['id']}", variation

    def prescales(self, column_id: str) -> dict:
        chosen = self.columns[column_id].get("prescales", {})
        return {k: chosen.get(k, p.get("prescale", 1)) for k, p in self.paths.items()}

    def path_streams(self) -> dict:
        return {k: p.get("streams", []) for k, p in self.paths.items()}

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

    def required(self, path_id: str) -> set:
        """What holds for every event of the path: that the path accepted it, its cut variables and threshold sides, and what
        all its seeds share."""
        own = {("path", path_id)} | {("variable", v) for n in self.cuts(path_id, own=True) for v in cut_variables(n)}
        own |= {("side", n["variable"], n["comparison"]) for n in self.cuts(path_id, own=True) if n["op"] == "threshold"}
        seeds = [] if self.reads_unselected(path_id) else [self.required(s) for s in self.active_seeds(path_id)]
        return own | (set.intersection(*seeds) if seeds else set())

    def seeded_within(self, path_id: str, reference: str) -> bool:
        """Whether each event that the path accepts was accepted by a seed of the reference, or by the reference itself."""
        if path_id == reference or path_id in self.active_seeds(reference):
            return True
        seeds = [] if self.reads_unselected(path_id) else self.active_seeds(path_id)
        return bool(seeds) and all(self.seeded_within(s, reference) for s in seeds)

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

    def compare_kept_share(self, rule: int, name: str, where: str, share: float, path_id: str, column_id: str | None = None) -> None:
        """share, which a sizing or a stage relies on, against what the path keeps in one column, or in every column that does
        not switch it off (TD2 reports those that do)."""
        kept = {c: self.kept_share_range(path_id, c) for c in ([column_id] if column_id else self.columns)}
        above = [c for c, (_, high) in kept.items() if (high > 0 or column_id) and share > high * (1.0 + SAME_VALUE)]
        still_open = [c for c, (low, high) in kept.items() if c not in above and high > 0 and share > low * (1.0 + SAME_VALUE)]
        if above:
            self.add(rule, name, where, f"'{path_id}' with its seeds keeps less than the share {share:g} in columns {above}")
        if still_open:
            self.omitted(rule, "kept_share_not_stated", where, f"'{path_id}' has several seeds, and whether it keeps the "
                         f"share {share:g} depends on which of them accept its events: state kept_shares in columns {still_open}")

    # -- TD1 and TD2
    def efficiency_plans(self) -> None:
        for path in self.paths.values():
            where = f"paths.{path['id']}"
            if path["role"] == "physics":
                if not any(p["path"] == path["id"] for p in self.plans.values()):
                    self.add(1, "plan_missing", where, f"physics path '{path['id']}' has no efficiency plan")
                if "logic" not in path:
                    self.omitted(1, "path_logic_not_stated", where, f"physics path '{path['id']}' does not state its logic")
                probed = set(path.get("probed_variables", []))
                left = {k: sorted(v) for k, v in self.unprobed_cuts(path["id"]).items() if v}
                if not probed:
                    self.add(1, "probed_variables_missing", where, f"physics path '{path['id']}' names no probed variable")
                elif left and "unknown" not in probed:
                    self.add(1, "cut_not_probed", where, f"no plan probes the variables {left}, on which the path or a seed that is no "
                             "physics path cuts", "warning")
                hidden = self.hidden_cuts(path["id"])
                silent = [p for p in hidden if (self.paths[p]["role"] != "physics" or (p == path["id"] and "logic" in path))]
                if silent:
                    self.omitted(1, "path_cuts_not_stated", where, f"the logic of {silent} does not state the variables it depends on: give "
                                 "cut_variables, so that the probed variables and the offline bindings can be compared with them")
                unused = sorted(probed - {"unknown"} - {v for n in self.cuts(path["id"]) for v in cut_variables(n)})
                if unused and not hidden:
                    self.add(1, "probed_not_cut", where, f"neither the path nor a seed cuts on the probed variables {unused}", "warning")
                self.physics_path_off(where, path["id"])
        self.reference_paths()
        for plan in self.plans.values():
            where = f"efficiency_plan.{plan['id']}"
            try:
                self.plan_method(where, plan)
            except UnknownInput:
                self.unknown(1, where, f"requirement of method '{plan['method']}'")
            self.bias_check(where, plan)
            self.sizing(where, plan)

    def unprobed_cuts(self, path_id: str) -> dict:
        """{path or seed: its cut variables that neither the path nor a plan of the seed probes}. A physics seed has its own plan."""
        probed, planned = set(self.paths[path_id].get("probed_variables", [])), {p["path"] for p in self.plans.values()}
        out = {}
        for k in self.with_seeds(path_id):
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

    def plan_method(self, where: str, plan: dict) -> None:
        method, reference = known(plan["method"]), plan.get("reference_path")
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
        if method == "emulation-on-unbiased" and "online_inputs" not in self.excluded and plan["path"] not in {
                r["path"] for r in (self.ext.get("online_inputs") or {}).get("emulator_agreement", [])}:
            self.add(1, "emulator_agreement_missing", where, f"online_inputs has no emulator agreement of '{plan['path']}'", "warning")
        if known(reference) is None or reference == plan["path"]:
            self.add(1, "reference_missing", where, f"{method} needs a reference path other than the measured path")
            return
        if "both_fired_rule" not in plan:
            self.add(1, "both_fired_rule_missing", where,
                     "state how an event that fires both the reference and the physics path is counted", "warning")
        probed = set(self.paths[plan["path"]].get("probed_variables", []))
        if not self.paths[reference].get("streams"):
            self.add(1, "reference_not_written", where, f"'{reference}' writes to no stream itself: the sample holds only what another "
                                                        "path accepted", "warning")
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

        variable = known(chain["variable"])

        def thresholds(path_id: str) -> dict:
            """The tightest threshold per comparison, of the path together with its seeds."""
            values: dict = {}
            for node in (n for k in self.with_seeds(path_id) for n in logic_nodes(self.paths[k].get("logic"))):
                if node["op"] == "threshold" and known(node["variable"]) == variable:
                    values.setdefault(known(node["comparison"]), []).append(known(node["value"]))
            return {c: max(v) if c == ">=" else min(v) for c, v in values.items()}
        loose, tight = thresholds(reference), thresholds(plan["path"])
        if not any(c in loose and (exceeds(tight[c], loose[c]) if c == ">=" else exceeds(loose[c], tight[c])) for c in tight):
            self.add(1, "reference_not_looser", where,
                     f"'{reference}' has no looser threshold than '{plan['path']}' on '{variable}'")
        given = self.required(plan["path"])
        if known(chain["nested"]) is True and ("path", reference) not in given:
            own = {("variable", v) for n in self.cuts(reference, own=True) for v in cut_variables(n)}
            own |= {("side", n["variable"], n["comparison"]) for n in self.cuts(reference, own=True) if n["op"] == "threshold"}
            more = [f"the {'cut variable' if kind == 'variable' else 'threshold on'} {' '.join(name)}" for kind, *name in sorted(own - given)]
            # one seed is enough: the seeds of the reference demand nothing more when they include those of the path
            if not self.reads_unselected(reference) and not self.seeded_within(plan["path"], reference):
                more.append(f"the seeds {self.seeds(reference)[:5]}")
            if reference in self.hidden_cuts(reference):
                more.append("unstated cuts")
            if more:
                self.add(1, "chain_not_nested", where, f"T2 does not imply T1 by the stated logic: '{reference}' has "
                         f"{', '.join(more)}, which '{plan['path']}' has not", "warning")

    def bias_check(self, where: str, plan: dict) -> None:
        check = plan.get("bias_check")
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

    def reference_paths(self) -> None:
        """Every reference and unbiased path has a budget share and a plan; a path that a plan uses is on wherever it is needed."""
        used = {p["reference_path"] for p in self.plans.values() if p.get("reference_path") not in (None, "unknown", p["path"])}
        needed = {k for k, p in self.paths.items() if p["role"] in ("reference", "unbiased")}
        for path_id in sorted(needed):
            where, share = f"paths.{path_id}", self.paths[path_id].get("budget_share")
            if share == "unknown":
                self.unknown(2, where, "budget share")
            elif not share:
                self.add(2, "budget_share_missing", where, f"{self.paths[path_id]['role']} path '{path_id}' has no budget share above zero")
            if path_id not in used:
                self.omitted(2, "path_not_sized", where, f"no efficiency plan uses '{path_id}' as its reference, so nothing sizes "
                             "it; a path that is no reference has the role 'monitoring'")
        for path_id in sorted(needed | used):
            off = {c for c in self.columns if self.no_reference(path_id, c)}
            missed = off if len(off) == len(self.columns) else set()
            open_columns: set = set()
            for plan in self.plans.values():
                if plan.get("reference_path") == path_id:
                    if any(self.off(plan["path"], c) is None for c in off):
                        self.unknown(2, f"efficiency_plan.{plan['id']}", f"whether '{plan['path']}' runs where its reference is off")
                    active = {c for c in off if self.off(plan["path"], c) is False}
                    sized = {part.get("column") for row in plan.get("sizing", {}).get("bins", []) for part, _ in sizing_parts({}, row)
                             if part.get("signal_probes") != 0}
                    missed |= active if None in sized or not sized else active & sized
                    open_columns |= active - missed
            if missed:
                self.add(2, "path_switched_off", f"paths.{path_id}", f"reference '{path_id}' or every seed of it is switched off "
                                                                     f"in columns {sorted(missed)}, where a plan needs it")
            if open_columns - missed:
                self.add(2, "column_not_measured", f"paths.{path_id}", f"a path that '{path_id}' measures takes events in columns "
                         f"{sorted(open_columns - missed)}, where '{path_id}' is off and the sizing counts nothing", "warning")
        self.budget_shares()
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
            limit = self.limits(stage).get("rate_hz", "unknown")
            for path_id, share in shares.items():
                used = {c["column"]: self.path_rate(entry, c["column"], path_id) for c in self.rates.get("columns", [])
                        for entry in c["stages"] if entry["stage"] == stage_id}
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
                    self.compare_kept_share(2, "prescale_larger_than_sized", where, share, known(reference), column)
            except UnknownInput:
                self.unknown(2, where, "share of the reference sample")

    # -- TD3
    def rate_totals(self) -> None:
        if not self.rates:
            return self.add(3, "rate_estimate_missing", "rate_estimate", "a design states its rates",
                            "warning" if self.illustrative else "error")
        self.rate_uncertainties()
        new_paths = set(self.paths) - set((self.ext.get("existing_menu") or {}).get("paths", []))
        for where, block in self.rate_blocks():
            for column in block.get("columns", []):
                for entry in column["stages"]:
                    at = f"{where}.columns.{column['column']}.{entry['stage']}"
                    table = entry.get("pattern_table")
                    if table is None and where == "rate_estimate" and not self.illustrative:
                        self.demand(self.idle(entry["stage"], column["column"]), 3, "pattern_table_missing", at,
                                    "give the exclusive bit-pattern table, inline or as {ref, sha256}")
                    if isinstance(table, dict) and "patterns" in table:
                        self.compare_totals(at, table, entry, column["column"])
                        self.table_paths(at, table, entry["stage"], column["column"])
                    elif table is None:
                        self.path_rates(at, entry)
                    if self.ext["mode"] == "incremental" and where == "rate_estimate" and not self.illustrative:
                        given = {r["path"] for r in entry.get("paths", []) if "unique_rate_hz" in r}
                        added = {p for p in new_paths & self.stage_paths(entry["stage"]) if not self.off(p, column["column"])}
                        left = sorted(added - given)
                        if left or added and "bandwidth_taken_from_existing_Bps" not in entry:
                            self.demand(all_true(self.off(p, column["column"]) for p in left or added), 3, "unique_rate_missing", at,
                                        f"incremental mode gives the unique rate of every new path (missing: {left}) and "
                                        "bandwidth_taken_from_existing_Bps")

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

    def table_paths(self, where: str, table: dict, stage_id: str, column_id: str) -> None:
        """An inline table holds every path of its stage; one of rate 0 is a pattern of rate 0. A path that is off in the column,
        itself or with all its seeds, may be left out, and has no rate after prescales."""
        fired = {p for pattern in table["patterns"] for p in pattern["paths"]}
        for state in (False, None):
            left = sorted(p for p in self.stage_paths(stage_id) - fired if self.off(p, column_id) is state)
            if left:
                self.demand(state, 3, "table_paths_missing", where, f"no pattern holds {left}: the totals are those of a smaller menu")
        counted = {p for pattern in table["patterns"] if pattern["rate_hz"] not in (0, "unknown") for p in pattern["paths"]}
        off = sorted(p for p in counted if self.off(p, column_id))
        if off and table["prescale_state"] == "after-prescale":
            self.add(3, "switched_off_path_fires", where, f"{off} or all their seeds have the prescale 0, and a rate after prescales")

    def path_rates(self, where: str, entry: dict) -> None:
        """Without a table: a path fires no more often than its stage, and alone no more often than at all."""
        for row in entry.get("paths", []):
            rates = [row.get("unique_rate_hz", 0.0), row["rate_hz"], entry["or_rate_hz"]]
            if "unknown" not in rates and (rates[0] > rates[1] * (1.0 + SAME_VALUE) or rates[1] > rates[2] * (1.0 + SAME_VALUE)):
                self.add(3, "path_rate_mismatch", where, f"path '{row['path']}': unique rate {rates[0]:g}, rate {rates[1]:g} and OR rate "
                                                         f"{rates[2]:g} do not increase")

    def compare_totals(self, where: str, table: dict, entry: dict, column_id: str) -> None:
        for severity, code, message in total_problems(table, entry, self.prescales(column_id), self.path_streams(),
                                                      self.rates.get("declared_rounding", RATE_TOLERANCE)):
            if not (self.illustrative and severity == "unresolved"):  # only where values are present
                self.add(3, code, where, message, severity)

    # -- TD4
    def budgets(self) -> None:
        for where, block in self.rate_blocks():
            must_hold = block.get("must_hold", True)
            severity = {True: "error", False: "warning"}.get(must_hold, "unresolved")
            entries = {(c["column"], s["stage"]): s for c in block.get("columns", []) for s in c["stages"]}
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
                        self.components(at, limits, stage["budget"]["headroom"], entry, severity, column)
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

    def components(self, where: str, limits: dict, headroom, entry: dict, severity: str, column_id: str) -> None:
        usage = entry.get("usage", {})
        used: dict = {k: usage[k] for k in USAGE_COMPONENTS if k in usage}
        used.update(rate_hz=entry["or_rate_hz"], bandwidth_Bps=entry["bandwidth_Bps"])
        table = entry.get("pattern_table")
        if isinstance(table, dict) and "patterns" in table:  # the recomputed totals decide, not the declared ones
            try:
                totals = table_totals(table, self.prescales(column_id), self.path_streams())
                used.update(rate_hz=totals["rate_hz"], bandwidth_Bps=totals["bandwidth_Bps"])
            except (UnknownInput, ValueError):  # TD3 reports the table
                pass
        if "farm_cores" in limits:
            cpu = [usage.get("input_rate_hz"), usage.get("cpu_s_per_event")]
            if None not in cpu:
                used["farm_cores"] = "unknown" if "unknown" in cpu else cpu[0] * cpu[1]
        for name, limit in limits.items():
            if name not in used and limit != "unknown":
                self.demand(self.idle(entry["stage"], column_id), 4, "usage_missing", where, f"'{name}' has a budget and no usage", severity)
            elif "unknown" in (limit, headroom, used.get(name)):
                self.unknown(4, where, f"budget component '{name}'")
            elif used[name] > limit * (1.0 - headroom) * (1.0 + SAME_VALUE):
                self.add(4, "budget_exceeded", where, f"{name}: {used[name]:.6g} used, {limit * (1.0 - headroom):.6g} "
                         f"allowed ({limit:g} with headroom {headroom:g})", severity)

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
            needed = {"live_fraction_target"} | (set() if dead_time["model"] == "simulated" else {"tau_s"})
            if not needed <= set(dead_time):
                if where == "rate_estimate":
                    self.add(4, "live_fraction_target_missing", f"graph.stages.{stage['id']}.dead_time",
                             "a dead-time-limited stage gives its dead time and its live-fraction target")
                continue
            for bin_id in self.bins:
                idle, row = self.idle_bin(stage["id"], bin_id), rows.get((stage["id"], bin_id))
                key = "live_fraction" if dead_time["model"] == "simulated" else "input_rate_hz"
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
        covered: dict = {k: set() for k, p in self.paths.items() if p["role"] == "physics" and not self.always_off(k)}
        cut_offline: set = set()  # the variables that a binding with an offline cut follows
        for binding in self.ext.get("offline_binding", []):
            where, listed = f"offline_binding.{binding['id']}", binding.get("trigger_variables")
            names = {binding["variable"], *(listed or [])} - {"unknown"}
            linked = names & {v for k in self.bound_paths(binding) for n in self.cuts(k) for v in cut_variables(n)}
            for path_id in set(self.bound_paths(binding)) & set(covered):
                covered[path_id] |= {binding["variable"], *(listed or [])}
            if {"low", "high"} & set(binding.get("cut", {})):
                cut_offline |= names
            if set(listed or []) - linked or (listed is None and not linked):
                self.omitted(5, "binding_not_linked", where, f"no path of the binding cuts on {sorted(set(listed or names) - linked)}: "
                             "name in trigger_variables the online variables it follows, or [] for none")
            if linked or listed:
                try:
                    self.plateau(where, binding, self.cut_sides(binding, names))
                except UnknownInput:
                    self.unknown(5, where, "turn-on")
        for path_id, names in covered.items():
            left = {v for n in self.cuts(path_id) for v in cut_variables(n)} - names
            if left and "unknown" in names:
                self.unknown(5, f"paths.{path_id}", f"binding that follows {sorted(left)}")
            elif left:
                self.add(5, "variable_not_bound", f"paths.{path_id}", f"'{path_id}' with its seeds cuts on {sorted(left)}, which no offline binding "
                         "of this path follows" + (f"; an offline cut on {sorted(left & cut_offline)} is stated" if left & cut_offline else ""),
                         "error" if left & cut_offline else "warning")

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
        chosen, judged = block["optimization_samples"], block["evaluation_samples"]

        def identities(ids) -> set:  # the id and, when given, the file hash: one file under two ids is one sample
            files = [self.samples[i].get("file") for i in ids]
            return set(ids) | {f["sha256"] for f in files if isinstance(f, dict)}
        measured = [k for k, s in self.samples.items() if "measurement" in s["roles"]]
        nameless = {k for k in {*chosen, *judged, *measured} if "file" not in self.samples[k]}
        for names, severity in ((sorted(k for k in nameless if self.samples[k]["origin"] == "data"), "unresolved"),
                                (sorted(k for k in nameless if self.samples[k]["origin"] != "data"), "warning")):
            if names:
                self.add(6, "sample_file_not_stated", "samples", f"{names} name no file, so one file under two ids is not found", severity)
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
        """What section 'optimization' states besides the samples; no verdict depends on it."""
        missing = [k for k in ("search_space", "evaluations", "selection_rule", "pareto_file", "optimism", "flatness",
                               "figure_of_merit_uncertainty") if not block.get(k) and block.get(k) != 0]
        if "value" not in block.get("flatness", {"value": None}):
            missing.append("flatness.value")
        for row in block.get("search_space", []):
            needed = {"categorical": {"values"}, "unknown": set()}.get(row["kind"], {"low", "high"})
            missing += [f"search_space.{row['name']}.{k}" for k in sorted(needed - set(row))]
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
                if node["op"] not in ("k-of-n", "coincidence-veto"):
                    continue
                accidentals = node.get("accidentals", {})
                missing = [f"accidentals.{k}" for k in ACCIDENTAL_FIELDS if k not in accidentals]
                independence = node.get("channel_independence", {})
                missing += [f"channel_independence.{k}" for k in ("assumption", "test") if k not in independence]
                if "test" in independence and "result" not in independence["test"]:
                    missing.append("channel_independence.test.result")
                if "veto" in node:
                    missing += [k for k in ("random_veto_loss", "veto_self_inefficiency") if k not in node]
                if missing:
                    self.add(7, "statement_missing", where, f"'{node['op']}' logic states {missing} ('unknown' is allowed)")
                self.accidental_validity(where, accidentals)
                left = [k for k in ("uncertainty", "file") if k not in independence.get("test", {k: None})]
                if left:
                    self.add(7, "test_not_documented", where, f"the independence test lacks {left}", "warning")
                windows = {node.get("window_s"), accidentals.get("window_s")} - {None, "unknown"}
                if len(windows) == 2 and exceeds(max(windows), min(windows)):
                    self.add(7, "window_differs", where, f"the logic and its accidentals have the windows {sorted(windows)}", "warning")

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
            if sample is None and stage.get("streaming") == "unknown" and stage["kind"] != "front-end-self-trigger" \
                    and stage["id"] not in self_triggered:
                self.unknown(8, where, "whether the stage is streaming")
                continue
            if sample is None or sample["fraction"] == 0:
                self.add(8, "unreduced_sample_missing", where, "a streaming or self-triggered stage keeps an unreduced or "
                                                               "randomly triggered fraction above zero")
                continue
            sizing = self.plans.get(sample["sizing_plan"], {}).get("sizing", {})
            if not sizing or sizing_form(sizing):
                self.add(8, "fraction_not_sized", where, f"plan '{sample['sizing_plan']}' sizes no unreduced fraction")
                continue
            try:
                needed, fraction = max(assumed_shares(sizing).values(), default=0.0), known(sample["fraction"])
            except UnknownInput:
                self.unknown(8, where, "unreduced fraction")
                continue
            if fraction < needed * (1.0 - SAME_VALUE):
                self.add(8, "fraction_too_small", where, f"fraction {fraction:g} is below the sized {needed:g}")
            trigger = self.plans[sample["sizing_plan"]].get("reference_path")
            if sample["kind"] == "random-trigger" and trigger is not None:
                try:
                    self.compare_kept_share(8, "fraction_not_kept", where, fraction, known(trigger))
                except UnknownInput:
                    self.unknown(8, where, f"kept share of '{trigger}'")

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
        if "unknown" in classes:
            self.unknown(10, "rate_estimate.source_class", "source class")
        origins = {self.samples[s]["origin"] for s in self.rates.get("samples", [])}
        if "simulation" in origins and not {"simulation", "unknown"} & classes:
            self.add(10, "source_class_mismatch", "rate_estimate", "a simulated sample gives rates of the 'simulation' source class")

    # -- TD11
    def live_time_objective(self) -> None:
        objective = self.ext.get("objective")
        if objective is None:
            return self.omitted(11, "objective_not_stated", "objective", "a design states its objective")
        rows = {(r["stage"], r["condition_bin"]): r for r in self.rates.get("live_time", [])}
        lowest = 1.0
        for bin_id in self.bins:
            product = 1.0
            for stage in self.stages.values():
                row, dead_time = rows.get((stage["id"], bin_id)), stage.get("dead_time", {"model": "none"})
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
            parts += ["TD6 (the objective was registered before the search)", "TD13 (exposure and blinding)"]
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
    if any(f.code.startswith("schema.") for f in rep.errors):
        return  # the rules read a document of the declared shape
    DesignRules(doc, rep).run()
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
        rules.compare_totals(at, row["table"], entry, column["column"])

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
        named = rules.ext.get("exposure_record")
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
        named = (rules.ext.get("objective") or {}).get("registration")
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
            overlap = [i["variable"] for i in mask.get("intervals", []) for o in sample.get("observables_read", [])
                       if _norm_id(i["variable"]) == _norm_id(o["variable"]) and intervals_overlap(i, o)]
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


def intervals_overlap(blinded: dict, read: dict) -> bool:
    """Whether [low, high] of the two overlap; a limit that is missing or not a number does not restrict."""
    def limit(item: dict, key: str, default: float) -> float:
        value = item.get(key)
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default
    return (exceeds(limit(read, "high", math.inf), limit(blinded, "low", -math.inf))
            and exceeds(limit(blinded, "high", math.inf), limit(read, "low", -math.inf)))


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
