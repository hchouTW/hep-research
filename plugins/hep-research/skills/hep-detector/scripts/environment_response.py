#!/usr/bin/env python3
"""Dependence of a detector response on an environmental variable, with a lag, and its correction.

fit    response(t) = a + b [X_lag(t) - reference] (+ c [t - t_reference] with a time term), by weighted least squares.
apply  removes the fitted dependence from a series: corrected = value - b [X_lag(t) - reference].

Input of fit (JSON, --input):
  {"response": {"name", "unit", "time": [...], "value": [...], "sigma": [...]},
   "environment": {"name", "unit", "time": [...], "value": [...], "interpolation": "linear", "max_gap"?: time},
   "time_unit": "...", "lag": {"model": "delay" | "first-order", "grid": [increasing]} or {"model", "fixed": value},
   "time_term": true | false, "reference"?: value of the environmental variable (default: mean over the points used),
   "confidence_level"?: 0.6827, "inflate"?: false, "thresholds"?: {see defaults_used}}
max_gap is the longest time between two readings over which the straight line is trusted (default: max_gap_spacings times the
spacing in which half of the time is spent; in apply: that of the fit). Give it if there are regular outages. A point whose lag window touches a longer gap counts as without readings.
Input of apply: the same "response" (sigma optional), "environment" and "time_unit", for the new series; --fit names the output of fit.

Lag models: X_lag is the variable that the device follows, made from the readings of the sensor.
- delay: X_lag(t) = X(t - lag). A negative lag is possible: the sensor is later than the device.
- first-order: the device follows the sensor with the time constant lag, X_lag = X convolved with exp(-t/lag)/lag, exact for
  readings joined by straight lines. The start is unknown: points earlier than warmup_time_constants times the largest
  time constant after the first reading are left out. The reverse case, a slow sensor on a fast device, would need a
  deconvolution, which amplifies noise: not done; use a faster sensor.
All lags of the grid are fitted to the same points. Nothing is extrapolated outside the readings.

Method: chi-square profile over the grid, refined between its points around the minimum. Both intervals, of b and of the lag, contain what has chi-square within
Delta = quantile of chi-square with one degree of freedom at confidence_level above the minimum, central; that of b is profiled
over the lag, that of the lag is read off between the refined lags by linear interpolation. With "fixed", b is conditional on that lag.
- refused: a constant variable, or a profile that is flat within flat_profile_delta over the grid: the lag is not identifiable
  (a linear ramp: its delay is absorbed by a and c). Then give a lag known from elsewhere as "fixed". Also refused: no significant
  dependence. Without one the lag has no meaning, and the best of many lags gives a coefficient away from zero by chance. The p-value
  of "no dependence" uses the gain in chi-square with the bound of Davies (Biometrika 74 (1987) 33) for the search over the lags; the
  limit is max_no_dependence_p_value. Just above that limit a coefficient is still too large on average.
- intervals.flagged: chi-square p-value below min_p_value, or lag-1 autocorrelation of the normalized residuals above
  max_autocorrelation, or too few readings: the intervals are then too short or displaced. Straight lines between readings flatten the
  variable, which makes b too large. The variable is made again from thinner readings, twice: with every step at least two of the
  longest intervals in it, and with the readings in the middle of these steps. For a smooth variable the mean error is proportional to the sum of the cubes of the intervals; the larger
  change, scaled by that (one third for even spacing), estimates the error of the full set, and with it the size of the bias of b. Flagged above max_interpolation_bias standard errors, and with fewer
  than 5 readings. Rounded or noisy readings raise it too. A cycle shorter than two spacings cannot be noticed. "inflate": true multiplies Delta by (1 + r)/(1 - r), the variance factor of
  first-order autoregressive noise with autocorrelation r under a slowly varying variable, for r > 0. In a few hundred points
  r above 0.1 happens by chance in a few percent of the series.
- warnings: lag at an edge of the grid, interval cut by an edge, second minimum, variable correlated with time and no time term.
Assumptions: Gaussian uncertainties sigma, readings of the variable without noise (noise makes b too small), linear response.

Output JSON: status (ok, refused, rejected), status_label, inputs, defaults_used, warnings; for fit: parameters, covariance (at the
best lag), intervals, goodness_of_fit, residual_autocorrelation, correlation_with_time, validity_range (of X_lag), points, profile; for
apply: points with x_lag, corrected, correction, correction_interval (over all accepted lags, widened on
both sides by interpolation_error, the error that joining the new readings can make: |b| times half the change with thinner readings;
with fewer than about six readings per cycle, or across an outage declared as trusted, this is only an estimate, and a large part of
the true corrections can lie outside), flag. A point outside the
validity range or the readings is flagged and gets no corrected value. --residuals FILE writes time,residual,error as CSV,
to be read by stability_monitor.py --time-column time --value-column residual --error-column error.
Exit codes: 0 ok; 1 refused; 2 bad input. Needs NumPy and SciPy.
Usage: environment_response.py fit --input DATA.json [--residuals FILE] [--status LABEL]
       environment_response.py apply --fit FIT.json --input NEW.json [--residuals FILE] [--status LABEL]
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
from core.stats.resample import lag1  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[General method]"
FIT_KEYS = ("response", "environment", "time_unit", "lag", "time_term", "reference", "confidence_level", "inflate", "thresholds", "note")
APPLY_KEYS = ("response", "environment", "time_unit", "note")
THRESHOLDS = {"min_p_value": 0.01, "max_autocorrelation": 0.1, "flat_profile_delta": 4.0, "max_time_correlation": 0.5, "warmup_time_constants": 5.0,
              "max_gap_spacings": 3.0, "max_interpolation_bias": 0.5, "max_no_dependence_p_value": 0.01}  # conventions of this tool
WITHIN, ROUNDS = 12, 8  # lags wanted within the interval, and most rounds of refinement of the grid


class InputError(ValueError):
    """unusable input: exit 2"""


class Refusal(ValueError):
    """the input is readable, but the result would not be valid: exit 1"""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ------------------------------------------------------------------------------------------------------- input
def _number(x) -> bool:
    return not isinstance(x, bool) and isinstance(x, (int, float)) and abs(x) < 1e100


def _known_keys(doc, allowed, where):
    if not isinstance(doc, dict):
        raise InputError(f"{where}: an object is needed")
    extra = sorted(set(doc) - set(allowed))
    if extra:
        raise InputError(f"{where}: unknown entries {', '.join(extra)}; possible: {', '.join(allowed)}")


def _vector(doc, key, where, size=None, low=1) -> np.ndarray:
    values = doc.get(key)
    if not isinstance(values, list) or len(values) < low or not all(map(_number, values)):
        raise InputError(f"{where}.{key}: a list of at least {low} finite numbers is needed")
    if size is not None and len(values) != size:
        raise InputError(f"{where}.{key}: {len(values)} entries for {size} times")
    return np.array(values, float)


def read_series(doc, where, keys, sigma_needed=False) -> dict:
    _known_keys(doc, ("name", "unit", *keys, "note"), where)
    if not all(isinstance(doc.get(key), str) for key in ("name", "unit")):
        raise InputError(f"{where}: name and unit are needed")
    time = _vector(doc, "time", where, low=2 if where == "environment" else 1)
    if (np.diff(time) <= 0).any():
        raise InputError(f"{where}.time: must increase, without repeated times")
    out = {"name": doc["name"], "unit": doc["unit"], "time": time, "value": _vector(doc, "value", where, len(time))}
    if "sigma" in keys and (sigma_needed or "sigma" in doc):
        out["sigma"] = _vector(doc, "sigma", where, len(time))
        if (out["sigma"] <= 0).any():
            raise InputError(f"{where}.sigma: must be above 0")
    if where == "environment" and doc.get("interpolation") != "linear":
        raise InputError('environment.interpolation: declare "linear", the only one offered: readings are joined by straight lines')
    if "max_gap" in doc:
        if not _number(doc["max_gap"]) or doc["max_gap"] <= 0:
            raise InputError(f"{where}.max_gap: a number above 0")
        out["max_gap"] = float(doc["max_gap"])
    return out


def read_both(doc, sigma_needed) -> tuple[dict, dict]:
    if not isinstance(doc.get("time_unit"), str):
        raise InputError("time_unit: a text is needed; it holds for both series and the lag")
    return (read_series(doc.get("response"), "response", ("time", "value", "sigma"), sigma_needed),
            read_series(doc.get("environment"), "environment", ("time", "value", "interpolation", "max_gap")))


# ----------------------------------------------------------------------------------------------------- lag models
def lagged(environment, at, model, lags) -> np.ndarray:
    """X_lag at the times at (columns), which must be covered by the readings, for each of the lags (rows)"""
    time, value, lags = environment["time"], environment["value"], np.asarray(lags, float)
    if model == "delay":
        return np.interp(at - lags[:, None], time, value)
    tau = np.where(lags > 0, lags, 1.0)
    step, slopes = np.diff(time), np.diff(value) / np.diff(time)
    decay = np.exp(-step[:, None] / tau)
    late = np.zeros((len(time), len(tau)))  # device minus sensor at each reading; equilibrium at the first one
    for k in range(len(step)):  # solution of tau state' = X - state for X linear in the step
        late[k + 1] = (late[k] + slopes[k] * tau) * decay[k] - slopes[k] * tau
    k = np.clip(np.searchsorted(time, at, side="right") - 1, 0, len(step) - 1)
    since, drag = (at - time[k])[:, None], slopes[k][:, None] * tau
    sensor = value[k] + slopes[k] * (at - time[k])
    return np.where(lags[:, None] > 0, sensor + ((late[k] + drag) * np.exp(-since / tau) - drag).T, sensor)


def covered(environment, at, model, lags, warmup, max_gap) -> np.ndarray:
    """times at which X_lag is known for every lag: the window of the readings it needs lies within them and touches no longer gap"""
    time = environment["time"]
    start, stop = (at - max(lags), at - min(lags)) if model == "delay" else (at - warmup * max(lags), at)
    long = np.flatnonzero(np.diff(time) > max_gap * (1 + 1e-9))
    gaps = ((time[long] < stop[:, None]) & (time[long + 1] > start[:, None])).any(1)
    return (start >= time[0]) & (stop <= time[-1]) & ~gaps


def read_lag(doc) -> tuple[str, np.ndarray, bool]:
    _known_keys(doc, ("model", "grid", "fixed"), "lag")
    model, fixed = doc.get("model"), "fixed" in doc
    if model not in ("delay", "first-order") or fixed == ("grid" in doc):
        raise InputError("lag: a model, delay or first-order, and either a grid or a fixed value")
    if fixed and not _number(doc["fixed"]):
        raise InputError("lag.fixed: a finite number is needed")
    grid = np.array([doc["fixed"]], float) if fixed else _vector(doc, "grid", "lag", low=5)
    if (np.diff(grid) <= 0).any():
        raise InputError("lag.grid: must increase")
    if model == "first-order" and grid[0] < 0:
        raise InputError("lag: a time constant is not negative")
    return model, grid, fixed


# ------------------------------------------------------------------------------------------------------------ fit
def solve(x, others, value, sigma) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """weighted least squares for each row of x, with the other columns of the design: parameters, covariances, chi-squares"""
    design = np.concatenate([np.broadcast_to(others[None, :, :1], (*x.shape, 1)), x[:, :, None], np.broadcast_to(others[None, :, 1:], (*x.shape, others.shape[1] - 1))], axis=2)
    scaled, target = design / sigma[:, None], value / sigma
    size = np.sqrt((scaled ** 2).sum(1))
    size = np.where(size > 0, size, 1.0)
    u, s, vt = np.linalg.svd(scaled / size[:, None, :], full_matrices=False)
    if (s[:, -1] < 1e-7 * s[:, 0]).any():
        raise Refusal("the coefficient is not determined: for some lag the variable is constant, or a straight line in time with a time term")
    root = np.swapaxes(vt, 1, 2) / s[:, None, :] / size[:, :, None]
    parameters = np.einsum("kij,klj,l->ki", root, u, target)
    return parameters, root @ np.swapaxes(root, 1, 2), ((target - np.einsum("kli,ki->kl", scaled, parameters)) ** 2).sum(1)


def crossing(grid, rise, best, limit, step) -> tuple[float, bool]:
    """where the profile first exceeds the limit on one side of the best lag; the edge of the grid if it does not"""
    k = best
    while 0 <= k + step < len(grid):
        if rise[k + step] > limit:
            part = (limit - rise[k]) / (rise[k + step] - rise[k])
            return float(grid[k] + part * (grid[k + step] - grid[k])), False
        k += step
    return float(grid[k]), True


def usual_spacing(time) -> float:
    """half of the time lies in intervals of at least this length; unlike the median interval, it is not lowered by readings in pairs"""
    step = np.sort(np.diff(time))
    return float(step[np.searchsorted(np.cumsum(step), step.sum() / 2)])


def thinned(time, max_gap) -> list[np.ndarray]:
    """two selections of readings: steps of at least twice the longest interval in them, and the readings nearest to the middle of these
    steps, so that the two never agree. Readings closer than 0.6 of the usual spacing count as one: bursts do not hide it. Ends of gaps are kept"""
    step = np.diff(time)
    trusted = step <= max_gap * (1 + 1e-9)
    close = 0.6 * usual_spacing(np.r_[0, np.cumsum(step[trusted])]) if trusted.any() else 0.0
    ends = np.flatnonzero(~trusted)
    selections = [[], []]
    for first, last in zip(np.r_[0, ends + 1], np.r_[ends, len(time) - 1]):
        single = [first]
        for k in range(first + 1, last + 1):
            if time[k] - time[single[-1]] >= close * (1 - 1e-9):
                single.append(k)
        at, kept, longest = time[single], [0], 0.0
        for k in range(1, len(at)):
            longest = max(longest, at[k] - at[k - 1])
            if at[k] - at[kept[-1]] >= 2 * longest * (1 - 1e-9):
                kept.append(k)
                longest = 0.0
        inner = [a + 1 + int(np.abs(at[a + 1:b] - (at[a] + at[b]) / 2).argmin()) for a, b in zip(kept, [*kept[1:], len(at) - 1]) if b - a > 1]
        for selection, chosen in zip(selections, (kept, inner)):
            selection.extend([first, *(single[k] for k in chosen), last])
    return [np.unique(selection) for selection in selections]


def interpolation_changes(environment, at, model, lag, max_gap) -> np.ndarray:
    """changes of X_lag at the times at when the readings are thinned (rows: the two selections)"""
    full = lagged(environment, at, model, [lag])[0]
    return np.stack([lagged({key: environment[key][kept] for key in ("time", "value")}, at, model, [lag])[0] - full for kept in thinned(environment["time"], max_gap)])


def freed(rows, others, sigma) -> np.ndarray:
    """rows in units of sigma, without their part along the other columns of the design"""
    base = np.linalg.qr(others / sigma[:, None])[0]
    return rows / sigma - (rows / sigma) @ base @ base.T


def no_dependence(x, others, sigma, gain) -> float:
    """p-value of the largest gain in chi-square over the lags (rows of x) without a dependence: upper bound of Davies, from the length
    of the path of the normalized variable as the lag changes"""
    rows = freed(x, others, sigma)
    rows = rows / np.linalg.norm(rows, axis=1, keepdims=True)
    path = np.arccos(np.clip((rows[1:] * rows[:-1]).sum(1), -1, 1)).sum()
    return min(1.0, float(stats.chi2.sf(gain, 1) + path / math.pi * math.exp(-gain / 2)))


def error_per_change(time, max_gap) -> np.ndarray:
    """mean error of the readings joined by straight lines, relative to its increase in each thinned selection, for a smooth variable:
    the error in an interval d is proportional to d^2, its share of the time to d"""
    step = np.diff(time)
    trusted = step <= max_gap * (1 + 1e-9)
    whole, gaps = (step[trusted] ** 3).sum(), (step[~trusted] ** 3).sum()
    return np.array([whole / max((np.diff(time[kept]) ** 3).sum() - gaps - whole, whole) for kept in thinned(time, max_gap)])


def interpolation_bias(changes, others, sigma, coefficient) -> float:
    """estimated size of the bias of the coefficient, in standard errors, from joining the readings by straight lines"""
    return float(abs(coefficient) * np.linalg.norm(freed(changes, others, sigma), axis=1).max())


def fit(doc) -> tuple[dict, list[str], dict]:
    _known_keys(doc, FIT_KEYS, "input")
    response, environment = read_both(doc, True)
    model, grid, fixed = read_lag(doc.get("lag"))
    time_term, inflate, level = doc.get("time_term"), doc.get("inflate", False), doc.get("confidence_level", 0.6827)
    if not isinstance(time_term, bool) or not isinstance(inflate, bool):
        raise InputError("time_term (always) and inflate (if given): true or false")
    if not _number(level) or not 0 < level < 1:
        raise InputError("confidence_level: a number between 0 and 1")
    given = doc.get("thresholds", {})
    _known_keys(given, tuple(THRESHOLDS), "thresholds")
    if not all(_number(v) and v >= 0 for v in given.values()):
        raise InputError("thresholds: numbers of at least 0")
    limits = {**THRESHOLDS, **given}

    max_gap = environment.get("max_gap", limits["max_gap_spacings"] * usual_spacing(environment["time"]))
    used = covered(environment, response["time"], model, grid, limits["warmup_time_constants"], max_gap)
    time, value, sigma = (response[key][used] for key in ("time", "value", "sigma"))
    count = 2 + time_term
    if len(time) < count + 2:
        raise InputError(f"only {len(time)} points of the response have readings for every lag of the grid"
                         + (" after the warm-up" if model == "first-order" else "") + f"; at least {count + 2} are needed. "
                         f"Readings more than {max_gap:g} apart count as a gap; environment.max_gap changes this limit")
    warnings = []
    if not used.all():
        warnings.append(f"{int((~used).sum())} of {len(used)} points are left out: no readings for every lag, or a gap in them longer than {max_gap:g}" + (", or warm-up" if model == "first-order" else ""))
    x = lagged(environment, time, model, grid)
    between = np.interp(np.arange(4 * len(grid) - 3) / 4, np.arange(len(grid)), grid)  # for the path of the variable between the lags given
    reference = doc.get("reference", float(np.mean(x)))
    if not _number(reference):
        raise InputError("reference: a number")
    middle = float(time.mean())

    others = np.stack([np.ones(len(time)), *([time - middle] if time_term else [])], axis=1)
    parameters, covariances, chi2 = solve(x - reference, others, value, sigma)
    rise = chi2 - chi2.min()
    if not fixed and rise.max() < limits["flat_profile_delta"]:
        raise Refusal(f"the lag is not identifiable: over the whole grid chi-square changes by {rise.max():.2g} only, less than {limits['flat_profile_delta']:g}. "
                      "The variable must change on time scales comparable to the lag; a constant or a linear ramp does not show it")
    limit = float(stats.chi2.isf(1 - level, 1))
    for _ in range(0 if fixed else ROUNDS):  # finer lags between the grid points around the minimum, until the interval has enough of them
        best = int(chi2.argmin())
        inside = np.flatnonzero(chi2 - chi2[best] <= limit)
        if len(inside) >= WITHIN:
            break
        low, high = max(inside[0] - 1, 0), min(inside[-1] + 1, len(grid) - 1)
        finer = np.setdiff1d(np.linspace(grid[low], grid[high], 2 * WITHIN), grid)
        more = lagged(environment, time, model, finer)
        order = np.argsort(np.concatenate([grid, finer]))
        grid, x, parameters, covariances, chi2 = (np.concatenate(pair)[order] for pair in zip(
            (grid, x, parameters, covariances, chi2), (finer, more, *solve(more - reference, others, value, sigma))))
    best = int(chi2.argmin())
    rise = chi2 - chi2[best]
    least = float(chi2[best])
    freedom = len(time) - count - (not fixed)
    p_value = float(stats.chi2.sf(least, freedom))
    residual = value - parameters[best] @ np.stack([others[:, 0], x[best] - reference, *others[:, 1:].T])
    r = float(lag1((residual / sigma).tolist())["r1"])
    factor = (1 + r) / (1 - r) if inflate and r > 0 else 1.0
    limit *= factor
    without = value / sigma - others / sigma[:, None] @ np.linalg.lstsq(others / sigma[:, None], value / sigma, rcond=None)[0]
    gain = float((without ** 2).sum()) - least
    chance = no_dependence(lagged(environment, time, model, between), others, sigma, gain / factor)
    if not fixed and chance > limits["max_no_dependence_p_value"]:
        raise Refusal(f"no significant dependence: p-value {chance:.2g} for none, with the search over the lags, above {limits['max_no_dependence_p_value']:g}. "
                      "The lag cannot be determined from these data; for a limit on the coefficient give a lag known from elsewhere as fixed")
    bias = interpolation_bias(interpolation_changes(environment, time, model, grid[best], max_gap) * error_per_change(environment["time"], max_gap)[:, None], others, sigma, parameters[best, 1]) / math.sqrt(factor)
    inside = np.flatnonzero(rise <= limit)
    half = np.sqrt(covariances[inside, 1, 1] * (limit - rise[inside]))
    slopes = parameters[inside, 1]
    interval = [float((slopes - half).min()), float((slopes + half).max())]

    reasons = []
    if p_value < limits["min_p_value"]:
        reasons.append(f"chi-square p-value {p_value:.2g} below {limits['min_p_value']:g}")
    if r > limits["max_autocorrelation"]:
        reasons.append(f"lag-1 autocorrelation of the residuals {r:.2f} above {limits['max_autocorrelation']:g}" + (" (intervals inflated)" if inflate else ""))
    if bias > limits["max_interpolation_bias"] or len(environment["time"]) < 5:
        reasons.append(f"too few readings of the variable, or rounded or noisy ones: the coefficient may be displaced by about {bias:.1f} standard errors")
    if reasons:
        warnings.append("intervals flagged: " + "; ".join(reasons))
    lag_interval = None
    if not fixed:
        (low, cut_low), (high, cut_high) = crossing(grid, rise, best, limit, -1), crossing(grid, rise, best, limit, 1)
        lag_interval = {"interval": [low, high], "cut_by_grid": [cut_low, cut_high]}
        if best in (0, len(grid) - 1) and not (model == "first-order" and grid[best] == 0):
            warnings.append("the best lag is at the edge of the grid: extend the grid; the coefficient belongs to a lag that may be wrong")
        elif cut_low and not (model == "first-order" and grid[0] == 0) or cut_high:
            warnings.append("an edge of the grid cuts the interval of the lag, and with it that of the coefficient: extend the grid")
        if (np.diff(inside) > 1).any():
            warnings.append("the profile has more than one minimum within the limit; the interval of the lag is the part around the best one")
    spread = x[best].std() * time.std()
    correlation = float(((x[best] - x[best].mean()) * (time - middle)).mean() / spread) if spread > 0 else 0.0
    if abs(correlation) > limits["max_time_correlation"] and not time_term:
        warnings.append(f"the variable is correlated with time ({correlation:.2f}) and there is no time term: the coefficient is confounded with every other drift")
    names = ["value_at_reference", "coefficient", *(["time_slope"] if time_term else [])]
    result = {"command": "fit", "response": {key: response[key] for key in ("name", "unit")}, "environment": {key: environment[key] for key in ("name", "unit")},
              "time_unit": doc["time_unit"], "model": model, "lag": {"value": grid[best], "fixed": fixed}, "reference": reference, "time_reference": middle,
              "time_term": time_term, "parameters": dict(zip(names, parameters[best])), "covariance": {"order": names, "matrix": covariances[best], "condition": "at the best lag"},
              "intervals": {"confidence_level": level, "sidedness": "central", "delta_chi_square": limit, "inflation_of_variance": factor, "flagged": bool(reasons), "reasons": reasons,
                            "coefficient": {"interval": interval, "method": "conditional on the fixed lag" if fixed else "profiled over the lag"}, "lag": lag_interval},
              "goodness_of_fit": {"chi_square": least, "degrees_of_freedom": freedom, "p_value": p_value},
              "dependence": {"chi_square_gain": gain, "p_value_of_none": chance, "method": "one lag" if fixed else "bound of Davies for the search over the lags"},
              "readings": {"usual_spacing": usual_spacing(environment["time"]), "max_gap": max_gap,
                           "interpolation_bias_in_standard_errors": bias}, "residual_autocorrelation": r,
              "correlation_with_time": correlation, "validity_range": [x[best].min(), x[best].max()], "time_range": [time[0], time[-1]],
              "points": {"used": len(time), "left_out": int((~used).sum())}, "confidence_level": level, "inflate": inflate, "thresholds": limits,
              "profile": [{"lag": grid[k], "chi_square": chi2[k], "coefficient": parameters[k, 1], "sigma": math.sqrt(covariances[k, 1, 1])} for k in range(len(grid))]}
    return result, warnings, {"time": time, "residual": residual, "error": sigma}


# ---------------------------------------------------------------------------------------------------------- apply
def apply(doc, fitted) -> tuple[dict, list[str], dict]:
    _known_keys(doc, APPLY_KEYS, "input")
    response, environment = read_both(doc, False)
    if not isinstance(fitted, dict) or fitted.get("command") != "fit" or fitted.get("status") != "ok":
        raise InputError("--fit: the output of a successful fit is needed")
    try:
        for name, series in (("response", response), ("environment", environment)):
            if any(fitted[name][key] != series[key] for key in ("name", "unit")):
                raise InputError(f"{name}: name or unit differs from the fit ({fitted[name]['name']}, {fitted[name]['unit']}); nothing is converted")
        if fitted["time_unit"] != doc["time_unit"]:
            raise InputError(f"time_unit: the fit has {fitted['time_unit']}; nothing is converted")
        model, lag, reference, limit = fitted["model"], float(fitted["lag"]["value"]), float(fitted["reference"]), float(fitted["intervals"]["delta_chi_square"])
        low, high = map(float, fitted["validity_range"])
        warmup, slope, base = float(fitted["thresholds"]["warmup_time_constants"]), float(fitted["parameters"]["coefficient"]), float(fitted["parameters"]["value_at_reference"])
        drift = float(fitted["parameters"].get("time_slope", 0.0))
        least = min(float(row["chi_square"]) for row in fitted["profile"])
        accepted = [(float(row["lag"]), float(row["coefficient"]), float(row["sigma"]) * math.sqrt(max(0.0, limit - float(row["chi_square"]) + least)))
                    for row in fitted["profile"] if float(row["chi_square"]) - least <= limit]
        level, max_gap = float(fitted["confidence_level"]), environment.get("max_gap", float(fitted["readings"]["max_gap"]))
        time_low, time_high, middle = (float(v) for v in (*fitted["time_range"], fitted["time_reference"]))
    except (KeyError, TypeError, AttributeError) as exc:
        raise InputError(f"--fit: not a complete output of fit ({exc!r})") from None
    time, value = response["time"], response["value"]
    known = covered(environment, time, model, [row[0] for row in accepted], warmup, max_gap)
    x = np.full(len(time), np.nan)
    x[known] = lagged(environment, time[known], model, [lag])[0]
    slack = 1e-9 * max(abs(low), abs(high), high - low)
    valid = known & (x >= low - slack) & (x <= high + slack)
    correction = slope * (x - reference)
    edges, error = np.full((2, len(time)), np.nan), np.zeros(len(time))
    if known.any():
        shifts = [(b + side * half) * (lagged(environment, time[known], model, [tau])[0] - reference) for tau, b, half in accepted for side in (-1, 1)]
        error[known] = abs(slope) * np.abs(interpolation_changes(environment, time[known], model, lag, max_gap)).max(0) / 2
        edges[:, known] = np.min(shifts, axis=0) - error[known], np.max(shifts, axis=0) + error[known]
    flags = np.where(~known, "no readings for the lag", np.where(valid, "", "outside the validity range"))
    rows = [{"time": time[i], "value": value[i], "x_lag": x[i] if known[i] else None, "corrected": value[i] - correction[i] if valid[i] else None,
             "correction": correction[i] if valid[i] else None, "correction_interval": edges[:, i] if valid[i] else None, "interpolation_error": error[i] if valid[i] else None, "flag": str(flags[i]) or None}
            for i in range(len(time))]
    warnings = []
    if not valid.all():
        warnings.append(f"{int((~valid).sum())} of {len(time)} points get no corrected value (see their flags): the coefficient was measured for "
                        f"{fitted['environment']['name']} from {low:g} to {high:g} {fitted['environment']['unit']}")
    if (~known).any():
        warnings.append(f"{int((~known).sum())} points have no readings for their lag: outside the readings, or at a gap in them longer than {max_gap:g} (environment.max_gap)")
    large = valid & (error > (np.median((edges[1] - edges[0])[valid] / 2 - error[valid]) if valid.any() else 0))
    if large.sum() > 0.01 * valid.sum() or len(environment["time"]) < 5:
        warnings.append(f"too few readings of the variable, or rounded or noisy ones: for {int(large.sum())} points the error of joining them is larger than the usual uncertainty of "
                        "the correction, and the correction interval may still be too short" + (", and fewer than 5 readings cannot be tested" if len(environment["time"]) < 5 else ""))
    if fitted["intervals"].get("flagged"):
        warnings.append("the intervals of the fit are flagged: " + "; ".join(map(str, fitted["intervals"].get("reasons", []))))
    if drift and ((time < time_low) | (time > time_high)).any():
        warnings.append("the fit has a time term, and some times are outside its range: the drift is not removed from the corrected values, and the "
                        "residuals of these times are left out")
    keep = valid & ((time >= time_low) & (time <= time_high) if drift else True)
    residual = value - correction - base - drift * (time - middle)
    kept = residual[keep]
    result = {"command": "apply", "model": model, "lag": lag, "reference": reference, "validity_range": [low, high], "confidence_level": level, "max_gap": max_gap,
              "series": rows, "corrected_points": int(valid.sum()), "flagged_points": int((~valid).sum()),
              "residuals": {"points": len(kept), "mean": kept.mean() if len(kept) else None, "standard_deviation": kept.std(ddof=1) if len(kept) > 1 else None,
                            "note": "value - correction - value_at_reference" + (" - time term" if drift else "")}}
    return result, warnings, {"time": time[keep], "residual": kept, "error": response["sigma"][keep] if "sigma" in response else None}


# ------------------------------------------------------------------------------------------------ command line
def _plain(x):
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_plain(v) for v in x]
    if isinstance(x, np.generic):
        return x.item()
    return x


def read_json(path) -> tuple[object, str]:
    try:
        raw = path.read_bytes()
        return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, RecursionError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from None


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("fit", "apply"):
        p = sub.add_parser(name, help={"fit": "measure the dependence", "apply": "correct a series with a fit"}[name])
        if name == "apply":
            p.add_argument("--fit", type=Path, required=True, help="output of fit")
        p.add_argument("--input", type=Path, required=True, help="JSON file described above")
        p.add_argument("--residuals", type=Path, help="CSV file to write: time, residual, error")
        add_status_argument(p)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    head = {"status": "ok", "status_label": args.status, "label": LABEL, "inputs": {"input": str(args.input)}}
    try:
        doc, head["inputs"]["input_sha256"] = read_json(args.input)
        if args.command == "fit":
            with np.errstate(all="ignore"):  # a result that is not finite is rejected below
                result, warnings, series = fit(doc)
            defaults = {key: _plain(result[key]) for key in ("reference", "confidence_level", "inflate") if key not in doc}
            defaults["thresholds"] = {key: v for key, v in THRESHOLDS.items() if key not in doc.get("thresholds", {})}
        else:
            head["inputs"]["fit"] = str(args.fit)
            fitted, head["inputs"]["fit_sha256"] = read_json(args.fit)
            with np.errstate(all="ignore"):
                result, warnings, series = apply(doc, fitted)
            defaults = {}
        if "--status" not in given:
            defaults["status"] = args.status
        text = json.dumps({**head, "defaults_used": defaults, "warnings": warnings, **_plain(result)}, indent=1, allow_nan=False)
        if args.residuals:
            if series["error"] is None:
                raise InputError("--residuals: response.sigma is needed for the column error")
            lines = [",".join(series)] + [",".join(map(repr, map(float, row))) for row in zip(*series.values())]
            try:
                args.residuals.write_text("\n".join(lines) + "\n", encoding="utf-8")
            except OSError as exc:
                raise InputError(f"cannot write {args.residuals}: {exc}") from None
    except (InputError, Refusal, ArithmeticError, ValueError) as exc:
        head.update(status="refused" if isinstance(exc, Refusal) else "rejected", error=str(exc))
        text = json.dumps(head, indent=1)
    print(text)
    return exit_code(head["status"])


if __name__ == "__main__":
    sys.exit(main())
