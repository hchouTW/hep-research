#!/usr/bin/env python3
"""Checks and small calculations for a detector measured in a particle beam.

Purpose: the numbers behind <plugin root>/skills/hep-detector/references/beam-test-measurements.md: pointing
resolution, separation of scattering, removal of the beam spread, event matching, response to ions, tracks per scan
point, and efficiency with random coincidences. Synthetic example: assets/beam-test-checks.example.json.

Run: beam_test_checks.py COMMAND --input FILE.json [--seed N] [--status LABEL]
FILE holds the command's object, or an object with one entry per command. Lengths along the beam in mm, resolutions
and widths in um for `pointing`, momentum in GeV/c; other widths and signals in any one unit, kept in the output.

Commands:
- pointing: momentum_gev, beta or mass_gev, charge (default 1), planes [{z_mm, resolution_um, x_over_x0}], dut {z_mm,
  x_over_x0, resolution_um?}, passive? [{z_mm, x_over_x0}]. Straight-line fit with weights 1/sigma^2; its error at the
  device from the plane resolutions and from a kink at every element. Highland angle of the summed material, shared in
  proportion to x/X0 (the logarithm uses the sum). Unbiased residual: device left out; biased: device in the fit.
  sigma_point_optimal_um is the same error for a fit with the full scattering covariance; use the value of your fit.
- momentum-scan: points [{momentum_gev, beta or mass_gev, sigma, u_sigma}]. Weighted fit sigma^2 = A + B/(p beta)^2.
  A holds the intrinsic terms of the device and of the reference planes; the scan does not separate them.
- dut-resolution: sigma_residual, u_residual, sigma_point, u_point (unbiased residuals), and
- beam-spread: sigma_measured, u_measured, sigma_beam, u_beam, gaussian (true or false): difference of squares d with
  first-order error s_d. The one-sided upper limit (confidence_level, default 0.95) is computed in every run from
  one-sided limits of the two widths, T_U = T/(1 - z u_T/T) and B_L = B/(1 + z u_B/B):
  max(d + sqrt((T_U^2 - T^2)^2 + (B^2 - B_L^2)^2), 0). When d <= 0 only the limit is given.
- sync: two streams [{name, trigger and/or timestamp, observable}], counter_bits (with trigger), time_window (with
  timestamp), segment_length, false_alarm_rate, max_gap? (largest accepted step of the trigger number, default half
  the counter period), max_offset? (largest offset tried, default 10). Events are matched by unwrapped trigger number, else by time. In each
  segment of matched events the correlation of the two observables (values beyond 5 robust standard deviations are
  clipped) is compared with the reference (reference_correlation, else the first reference_segments segments, which
  must be synchronized) by a one-sided test on Fisher's z, with Holm's correction over segments. The variance of z
  comes from the influence function in the reference segments and is at least the Gaussian one, because the Gaussian
  value alone gives false alarms for other beam profiles. The rate holds for a stable spread of the observable: a
  narrowing beam lowers the correlation and looks like a loss (a changing spread gives a warning). detection_power is
  the smallest probability to flag one uncorrelated segment: warning below 0.9, refused below 0.5 (conventions).
  A flagged stretch is repaired by a constant offset in the second stream's own rows if it then passes and the moved pairs
  favour a correlation over none by a likelihood ratio above 2 max_offset events/false_alarm_rate, else excluded.
  A slip in the first stream is not repaired when triggers are missing: swap the streams. The observables must be
  independent from event to event: with a slow drift a repair can take a wrong offset, often max_offset. If the range
  of one repair lies inside that of another, the inner one holds there.
  offset_rows = o: the event matched to row j belongs to row j + o. from_event_range holds the start with about 95 %.
- charge-scale: model (linear: S = a Z^2; quenching: S = a Z^2/(1 + c Z^2)), groups [{Z, signals}] with Z from
  detectors independent of the device, peak (median or mean), resamples, evaluate_z? (inside the measured range).
  For the median, digitized signals need signal_step (the ADC step, or the rounding of stored values, in the unit of
  the signals; with channel gains the nominal one): they are spread uniformly over one step before the bootstrap. The
  step is not guessed. Without it, signals that share values are refused (one value at an end, such as an overflow bin
  or zeros, does not count), but ADC counts with an event-by-event correction (common mode) or many slightly different
  channel gains share none: they are not recognized, and the intervals are then too short. So every median without
  signal_step carries a warning. Peaks so narrow that rounding can shift the median by more than its error,
  step^3/(64 width^2), are refused. A step that is too small is not always noticed, whatever the factor, above all in
  small samples; below about 50 events a correct step is sometimes refused as too small. peak: mean takes no step and
  needs a spread of at least half a step.
- plan: efficiency, half_width, confidence_level, probability, search_limit, fractions? {name: value},
  demonstrate? {efficiency, alpha}. Smallest n from which the Clopper-Pearson half-width stays <= half_width with the
  declared probability up to search_limit (exact binomial sums; no monotonic behaviour assumed).
- efficiency: on_track_hits, on_track_windows, off_track_hits, off_track_windows (one independent off-track window per
  event) or random_probability (known), confidence_level, clustered? (true if the counts are: refused). (e - p)/(1 - p), valid when any hit in the window counts and
  random hits are independent of the true one. Interval: Clopper-Pearson for e and p, each at half the error
  probability, combined at their worst corners (conservative); with p known, the image of the interval of e.

Output JSON: status (ok, refused, rejected), status_label, inputs, defaults_used, warnings, result fields.
Exit codes: 0 ok; 1 refused (signals too coarse for a median, nothing to correlate, too little power to see a loss, extrapolation in Z, target beyond the search limit, clustered counts,
random probability not below 1); 2 bad input. Needs NumPy and SciPy.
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
import functools
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from scipy import optimize, special, stats

PLUGIN = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(PLUGIN))
from core.stats import multiplicity, resample, tail_estimation  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[General method]"
HIGHLAND_GEV, HIGHLAND_RANGE = 0.0136, (1e-3, 100.0)  # the range is an operating guard, as in multiple_scattering.py
SMALL_ANGLE_RAD = 0.1        # convention: above it the small-angle, straight-line treatment is flagged
SUBTRACTED_FRACTION = 0.5    # convention of the reference page: above it the difference of squares is flagged
RELATIVE_ERROR = 0.1         # convention: above it the first-order propagation is flagged
POWER_WARN, POWER_MIN = 0.9, 0.5  # conventions of sync: probability to flag one uncorrelated segment
UNRELATED = 0.01            # sync: share of unrelated pairs allowed inside a stretch that is repaired
TIED = 0.05                 # charge-scale: share of repeated values up to which gaps can arise by chance
DENSE = 1.25                # charge-scale: largest typical gap of the values, in errors of the median
SHARED = 0.25               # charge-scale: mean number of other events with the same value; above it a step is needed
BETA_FLOOR = 0.95            # convention: below it the momentum dependence of the logarithm is flagged


class InputError(ValueError):
    """unusable input: exit 2"""


class Refused(ValueError):
    """usable input, no valid result: exit 1"""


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


def _numbers(doc, key, low=1) -> np.ndarray:
    x = _list(doc, key, low)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in x):
        raise InputError(f"{key}: every entry must be a finite number")
    return np.array(x, float)


def _all_finite(x) -> bool:
    if isinstance(x, dict):
        return all(map(_all_finite, x.values()))
    if isinstance(x, (list, tuple)):
        return all(map(_all_finite, x))
    return not isinstance(x, float) or math.isfinite(x)


def _beta(doc, p) -> float:
    if ("beta" in doc) == ("mass_gev" in doc):
        raise InputError("give exactly one of beta and mass_gev")
    if "beta" in doc:
        return _num(doc, "beta", low=0, high=1) or _num(doc, "beta", low=0, strict=True)
    return p / math.hypot(p, _num(doc, "mass_gev", low=0))


# ----------------------------------------------------------------------------------------------------- pointing
def highland(p, beta, x_over_x0, charge) -> float:
    """RMS projected scattering angle (rad)."""
    if x_over_x0 == 0:
        return 0.0
    log = 1 + 0.038 * math.log(x_over_x0 * charge ** 2 / beta ** 2)
    return HIGHLAND_GEV * charge / (beta * p) * math.sqrt(x_over_x0) * max(log, 0.0)


def _fit_row(z, sigma, z0) -> np.ndarray:
    """weights c with prediction(z0) = sum c_i y_i of the straight-line fit with weights 1/sigma^2"""
    w = 1 / sigma ** 2
    mean = float((w * z).sum() / w.sum())
    var = float((w * (z - mean) ** 2).sum())
    if not var > 0:
        raise InputError("planes: at least two different positions are needed")
    return w / w.sum() + w * (z - mean) * (z0 - mean) / var


def _optimal_error(z, sigma, zd, kinks) -> float:
    """error (um) of the best linear prediction at zd with the scattering covariance; position and slope free.
    kinks: (z, variance of the angle) per element"""
    lever = np.array([[max(v - zk, 0.0) * 1000.0 for v in (*z, zd)] for zk, _ in kinks])
    joint = (lever * np.array([v for _, v in kinks])[:, None]).T @ lever
    c, inv = joint[:-1, -1], np.linalg.inv(joint[:-1, :-1] + np.diag(sigma ** 2))
    span = float(np.ptp(z))
    a, ad = np.column_stack([np.ones_like(z), (z - zd) / span]), np.array([1.0, 0.0])
    weights = inv @ (c + a @ np.linalg.solve(a.T @ inv @ a, ad - a.T @ inv @ c))
    var = joint[-1, -1] - 2 * weights @ c + weights @ joint[:-1, :-1] @ weights + (weights ** 2 * sigma ** 2).sum()
    return math.sqrt(max(float(var), 0.0))


def pointing(doc):
    warnings = []
    p = _num(doc, "momentum_gev", low=0, strict=True)
    beta, charge = _beta(doc, p), _int(doc, "charge", 1, low=1)
    planes, dut = _list(doc, "planes", 2), doc.get("dut")
    if not isinstance(dut, dict):
        raise InputError("dut: an object is needed")
    z = np.array([_num(e, "z_mm") for e in planes])
    sigma = np.array([_num(e, "resolution_um", low=0, strict=True) for e in planes])
    zd = _num(dut, "z_mm")
    material = [(_num(e, "z_mm"), _num(e, "x_over_x0", low=0)) for e in [*planes, dut, *(doc.get("passive") or [])]]
    total = math.fsum(x for _, x in material)
    theta0 = highland(p, beta, total, charge)
    row = _fit_row(z, sigma, zd)

    def scatter(coef, zs):
        """variance (um^2) of sum coef_i y_i from independent kinks at every element"""
        out = 0.0
        for zk, x in material:
            lever = float((coef * np.clip(zs - zk, 0, None)).sum()) * 1000.0
            out += (theta0 ** 2 * x / total if total else 0.0) * lever ** 2
        return out

    # error of the prediction: fit minus true position at the device (its own coefficient is -1, without hit noise)
    zs = np.append(z, zd)
    hits = float((row ** 2 * sigma ** 2).sum())
    kinks = scatter(np.append(row, -1.0), zs)
    out = {"sigma_point_um": math.sqrt(hits + kinks), "sigma_point_without_scattering_um": math.sqrt(hits),
           "scattering_part_um": math.sqrt(kinks), "total_x_over_x0": total, "scattering_angle_rad": theta0,
           "beta": beta, "unbiased_residual_um": None, "biased_residual_um": None,
           "track_model": "straight line, weights 1/sigma^2, scattering not in the fit",
           "sigma_point_optimal_um": _optimal_error(z, sigma, zd, [(zk, theta0 ** 2 * x / total if total else 0.0)
                                                                   for zk, x in material])}
    if out["sigma_point_um"] > 1.1 * out["sigma_point_optimal_um"]:
        warnings.append("scattering matters: sigma_point_um holds for a straight-line fit without scattering; for a fit "
                        "that contains it use sigma_point_optimal_um")
    if "resolution_um" in dut:
        sd = _num(dut, "resolution_um", low=0, strict=True)
        out["unbiased_residual_um"] = math.sqrt(sd ** 2 + hits + kinks)
        sigmas = np.append(sigma, sd)
        coef = -_fit_row(zs, sigmas, zd)
        coef[-1] += 1.0
        out["biased_residual_um"] = math.sqrt(float((coef ** 2 * sigmas ** 2).sum()) + scatter(coef, zs))
    inside = None if total == 0 else HIGHLAND_RANGE[0] <= total <= HIGHLAND_RANGE[1]
    out["highland_validity"] = {"range_x_over_x0": list(HIGHLAND_RANGE), "inside": inside}
    if inside is False:
        warnings.append(f"total x/X0 = {total:g} is outside the range kept for the Highland formula")
    if theta0 > SMALL_ANGLE_RAD:
        warnings.append(f"scattering angle {theta0:.3g} rad: outside the small-angle treatment used here")
    return out, warnings


# ------------------------------------------------------------------------------------------------ momentum scan
def momentum_scan(doc):
    warnings, xs, ys, us = [], [], [], []
    for e in _list(doc, "points", 3):
        p = _num(e, "momentum_gev", low=0, strict=True)
        beta = _beta(e, p)
        if beta < BETA_FLOOR:
            warnings.append(f"beta = {beta:.3f} at {p:g} GeV/c: the scattering logarithm depends on beta, B is not constant")
        s, u = _num(e, "sigma", low=0, strict=True), _num(e, "u_sigma", low=0, strict=True)
        xs.append(1 / (p * beta) ** 2)
        ys.append(s * s)
        us.append(2 * s * u)
    if len({round(x, 12) for x in xs}) < 3:
        raise InputError("points: at least three different values of p beta are needed")
    if max(xs) < 1.44 * min(xs):
        warnings.append("the values of p beta differ by less than 20 %: A and B are hardly separated")
    x, y, w = np.array(xs), np.array(ys), 1 / np.array(us)
    scale = float(x.max())
    a = np.column_stack([np.ones_like(x), x / scale]) * w[:, None]
    cov = np.linalg.inv(a.T @ a)
    par = cov @ (a.T @ (y * w))
    chi2 = float((((y - par[0] - par[1] * x / scale) * w) ** 2).sum())
    out = {"A": float(par[0]), "u_A": math.sqrt(cov[0, 0]), "B": float(par[1]) / scale,
           "u_B": math.sqrt(cov[1, 1]) / scale, "cov_AB": float(cov[0, 1]) / scale, "chi2": chi2, "ndf": len(x) - 2,
           "p_value": float(stats.chi2.sf(chi2, len(x) - 2)), "flags": []}
    for name in ("A", "B"):
        if out[name] < 0:
            out["flags"].append(f"{name}_negative")
            far = out[name] < -2 * out[f"u_{name}"]
            warnings.append(f"{name} is negative by " + ("more than two of its errors: wrong model or underestimated errors"
                            if far else "less than two of its errors: compatible with zero") + "; the value is not cut to 0")
    return out, warnings


# ----------------------------------------------------------------------------------------- difference of squares
def subtract(total, u_total, part, u_part, cl) -> dict:
    d = total ** 2 - part ** 2
    ud = math.hypot(2 * total * u_total, 2 * part * u_part)
    q = float(special.ndtri(cl))
    if q * u_total >= total:
        raise Refused("the measured width is known too poorly for an upper limit at this level")
    up, down = total / (1 - q * u_total / total), part ** 2 / (part + q * u_part) if part > 0 else 0.0
    limit = max(d + math.hypot(up ** 2 - total ** 2, part ** 2 - down ** 2), 0.0)
    return {"difference_of_squares": d, "u_difference": ud, "sigma": math.sqrt(d) if d > 0 else None,
            "u_sigma": ud / (2 * math.sqrt(d)) if d > 0 else None, "upper_limit_squared": limit,
            "upper_limit_sigma": math.sqrt(limit), "at_boundary": limit == 0.0, "confidence_level": cl,
            "sidedness": "one-sided upper", "method": "one-sided limits of the two widths combined for the difference of squares, bounded at 0",
            "subtracted_fraction": part ** 2 / total ** 2,
            "result_kind": "central_value_and_upper_limit" if d > 0 else "upper_limit"}


def _subtraction(doc, total_keys, part_keys, name):
    total, u_total = _num(doc, total_keys[0], low=0, strict=True), _num(doc, total_keys[1], low=0)
    part, u_part = _num(doc, part_keys[0], low=0), _num(doc, part_keys[1], low=0)
    out = subtract(total, u_total, part, u_part, _num(doc, "confidence_level", 0.95, 0.5, 1.0, True))
    warnings = []
    if out["difference_of_squares"] <= 0:
        warnings.append(f"the {name} is not smaller than the measured width: only the upper limit is given")
    elif out["subtracted_fraction"] > SUBTRACTED_FRACTION:
        warnings.append(f"the {name} is a fraction {out['subtracted_fraction']:.2f} of the measured variance: the "
                        "difference is unstable, use the upper limit")
    if u_total > RELATIVE_ERROR * total or u_part > RELATIVE_ERROR * part > 0:
        warnings.append("a width is known to worse than 10 %: the first-order error of the difference and u_sigma are approximate (the upper limit is not affected)")
    return out, warnings


def dut_resolution(doc):
    return _subtraction(doc, ("sigma_residual", "u_residual"), ("sigma_point", "u_point"), "pointing resolution")


def beam_spread(doc):
    out, warnings = _subtraction(doc, ("sigma_measured", "u_measured"), ("sigma_beam", "u_beam"), "beam spread")
    if not isinstance(doc.get("gaussian"), bool):
        raise InputError("gaussian: true or false is needed (are both widths those of near-Gaussian distributions?)")
    if not doc["gaussian"]:
        warnings.append("not Gaussian: quadrature holds for full variances only; the beam spectrum must be folded with "
                        "the response model")
    return out, warnings


# ----------------------------------------------------------------------------------------------- synchronization
def unwrap(keys, bits, max_gap, name) -> list[int]:
    """trigger numbers of a counter of `bits` bits made strictly increasing"""
    period, out = 2 ** bits, []
    for i, k in enumerate(keys):
        if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k < period:
            raise InputError(f"{name}: trigger[{i}] = {k!r} is not a {bits}-bit number")
        if not out:
            out.append(k)
            continue
        step = (k - out[-1]) % period
        if step == 0 or step > max_gap:
            raise InputError(f"{name}: trigger[{i}] = {k} repeats or runs backwards within one counter period "
                             f"(step {step}, largest accepted gap {max_gap})")
        out.append(out[-1] + step)
    return out


def match(a, b) -> list[tuple[int, int]]:
    """index pairs of equal unwrapped keys"""
    where = {k: j for j, k in enumerate(b)}
    return [(i, where[k]) for i, k in enumerate(a) if k in where]


def match_time(a, b, window) -> list[tuple[int, int]]:
    """index pairs of times that are each other's nearest within the window"""
    def nearest(x, y):
        j = np.clip(np.searchsorted(y, x), 1, len(y) - 1) if len(y) > 1 else np.zeros(len(x), int)
        return np.where(np.abs(x - y[j - 1]) <= np.abs(x - y[j]), j - 1, j) if len(y) > 1 else j
    ab, ba = nearest(a, b), nearest(b, a)
    return [(i, int(j)) for i, j in enumerate(ab) if ba[j] == i and abs(a[i] - b[j]) <= window]


