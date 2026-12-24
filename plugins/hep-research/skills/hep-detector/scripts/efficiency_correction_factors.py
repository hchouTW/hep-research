#!/usr/bin/env python3
"""Data/MC correction factors of an efficiency per bin, with their covariance (a detector input of a measurement).

Input (JSON, --input):
  {"variable": {"name", "unit"}, "edges": [increasing, one more than bins],
   "data": {"pass": [counts], "total": [counts]},
   "mc":   {"pass", "total"} for unweighted events, or for weighted ones with positive weights
           {"pass_sumw", "pass_sumw2", "total_sumw", "total_sumw2", "all_weights_positive": true}, or
           {"pass_weights": [[weights per bin]], "fail_weights": [[...]]},
   "mode": "binned" | "model", "model"?: "constant" | "linear" | "log-linear" | "log-quadratic" (only with mode model),
   "x"?: [position of each bin in the variable; default the middle, geometric for the log models], "evaluate_at"?: [x],
   "systematics"?: [{"name", "sigma": [absolute, per bin; signs allowed for full correlation],
                     "correlation": "full" | "none" | matrix}], "confidence_level"?: 0.6827}
Data and MC must have been selected identically, and be independent of each other.

Method: factor = eff_data / eff_mc.
- variances are symmetric approximations: eff (1 - eff)/n for counts; [(1 - eff)^2 S_pass + eff^2 S_fail]/W^2 for weights
  (S sums of squared weights, W sum of weights), the first-order propagation, once at least 200 effective events,
  (sum w)^2 / sum w^2, pass and as many fail. With fewer it is often too small for broad weights; then
  eff (1 - eff) S_all/W^2 is used if larger. That one assumes weights independent of passing and is too large if the passing
  events have the larger weights; a warning says when it is more than twice the first. variance_form names the form per bin.
  A bin with no or only passing events in one sample has the variance zero there; instead, as a stated surrogate, it gets
  half the width of its Clopper-Pearson interval at confidence_level (for weights at the effective number of events, rounded
  down), divided by the normal quantile of that level, and a flag.
- mode binned: one factor per bin, diagonal statistical covariance.
- mode model: factor = f(x), maximum of the binomial likelihood of the data and MC counts together, the MC efficiency of
  each bin free (weighted MC: effective counts eff (1 - eff)/variance). Covariance of the parameters from the expected
  information, of the factors J C J^T: fully correlated for a constant. Goodness of fit: deviance against free
  efficiencies in every bin, chi-square with bins - parameters degrees of freedom, approximate for small counts.
  parameter_intervals.approximate is true for few events, when the first-order variance is used although the other one is
  more than 1.5 times larger (right only if the passing events really have the larger weights), or when the weights of the passing or failing MC events are larger than
  those of the others and few of them dominate; the interval can then be much too short: in trials with efficiency 0.98,
  1000 events and failing weights 6 times larger, a 95 % interval covered 49 %. Very broad or rare heavy weights are not safe
  with many events either: with log-normal weights of width 1.5 and 20000 to 40000 events it covered 91 to 94 %, with one
  event in 1000 of weight 100 62 to 92 %, and not every such interval is marked. Weights so rare that the sample has none of them
  cannot be noticed.
  The same events give the factors in one mode or in the other, never in both.
- systematics (model choice, bias of the reference sample) are added as separate components of the covariance.
- a bin without events, or with MC efficiency zero, has no factor. Values of evaluate_at outside the range of the bins used
  are listed in outside_range, without a number: extrapolation is a separate step with its own uncertainty.
No interval of an efficiency or a ratio is computed; intervals_from names the commands that do. One-sigma parameter
intervals of mode model are symmetric (Wald), central, at confidence_level.

Output JSON: status (ok, refused, rejected), status_label, inputs, defaults_used, warnings, mode, variable, edges, x, bins
(counts, efficiencies, factor, variance, flags), covariance (bins, matrix, components, validation), fit (model, x_reference,
parameters, covariance, goodness_of_fit, fitted_range), evaluated, outside_range. The counts and the matrix are complete
enough to repeat the fit from this file.
Exit codes: 0 ok; 1 refused (covariance not positive semi-definite, fit not possible); 2 bad input. Needs NumPy and SciPy.
Usage: efficiency_correction_factors.py --input DATA.json [--status LABEL]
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
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from core.stats.validate_covariance import validate_covariance  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[General method]"
EFFICIENCY = "skills/hep-statistics/scripts/efficiency.py"
MODELS = {"constant": 1, "linear": 2, "log-linear": 2, "log-quadratic": 3}
KEYS = ("variable", "edges", "data", "mc", "mode", "model", "x", "evaluate_at", "systematics", "confidence_level", "note")
COUNTS, SUMS, WEIGHTS = ("pass", "total"), ("pass_sumw", "pass_sumw2", "total_sumw", "total_sumw2"), ("pass_weights", "fail_weights")
FEW = 5.0  # expected passing or failing events below which the chi-square approximation is flagged
NUMEROUS = 200.0  # effective passing and failing MC events from which on the first-order variance is used (see ASSUMED_RATIO)
FRAGILE_RATIO = 1.1  # below that number: first-order variance above the other one by this factor, larger weights on one side
CAUTIOUS_RATIO = 2.0  # below that number: other variance above the first-order one by this factor, possibly too large
ASSUMED_RATIO = 1.5  # from that number on: other variance above the first-order one by this factor, right only under an assumption
ROUNDING = 1e-7  # relative rounding error of a sum of weights, single precision
STEPS = 100
CONDITION = 1e10  # of the scaled information matrix, above which the parameters are not determined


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


def _vector(doc, key, size=None, low=1, whole=False) -> np.ndarray:
    values = doc.get(key) if isinstance(doc, dict) else None
    if not isinstance(values, list) or len(values) < low or not all(map(_number, values)):
        raise InputError(f"{key}: a list of at least {low} finite numbers is needed")
    if size is not None and len(values) != size:
        raise InputError(f"{key}: {len(values)} entries for {size} bins")
    if whole and any(v < 0 or v != int(v) or v > 1e15 for v in values):
        raise InputError(f"{key}: event counts are whole numbers >= 0")
    return np.array(values, float)


def _known_keys(doc, allowed, where):
    if not isinstance(doc, dict):
        raise InputError(f"{where}: an object is needed")
    extra = sorted(set(doc) - set(allowed))
    if extra:
        raise InputError(f"{where}: unknown entries {', '.join(extra)}; possible: {', '.join(allowed)}")


def read_counts(doc, where, size) -> dict:
    _known_keys(doc, COUNTS, where)
    k, n = _vector(doc, "pass", size, whole=True), _vector(doc, "total", size, whole=True)
    if (k > n).any():
        raise InputError(f"{where}: more events pass than there are in all")
    with np.errstate(divide="ignore", invalid="ignore"):
        eff = k / n
        return {"eff": eff, "variance": eff * (1 - eff) / n, "events": n, "columns": {"pass": k, "total": n}, "weighted": False,
                "fragile": np.zeros(size, bool), "excess": np.zeros(size, bool), "assumed": np.zeros(size, bool)}


def read_mc(doc, size) -> dict:
    where = "mc"
    if not isinstance(doc, dict):
        raise InputError("mc: an object is needed")
    if "total" in doc:
        return read_counts(doc, where, size)
    advice = f"; for negative or zero weights use {EFFICIENCY} weighted-bootstrap"
    if "pass_weights" in doc:
        _known_keys(doc, WEIGHTS, where)
        sums = {}
        for key in WEIGHTS:
            table = doc.get(key)
            if not isinstance(table, list) or len(table) != size or not all(isinstance(b, list) and all(map(_number, b)) for b in table):
                raise InputError(f"mc.{key}: a list of weights for each of the {size} bins is needed")
            if any(w <= 0 for b in table for w in b):
                raise InputError(f"mc.{key}: every weight must be above 0" + advice)
            sums[key] = np.array([math.fsum(b) for b in table]), np.array([math.fsum(w * w for w in b) for b in table])
        (p, p2), (f, f2) = sums["pass_weights"], sums["fail_weights"]
        columns = dict(zip(SUMS, (p, p2, p + f, p2 + f2)))
    else:
        _known_keys(doc, (*SUMS, "all_weights_positive"), where)
        if doc.get("all_weights_positive") is not True:
            raise InputError("mc: sums of weights need the declaration all_weights_positive: true" + advice)
        columns = {key: _vector(doc, key, size) for key in SUMS}
    p, p2, w, w2 = (columns[key] for key in SUMS)
    if min(map(np.min, (p, p2, w, w2))) < 0:
        raise InputError("mc: negative sums of weights" + advice)
    slack = 4 * ROUNDING
    rounded = "; if the sums were rounded, give them in full precision, or give pass_weights and fail_weights"
    if (p > w * (1 + slack)).any() or (p2 > w2 * (1 + slack)).any():
        raise InputError("mc: the passing events are not a part of all events: their sums are larger" + rounded)
    if ((w == 0) != (w2 == 0)).any() or ((p == 0) != (p2 == 0)).any() or (w2 > w * w * (1 + slack)).any() or (p2 > p * p * (1 + slack)).any():
        raise InputError("mc: sums of weights and of squared weights do not fit together for positive weights" + rounded)
    p, p2 = np.minimum(p, w), np.minimum(p2, w2)
    f, f2 = w - p, w2 - p2  # failing events
    error, error2 = ROUNDING * (w + p), ROUNDING * (w2 + p2)
    if (f2 > (f + error) ** 2 + error2).any() or ((f > error) & (f2 <= 0) & (f * f > 10 * error2)).any():
        raise InputError("mc: the sums of weights and of squared weights of the failing events (all minus passing) do not fit together for positive weights" + rounded)
    none = (f <= 0) | ((f2 <= 0) & (f <= error))  # no failing event, up to rounding
    p, p2, f = np.where(none, w, p), np.where(none, w2, p2), np.where(none, 0.0, f)
    f2 = np.where(none, 0.0, np.where(f2 <= 0, f * f, f2))  # squares lost in the rounding: one event, the largest possible value
    with np.errstate(divide="ignore", invalid="ignore"):
        eff = p / w
        passing, failing = (1 - eff) ** 2 * p2 / w ** 2, eff ** 2 * f2 / w ** 2
        separate, together = passing + failing, eff * (1 - eff) * w2 / w ** 2
        kish_pass, kish_fail = p * p / p2, f * f / f2  # effective numbers of events
        numerous = np.minimum(kish_pass, kish_fail) >= NUMEROUS
        cautious = ~numerous & (together > separate * (1 + 1e-9))
        variance = np.where(cautious, together, separate)
        dominant = np.where(failing > passing, kish_fail, kish_pass)  # of the events that give most of the variance
        effective = np.where(together > 0, eff * (1 - eff) / variance, w * w / w2)
    return {"eff": eff, "variance": variance, "events": effective, "columns": columns, "weighted": True,
            "cautious": cautious, "excess": cautious & (together > CAUTIOUS_RATIO * separate),
            "assumed": numerous & (together > ASSUMED_RATIO * separate),
            "fragile": (separate > FRAGILE_RATIO * together) & (dominant < NUMEROUS)}


def read_systematics(doc, used, size) -> list[tuple[str, np.ndarray]]:
    out, entries = [], doc.get("systematics", [])
    if not isinstance(entries, list):
        raise InputError("systematics: a list is needed")
    for entry in entries:
        _known_keys(entry, ("name", "sigma", "correlation", "note"), "systematics")
        name, form = entry.get("name"), entry.get("correlation")
        if not isinstance(name, str) or not name or name in ("statistical", *(n for n, _ in out)):
            raise InputError("systematics: each needs its own name, other than 'statistical'")
        sigma = _vector(entry, "sigma", size)[used]
        if form == "full":
            matrix = np.outer(sigma, sigma)
        elif form == "none":
            matrix = np.diag(sigma ** 2)
        elif isinstance(form, list):
            rho = np.array([_vector({"correlation": row}, "correlation", size) for row in form])
            if rho.shape != (size, size) or not np.allclose(np.diag(rho), 1) or not np.allclose(rho, rho.T) or (np.abs(rho) > 1).any():
                raise InputError(f"systematics, {name}: the correlation must be a symmetric {size} x {size} matrix with ones on the diagonal")
            if (sigma < 0).any():
                raise InputError(f"systematics, {name}: signs belong in the correlation matrix")
            matrix = np.outer(sigma, sigma) * rho[np.ix_(used, used)]
        else:
            raise InputError(f"systematics, {name}: declare the correlation: full, none, or a matrix")
        out.append((name, matrix))
    return out


# --------------------------------------------------------------------------------------------------- statistics
def surrogate_variance(sample, i, level) -> float | None:
    """variance that replaces zero for a bin in which no event or every event passes"""
    if sample["eff"][i] not in (0.0, 1.0):
        return None
    n = max(1, math.floor(sample["events"][i] * (1 + 1e-12)))
    lo, hi = clopper_pearson(0 if sample["eff"][i] == 0 else n, n, level)
    return ((hi - lo) / 2 / stats.norm.isf((1 - level) / 2)) ** 2


def basis(model, x, reference) -> np.ndarray:
    """derivatives of the factor with respect to the parameters (columns)"""
    x = np.asarray(x, float)
    t = x - reference if model == "linear" else np.log(x / reference) if model.startswith("log") else x
    return np.stack([t ** p for p in range(MODELS[model])], axis=-1)


def profiled_mc_efficiency(factor, k, n, m, big_m) -> np.ndarray:
    """MC efficiency of each bin that maximizes the likelihood for a given factor: the smaller root of a quadratic equation"""
    a, c = factor * (n + big_m), k + m
    b = c * (1 + factor) + (n - k) * factor + big_m - m
    return np.minimum(2 * c / (b + np.sqrt(np.maximum(b * b - 4 * a * c, 0))), np.minimum(1, 1 / factor))


def slope(factor, e, p, k, n, m, big_m) -> np.ndarray:
    """derivative of the profiled log-likelihood of each bin with respect to its factor

    When every data event passes, the efficiency in data can reach its limit 1; the MC efficiency is then 1/factor."""
    at_limit = (k == n) & (factor > 1) & (e * factor >= 1 - 1e-12)
    with np.errstate(divide="ignore", invalid="ignore"):
        free = k / factor - np.where(n > k, (n - k) * e / (1 - p), 0.0)
        return np.where(at_limit, (big_m - m) / (factor * (factor - 1)) - m / factor, free)


def log_likelihood(p, e, k, n, m, big_m) -> float:
    def part(count, fraction):
        with np.errstate(divide="ignore"):
            return float(np.where(count > 0, count * np.log(np.where(count > 0, fraction, 1.0)), 0.0).sum())
    return part(k, p) + part(n - k, 1 - p) + part(m, e) + part(big_m - m, 1 - e)


def fit(design, k, n, m, big_m) -> dict:
    """maximum likelihood of factor = design @ parameters by Fisher scoring, with step halving"""
    parameters = np.zeros(design.shape[1])
    parameters[0] = (k.sum() / n.sum()) / (m.sum() / big_m.sum())
    if not parameters[0] > 0:
        raise Refusal("no data event passes in any bin: the model cannot be fitted")

    def state(theta):
        factor = design @ theta
        if not (factor > 0).all():
            return None
        e = profiled_mc_efficiency(factor, k, n, m, big_m)
        return factor, e, factor * e, log_likelihood(factor * e, e, k, n, m, big_m)
    now = state(parameters)
    for _ in range(STEPS):
        factor, e, p, value = now
        # the variance of a fitted efficiency at 1 would vanish: half an event is the least number that fails
        relative = np.maximum(1 - p, 0.5 / n) / (n * p) + np.maximum(1 - e, 0.5 / big_m) / (big_m * e)
        information = (design / (factor ** 2 * relative)[:, None]).T @ design
        score = design.T @ slope(factor, e, p, k, n, m, big_m)
        size = np.sqrt(np.diag(information))
        with np.errstate(divide="ignore", invalid="ignore"):
            scaled = information / np.outer(size, size)
        if not np.isfinite(scaled).all() or np.linalg.cond(scaled) > CONDITION:
            raise Refusal("the parameters of the model are not determined by the bins")
        covariance = np.linalg.inv(scaled) / np.outer(size, size)
        step = covariance @ score
        if (np.abs(step) <= 1e-6 * np.sqrt(np.diag(covariance))).all():
            return {"parameters": parameters, "covariance": (covariance + covariance.T) / 2, "factor": factor, "mc": e, "data": p, "value": value}
        for _ in range(40):
            candidate = state(parameters + step)
            if candidate is not None and candidate[3] - value >= 0.2 * float(score @ step) - 1e-13 * abs(value):  # enough of the expected gain
                break
            step = step / 2
        else:
            break
        parameters, now = parameters + step, candidate
    raise Refusal("the fit has no regular maximum: in some bins every event passes in both samples, or there are too few events; use wider bins")


def correction_factors(doc) -> tuple[dict, list[str]]:
    _known_keys(doc, KEYS, "input")
    variable = doc.get("variable")
    if not isinstance(variable, dict) or not isinstance(variable.get("name"), str) or not isinstance(variable.get("unit"), str):
        raise InputError("variable: an object with name and unit is needed")
    edges = _vector(doc, "edges", low=2)
    if (np.diff(edges) <= 0).any():
        raise InputError("edges: must increase")
    size, mode, model = len(edges) - 1, doc.get("mode"), doc.get("model")
    if mode not in ("binned", "model"):
        raise InputError("mode: binned or model, one of them: the same events must not enter twice")
    if (mode == "model") != (model is not None) or (model is not None and (not isinstance(model, str) or model not in MODELS)):
        raise InputError(f"model: one of {', '.join(MODELS)} with mode model, none with mode binned")
    level = doc.get("confidence_level", 0.6827)
    if not _number(level) or not 0 < level < 1:
        raise InputError("confidence_level: a number between 0 and 1")
    measured, mc = read_counts(doc.get("data"), "data", size), read_mc(doc.get("mc"), size)
    logarithmic = mode == "model" and model.startswith("log")
    if logarithmic and edges[0] <= 0:
        raise InputError(f"model {model}: every edge must be above 0")
    x = _vector(doc, "x", size) if "x" in doc else np.sqrt(edges[:-1] * edges[1:]) if logarithmic else (edges[:-1] + edges[1:]) / 2
    if ((x < edges[:-1]) | (x > edges[1:])).any():
        raise InputError("x: each position must lie in its bin")
    wanted = _vector(doc, "evaluate_at") if "evaluate_at" in doc else np.zeros(0)

    warnings, rows, variances = [], [], np.zeros(size)
    for i in range(size):
        flags = [name for name, bad in (("no data events", measured["events"][i] == 0), ("no MC events", not mc["events"][i] > 0)) if bad]
        if not flags and mc["eff"][i] == 0:
            flags = ["MC efficiency zero: factor undefined"]
        row = {"low": edges[i], "high": edges[i + 1], "x": x[i], "data": {key: v[i] for key, v in measured["columns"].items()},
               "mc": {key: v[i] for key, v in mc["columns"].items()}, "factor": None, "variance": None, "flags": flags}
        rows.append(row)
        if flags:
            continue
        parts = []
        for name, sample in (("data", measured), ("mc", mc)):
            surrogate = surrogate_variance(sample, i, level)
            if surrogate is not None:
                flags.append(f"{name}: {'every' if sample['eff'][i] == 1 else 'no'} event passes" + ("; surrogate variance" if mode == "binned" else ""))
            parts.append(sample["variance"][i] if surrogate is None else surrogate)
            if sample["fragile"][i]:
                flags.append(f"{name}: variance rests on few large weights")
            row[name].update(efficiency=sample["eff"][i], efficiency_variance=parts[-1])
            if sample["weighted"]:
                row[name]["variance_form"] = "surrogate" if surrogate is not None else "all weights together" if sample["cautious"][i] else "first order"
        ratio = measured["eff"][i] / mc["eff"][i]
        variances[i] = (parts[0] + ratio ** 2 * parts[1]) / mc["eff"][i] ** 2
        if mode == "binned":
            row.update(factor=ratio, variance=variances[i])
    used = np.array([i for i, r in enumerate(rows) if "efficiency" in r["data"]], int)
    if not len(used):
        raise Refusal("no bin has events in both samples and a nonzero MC efficiency")
    undefined = [i for i in range(size) if i not in used]
    if undefined:
        warnings.append(f"no factor in bins {undefined} (see their flags): they are left out of the covariance" + (" and the fit" if mode == "model" else ""))
    fragile = [int(i) for i in used if mc["fragile"][i]]
    if fragile:
        warnings.append(f"mc: in bins {fragile} the passing or the failing events have larger weights than the others, and few of them dominate the "
                        "variance: it is uncertain and often too small; use more or less broadly weighted MC events")
    excess = [int(i) for i in used if mc["excess"][i]]
    if excess:
        warnings.append(f"mc: in bins {excess} fewer than {NUMEROUS:g} effective events pass or fail, and the variance used is more than {CAUTIOUS_RATIO:g} "
                        "times the first-order one: right if the weights are independent of passing, too large (and the goodness of fit too "
                        "insensitive) if the passing events have the larger weights; use more MC events")
    assumed = [int(i) for i in used if mc["assumed"][i]]
    if assumed:
        warnings.append(f"mc: in bins {assumed} the first-order variance is used, and the one for weights independent of passing is more than {ASSUMED_RATIO:g} "
                        "times larger: right if the passing events really have the larger weights; too small if the weights are independent of "
                        "passing and heavy failing events are missing by chance. The sums cannot tell: look at the weights of both groups")
    inside = (wanted >= edges[used[0]]) & (wanted <= edges[used[-1] + 1])
    result = {"mode": mode, "variable": variable, "edges": edges, "x": x, "bins": rows, "confidence_level": level}

    if mode == "binned":
        statistical = np.diag(variances[used])
        places = np.clip(np.searchsorted(edges, wanted, side="right") - 1, 0, size - 1)
        inside &= np.isin(places, used)
        evaluated = [{"x": v, "factor": rows[i]["factor"], "statistical_sigma": math.sqrt(rows[i]["variance"]), "bin": i}
                     for v, i, ok in zip(wanted, places, inside) if ok]
    else:
        k, n = measured["columns"]["pass"][used], measured["columns"]["total"][used]
        big_m = mc["events"][used]
        m = mc["eff"][used] * big_m
        reference = float(np.exp(np.log(x[used]).mean())) if logarithmic else float(x[used].mean()) if model == "linear" else 1.0
        design = basis(model, x[used], reference)
        if len(used) < MODELS[model]:
            raise InputError(f"model {model}: {MODELS[model]} parameters, but only {len(used)} usable bins")
        best = fit(design, k, n, m, big_m)
        covariance = best["covariance"]
        statistical = design @ covariance @ design.T
        for i, factor, variance in zip(used, best["factor"], np.diag(statistical)):
            rows[i].update(factor=factor, variance=variance)
        deviance = max(0.0, 2 * (log_likelihood(k / n, m / big_m, k, n, m, big_m) - best["value"]))
        freedom = len(used) - MODELS[model]
        least = min(float(np.min(v)) for v in (n * best["data"], n * (1 - best["data"]), big_m * best["mc"], big_m * (1 - best["mc"])))
        if least < FEW:
            warnings.append(f"fewer than {FEW:g} expected passing or failing events in a bin: the parameter uncertainties and the goodness-of-fit "
                            "p-value are approximate")
        p_value = float(stats.chi2.sf(deviance, freedom)) if freedom else None
        if p_value is not None and p_value < 0.01:
            warnings.append(f"model {model} does not describe the factors (p = {p_value:.2g}): its covariance is too small")
        half = stats.norm.isf((1 - level) / 2) * np.sqrt(np.diag(covariance))
        result["fit"] = {"model": model, "form": "sum_j parameter_j t^j, t = " + ("ln(x / x_reference)" if logarithmic else "x - x_reference" if model == "linear" else "0"),
                         "x_reference": reference if model != "constant" else None, "parameters": best["parameters"], "covariance": covariance,
                         "parameter_intervals": {"intervals": np.stack([best["parameters"] - half, best["parameters"] + half], axis=1), "level": level,
                                                 "method": "Wald, expected information", "sidedness": "central", "approximate": bool(least < FEW or fragile or assumed)},
                         "mc_effective_events": big_m, "fitted_range": [edges[used[0]], edges[used[-1] + 1]],
                         "goodness_of_fit": {"statistic": "deviance", "value": deviance, "degrees_of_freedom": freedom, "p_value": p_value}}
        points = basis(model, wanted[inside], reference) if inside.any() else np.zeros((0, MODELS[model]))
        evaluated = [{"x": v, "factor": float(row @ best["parameters"]), "statistical_sigma": math.sqrt(row @ covariance @ row)}
                     for v, row in zip(wanted[inside], points)]
    result["evaluated"], result["outside_range"] = evaluated, wanted[~inside]
    if (~inside).any():
        warnings.append("evaluate_at: points outside the range of the bins with a factor get no number: extrapolation is a separate step, with a model "
                        "and a maximum range declared beforehand and an additional uncertainty")
    components = {"statistical": statistical, **dict(read_systematics(doc, used, size))}
    if len(components) > 1 and evaluated:
        warnings.append("evaluated: statistical_sigma leaves out the declared systematics, which are given per bin only")
    matrix = sum(components.values())
    check = validate_covariance({"labels": [f"bin{i}" for i in used], "matrix": matrix.tolist(), "kind": "absolute", "units": "1",
                                 "blocks": {name: c.tolist() for name, c in components.items()}})
    if check["status"] == "fail":
        raise Refusal("the covariance is not valid: " + "; ".join(e["message"] for e in check["errors"]))
    warnings += [f"covariance: {w['message']}" for w in check["warnings"]]
    result["covariance"] = {"bins": used, "matrix": matrix, "components": components, "validation": check["status"],
                            "note": "of the factors, absolute; statistical part " + ("diagonal" if mode == "binned" else "from the fit, correlated between the bins")}
    result["intervals_from"] = {"efficiency": f"{EFFICIENCY} " + ("weighted (MC), interval (data)" if mc["weighted"] else "interval"),
                                "factor": f"{EFFICIENCY} ratio --overlap disjoint"}
    return result, warnings


# ------------------------------------------------------------------------------------------------ command line
def _plain(x):
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [_plain(v) for v in x]
    if isinstance(x, np.generic):
        return x.item()
    return x


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=Path, required=True, help="JSON file described above")
    add_status_argument(ap)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    head = {"status": "ok", "status_label": args.status, "label": LABEL, "inputs": {"input": str(args.input)}}
    try:
        try:
            raw = args.input.read_bytes()
            doc = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            raise InputError(f"cannot read {args.input}: {exc}") from None
        head["inputs"]["input_sha256"] = hashlib.sha256(raw).hexdigest()
        result, warnings = correction_factors(doc)
        defaults = {key: _plain(result[key]) for key in ("x", "confidence_level") if key not in doc}
        defaults["thresholds"] = {"first_order_variance_from_effective_events": NUMEROUS, "variance_ratio_fragile": FRAGILE_RATIO,
                                  "variance_ratio_cautious": CAUTIOUS_RATIO, "variance_ratio_assumed": ASSUMED_RATIO, "approximate_below_expected_events": FEW}
        if "--status" not in given:
            defaults["status"] = args.status
        text = json.dumps({**head, "defaults_used": defaults, "warnings": warnings, **_plain(result)}, indent=1, allow_nan=False)
    except (InputError, Refusal, ArithmeticError, ValueError) as exc:
        head.update(status="refused" if isinstance(exc, Refusal) else "rejected", error=str(exc))
        text = json.dumps(head, indent=1)
    print(text)
    return exit_code(head["status"])


if __name__ == "__main__":
    sys.exit(main())
