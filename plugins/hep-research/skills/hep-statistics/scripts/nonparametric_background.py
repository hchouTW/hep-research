#!/usr/bin/env python3
"""Nonparametric smooth backgrounds and detrending: Gaussian process, penalized spline and kernel density estimate,
with the mandatory spurious-signal test (hep-statistics MOD-5).

Purpose: model a smooth background without choosing a parametric family, extract a signal yield at a declared mass
on top of it, or detrend a spectrum (data minus the smooth background, with the background covariance). The
engines are core/stats/nonparametric.py (the GP hyperparameter posterior reuses core/simcal/vmodel_infer.py) and
core/stats/spurious_signal.py (shared with the choice of background function).

Subcommands (each is an operation of contracts/tool_contracts/nonparametric_background.json):
  gp-fit           binned spectrum: background = r (polynomial trend + squared-exponential Gaussian process), r a
                   fixed smooth reference (default log-quadratic fit to the spectrum, so the GP models relative
                   deviations of a falling spectrum; reference none: r = 1) (+ a Gaussian signal of
                   declared mass and width). The length scale is bounded below by 3 signal widths [Proposal]
                   (length-bound-vs-signal-width); the hyperparameters are fitted with the signal column in the model,
                   or on declared signal-free data (hyperparameter_data); their uncertainty is propagated (the result is
                   the mixture over the posterior grid; the value at the posterior mode is shown for comparison only).
  spline-fit       the same with a cubic P-spline (knot spacing >= 2 signal widths [Proposal], smoothing marginalized).
  spurious-signal  the signal yield fitted at each mass of a scan on a background-only template with the gp or spline
                   smoother (--method), compared with the DECLARED threshold; above it the smoother is refused (exit 1).
                   Its JSON output is the --spurious-signal input of gp-fit and spline-fit: a signal yield without it is
                   incomplete (exit 3); with it, the measured spurious signal (max |S_spur| over the scan) is carried as
                   a systematic: total_error = sqrt(error^2 + S_spur^2), also when it is below the threshold.
                   --mc-toys N --seed S adds the allowance for the upward bias of the scan maximum from the template's
                   own statistics (needed when the template's MC error at the maximum exceeds half the threshold).
  kde              unbinned events (optional non-negative weights) on a bounded support: Gaussian KDE with reflection
                   at both edges (--boundary none leaves the boundary bias: about half the density at a flat edge),
                   bandwidth by Silverman's or Scott's rule or a number, the smoothing-bias estimate h^2 f''/2, and the
                   bootstrap covariance of the bin expectations with the bandwidth re-selected in every replicate.

Input JSON (--input):
  gp-fit, spline-fit: {"edges": [n + 1], "y": [n], "kind": "counts" | "values", "variance": [n] (required for values;
    counts default to the iterated Poisson variance), "signal": {"mass", "width"} (optional), "trend_order": 0 | 1 | 2
    (default 1), "reference": "log-quadratic" (default) | "none", "extra_trend": [[n], ...] (optional columns, flat
    prior), "length_bounds": [lo, hi] (gp, optional),
    "knot_spacing": s (spline, optional), "amplitude_scale": s (optional; in units of the
    reference-scaled spectrum y / r), "hyperparameter_data": {"y": [n],
    "variance": [n] (optional)} (optional signal-free data on the same edges; declare hyperparameter-data-signal-free)}.
  spurious-signal: {"edges", "template": [n] (background only), "template_variance": [n] (optional, its MC variance),
    "data_variance": [n] (expected data variance per bin: the weights and the scale of the threshold),
    "signal_width": w, "masses": [m, ...] or {"start", "stop", "step"}, "threshold": {"kind":
    "fraction-of-data-error" | "events", "value"} (required, no default), and the settings keys of the fit
    (trend_order, reference, extra_trend, length_bounds, knot_spacing, amplitude_scale)}.
  kde: {"events": [x, ...], "weights": [w, ...] (optional, >= 0), "edges": [n + 1] (support and output bins)}.
Output JSON: status, label, operation, background {mean, error, covariance}, residuals, hyperparameters (mode,
quantiles, grid, effective grid points, resolved), signal {yield, error, error_within, error_between, yield_at_mode,
error_at_mode, spurious_systematic, total_error}, settings, settings_sha256; spurious-signal: rows, spurious_signal
(max_abs_yield, at_mass, mc_error_at_max, threshold_ratio, verdict), systematic; kde: bandwidth, density, expected,
expected_error, covariance, bias_estimate, max_relative_bias; assumption_ledger, warnings. The applicability
conditions are declared in the tool contract (core/stats/applicability_table.json); --applicability FILE gives
overrides and declarations (skills/hep-statistics/references/applicability.md).
Usage:
  python3 nonparametric_background.py spurious-signal --input template.json --method gp > spur.json
  python3 nonparametric_background.py gp-fit --input spectrum.json --spurious-signal spur.json
  python3 nonparametric_background.py kde --input events.json --resamples 199 --seed 1
Exit codes: 0 ok; 1 refused (spurious signal above the threshold, a length or knot bound below the declared multiple
of the signal width, the signal window outside the fit range, undeclared signal-free hyperparameter data) or failed
(the hyperparameter posterior not resolved on its grid); 2 rejected input; 3 incomplete (a signal yield without the
spurious-signal test, a template whose MC error needs --mc-toys, NumPy or SciPy missing).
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

ENTRY = "skills/hep-statistics/scripts/nonparametric_background.py"
LABEL = "[General method]"
OPERATIONS = ("gp-fit", "spline-fit", "spurious-signal", "kde")
MAX_BINS = 400            # validated runtime of the binned smoothers (o)
MAX_MASSES = 200          # scan masses (o)
MAX_EVENTS = 200_000      # kde events (o)
MAX_RESAMPLES = 5_000     # kde bootstrap replicates (partitioning)
MAX_MC_TOYS = 10_000      # spurious-signal template toys (partitioning)
MIN_RESAMPLES = 49
DEFAULT_RESAMPLES = 199
DEFAULT_ALLOWANCE_QUANTILE = 0.68  # [Proposal]
FIT_KEYS = {"edges", "y", "kind", "variance", "signal", "trend_order", "extra_trend", "length_bounds", "knot_spacing",
            "amplitude_scale", "hyperparameter_data", "reference"}
SCAN_KEYS = {"edges", "template", "template_variance", "data_variance", "signal_width", "masses", "threshold",
             "trend_order", "extra_trend", "length_bounds", "knot_spacing", "amplitude_scale", "reference"}
KDE_KEYS = {"events", "weights", "edges"}


class BackgroundError(ValueError):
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
        raise BackgroundError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise BackgroundError(f"cannot read {path}: {exc}") from None
    except ValueError as exc:
        raise BackgroundError(f"cannot parse {path}: {exc}") from None


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _nums(v) -> bool:
    return isinstance(v, list) and all(_num(x) for x in v)


# ----------------------------------------------------------------------------- runs
class Run:
    def __init__(self, args, options: dict):
        self.args, self.options = args, options
        self.ctx = None

    def context(self, op: str):
        ap = _plugin_import("applicability")
        decl = ap.load(ENTRY, op)
        self.ctx = ap.Context(decl, self.options, error=BackgroundError)
        return self.ctx


def _settings(doc: dict):
    NP = _plugin_import("nonparametric")
    trend = doc.get("trend_order", 1)
    if isinstance(trend, bool) or trend not in NP.TREND_ORDERS:
        raise BackgroundError("trend_order is 0, 1 or 2")
    lb = doc.get("length_bounds")
    if lb is not None and not (_nums(lb) and len(lb) == 2 and 0 < lb[0] < lb[1]):
        raise BackgroundError("length_bounds is [lower, upper] with 0 < lower < upper")
    ks = doc.get("knot_spacing")
    if ks is not None and not (_num(ks) and ks > 0):
        raise BackgroundError("knot_spacing is a positive number")
    amp = doc.get("amplitude_scale")
    if amp is not None and not (_num(amp) and amp > 0):
        raise BackgroundError("amplitude_scale is a positive number")
    extra = doc.get("extra_trend")
    if extra is not None and not (isinstance(extra, list) and all(_nums(c) for c in extra)):
        raise BackgroundError("extra_trend is a list of columns (lists of numbers, one per bin)")
    ref = doc.get("reference", "log-quadratic")
    if ref not in NP.REFERENCES:
        raise BackgroundError(f"reference is one of {', '.join(NP.REFERENCES)}")
    try:
        return NP.Settings(trend_order=trend, length_bounds=lb, knot_spacing=ks, amplitude_scale=amp,
                           extra_trend=extra, reference=ref)
    except NP.NonparametricError as exc:
        raise BackgroundError(str(exc)) from None


def _signal(doc) -> dict | None:
    s = doc.get("signal")
    if s is None:
        return None
    if not isinstance(s, dict) or set(s) != {"mass", "width"} or not (_num(s["mass"]) and _num(s["width"])) \
            or s["width"] <= 0:
        raise BackgroundError("signal is {mass, width > 0} (a Gaussian peak)")
    return {"mass": float(s["mass"]), "width": float(s["width"])}


def _spectrum(edges, y, variance, kind):
    NP = _plugin_import("nonparametric")
    try:
        spec = NP.Spectrum(edges, y, variance, kind)
    except NP.NonparametricError as exc:
        raise BackgroundError(str(exc)) from None
    if spec.n > MAX_BINS:
        _plugin_import("_caps").exceed("bins", spec.n, MAX_BINS, BackgroundError, f"at most {MAX_BINS} bins")
    return spec


def settings_record(method: str, settings, spec, signal) -> dict:
    """The resolved settings a spurious-signal result must match (its sha256 is compared)."""
    NP = _plugin_import("nonparametric")
    rec = settings.record(method)
    rec["fit_range"] = [spec.lo, spec.hi]
    rec["bins"] = spec.n
    if signal is not None:
        rec["signal_width"] = signal["width"]
        if method == "gp":
            rec["length_bounds"] = NP.length_bounds(spec, settings, signal)
        else:
            rec["knot_spacing"] = NP.knot_spacing(spec, settings, signal)
    return rec


def _sha(rec) -> str:
    try:
        from core.canonical import canonical_sha256
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        sys.path.insert(0, root)
        from core.canonical import canonical_sha256
    return canonical_sha256(rec)


def _bound_check(ctx, method: str, spec, settings, signal) -> None:
    NP = _plugin_import("nonparametric")
    if signal is None:
        return
    try:
        if method == "gp":
            ratio = NP.length_bounds(spec, settings, signal)[0] / signal["width"]
            ctx.check("length-bound-vs-signal-width", ratio, evidence={"lower_over_width": ratio},
                      message=f"the length-scale lower bound is {ratio:.3g} signal widths: below the declared multiple "
                              "the GP can absorb a signal-like structure")
        else:
            declared = NP.knot_spacing(spec, settings, signal)
            ratio = NP.realized_knot_step(spec, declared) / signal["width"]   # the step actually used
            ctx.check("knot-spacing-vs-signal-width", ratio,
                      evidence={"spacing_over_width": ratio, "declared_spacing": declared},
                      message=f"the knot spacing is {ratio:.3g} signal widths: below the declared multiple the spline "
                              "can absorb a signal-like structure")
    except NP.NonparametricError as exc:
        raise BackgroundError(str(exc)) from None


def _posterior_checks(ctx, method: str, hyper: dict) -> None:
    ctx.check("hyperparameter-posterior-resolved", bool(hyper["resolved"]),
              evidence={"effective_grid_points": hyper["effective_grid_points"], "edge_weight": hyper["edge_weight"]},
              message="the hyperparameter posterior is not resolved on its grid (too few effective grid points, or "
                      "posterior weight on a grid edge that is not a declared bound): the propagated uncertainty "
                      "does not hold")
    if method == "gp":
        frac = hyper["weight_near_lower_length_bound"]
        ctx.check("length-scale-off-lower-bound", frac, evidence={"weight_within_1.25x_lower_bound": frac},
                  message=f"{frac:.2f} of the length-scale posterior lies within 1.25 x the lower bound: the data "
                          "prefer structure at the signal scale (a real signal or a background feature the smooth "
                          "model cannot follow); the bound keeps it out of the background, but check the spurious "
                          "signal and the residuals")


def _read_spurious(path: str, method: str, sha: str, signal: dict) -> dict:
    doc = read_json(path)
    if not isinstance(doc, dict) or doc.get("operation") != "spurious-signal" or "spurious_signal" not in doc:
        raise BackgroundError("--spurious-signal takes the JSON output of the spurious-signal operation")
    if doc.get("method") != method:
        raise BackgroundError(f"the spurious-signal test used method {doc.get('method')!r}, this fit {method!r}")
    if doc.get("settings_sha256") != sha:
        raise BackgroundError("the spurious-signal test used other settings (trend, bounds, amplitude scale, fit range "
                              "or signal width) than this fit: settings_sha256 differs")
    lo, hi = doc["spurious_signal"]["mass_range"]
    if not (lo <= signal["mass"] <= hi):
        raise BackgroundError(f"the signal mass {signal['mass']:g} lies outside the scanned range [{lo:g}, {hi:g}]")
    return doc


def _scan_problem(doc: dict) -> str | None:
    """Why a spurious-signal file is not a valid measurement, or None. Usable: status ok, or refused only because
    the spurious signal exceeds the threshold (the fit then refuses too). A failed, incomplete or rejected scan, or
    one refused for another condition, measured nothing the fit may carry (review r1 B3)."""
    status = doc.get("status")
    if status == "ok":
        return None
    ledger = doc.get("assumption_ledger") or []
    failed = sorted({e.get("name") for e in ledger if isinstance(e, dict) and e.get("result") == "fail"
                     and e.get("action") != "warned"} - {None})
    if status == "refused" and failed == ["spurious-signal-below-threshold"]:
        return None
    return f"the spurious-signal scan has status {status!r}" + (f" ({', '.join(failed)})" if failed else "")


def op_fit(run: Run, doc: dict, method: str) -> dict:
    NP, SS = _plugin_import("nonparametric"), _plugin_import("spurious_signal")
    op = f"{method}-fit"
    ctx = run.context(op)
    if not isinstance(doc, dict) or set(doc) - FIT_KEYS or "edges" not in doc or "y" not in doc:
        raise BackgroundError(f"the input is an object with edges, y and optional {sorted(FIT_KEYS - {'edges', 'y'})}")
    if method == "gp" and "knot_spacing" in doc or method == "spline" and "length_bounds" in doc:
        raise BackgroundError("length_bounds belongs to gp-fit, knot_spacing to spline-fit")
    kind = doc.get("kind", "counts")
    spec = _spectrum(doc["edges"], doc["y"], doc.get("variance"), kind)
    settings = _settings(doc)
    signal = _signal(doc)
    hyper_spec = None
    if "hyperparameter_data" in doc:
        h = doc["hyperparameter_data"]
        if not isinstance(h, dict) or set(h) - {"y", "variance"} or "y" not in h:
            raise BackgroundError("hyperparameter_data is {y, variance (optional)} on the same edges")
        hyper_spec = _spectrum(doc["edges"], h["y"], h.get("variance"), kind)
        item = ctx.check("hyperparameter-data-signal-free",
                         message="hyperparameters fitted on separate data are signal-safe only if that data is "
                                 "signal-free; declare hyperparameter-data-signal-free (with the reason) or drop "
                                 "hyperparameter_data so the signal column is in the hyperparameter fit")
        if ctx.fired.get("hyperparameter-data-signal-free") == "refuse":
            return {"operation": op, "method": method}
    if kind == "counts":
        ctx.check("gaussian-bin-counts", min(spec.y), evidence={"min_count": min(spec.y)},
                  message=f"smallest bin count {min(spec.y):g}: the Gaussian bin likelihood of the smoother is poor at "
                          "low counts (merge bins or use a Poisson fit of a parametric family)")
    ctx.check("independent-bins", message="the bin contents are assumed independent with the given variances; "
                                          "declare independent-bins")
    if signal is not None:
        margin = NP.window_margin(spec, signal["mass"], signal["width"])
        ctx.check("signal-window-inside-range", margin, evidence={"margin_widths": margin},
                  message=f"the signal mass is {margin:.3g} widths from the edge of the fit range: the background "
                          "cannot be separated from the signal there")
        _bound_check(ctx, method, spec, settings, signal)
        if ctx.status() == "refused":
            return {"operation": op, "method": method}
    rec = settings_record(method, settings, spec, signal)
    sha = _sha(rec)
    try:
        res = NP.fit(spec, method, signal, settings, hyper_spec)
    except NP.NonparametricError as exc:
        raise BackgroundError(str(exc)) from None
    res.pop("_grid"), res.pop("_model")
    _posterior_checks(ctx, method, res["hyperparameters"])
    out = {"operation": op, **res, "settings": rec, "settings_sha256": sha}
    if signal is not None:
        spur, problem = None, None
        if run.args.spurious_signal:
            spur = _read_spurious(run.args.spurious_signal, method, sha, signal)
            problem = _scan_problem(spur)
            if problem:
                out["signal"]["spurious_signal_file_status"] = spur.get("status")
                spur = None
        ctx.check("spurious-signal-measured", spur is not None,
                  evidence={"scan_problem": problem} if problem else None,
                  message=(f"{problem}: it is not a measurement of the spurious signal; rerun the scan until it "
                           "is ok" if problem else
                           "a signal yield needs the spurious-signal test of the same smoother and settings "
                           "(spurious-signal operation, then --spurious-signal FILE): without it the bias of the "
                           "background model is unmeasured"))
        if spur is not None:
            rs = spur["spurious_signal"]
            ok = rs["verdict"] == "below-threshold"
            ctx.check("spurious-signal-below-threshold", ok,
                      evidence={"max_abs_yield": rs["max_abs_yield"], "threshold_ratio": rs["threshold_ratio"]},
                      message=f"the spurious signal {rs['max_abs_yield']:.4g} exceeds the declared threshold "
                              f"(ratio {rs['threshold_ratio']:.3g}): this background model is rejected")
            syst = SS.systematic(rs)
            out["signal"]["spurious_systematic"] = syst
            out["signal"]["total_error"] = SS.total_error(out["signal"]["error"], rs)
            out["signal"]["spurious_signal_test"] = {"max_abs_yield": rs["max_abs_yield"], "at_mass": rs["at_mass"],
                                                     "threshold": rs["threshold"], "verdict": rs["verdict"],
                                                     "mc_error_at_max": rs["mc_error_at_max"],
                                                     "scan_status": spur.get("status"),
                                                     "scan_warnings": list(spur.get("warnings") or [])}
        else:
            out["signal"]["spurious_systematic"] = None
            out["signal"]["total_error"] = None
    return out


def _masses(spec_m) -> list:
    if _nums(spec_m) and spec_m:
        return [float(m) for m in spec_m]
    if isinstance(spec_m, dict) and set(spec_m) == {"start", "stop", "step"} and all(_num(spec_m[k]) for k in spec_m) \
            and spec_m["step"] > 0 and spec_m["stop"] >= spec_m["start"]:
        n = int(math.floor((spec_m["stop"] - spec_m["start"]) / spec_m["step"] + 1e-9)) + 1
        if n > MAX_MASSES:
            _plugin_import("_caps").exceed("scan masses", n, MAX_MASSES, BackgroundError,
                                           f"at most {MAX_MASSES} masses")
        return [spec_m["start"] + i * spec_m["step"] for i in range(n)]
    raise BackgroundError("masses is a non-empty list of numbers or {start, stop, step > 0}")


def op_spurious(run: Run, doc: dict) -> dict:
    import numpy as np
    NP, SS = _plugin_import("nonparametric"), _plugin_import("spurious_signal")
    args = run.args
    ctx = run.context("spurious-signal")
    if not isinstance(doc, dict) or set(doc) - SCAN_KEYS or not {"edges", "template", "data_variance", "signal_width",
                                                                  "masses", "threshold"} <= set(doc):
        raise BackgroundError("the input has edges, template, data_variance, signal_width, masses, threshold and "
                              "optional template_variance and fit settings")
    method = args.method
    if method == "gp" and "knot_spacing" in doc or method == "spline" and "length_bounds" in doc:
        raise BackgroundError("length_bounds belongs to --method gp, knot_spacing to --method spline")
    thr = SS.threshold(doc["threshold"], error=BackgroundError)
    width = doc["signal_width"]
    if not (_num(width) and width > 0):
        raise BackgroundError("signal_width is a positive number")
    spec = _spectrum(doc["edges"], doc["template"], doc["data_variance"], "values")
    tv = doc.get("template_variance")
    if tv is not None and not (_nums(tv) and len(tv) == spec.n and min(tv) >= 0):
        raise BackgroundError(f"template_variance is {spec.n} numbers >= 0")
    masses = _masses(doc["masses"])
    if len(masses) > MAX_MASSES:
        _plugin_import("_caps").exceed("scan masses", len(masses), MAX_MASSES, BackgroundError,
                                       f"at most {MAX_MASSES} masses")
    settings = _settings(doc)
    margin = min(NP.window_margin(spec, m, width) for m in masses)
    ctx.check("signal-window-inside-range", margin, evidence={"smallest_margin_widths": margin},
              message=f"a scanned mass is {margin:.3g} widths from the edge of the fit range: the background cannot be "
                      "separated from a signal there; restrict the scan")
    signal = {"mass": masses[0], "width": float(width)}
    _bound_check(ctx, method, spec, settings, signal)
    ctx.check("template-background-only", message="the template is assumed to contain no signal (a background-only "
                                                  "simulation or Asimov set); declare template-background-only")
    if ctx.status() == "refused":
        return {"operation": "spurious-signal", "method": method}
    rec = settings_record(method, settings, spec, signal)
    try:
        scan = NP.yield_scan(spec, method, masses, float(width), settings, doc["data_variance"], tv)
    except NP.NonparametricError as exc:
        raise BackgroundError(str(exc)) from None
    hyper = _hyper_summary(scan)
    _posterior_checks(ctx, method, hyper)
    first = SS.verdict(scan["rows"], thr, None, error=BackgroundError)
    precision = SS.mc_precision(first)
    allowance = maxima = None
    if args.mc_toys:
        if args.seed is None:
            raise BackgroundError("--mc-toys needs --seed")
        if tv is None:
            raise BackgroundError("--mc-toys needs template_variance")
        if args.mc_toys > MAX_MC_TOYS:
            _plugin_import("_caps").refuse("mc toys", args.mc_toys, MAX_MC_TOYS, BackgroundError,
                                           f"--mc-toys must be at most {MAX_MC_TOYS}", "partitioning")
        maxima = NP.scan_toy_maxima(scan, spec, masses, float(width), tv, args.mc_toys,
                                    np.random.default_rng(args.seed))
        allowance = SS.allowance_from_maxima(maxima, args.allowance_quantile, error=BackgroundError)
    cal = None if allowance is None else {"method": "template fluctuation toys", "n_toys": args.mc_toys,
                                          "quantile": args.allowance_quantile, "outcome": "holds"}
    ctx.check("template-mc-precision", precision, evidence={"mc_error_over_threshold": precision}, calibration=cal,
              message=f"the template's MC error at the scan maximum is {precision:.3g} of the threshold: the "
                      "maximum is biased upward by template statistics; give --mc-toys N --seed S for the allowance")
    rs = SS.verdict(scan["rows"], thr, allowance, error=BackgroundError)
    ctx.check("spurious-signal-below-threshold", rs["verdict"] == "below-threshold",
              evidence={"max_abs_yield": rs["max_abs_yield"], "threshold_ratio": rs["threshold_ratio"]},
              message=f"the spurious signal {rs['max_abs_yield']:.4g} at mass {rs['at_mass']:g} exceeds the declared "
                      f"threshold (ratio {rs['threshold_ratio']:.3g}): this smoother and these settings are "
                      "rejected as a background model")
    out = {"operation": "spurious-signal", "method": method, "signal_width": float(width), "rows": scan["rows"],
           "spurious_signal": rs, "systematic": SS.systematic(rs), "hyperparameters": hyper,
           "smooth_template": scan["smooth_template"], "settings": rec, "settings_sha256": _sha(rec)}
    if maxima is not None:
        out["mc_toys"] = {"n": args.mc_toys, "seed": args.seed, "quantile": args.allowance_quantile,
                          "allowance": allowance, "mean_max": float(np.mean(maxima))}
    return out


def _hyper_summary(scan: dict) -> dict:
    m, g = scan["model"], scan["grid"]
    rec = {"names": [n[4:] for n in m.names], "mode": [math.exp(float(v)) for v in g["mode"]],
           "quantiles": m.marginal_quantiles(g), "effective_grid_points": g["ess"], "edge_weight": g["edge_weight"],
           "resolved": g["resolved"], "grid_points": int(len(g["weights"])), "amplitude_scale": m.scale,
           "fitted_on": "the template without a signal column (signal-free by construction)",
           "propagated": "mixture over the posterior grid (law of total variance)"}
    if m.method == "gp":
        import numpy as np
        near = g["thetas"][:, 1] < math.log(m.length_range[0]) + math.log(1.25)
        rec["weight_near_lower_length_bound"] = float(np.sum(g["weights"][near]))
        rec["length_bounds"] = list(m.length_range)
    return rec


def op_kde(run: Run, doc: dict) -> dict:
    import numpy as np
    NP = _plugin_import("nonparametric")
    args = run.args
    ctx = run.context("kde")
    if not isinstance(doc, dict) or set(doc) - KDE_KEYS or not {"events", "edges"} <= set(doc):
        raise BackgroundError("the input is {events, edges, weights (optional)}")
    ev, edges, w = doc["events"], doc["edges"], doc.get("weights")
    if not (_nums(ev) and len(ev) >= 10):
        raise BackgroundError("events is a list of at least 10 finite numbers")
    if not (_nums(edges) and len(edges) >= 3) or any(b <= a for a, b in zip(edges, edges[1:])):
        raise BackgroundError("edges is a strictly increasing list of at least 3 numbers")
    if len(edges) - 1 > MAX_BINS:
        _plugin_import("_caps").exceed("bins", len(edges) - 1, MAX_BINS, BackgroundError, f"at most {MAX_BINS} bins")
    if w is not None and not (_nums(w) and len(w) == len(ev)):
        raise BackgroundError(f"weights must be {len(ev)} finite numbers")
    if w is not None:
        negative = sum(1 for v in w if v < 0)
        ctx.check("non-negative-weights", negative == 0, evidence={"negative_weights": negative},
                  message=f"{negative} negative weight(s): a density estimate needs w >= 0")
        if sum(w) <= 0:
            raise BackgroundError("the total weight must be positive")
    if min(ev) < edges[0] or max(ev) > edges[-1]:
        raise BackgroundError("every event must lie inside the support [edges[0], edges[-1]]")
    if len(ev) > MAX_EVENTS:
        _plugin_import("_caps").exceed("kde events", len(ev), MAX_EVENTS, BackgroundError,
                                       f"at most {MAX_EVENTS} events")
    b = args.resamples
    if b < MIN_RESAMPLES:
        raise BackgroundError(f"--resamples must be at least {MIN_RESAMPLES}")
    if b > MAX_RESAMPLES:
        _plugin_import("_caps").refuse("resamples", b, MAX_RESAMPLES, BackgroundError,
                                       f"--resamples must be at most {MAX_RESAMPLES}", "partitioning")
    rule = args.bandwidth
    if rule not in NP.BANDWIDTH_RULES:
        try:
            rule = float(rule)
        except ValueError:
            raise BackgroundError("--bandwidth is silverman, scott or a positive number") from None
        if not (math.isfinite(rule) and rule > 0):
            raise BackgroundError("--bandwidth is silverman, scott or a positive number")
    reflect = args.boundary == "reflection"
    try:
        res = NP.kde(ev, edges, w, rule, reflect, b, np.random.default_rng(args.seed))
    except NP.NonparametricError as exc:
        raise BackgroundError(str(exc)) from None
    if args.signal_width is not None:
        if not (math.isfinite(args.signal_width) and args.signal_width > 0):
            raise BackgroundError("--signal-width is a positive number")
        ratio = res["bandwidth"] / args.signal_width
        ctx.check("bandwidth-vs-signal-width", ratio, evidence={"bandwidth_over_width": ratio},
                  message=f"the bandwidth is {ratio:.3g} signal widths: statistical fluctuations of the sample at the "
                          "signal scale survive the smoothing and can mimic a signal")
    ctx.check("boundary-corrected", reflect, evidence={"boundary": args.boundary},
              message="no boundary correction: near an edge of the support the estimate loses the mass that the "
                      "kernels put outside (about half the density at the edge of a flat density)")
    ctx.check("smoothing-bias-small", res["max_relative_bias"],
              evidence={"max_relative_bias": res["max_relative_bias"]},
              message=f"the estimated smoothing bias h^2 f''/2 reaches {res['max_relative_bias']:.3g} of the peak "
                      "density: the bandwidth oversmooths (peaks lowered, tails raised)")
    ctx.check("independent-events", message="the events are assumed independent draws; declare independent-events")
    ctx.check("enough-resamples", b, message=f"{b} bootstrap replicates: the covariance of the bin expectations is "
                                             "noisy")
    return {"operation": "kde", "boundary": args.boundary, "bandwidth_rule": args.bandwidth, "seed": args.seed,
            "edges": [float(e) for e in edges], **res}


def execute(args, doc, options: dict) -> dict:
    run = Run(args, options)
    if args.command == "gp-fit":
        result = op_fit(run, doc, "gp")
    elif args.command == "spline-fit":
        result = op_fit(run, doc, "spline")
    elif args.command == "spurious-signal":
        result = op_spurious(run, doc)
    else:
        result = op_kde(run, doc)
    out = run.ctx.finish(result)
    out.update(_plugin_import("_caps").report())
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"gp-fit": "Gaussian-process background (and signal yield) with propagated hyperparameter uncertainty",
             "spline-fit": "P-spline background (and signal yield) with the smoothing marginalized",
             "spurious-signal": "spurious-signal scan on a background-only template against a declared threshold",
             "kde": "kernel density estimate of events with boundary reflection and bootstrap covariance"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        if name in ("gp-fit", "spline-fit"):
            g.add_argument("--spurious-signal", default=None,
                           help="JSON output of the spurious-signal operation (same smoother and settings)")
        if name == "spurious-signal":
            g.add_argument("--method", required=True, choices=("gp", "spline"))
            g.add_argument("--mc-toys", type=int, default=0, help="template fluctuation toys for the MC allowance")
            g.add_argument("--seed", type=int, default=None, help="seed of the toys (recorded)")
            g.add_argument("--allowance-quantile", type=float, default=DEFAULT_ALLOWANCE_QUANTILE,
                           help=f"quantile of the toy maxima used as allowance (default {DEFAULT_ALLOWANCE_QUANTILE}, "
                                "[Proposal])")
        if name == "kde":
            g.add_argument("--bandwidth", default="silverman", help="silverman (default), scott or a positive number")
            g.add_argument("--boundary", choices=("reflection", "none"), default="reflection")
            g.add_argument("--signal-width", type=float, default=None,
                           help="width of the signal to be searched for on this background (bandwidth check)")
            g.add_argument("--resamples", type=int, default=DEFAULT_RESAMPLES,
                           help=f"bootstrap replicates (default {DEFAULT_RESAMPLES})")
            g.add_argument("--seed", type=int, required=True, help="seed of the bootstrap (recorded)")
        _plugin_import("_caps").add_argument(g)
        _plugin_import("applicability").add_argument(g)
    return p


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
    if args.command == "spurious-signal" and not (0 < args.allowance_quantile < 1):
        print(json.dumps({"label": LABEL, "status": "rejected", "error": "--allowance-quantile is in (0, 1)"}))
        return 2
    if args.command == "spurious-signal" and args.mc_toys < 0:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": "--mc-toys is >= 0"}))
        return 2
    try:
        options = ap.read_options(args.applicability, BackgroundError)
        out = execute(args, read_json(args.input), options)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except BackgroundError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps({"label": LABEL, **out}, indent=1))
    from core.status import exit_code
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
