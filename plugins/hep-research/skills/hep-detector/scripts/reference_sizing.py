#!/usr/bin/env python3
"""Size of a trigger-efficiency reference sample: largest integer prescale, or smallest unreduced fraction, for a target width per bin.

Input (JSON, --input; file names are relative to its folder):
  {"width": "standard-deviation" | "clopper-pearson-half-width", "confidence_level": only for the second,
   "weight_inflation": N/N_eff of the probe weights, 1 for unweighted probes, or {"file", "tree"?, "column"}: weights to compute it from,
   "background": {"estimate": none | known | fitted} or {"estimate": "sideband", "sideband_width_ratio": sideband over signal width},
   "columns": [{"column": id, "live_time_s"?: needed with rates, and one of
                "prescale": integer >= 1 or "search", "unreduced_fraction": number in (0, 1] or "search"}],
   "bins": [{"bin", "efficiency": expected, "target_sigma": target of the chosen width, "fitted_background_variance"?: V_fit,
             "columns": [{"column", "signal_probes" or "signal_rate_hz", and with a background "background_pass" and "background_fail",
                          or "background_pass_rate_hz" and "background_fail_rate_hz"}]}],
   or "bins": {"file": .csv .npz .json .root, "tree"?}, one row per bin and one column per key, for a single prescale column}
Counts are expected ones before the prescale; a rate is multiplied by live_time_s. At most one column is searched; the others keep
their prescale. What is missing is an error: no number has a default.

Method, with S, B_pass and B_fail the kept probes, summed over the columns after division by their prescale:
  V = N/N_eff * {eff (1 - eff)/S + f [(1 - eff)^2 B_pass + eff^2 B_fail]/S^2} + V_fit d
- f = 1 for a known or fitted background, 1 + 1/r for a sideband of width ratio r. The inflation is not (S + B)/S.
- Convention of the fitted background: V_fit is the variance that the background fit adds to the efficiency for the sample WITHOUT
  prescale. The tool scales it with the prescale d (or 1/fraction). Do not give the value of the already prescaled sample. Only with
  one column. In trigger_design_sizing, fitted_background_variance is V_fit d, the value of the kept sample, as the contract defines it.
- largest prescale: the largest integer d >= 1 with width(d) <= target (1 + 1e-12) in every bin. If d = 1 misses a target, no prescale
  is allowed: prescale null and ok false. smallest unreduced fraction (one column): sigma(1)^2/target^2, the largest over the bins.
- V is a first-order formula: a warning says when fewer than about 10 effective passing or failing signal probes are expected to be kept,
  or when the subtracted background makes the number of signal probes uncertain by more than 10 % [Proposal]: for a relative uncertainty u
  up to 0.1 the realized standard deviation is larger by about 1.5 u^2 to 4 u^2 (1 to 5 % at u = 0.1). Above 0.1, where the warning is given, the
  excess grows faster. In toys at u = 0.2 it is mostly 7 to 30 %, without a stable upper value: rare samples with almost no signal left
  dominate the standard deviation, while the central 68 % interval is wider by about 5 % at most. Do not correct a width with this estimate.
- width clopper-pearson-half-width: half the central Clopper-Pearson interval at the expected count, for n = eff (1 - eff)/V effective
  probes, continued to n that is not an integer. It is an approximation with background or weights. No acceptance test is registered for a
  prescale searched with this width (its definition for a non-integer number of kept probes is a choice of this tool); the registered tests
  cover the standard deviation, and this half-width only as a prediction of the mean half-width without background.

Output: one JSON report with ok, status, the prescale or fraction, the widths per bin (at the chosen value and at d + 1), required_reference_events
(signal probes that must be kept), and trigger_design_sizing, the sizing block of an efficiency plan in contracts/schemas/ext_trigger_design.json
(add "samples" there). With the Clopper-Pearson width that block is given only at a 68.27 % level, since its target is a standard deviation.
Exit codes: 0 ok; 1 a target is not met, or the search has no result; 2 bad input; 3 uproot is missing. Needs NumPy and SciPy.
Usage: reference_sizing.py --input SIZING.json [--status LABEL]
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
for folder in (str(SCRIPTS.parents[2]), str(SCRIPTS)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
from core.status import add_status_argument, exit_code  # noqa: E402
from trigger_rate import (InputError, JsonArgumentParser, Refusal, choice, column_values, distinct, fields, identifier, items,  # noqa: E402
                          number, read_table, report_head, run_tool, whole)

WIDTHS = ("standard-deviation", "clopper-pearson-half-width")
ESTIMATES = ("none", "known", "sideband", "fitted")
COUNTS = {"signal": "signal", "passing": "background_pass", "failing": "background_fail"}  # S, B_pass, B_fail
FEW_PROBES = 10.0             # expected kept passing or failing probes below which the first-order variance is flagged
LARGE_BACKGROUND = 0.1        # [Proposal] relative uncertainty of the subtracted signal probes above which the first-order variance is flagged
EDGE_MARGIN = 1e-12           # relative, on the width: rounding only, as in the rule TD2 of the trigger-design contract
LARGEST_PRESCALE = 10 ** 15
ONE_SIGMA = 0.682689492137086
CONVENTION = ("V_fit is the added variance without prescale and is scaled with the prescale; trigger_design_sizing holds the scaled value "
              "(the kept sample)")
UNREGISTERED = ("no acceptance test is registered for a target on the Clopper-Pearson half-width: its definition for a number of kept "
                "probes that is not an integer is a choice of this tool")


# ------------------------------------------------------------------------------------------------- formula
def variance(row, shares, plan) -> float:
    """Variance of the efficiency of one bin when each column keeps the given share of its probes."""
    signal, passing, failing = (math.fsum(count * share for count, share in zip(row[key], shares, strict=True)) for key in COUNTS)
    if signal <= 0:
        return math.inf
    eff = row["efficiency"]
    background = plan["background_factor"] * ((1.0 - eff) ** 2 * passing + eff ** 2 * failing)
    value = plan["weight_inflation"] * (eff * (1.0 - eff) / signal + background / signal ** 2)
    return value + row["fitted_variance"] / shares[0] if row["fitted_variance"] else value


def background_uncertainty(row, shares, plan, kept) -> float:
    """Relative uncertainty that the subtracted background gives to the number of kept signal probes, the denominator of the efficiency.

    Of a fitted background only the effect on the efficiency is known; it stands for at least fitted_variance / max(eff, 1 - eff)^2.
    """
    background = math.fsum((p + f) * share for p, f, share in zip(row["passing"], row["failing"], shares, strict=True))
    counted = plan["weight_inflation"] * plan["background_factor"] * background / kept ** 2
    return math.sqrt(counted + row["fitted_variance"] / shares[0] / max(row["efficiency"], 1.0 - row["efficiency"]) ** 2)


def half_width(eff, probes, level) -> float:
    """Half of the central Clopper-Pearson interval at the expected count eff * probes; both may be non-integer."""
    from scipy import special
    passed, tail = eff * probes, 0.5 * (1.0 - level)
    low = special.betaincinv(passed, probes - passed + 1.0, tail)
    high = special.betaincinv(passed + 1.0, probes - passed, 1.0 - tail)
    return float(0.5 * (high - low))


def widths(row, shares, plan) -> tuple:
    """(standard deviation, value of the chosen width definition) of one bin."""
    value = variance(row, shares, plan)
    sigma = math.sqrt(value)
    if plan["width"] == "standard-deviation":
        return sigma, sigma
    if not math.isfinite(value):
        return sigma, math.inf
    eff = row["efficiency"]
    return sigma, half_width(eff, eff * (1.0 - eff) / value, plan["confidence_level"])


def meets(row, shares, plan) -> bool:
    return widths(row, shares, plan)[1] <= row["target"] * (1.0 + EDGE_MARGIN)


# -------------------------------------------------------------------------------------------------- search
def with_share(plan, share) -> list:
    return [share if s is None else s for s in plan["shares"]]


def without_searched(plan) -> list:
    return [0.0 if s is None else s for s in plan["shares"]]


def always_met(plan) -> bool:
    """Whether every bin meets its target without the searched column, so that no prescale is too large."""
    return len(plan["shares"]) > 1 and all(meets(row, without_searched(plan), plan) for row in plan["rows"])


def largest_prescale(plan) -> int | None:
    """Largest integer d that meets the target in every bin; None if d = 1 does not.

    A bin that misses its target without the searched column has one edge in d (the condition is a convex quadratic in 1/d that
    fails at 0). A bin that meets it without that column can fail between two values of d, when the column is mostly background.
    """
    def allowed(row, d) -> bool:
        return meets(row, with_share(plan, 1.0 / d), plan)

    def edge(row, low, high) -> int:  # low is allowed, high is not
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (middle, high) if allowed(row, middle) else (low, middle)
        return low
    if not all(allowed(row, 1) for row in plan["rows"]):
        return None
    largest = LARGEST_PRESCALE
    for row in plan["rows"]:
        if len(plan["shares"]) > 1 and meets(row, without_searched(plan), plan):
            continue
        high = 2
        while high < LARGEST_PRESCALE and allowed(row, high):
            high *= 2
        if high >= LARGEST_PRESCALE:
            raise Refusal(f"bin {row['bin']}: the target is met at any prescale up to {LARGEST_PRESCALE}; check the target and the expected probes")
        largest = min(largest, edge(row, high // 2, high))
    while failing := [row for row in plan["rows"] if not allowed(row, largest)]:
        largest = edge(failing[0], 1, largest)
    return largest


def smallest_fraction(plan) -> float:
    """Smallest share of a single column that meets the target in every bin; above 1 when all probes are too few."""
    if plan["width"] == "standard-deviation":
        return max(variance(row, [1.0], plan) / row["target"] ** 2 for row in plan["rows"])
    from scipy import optimize
    beyond = [row["bin"] for row in plan["rows"] if row["target"] >= 0.5]
    if beyond:
        raise Refusal(f"bin {', '.join(beyond)}: a Clopper-Pearson half-width is never above 0.5, so any number of probes meets the target; check it")
    shares = []
    for row in plan["rows"]:
        def excess(log_share, row=row) -> float:
            return math.log(widths(row, [math.exp(log_share)], plan)[1] / row["target"])
        low, high = -1.0, 1.0
        while excess(low) < 0:
            low *= 2
            if low < -200:
                raise Refusal(f"bin {row['bin']}: the target is met with any number of probes; check it")
        while excess(high) > 0:
            high *= 2
        shares.append(math.exp(optimize.brentq(excess, low, high, xtol=1e-14, rtol=1e-14)))
    return max(shares)


# --------------------------------------------------------------------------------------------------- input
def read_inflation(value, base) -> float:
    if not isinstance(value, dict):
        return number(value, "weight_inflation", low=1)
    fields(value, "weight_inflation", ("file", "column"), ("tree",))
    if not isinstance(value["file"], str) or not isinstance(value["column"], str):
        raise InputError("weight_inflation: file and column are names")
    weights = column_values(read_table(Path(base) / value["file"], {value["column"]}, value.get("tree")), value["column"], "weight_inflation")
    if not weights.size or np.any(weights <= 0):
        raise InputError("weight_inflation: positive weights are needed, at least one")
    return max(1.0, float(weights.size * np.sum(weights ** 2) / np.sum(weights) ** 2))


def read_background(doc) -> tuple:
    estimate = choice(doc.get("estimate") if isinstance(doc, dict) else None, "background.estimate", ESTIMATES)
    fields(doc, "background", ("estimate", "sideband_width_ratio") if estimate == "sideband" else ("estimate",))
    if estimate != "sideband":
        return estimate, None, 1.0
    ratio = number(doc["sideband_width_ratio"], "background.sideband_width_ratio", above=0)
    return estimate, ratio, 1.0 + 1.0 / ratio


def read_share(column, where) -> float | None:
    """Kept share of a column; None when it is searched."""
    if ("prescale" in column) == ("unreduced_fraction" in column):
        raise InputError(f"{where}: give either prescale or unreduced_fraction (a number or \"search\")")
    if "search" in (column.get("prescale"), column.get("unreduced_fraction")):
        return None
    if "prescale" in column:
        return 1.0 / whole(column["prescale"], f"{where}.prescale", low=1)
    return number(column["unreduced_fraction"], f"{where}.unreduced_fraction", above=0, high=1)


def table_bins(spec, base, column) -> list:
    """Bins of a table file in the form of the JSON input, for its single column."""
    fields(spec, "bins", ("file",), ("tree",))
    if not isinstance(spec["file"], str):
        raise InputError("bins.file: a file name is needed")
    numeric = {"efficiency", "target_sigma", "fitted_background_variance"}
    counts = {f"{name}{suffix}" for name in ("signal", "background_pass", "background_fail") for suffix in ("_rate_hz", "")} - {"signal"} | {"signal_probes"}
    table = read_table(Path(base) / spec["file"], numeric | counts | {"bin"}, spec.get("tree"))
    unknown = sorted(set(table) - numeric - counts - {"bin"})
    if unknown or "bin" not in table:
        raise InputError(f"bins: {f'unknown columns {unknown}' if unknown else 'the column bin is missing'}")
    labels = [str(v) for v in np.asarray(table["bin"]).ravel().tolist()]
    values = {k: column_values(table, k, "bins").tolist() for k in table if k != "bin"}
    if any(len(v) != len(labels) for v in values.values()):
        raise InputError("bins: the columns have different lengths")
    return [{"bin": label, **{k: v[i] for k, v in values.items() if k in numeric},
             "columns": [{"column": column, **{k: v[i] for k, v in values.items() if k in counts}}]} for i, label in enumerate(labels)]


def expected_count(part, key, live_time, where) -> float:
    """A count, or a rate times the live time of its column."""
    count, rate = "signal_probes" if key == "signal" else key, f"{key}_rate_hz"
    if (count in part) == (rate in part):
        raise InputError(f"{where}: give either {count} or {rate}")
    if count in part:
        return number(part[count], f"{where}.{count}", low=0)
    if live_time is None:
        raise InputError(f"{where}: {rate} needs live_time_s of its column")
    return number(part[rate], f"{where}.{rate}", low=0) * live_time


def read_bin(row, place, columns, estimate) -> dict:
    where = f"bins[{place}]"
    fields(row, where, ("bin", "efficiency", "target_sigma", "columns") + ("fitted_background_variance",) * (estimate == "fitted"))
    if not isinstance(row["bin"], str) or not row["bin"]:
        raise InputError(f"{where}.bin: a label is needed")
    where = f"bin {row['bin']}"
    eff = number(row["efficiency"], f"{where}: efficiency", above=0)
    if eff >= 1:
        raise InputError(f"{where}: efficiency must be below 1 (the expected value, not the wished one)")
    out = {"bin": row["bin"], "efficiency": eff, "target": number(row["target_sigma"], f"{where}: target_sigma", above=0),
           "fitted_variance": number(row["fitted_background_variance"], f"{where}: fitted_background_variance", low=0) if estimate == "fitted" else 0.0,
           **{key: [] for key in COUNTS}}
    parts = items(row["columns"], f"{where}: columns")
    allowed = [f"{COUNTS[k]}{suffix}" for k in COUNTS for suffix in ("_rate_hz", "_probes" if k == "signal" else "")
               if k == "signal" or estimate != "none"]
    given = {}
    for part in parts:
        fields(part, f"{where}: columns", ("column",), allowed)
        given.setdefault(str(part["column"]), []).append(part)
    names = [c["column"] for c in columns]
    if sorted(given) != sorted(names) or len(parts) != len(names):
        raise InputError(f"{where}: columns must name each of {', '.join(names)} once")
    for column in columns:
        part = given[column["column"]][0]
        for key, name in COUNTS.items():
            absent = key != "signal" and estimate == "none"
            out[key].append(0.0 if absent else expected_count(part, name, column["live_time_s"], f"{where}, column {column['column']}"))
    return out


def read_plan(doc, base) -> dict:
    fields(doc, "input", ("width", "weight_inflation", "background", "columns", "bins"), ("confidence_level", "note"))
    width = choice(doc["width"], "width", WIDTHS)
    if (width == "clopper-pearson-half-width") != ("confidence_level" in doc):
        raise InputError("confidence_level is needed for the Clopper-Pearson half-width, and only for it")
    level = number(doc["confidence_level"], "confidence_level", above=0) if "confidence_level" in doc else None
    if level is not None and level >= 1:
        raise InputError("confidence_level must be below 1")
    estimate, ratio, factor = read_background(doc["background"])
    columns, shares = [], []
    for i, column in enumerate(items(doc["columns"], "columns")):
        where = f"columns[{i}]"
        fields(column, where, ("column",), ("live_time_s", "prescale", "unreduced_fraction"))
        shares.append(read_share(column, where))
        columns.append({"column": identifier(column["column"], f"{where}.column"), "kind": "prescale" if "prescale" in column else "unreduced_fraction",
                        "live_time_s": number(column["live_time_s"], f"{where}.live_time_s", above=0) if "live_time_s" in column else None,
                        "stated": column.get("prescale", column.get("unreduced_fraction"))})
    distinct([c["column"] for c in columns], "columns")
    if shares.count(None) > 1:
        raise InputError("columns: only one column can be searched")
    if len(columns) > 1 and estimate == "fitted":
        raise InputError("a fitted background is supported for one column only: how its variance adds over columns depends on the fit")
    searched = next((c for c, s in zip(columns, shares, strict=True) if s is None), None)
    if len(columns) > 1 and searched and searched["kind"] == "unreduced_fraction":
        raise InputError("the smallest unreduced fraction is searched for one column only")
    bins = doc["bins"]
    if isinstance(bins, dict):
        if len(columns) > 1:
            raise InputError("bins from a file are for a single prescale column")
        bins = table_bins(bins, base, columns[0]["column"])
    rows = [read_bin(row, i, columns, estimate) for i, row in enumerate(items(bins, "bins"))]
    distinct([r["bin"] for r in rows], "bins")
    return {"width": width, "confidence_level": level, "weight_inflation": read_inflation(doc["weight_inflation"], base), "estimate": estimate,
            "sideband_width_ratio": ratio, "background_factor": factor, "columns": columns, "shares": shares, "searched": searched, "rows": rows}


# -------------------------------------------------------------------------------------------------- report
def sizing_block(plan, shares, values, required) -> dict:
    """The sizing of an efficiency plan, in the form of the trigger-design contract."""
    kept = [{c["kind"]: v} for c, v in zip(plan["columns"], values, strict=True)]
    several = len(kept) > 1
    block = {"background_estimate": plan["estimate"], "weight_inflation": plan["weight_inflation"], "bins": []}
    if not several:
        block.update(kept[0])
    if plan["sideband_width_ratio"] is not None:
        block["sideband_width_ratio"] = plan["sideband_width_ratio"]
    for row, events in zip(plan["rows"], required, strict=True):
        entry = {"bin": row["bin"], "target_sigma": row["target"], "efficiency": row["efficiency"]}
        parts = []
        for i in range(len(kept)):
            part = {"signal_probes": row["signal"][i]}
            if plan["estimate"] != "none":
                part.update(background_pass=row["passing"][i], background_fail=row["failing"][i])
            parts.append(part)
        if several:
            entry["columns"] = [{"column": c["column"], **k, **p} for c, k, p in zip(plan["columns"], kept, parts, strict=True)]
        else:
            entry.update(parts[0])
        if plan["estimate"] == "fitted":
            entry["fitted_background_variance"] = row["fitted_variance"] / shares[0]
        if events is not None:
            entry["required_reference_events"] = events
        block["bins"].append(entry)
    if plan["width"] != "standard-deviation":
        block["notes"] = f"target_sigma is a target on the Clopper-Pearson half-width at a level of {plan['confidence_level']:.6g}"
    return block


def reference_sizing(doc, base=".") -> dict:
    """The report of a sizing; base is the folder that file names are relative to."""
    plan = read_plan(doc, base)
    searched, single, warnings = plan["searched"], len(plan["columns"]) == 1, []
    if plan["width"] != "standard-deviation":
        warnings.append(UNREGISTERED)
    fraction = smallest_fraction(plan) if single and all(r["signal"][0] > 0 for r in plan["rows"]) else None
    found, reason = None, None
    if searched is None:
        shares = plan["shares"]
    elif always_met(plan):
        reason = "the other columns meet every target alone, so the searched one has no largest prescale; it may be switched off"
        shares = None
    elif searched["kind"] == "prescale":
        found = largest_prescale(plan)
        reason = None if found else "a target is missed even without prescale: no prescale is allowed"
        shares = with_share(plan, 1.0 / found) if found else None
    else:
        found = fraction if fraction is not None and fraction <= 1.0 + 2 * EDGE_MARGIN else None
        found = None if found is None else min(found, 1.0)
        reason = None if found else "a target is missed even with every event kept: no reduction is allowed"
        shares = [found] if found else None
    shown = shares or with_share(plan, 1.0)
    bins, required = [], []
    for row in plan["rows"]:
        sigma, width = widths(row, shown, plan)
        kept = math.fsum(n * s for n, s in zip(row["signal"], shown, strict=True))
        events = None
        if single and row["signal"][0] > 0:
            events = smallest_fraction({**plan, "rows": [row]}) * row["signal"][0]
            events = min(events, kept) if meets(row, shown, plan) else events  # equal up to rounding at the edge
        required.append(events)
        scarce = kept / plan["weight_inflation"] * min(row["efficiency"], 1.0 - row["efficiency"])
        if plan["width"] == "standard-deviation" and scarce < FEW_PROBES:
            warnings.append(f"bin {row['bin']}: only {scarce:.3g} effective {'failing' if row['efficiency'] >= 0.5 else 'passing'} signal probes are expected; the "
                            f"formula is a first-order one and needs about {FEW_PROBES:g}, so the predicted width is not reliable")
        if kept > 0 and (relative := background_uncertainty(row, shown, plan, kept)) > LARGE_BACKGROUND:
            warnings.append(f"bin {row['bin']}: the subtracted background makes the number of signal probes uncertain by {100 * relative:.3g} %; the first-order formula "
                            f"needs less than about {100 * LARGE_BACKGROUND:g} %, so the realized width is larger than the predicted one")
        entry = {"bin": row["bin"], "efficiency": row["efficiency"], "target": row["target"], "predicted_sigma": sigma, "predicted_width": width,
                 "width_over_target": width / row["target"], "meets_target": meets(row, shown, plan), "kept_signal_probes": kept,
                 "required_reference_events": events}
        if found and searched["kind"] == "prescale":
            entry["width_over_target_at_next_prescale"] = widths(row, with_share(plan, 1.0 / (found + 1)), plan)[1] / row["target"]
        if not math.isfinite(sigma):
            entry.update(predicted_sigma=None, predicted_width=None, width_over_target=None)
        bins.append(entry)
    met = shares is not None and all(b["meets_target"] for b in bins)
    block = None
    if met and (plan["width"] == "standard-deviation" or abs(plan["confidence_level"] - ONE_SIGMA) < 1e-3):
        values = [found if s is None else c["stated"] for c, s in zip(plan["columns"], plan["shares"], strict=True)]
        block = sizing_block(plan, shares, values, required)
    elif met:
        warnings.append("no trigger_design_sizing: the target_sigma of the contract is a standard deviation, and this level is not 68.27 %")
    result = {"status": "ok" if met else "failed", "width": plan["width"], "confidence_level": plan["confidence_level"],
              "weight_inflation": plan["weight_inflation"], "background_estimate": plan["estimate"], "background_factor": plan["background_factor"],
              "fitted_background_convention": CONVENTION, "warnings": warnings,
              "searched_column": searched["column"] if searched else None,
              "largest_prescale": found if searched and searched["kind"] == "prescale" else None,
              "smallest_unreduced_fraction": fraction, "widths_are_for": "the chosen prescales" if shares else "the searched column without prescale",
              "bins": bins, "trigger_design_sizing": block}
    if not met:
        result["reason"] = reason or "a target is missed at the stated prescales"
    return result


def main(argv=None) -> int:
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, required=True, help="JSON file described above")
    add_status_argument(parser)
    args = parser.parse_args(argv)
    report = run_tool(reference_sizing, args.input, {**report_head(args.input), "status_label": args.status})
    print(json.dumps(report, indent=1))
    return exit_code(report["status"])


if __name__ == "__main__":
    sys.exit(main())
