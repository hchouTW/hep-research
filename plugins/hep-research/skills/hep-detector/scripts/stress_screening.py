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
  Significance, separately from the limits: DATA may give false_alarm_rate (per unit, default 0.05), spread (channel, pooled
  or robust, default channel) and resolution ({quantity: step of the values}; in a unit also one step per channel). Half of
  the rate goes to the shift common to all channels of a unit, half to the single channels after its removal, each with
  Holm's correction over channels and quantities. For R runs before the stress the change has the variance (1 + 1/R) s^2;
  Student-t throughout. All of it assumes Gaussian noise, independent between runs.
  spread channel: every channel and every common shift is judged by the runs of its own unit alone, R - 1 degrees of freedom,
  so channels and units may differ in stability. The common shift is a mean with small weights for unstable or moved
  channels; if half of the channels or more moved, the data cannot tell which ones did, and the others may be named. It needs
  many runs: smallest_significant_change is the change of a single channel, in units of its s, that is found in about half
  of the cases (repeatability gives s averaged over the channels, approximate below 8 channels), and smallest_significant_common_shift the least one of all channels, in units of the quantity.
  noise_model tests the noise for long tails (from 3 runs and 20 channels in all; with 3 runs it has little power). With
  fewer it is not checked, and long tails can give false findings: in simulations of units with 8 channels and Student-t
  noise with 3 degrees of freedom, 9 % of the units at 5 runs and 16 % at 10. Not rejected is no proof either: with occasional
  outliers (1 % of the values with ten times the noise) in a single unit of 128 channels, about 26 % of the units at 5 runs
  had a false finding without the flag, and 7 % at 10; with 0.3 % of such values about 12 % and 19 %. Look at the runs of a channel
  before acting on a finding. Strongly correlated channels are rejected more often than needed.
  spread pooled or robust: one s for all channels of a unit (robust: from the median channel spread, so that a minority of
  unstable channels does not hide changes of the others), and the s of the common shift from all units with a similar number
  of channels (within 20 %). A declaration that the channels are equally stable and that the units have the same
  repeatability: if not, changes are reported that did not happen. noise_model tests this (from 20 differences between runs
  on), but misses small samples and shared noise: in simulations without any change, 18 % of single units of 128 channels
  with a noise spread of 30 % and 10 % of units with one extra shift per chip were reported without the flag. At 2 runs so were
  about 25 % of units of 8 channels with one channel ten times less stable than the rest, and about 15 to 20 % and a third of units
  whose common shift varied 2 and 5 times more than that of the nine others.
  noise_model of a unit: rejected (its findings are only candidates), not rejected (no proof), or not checked.
  significant_change of a unit: true, false, or null when nothing was found but not_tested_for_significance names a quantity.
  Rounded values, for example ADC counts, need their resolution, times the gain for calibrated values; s is then at least half
  of it. A quantity that looks rounded without one (runs agree exactly, or channels change by the same amount, more
  often than its written digits explain, or with written steps above 5 % of the spread) is not tested for significance.
  Rounding hidden by a calibration that differs between runs is not noticed: declare it. Nor is it always noticed in a single
  unit with 2 to 4 channels and two runs, where false findings then reach about 10 % of the units.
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
LARGEST = 1e70               # fourth powers must stay finite
LIMITS = ("absolute", "relative", "low", "high")
SIMILAR_SIZE = 0.2           # units within this relative difference of the channel number share the s of the common shift
OUTLIER = 5.0                # a failed channel this many robust spreads from the median change is left out of the common shift
NOISE_MODEL = 0.01           # level of each test of the assumptions on the noise
FINE_STEP = 0.05             # values written in steps below this part of their spread can be tested as they are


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
        if (np.abs(out[name]) > LARGEST).any():
            raise InputError(f"unit {unit}, {name}: values beyond {LARGEST:g} are outside the usable numerical range")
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


