#!/usr/bin/env python3
"""Hardware qualification and screening: functional tests before and after a stress, and the screening yield.

Commands (JSON input; an object may also hold its input under the name of the command):
- compare --input DATA --tolerances FILE: units [{unit, before: [run, run, ...], after: run}] with at least two runs
  before the stress (test and repeat, for the repeatability). A run is {quantity: [value per channel]}, null for a
  channel without a result; all runs of a unit list the same channels in the same order.
  FILE, fixed before the screening: {fixed_on: date, quantities: {name: {absolute?, relative?, low?, high?}}, max_failed_channels?
  (default 0)}. absolute and relative limit the change after - mean(before), relative to |mean(before)|; both hold if
  both are given; low and high limit the value after. A quantity without an entry is rejected.
  The reference of a channel is the mean of its results before the stress. A channel fails when it leaves a limit, when it
  has a result before the stress and none after, or when it has no result in any run. A unit fails above
  max_failed_channels, and is incomplete, not passed, when a channel has a result after the stress and none before.
  Significance, separately from the limits: DATA may give false_alarm_rate (per unit, default 0.05) and spread (channel,
  pooled or robust, default channel). Half of the rate goes to the shift common to all channels of a unit (their mean
  change; the median with spread robust), half to the single channels after its removal (with
  spread channel: of the median of the other channels), each with Holm's correction over
  channels and quantities. For R runs before the stress the change has the variance (1 + 1/R) s^2; Student-t throughout.
  spread channel: s of each channel from its own runs, R - 1 degrees of freedom. It holds for channels of any stability and
  needs many runs: smallest_significant_change gives the change, in units of s, that a single channel must exceed.
  spread pooled or robust: one s for all channels of the unit, from their runs (robust: from the median channel spread, so
  that a minority of unstable channels does not hide changes of the others). A declaration that all channels are equally
  stable: if they are not, unstable channels are named without any change. The runs are tested for it (excess of large
  differences, over all units, from 20 differences on); if it fails, rate_holds is false and the named channels are only
  candidates. The test misses small samples and shared noise: in simulations without any change, 18 % of single units of 128
  channels with a noise spread of 30 % were reported without the flag, and 10 % of units with one extra shift per chip.
  The s of the common shift is pooled over the units with a similar number of channels (within 20 %), because all channels
  of a unit give one value per run; the larger channel noise of a noisy unit is added. With few units and two runs only
  huge common shifts are significant.
  When runs of a channel agree exactly, the values are rounded: s is then at least half of the smallest step seen.
  Channels without a result in every run are compared with the limits, but not tested for significance.
- yield: tested, passed, confidence_level, batches? [{name, tested, passed}]. Central Clopper-Pearson interval of the
  yield and the one-sided upper limit of the failure probability, both exact and conservative, each at
  confidence_level. They describe this screening, not the failure rate in operation.

Output JSON: status (ok, refused, rejected), status_label, inputs, defaults_used, warnings, result fields.
Exit codes: 0 ok; 1 refused (only with --refuse-on-failure: a unit failed or is incomplete; the verdicts are still listed);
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
import datetime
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
SPREADS = ("channel", "pooled", "robust")
MEDIAN_EFFICIENCY = 0.37     # of the median of |differences| for a Gaussian spread: sets its degrees of freedom
LIMITS = ("absolute", "relative", "low", "high")
SIMILAR_SIZE = 0.2           # units within this relative difference of the channel number share the s of the common shift
OUTLIER = 5.0                # a failed channel this many robust spreads from the median change is left out of the common shift
UNLIKE_CHANNELS = 0.01       # level of the test for channels that differ in stability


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


def _known_keys(doc, allowed, where):
    extra = sorted(set(doc) - set(allowed) - {"note"})
    if extra:
        raise InputError(f"{where}: unknown entries {', '.join(map(str, extra))}; possible: {', '.join(allowed)}")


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
    _known_keys(doc, ("fixed_on", "quantities", "max_failed_channels"), "tolerances")
    if "fixed_on" in doc:
        try:
            datetime.date.fromisoformat(doc["fixed_on"])
        except (TypeError, ValueError):
            raise InputError("tolerances: fixed_on must be a date, YYYY-MM-DD") from None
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


def median_of_others(lines, use) -> np.ndarray:
    """per line and channel, the median of the used channels without the channel itself: compared with a median that it
    is part of, a channel in the middle would seem to have almost no spread"""
    size = lines.shape[1]
    if use.sum() < 2:
        return np.zeros_like(lines)
    values = np.sort(lines[:, use], axis=1)
    m = values.shape[1]
    out = np.repeat(np.median(values, axis=1)[:, None], size, axis=1)
    rank = np.argsort(np.argsort(lines[:, use], axis=1, kind="stable"), axis=1, kind="stable")
    low, high = (m - 2) // 2, (m - 1) // 2  # the middle of m - 1 values
    rows = np.arange(len(lines))[:, None]
    out[:, use] = (values[rows, low + (rank <= low)] + values[rows, high + (rank <= high)]) / 2
    return out


def separate(before, after, usable, spread) -> dict:
    """changes of the channels (columns) in units of (1 + 1/R)^0.5, split into a common shift and the rest

    The R runs before the stress give R - 1 independent contrasts with the variance of one run, the change divided by
    (1 + 1/R)^0.5 is independent of them and has the same variance, and all are split in the same way. usable: channels
    that count for the common shift."""
    runs = len(before)
    inner = before - before[0]  # identical runs give exact zeros
    change = after - before[0] - inner.mean(axis=0)
    contrast = np.array([[1.0] * k + [-k] + [0.0] * (runs - k - 1) for k in range(1, runs)])
    contrast /= np.sqrt((contrast ** 2).sum(axis=1))[:, None]
    lines = np.vstack([contrast @ inner, change / math.sqrt(1 + 1 / runs)])
    use = usable if usable.any() else np.ones(len(change), bool)
    center = np.median(lines[:, use], axis=1) if spread == "robust" else lines[:, use].mean(axis=1)
    # with the spread of each channel, a median keeps the noise of unstable channels out of the others
    rest = lines - (median_of_others(lines, use) if spread == "channel" else center[:, None])
    m = int(use.sum())
    if spread == "pooled" and m > 1:  # variance of a channel after the mean of the m usable ones is taken off
        rest = rest / np.sqrt(np.where(use, 1 - 1 / m, 1 + 1 / m))
    return {"change": change, "scale": math.sqrt(1 + 1 / runs), "shift": float(center[-1]), "shift_square": float((center[:-1] ** 2).sum()),
            "rest": rest[-1], "squares": (rest[:-1] ** 2).sum(axis=0), "use": use, "differences": rest[:-1][:, use],
            "size": m, "runs_less_one": runs - 1}


def rounding_step(blocks) -> float:
    """smallest step between the values before the stress, 0 when no two runs of a channel agree"""
    if not any((np.diff(np.sort(b, axis=0), axis=0) == 0).any() for b in blocks):
        return 0.0
    values = np.unique(np.concatenate([b.ravel() for b in blocks]))
    steps = np.diff(values)
    steps = steps[steps > 1e-9 * np.abs(values).max()]
    return float(steps.min()) if len(steps) else 0.0


def unlike_channels_p(parts) -> float | None:
    """p-value of equally stable channels with Gaussian noise: excess kurtosis of the standardized differences between runs"""
    scaled = [p["differences"] / math.sqrt((p["differences"] ** 2).mean()) for p in parts if p["differences"].shape[1] > 3 and p["differences"].any()]
    values = np.concatenate([x.ravel() for x in scaled]) if scaled else np.zeros(0)
    return float(stats.kurtosistest(values, alternative="greater").pvalue) if len(values) >= 20 else None


def channel_p_values(part, runs, spread, alpha, floor) -> tuple[np.ndarray, np.ndarray, float, float]:
    """p-values of the single channels, the unstable ones, the repeatability s and its degrees of freedom"""
    squares, df = part["squares"][part["use"]], runs - 1
    m = len(squares)
    own = np.maximum(np.sqrt(part["squares"] / df), floor)
    none = np.zeros(len(own), bool)
    mean = max(math.sqrt(squares.mean() / df), floor)
    if not mean > 0:
        return np.ones(len(own)), none, 0.0, df
    with np.errstate(divide="ignore", invalid="ignore"):
        single = np.where(own > 0, two_sided(part["rest"] / own, df), 1.0)
        if spread == "channel":
            return single, none, mean, df
        s, degrees = mean, (m - 1) * df
        if spread == "robust":
            s = max(float(np.median(np.sqrt(squares / df))) / math.sqrt(stats.chi2.median(df) / df), floor)
            degrees = max(1.0, MEDIAN_EFFICIENCY * degrees)
        if not s > 0:
            return np.ones(len(own)), none, 0.0, degrees
        p = two_sided(part["rest"] / s, degrees)
        unstable = np.array(multiplicity.reject(stats.f.sf((own / s) ** 2, df, degrees).tolist(), "holm", alpha))
    return np.where(unstable, np.fmax(p, single), p), unstable, s, degrees


def common_repeatability(parts, k, floor) -> tuple[float, float]:
    """repeatability of the common shift of unit k, and its degrees of freedom (Satterthwaite for the sum of two variances)"""
    def noise(part):  # variance of the mean from the noise of the single channels
        return float(part["squares"][part["use"]].mean()) / part["runs_less_one"] / part["size"]
    this = parts[k]
    near = [p for p in parts if abs(p["size"] - this["size"]) <= SIMILAR_SIZE * this["size"]]
    df = sum(p["runs_less_one"] for p in near)
    variance = sum(p["shift_square"] for p in near) / df
    excess = noise(this) - sum(noise(p) for p in near) / len(near) if this["size"] > 1 else 0.0
    if excess > 0:
        df = (variance + excess) ** 2 / (variance ** 2 / df + excess ** 2 / ((this["size"] - 1) * this["runs_less_one"]))
        variance += excess
    return max(math.sqrt(variance), floor / math.sqrt(this["size"])), df


def _named(flags) -> list[int]:
    return np.nonzero(flags)[0].tolist()


def _judge(name, runs, after, limits) -> tuple[dict, dict, np.ndarray]:
    """result of one unit against the limits, its channels with a result in every run, and the failed channels"""
    size = len(after[next(iter(limits))])
    failed, no_reference, partial, reasons, complete = np.zeros(size, bool), np.zeros(size, bool), np.zeros(size, bool), [], {}
    for quantity, limit in limits.items():
        before, now = np.array([r[quantity] for r in runs]), after[quantity]
        seen, present = np.isfinite(before), np.isfinite(now)
        known = seen.any(axis=0)
        mean = np.where(known, np.where(seen, before, 0.0).sum(axis=0) / np.maximum(seen.sum(axis=0), 1), math.nan)
        change = now - mean
        with np.errstate(invalid="ignore"):
            checks = {"missing after the stress": known & ~present, "no result in any run": ~known & ~present,
                      "low": now < limit.get("low", -math.inf), "high": now > limit.get("high", math.inf),
                      "absolute": np.abs(change) > limit.get("absolute", math.inf)}
            if "relative" in limit:
                checks["relative"] = np.abs(change) > limit["relative"] * np.abs(mean)
        beyond = np.logical_or.reduce(list(checks.values()))
        reasons += [{"quantity": quantity, "limit": reason, "channels": _named(flags)} for reason, flags in checks.items() if flags.any()]
        failed |= beyond
        no_reference |= ~known & present
        partial |= known & ~seen.all(axis=0)
        both = seen.all(axis=0) & present
        if both.any():
            distance = np.abs(change[both] - np.median(change[both]))
            far = distance > OUTLIER * 1.4826 * np.median(distance) if both.sum() > 4 else np.ones(int(both.sum()), bool)
            complete[quantity] = (np.nonzero(both)[0], before[:, both], now[both], ~(beyond[both] & far))
    return ({"unit": name, "verdict": None, "channels": size, "failed_channels": _named(failed), "reasons": reasons,
             "without_reference": _named(no_reference), "result_missing_in_a_run_before": _named(partial)}, complete, failed)


def compare(doc, tolerances):
    _known_keys(doc, ("units", "false_alarm_rate", "spread"), "input")
    limits, allowed = read_tolerances(tolerances)
    alpha = _num(doc, "false_alarm_rate", 0.05, 0, 1, True)
    spread = doc.get("spread", "channel")
    if spread not in SPREADS:
        raise InputError(f"spread: one of {', '.join(SPREADS)}")
    warnings, rows, parts, names = [], [], [], set()
    if "fixed_on" not in tolerances:
        warnings.append("tolerances: no fixed_on date, so nothing shows that they were fixed before the screening")
    for entry in _list(doc, "units"):
        name = entry.get("unit") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name or name in names:
            raise InputError("units: each needs its own name in 'unit'")
        names.add(name)
        _known_keys(entry, ("unit", "before", "after"), f"unit {name}")
        first = _list(entry, "before", 2)[0]
        quantities = set(first) if isinstance(first, dict) else set()
        if quantities != set(limits):
            raise InputError(f"unit {name}: quantities {sorted(quantities)} measured, {sorted(limits)} in the tolerance file")
        runs = [_run(r, name, limits) for r in entry["before"]]
        after = _run(entry.get("after"), name, limits)
        if any(len(v) != len(after[next(iter(limits))]) for run in (*runs, after) for v in run.values()):
            raise InputError(f"unit {name}: every quantity and run needs the same number of channels")
        row, complete, failed = _judge(name, runs, after, limits)
        row["verdict"] = "fail" if failed.sum() > allowed else "incomplete" if row["without_reference"] else "pass"
        rows.append(row)
        parts.append(complete)
    floor = {q: rounding_step([p[q][1] for p in parts if q in p]) / 2 for q in limits}
    parts = [{q: {"channels": c, **separate(before, now, use, spread)} for q, (c, before, now, use) in p.items()} for p in parts]
    unlike = {} if spread == "channel" else {q: unlike_channels_p([p[q] for p in parts if q in p]) for q in limits}
    broken = {q for q, p in unlike.items() if p is not None and p < UNLIKE_CHANNELS}
    without, few = set(), set()
    for row, unit_parts in zip(rows, parts):
        shifts, singles, freedom = {}, [], {}
        row.update(common_shifts=[], changed_channels=[], unstable_channels=[], repeatability={}, smallest_significant_change={})
        tests = sum(len(p["channels"]) for p in unit_parts.values() if len(p["channels"]) > 1)
        for quantity, part in unit_parts.items():
            group = [p[quantity] for p in parts if quantity in p]
            s, df = common_repeatability(group, next(i for i, p in enumerate(group) if p is part), floor[quantity])
            if s > 0:
                shifts[quantity], freedom[quantity] = float(two_sided(part["shift"] / s, df)), df
                if df < 5:
                    few.add(quantity)
            else:
                without.add(quantity)
            if len(part["channels"]) < 2 or part["size"] < 2:
                continue  # one channel: its change is the common shift
            p, unstable, used, degrees = channel_p_values(part, part["runs_less_one"] + 1, spread, alpha / len(limits), floor[quantity])
            row["repeatability"][quantity] = used
            row["unstable_channels"] += [{"quantity": quantity, "channel": int(part["channels"][i])} for i in np.nonzero(unstable)[0]]
            if used > 0:
                singles += [(quantity, i, float(v)) for i, v in enumerate(p)]
                row["smallest_significant_change"][quantity] = float(stats.t.isf(alpha / 4 / tests, degrees)) * part["scale"]
            else:
                without.add(quantity)
        for quantity, adjusted in zip(shifts, multiplicity.adjust(list(shifts.values()), "holm") if shifts else []):
            if adjusted <= alpha / 2:
                part = unit_parts[quantity]
                row["common_shifts"].append({"quantity": quantity, "shift": part["shift"] * part["scale"], "adjusted_p": adjusted,
                                             "degrees_of_freedom": freedom[quantity]})
        for (quantity, i, _), adjusted in zip(singles, multiplicity.adjust([v for _, _, v in singles], "holm") if singles else []):
            if adjusted <= alpha / 2:
                part = unit_parts[quantity]
                row["changed_channels"].append({"quantity": quantity, "channel": int(part["channels"][i]), "change": float(part["change"][i]),
                                                "after_common_shift": float(part["change"][i] - part["shift"] * part["scale"]), "adjusted_p": adjusted})
        row["significant_change"] = bool(row["common_shifts"] or row["changed_channels"])
        row["rate_holds"] = not (row["unstable_channels"] or broken & set(row["repeatability"]))
    if without:
        warnings.append(f"{', '.join(sorted(without))}: no spread between the runs before the stress (rounded values?), so common shifts or "
                        "single changes cannot be tested for significance: record more digits or repeat more often")
    rounded = sorted(q for q in limits if floor[q] > 0)
    if rounded:
        warnings.append(f"{', '.join(rounded)}: some runs of a channel agree exactly, so the values are taken as rounded and the repeatability as at "
                        "least half of the smallest step")
    if few:
        warnings.append(f"{', '.join(sorted(few))}: the repeatability of common shifts has fewer than 5 degrees of freedom: only large common "
                        "shifts are significant; compare more similar units together or repeat the test before the stress more often")
    reach = max((v for r in rows for v in r["smallest_significant_change"].values()), default=0.0)
    if reach > 10:
        warnings.append(f"a single channel must change by up to {reach:.3g} repeatabilities to be significant: more runs before the stress are needed; "
                        "spread pooled needs fewer, but only if all channels are equally stable")
    if spread != "channel":
        warnings.append(f"spread {spread}: false_alarm_rate holds only if all channels of a unit are equally stable, with Gaussian and independent noise")
        if any(p is None for p in unlike.values()):
            warnings.append("equal stability of the channels not checked: fewer than 20 differences between runs")
    if not all(r["rate_holds"] for r in rows):
        warnings.append("the channels are not equally stable (rate_holds false): changed_channels are candidates, often without any change, and not "
                        "significant at false_alarm_rate; use spread channel with more runs before the stress")
    incomplete = [r["unit"] for r in rows if r["verdict"] == "incomplete"]
    if incomplete:
        warnings.append(f"{len(incomplete)} unit(s) with channels that have no result before the stress: not compared, so not passed")
    if any(r["result_missing_in_a_run_before"] for r in rows):
        warnings.append("channels without a result in one of the runs before the stress: compared with the limits, not tested for significance")
    if any(r["verdict"] == "pass" and r["failed_channels"] for r in rows):
        warnings.append("units passed with failed channels, as max_failed_channels allows")
    changed = [r["unit"] for r in rows if r["verdict"] == "pass" and r["significant_change"] and r["rate_holds"]]
    if changed:
        warnings.append(f"{len(changed)} unit(s) within all limits changed significantly: a finding, not a pass without remarks")
    failed_units = [r["unit"] for r in rows if r["verdict"] == "fail"]
    return {"units": rows, "tested": len(rows), "passed": len(rows) - len(failed_units) - len(incomplete), "failed_units": failed_units,
            "incomplete_units": incomplete, "false_alarm_rate": alpha, "spread": spread, "equal_stability_p": unlike,
            "multiplicity": "Holm (core/stats/multiplicity.py), family-wise per unit",
            "tolerances_fixed_on": tolerances.get("fixed_on"), "max_failed_channels": allowed}, warnings


# -------------------------------------------------------------------------------------------------------- yield
def _yield(tested, passed, cl) -> dict:
    lo, hi = tail_estimation.clopper_pearson(passed, tested, cl)
    return {"tested": tested, "passed": passed, "yield": passed / tested,
            "yield_interval": {"interval": [lo, hi], "level": cl, "method": "Clopper-Pearson (exact, conservative)", "sidedness": "central"},
            "failure_probability_limit": {"value": tail_estimation.one_sided_upper(tested - passed, tested, cl), "level": cl,
                                          "method": "exact binomial", "sidedness": "one-sided upper"}}


def screening_yield(doc):
    _known_keys(doc, ("tested", "passed", "confidence_level", "batches"), "input")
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


DEFAULTS = {"compare": {"false_alarm_rate": 0.05, "spread": "channel"}, "yield": {}}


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
    ap.add_argument("--refuse-on-failure", action="store_true", help="exit 1 when a unit failed or is incomplete (compare)")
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
        if args.refuse_on_failure and result["passed"] < result["tested"]:
            head.update(status="refused", error=f"{len(result['failed_units'])} unit(s) failed, {len(result['incomplete_units'])} incomplete")
    print(json.dumps(head, indent=1, allow_nan=False))
    return exit_code(head["status"])


if __name__ == "__main__":
    sys.exit(main())
