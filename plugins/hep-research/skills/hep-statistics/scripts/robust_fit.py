#!/usr/bin/env python3
"""Robust likelihoods (Student-t, Huber), errors-in-variables fits and outlier diagnostics for curve fits to points
with known errors (hep-statistics MOD-6).

Purpose: fit y = f(x; theta) when some points are outliers (a heavy-tailed or contaminated error distribution), when
x has errors of its own, or to find the points that pull an ordinary chi2 fit. The engine is core/stats/robust.py.

Subcommands (each is an operation of contracts/tool_contracts/robust_fit.json):
  fit       --loss gauss | huber | student-t. gauss is the ordinary chi2 fit (Hessian errors; warned when a
            standardized residual is beyond the Bonferroni level, gaussian-residuals). huber (--huber-k, default 1.345:
            efficiency 0.95 at the Gaussian) is an M-estimator: its covariance is the sandwich, never the Hessian.
            student-t (--nu, default 4, fixed) is a likelihood with heavier tails; its rho is not convex, so the fit
            starts from the start values, the least-squares and the Huber solutions and reports the distinct minima.
            Intervals of huber and student-t are calibrated with toys (--toys N --seed S) generated at the fitted point
            from the DECLARED contamination model (input key contamination); without toys the run is incomplete
            (exit 3, interval-toy-calibrated): the Gaussian interval is shown for comparison only, never as the result.
  eiv       errors in x and y (sigma_x, sigma_y): the true x of every point is a nuisance parameter profiled in the fit
            (orthogonal-distance regression, chi2 with n - p degrees of freedom). No shared error scale is fitted
            (with x profiled per point its maximum-likelihood estimate is inconsistent, Neyman-Scott; "fit_scale": true
            is rejected); a nonlinear model is biased at order sigma_x^2, so the interval is the toy-calibrated one
            (--toys, Wilks not assumed) and the toy bias is reported (eiv-bias-small warns above 0.2 toy sd).
  outliers  the fit (--loss, default gauss), then per point: standardized residual r / sqrt(1 - h), leverage h,
            leave-one-out residual, its p-value and Bonferroni-adjusted p (flagged below --alpha, default 0.05), and
            the parameter shifts in standard errors when the point is left out. Points are never removed.

Input JSON (--input):
  fit, outliers: {"x": [n], "y": [n], "sigma": [n] (> 0, the standard deviation of each y), "model": {"family":
    "polynomial" | "gaussian-peak" | "exponential" | "power-law", "order" (polynomial, 0-5, default 1),
    "background_order" (gaussian-peak, 0-2, default 0), "x0" (default 0; the power law's pivot, > 0, default 1)},
    "start": [p] (optional; recommended for gaussian-peak), "contamination" (fit with --toys): {"kind": "gaussian"} |
    {"kind": "student-t", "nu"} | {"kind": "mixture", "fraction" (< 0.5), "width", "shift" (default 0)} (outlier
    component N(shift, width^2) in units of sigma_i)}.
  eiv: {"x", "y", "sigma_x": [n] (> 0), "sigma_y": [n] (> 0), "model", "start" (optional), "fit_scale" (optional;
    true is rejected)}.
Model parameters (user units): polynomial c0..ck of (x - x0)^j; gaussian-peak area, mean, width (> 0), b0..bm
of (x - x0)^j; exponential amplitude A, slope b of A exp(-b (x - x0)); power-law amplitude A, index gamma of
A (x / x0)^-gamma (x > 0).
Output JSON: status, label, operation, model, loss, settings, parameters [{name, value, se_approx, approx_interval,
interval}] (interval: the toy-calibrated one; null when not calibrated, except for gauss, whose interval is the chi2
Hessian one), covariance_approx, sandwich (student-t), objective, minima, edm, converged, calibration {n_toys,
n_failed, failure_fraction, cl, interval, bias, bias_error, toy_sd, sd_over_se, contamination, seed}, residuals;
eiv: chi2, ndf, p_value, xi, neyman_scott_scale_mle (reference only); outliers: points, flagged; assumption_ledger,
warnings. Applicability conditions are declared in the tool contract (core/stats/applicability_table.json);
--applicability FILE gives overrides and declarations (skills/hep-statistics/references/applicability.md).
Usage:
  python3 robust_fit.py fit --input points.json --loss huber --toys 500 --seed 1
  python3 robust_fit.py eiv --input xy.json --toys 500 --seed 2
  python3 robust_fit.py outliers --input points.json
Exit codes: 0 ok; 1 failed (the fit did not converge, the curvature is not positive definite); 2 rejected input
(including a shared error scale requested in eiv, or toys without a declared contamination model); 3 incomplete
(robust or errors-in-variables intervals without toy calibration, NumPy or SciPy missing).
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
import json
import math
import sys
from pathlib import Path

ENTRY = "skills/hep-statistics/scripts/robust_fit.py"
LABEL = "[General method]"
OPERATIONS = ("fit", "eiv", "outliers")
MAX_POINTS = 5000          # fit points (o): validated runtime
MAX_EIV_POINTS = 500       # eiv points (o): dense (2n) x (n + p) Jacobian
MAX_OUTLIER_POINTS = 1000  # outliers points (o): n leave-one-out refits
MAX_TOYS = 10_000          # calibration toys (partitioning)
CALIBRATION_TOLERANCE = 0.1   # [Proposal] approximate endpoints within 0.1 of the calibrated half-width: "holds"
FIT_KEYS = {"x", "y", "sigma", "model", "start", "contamination"}
EIV_KEYS = {"x", "y", "sigma_x", "sigma_y", "model", "start", "fit_scale"}
MODEL_KEYS = {"family", "order", "background_order", "x0"}


class RobustInputError(ValueError):
    """A rejected input (exit 2)."""


def _plugin_import(name: str):
    """core.stats.<name>, imported when first used (the plugin root is added to sys.path only if needed)."""
    import importlib
    try:
        return importlib.import_module(f"core.stats.{name}")
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        return importlib.import_module(f"core.stats.{name}")


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise RobustInputError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise RobustInputError(f"cannot read {path}: {exc}") from None
    except ValueError as exc:
        raise RobustInputError(f"cannot parse {path}: {exc}") from None
    if not isinstance(doc, dict):
        raise RobustInputError("the input is a JSON object")
    return doc


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _vector(doc, key, n=None, positive=False):
    v = doc.get(key)
    if not (isinstance(v, list) and v and all(_num(t) for t in v)):
        raise RobustInputError(f"{key} is a non-empty list of finite numbers")
    if n is not None and len(v) != n:
        raise RobustInputError(f"{key} has {len(v)} entries, x has {n}")
    if positive and any(t <= 0 for t in v):
        raise RobustInputError(f"{key} entries are > 0")
    return [float(t) for t in v]


def _model(doc):
    R = _plugin_import("robust")
    m = doc.get("model")
    if not isinstance(m, dict) or "family" not in m:
        raise RobustInputError("model is {family, order | background_order, x0}")
    extra = set(m) - MODEL_KEYS
    if extra:
        raise RobustInputError(f"model: unknown key(s) {', '.join(sorted(extra))}")
    fam = m["family"]
    x0 = m.get("x0", 1.0 if fam == "power-law" else 0.0)
    try:
        return R.Model(fam, order=m.get("order", 1), background_order=m.get("background_order", 0), x0=x0)
    except R.RobustError as exc:
        raise RobustInputError(str(exc)) from None


def _start(doc, model):
    s = doc.get("start")
    if s is None:
        return None
    if not (isinstance(s, list) and len(s) == model.n_params and all(_num(t) for t in s)):
        raise RobustInputError(f"start is a list of {model.n_params} finite numbers ({', '.join(model.names)})")
    for i in model.positive:
        if s[i] <= 0:
            raise RobustInputError(f"start: {model.names[i]} is > 0")
    return [float(t) for t in s]


def _keys(doc, allowed, what):
    extra = set(doc) - allowed
    if extra:
        raise RobustInputError(f"{what}: unknown key(s) {', '.join(sorted(extra))}")


def _points(doc, cap_name, cap):
    x = _vector(doc, "x")
    if len(x) > cap:
        _plugin_import("_caps").exceed(cap_name, len(x), cap, RobustInputError, f"at most {cap} points")
    return x


def _settings(args) -> dict:
    s = {"cl": args.cl}
    if getattr(args, "loss", None) is not None:
        s["loss"] = args.loss
        if args.loss == "huber":
            s["huber_k"] = args.huber_k
        if args.loss == "student-t":
            s["nu"] = args.nu
    return s


def _params(model, theta, se, z, interval=None):
    rows = []
    for j, name in enumerate(model.names):
        row = {"name": name, "value": float(theta[j]),
               "se_approx": float(se[j]) if se is not None else None,
               "approx_interval": [float(theta[j] - z * se[j]), float(theta[j] + z * se[j])] if se is not None else None,
               "interval": interval[j] if interval is not None else None}
        rows.append(row)
    return rows


def _z(cl: float) -> float:
    from scipy.special import ndtri
    return float(ndtri(0.5 + 0.5 * cl))


def _calibration_outcome(params, cal) -> dict:
    """holds when every approximate endpoint lies within CALIBRATION_TOLERANCE of the calibrated half-width."""
    worst = 0.0
    for row, iv in zip(params, cal["interval"]):
        if iv is None or row["approx_interval"] is None:
            return {"outcome": "undecided", "verdict": "a calibrated or approximate interval is missing"}
        half = 0.5 * (iv[1] - iv[0])
        if not half > 0:
            return {"outcome": "undecided", "verdict": "zero-width calibrated interval"}
        worst = max(worst, abs(row["approx_interval"][0] - iv[0]) / half, abs(row["approx_interval"][1] - iv[1]) / half)
    holds = worst <= CALIBRATION_TOLERANCE
    out = {"outcome": "holds" if holds else "fails", "tolerance": CALIBRATION_TOLERANCE,
           "verdict": f"largest endpoint difference {worst:.3g} of the calibrated half-width"}
    if not holds:
        out["method_switched_to"] = "toy-calibrated interval (studentized parametric bootstrap)"
    return out


def _toy_checks(ctx, cal, n_toys):
    ctx.check("toy-failure-rate", cal["failure_fraction"], evidence={"n_failed": cal["n_failed"], "n_toys": n_toys},
              message=f"{cal['n_failed']} of {n_toys} calibration toys did not converge: the calibrated interval "
                      "ignores them (it is conditional on convergence)")
    ctx.check("enough-toys", n_toys, message=f"{n_toys} calibration toys: the toy quantiles of the interval are noisy")


# ----------------------------------------------------------------------------- runs
class Run:
    def __init__(self, args, options: dict):
        self.args, self.options = args, options
        self.ctx = None

    def context(self, op: str):
        ap = _plugin_import("applicability")
        self.ctx = ap.Context(ap.load(ENTRY, op), self.options, error=RobustInputError)
        return self.ctx


def op_fit(run: Run, doc: dict) -> dict:
    import numpy as np
    R = _plugin_import("robust")
    args = run.args
    ctx = run.context("fit")
    _keys(doc, FIT_KEYS, "fit input")
    x = _points(doc, "points", MAX_POINTS)
    y, s = _vector(doc, "y", len(x)), _vector(doc, "sigma", len(x), positive=True)
    model = _model(doc)
    try:
        model.check_x(x)
    except R.RobustError as exc:
        raise RobustInputError(str(exc)) from None
    start = _start(doc, model)
    ctx.check("contamination-declared", not (args.toys and "contamination" not in doc),
              message="toys need the declared contamination model (input key contamination): the calibration must "
                      "generate from a stated error distribution, not a default")
    contamination = None
    if "contamination" in doc:
        try:
            contamination = R.check_contamination(doc["contamination"])
        except R.RobustError as exc:
            raise RobustInputError(str(exc)) from None
    ctx.check("independent-points", message="the points are assumed to have independent errors (no covariance); "
                                            "declare independent-points")
    loss = args.loss
    try:
        res = R.fit(model, x, y, s, loss, k=args.huber_k, nu=args.nu, start=start)
    except R.RobustError as exc:
        raise RobustInputError(str(exc)) from None
    out = {"operation": "fit", "model": model.record(), "loss": loss, "settings": _settings(args)}
    ctx.check("fit-converged", bool(res["converged"]),
              evidence={"edm": res.get("edm"), "positive_definite": res.get("positive_definite")},
              message="the fit did not converge (EDM above 1e-5, or the curvature is not positive definite)")
    if res["theta"] is None or res.get("se") is None:
        out["message"] = res.get("message")
        return out
    z = _z(args.cl)
    params = _params(model, res["theta"], res["se"], z)
    out.update(objective=res["objective"], edm=res["edm"], converged=res["converged"], minima=res["minima"],
               covariance_approx=res["approx_cov"].tolist(), residuals=[float(v) for v in res["residuals"]])
    if loss == "student-t" and res["cov"]["sandwich"] is not None:
        out["sandwich"] = res["cov"]["sandwich"].tolist()
    ctx.check("unique-minimum", bool(res["unique_minimum"]), evidence={"minima": len(res["minima"])},
              message="another minimum lies within Delta(-ln L) 0.5 and more than one standard error away: the "
                      "estimate depends on the start (a non-convex loss with ambiguous data)")
    lev = res["cov"].get("leverage")
    if loss != "gauss":
        ctx.check("leverage-bounded", float(np.max(lev)) if lev is not None else None,
                  message="a point with leverage above the threshold: an M-estimator bounds the influence of large "
                          "residuals, not of points far out in x, so such a point can still dominate the fit")
    if loss == "gauss":
        from scipy.special import ndtr
        std = res["residuals"] / np.sqrt(np.clip(1.0 - lev, 1e-12, None)) if lev is not None else res["residuals"]
        p_min = float(min(1.0, 2.0 * ndtr(-np.max(np.abs(std))) * len(x)))
        ctx.check("gaussian-residuals", p_min,
                  evidence={"max_abs_standardized_residual": float(np.max(np.abs(std))), "p_bonferroni": p_min},
                  message="a standardized residual is beyond the Bonferroni level: the chi2 estimate is pulled by an "
                          "outlying point; use --loss huber or student-t (or the outliers operation)")
        for row in params:
            row["interval"] = row["approx_interval"]
        out["parameters"] = params
        out["interval_method"] = "chi2 Hessian (Gaussian errors)"
        return out
    cal = None
    if args.toys:
        if args.seed is None:
            raise RobustInputError("--toys needs --seed")
        cal = R.calibrate(model, x, s, res, contamination, loss=loss, n_toys=args.toys, seed=args.seed,
                          k=args.huber_k, nu=args.nu, cl=args.cl)
        cal["contamination"], cal["seed"] = contamination, args.seed
        _toy_checks(ctx, cal, args.toys)
    calibration = None
    if cal is not None:
        if cal["interval"] is None:
            calibration = {"method": "studentized parametric bootstrap", "n_toys": args.toys, "outcome": "undecided",
                           "verdict": "fewer than two converged toys"}
        else:
            calibration = {"method": "studentized parametric bootstrap", "n_toys": args.toys,
                           **_calibration_outcome(params, cal)}
            for row, iv in zip(params, cal["interval"]):
                row["interval"] = iv
    ctx.check("interval-toy-calibrated", False, calibration=calibration,
              message="intervals of a robust loss are calibrated with toys from the declared contamination model; "
                      "the Gaussian interval (approx_interval) is not the result")
    out["parameters"] = params
    out["interval_method"] = ("toy-calibrated (studentized parametric bootstrap)" if cal is not None else
                              "none: not calibrated")
    if cal is not None:
        out["calibration"] = cal
    return out


def op_eiv(run: Run, doc: dict) -> dict:
    R = _plugin_import("robust")
    args = run.args
    ctx = run.context("eiv")
    _keys(doc, EIV_KEYS, "eiv input")
    fs = doc.get("fit_scale", False)
    if not isinstance(fs, bool):
        raise RobustInputError("fit_scale is true or false")
    ctx.check("shared-scale-not-fitted", not fs,
              message="with the true x of every point profiled, the maximum-likelihood estimate of a shared error "
                      "scale is inconsistent (Neyman-Scott: about half the true variance for a straight line); give "
                      "the errors, and read chi2 / ndf")
    x = _points(doc, "eiv points", MAX_EIV_POINTS)
    y = _vector(doc, "y", len(x))
    sx, sy = _vector(doc, "sigma_x", len(x), positive=True), _vector(doc, "sigma_y", len(x), positive=True)
    model = _model(doc)
    try:
        model.check_x(x)
    except R.RobustError as exc:
        raise RobustInputError(str(exc)) from None
    start = _start(doc, model)
    ctx.check("independent-points", message="the x and y errors are assumed independent between points and between "
                                            "x and y; declare independent-points")
    try:
        res = R.eiv_fit(model, x, y, sx, sy, start=start)
    except R.RobustError as exc:
        raise RobustInputError(str(exc)) from None
    out = {"operation": "eiv", "model": model.record(), "settings": _settings(args)}
    ctx.check("fit-converged", bool(res["converged"]),
              evidence={"edm": res.get("edm"), "positive_definite": res.get("positive_definite")},
              message="the errors-in-variables fit did not converge (EDM above 1e-5, or the curvature is not positive "
                      "definite)")
    if res["theta"] is None or res.get("se") is None:
        out["message"] = res.get("message")
        return out
    from scipy.stats import chi2 as chi2_dist
    pval = float(chi2_dist.sf(res["chi2"], res["ndf"]))
    z = _z(args.cl)
    params = _params(model, res["theta"], res["se"], z)
    out.update(chi2=res["chi2"], ndf=res["ndf"], p_value=pval, edm=res["edm"], converged=res["converged"],
               covariance_approx=res["cov"].tolist(), xi=[float(v) for v in res["xi"]],
               neyman_scott_scale_mle=R.neyman_scott_scale_mle(res["chi2"], res["n_points"]),
               chi2_per_ndf=res["chi2"] / res["ndf"])
    ctx.check("goodness-of-fit", pval, evidence={"chi2": res["chi2"], "ndf": res["ndf"], "p_value": pval},
              message="chi2 / ndf is improbable: the declared x or y errors do not describe the scatter (no shared "
                      "scale is fitted, Neyman-Scott); revisit the errors or the model")
    cal = None
    if args.toys:
        if args.seed is None:
            raise RobustInputError("--toys needs --seed")
        cal = R.eiv_calibrate(model, x, sx, sy, res, n_toys=args.toys, seed=args.seed, cl=args.cl)
        cal["seed"] = args.seed
        _toy_checks(ctx, cal, args.toys)
    calibration = None
    if cal is not None:
        if cal["interval"] is None:
            calibration = {"method": "studentized parametric bootstrap", "n_toys": args.toys, "outcome": "undecided",
                           "verdict": "fewer than two converged toys"}
        else:
            calibration = {"method": "studentized parametric bootstrap", "n_toys": args.toys,
                           **_calibration_outcome(params, cal)}
            for row, iv in zip(params, cal["interval"]):
                row["interval"] = iv
            ratio = max(abs(b) / sd for b, sd in zip(cal["bias"], cal["toy_sd"]) if sd > 0) if any(
                sd > 0 for sd in cal["toy_sd"]) else None
            ctx.check("eiv-bias-small", ratio, evidence={"max_abs_bias_over_toy_sd": ratio, "bias": cal["bias"]},
                      message="the toy bias of a parameter exceeds the threshold in toy standard deviations (the "
                              "order-sigma_x^2 bias of a nonlinear errors-in-variables fit); the calibrated interval "
                              "accounts for it only to first order")
    ctx.check("interval-toy-calibrated", False, calibration=calibration,
              message="errors-in-variables intervals are calibrated with toys (Wilks is not assumed: a nonlinear model "
                      "is biased at order sigma_x^2); the Hessian interval (approx_interval) is not the result")
    out["parameters"] = params
    out["interval_method"] = ("toy-calibrated (studentized parametric bootstrap)" if cal is not None else
                              "none: not calibrated")
    if cal is not None:
        out["calibration"] = cal
    return out


def op_outliers(run: Run, doc: dict) -> dict:
    R = _plugin_import("robust")
    args = run.args
    ctx = run.context("outliers")
    _keys(doc, FIT_KEYS, "outliers input")   # contamination is accepted and unused (the same file as fit)
    x = _points(doc, "outlier points", MAX_OUTLIER_POINTS)
    y, s = _vector(doc, "y", len(x)), _vector(doc, "sigma", len(x), positive=True)
    model = _model(doc)
    try:
        model.check_x(x)
    except R.RobustError as exc:
        raise RobustInputError(str(exc)) from None
    start = _start(doc, model)
    ctx.check("independent-points", message="the points are assumed to have independent errors; declare "
                                            "independent-points")
    try:
        res = R.fit(model, x, y, s, args.loss, k=args.huber_k, nu=args.nu, start=start)
    except R.RobustError as exc:
        raise RobustInputError(str(exc)) from None
    out = {"operation": "outliers", "model": model.record(), "loss": args.loss, "settings": _settings(args),
           "alpha": args.alpha}
    ctx.check("fit-converged", bool(res["converged"]),
              evidence={"edm": res.get("edm"), "positive_definite": res.get("positive_definite")},
              message="the fit of all points did not converge")
    if res["theta"] is None or res.get("se") is None:
        out["message"] = res.get("message")
        return out
    diag = R.outliers(model, x, y, s, res, loss=args.loss, k=args.huber_k, nu=args.nu)
    flagged = [p["index"] for p in diag["points"] if p["p_bonferroni"] is not None and p["p_bonferroni"] < args.alpha]
    out.update(parameters=_params(model, res["theta"], res["se"], _z(args.cl)), points=diag["points"],
               flagged=flagged, max_leverage=diag["max_leverage"])
    ctx.check("leave-one-out-refits", diag["n_failed_refits"] == 0, evidence={"failed": diag["n_failed_refits"]},
              message=f"{diag['n_failed_refits']} leave-one-out refits did not converge: their points have no deleted "
                      "residual")
    ctx.check("leverage-bounded", diag["max_leverage"],
              message="a point with leverage above the threshold: its own residual is small because it pulls the fit; "
                      "judge it by the leave-one-out residual and the parameter shifts")
    ctx.check("no-flagged-outliers", not flagged, evidence={"flagged": flagged},
              message=f"{len(flagged)} point(s) flagged at Bonferroni-adjusted p < {args.alpha}: they are reported, "
                      "never removed; refit with --loss huber or student-t rather than deleting them, and look for a "
                      "cause")
    return out


def execute(args, doc, options: dict) -> dict:
    run = Run(args, options)
    result = {"fit": op_fit, "eiv": op_eiv, "outliers": op_outliers}[args.command](run, doc)
    out = run.ctx.finish(result)
    out.update(_plugin_import("_caps").report())
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"fit": "Student-t, Huber or chi2 fit of a curve to points, robust intervals calibrated with toys",
             "eiv": "errors-in-variables fit (true x profiled per point), toy-calibrated interval and bias",
             "outliers": "standardized and leave-one-out residuals with Bonferroni p-values and parameter shifts"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        if name in ("fit", "outliers"):
            g.add_argument("--loss", choices=("gauss", "huber", "student-t"), required=(name == "fit"),
                           default=None if name == "fit" else "gauss", help="loss of the fit")
            g.add_argument("--huber-k", type=float, default=1.345, help="Huber constant in sigma (default 1.345)")
            g.add_argument("--nu", type=float, default=4.0, help="Student-t degrees of freedom, fixed (default 4)")
        if name in ("fit", "eiv"):
            g.add_argument("--toys", type=int, default=0, help="calibration toys (0: not calibrated, exit 3)")
            g.add_argument("--seed", type=int, default=None, help="seed of the toys (recorded)")
        if name == "outliers":
            g.add_argument("--alpha", type=float, default=0.05,
                           help="Bonferroni-adjusted p below which a point is flagged (default 0.05)")
        g.add_argument("--cl", type=float, default=0.6827, help="confidence level of the intervals (default 0.6827)")
        _plugin_import("_caps").add_argument(g)
        _plugin_import("applicability").add_argument(g)
    return p


def _reject(msg: str) -> int:
    print(json.dumps({"label": LABEL, "status": "rejected", "error": msg}))
    return 2


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    caps = _plugin_import("_caps")
    ap = _plugin_import("applicability")
    caps.allow_outside(args.allow_outside_validated_range)
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        print(json.dumps({"label": LABEL, "status": "incomplete",
                          "error": "NumPy and SciPy are required: pip install numpy scipy"}))
        return 3
    if not 0 < args.cl < 1:
        return _reject("--cl is in (0, 1)")
    huber_k, nu = getattr(args, "huber_k", None), getattr(args, "nu", None)
    if huber_k is not None and not (math.isfinite(huber_k) and huber_k > 0):
        return _reject("--huber-k is > 0")
    if nu is not None and not (math.isfinite(nu) and nu > 0):
        return _reject("--nu is > 0")
    if hasattr(args, "alpha") and not 0 < args.alpha < 1:
        return _reject("--alpha is in (0, 1)")
    if hasattr(args, "toys"):
        if args.toys < 0:
            return _reject("--toys is >= 0")
        if args.toys > MAX_TOYS:
            try:
                caps.refuse("toys", args.toys, MAX_TOYS, RobustInputError, f"at most {MAX_TOYS} toys per run; partition "
                            "the calibration", "partitioning")
            except RobustInputError as exc:
                return _reject(str(exc))
    try:
        options = ap.read_options(args.applicability, RobustInputError)
        out = execute(args, read_json(args.input), options)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except RobustInputError as exc:
        return _reject(str(exc))
    print(json.dumps({"label": LABEL, **out}, indent=1))
    from core.status import exit_code
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