def common_weights(lines) -> np.ndarray:
    """weights of the channels (columns) for their common shift, small for channels far from the others in any line

    The lines are independent and equally distributed. The weights depend on them only through distances between channels,
    which do not change when the lines are rotated into each other. So the weighted mean, and what is left of each channel, have
    a direction in the space of the lines that is uniform for Gaussian noise, whatever the stability or correlation of the
    channels: change over spread is then exactly Student-t. A median taken line by line does not have this property. The
    argument needs channels chosen without looking at the change: in units of up to 4 channels, where every channel beyond a
    limit is left out, the rate is not exact."""
    weights, middle = np.full(lines.shape[1], 1 / lines.shape[1]), (lines.shape[1] - 1) // 2
    for _ in range(12):
        distance = ((lines - (lines @ weights)[:, None]) ** 2).sum(axis=0)
        typical = float(np.partition(distance, middle)[middle])
        if not typical > 0:
            break
        weights = typical / (typical + distance)
        weights /= weights.sum()
    return weights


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
    weights = common_weights(lines[:, use]) if spread == "channel" else np.full(int(use.sum()), 1 / use.sum())
    center = np.median(lines[:, use], axis=1) if spread == "robust" else lines[:, use] @ weights
    rest = lines - center[:, None]
    m = int(use.sum())
    if spread == "pooled" and m > 1:  # variance of a channel after the mean of the m usable ones is taken off
        rest = rest / np.sqrt(np.where(use, 1 - 1 / m, 1 + 1 / m))
    levels = inner - (inner[:, use] @ weights)[:, None] if len(change) > 1 else inner
    return {"change": change, "scale": math.sqrt(1 + 1 / runs), "shift": float(center[-1]), "shift_square": float((center[:-1] ** 2).sum()),
            "levels": levels, "effective": 1 / float((weights ** 2).sum()), "rest": rest[-1], "squares": (rest[:-1] ** 2).sum(axis=0), "use": use, "differences": rest[:-1][:, use],
            "size": m, "runs_less_one": runs - 1}


def written_step(values, tiny) -> float:
    """step of the values as they are written: the last decimal, or the spacing of 32-bit floats; 0 for full precision"""
    largest = float(np.abs(values).max())
    first = -math.floor(math.log10(largest)) if largest > 0 else 0
    step = next((10.0 ** -k for k in range(first, first + 14) if (np.abs(np.round(values, k) - values) <= tiny).all()), 0.0)
    with np.errstate(over="ignore"):
        short = values.astype(np.float32)
    if (short == values).all() or all(float(str(x)) == v for x, v in zip(short.ravel(), values.ravel())):
        step = max(step, float(np.spacing(np.float32(largest))))
    return step


def without_constant_channels(before, after) -> tuple[np.ndarray, float]:
    """runs of the other channels, the last one after the stress, and the size of rounding errors in them"""
    values = np.vstack([before, after])
    values = values[:, (values != values[0]).any(axis=0)]
    return values, 8 * np.finfo(float).eps * float(np.abs(values).max(initial=0.0))


