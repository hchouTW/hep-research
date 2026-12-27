#!/usr/bin/env python3
"""Extrapolation from a control region, with validation (S8): of a falling background tail into a signal region, or,
with "target": "sf", of a data/MC correction factor beyond the range of its control sample (last part of this text).

Method: the binned control-region (CR) counts are fitted by Poisson maximum likelihood with each declared model family
  exponential   N lam exp(-lam (x - x0))                (x0 the CR edge nearer the start of the variable)
  power-law     N (gamma - 1) / x0 (x / x0)^(-gamma)     (x > 0)
  exp+power     the sum of the two (four parameters)
  plugin        bin_integral(theta, lo, hi) and START from a user file, only with --allow-plugin
integrated exactly over each bin. Parameters are fitted in log space (all positive); the covariance is the inverse
Hessian of the negative log-likelihood (numerical), and the signal-region (SR) prediction and its statistical
uncertainty follow by the delta method. Each model is validated first on a pseudo signal region cut from the CR (the
validation region VR, at the CR edge facing the SR): the model is refitted without the VR and its VR prediction is
compared with the observed VR count by a two-sided Poisson p-value with the prediction's uncertainty folded in
(Gauss-Hermite average over a Gaussian prediction, truncated at zero). A model passes when p >= validation_alpha.
The envelope runs over the models that pass: low and high are the smallest and largest central SR predictions; the
interval [min(mu - z sigma), max(mu + z sigma)] at the declared cl includes the statistical uncertainty. The envelope
is not converted into a Gaussian unless "envelope_prescription" says how ("half-range": sigma = (high - low) / 2;
"uniform": sigma = (high - low) / sqrt(12)); that choice belongs to the analysis, not to this tool. With one model
passing, the envelope has zero width by construction: a warning says the model uncertainty was not assessed.
Then hand over to core/stats: the output lists the background inputs for <plugin root>/core/stats/poisson_diagnostics.py
cls-limit and <plugin root>/core/stats/likelihood_limits.py profile-cls (the SR count stays blinded: N_OBS).

Assumptions and validity: the CR and SR follow the same smooth shape; bins are fine enough that the shape is
resolved; the VR test has power only against deviations the VR can show. A warning is printed when the far edge of
the SR lies more than max_extrapolation from the CR. A failed fit or a failed validation of the nominal model makes
the run `failed` (exit 1): its prediction is not a background estimate, and the envelope gives no numbers (low, high,
interval and gaussian_sigma null, a note says why), even when other models passed, and no zero-width warning.

Input JSON: {"variable": TEXT, "edges": [increasing bin edges], "counts": [one count per bin],
             "control_region": [lo, hi], "validation_region": [lo, hi] (inside the CR, at the edge facing the SR),
             "signal_region": [lo, hi] (outside the CR), every boundary a bin edge,
             "models": ["exponential", "power-law", "exp+power", "plugin"], "nominal": MODEL,
             "max_extrapolation": DISTANCE, "validation_alpha": ALPHA, "cl": CL (two-sided, e.g. 0.6827),
             "envelope_prescription": "half-range" | "uniform" (optional), "plugin": PATH (with "plugin" in models)}
Output JSON: "status" (ok, failed, rejected, missing-dependency), "status_label" (--status, default unvalidated),
"inputs", "defaults_used", "models" {MODEL: {parameters, fit, signal_region {prediction, sigma_stat},
validation {observed, predicted, sigma, p_value, passed}}}, "envelope" {low, high, interval, models,
gaussian_sigma, note}, "handover", "warnings", "method_kind", "label".
"assumption_ledger" (hep-statistics T2; contracts/tool_contracts/tail_extrapolation.json through
core/stats/applicability_table.json; --applicability FILE): nominal-validated (fail: the nominal model's fit converged
and it passed its validation), extrapolation-within-declared-maximum (warn) and model-uncertainty-assessed (warn: at
least two models passed, so the envelope has a width), sf-range-within-max-range (refuse) and sf-fit-describes-factors (warn),
both for target sf only: a background tail has no correction factor, so for it their pass means "does not apply", not that a
check was made; the warnings are the ones listed above.

Target sf. A correction factor SF(x) = eff_data / eff_MC, or any other factor with a covariance, is fitted in the
control region and extrapolated to points up to a declared end; there is no signal region and no count.
  Fit: with "correction_factors", the output file of hep-detector's efficiency_correction_factors.py, the binomial
  likelihood of the data and MC counts of each bin (weighted MC: effective counts), with the MC efficiency of each bin
  free; with "factors", a chi-square with their covariance. Families: constant, linear (in x), log-linear and
  log-quadratic (polynomials in ln x), plugin (value(theta, x) and START from a user file, only with --allow-plugin).
  Systematic covariances of the factors do not enter the fit weights; they are propagated through the fit to every point.
  Validation: each family is refitted without the validation region, and the weighted mean deviation of the factors
  measured there is tested (two-sided, Gaussian, its error from the predicted factors and the fit). It passes when
  p >= validation_alpha. Deviations of opposite sign cancel in it; the goodness of fit in the control region sees them, and
  a p-value below 0.01 gives a warning (sf-fit-describes-factors). It includes the systematic covariances.
  The envelope and its prescription are those above, for each point.
  Range: "start" (in the control region: from there on the fitted factor is used) and "max_range" (the last value of x
  that may be used; its side of start gives the direction) are fixed before the result is seen. A point beyond max_range
  is refused: no point gets a value. An extrapolation without a validation region is rejected, and so is a control region
  whose first or last bin has no factor: it ends where the measured factors end.
  Bin positions: x is taken from the input. efficiency_correction_factors.py writes the middle of each bin in its mode
  binned and the geometric mean for its log models; for a log family give it the x you want.
  Limits: a change of the factor that sets in beyond the control region cannot be seen by any test here; max_range is the
  user's statement of how far the families hold. Intervals are symmetric first-order ones.
Input JSON: {"target": "sf", "variable": TEXT, "correction_factors": PATH (relative to this file) or "factors": {"edges",
             "values", "covariance": statistical, "x"?: [one per bin], "systematics"?: {NAME: covariance}},
             "control_region": [lo, hi], "validation_region": [lo, hi], "start": X, "max_range": X,
             "evaluate_at": [x, ...], "models": ["constant", "linear", "log-linear", "log-quadratic", "plugin"],
             "nominal": MODEL, "validation_alpha", "cl", "envelope_prescription"?, "plugin"? as above}
Output JSON: "points" [{x, region}], "models" {MODEL: {fit, validation {deviation, sigma, p_value, passed}, points {value,
sigma_stat, sigma_syst, interval}}}, "envelope" (lists over the points), "handover" {value, covariance,
build_covariance_sources: relative errors for build_covariance.py build}, and the common entries above.
Exit codes: 0 ok; 1 failed (the nominal model's fit or validation failed) or refused (a point beyond max_range);
2 bad input (also a bad --applicability file); 3 NumPy or SciPy missing, or the applicability declaration is missing (incomplete).
Run: python3 <plugin root>/skills/hep-statistics/scripts/tail_extrapolation.py --input tail.json [--allow-plugin]
Requires NumPy and SciPy (not needed for --help).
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

sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.status import add_status_argument, exit_code  # noqa: E402
from core.stats import background_families as _BF  # noqa: E402

LABEL = "[General method]"
_PLUGIN_USED: dict = {}  # resolved paths of the plugin files used in this run, cleared by main() (extension_components, R8)
FAMILIES = ("exponential", "power-law", "exp+power", "plugin")
PRESCRIPTIONS = {"half-range": 2.0, "uniform": math.sqrt(12.0)}


class InputError(ValueError):
    """A refused input (exit 2)."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