def shifted(rows, offset, size) -> np.ndarray:
    """rows of the second stream moved by offset; -1 outside the stream"""
    out = rows + offset
    return np.where((out >= 0) & (out < size), out, -1)


def spread_changes(x, segments) -> bool:
    """does the spread of x change between the segments (each segment or a trend, 1 % level)?"""
    if len(segments) < 3:
        return False
    v = np.array([float(np.var(x[s:e])) for s, e in segments])
    if not (v > 0).all():
        return True
    size = np.array([e - s for s, e in segments])
    kurt = float(np.mean([np.mean((x[s:e] - x[s:e].mean()) ** 4) for s, e in segments] / v ** 2))
    err = np.sqrt(max(kurt - 1, 0.1) / size)  # of ln(variance)
    r, step = np.log(v) - np.average(np.log(v), weights=size), np.arange(len(v)) - (len(v) - 1) / 2
    trend = abs(float((r * step).sum())) / math.sqrt(float((step ** 2 * err ** 2).sum()))
    return bool(trend > 2.8 or (np.abs(r / err) > special.ndtri(1 - 0.005 / len(v))).any())


def _scores(x) -> np.ndarray:
    return special.ndtri((stats.rankdata(x) - 0.5) / len(x))


def _clipped(x) -> np.ndarray:
    mid = float(np.median(x))
    scale = 1.4826 * float(np.median(np.abs(x - mid)))
    return np.clip(x, mid - 5 * scale, mid + 5 * scale) if scale > 0 else x