def coincidences(before, after) -> int:
    """number of times that two runs of a channel agree, or two channels change by the same amount between two runs"""
    values, tiny = without_constant_channels(before, after)
    if not values.size:
        return 0
    count = 0
    for rows in (values[1:-1] - values[0], values[:-1].T):
        apart = np.diff(np.sort(rows, axis=1), axis=1) > tiny
        for steps in apart[~apart.all(axis=1)]:
            sizes = np.diff(np.concatenate([[0], np.nonzero(steps)[0] + 1, [len(steps) + 1]]))
            count += int((sizes * (sizes - 1) // 2).sum())
    return count


def expected_coincidences(before, after) -> float:
    """their number by chance, from the step with which the values are written; 0 when this step is not small against the spread"""
    values, tiny = without_constant_channels(before, after)
    if not values.size:
        return 0.0
    runs, channels = len(values) - 1, values.shape[1]
    step = written_step(values, tiny)
    spread = float(np.median(values[:-1].std(axis=0, ddof=1))) / math.sqrt(stats.chi2.median(runs - 1) / (runs - 1))
    if not step < FINE_STEP * spread:
        return 0.0
    # density at zero of a Gaussian difference, with the variance 2 s^2 between runs and 4 s^2 between changes of two channels
    pairs = channels * math.comb(runs, 2) / math.sqrt(2) + (runs - 1) * math.comb(channels, 2) / 2
    return step / spread * pairs / math.sqrt(2 * math.pi)


def looks_rounded(units) -> bool:
    """units [(before, after)]: more coincidences than the written step explains, in one unit or in all, so that the true step
    is larger; a factor of two is allowed for the uncertain spread"""
    observed = [coincidences(before, after) for before, after in units]
    if not any(observed):
        return False
    expected = [expected_coincidences(before, after) for before, after in units]
    if any(n and not mean for n, mean in zip(observed, expected)):
        return True
    p = min(float(stats.poisson.sf(n - 1, 2 * mean)) for n, mean in zip(observed, expected)) * len(units)
    return min(p, float(stats.poisson.sf(sum(observed) - 1, 2 * sum(expected)))) < 1e-3


def long_tails_p(parts) -> float | None:
    """p-value of Gaussian noise within the channels: mean kurtosis of the runs of a channel (squared skewness for three
    runs, whose kurtosis is constant), which does not depend on its spread"""
    z, count = 0.0, 0
    for part in parts:
        x = part["levels"]
        n = len(x)
        x = x - x.mean(axis=0)
        second = (x ** 2).mean(axis=0)
        use = part["use"] & (second > 0) & (second * n / (n - 1) >= (2 * part["floor"]) ** 2)
        if n < 3 or not use.any():
            continue
        shape = (x[:, use] ** 4).mean(axis=0) / second[use] ** 2
        expected, variance = 3 * (n - 1) / (n + 1), 24 * n * (n - 2) * (n - 3) / ((n + 1) ** 2 * (n + 3) * (n + 5))
        if n == 3:
            shape, expected, variance = (x[:, use] ** 3).mean(axis=0) ** 2 / second[use] ** 3, 1 / 4, 1 / 32
        z += float(((shape - expected) / math.sqrt(variance)).sum())
        count += int(use.sum())
    return float(stats.norm.sf(z / math.sqrt(count))) if count >= 20 else None


def unlike_channels_p(parts) -> float | None:
    """p-value of equally stable channels with Gaussian noise: excess kurtosis of the standardized differences between runs"""
    scaled = [p["differences"] / math.sqrt((p["differences"] ** 2).mean()) for p in parts if p["differences"].shape[1] > 3 and p["differences"].any()]
    values = np.concatenate([x.ravel() for x in scaled]) if scaled else np.zeros(0)
    return float(stats.kurtosistest(values, alternative="greater").pvalue) if len(values) >= 20 else None


def channel_p_values(part, runs, spread, alpha) -> tuple[np.ndarray, np.ndarray, float, float]:
    """p-values of the single channels, the unstable ones, the repeatability s and its degrees of freedom"""
    squares, df, floor = part["squares"][part["use"]], runs - 1, float(part["floor"].max())
    m = len(squares)
    own = np.maximum(np.sqrt(part["squares"] / df), part["floor"])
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


def reference_noise(part) -> float:
    """factor on the change that a single channel needs, because the common shift it is compared with has noise of its own"""
    others = max(part["effective"] - 1, 1.0)
    return math.sqrt(1 + 1 / others)


def common_repeatability(parts, k, spread) -> tuple[float, float, bool]:
    """repeatability of the common shift of unit k, its degrees of freedom, and whether it is much larger than in the other units

    spread channel: from the runs of the unit alone. Otherwise pooled over units of similar size (Satterthwaite for the sum of
    two variances)."""
    def noise(part):  # variance of the mean from the noise of the single channels
        return float(part["squares"][part["use"]].mean()) / part["runs_less_one"] / part["size"]
    this = parts[k]
    floor, own = float(this["floor"].max()), this["runs_less_one"]
    if spread == "channel":
        return max(math.sqrt(this["shift_square"] / own), floor / math.sqrt(this["effective"])), own, False
    near = [p for p in parts if abs(p["size"] - this["size"]) <= SIMILAR_SIZE * this["size"]]
    df = sum(p["runs_less_one"] for p in near)
    variance = sum(p["shift_square"] for p in near) / df
    others = sum(p["shift_square"] for p in near if p is not this)  # as a difference it would not be exactly 0 without others
    unlike = others > 0 and stats.f.sf(this["shift_square"] / own / (others / (df - own)), own, df - own) < NOISE_MODEL / len(near)
    excess = noise(this) - sum(noise(p) for p in near) / len(near) if this["size"] > 1 else 0.0
    if excess > 0:
        squares = this["squares"][this["use"]]
        freedom = float(squares.sum() ** 2 / (squares ** 2).sum()) * own  # near R - 1 when one unstable channel dominates
        df = (variance + excess) ** 2 / (variance ** 2 / df + excess ** 2 / freedom)
        variance += excess
    return max(math.sqrt(variance), floor / math.sqrt(this["size"])), df, bool(unlike)


def _resolution(doc, where, limits, size=None) -> dict:
    """declared steps of the values: per quantity one number, or in a unit one number per channel"""
    table = doc.get("resolution", {})
    if not isinstance(table, dict) or set(table) - set(limits):
        raise InputError(f"{where}: resolution needs an object with entries for {', '.join(limits)}")
    out = {}
    for name, value in table.items():
        steps = value if size is not None and isinstance(value, list) else [value]
        if len(steps) not in (1, size):
            raise InputError(f"{where}: resolution of {name}: one number, or one per channel")
        out[name] = np.array([_num({name: v}, name, low=0, strict=True) for v in steps])
    return out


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
    _known_keys(doc, ("units", "false_alarm_rate", "spread", "resolution"), "input")
    limits, allowed = read_tolerances(tolerances)
    alpha = _num(doc, "false_alarm_rate", 0.05, 0, 1, True)
    spread = doc.get("spread", "channel")
    if spread not in SPREADS:
        raise InputError(f"spread: one of {', '.join(SPREADS)}")
    warnings, rows, parts, names, resolution = [], [], [], set(), _resolution(doc, "input", limits)
    if "fixed_on" not in tolerances:
        warnings.append("tolerances: no fixed_on date, so nothing shows that they were fixed before the screening")
    for entry in _list(doc, "units"):
        name = entry.get("unit") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name or name in names:
            raise InputError("units: each needs its own name in 'unit'")
        names.add(name)
        _known_keys(entry, ("unit", "before", "after", "resolution"), f"unit {name}")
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
        step = {**resolution, **_resolution(entry, f"unit {name}", limits, row["channels"])}
        parts.append({q: (channels, before, now, use, np.broadcast_to(step[q], row["channels"])[channels] / 2 if q in step else None)
                      for q, (channels, before, now, use) in complete.items()})
    rounded = {q for q in limits if looks_rounded([(p[q][1], p[q][2]) for p in parts if q in p and p[q][4] is None])}
    parts = [{q: {"channels": c, "floor": np.zeros(len(c)) if step is None else step, **separate(before, now, use, spread)}
              for q, (c, before, now, use, step) in p.items() if q not in rounded} for p in parts]
    noise_check = long_tails_p if spread == "channel" else unlike_channels_p
    noise_p = {q: noise_check([p[q] for p in parts if q in p]) for q in limits}
    without, few = set(), set()
    for row, unit_parts in zip(rows, parts):
        shifts, singles, freedom = {}, [], {}
        row.update(common_shifts=[], changed_channels=[], unstable_channels=[], repeatability={}, smallest_significant_change={},
                   smallest_significant_common_shift={})
        unlike_unit, untested = False, {q for q in limits if q not in unit_parts}
        tests = sum(len(p["channels"]) for p in unit_parts.values() if len(p["channels"]) > 1)
        for quantity, part in unit_parts.items():
            group = [p[quantity] for p in parts if quantity in p]
            s, df, unlike = common_repeatability(group, next(i for i, p in enumerate(group) if p is part), spread)
            unlike_unit |= unlike
            if s > 0:
                p = float(two_sided(part["shift"] / s, df))
                row["smallest_significant_common_shift"][quantity] = float(stats.t.isf(alpha / 4 / len(unit_parts), df)) * s * part["scale"]
                shifts[quantity], freedom[quantity] = p, df
                if df < 5:
                    few.add(quantity)
            else:
                without.add(quantity)
                untested.add(quantity)
            if len(part["channels"]) < 2 or part["size"] < 2:
                continue  # one channel: its change is the common shift
            p, unstable, used, degrees = channel_p_values(part, part["runs_less_one"] + 1, spread, alpha / len(limits))
            row["repeatability"][quantity] = used * (reference_noise(part) if spread == "channel" else 1.0)
            row["unstable_channels"] += [{"quantity": quantity, "channel": int(part["channels"][i])} for i in np.nonzero(unstable)[0]]
            if used > 0:
                singles += [(quantity, i, float(v)) for i, v in enumerate(p)]
                row["smallest_significant_change"][quantity] = float(stats.t.isf(alpha / 4 / tests, degrees)) * part["scale"] * reference_noise(part)
            else:
                without.add(quantity)
                untested.add(quantity)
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
        row["not_tested_for_significance"] = sorted(untested)
        row["significant_change"] = True if row["common_shifts"] or row["changed_channels"] else None if untested else False
        ps = [noise_p[q] for q in unit_parts]
        row["noise_model"] = ("rejected" if row["unstable_channels"] or unlike_unit or any(p is not None and p < NOISE_MODEL for p in ps)
                              else "not checked" if untested or None in ps else "not rejected")
    if rounded:
        warnings.append(f"{', '.join(sorted(rounded))}: NOT tested for significance: the values are rounded (runs agree exactly, or channels change by "
                        "the same amount, more often than the written digits explain) and no resolution is given; give the step of the values, which is "
                        "their last written digit unless they were rounded before a calibration")
    if without:
        warnings.append(f"{', '.join(sorted(without))}: no spread between the runs before the stress, so common shifts or single changes cannot be "
                        "tested for significance")
    if few:
        warnings.append(f"{', '.join(sorted(few))}: the repeatability of common shifts has fewer than 5 degrees of freedom: only large common "
                        "shifts are significant (smallest_significant_common_shift); repeat the test before the stress more often")
    reach = max((v for r in rows for v in r["smallest_significant_change"].values()), default=0.0)
    if reach > 10:
        warnings.append(f"a single channel must change by up to {reach:.3g} repeatabilities to be significant: more runs before the stress are needed; "
                        "spread pooled needs fewer, but only if all channels are equally stable")
    warnings.append("false_alarm_rate holds for Gaussian noise, independent between runs" + ("" if spread == "channel" else
                    f"; spread {spread} also needs equally stable channels, and units with the same repeatability of the common shift"))
    if any(r["noise_model"] == "not checked" for r in rows):
        warnings.append("noise_model not checked: " + ("the shape of the noise needs 3 runs before the stress and 20 channels in all" if spread == "channel"
                                                       else "equal stability needs 20 differences between runs") + ", and every quantity must be tested for significance")
    if any(r["noise_model"] == "rejected" for r in rows):
        warnings.append("noise_model rejected (" + ("noise with long tails" if spread == "channel" else "channels or units not equally stable, or long tails")
                        + "): changed_channels and common_shifts are candidates, often without any change, and not significant at false_alarm_rate"
                        + ("" if spread == "channel" else "; use spread channel with more runs before the stress"))
    incomplete = [r["unit"] for r in rows if r["verdict"] == "incomplete"]
    if incomplete:
        warnings.append(f"{len(incomplete)} unit(s) with channels that have no result before the stress: not compared, so not passed")
    if any(r["result_missing_in_a_run_before"] for r in rows):
        warnings.append("channels without a result in one of the runs before the stress: compared with the limits, not tested for significance")
    if any(r["verdict"] == "pass" and r["failed_channels"] for r in rows):
        warnings.append("units passed with failed channels, as max_failed_channels allows")
    changed = [r["unit"] for r in rows if r["verdict"] == "pass" and r["significant_change"] and r["noise_model"] != "rejected"]
    if changed:
        warnings.append(f"{len(changed)} unit(s) within all limits changed significantly: a finding, not a pass without remarks")
    failed_units = [r["unit"] for r in rows if r["verdict"] == "fail"]
    return {"units": rows, "tested": len(rows), "passed": len(rows) - len(failed_units) - len(incomplete), "failed_units": failed_units,
            "incomplete_units": incomplete, "false_alarm_rate": alpha, "spread": spread, "noise_model_p": noise_p, "not_tested_for_significance": sorted(rounded),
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
