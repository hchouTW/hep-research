#!/usr/bin/env python3
"""Matrix element method (MEM) likelihood fit with transfer functions, acceptance normalization, the transfer-function
uncertainty as nuisance parameters, per-event integration precision and closure (hep-statistics MOD-8).

Purpose: estimate a parameter (a resonance mass, a forward-backward asymmetry, a signal fraction) from the full
per-event likelihood P(x_i | theta) = sum_k f_k integral |M_k|^2(y; theta) eps(y) W(x_i | y) dy / sigma_k(theta), where
the parton-level integral is done per event by randomized quasi Monte Carlo and sigma_k is the acceptance normalization
over the reconstruction window. The engine is core/stats/matrix_element.py (its docstring defines the model, the
families, the integration and the generator); fits and intervals are those of core/stats/intervals.py on the model-spec
binding of the likelihood.

Subcommands (each is an operation of contracts/tool_contracts/matrix_element_likelihood.json):
  fit      MLE of the POI with the transfer-function scale and shift profiled (Gaussian constraints of the declared
           widths), Wald and profile-likelihood interval (--cl), the integration precision B = (1/2) sum_i
           (sigma_i / P_i)^2 (must be << 0.5: integration-precision), the normalization precision, a refit with
           independent integration points (integration-seed-stability), and the acceptance closure: --closure-toys N
           --seed S generates N data sets at the fitted point, refits each and measures the bias of the POI; without it
           the run is incomplete (exit 3, acceptance-closure: the bias of the acceptance normalization is measured by
           closure, spec Part B section 6.4 MOD-8).
  closure  closure at a declared truth (the init column of the parameter table, or "truth"): --toys data sets of
           "n_events" events, each fitted; bias, its standard error, toy sd, pull mean and width, the fraction of
           Wald intervals covering the truth, failures.
Closure rule (both operations): the R1 approximation rule for "the estimate is unbiased" with tau = --closure-tolerance
toy sd: holds when |bias| <= tau + 1.96 sigma_comb and (1.96 + 0.84) sigma_comb <= tau (sigma_comb = the standard
error of the toy mean; about 800 toys at tau 0.1 sd), fails when |bias| > tau + 1.96 sigma_comb, else undecided. More
than 1% failed closure toys fails the run (closure-toy-failures: every toy is in the denominator).
Closure toys keep the transfer-function constraint centres at nominal: their pull width and Wald coverage are
conditional on nominal transfer-function constraints and are not a coverage check of the interval when the
transfer-function uncertainties are comparable to the statistical error (the toy spread then leaves them out).

Input JSON (--input):
  fit:     {"model": MODEL, "events": [x_1, ..., x_n] (inside the reconstruction window)}
  closure: {"model": MODEL, "n_events": n, "truth": {parameter: value} (optional; default the init values)}
  MODEL:   {"parton_range": [y_lo, y_hi], "reco_window": [x_lo, x_hi],
            "processes": [{"name", "family": breit-wigner | angular-afb | exponential | flat}] (1 to 3),
            "efficiency_slope": e (|e| < 1, default 0),
            "transfer_function": {"family": "gaussian", "sigma_abs", "sigma_rel", "scale_uncertainty",
                                  "shift_uncertainty"} (the two uncertainties are required; 0 fixes that part),
            "parameters": [{"name", "init", "lower", "upper", "role": poi | nuisance | fixed}]}
  Parameters: "<process>.mass", "<process>.width" (breit-wigner), "<process>.afb" (angular-afb), "<process>.slope"
  (exponential), "fraction.<process>" for all processes but the last; "tf.scale" and "tf.shift" are added as
  nuisances (bounds nominal +- 6 widths) when the table omits them.
Output JSON: status, label, operation, model, settings, parameters {name: value}, poi {name, estimate, sigma,
wald_interval, profile_interval, cl}, nll, integration {nll_bias, max_relative_error, ...}, normalization,
seed_stability {estimate, shift_over_sigma}, closure {n_toys, n_failed, bias, bias_error, toy_sd, pull_mean,
pull_width, wald_coverage, outcome, verdict}, assumption_ledger, warnings. Applicability conditions are declared in the tool
contract (core/stats/applicability_table.json); --applicability FILE gives overrides and declarations
(skills/hep-statistics/references/applicability.md).
Usage:
  python3 matrix_element_likelihood.py fit --input events.json --closure-toys 400 --seed 7
  python3 matrix_element_likelihood.py closure --input truth.json --toys 400 --seed 8
Exit codes: 0 ok; 1 failed (the fit did not converge, the integration or normalization precision or the
integration-seed stability check failed, more than 1% failed closure toys; in closure also a closure bias); 2 rejected
input; 3 incomplete (fit: no, undecided or biased acceptance closure; closure: undecided; NumPy or SciPy missing). Output is labeled [General method]. Requires NumPy and SciPy (not needed for --help).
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

ENTRY = "skills/hep-statistics/scripts/matrix_element_likelihood.py"
LABEL = "[General method]"
OPERATIONS = ("fit", "closure")
MAX_EVENTS = 20_000          # events of one fit or one closure toy (o): validated runtime
MAX_SAMPLES = 1024           # integration points x replicas per event and channel (o): validated runtime
MAX_TOYS = 2000              # closure toys per run (partitioning)
FIT_KEYS = {"model", "events"}
CLOSURE_KEYS = {"model", "n_events", "truth"}


class MemInputError(ValueError):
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
        raise MemInputError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise MemInputError(f"cannot read {path}: {exc}") from None
    except ValueError as exc:
        raise MemInputError(f"cannot parse {path}: {exc}") from None
    if not isinstance(doc, dict):
        raise MemInputError("the input is a JSON object")
    return doc


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _keys(doc: dict, allowed: set, what: str) -> None:
    extra = sorted(set(doc) - allowed)
    if extra:
        raise MemInputError(f"unknown key(s) in the {what}: {', '.join(extra)}")


def _spec(doc: dict):
    me = _plugin_import("matrix_element")
    if "model" not in doc:
        raise MemInputError("the input needs a model")
    try:
        return me.Spec(doc["model"])
    except me.MatrixElementError as exc:
        raise MemInputError(f"model: {exc}") from None


def _caps_check(n: int, what: str, cap: int) -> None:
    if n > cap:
        _plugin_import("_caps").exceed(what, n, cap, MemInputError, f"{n} {what} above the validated {cap}")


def _settings(args) -> dict:
    out = {"points": args.points, "replicas": args.replicas, "integration_seed": args.integration_seed, "cl": args.cl}
    for key in ("closure_toys", "toys", "seed", "closure_tolerance"):
        if hasattr(args, key):
            out[key] = getattr(args, key)
    return out


class Run:
    def __init__(self, args, options: dict):
        self.args, self.options = args, options
        self.ctx = None

    def context(self, op: str):
        ap = _plugin_import("applicability")
        self.ctx = ap.Context(ap.load(ENTRY, op), self.options, error=MemInputError)
        return self.ctx


def _tf_checks(ctx, spec) -> None:
    roles = spec.roles()
    fixed = [n for n in ("tf.scale", "tf.shift") if spec.uncertainty[n] > 0 and roles[n] == "fixed"]
    ctx.check("tf-nuisances-profiled", not fixed, evidence={"fixed_with_uncertainty": fixed},
              message=f"{fixed}: a transfer-function parameter with a declared uncertainty is fixed; its uncertainty "
                      "must become a nuisance (role nuisance)")
    if all(spec.uncertainty[n] == 0 for n in ("tf.scale", "tf.shift")):
        ctx.check("tf-exact", message="both transfer-function uncertainties are 0: the transfer function is treated as "
                                      "exact; declare tf-exact with a justification, or give the uncertainties")


def _precision_checks(ctx, lik, theta) -> dict:
    prec = lik.precision(theta)
    norm = lik.normalization_check(theta)
    ctx.check("normalization-precision", None if norm is None else norm["events_times_relative_error"],
              message="the acceptance normalization changes by more than the threshold (in units of "
                                     "-ln L: events times its relative change) when the quadrature is refined")
    ctx.check("integration-precision", None if prec is None else prec["nll_bias"],
              message="the per-event integration noise biases -ln L by (1/2) sum_i (sigma_i / P_i)^2, above the "
                      "threshold (it must be << 0.5): raise --points or --replicas")
    return {"integration": prec, "normalization": norm}


def _poi_block(spec, res, cl) -> dict:
    p = spec.index[spec.poi]
    w = res.get("wald") or {}
    pr = res.get("profile") or {}
    return {"name": spec.poi, "estimate": res["theta"][p], "sigma": w.get("sigma"), "cl": cl,
            "wald_interval": [w.get("lower"), w.get("upper")] if w.get("hessian_pd") else None,
            "profile_interval": ([pr.get("lower"), pr.get("upper")] if pr.get("lower") is not None and
                                 pr.get("upper") is not None else None)}


def op_fit(run: Run, doc: dict) -> dict:
    me = _plugin_import("matrix_element")
    te = _plugin_import("toy_ensemble")
    args = run.args
    ctx = run.context("fit")
    _keys(doc, FIT_KEYS, "fit input")
    spec = _spec(doc)
    ev = doc.get("events")
    if not (isinstance(ev, list) and ev and all(_num(v) for v in ev)):
        raise MemInputError("events is a non-empty list of finite numbers")
    _caps_check(len(ev), "events", MAX_EVENTS)
    outside = sum(1 for v in ev if not spec.x_lo <= v <= spec.x_hi)
    ctx.check("events-in-window", outside == 0, evidence={"outside": outside},
              message=f"{outside} event(s) outside the reconstruction window: the acceptance normalization is over the "
                      "window, so every event lies inside it")
    _tf_checks(ctx, spec)
    lik = me.Likelihood(spec, ev, points=args.points, replicas=args.replicas, seed=args.integration_seed)
    out: dict = {"operation": "fit", "model": spec.record(), "settings": _settings(args), "n_events": len(ev)}
    res = me.fit(lik, args.cl)
    bounds = res.get("at_bound") or {}       # keyed by parameter index (intervals.Fit.at_bound)
    poi_at_bound = spec.index[spec.poi] in bounds or spec.poi in bounds
    on_bound = poi_at_bound and bool((res.get("boundary_minimum") or {}).get("ok"))
    # a valid boundary minimum of the POI is converged (no Wald interval there: poi-interior warns)
    converged = bool(res["ok"] and ((res.get("wald") or {}).get("hessian_pd") or on_bound))
    ctx.check("fit-converged", converged, evidence={"reasons": res.get("reasons"), "at_bound": res.get("at_bound")},
              message="the fit did not converge, stopped on a bound that is not a valid minimum, or its Hessian is "
                      "not positive definite")
    if not converged:
        out["message"] = "fit failed: " + "; ".join(res.get("reasons") or ["Hessian not positive definite"])
        return out
    theta = res["theta"]
    out.update(parameters=dict(zip(spec.names, theta)), nll=res["nll"], poi=_poi_block(spec, res, args.cl))
    ctx.check("poi-interior", not poi_at_bound,
              message="the POI stops on its bound: the Wald and profile intervals are not calibrated there; use a "
                      "Neyman construction (the closure toys keep the transfer-function constraints nominal and are "
                      "no coverage check)")
    out.update(_precision_checks(ctx, lik, theta))
    seed2 = te.toy_seed(args.integration_seed, 1) % (2 ** 62)
    lik2 = me.Likelihood(spec, ev, points=args.points, replicas=args.replicas, seed=seed2)
    res2 = me.fit(lik2, args.cl, interval=False, starts=[theta])
    p = spec.index[spec.poi]
    sigma = out["poi"]["sigma"]
    stab = None
    if res2["ok"] and sigma:
        stab = {"seed": seed2, "estimate": res2["theta"][p], "shift_over_sigma": abs(res2["theta"][p] - theta[p]) / sigma,
                "nll": res2["nll"]}
    out["seed_stability"] = stab
    ctx.check("integration-seed-stability", None if stab is None else stab["shift_over_sigma"],
              message="the POI estimate moves by more than the threshold (in units of its sigma) when the fit is "
                      "repeated with independent integration points: the per-event integrals are too noisy")
    ctx.check("asymptotic-events", len(ev),
              message="few events: the profile-likelihood interval relies on Wilks' asymptotics; check its coverage "
                      "with toys that also vary the transfer-function constraint centres (the closure toys do not)")
    calibration = None
    if args.closure_toys:
        if args.seed is None:
            raise MemInputError("--closure-toys needs --seed")
        recs = me.closure(spec, theta, len(ev), 0, args.closure_toys, args.seed, points=args.points,
                          replicas=args.replicas, cl=args.cl)
        summ = me.summarize_closure(recs, theta[p])
        verdict = me.closure_outcome(summ, args.closure_tolerance)
        summ.update(verdict, generated_at="fitted point (plug-in)", seed=args.seed)
        out["closure"] = summ
        ctx.check("closure-toy-failures", summ["failure_fraction"],
                  evidence={"n_failed": summ["n_failed"], "n_toys": summ["n_toys"]},
                  message=f"{summ['n_failed']} of {summ['n_toys']} closure toys failed: the bias, computed without "
                          "them, is not a measurement of the closure")
        calibration = {"method": "closure toys at the fitted point", "n_toys": args.closure_toys,
                       "tolerance": args.closure_tolerance, **verdict}
    ctx.check("acceptance-closure", False, calibration=calibration,
              message="the bias of the acceptance normalization is measured by closure (recovery on toys generated "
                      "at known parameters): give --closure-toys and --seed")
    return out


def op_closure(run: Run, doc: dict) -> dict:
    me = _plugin_import("matrix_element")
    args = run.args
    ctx = run.context("closure")
    _keys(doc, CLOSURE_KEYS, "closure input")
    spec = _spec(doc)
    n = doc.get("n_events")
    if isinstance(n, bool) or not isinstance(n, int) or n < 2:
        raise MemInputError("n_events is an integer >= 2")
    _caps_check(n, "events", MAX_EVENTS)
    truth = spec.init()
    given = doc.get("truth", {})
    if not isinstance(given, dict) or any(k not in spec.index or not _num(v) for k, v in given.items()):
        raise MemInputError(f"truth is an object {{parameter: number}} over {spec.names}")
    for k, v in given.items():
        truth[spec.index[k]] = float(v)
    _tf_checks(ctx, spec)
    if args.seed is None:
        raise MemInputError("closure needs --seed")
    import numpy as np
    from core.stats.toy_ensemble import toy_seed
    try:
        probe = me.generate(spec, truth, n, np.random.default_rng(toy_seed(args.seed, 0)))
    except me.MatrixElementError as exc:
        raise MemInputError(f"truth: {exc}") from None
    lik = me.Likelihood(spec, probe, points=args.points, replicas=args.replicas, seed=args.integration_seed)
    out: dict = {"operation": "closure", "model": spec.record(), "settings": _settings(args), "n_events": n,
                 "truth": dict(zip(spec.names, truth))}
    out.update(_precision_checks(ctx, lik, truth))
    recs = me.closure(spec, truth, n, 0, args.toys, args.seed, points=args.points, replicas=args.replicas, cl=args.cl)
    summ = me.summarize_closure(recs, truth[spec.index[spec.poi]])
    summ.update(me.closure_outcome(summ, args.closure_tolerance))
    out["closure"] = summ
    ctx.check("closure-toy-failures", summ["failure_fraction"],
              evidence={"n_failed": summ["n_failed"], "n_toys": summ["n_toys"]},
              message=f"{summ['n_failed']} of {summ['n_toys']} closure toys failed: the bias, computed without them, "
                      "is not a measurement of the closure")
    ctx.check("enough-toys", args.toys, message=f"{args.toys} closure toys: a bias of {args.closure_tolerance:g} toy "
                                                "sd is not resolved")
    outcome = summ["outcome"]
    calibration = {"method": "closure toys at the declared truth", "n_toys": args.toys,
                   "tolerance": args.closure_tolerance, "outcome": outcome, "verdict": summ.get("verdict")}
    ctx.check("closure-decided", outcome != "undecided", calibration=None if outcome != "undecided" else calibration,
              message="the closure toys do not resolve the tolerated bias (power condition of the R1 rule unmet, or "
                      "fewer than two converged toys): no bias was measured; give more --toys")
    ctx.check("closure-unbiased", None if outcome == "undecided" else outcome == "holds",
              evidence={"bias": summ.get("bias"), "bias_error": summ.get("bias_error"), "bound": summ.get("bound")},
              message="the POI estimate is biased beyond tau + z sigma_comb at the declared truth: the acceptance "
                      "normalization or the integration does not close")
    return out


def execute(args, doc, options: dict) -> dict:
    run = Run(args, options)
    result = {"fit": op_fit, "closure": op_closure}[args.command](run, doc)
    out = run.ctx.finish(result)
    out.update(_plugin_import("_caps").report())
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"fit": "MEM fit: MLE, Wald and profile interval, integration precision, seed stability, closure",
             "closure": "closure at a declared truth: bias and pulls from fitted toys (constraint centres nominal)"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        g.add_argument("--points", type=int, default=32, help="Sobol points per replica and channel (default 32)")
        g.add_argument("--replicas", type=int, default=8, help="independent integration replicas (default 8)")
        g.add_argument("--integration-seed", type=int, default=1, help="seed of the integration points (default 1)")
        if name == "fit":
            g.add_argument("--closure-toys", type=int, default=0,
                           help="closure toys at the fitted point (0: not done, exit 3)")
        else:
            g.add_argument("--toys", type=int, required=True, help="closure toys")
        g.add_argument("--seed", type=int, default=None, help="seed of the closure toys (recorded)")
        g.add_argument("--closure-tolerance", type=float, default=0.1,
                       help="tolerated closure bias tau in toy standard deviations (R1 rule; default 0.1, [Proposal])")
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
    if args.points < 2 or args.replicas < 2:
        return _reject("--points and --replicas are >= 2")
    if not (math.isfinite(args.closure_tolerance) and args.closure_tolerance > 0):
        return _reject("--closure-tolerance is > 0")
    toys = args.closure_toys if args.command == "fit" else args.toys
    if toys < 0 or (args.command == "closure" and toys < 2):
        return _reject("--toys is >= 2" if args.command == "closure" else "--closure-toys is >= 0")
    try:
        if args.points * args.replicas > MAX_SAMPLES:
            caps.exceed("samples", args.points * args.replicas, MAX_SAMPLES, MemInputError,
                        f"{args.points} x {args.replicas} integration samples per event above the validated "
                        f"{MAX_SAMPLES}")
        if toys > MAX_TOYS:
            caps.refuse("toys", toys, MAX_TOYS, MemInputError, f"at most {MAX_TOYS} closure toys per run; partition "
                        "the closure", "partitioning")
        options = ap.read_options(args.applicability, MemInputError)
        out = execute(args, read_json(args.input), options)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except MemInputError as exc:
        return _reject(str(exc))
    print(json.dumps({"label": LABEL, **out}, indent=1))
    from core.status import exit_code
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