# ------------------------------------------------------------------ model families (bin integrals)
# The families are core/stats/background_families.py's part 1 (hep-statistics MOD-3: co-located there with the
# discrete_profile.py forms and the background_functions.py families, kept as they were); the names below are kept
# for existing callers.
_exp_int = _BF.exp_integral
_pow_int = _BF.pow_integral
_family = _BF.tail_family
_start = _BF.tail_start


# ------------------------------------------------------------------ input

def _region(doc, key, edges):
    r = doc.get(key)
    if not isinstance(r, list) or len(r) != 2 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in r):
        raise InputError(f"{key} must be [lo, hi]")
    lo, hi = float(r[0]), float(r[1])
    if not lo < hi or lo not in edges or hi not in edges:
        raise InputError(f"{key} boundaries must be bin edges with lo < hi")
    return lo, hi


def parse(doc: dict, base_dir: Path, allow_plugin: bool) -> dict:
    if not isinstance(doc, dict):
        raise InputError("the input must be a JSON object")
    edges, counts = doc.get("edges"), doc.get("counts")
    if not isinstance(edges, list) or len(edges) < 3 or not all(isinstance(e, (int, float)) for e in edges):
        raise InputError("edges must list at least three numbers")
    edges = [float(e) for e in edges]
    if any(b <= a for a, b in zip(edges, edges[1:])):
        raise InputError("edges must increase")
    if not isinstance(counts, list) or len(counts) != len(edges) - 1:
        raise InputError("counts must give one count per bin")
    for v in counts:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 or v != int(v):
            raise InputError("counts must be non-negative integers")
    cr, vr, sr = (_region(doc, k, edges) for k in ("control_region", "validation_region", "signal_region"))
    if not (cr[1] <= sr[0] or sr[1] <= cr[0]):
        raise InputError("the signal region must lie outside the control region")
    above = sr[0] >= cr[1]
    if not (cr[0] <= vr[0] and vr[1] <= cr[1]) or (vr[1] != cr[1] if above else vr[0] != cr[0]) or vr == cr:
        raise InputError("the validation region must lie inside the control region, at its edge facing the signal region")
    models = doc.get("models")
    if not isinstance(models, list) or not models or any(m not in FAMILIES for m in models) or len(set(models)) != len(models):
        raise InputError(f"models must list distinct families from {list(FAMILIES)}")
    if doc.get("nominal") not in models:
        raise InputError("nominal must be one of models")
    for key in ("max_extrapolation",):
        v = doc.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            raise InputError(f"{key} must be a number > 0 (no default)")
    alpha, cl = doc.get("validation_alpha"), doc.get("cl")
    for name, v in (("validation_alpha", alpha), ("cl", cl)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.0 < v < 1.0:
            raise InputError(f"{name} must lie in (0, 1) (no default)")
    presc = doc.get("envelope_prescription")
    if presc is not None and presc not in PRESCRIPTIONS:
        raise InputError(f"envelope_prescription must be one of {sorted(PRESCRIPTIONS)} or absent")
    x0 = cr[0]
    if any(m in ("power-law", "exp+power") for m in models) and min(cr[0], sr[0]) <= 0:
        raise InputError("a power law needs a positive variable")
    plugin = None
    if "plugin" in models:
        if not allow_plugin:
            raise InputError("a plugin model runs your Python file with your permissions; pass --allow-plugin")
        plugin = _load_plugin(doc.get("plugin", ""), base_dir)
    return {"edges": edges, "counts": [int(c) for c in counts], "cr": cr, "vr": vr, "sr": sr, "above": above,
            "models": models, "nominal": doc["nominal"], "max_extrapolation": float(doc["max_extrapolation"]),
            "alpha": float(alpha), "cl": float(cl), "prescription": presc, "x0": x0, "plugin": plugin,
            "variable": doc.get("variable")}


def _load_plugin(path_text, base_dir: Path, function="bin_integral", signature="bin_integral(theta, lo, hi)"):
    path = Path(str(path_text))
    path = path if path.is_absolute() else base_dir / path
    if not path.is_file():
        raise InputError(f"plugin file {path} not found")
    from core.provider.extensions import UserCodeError, exec_user_module  # the extension registry's loader (R8)
    try:
        plugin = exec_user_module(path, "tail_extrapolation_plugin")
    except UserCodeError as exc:  # user code
        raise InputError(f"plugin {path} failed to load: {exc if exc.original is None else exc.original}") from exc
    _PLUGIN_USED[str(path.resolve())] = function
    if not callable(getattr(plugin, function, None)) or not isinstance(getattr(plugin, "START", None), list):
        raise InputError(f"a plugin defines {signature} and a START list")
    return plugin


# ------------------------------------------------------------------ fit

def _bins(m, lo, hi):
    return [i for i, (a, b) in enumerate(zip(m["edges"], m["edges"][1:])) if a >= lo and b <= hi]


def _fit(m, name, idx):
    import numpy as np
    from scipy.optimize import minimize
    f, k = _family(name, m["x0"], m["plugin"])
    e, n = m["edges"], np.array([m["counts"][i] for i in idx], float)
    centers = [(e[i] + e[i + 1]) / 2 for i in idx]

    def nll(lt):
        t = np.exp(lt)
        try:
            mu = np.array([f(t, e[i], e[i + 1]) for i in idx], float)
        except (OverflowError, ValueError, ZeroDivisionError):
            return 1e300
        if not np.all(np.isfinite(mu)) or np.any(mu <= 0):
            return 1e300
        return float(np.sum(mu - n * np.log(mu)))
    start = np.log(np.maximum(np.asarray(_start(name, list(n), centers, m["x0"], m["plugin"]), float), 1e-12))
    best = None
    for method in ("Nelder-Mead", "BFGS"):
        res = minimize(nll, start if best is None else best.x, method=method,
                       options={"maxiter": 20000, "xatol": 1e-10, "fatol": 1e-12} if method == "Nelder-Mead" else {"gtol": 1e-8})
        if best is None or res.fun <= best.fun:
            best = res
    lt = best.x
    h = _hessian(nll, lt)
    try:
        cov = np.linalg.inv(h)
        ok = bool(np.all(np.isfinite(cov)) and np.all(np.linalg.eigvalsh((cov + cov.T) / 2) > 0) and best.fun < 1e299)
    except np.linalg.LinAlgError:
        cov, ok = None, False
    return {"f": f, "log_theta": lt, "cov": cov, "ok": ok, "nll": float(best.fun), "k": k}


def _hessian(fun, x, rel=1e-4):
    import numpy as np
    x = np.asarray(x, float)
    k = len(x)
    h = np.zeros((k, k))
    step = rel * np.maximum(np.abs(x), 1.0)
    for i in range(k):
        for j in range(i, k):
            ei, ej = np.zeros(k), np.zeros(k)
            ei[i], ej[j] = step[i], step[j]
            v = (fun(x + ei + ej) - fun(x + ei - ej) - fun(x - ei + ej) + fun(x - ei - ej)) / (4 * step[i] * step[j])
            h[i, j] = h[j, i] = v
    return h


def _predict(fit, lo, hi):
    """Integral over [lo, hi] and its delta-method sigma."""
    import numpy as np
    lt = fit["log_theta"]

    def g(v):
        return fit["f"](np.exp(v), lo, hi)
    mu = g(lt)
    if fit["cov"] is None:
        return mu, None
    grad = np.array([(g(lt + d) - g(lt - d)) / (2 * d[i]) for i, d in
                     enumerate(np.eye(len(lt)) * 1e-6 * np.maximum(np.abs(lt), 1.0))])
    var = float(grad @ fit["cov"] @ grad)
    return float(mu), math.sqrt(max(var, 0.0))


def _pvalue(n_obs: int, mu: float, sigma: float) -> float:
    """Two-sided p-value of n_obs for a Poisson mean known to mu +- sigma (Gauss-Hermite average, truncated at 0)."""
    import numpy as np
    from scipy.stats import poisson
    nodes, weights = np.polynomial.hermite_e.hermegauss(40)
    means = np.maximum(mu + sigma * nodes, 1e-300)
    w = weights / weights.sum()
    lower = float(np.sum(w * poisson.cdf(n_obs, means)))
    upper = float(np.sum(w * poisson.sf(n_obs - 1, means)))
    return min(1.0, 2.0 * min(lower, upper))


def _validation(m, name):
    cr, vr = m["cr"], m["vr"]
    keep = [i for i in _bins(m, *cr) if i not in _bins(m, *vr)]
    fit = _fit(m, name, keep)
    n_vr = int(sum(m["counts"][i] for i in _bins(m, *vr)))
    if not fit["ok"]:
        return {"observed": n_vr, "predicted": None, "sigma": None, "p_value": None, "passed": False,
                "reason": "the fit without the validation region failed"}, fit
    mu, sig = _predict(fit, *vr)
    p = _pvalue(n_vr, mu, sig or 0.0)
    return {"observed": n_vr, "predicted": mu, "sigma": sig, "p_value": p, "passed": p >= m["alpha"]}, fit


def analyse(doc: dict, base_dir: Path | None = None, allow_plugin: bool = False) -> dict:
    from statistics import NormalDist
    if isinstance(doc, dict) and "target" in doc:
        if doc["target"] != "sf":
            raise InputError('target must be "sf", or absent for a background tail')
        return _analyse_sf(doc, base_dir or Path.cwd(), allow_plugin)
    m = parse(doc, base_dir or Path.cwd(), allow_plugin)
    z = NormalDist().inv_cdf(0.5 + m["cl"] / 2)
    out_models, warnings = {}, []
    for name in m["models"]:
        fit = _fit(m, name, _bins(m, *m["cr"]))
        val, _ = _validation(m, name)
        entry: dict = {"fit": {"converged": fit["ok"], "nll": fit["nll"]},
                       "parameters": [float(v) for v in __import__("numpy").exp(fit["log_theta"])],
                       "validation": val}
        if fit["ok"]:
            mu, sig = _predict(fit, *m["sr"])
            entry["signal_region"] = {"prediction": mu, "sigma_stat": sig,
                                      "interval": [mu - z * sig, mu + z * sig] if sig is not None else None}
        else:
            entry["signal_region"] = None
        out_models[name] = entry
    distance = (m["sr"][1] - m["cr"][1]) if m["above"] else (m["cr"][0] - m["sr"][0])
    if distance > m["max_extrapolation"]:
        warnings.append(f"extrapolation over {distance:g} exceeds the declared max_extrapolation {m['max_extrapolation']:g}")
    nom = out_models[m["nominal"]]
    failed = nom["signal_region"] is None or not nom["validation"]["passed"]
    usable = [k for k, v in out_models.items() if v["signal_region"] and v["validation"]["passed"]]
    if not usable:
        warnings.append("no model passed its validation; the envelope is empty")
        env: dict = {"low": None, "high": None, "interval": None, "models": [], "gaussian_sigma": None}
    else:
        mus = [out_models[k]["signal_region"]["prediction"] for k in usable]
        ivs = [out_models[k]["signal_region"]["interval"] or [out_models[k]["signal_region"]["prediction"]] * 2 for k in usable]
        env = {"low": min(mus), "high": max(mus), "interval": [min(i[0] for i in ivs), max(i[1] for i in ivs)],
               "models": usable, "gaussian_sigma": None}
        if m["prescription"]:
            env["gaussian_sigma"] = (env["high"] - env["low"]) / PRESCRIPTIONS[m["prescription"]]
        if len(usable) == 1 and not failed:  # a failed run gives no envelope, so no statement on its width
            warnings.append(f"only the model '{usable[0]}' passed its validation: the envelope has zero width by "
                            "construction (low = high" + (", gaussian_sigma = 0" if m["prescription"] else "")
                            + "); this is not a measured model uncertainty, the model uncertainty was not assessed")
    env["cl"] = m["cl"]
    env["note"] = ("the envelope between models is not converted into a Gaussian" if not m["prescription"] else
                   f"the envelope was converted with the declared prescription '{m['prescription']}'")
    if failed:  # a range over the other passing models undercovers and is no estimate: no numbers (FIX-TAIL-ENVELOPE-FAILED)
        env.update(low=None, high=None, interval=None, gaussian_sigma=None)
        env["note"] = (f"the nominal model '{m['nominal']}' failed its fit or its validation: no envelope is given (low, "
                       "high, interval and gaussian_sigma are null), because a range over the other models that passed "
                       "is not a background estimate; the per-model fits under models are diagnostics only")
    handover = None
    if not failed:
        b, s = nom["signal_region"]["prediction"], nom["signal_region"]["sigma_stat"] or 0.0
        s_tot = math.hypot(s, env["gaussian_sigma"]) if env["gaussian_sigma"] is not None else None
        handover = {"b": b, "sigma_b_stat": s, "sigma_b_with_prescription": s_tot,
                    "commands": [f"python3 <plugin root>/core/stats/poisson_diagnostics.py cls-limit --n N_OBS --b {b:.6g} "
                                 f"--sigma-b {s_tot if s_tot is not None else s:.6g}",
                                 f"python3 <plugin root>/core/stats/likelihood_limits.py profile-cls --n N_OBS --b {b:.6g} "
                                 f"--sigma-b {s_tot if s_tot is not None else s:.6g} --seed S"],
                    "note": "the statistical sigma only, unless an envelope prescription is declared; the envelope "
                            "itself is a model uncertainty to state next to the limit"}
    return {"variable": m["variable"], "models": out_models, "envelope": env, "handover": handover, "warnings": warnings,
            "nominal": m["nominal"], "failed": failed,
            "_applicability": {"distance": distance, "max_extrapolation": m["max_extrapolation"], "passing": len(usable)}, "method_kind": "binned Poisson maximum likelihood, delta method",
            "label": LABEL}


def validation_power(doc: dict, name: str) -> float:
    """Probability that `name` fails validation when the data are Poisson around the given counts (an Asimov data
    set of the true model): the model is fitted to the Asimov counts without the VR, and the rejection probability of
    the VR test is summed over the Poisson distribution of the true VR count."""
    from scipy.stats import poisson
    d = dict(doc)
    m = parse(dict(d, counts=[round(c) for c in d["counts"]]), Path.cwd(), False)
    m["counts"] = list(d["counts"])  # exact Asimov expectations for the fit
    keep = [i for i in _bins(m, *m["cr"]) if i not in _bins(m, *m["vr"])]
    fit = _fit(m, name, keep)
    mu, sig = _predict(fit, *m["vr"])
    true = sum(d["counts"][i] for i in _bins(m, *m["vr"]))
    lo, hi = int(max(0, true - 10 * math.sqrt(true) - 10)), int(true + 10 * math.sqrt(true) + 10)
    return float(sum(poisson.pmf(n, true) for n in range(lo, hi + 1) if _pvalue(n, mu, sig or 0.0) < m["alpha"]))


# ------------------------------------------------------------------ target sf: a data/MC correction factor
SF_FAMILIES = {"constant": 1, "linear": 2, "log-linear": 2, "log-quadratic": 3}  # number of parameters
SF_KEYS = ("target", "variable", "correction_factors", "factors", "control_region", "validation_region", "start",
           "max_range", "evaluate_at", "models", "nominal", "validation_alpha", "cl", "envelope_prescription", "plugin")
SF_STEPS = 200
SF_FIT_LEVEL = 0.01  # a fit with a smaller p-value does not describe the factors (warning)
SF_CONDITION = 1e10  # of the scaled information matrix, above which the parameters are not determined


def _is_number(v) -> bool:
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and abs(v) < 1e100


def _sf_vector(v, what, size=None, low=1):
    import numpy as np
    if not isinstance(v, list) or len(v) < low or not all(map(_is_number, v)) or (size is not None and len(v) != size):
        raise InputError(f"{what} must be a list of {size if size is not None else f'at least {low}'} finite numbers")
    return np.array(v, float)


def _sf_matrix(v, what, size):
    import numpy as np
    if not isinstance(v, list) or len(v) != size:
        raise InputError(f"{what} must be a {size} x {size} matrix")
    a = np.array([_sf_vector(row, what, size) for row in v])
    if not np.allclose(a, a.T, rtol=1e-9, atol=1e-300):
        raise InputError(f"{what} must be symmetric")
    if np.linalg.eigvalsh(a)[0] < -1e-10 * np.abs(a).max():
        raise InputError(f"{what} is not positive semi-definite")
    return (a + a.T) / 2


def _sf_counts(doc: dict) -> dict:
    """The bins, counts and covariance components of an efficiency_correction_factors.py output."""
    import numpy as np
    if not isinstance(doc, dict) or doc.get("status") != "ok" or not isinstance(doc.get("bins"), list):
        raise InputError("correction_factors must be an output of efficiency_correction_factors.py with status ok")
    edges = _sf_vector(doc.get("edges"), "correction_factors: edges", low=2)
    n = len(edges) - 1
    x, rows = _sf_vector(doc.get("x"), "correction_factors: x", n), doc["bins"]
    if len(rows) != n or not all(isinstance(r, dict) for r in rows):
        raise InputError("correction_factors: one entry of bins is needed per bin")
    counts, used = np.full((4, n), np.nan), []
    for i, row in enumerate(rows):
        measured, mc = row.get("data"), row.get("mc")
        if not isinstance(measured, dict) or not isinstance(mc, dict):
            raise InputError(f"correction_factors: bin {i} has no data and mc entries")
        if "efficiency" not in measured:  # the producer gives such a bin no factor
            continue
        try:
            eff = float(mc["efficiency"])
            if "total" in mc:
                events = float(mc["total"])
            elif 0.0 < eff < 1.0:
                events = eff * (1.0 - eff) / float(mc["efficiency_variance"])
            else:
                events = float(mc["total_sumw"]) ** 2 / float(mc["total_sumw2"])
            row_counts = [float(measured["pass"]), float(measured["total"]), eff * events, events]
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            raise InputError(f"correction_factors: bin {i} has unusable counts") from None
        k, t, m, w = row_counts
        if not all(map(math.isfinite, row_counts)) or not (0 <= k <= t and t > 0 and 0 < m <= w * (1 + 1e-12)):
            raise InputError(f"correction_factors: bin {i} has unusable counts")
        counts[:, i] = k, t, min(m, w), w
        used.append(i)
    cov = doc.get("covariance")
    if not isinstance(cov, dict) or cov.get("bins") != used or not isinstance(cov.get("components"), dict):
        raise InputError("correction_factors: the covariance does not belong to the bins that have a factor")
    if not used:
        raise InputError("correction_factors: no bin has a factor")
    syst = np.zeros((n, n))
    for name, block in cov["components"].items():
        if name != "statistical":
            syst[np.ix_(used, used)] += _sf_matrix(block, f"correction_factors: covariance component {name!r}", len(used))
    with np.errstate(invalid="ignore"):
        values = counts[0] / counts[1] / (counts[2] / counts[3])
    return {"edges": edges, "x": x, "used": used, "values": values, "counts": counts, "syst": syst, "stat": None}


def _sf_factors(doc: dict) -> dict:
    """Factors with a covariance from any other source; the fit is then a chi-square fit."""
    import numpy as np
    extra = set(doc) - {"edges", "x", "values", "covariance", "systematics"} if isinstance(doc, dict) else {"not an object"}
    if extra:
        raise InputError(f"factors: unknown entries {sorted(extra)}")
    edges = _sf_vector(doc.get("edges"), "factors: edges", low=2)
    n = len(edges) - 1
    x = _sf_vector(doc["x"], "factors: x", n) if "x" in doc else (edges[:-1] + edges[1:]) / 2
    stat = _sf_matrix(doc.get("covariance"), "factors: covariance", n)
    if np.diag(stat).min() <= 0 or np.linalg.cond(stat / np.sqrt(np.outer(np.diag(stat), np.diag(stat)))) > SF_CONDITION:
        raise InputError("factors: the covariance must be positive definite (put fully correlated parts in systematics)")
    parts = doc.get("systematics", {})
    if not isinstance(parts, dict):
        raise InputError("factors: systematics must be an object {name: covariance matrix}")
    syst = sum((_sf_matrix(v, f"factors: systematics {k!r}", n) for k, v in parts.items()), np.zeros((n, n)))
    return {"edges": edges, "x": x, "used": list(range(n)), "values": _sf_vector(doc.get("values"), "factors: values", n),
            "counts": None, "syst": syst, "stat": stat}


def _parse_sf(doc: dict, base_dir: Path, allow_plugin: bool) -> dict:
    import numpy as np
    extra = sorted(set(doc) - set(SF_KEYS))
    if extra:
        raise InputError(f"target sf: unknown entries {extra}; possible: {', '.join(SF_KEYS)}")
    if ("correction_factors" in doc) == ("factors" in doc):
        raise InputError("target sf needs either correction_factors (a file) or factors")
    source = None
    if "factors" in doc:
        m = _sf_factors(doc["factors"])
    else:
        if not isinstance(doc["correction_factors"], str):
            raise InputError("correction_factors must be the path of a JSON file")
        path = base_dir / doc["correction_factors"]
        raw = path.read_bytes()
        source = {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest()}
        content = json.loads(raw.decode("utf-8"))
        m = _sf_counts(content)
        source["status_label"] = content.get("status_label")
    edges, x = m["edges"], m["x"]
    if (np.diff(edges) <= 0).any() or ((x < edges[:-1]) | (x > edges[1:])).any():
        raise InputError("the edges must increase and each x must lie in its bin")
    cr = _region(doc, "control_region", list(edges))
    start, end = doc.get("start"), doc.get("max_range")
    if not _is_number(start) or not _is_number(end) or start == end:
        raise InputError("start and max_range must be two different values of the variable (no default)")
    if not cr[0] <= start <= cr[1]:
        raise InputError("start must lie in the control region: the fitted factor continues the measured ones from there")
    up = end > start
    if (end < cr[1]) if up else (end > cr[0]):
        raise InputError("max_range lies inside the control region: there is nothing to extrapolate")
    vr = None
    if doc.get("validation_region") is not None:
        vr = _region(doc, "validation_region", list(edges))
        if not (cr[0] <= vr[0] and vr[1] <= cr[1]) or (vr[1] != cr[1] if up else vr[0] != cr[0]) or vr == cr:
            raise InputError("the validation region must lie inside the control region, at its edge facing the extrapolation")
    points = _sf_vector(doc.get("evaluate_at"), "evaluate_at")
    if ((points < cr[0]) if up else (points > cr[1])).any():
        raise InputError("evaluate_at has points on the far side of the control region, where no extrapolation is declared")
    if vr is None and ((points > cr[1]) if up else (points < cr[0])).any():
        raise InputError("an extrapolation needs a validation_region; without one evaluate_at must stay in the control region")
    families = (*SF_FAMILIES, "plugin")
    models = doc.get("models")
    if not isinstance(models, list) or not models or any(not isinstance(k, str) or k not in families for k in models) \
            or len(set(models)) != len(models):
        raise InputError(f"models must list distinct families from {list(families)}")
    if doc.get("nominal") not in models:
        raise InputError("nominal must be one of models")
    if any(k.startswith("log") for k in models) and min(cr[0], float(points.min()), end) <= 0:
        raise InputError("the log families need a positive variable")
    alpha, cl = doc.get("validation_alpha"), doc.get("cl")
    for name, v in (("validation_alpha", alpha), ("cl", cl)):
        if not _is_number(v) or not 0.0 < v < 1.0:
            raise InputError(f"{name} must lie in (0, 1) (no default)")
    presc = doc.get("envelope_prescription")
    if presc is not None and presc not in PRESCRIPTIONS:
        raise InputError(f"envelope_prescription must be one of {sorted(PRESCRIPTIONS)} or absent")
    plugin = None
    if "plugin" in models:
        if not allow_plugin:
            raise InputError("a plugin model runs your Python file with your permissions; pass --allow-plugin")
        plugin = _load_plugin(doc.get("plugin", ""), base_dir, "value", "value(theta, x)")
    inside = [i for i in m["used"] if edges[i] >= cr[0] and edges[i + 1] <= cr[1]]
    in_vr = [i for i in inside if vr is not None and edges[i] >= vr[0] and edges[i + 1] <= vr[1]]
    if not inside or (vr is not None and not in_vr):
        raise InputError("no bin with a factor in the control or the validation region")
    if edges[inside[0]] != cr[0] or edges[inside[-1] + 1] != cr[1]:
        raise InputError("the first or last bin of the control region has no factor: the control region must end where the "
                         f"measured factors end, at most [{edges[inside[0]]:g}, {edges[inside[-1] + 1]:g}]")
    left_out = [i for i in range(len(x)) if edges[i] >= cr[0] and edges[i + 1] <= cr[1] and i not in inside]
    return {**m, "source": source, "cr": cr, "vr": vr, "bins_cr": inside, "bins_vr": in_vr, "left_out": left_out,
            "start": float(start), "end": float(end), "up": up, "points": points, "models": models,
            "nominal": doc["nominal"], "alpha": float(alpha), "cl": float(cl), "prescription": presc, "plugin": plugin,
            "variable": doc.get("variable"), "x0": float(np.exp(np.log(x[inside]).mean())) if cr[0] > 0 else None,
            "x_mean": float(x[inside].mean())}


def _sf_family(m, name):
    """(value(theta, x), derivatives(theta, x), start values) of a family; x is an array."""
    import numpy as np
    if name != "plugin":
        def basis(x):
            t = x - m["x_mean"] if name == "linear" else np.log(x / m["x0"]) if name.startswith("log") else x
            return np.stack([t ** p for p in range(SF_FAMILIES[name])], axis=-1)
        return (lambda theta, x: basis(x) @ theta), (lambda theta, x: basis(x)), None
    start = np.array([float(v) for v in m["plugin"].START])

    def value(theta, x):
        try:
            return np.array([float(m["plugin"].value([float(t) for t in theta], float(v))) for v in x])
        except Exception as exc:  # user code
            raise InputError(f"the plugin failed: {type(exc).__name__}: {exc}") from exc

    def derivatives(theta, x):
        steps = 1e-6 * np.maximum(np.abs(theta), 1e-3)
        return np.stack([(value(theta + d, x) - value(theta - d, x)) / (2 * s)
                         for s, d in zip(steps, np.diag(steps))], axis=-1)
    return value, derivatives, start


def _mc_efficiency(r, k, n, m, w):
    """The MC efficiency of each bin that maximizes the binomial likelihood of both samples at the factor r."""
    import numpy as np
    a, c = r * (n + w), k + m
    b = c * (1 + r) + (n - k) * r + (w - m)
    return np.minimum(2 * c / (b + np.sqrt(np.maximum(b * b - 4 * a * c, 0.0))), np.minimum(1.0, 1.0 / r))


def _binomial_variance(r, k, n, m, w):
    """Variance of the measured factor when the true one is r; half an event is the least number that fails."""
    import numpy as np
    e = _mc_efficiency(r, k, n, m, w)
    p = r * e
    return r ** 2 * (np.maximum(1 - p, 0.5 / n) / (n * p) + np.maximum(1 - e, 0.5 / w) / (w * e))


def _binomial_log_likelihood(p, e, k, n, m, w) -> float:
    from scipy.special import xlogy
    return float((xlogy(k, p) + xlogy(n - k, 1 - p) + xlogy(m, e) + xlogy(w - m, 1 - e)).sum())


def _sf_objective(m, idx):
    """factors -> (log-likelihood, its derivatives, expected information matrix), or None outside the domain; and the
    log-likelihood of a free factor in every bin."""
    import numpy as np
    if m["counts"] is None:
        weight, y = np.linalg.inv(m["stat"][np.ix_(idx, idx)]), m["values"][idx]
        return (lambda r: (-0.5 * float((y - r) @ weight @ (y - r)), weight @ (y - r), weight)), 0.0
    k, n, a, w = m["counts"][:, idx]

    def evaluate(r):
        if not (r > 0).all():
            return None
        e = _mc_efficiency(r, k, n, a, w)
        p = np.minimum(r * e, 1.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            slope = k / r - np.where(n > k, (n - k) * e / (1 - p), 0.0)
            at_limit = (k == n) & (r > 1) & (p >= 1 - 1e-12)  # the MC efficiency is then 1/r
            slope = np.where(at_limit, (w - a) / (r * (r - 1)) - a / r, slope)
        return _binomial_log_likelihood(p, e, k, n, a, w), slope, np.diag(1 / _binomial_variance(r, k, n, a, w))
    return evaluate, _binomial_log_likelihood(k / n, a / w, k, n, a, w)


def _sf_fit(m, name, idx) -> dict:
    """Maximum likelihood by Fisher scoring with step halving."""
    import numpy as np
    value, derivatives, theta = _sf_family(m, name)
    x = m["x"][idx]
    size = SF_FAMILIES[name] if theta is None else len(theta)
    bad = {"ok": False, "theta": None, "bins": idx}
    if len(idx) < size:
        return {**bad, "reason": f"{size} parameters, but only {len(idx)} bins"}
    if theta is None:
        theta = np.zeros(size)
        if m["counts"] is None:
            theta[0] = float(np.mean(m["values"][idx]))
        else:
            k, n, a, w = m["counts"][:, idx].sum(axis=1)
            theta[0] = k / n / (a / w)
    objective, saturated = _sf_objective(m, idx)
    now = objective(value(theta, x))
    if now is None or not math.isfinite(now[0]):
        return {**bad, "reason": "the fit has no valid starting point"}
    for _ in range(SF_STEPS):
        level, gradient, weight = now
        design = derivatives(theta, x)
        score, information = design.T @ gradient, design.T @ weight @ design
        scale = np.sqrt(np.maximum(np.diag(information), 0.0))
        if not np.isfinite(information).all() or not np.isfinite(score).all() or not (scale > 0).all() \
                or np.linalg.cond(information / np.outer(scale, scale)) > SF_CONDITION:
            return {**bad, "reason": "the bins do not determine the parameters"}
        cov = np.linalg.inv(information / np.outer(scale, scale)) / np.outer(scale, scale)
        cov = (cov + cov.T) / 2
        step = cov @ score
        if (np.abs(step) <= 1e-6 * np.sqrt(np.diag(cov))).all():
            free, statistic = len(idx) - size, max(0.0, 2 * (saturated - level))
            from scipy.stats import chi2
            return {"ok": True, "theta": theta, "cov": cov, "gain": cov @ design.T @ weight, "bins": idx, "value": value,
                    "derivatives": derivatives, "statistic": statistic, "freedom": free,
                    "p_value": float(chi2.sf(statistic, free)) if free else None}
        for _ in range(40):
            trial = objective(value(theta + step, x))
            if trial is not None and math.isfinite(trial[0]) \
                    and trial[0] - level >= 0.1 * float(score @ step) - 1e-12 * max(1.0, abs(level)):
                break
            step = step / 2
        else:
            break
        theta, now = theta + step, trial
    return {**bad, "reason": "the fit has no regular maximum, as happens when every event passes in some bins: use wider "
                             "bins"}


def _sf_goodness(m, fit) -> tuple[float, float | None]:
    """Statistic and p-value of the factors in the control region against the fit; None without degrees of freedom. The likelihood ratio
    (or chi-square) of the fit; with systematics, the chi-square of the residuals with their full covariance."""
    import numpy as np
    from scipy.stats import chi2
    idx = fit["bins"]
    if not fit["freedom"] or not m["syst"][np.ix_(idx, idx)].any():
        return fit["statistic"], fit["p_value"]
    x = m["x"][idx]
    fitted = fit["value"](fit["theta"], x)
    stat = m["stat"][np.ix_(idx, idx)] if m["counts"] is None else np.diag(_binomial_variance(fitted, *m["counts"][:, idx]))
    keep = np.eye(len(idx)) - fit["derivatives"](fit["theta"], x) @ fit["gain"]
    covariance = keep @ (stat + m["syst"][np.ix_(idx, idx)]) @ keep.T
    values, vectors = np.linalg.eigh((covariance + covariance.T) / 2)
    used = slice(len(idx) - fit["freedom"], None)  # the fit removes one direction per parameter
    along = vectors[:, used].T @ (m["values"][idx] - fitted)
    statistic = float((along ** 2 / values[used]).sum())
    return statistic, float(chi2.sf(statistic, fit["freedom"]))


def _sf_predict(m, fit, x):
    """Values at x with their statistical and systematic covariance (first order in the fitted factors)."""
    row = fit["derivatives"](fit["theta"], x)
    shift = row @ fit["gain"]  # change of the values per change of each fitted factor
    return fit["value"](fit["theta"], x), row @ fit["cov"] @ row.T, shift @ m["syst"][fit["bins"]][:, fit["bins"]] @ shift.T


def _sf_validate(m, name) -> dict:
    """The fit without the validation region against the factors measured there: one test of their common deviation."""
    import numpy as np
    from statistics import NormalDist
    vr = m["bins_vr"]
    fit = _sf_fit(m, name, [i for i in m["bins_cr"] if i not in vr])
    if not fit["ok"]:
        return {"deviation": None, "sigma": None, "p_value": None, "passed": False,
                "reason": "the fit without the validation region failed: " + fit["reason"]}
    x = m["x"][vr]
    predicted, cov, _ = _sf_predict(m, fit, x)
    if not (predicted > 0).all():
        return {"deviation": None, "sigma": None, "p_value": None, "passed": False,
                "reason": "the prediction in the validation region is not positive"}
    if m["counts"] is None:
        # covariance of the residuals y_vr - S y_fit, with the correlation between the two groups of bins
        fitted, shift = fit["bins"], fit["derivatives"](fit["theta"], x) @ fit["gain"]
        cross = shift @ m["stat"][np.ix_(fitted, vr)]
        total = m["stat"][np.ix_(vr, vr)] + shift @ m["stat"][np.ix_(fitted, fitted)] @ shift.T - cross - cross.T
    else:
        total = cov + np.diag(_binomial_variance(predicted, *m["counts"][:, vr]))
    shift = fit["derivatives"](fit["theta"], x) @ fit["gain"]
    both = np.hstack([np.eye(len(vr)), -shift])
    order = [*vr, *fit["bins"]]
    total = total + both @ m["syst"][np.ix_(order, order)] @ both.T
    weight = np.linalg.solve(total, np.ones(len(vr)))
    sigma = 1 / math.sqrt(weight.sum())
    deviation = float(weight @ (m["values"][vr] - predicted)) * sigma ** 2
    p_value = 2 * NormalDist().cdf(-abs(deviation) / sigma)
    return {"deviation": deviation, "sigma": sigma, "p_value": p_value, "passed": p_value >= m["alpha"]}


def _analyse_sf(doc: dict, base_dir: Path, allow_plugin: bool) -> dict:
    import numpy as np
    from statistics import NormalDist
    m = _parse_sf(doc, base_dir, allow_plugin)
    z = NormalDist().inv_cdf(0.5 + m["cl"] / 2)
    x, warnings, out_models, usable = m["points"], [], {}, {}
    beyond = (x > m["end"]) if m["up"] else (x < m["end"])
    refused = bool(beyond.any())
    if m["left_out"]:
        warnings.append(f"bins {m['left_out']} of the control region have no factor and do not enter the fits")
    for name in m["models"]:
        fit = _sf_fit(m, name, m["bins_cr"])
        check = _sf_validate(m, name) if m["vr"] is not None else None
        entry: dict = {"fit": {"converged": fit["ok"]}, "validation": check, "points": None}
        if fit["ok"]:
            fit["statistic"], fit["p_value"] = _sf_goodness(m, fit)
            entry["fit"].update(parameters=fit["theta"], covariance=fit["cov"], statistic=fit["statistic"],
                                degrees_of_freedom=fit["freedom"], p_value=fit["p_value"])
            if fit["p_value"] is not None and fit["p_value"] < SF_FIT_LEVEL:
                warnings.append(f"model {name} does not describe the factors in the control region (p = {fit['p_value']:.2g})")
            if not refused:
                value, stat, syst = _sf_predict(m, fit, x)
                sigma = np.sqrt(np.diag(stat) + np.diag(syst))
                entry["points"] = {"value": value, "sigma_stat": np.sqrt(np.diag(stat)), "sigma_syst": np.sqrt(np.diag(syst)),
                                   "interval": np.stack([value - z * sigma, value + z * sigma], axis=1)}
                if check is None or check["passed"]:
                    usable[name] = (value, sigma, stat + syst)
        else:
            entry["fit"]["reason"] = fit["reason"]
        out_models[name] = entry
    nominal = out_models[m["nominal"]]
    failed = not nominal["fit"]["converged"] or (nominal["validation"] is not None and not nominal["validation"]["passed"])
    passing = [k for k, v in out_models.items() if v["fit"]["converged"] and (v["validation"] is None or v["validation"]["passed"])]
    if len(passing) == 1 and not failed:
        warnings.append(f"only the model '{passing[0]}' can be used: the envelope has zero width by construction, the model "
                        "uncertainty was not assessed")
    if refused:
        warnings.append(f"evaluate_at has points beyond max_range = {m['end']:g}: no value is given")
    envelope: dict = {"low": None, "high": None, "interval": None, "gaussian_sigma": None, "models": passing, "cl": m["cl"]}
    handover = None
    region = ["extrapolated" if not m["cr"][0] <= v <= m["cr"][1] else "fitted" if (v >= m["start"]) == m["up"] or v == m["start"]
              else "before start" for v in x]
    if refused:
        envelope["note"] = "no envelope: a point lies beyond the declared maximum range"
    elif failed:
        envelope["note"] = (f"the nominal model '{m['nominal']}' failed its fit or its validation: no envelope is given; the "
                            "fits under models are diagnostics only")
    else:
        values = np.array([v for v, _, _ in usable.values()])
        sigmas = np.array([s for _, s, _ in usable.values()])
        low, high = values.min(axis=0), values.max(axis=0)
        envelope.update(low=low, high=high, note="the envelope between models is not converted into a Gaussian",
                        interval=np.stack([(values - z * sigmas).min(axis=0), (values + z * sigmas).max(axis=0)], axis=1))
        value, sigma, cov = usable[m["nominal"]]
        sources = []
        if (value > 0).all() and (sigma > 0).all():
            corr = np.clip(cov / np.outer(sigma, sigma), -1.0, 1.0)
            np.fill_diagonal(corr, 1.0)
            sources.append({"name": "correction factor: fit", "model": "matrix", "relative": sigma / value,
                            "correlation": (corr + corr.T) / 2})
        else:
            warnings.append("the factor is not positive, or its error vanishes, at some points: no sources are handed over")
        if m["prescription"]:
            spread = (high - low) / PRESCRIPTIONS[m["prescription"]]
            envelope.update(gaussian_sigma=spread, note="the envelope was converted with the declared prescription "
                                                        f"'{m['prescription']}'")
            if sources:
                sources.append({"name": "correction factor: model", "model": "full", "relative": spread / value})
        handover = {"value": value, "covariance": cov, "build_covariance_sources": sources,
                    "note": "sources for build_covariance.py build, one bin per point: relative errors, the same for the "
                            "factor and for a result divided by it. The model spread is a source only with an "
                            "envelope_prescription, as fully correlated; otherwise state the envelope next to the result"}
    return _plain({"target": "sf", "variable": m["variable"], "correction_factors": m["source"],
                   "x_reference": {"linear": m["x_mean"], "log": m["x0"]},
                   "points": [{"x": v, "region": g} for v, g in zip(x, region)],
                   "models": out_models, "envelope": envelope, "handover": handover, "warnings": warnings,
                   "nominal": m["nominal"], "failed": failed and not refused,
                   "_applicability": {"validated": None if not failed and m["vr"] is None else not failed,
                                      "distance": max(0.0, float((x - m["cr"][1]).max() if m["up"] else (m["cr"][0] - x).max())),
                                      "max_extrapolation": abs(m["end"] - (m["cr"][1] if m["up"] else m["cr"][0])),
                                      "passing": len(passing), "refused": refused,
                                      "describes": _describes(nominal["fit"].get("p_value"))},
                   "method_kind": ("binomial maximum likelihood of data and MC" if m["counts"] is not None else "chi-square")
                   + " with declared families, first-order propagation", "label": LABEL})


def _describes(p_value) -> bool | None:
    """Whether the nominal fit describes the factors of the control region; None when that cannot be tested."""
    return None if p_value is None else bool(p_value >= SF_FIT_LEVEL)


def _plain(v):
    import numpy as np
    if isinstance(v, dict):
        return {k: _plain(w) for k, w in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_plain(w) for w in v]
    return v.item() if isinstance(v, np.generic) else v


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", required=True, help="JSON input (format above)")
    ap.add_argument("--allow-plugin", action="store_true", help="run the user file named by 'plugin' (your code)")
    add_status_argument(ap)
    from core.stats import applicability
    applicability.add_argument(ap)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    inputs = {k: v for k, v in vars(args).items() if k != "status"}
    defaults = [k for k in ("status",) if f"--{k}" not in given]
    status, body, ctx = "ok", {}, None
    _PLUGIN_USED.clear()  # extension_components names only the plugin of this run, also when main() is called again
    try:
        try:
            import numpy  # noqa: F401
            import scipy  # noqa: F401
        except ImportError:
            status, body = "missing-dependency", {"error": "NumPy and SciPy are required: pip install numpy scipy"}
        else:
            try:
                ctx = applicability.Context(applicability.load(ENTRY, "extrapolate"),
                                            applicability.read_options(args.applicability, InputError),
                                            error=InputError)
            except applicability.DeclarationMissing as exc:
                print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                                  "error": str(exc)}, indent=1))
                return 3
            path = Path(args.input)
            body = analyse(json.loads(path.read_text(encoding="utf-8")), path.resolve().parent, args.allow_plugin)
            failed, facts = body.pop("failed"), body.pop("_applicability")
            if failed:
                status = "failed"
            _apply(ctx, failed, facts, body["warnings"])
            if _PLUGIN_USED:  # additive record of the --allow-plugin model (R8; unlabeled in phase 2)
                from core.provider.extensions import legacy_plugin_record
                body["extension_components"] = [legacy_plugin_record("model", p, f) for p, f in _PLUGIN_USED.items()]
    except OSError as exc:
        status, body = "rejected", {"error": f"cannot read {exc.filename or args.input}: {exc}"}
    except (InputError, ValueError, TypeError) as exc:
        status, body = "rejected", {"error": str(exc)}
    out = {"status": status, "status_label": args.status, "inputs": inputs, "defaults_used": defaults, **body}
    if ctx is not None and status in ("ok", "failed"):
        out = ctx.finish(out)
    print(json.dumps(out, indent=1))
    return exit_code(out["status"])


