#!/usr/bin/env python3
"""Hardware qualification and screening: functional tests before and after a stress, and the screening yield.

Commands (JSON input; an object may also hold its input under the name of the command):
- compare --input DATA --tolerances FILE: units [{unit, before: [run, run, ...], after: run}] with at least two runs
  before the stress (test and repeat, for the repeatability). A run is {quantity: [value per channel]}, null for a
  channel without a result; all runs of a unit list the same channels in the same order.
  FILE, fixed before the screening: {fixed_on: date, quantities: {name: {absolute?, relative?, low?, high?}}, max_failed_channels?
  (default 0)}. absolute and relative limit the change after - mean(before), relative to |mean(before)|; both hold if
  both are given; low and high limit the value after. A quantity without an entry is rejected.
  A channel fails when it leaves a limit or has no result after the stress; a unit fails above max_failed_channels.
  A channel without a result in a run before the stress is listed and not compared.
  Significance, separately from the limits: DATA may give false_alarm_rate (per unit, default 0.05) and spread (pooled,
  robust or channel, default pooled). Half of the rate goes to the shift common to all channels of a unit (the mean
  change of the channels within their limits; with spread robust the median), half to the single channels after its removal, each with Holm's correction over channels and quantities.
  For R runs before the stress the change has the variance (1 + 1/R) s^2. s of the single channels comes from the runs
  before the stress: pooled over the channels of the unit; robust (median of the channel spreads: a minority of unstable
  channels does not raise it); or per channel. s of the common shift is pooled over the units, because all channels of a unit
  give one value per run: with one unit and two runs it has 1 degree of freedom, and only huge shifts are significant.
  Student-t throughout. Valid for Gaussian repeat differences and comparable channels. A channel that is much less
  stable than the others already before the stress is listed as unstable and judged with its own spread as well.
- yield: tested, passed, confidence_level, batches? [{name, tested, passed}]. Central Clopper-Pearson interval of the
  yield and the one-sided upper limit of the failure probability, both exact and conservative, each at
  confidence_level. They describe this screening, not the failure rate in operation.

Output JSON: status (ok, refused, rejected), status_label, inputs, defaults_used, warnings, result fields.
Exit codes: 0 ok; 1 refused (only with --refuse-on-failure: at least one unit failed; the verdicts are still listed);
2 bad input. Needs NumPy and SciPy.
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
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import stats

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PLUGIN))
from core.stats import multiplicity, tail_estimation  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[General method]"
SPREADS = ("pooled", "robust", "channel")
MEDIAN_EFFICIENCY = 0.37     # of the median of |differences| for a Gaussian spread: sets its degrees of freedom
LIMITS = ("absolute", "relative", "low", "high")


class InputError(ValueError):
    """unusable input: exit 2"""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ------------------------------------------------------------------------------------------------- input helpers
def _num(doc, key, default=None, low=None, high=None, strict=False) -> float:
    x = doc.get(key, default) if isinstance(doc, dict) else None
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise InputError(f"{key}: a finite number is needed, got {x!r}")
    if low is not None and (x < low or (strict and x == low)):
        raise InputError(f"{key}: must be {'>' if strict else '>='} {low}")
    if high is not None and (x > high or (strict and x == high)):
        raise InputError(f"{key}: must be {'<' if strict else '<='} {high}")
    return float(x)


def _int(doc, key, default=None, low=0, high=2 ** 64) -> int:
    x = doc.get(key, default) if isinstance(doc, dict) else None
    if isinstance(x, bool) or not isinstance(x, int) or not low <= x <= high:
        raise InputError(f"{key}: an integer from {low} to {high} is needed")
    return x


def _list(doc, key, low=1) -> list:
    x = doc.get(key)
    if not isinstance(x, list) or len(x) < low:
        raise InputError(f"{key}: a list of at least {low} entries is needed")
    return x


def _all_finite(x) -> bool:
    if isinstance(x, dict):
        return all(map(_all_finite, x.values()))
    if isinstance(x, (list, tuple)):
        return all(map(_all_finite, x))
    return not isinstance(x, float) or math.isfinite(x)


def _run(run, unit, quantities) -> dict:
    """{quantity: values}, NaN for a channel without a result"""
    if not isinstance(run, dict) or set(run) != set(quantities):
        raise InputError(f"unit {unit}: every run needs the same quantities, {', '.join(sorted(quantities))}")
    out = {}
    for name, values in run.items():
        if not isinstance(values, list) or not values:
            raise InputError(f"unit {unit}, {name}: a list with one value per channel is needed")
        if any(v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)) for v in values):
            raise InputError(f"unit {unit}, {name}: finite numbers or null")
        out[name] = np.array([math.nan if v is None else v for v in values], float)
    return out


def read_tolerances(doc) -> tuple[dict, int]:
    table = doc.get("quantities") if isinstance(doc, dict) else None
    if not isinstance(table, dict) or not table:
        raise InputError("tolerances: an object 'quantities' with one entry per quantity is needed")
    out = {}
    for name, entry in table.items():
        if not isinstance(entry, dict) or not entry or set(entry) - set(LIMITS):
            raise InputError(f"tolerances, {name}: give {', '.join(LIMITS)}, at least one of them")
        out[name] = {k: _num(entry, k, low=0 if k in ("absolute", "relative") else None) for k in entry}
        if out[name].get("low", -math.inf) >= out[name].get("high", math.inf):
            raise InputError(f"tolerances, {name}: low must be below high")
    return out, _int(doc, "max_failed_channels", 0, high=10 ** 9)


# ------------------------------------------------------------------------------------------------------ compare
def two_sided(t, df) -> np.ndarray:
    return 2 * stats.t.sf(np.abs(t), df)


def separate(before, after, usable, robust) -> dict:
    """changes of the channels (columns) in units of (1 + 1/R)^0.5, split into a common shift and the rest

    The R runs before the stress give R - 1 independent contrasts with the variance of one run, the change divided by
    (1 + 1/R)^0.5 is independent of them and has the same variance, and all are split in the same way. usable: channels
    that count for the common shift (not those beyond a limit)."""
    runs = len(before)
    inner = before - before[0]  # identical runs give exact zeros
    change = after - before[0] - inner.mean(axis=0)
    contrast = np.array([[1.0] * k + [-k] + [0.0] * (runs - k - 1) for k in range(1, runs)])
    contrast /= np.sqrt((contrast ** 2).sum(axis=1))[:, None]
    lines = np.vstack([contrast @ inner, change / math.sqrt(1 + 1 / runs)])
    use = usable if usable.any() else np.ones(len(change), bool)
    center = np.median(lines[:, use], axis=1) if robust else lines[:, use].mean(axis=1)
    rest = lines - center[:, None]
    m = int(use.sum())
    if not robust and m > 1:  # variance of a channel after the mean of the m usable ones is taken off
        rest = rest / np.sqrt(np.where(use, 1 - 1 / m, 1 + 1 / m))
    return {"change": change, "scale": math.sqrt(1 + 1 / runs), "shift": float(center[-1]), "shift_square": float((center[:-1] ** 2).sum()),
            "rest": rest[-1], "squares": (rest[:-1] ** 2).sum(axis=0), "use": use}


def channel_p_values(part, runs, spread, alpha) -> tuple[np.ndarray, np.ndarray, float]:
    """p-values of the single channels, the unstable ones, and the repeatability s used"""
    squares, df = part["squares"][part["use"]], runs - 1
    m = len(squares)
    own = np.sqrt(part["squares"] / df)
    none = np.zeros(len(own), bool)
    with np.errstate(divide="ignore", invalid="ignore"):
        single = two_sided(part["rest"] / own, df)
        if spread == "channel":
            return single, none, float(np.sqrt(squares.mean() / df))
        if spread == "robust":
            s = float(np.median(np.sqrt(squares / df))) / math.sqrt(stats.chi2.median(df) / df)
            degrees = max(1.0, MEDIAN_EFFICIENCY * (m - 1) * df)
        else:
            s, degrees = math.sqrt(squares.mean() / df), (m - 1) * df
        if not s > 0 or m < 2:
            return np.ones(len(own)), none, 0.0
        p = two_sided(part["rest"] / s, degrees)
        unstable = np.array(multiplicity.reject(stats.f.sf((own / s) ** 2, df, degrees).tolist(), "holm", alpha))
    return np.where(unstable, np.fmax(p, single), p), unstable, s


def _named(flags) -> list[int]:
    return np.nonzero(flags)[0].tolist()


def compare(doc, tolerances):
    limits, allowed = read_tolerances(tolerances)
    alpha = _num(doc, "false_alarm_rate", 0.05, 0, 1, True)
    spread = doc.get("spread", "pooled")
    if spread not in SPREADS:
        raise InputError(f"spread: one of {', '.join(SPREADS)}")
    warnings, rows, parts, seen = [], [], [], set()
    if not (isinstance(tolerances.get("fixed_on"), str) and tolerances["fixed_on"].strip()):
        warnings.append("tolerances: no fixed_on date, so nothing shows that they were fixed before the screening")
    for entry in _list(doc, "units"):
        name = entry.get("unit") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name or name in seen:
            raise InputError("units: each needs its own name in 'unit'")
        seen.add(name)
        first = _list(entry, "before", 2)[0]
        quantities = set(first) if isinstance(first, dict) else set()
        if quantities != set(limits):
            raise InputError(f"unit {name}: quantities {sorted(quantities)} measured, {sorted(limits)} in the tolerance file")
        runs = [_run(r, name, limits) for r in entry["before"]]
        after = _run(entry.get("after"), name, limits)
        size = len(after[next(iter(limits))])
        if any(len(v) != size for run in (*runs, after) for v in run.values()):
            raise InputError(f"unit {name}: every quantity and run needs the same number of channels")
        failed, reasons, unit_parts, no_reference = np.zeros(size, bool), [], {}, np.zeros(size, bool)
        for quantity, limit in limits.items():
            before, now = np.array([r[quantity] for r in runs]), after[quantity]
            known, present = np.isfinite(before).all(axis=0), np.isfinite(now)
            no_reference |= ~known
            mean = np.where(known, np.where(known, before, 0.0).mean(axis=0), math.nan)
            change = now - mean
            with np.errstate(invalid="ignore"):
                checks = {"missing after the stress": known & ~present}
                checks["low"] = now < limit.get("low", -math.inf)
                checks["high"] = now > limit.get("high", math.inf)
                checks["absolute"] = np.abs(change) > limit.get("absolute", math.inf)
                if "relative" in limit:
                    checks["relative"] = np.abs(change) > limit["relative"] * np.abs(mean)
            beyond = np.logical_or.reduce(list(checks.values()))
            for reason, flags in checks.items():
                if flags.any():
                    reasons.append({"quantity": quantity, "limit": reason, "channels": _named(flags)})
                    failed |= flags
            both = known & present
            if both.any():
                unit_parts[quantity] = {"channels": np.nonzero(both)[0], **separate(before[:, both], now[both], ~beyond[both], spread == "robust")}
        parts.append((len(runs), unit_parts))
        rows.append({"unit": name, "verdict": "fail" if failed.sum() > allowed else "pass", "channels": size,
                     "failed_channels": _named(failed), "reasons": reasons, "without_reference": _named(no_reference)})
    common = {}  # repeatability of the common shift, pooled over the units
    for quantity in limits:
        used = [(runs - 1, p[quantity]["shift_square"]) for runs, p in parts if quantity in p]
        df = sum(d for d, _ in used)
        common[quantity] = (math.sqrt(sum(q for _, q in used) / df) if df else 0.0, df)
    without = set()
    for row, (runs, unit_parts) in zip(rows, parts):
        shifts, singles, row["common_shifts"], row["changed_channels"], row["unstable_channels"], row["repeatability"] = {}, [], [], [], [], {}
        for quantity, part in unit_parts.items():
            s, df = common[quantity]
            if s > 0:
                shifts[quantity] = float(two_sided(part["shift"] / s, df))
            else:
                without.add(quantity)
            if len(part["channels"]) < 2:
                continue  # one channel: its change is the common shift
            p, unstable, spread_used = channel_p_values(part, runs, spread, alpha / len(limits))
            row["repeatability"][quantity] = spread_used
            row["unstable_channels"] += [{"quantity": quantity, "channel": int(part["channels"][i])} for i in np.nonzero(unstable)[0]]
            if spread_used > 0:
                singles += [(quantity, i, float(v) if math.isfinite(v) else 1.0) for i, v in enumerate(p)]
            else:
                without.add(quantity)
        for quantity, adjusted in zip(shifts, multiplicity.adjust(list(shifts.values()), "holm") if shifts else []):
            if adjusted <= alpha / 2:
                row["common_shifts"].append({"quantity": quantity, "shift": unit_parts[quantity]["shift"] * unit_parts[quantity]["scale"], "adjusted_p": adjusted,
                                             "degrees_of_freedom": common[quantity][1]})
        for (quantity, i, _), adjusted in zip(singles, multiplicity.adjust([v for _, _, v in singles], "holm") if singles else []):
            if adjusted <= alpha / 2:
                part = unit_parts[quantity]
                row["changed_channels"].append({"quantity": quantity, "channel": int(part["channels"][i]), "change": float(part["change"][i]),
                                                "after_common_shift": float(part["change"][i] - part["shift"] * part["scale"]), "adjusted_p": adjusted})
        row["significant_change"] = bool(row["common_shifts"] or row["changed_channels"])
    if without:
        warnings.append(f"{', '.join(sorted(without))}: no spread between the runs before the stress (rounded values?), so common shifts or "
                        "single changes cannot be tested for significance: record more digits or repeat more often")
    few = sorted(q for q, (s, df) in common.items() if s > 0 and df < 5)
    if few:
        warnings.append(f"{', '.join(few)}: the repeatability of common shifts has fewer than 5 degrees of freedom: only large common "
                        "shifts are significant; compare more units together or repeat the test before the stress more often")
    changed = [r["unit"] for r in rows if r["verdict"] == "pass" and r["significant_change"]]
    if changed:
        warnings.append(f"{len(changed)} unit(s) within all limits changed significantly: a finding, not a pass without remarks")
    if any(r["unstable_channels"] for r in rows) and spread == "pooled":
        warnings.append("unstable channels before the stress raise the pooled spread and hide changes of the others: use spread robust")
    failed_units = [r["unit"] for r in rows if r["verdict"] == "fail"]
    return {"units": rows, "tested": len(rows), "passed": len(rows) - len(failed_units), "failed_units": failed_units,
            "false_alarm_rate": alpha, "spread": spread, "multiplicity": "Holm (core/stats/multiplicity.py), family-wise per unit",
            "tolerances_fixed_on": tolerances.get("fixed_on"), "max_failed_channels": allowed}, warnings


# -------------------------------------------------------------------------------------------------------- yield
def _yield(tested, passed, cl) -> dict:
    lo, hi = tail_estimation.clopper_pearson(passed, tested, cl)
    return {"tested": tested, "passed": passed, "yield": passed / tested,
            "yield_interval": {"interval": [lo, hi], "level": cl, "method": "Clopper-Pearson (exact, conservative)", "sidedness": "central"},
            "failure_probability_limit": {"value": tail_estimation.one_sided_upper(tested - passed, tested, cl), "level": cl,
                                          "method": "exact binomial", "sidedness": "one-sided upper"}}


def screening_yield(doc):
    cl = _num(doc, "confidence_level", None, 0, 1, True)
    tested = _int(doc, "tested", low=1, high=10 ** 9)
    passed = _int(doc, "passed", low=0, high=tested)
    out = {**_yield(tested, passed, cl), "scope": "this screening; it does not bound the failure rate in operation"}
    warnings = []
    if "batches" in doc:
        rows = []
        for entry in _list(doc, "batches"):
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                raise InputError("batches: each needs a name")
            n = _int(entry, "tested", low=1, high=10 ** 9)
            rows.append({"name": entry["name"], **_yield(n, _int(entry, "passed", low=0, high=n), cl)})
        if len({r["name"] for r in rows}) != len(rows) or sum(r["tested"] for r in rows) != tested or sum(r["passed"] for r in rows) != passed:
            raise InputError("batches: each name once, and tested and passed must add up to the totals")
        out["batches"] = rows
        if len(rows) > 1 and 0 < passed < tested:
            table = np.array([[r["passed"], r["tested"] - r["passed"]] for r in rows])
            p = float(stats.chi2_contingency(table, correction=False)[1])
            out["batch_homogeneity_p"] = p
            if p < 0.01:
                warnings.append("the batches differ (chi-square p < 0.01, approximate for small counts): the total interval is too narrow for "
                                "a future batch; quote the yield per batch")
    else:
        warnings.append("one binomial for all units: valid only if they are independent; with several batches give 'batches'")
    return out, warnings


DEFAULTS = {"compare": {"false_alarm_rate": 0.05, "spread": "pooled"}, "yield": {}}


def _read(path) -> tuple[object, str]:
    try:
        raw = path.read_bytes()
        return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, RecursionError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from None


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=list(DEFAULTS))
    ap.add_argument("--input", type=Path, required=True, help="JSON file")
    ap.add_argument("--tolerances", type=Path, help="JSON file fixed before the screening (compare)")
    ap.add_argument("--refuse-on-failure", action="store_true", help="exit 1 when a unit failed (compare)")
    add_status_argument(ap)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    head = {"status": "ok", "status_label": args.status, "label": LABEL, "command": args.command, "inputs": {"input": str(args.input)}}
    try:
        doc = _read(args.input)[0]
        if isinstance(doc, dict) and isinstance(doc.get(args.command), dict):
            doc = doc[args.command]
        if not isinstance(doc, dict):
            raise InputError("a JSON object is needed")
        defaults = {k: v for k, v in DEFAULTS[args.command].items() if k not in doc}
        if "--status" not in given:
            defaults["status"] = args.status
        if args.command == "compare":
            if args.tolerances is None:
                raise InputError("compare needs --tolerances FILE, fixed before the screening")
            tolerances, digest = _read(args.tolerances)
            if not isinstance(tolerances, dict):
                raise InputError("tolerances: a JSON object is needed")
            head["inputs"].update(tolerances=str(args.tolerances), tolerances_sha256=digest)
            if "max_failed_channels" not in tolerances:
                defaults["max_failed_channels"] = 0
            with np.errstate(over="ignore"):
                result, warnings = compare(doc, tolerances)
        else:
            if args.tolerances is not None or args.refuse_on_failure:
                raise InputError("--tolerances and --refuse-on-failure belong to compare")
            result, warnings = screening_yield(doc)
        if not _all_finite(result):
            raise InputError("a result is not finite: the input values are outside the usable numerical range")
    except InputError as exc:
        head.update(status="rejected", error=str(exc))
    except (OverflowError, ZeroDivisionError) as exc:
        head.update(status="rejected", error=f"the input values are outside the usable numerical range ({exc})")
    else:
        head.update(defaults_used=defaults, warnings=warnings, **result)
        if args.refuse_on_failure and result["failed_units"]:
            head.update(status="refused", error=f"{len(result['failed_units'])} unit(s) failed")
    print(json.dumps(head, indent=1, allow_nan=False))
    return exit_code(head["status"])


if __name__ == "__main__":
    sys.exit(main())