def z_variance(a, b) -> float:
    """n times the variance of Fisher's z from the influence function of the correlation; 1 for Gaussian data"""
    x, y = (a - a.mean()) / (a.std() or 1.0), (b - b.mean()) / (b.std() or 1.0)
    r = float((x * y).mean())
    if 1 - r * r < 1e-9:
        return 1.0
    return max(1.0, float(((x * y - r * (x * x + y * y) / 2) ** 2).mean()) / (1 - r * r) ** 2)


def _fisher(a, b) -> tuple[float, int]:
    ok = ~np.isnan(b)
    n = int(ok.sum())
    if n < 5:
        return 0.0, n
    x, y = a[ok] - a[ok].mean(), b[ok] - b[ok].mean()
    norm = math.sqrt(float((x * x).sum() * (y * y).sum()))
    r = float((x * y).sum()) / norm if norm > 0 else 0.0
    return math.atanh(min(max(r, -1 + 1e-12), 1 - 1e-12)), n


def evidence_needed(reach, events, alpha) -> float:
    """log likelihood ratio a repair must reach: its chance without any correlation is below alpha over all offsets and starts"""
    return math.log(2 * reach * events / alpha)


def random_partner_average(log_ratio, a, b) -> np.ndarray:
    """log of the mean likelihood ratio of each score in a for partners drawn at random from b

    It is 0 for normal scores. An observable with few values has other scores; without this term unrelated pairs would
    count as evidence."""
    grid = np.unique(np.quantile(a, np.linspace(0, 1, 200), method="nearest"))
    partners = np.quantile(b, (np.arange(1000) + 0.5) / 1000, method="nearest")
    return np.interp(a, grid, np.log(np.exp(log_ratio(grid[:, None], partners[None, :])).mean(axis=1)))