ENTRY = "skills/hep-statistics/scripts/tail_extrapolation.py"  # key of the declaration in the applicability table


def _apply(ctx, failed: bool, facts: dict, warnings: list) -> None:
    """The declared conditions (T2), from the analysis; their texts are already in the run's warnings list."""
    ctx.check("nominal-validated", facts.get("validated", not failed),
              message="the nominal model's fit failed or it failed its validation: its prediction is not a "
                      + ("correction factor" if "refused" in facts else "background estimate"))
    ctx.check("extrapolation-within-declared-maximum", facts["distance"] <= facts["max_extrapolation"],
              evidence={"distance": facts["distance"], "max_extrapolation": facts["max_extrapolation"]})
    ctx.check("model-uncertainty-assessed", facts["passing"])
    ctx.check("sf-range-within-max-range", not facts.get("refused", False))
    ctx.check("sf-fit-describes-factors", facts.get("describes", True))
    ctx.warnings = [w for w in ctx.warnings if not w.split(": ", 1)[0] in ctx.conditions]  # listed in warnings already


# ------------------------------------------------------------------ model-spec/1 adapter (R1b)
MODEL_SPEC_ID = "tail-extrapolation"


def _model_spec_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter of the control-region fit of _fit(): -ln L = sum_i (mu_i - n_i ln mu_i) over the bins given
    (ln n! dropped), mu_i = bin_integral(theta, lo_i, hi_i) of the family in metadata.provenance.tail_extrapolation_model
    (exponential, power-law, exp+power, or plugin with metadata.provenance.plugin, only with allow_plugin), x0 from
    metadata.provenance.x0 (the tool's control-region start). Data blocks: edges (bins + 1) and counts (bins), the
    fitted bins only. The tool fits log theta; the parameter table is theta (> 0), the same NLL. Values the tool maps
    to 1e300 (an overflow, a mean <= 0) are +inf. No toy generator (the tool draws none)."""
    from core.stats.model_spec import Binding, ModelSpecError
    prov = (doc.get("metadata") or {}).get("provenance") or {}
    name, x0 = prov.get("tail_extrapolation_model"), prov.get("x0")
    if name not in FAMILIES:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: metadata.provenance.tail_extrapolation_model must be one of {list(FAMILIES)}")
    if isinstance(x0, bool) or not isinstance(x0, (int, float)) or not math.isfinite(x0):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: metadata.provenance.x0 must be a number")
    if name in ("power-law", "exp+power") and x0 <= 0:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: a power law needs x0 > 0")
    plugin = None
    if name == "plugin":
        if not allow_plugin:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: a plugin model runs your Python file with your permissions: pass "
                                 "allow_plugin (--allow-plugin)")
        try:
            plugin = _load_plugin(prov.get("plugin", ""), Path(base_dir) if base_dir is not None else Path.cwd())
        except InputError as exc:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: {exc}") from exc
    for k in ("edges", "counts"):
        if k not in blocks:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: data block {k} is missing")
    edges = [float(v) for v in blocks["edges"]]
    nb = len(edges) - 1
    if nb < 1 or len(blocks["counts"]) != nb or any(b <= a for a, b in zip(edges, edges[1:])):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: edges must increase and give one more value than counts")
    f, k = _family(name, float(x0), plugin)
    if k != len(doc.get("parameters") or []):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: model {name} has {k} parameters, the table lists "
                             f"{len(doc.get('parameters') or [])}")

    def means(th):
        if any(not t > 0 for t in th):
            return None
        try:
            mu = [float(f(th, edges[i], edges[i + 1])) for i in range(nb)]
        except (OverflowError, ValueError, ZeroDivisionError):
            return None
        return mu if all(math.isfinite(v) and v > 0 for v in mu) else None

    def nll(th, b):
        mu = means(th)
        if mu is None:
            return math.inf
        return math.fsum(v - n * math.log(v) for v, n in zip(mu, b["counts"]))

    def magnitude(th, b):
        mu = means(th)
        return math.inf if mu is None else math.fsum(abs(n * math.log(v)) + v for v, n in zip(mu, b["counts"]))

    return Binding(nll, dict(blocks), {"edges": [nb + 1], "counts": [nb]}, magnitude, None, None, (), "python-random",
                   None, {"tool": "tail_extrapolation.py _fit", "model": name}), None


def register_model_spec_adapter() -> None:
    """Register the tail-extrapolation adapter (model-spec/1); idempotent."""
    from core.stats.model_spec import register_adapter
    register_adapter(MODEL_SPEC_ID, _model_spec_factory)


register_model_spec_adapter()

if __name__ == "__main__":
    sys.exit(main())