def best_stretch(score) -> tuple[float, int, int]:
    """largest sum of consecutive entries, with its start and its end (exclusive)"""
    total = np.concatenate([[0.0], np.cumsum(score)])
    lowest = np.minimum.accumulate(total)
    end = int(np.argmax(total - lowest))
    return float(total[end] - lowest[end]), int(np.argmin(total[:end + 1])), end


def sync(doc, repair=True):
    warnings = []
    two = _list(doc, "streams", 2)
    if len(two) != 2 or not all(isinstance(s, dict) for s in two):
        raise InputError("streams: exactly two are compared")
    names = [str(s.get("name", f"stream{i}")) for i, s in enumerate(two)]
    obs = [_numbers(s, "observable", 20) for s in two]
    length = _int(doc, "segment_length", low=20)
    alpha = _num(doc, "false_alarm_rate", None, 0, 1, True)
    if all("trigger" in s for s in two):
        bits = _int(doc, "counter_bits", low=1, high=64)
        gap = _int(doc, "max_gap", 2 ** bits // 2, low=1)
        keys = [unwrap(_list(s, "trigger"), bits, gap, n) for s, n in zip(two, names)]
        half = 2 ** bits // 2  # the streams start within half a period of each other
        turn = (keys[1][0] - keys[0][0] + half) % 2 ** bits - half - (keys[1][0] - keys[0][0])
        keys[1] = [k + turn for k in keys[1]]
    elif all("timestamp" in s for s in two):
        keys = [_numbers(s, "timestamp") for s in two]
        if any((np.diff(k) <= 0).any() for k in keys):
            raise InputError("timestamp: must increase")
    else:
        raise InputError("streams: both need trigger, or both need timestamp")
    if any(len(k) != len(o) for k, o in zip(keys, obs)):
        raise InputError("streams: keys and observable must have equal lengths")
    if "trigger" in two[0] and "trigger" in two[1]:
        pairs = match(*keys)
        if all("timestamp" in s for s in two) and "time_window" in doc:
            t = [_numbers(s, "timestamp") for s in two]
            if any(len(ti) != len(o) for ti, o in zip(t, obs)):
                raise InputError("streams: timestamp and observable must have equal lengths")
            late = sum(abs(t[0][i] - t[1][j]) > _num(doc, "time_window", low=0) for i, j in pairs)
            if late:
                warnings.append(f"{late} events with equal trigger number differ in time by more than time_window")
    else:
        pairs = match_time(*keys, _num(doc, "time_window", low=0, strict=True))
    n = len(pairs)
    if n < 2 * length:
        raise InputError(f"{n} matched events: at least two segments of {length} are needed")
    index, home = (np.array([p[k] for p in pairs]) for k in (0, 1))  # rows of the matched events in each stream
    x, y = _clipped(obs[0])[index], _clipped(obs[1])  # for the test; the second stream keeps all its rows
    a, b = _scores(obs[0])[index], _scores(obs[1])    # for the search of an offset
    edges = [i * length for i in range(n // length)] + [n]  # a remainder joins the last segment
    segments = list(zip(edges[:-1], edges[1:]))
    first = _int(doc, "reference_segments", 3, low=1)
    head = segments[min(first, len(segments)) - 1][1]
    unit = z_variance(x[:head], y[home[:head]])
    if "reference_correlation" in doc:
        ref, ref_var = math.atanh(_num(doc, "reference_correlation", None, -1, 1, True)), 0.0
    else:
        z = [_fisher(x[s:e], y[home[s:e]]) for s, e in segments[:first]]
        weight = sum(m - 3 for _, m in z)
        ref, ref_var = sum(v * (m - 3) for v, m in z) / weight, unit / weight
    if abs(ref) < 3.3 * math.sqrt(ref_var or 1 / (length - 3)):
        raise Refused("the two observables are not correlated in the reference: a loss of synchronization cannot be seen")
    sign = 1 if ref > 0 else -1
    b, y, ref = sign * b, sign * y, sign * ref
    level = float(special.ndtri(1 - alpha / len(segments)))
    power = min(float(special.ndtr((ref - level * math.sqrt(ref_var + unit / (e - s - 3))) * math.sqrt(e - s - 3)))
                for s, e in segments)
    if power < POWER_MIN:
        raise Refused(f"an uncorrelated segment would be flagged with probability {power:.2f} only: use longer segments "
                      "or a better correlated observable")
    if power < POWER_WARN:
        warnings.append(f"an uncorrelated segment is flagged with probability {power:.2f}: a loss can be missed")
    if spread_changes(x, segments):
        warnings.append("the spread of the observable changes along the run: a lower correlation can come from the beam "
                        "profile, and the false-alarm rate does not hold")

    def correlation_tests(rows):
        """rows: for each event of the first stream, the row of the second (-1 outside)"""
        moved = np.where(rows >= 0, y[rows], np.nan)
        z = [_fisher(x[s:e], moved[s:e]) for s, e in segments]
        p = [float(special.ndtr((v - ref) / math.sqrt(ref_var + unit / max(m - 3, 1)))) for v, m in z]
        adjusted = multiplicity.adjust(p, "holm")
        return z, adjusted, [i for i, q in enumerate(adjusted) if q <= alpha]

    rows = home.copy()
    z, adjusted, flagged = correlation_tests(rows)
    out = {"matched_events": n, "unmatched": {names[0]: len(obs[0]) - n, names[1]: len(obs[1]) - n},
           "reference_correlation": sign * math.tanh(ref), "detection_power": power, "flagged_segments": flagged,
           "segments": [{"from_event": s, "to_event": e, "correlation": math.tanh(v), "adjusted_p": q}
                        for (s, e), (v, _), q in zip(segments, z, adjusted)],
           "test": "one-sided, Fisher z of the correlation, Holm over segments",
           "z_variance_times_n": unit, "false_alarm_rate": alpha}
    repairs, left, tried = [], flagged, set()
    applied = np.full(n, -1)  # the repair that holds for each event: a later one can replace an earlier one in part
    reach = _int(doc, "max_offset", 10, low=1, high=10000)

    def at(rows):
        return np.where(rows >= 0, b[rows], np.nan)

    rho = math.tanh(ref) if "reference_correlation" in doc else math.tanh(_fisher(a[:head], at(home)[:head])[0])
    rho = min(max(rho, 0.01), 0.9999)

    def log_ratio(u, v):
        """correlated against unrelated normal scores; a share of unrelated pairs bounds the weight of an outlier"""
        paired = u ** 2 / 2 - (u - rho * v) ** 2 / (2 * (1 - rho ** 2)) - math.log(1 - rho ** 2) / 2
        return np.log((1 - UNRELATED) * np.exp(paired) + UNRELATED)  # paired is below u^2/2 + 9: no overflow

    average = random_partner_average(log_ratio, a, b) if repair and flagged else None

    def pair_evidence(rows, part=slice(None)):
        """evidence of each event of the first stream paired with these rows of the second"""
        y = at(rows[part])
        return np.where(np.isnan(y), 0.0, log_ratio(a[part], np.nan_to_num(y)) - average[part])

    def search(o):
        """evidence, start and end of the best stretch for one offset, without events that have this offset already"""
        moved = shifted(home, o, len(b))
        return (*best_stretch(np.where(moved == rows, 0.0, 1.0)[lo:stop] * pair_evidence(moved, slice(lo, stop))), o)

    def place(k):
        out = {"event": int(k), "row": {names[0]: int(index[k]), names[1]: int(home[k])}}
        return {**out, "trigger": two[0]["trigger"][index[k]]} if "trigger" in two[0] else out

    while repair and any(i not in tried for i in left):
        g = next(i for i in left if i not in tried)
        last = g
        while last + 1 in left:
            last += 1
        tried.update(range(g, last + 1))
        lo, stop = segments[max(g - 1, 0)][0], segments[min(last + 1, len(segments) - 1)][1]
        evidence, k, end, o = max((search(s * k) for k in range(1, reach + 1) for s in (1, -1)), key=lambda e: e[0])
        k, end = lo + k, lo + end
        if evidence < evidence_needed(reach, n, alpha):
            continue
        moved = shifted(home, o, len(b))
        if_moved, if_kept = pair_evidence(moved), pair_evidence(rows)
        # events outside the stretch are right as they are, or unrelated; each change of state costs log(n)
        def outside(total):
            return np.maximum(total, 0.0) - math.log(n)
        total = np.cumsum(if_moved[k:stop]) + np.append(outside(np.cumsum(if_kept[k + 1:stop][::-1])[::-1]), 0.0)
        end = k + 1 + int(np.argmax(total))
        support = np.cumsum(if_moved[lo:end][::-1])[::-1] + np.append(0.0, outside(np.cumsum(if_kept[lo:end - 1])))
        k, order = lo + int(np.argmax(support)), np.argsort(-support)
        chance = np.exp(support[order] - support[order[0]])
        likely = order[:int(np.searchsorted(np.cumsum(chance) / chance.sum(), 0.95)) + 1] + lo
        trial = rows.copy()
        trial[k:end] = moved[k:end]
        still = correlation_tests(trial)[2]
        if not set(range(g, last + 1)) <= set(still) and len(still) < len(left):
            rows, left = trial, still
            applied[k:end] = len(repairs)
            repairs.append({"offset_rows": o, "from_event_range": [int(likely.min()), int(likely.max())]})
            tried.clear()  # the rest may hold a second slip; ends, because every repair leaves fewer segments
    lost = sum(segments[i][1] - segments[i][0] for i in left)
    done = []
    for i, entry in enumerate(repairs):
        events = np.nonzero(applied == i)[0]
        if len(events):
            k, end = int(events[0]), int(events[-1]) + 1
            done.append({"offset_rows": entry["offset_rows"], "from_event": k, "to_event": end, "first": place(k),
                         "last": place(end - 1), "from_event_range": entry["from_event_range"]})
    repairs = []
    for entry in sorted(done, key=lambda e: e["from_event"]):
        if repairs and repairs[-1]["offset_rows"] == entry["offset_rows"] and repairs[-1]["to_event"] == entry["from_event"]:
            repairs[-1].update(to_event=entry["to_event"], last=entry["last"])  # one slip, found in two parts
        else:
            repairs.append(entry)
    out.update(repairs=repairs, excluded_segments=left, excluded_fraction=lost / n)
    if repairs or left:
        warnings.append(f"{len(flagged)} segment(s) lost the correlation: {len(repairs)} repair(s), {len(left)} excluded")
    if left:
        warnings.append("excluded segments: only slips of the second stream are searched; if the first one can have lost "
                        "or repeated data, give the streams in the other order")
    return out, warnings


# ------------------------------------------------------------------------------------------------- charge scale
def peak(x, name, resamples, rng):
    """location of one charge peak and its bootstrap replicates"""
    stat = resample.statistic(name)
    return stat(x), resample.bootstrap_replicates(x, stat, resamples, rng)


def without_end(x) -> np.ndarray:
    """the signals without the more populated of their smallest and largest value (zeros, overflow bin), if it holds less
    than half of them: otherwise it is the median, or a digitized peak"""
    low, high = x == x.min(), x == x.max()
    end = high if high.sum() >= low.sum() else low
    return x if 2 * end.sum() >= len(x) else x[~end]


def dense(x, raw) -> bool:
    """is the median usable: do the values lie close together compared with its error, about IQR/sqrt(n)?

    The gap that holds a random point of the central half (sum of squares over sum) is compared with the error. In a
    small sample gaps arise by chance: one that a smooth peak exceeds in about one of a million groups is accepted, but
    only if the signals before any spreading, raw, hardly repeat."""
    lo, hi = np.quantile(x, (0.25, 0.75), method="lower")
    if hi == lo:  # one value holds half of the events
        lo, hi = x.min(), x.max()
    if hi == lo:
        return True  # no spread: reported by the caller
    gaps, n = np.diff(np.unique(x[(x >= lo) & (x <= hi)])), len(x)
    if (gaps ** 2).sum() / gaps.sum() <= DENSE * (hi - lo) / math.sqrt(n):
        return True
    rest = without_end(raw)
    return len(rest) - len(np.unique(rest)) < TIED * n and bool(gaps.max() <= 4 * (hi - lo) * math.log(n * 1e6) / n)


def coarse(x) -> bool:
    """do the signals share values so often that the readout step matters for the error of the median?

    Rounding shifts a channel with share q of the events by up to half a step, together the median by a variance of
    step^2 sum(q^2)/12. Against the variance of the median, pi/2 width^2/n, that is 0.19 r step/width, where r is the
    mean number of other events with the same value. At r <= SHARED the error is right to 3 % from one step width on.
    One value at an end is not counted: an overflow bin or zeros do not make continuous signals digitized."""
    if x.min() == x.max():
        return False  # no spread: reported by the caller
    counts = np.unique(without_end(x), return_counts=True)[1]
    return bool((counts * (counts - 1)).sum() > SHARED * len(x)) or not dense(x, x)


MODELS = {"linear": (("a",), lambda z, a: a * z ** 2),
          "quenching": (("a", "c"), lambda z, a, c: a * z ** 2 / (1 + c * z ** 2))}


def charge_scale(doc, seed):
    warnings = []
    if doc.get("model") not in MODELS:
        raise InputError(f"model: one of {', '.join(MODELS)}")
    names, func = MODELS[doc["model"]]
    declared = _num(doc, "signal_step", low=0, strict=True) if "signal_step" in doc else 0.0
    how = doc.get("peak", "median")
    if how not in ("median", "mean"):
        raise InputError("peak: median or mean")
    if how == "median" and not declared:
        warnings.append("no signal_step: the signals are taken as continuous. ADC counts with an event-by-event correction "
                        "(common mode) or many slightly different channel gains are not recognized, and the intervals are "
                        "then too short: declare signal_step for digitized signals")
    if how == "mean" and declared:
        warnings.append("signal_step is not used with peak: mean")
    cl = _num(doc, "confidence_level", 0.95, 0, 1, True)
    resamples = _int(doc, "resamples", 500, low=50, high=100000)
    rng, rows, stepped, biases = random.Random(seed), [], [], []
    for g in _list(doc, "groups", 1):
        charge, x = _num(g, "Z", low=0, strict=True), _numbers(g, "signals", 10).tolist()
        largest = max(x)
        top, below = x.count(largest), max((v for v in x if v < largest), default=largest)
        if top >= max(5, 0.01 * len(x)) and top > x.count(below):
            warnings.append(f"Z = {charge:g}: {top} of {len(x)} signals equal the largest one: if the readout is at full scale, "
                            "the peak is too low")
        smallest = min(x)
        bottom, above = x.count(smallest), min((v for v in x if v > smallest), default=smallest)
        if bottom >= 0.01 * len(x) and bottom - x.count(above) > 3 * math.sqrt(bottom + x.count(above)):  # not by chance
            warnings.append(f"Z = {charge:g}: {bottom} of {len(x)} signals equal the smallest one: if these are zeros of lost or "
                            "suppressed signals, the peak is too low")
        if how == "median" and not declared and coarse(np.array(x)):
            raise Refused(f"Z = {charge:g}: many events share the same values (digitized signals, or half of them at one end): "
                          "declare signal_step, the ADC step or the rounding of stored values in the unit of the signals, also "
                          "after a pedestal or gain correction, or use peak: mean (needs a spread of at least half a step)")
        if how == "median" and declared:
            step, raw = declared, np.array(x)
            smooth = random.Random(f"{seed}/{charge}")
            x = [v + step * (smooth.random() - 0.5) for v in x]
            if min(x) == max(x):  # identical signals and a step below the rounding of the numbers
                raise InputError("signals: a group without spread has no bootstrap error")
            if not dense(np.array(x), raw):
                raise Refused(f"Z = {charge:g}: the signals lie further apart than the step {step:g}: check signal_step "
                              "(below about 50 events this can also happen by chance)")
            q = np.quantile(x, (0.25, 0.35, 0.5, 0.65, 0.75))
            width = math.sqrt(max((q[4] - q[0]) ** 2 / 1.349 ** 2 - step ** 2 / 6, 0.0))  # rounding and spreading: 1/12 each
            shift = step ** 3 / (64 * max(width, step / 4) ** 2)  # largest one over the place in a step, Gaussian peak
            low, high = 0.15 / (q[2] - q[1]), 0.15 / (q[3] - q[2])  # density on both sides of the median
            bias = step ** 2 / 6 * (high - low) / ((q[3] - q[1]) / 2) / (high + low)
            stepped.append(charge)
        else:
            bias = shift = 0.0
        est, reps = peak(x, how, resamples, rng)
        lo, hi = resample.percentile_interval(reps, cl)
        rows.append({"Z": charge, "events": len(x), "peak": est, "u_peak": float(np.std(reps, ddof=1)), "interval": [lo, hi]})
        if shift > rows[-1]["u_peak"] > 0:
            raise Refused(f"Z = {charge:g}: the signals spread over {width / step:.1f} steps only: rounding can shift the median "
                          f"by {shift:.2g}, more than its error {rows[-1]['u_peak']:.2g}")
        biases.append(bias)
    z, y, u = (np.array([r[k] for r in rows]) for k in ("Z", "peak", "u_peak"))
    if len(set(z.tolist())) != len(z):
        raise InputError("groups: each Z once")
    if len(z) < 3 or len(z) < len(names):
        raise InputError(f"groups: at least {max(3, len(names))} different Z are needed")
    if not (u > 0).all():
        raise InputError("signals: a group without spread has no bootstrap error")
    common = abs(float(np.average(biases, weights=u ** -2)))  # the same sign at every Z: compared with the error of the average
    if common > float((u ** -2).sum()) ** -0.5:
        warnings.append(f"skewed peaks only a few steps wide: rounding shifts the medians by about {common:.2g} in the same "
                        "direction at every Z, which is not in the quoted errors")
    wanted = _numbers(doc, "evaluate_z").tolist() if "evaluate_z" in doc else []
    outside = [v for v in wanted if not z.min() <= v <= z.max()]
    if outside:
        raise Refused(f"Z = {outside} lies outside the measured range {z.min():g} to {z.max():g}: no extrapolation")
    start = [float(y[0] / z[0] ** 2), 0.0][:len(names)]
    try:
        par, cov = optimize.curve_fit(func, z, y, p0=start, sigma=u, absolute_sigma=True,
                                      x_scale=[abs(start[0]) or 1.0, 1 / float(z.max()) ** 2][:len(names)], method="trf")
    except (RuntimeError, ValueError) as exc:
        raise Refused(f"the fit did not converge: {exc}") from None
    fit = func(z, *par)
    if not np.isfinite(cov).all() or (len(names) > 1 and (1 + par[1] * z ** 2 <= 0).any()):
        raise Refused("the fit has no usable minimum in the measured range")
    chi2, ndf, q = float((((y - fit) / u) ** 2).sum()), len(z) - len(names), float(special.ndtri(0.5 + cl / 2))
    for r, f in zip(rows, fit):
        r.update(fit=float(f), pull=float((r["peak"] - f) / r["u_peak"]))
    err = np.sqrt(np.diag(cov))
    out = {"model": doc["model"], "signal_step": declared or None, "groups": rows, "confidence_level": cl,
           "measured_range": [float(z.min()), float(z.max())],
           "parameters": {k: {"value": float(v), "u": float(e), "interval": [float(v - q * e), float(v + q * e)]}
                          for k, v, e in zip(names, par, err)},
           "parameter_covariance": cov.tolist(), "interval_method": "peak: percentile bootstrap, central; parameters: "
           "Gaussian from the least-squares covariance, central", "chi2": chi2, "ndf": ndf,
           "p_value": float(stats.chi2.sf(chi2, ndf)), "evaluated": [{"Z": v, "signal": float(func(v, *par))} for v in wanted]}
    if stepped:
        warnings.append(f"signals at Z = {stepped}: spread uniformly over signal_step for the median")
    if out["p_value"] < 0.01:
        warnings.append("the model does not describe the peaks (p < 0.01): parameter errors are not usable")
    return out, warnings


# --------------------------------------------------------------------------------------------------------- plan
def zero_failure_count(eff0, alpha) -> int:
    """smallest n with eff0^n <= alpha"""
    n = max(1, math.ceil(math.log(alpha) / math.log(eff0)))
    while n > 1 and eff0 ** (n - 1) <= alpha:
        n -= 1
    while eff0 ** n > alpha:
        n += 1
    return n


def half_width_probability(n, eff, delta, cl) -> np.ndarray:
    """for each n: probability that the central Clopper-Pearson interval has a half-width <= delta"""
    n = np.asarray(n)
    lo, hi = stats.binom.ppf(1e-9, n, eff).astype(int), stats.binom.isf(1e-9, n, eff).astype(int)
    k = lo[:, None] + np.arange(int((hi - lo).max()) + 1)[None, :]
    nn, a = n[:, None], (1 - cl) / 2
    inside = k <= hi[:, None]
    k = np.minimum(k, nn)
    with np.errstate(all="ignore"):
        low = np.where(k == 0, 0.0, special.betaincinv(np.maximum(k, 1), nn - k + 1, a))
        high = np.where(k == nn, 1.0, special.betaincinv(k + 1, np.maximum(nn - k, 1), 1 - a))
    return np.where(inside & ((high - low) / 2 <= delta), stats.binom.pmf(k, nn, eff), 0.0).sum(axis=1)


def tracks_for_half_width(eff, delta, cl, prob, limit) -> int:
    """smallest n such that every count from n to limit reaches the half-width with at least the probability"""
    top = limit
    while top > 0:  # downwards in blocks: the answer is one above the largest failing count
        n = np.arange(max(1, top - 499), top + 1)
        bad = np.nonzero(half_width_probability(n, eff, delta, cl) < prob)[0]
        if len(bad):
            answer = int(n[bad[-1]]) + 1
            if answer > limit:
                raise Refused(f"half-width {delta:g} is not reached with probability {prob:g} at {limit} tracks")
            return answer
        top = int(n[0]) - 1
    return 1


def plan(doc):
    warnings = []
    eff = _num(doc, "efficiency", None, 0, 1, True)
    delta = _num(doc, "half_width", None, 0, 0.5, True)
    cl, prob = _num(doc, "confidence_level", None, 0, 1, True), _num(doc, "probability", None, 0, 1, True)
    limit = _int(doc, "search_limit", low=1)
    if limit > 200000:
        raise InputError("search_limit: at most 200000")
    fractions = doc.get("fractions") or {}
    if not isinstance(fractions, dict):
        raise InputError("fractions: an object {name: value}")
    keep = math.prod(_num(fractions, k, low=0, high=1) or _num(fractions, k, low=0, strict=True) for k in fractions)
    n = tracks_for_half_width(eff, delta, cl, prob, limit)
    out = {"tracks": n, "probability_at_tracks": float(half_width_probability([n], eff, delta, cl)[0]),
           "half_width": delta, "confidence_level": cl, "interval_method": "Clopper-Pearson, central; half of its width",
           "surviving_fraction": keep, "triggers": math.ceil(n / keep - 1e-9)}
    if not fractions:
        warnings.append("no fractions given: triggers equal tracks")
    if "demonstrate" in doc:
        d = doc["demonstrate"]
        e0, alpha = _num(d, "efficiency", None, 0, 1, True), _num(d, "alpha", None, 0, 1, True)
        out["zero_failure"] = {"efficiency": e0, "alpha": alpha, "tracks": zero_failure_count(e0, alpha)}
    return out, warnings


# --------------------------------------------------------------------------------------------------- efficiency
_interval = functools.lru_cache(maxsize=100000)(tail_estimation.clopper_pearson)


def corrected(eff, p) -> float:
    """efficiency with random hits removed: any hit in the window counts, random hits independent"""
    return (eff - p) / (1 - p)


def efficiency_interval(k, n, m, big_m, p_known, cl) -> dict:
    """interval of (e - p)/(1 - p), restricted to [0, 1]; p_known replaces the off-track counts"""
    if p_known is None:
        part = 1 - (1 - cl) / 2
        (low, high), (p_low, p_high) = _interval(k, n, part), _interval(m, big_m, part)
    else:
        (low, high), p_low, p_high = _interval(k, n, cl), p_known, p_known
    if p_high >= 1:
        raise Refused("the random-hit probability is not bounded below 1: the efficiency cannot be separated")
    raw = (low - p_high) / (1 - p_high), (high - p_low) / (1 - p_low)
    ends = [min(max(v, 0.0), 1.0) for v in raw]
    return {"low": ends[0], "high": ends[1],
            "at_boundary": [s for s, v, e in zip(("low", "high"), raw, ends) if v != e or e == (s == "high")]}


def efficiency(doc):
    warnings = []
    if doc.get("clustered", False) is not False:
        raise Refused("clustered counts are not binomial: use one independent off-track window per event")
    k, n = _int(doc, "on_track_hits"), _int(doc, "on_track_windows", low=1)
    cl = _num(doc, "confidence_level", None, 0, 1, True)
    known = "random_probability" in doc
    if known == ("off_track_windows" in doc):
        raise InputError("give either off_track_hits and off_track_windows, or random_probability")
    if known:
        m, big_m, p = None, None, _num(doc, "random_probability", low=0, high=1)
        warnings.append("random_probability is taken as known: its uncertainty is not in the interval")
    else:
        m, big_m = _int(doc, "off_track_hits"), _int(doc, "off_track_windows", low=1)
        if m > big_m:
            raise InputError("off_track_hits exceeds off_track_windows")
        if big_m > n:
            warnings.append("more off-track than on-track windows: windows of the same event are clustered, count one per event")
        p = m / big_m
    if k > n:
        raise InputError("on_track_hits exceeds on_track_windows")
    ends = efficiency_interval(k, n, m, big_m, p if known else None, cl)
    value = corrected(k / n, p)
    if not 0 <= value <= 1:
        warnings.append("the corrected efficiency lies outside [0, 1]: check that the off-track windows match the on-track ones")
    return {"efficiency": value, **ends, "confidence_level": cl, "sidedness": "central", "raw_efficiency": k / n,
            "random_probability": p, "interval_method": "Clopper-Pearson for the raw efficiency" +
            (", mapped at known p" if known else " and for p, each at half the error probability, worst corners")}, warnings


COMMANDS = {"pointing": pointing, "momentum-scan": momentum_scan, "dut-resolution": dut_resolution,
            "beam-spread": beam_spread, "sync": sync, "charge-scale": charge_scale, "plan": plan, "efficiency": efficiency}
DEFAULTS = {"pointing": {"charge": 1}, "dut-resolution": {"confidence_level": 0.95}, "beam-spread": {"confidence_level": 0.95},
            "sync": {"reference_segments": 3, "max_offset": 10, "max_gap": "half the counter period"},
            "charge-scale": {"peak": "median", "confidence_level": 0.95, "resamples": 500}}


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=list(COMMANDS))
    ap.add_argument("--input", type=Path, required=True, help="JSON file")
    ap.add_argument("--seed", type=int, default=None, help="bootstrap seed of charge-scale (default 1)")
    add_status_argument(ap)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    head = {"status": "ok", "status_label": args.status, "label": LABEL, "command": args.command,
            "inputs": {"input": str(args.input)}}
    try:
        try:
            doc = json.loads(args.input.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InputError(f"cannot read {args.input}: {exc}") from None
        if isinstance(doc, dict) and isinstance(doc.get(args.command), dict):
            doc = doc[args.command]
        if not isinstance(doc, dict):
            raise InputError("a JSON object is needed")
        defaults = {k: v for k, v in DEFAULTS.get(args.command, {}).items() if k not in doc}
        if "--status" not in given:
            defaults["status"] = args.status
        if args.command == "charge-scale":
            if args.seed is None:
                defaults["seed"] = 1
            head["seed"] = 1 if args.seed is None else args.seed
            result, warnings = charge_scale(doc, head["seed"])
        else:
            result, warnings = COMMANDS[args.command](doc)
        if not _all_finite(result):
            raise InputError("a result is not finite: the input values are outside the usable numerical range")
    except InputError as exc:
        head.update(status="rejected", error=str(exc))
    except (OverflowError, ZeroDivisionError, np.linalg.LinAlgError) as exc:
        head.update(status="rejected", error=f"the input values are outside the usable numerical range ({exc})")
    except Refused as exc:
        head.update(status="refused", error=str(exc))
    else:
        head.update(defaults_used=defaults, warnings=warnings, **result)
    print(json.dumps(head, indent=1, allow_nan=False))
    return exit_code(head["status"])


if __name__ == "__main__":
    sys.exit(main())
