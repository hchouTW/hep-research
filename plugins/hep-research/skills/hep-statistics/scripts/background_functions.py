#!/usr/bin/env python3
"""Choice of a parametric background function: order selection, the spurious-signal test, a signal yield with the
spurious signal carried, and discrete profiling of the function choice (hep-statistics MOD-3).

Purpose: pick and justify the background function of a binned search (a falling spectrum with a local peak), and
carry the uncertainty of that choice. The families are core/stats/background_families.py (part 3; the
module also holds the forms of tail_extrapolation.py and discrete_profile.py): expo-poly, power-law, dijet (3-5
parameters), ua2 (UA2-type), bernstein (orders 0 to 12), exp-sum and landau; a function is {"family": F, "order": k}. The spurious-signal verdict and
systematic are core/stats/spurious_signal.py (shared with nonparametric_background.py, MOD-5).

Subcommands (each is an operation of contracts/tool_contracts/background_functions.json):
  order-select     background-only fits of the candidates in the order given; each consecutive pair is tested
                   (--order-test f-test: F = ((D_s - D_l) / dk) / (D_l / (n - k_l)), D the Poisson deviance, F(dk, n - k_l);
                   --order-test wilks: q = D_s - D_l against chi2_dk); the selected function is the first whose test
                   against the next does not reject at the declared alpha. The asymptotic tests need nested pairs
                   (consecutive orders of one family), regular nesting (not exp-sum: its extra amplitude sits on a
                   boundary and its extra slope is not identified, Chernoff and Davies) and asymptotic counts; a pair
                   that fails routes to order-toys, which runs when the input has toys (otherwise incomplete, exit 3).
                   A comparison "with peak" against "without peak" is not an order selection (the peak position and
                   width are not identified without the peak, the Davies problem): refused.
  order-toys       the same sequence with every pair calibrated by toys generated at the smaller function's fit
                   (plug-in ensemble, numpy default_rng(toy_ensemble.toy_seed(seed + 2 j + h, i)) for pair j and
                   hypothesis h); nested pairs: p = P(q >= q_obs | smaller); non-nested pairs (model_comparison.py
                   non-nested, INF-4): T = D_A - D_B with toys under each, p_A = P(T >= T_obs | A) and p_B = P(T <=
                   T_obs | B), both reported, the smaller rejected when p_A < alpha. Toy p-values follow INF-4: (1 + k +
                   f) / (n + 1), failed toys counted in the tail; more than 2% failed toys [Proposal] fail the run.
  spurious-signal  every candidate fitted as signal plus background to a background-only template (normalized to the
                   data expectation) at each mass of a scan; S_spur(m) the fitted yield, error_data its error from the
                   template's Poisson information, error_mc the template's MC error propagated (with
                   template_variance); a candidate whose max |S_spur| exceeds the DECLARED threshold is rejected; the
                   accepted candidates carry their measured maximum as a systematic. --mc-toys N --seed S: template
                   fluctuation toys (scaled Poisson with the template variance) give the allowance (a quantile of the
                   toy maxima of |S_toy - S|) subtracted before the comparison; needed when the template's MC error at
                   the maximum exceeds half the threshold [Proposal]. A toy scan fit that fails from its warm start is
                   retried once from the background-only fit; a candidate with more failed toys than toy-failures-max
                   (0.02 [Proposal], overridable) is not measured; an allowance reaching the threshold fails the run
                   (allowance-below-threshold). Without template_variance the MC error is unknown (null) and
                   template-mc-error-negligible must be declared. Refused (exit 1) when no candidate passes.
  signal-fit       the yield of a Gaussian signal (declared mass and width) on one function, its Hessian error, the
                   local significance at that mass (signed sqrt(q0), chi2_1; local only: the global p-value over masses
                   is look_elsewhere.py or global_significance.py) and, with --spurious-signal FILE (the
                   spurious-signal output with this function accepted, same settings), spurious_systematic = max |S_spur|
                   and total_error = sqrt(error^2 + S_spur^2), also when below the threshold. Without the file:
                   incomplete (exit 3).
  discrete-profile the envelope Lambda(mu) = min_f [2 NLL_f(mu) + penalty k_f] over the candidates accepted by the
                   spurious-signal file (penalty_per_parameter declared, no default; Dauncey et al. 2015) and its
                   interval {Lambda - min <= z^2}; the largest spurious signal of the candidates is carried
                   (total_interval). --coverage-toys N --seed S checks the coverage with toys generated from each
                   candidate's fit at mu-hat (the whole envelope redone per toy); without it incomplete (exit 3); a
                   coverage clearly below nominal - delta (delta = min(0.03, 0.3 (1 - cl)), one-sided 95% bound,
                   Bonferroni over the candidates) fails (exit 1).

Input JSON (--input): {"edges": [n + 1], "counts": [n] (non-negative; integers except the spurious-signal template),
  "sqrt_s": number (dijet and ua2: z = x / sqrt_s)} plus
  order-select, order-toys: "candidates": [function, ...] (>= 2), "alpha": number (declared), "toys": {"n", "seed",
    "ensemble": "plug-in"} (order-toys; order-select when a route needs it).
  spurious-signal: "template": [n] instead of counts, "template_variance": [n] (optional), "signal_width": w,
    "masses": [m, ...] or {"start", "stop", "step"}, "threshold": {"kind": "fraction-of-data-error" | "events",
    "value"} (required, no default), "candidates": [function, ...].
  signal-fit: "function": function, "signal": {"mass", "width"}.
  discrete-profile: "candidates": [function, ...], "signal": {"mass", "width"}, "penalty_per_parameter": number
    (declared), "cl": number (optional, default 0.6827).
Output JSON: status, label, operation, fits, pairs (statistic, reference, p_value, rejects_smaller), selected;
candidates {label: rows, spurious_signal, accepted, systematic, settings_sha256}; signal {yield, error,
local_significance, spurious_systematic, total_error}; envelope {mu_hat, best, interval, total_interval,
coverage}; assumption_ledger, warnings. The applicability conditions are declared in the tool contract
(core/stats/applicability_table.json); --applicability FILE gives overrides and declarations
(skills/hep-statistics/references/applicability.md).
Usage:
  python3 background_functions.py order-select --input sidebands.json --order-test f-test
  python3 background_functions.py spurious-signal --input template.json > spur.json
  python3 background_functions.py signal-fit --input spectrum.json --spurious-signal spur.json
  python3 background_functions.py discrete-profile --input spectrum.json --spurious-signal spur.json --coverage-toys 200 --seed 1
Exit codes: 0 ok; 1 refused (no candidate below the spurious-signal threshold, the chosen function above it, a
with/without-peak comparison, the signal window outside the fit range) or failed (a fit did not converge, too many
failed toys, the envelope coverage below nominal); 2 rejected input; 3 incomplete (a route to toys without toys, a
signal yield or envelope without the spurious-signal test, an envelope without coverage toys, a template whose MC
error needs --mc-toys, NumPy or SciPy missing).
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

ENTRY = "skills/hep-statistics/scripts/background_functions.py"
LABEL = "[General method]"
OPERATIONS = ("order-select", "order-toys", "spurious-signal", "signal-fit", "discrete-profile")
MAX_BINS = 400                # validated runtime of the fits (o)
MAX_MASSES = 200              # scan masses (o)
MAX_CANDIDATES = 12           # candidate functions (o)
MIN_TOYS = 99
MAX_TOYS = 100_000            # order-toys per pair and hypothesis (partitioning)
MAX_MC_TOYS = 10_000          # spurious-signal template toys (partitioning)
MAX_COVERAGE_TOYS = 5_000     # discrete-profile coverage toys per candidate (partitioning)
DEFAULT_CL = 0.6827
DEFAULT_ALLOWANCE_QUANTILE = 0.68  # [Proposal] (as nonparametric_background.py)
BOUND_CL = 0.95               # fixed tool constant: one-sided bound of the coverage check (Bonferroni over candidates)
MIN_COVERAGE_TOYS = 50        # fixed tool constant: smallest --coverage-toys accepted
# the largest failed fraction of the template toys is the contract threshold toy-failures-max of spurious-signal
SPECTRUM_KEYS = {"edges", "counts", "sqrt_s"}
KEYS = {"order-select": SPECTRUM_KEYS | {"candidates", "alpha", "toys", "signal"},
        "order-toys": SPECTRUM_KEYS | {"candidates", "alpha", "toys", "signal"},
        "spurious-signal": {"edges", "template", "template_variance", "sqrt_s", "signal_width", "masses", "threshold",
                            "candidates"},
        "signal-fit": SPECTRUM_KEYS | {"function", "signal"},
        "discrete-profile": SPECTRUM_KEYS | {"candidates", "signal", "penalty_per_parameter", "cl"}}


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


def _model_comparison():
    """model_comparison.py (INF-4), the sibling script: its toy p-value rule."""
    import importlib.util
    name = "_hepstats_model_comparison"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("model_comparison.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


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


def _sha(rec) -> str:
    try:
        from core.canonical import canonical_sha256
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from core.canonical import canonical_sha256
    return canonical_sha256(rec)


# ----------------------------------------------------------------------------- input
class Spectrum:
    def __init__(self, doc: dict, key: str = "counts", integer: bool = True):
        edges, y = doc.get("edges"), doc.get(key)
        if not (_nums(edges) and len(edges) >= 4) or any(b <= a for a, b in zip(edges, edges[1:])):
            raise BackgroundError("edges is a strictly increasing list of at least 4 finite numbers")
        if not (_nums(y) and len(y) == len(edges) - 1) or min(y) < 0:
            raise BackgroundError(f"{key} must be {len(edges) - 1} finite numbers >= 0 (one per bin)")
        if integer and any(v != int(v) for v in y):
            raise BackgroundError(f"{key} must be integer counts (a Poisson spectrum)")
        if len(y) > MAX_BINS:
            _plugin_import("_caps").exceed("bins", len(y), MAX_BINS, BackgroundError, f"at most {MAX_BINS} bins")
        s = doc.get("sqrt_s")
        if s is not None and not (_num(s) and s > 0):
            raise BackgroundError("sqrt_s is a positive number")
        self.edges, self.y, self.sqrt_s = [float(e) for e in edges], [float(v) for v in y], s
        self.n = len(self.y)
        self.lo, self.hi = self.edges[0], self.edges[-1]


def _functions(doc, key: str = "candidates") -> list:
    BF = _plugin_import("background_families")
    c = doc.get(key)
    if not isinstance(c, list) or len(c) < 1:
        raise BackgroundError(f"{key} is a non-empty list of functions {{family, order}}")
    if len(c) > MAX_CANDIDATES:
        _plugin_import("_caps").exceed("candidates", len(c), MAX_CANDIDATES, BackgroundError,
                                       f"at most {MAX_CANDIDATES} candidate functions")
    out = [BF.parse_function(f, BackgroundError) for f in c]
    labels = [BF.label(f) for f in out]
    if len(set(labels)) != len(labels):
        raise BackgroundError(f"{key} repeats a function")
    return out


def _model(spec: dict, sp: Spectrum, signal: bool = False):
    """The function on the spectrum's bins; rejected when its parameters (plus the signal yield) exceed the bins."""
    BF = _plugin_import("background_families")
    k = BF.n_parameters(BF.parse_function(spec, BackgroundError)) + (1 if signal else 0)
    if k > sp.n:
        raise BackgroundError(f"{BF.label(spec)} has {k} parameters{' with the signal yield' if signal else ''} but "
                              f"the spectrum only {sp.n} bins: it is not identified")
    return BF.Model(spec, sp.edges, sp.sqrt_s, BackgroundError)


def _signal(doc) -> dict:
    s = doc.get("signal")
    if not isinstance(s, dict) or set(s) != {"mass", "width"} or not (_num(s["mass"]) and _num(s["width"])) \
            or s["width"] <= 0:
        raise BackgroundError("signal is {mass, width > 0} (a Gaussian peak)")
    return {"mass": float(s["mass"]), "width": float(s["width"])}


def _margin(sp: Spectrum, mass: float, width: float) -> float:
    return min(mass - sp.lo, sp.hi - mass) / width


def _masses(spec_m) -> list:
    if _nums(spec_m) and spec_m:
        out = [float(m) for m in spec_m]
    elif isinstance(spec_m, dict) and set(spec_m) == {"start", "stop", "step"} and all(_num(spec_m[k]) for k in spec_m) \
            and spec_m["step"] > 0 and spec_m["stop"] >= spec_m["start"]:
        n = int(math.floor((spec_m["stop"] - spec_m["start"]) / spec_m["step"] + 1e-9)) + 1
        if n > MAX_MASSES:
            _plugin_import("_caps").exceed("scan masses", n, MAX_MASSES, BackgroundError, f"at most {MAX_MASSES} masses")
        return [spec_m["start"] + i * spec_m["step"] for i in range(n)]
    else:
        raise BackgroundError("masses is a non-empty list of numbers or {start, stop, step > 0}")
    if len(out) > MAX_MASSES:
        _plugin_import("_caps").exceed("scan masses", len(out), MAX_MASSES, BackgroundError,
                                       f"at most {MAX_MASSES} masses")
    return out


def _toys(doc: dict, required: bool):
    t = doc.get("toys")
    if t is None:
        if required:
            raise BackgroundError("toys {n, seed, ensemble: plug-in} are required")
        return None
    if not isinstance(t, dict) or set(t) != {"n", "seed", "ensemble"}:
        raise BackgroundError("toys is {n, seed, ensemble}")
    n, seed = t["n"], t["seed"]
    if isinstance(n, bool) or not isinstance(n, int) or n < MIN_TOYS:
        raise BackgroundError(f"toys.n must be an integer >= {MIN_TOYS}")
    if n > MAX_TOYS:
        _plugin_import("_caps").refuse("toys", n, MAX_TOYS, BackgroundError, f"toys.n must be at most {MAX_TOYS}",
                                       "partitioning")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise BackgroundError("toys.seed must be an integer (recorded)")
    if t["ensemble"] != "plug-in":
        raise BackgroundError("toys.ensemble must be plug-in: the background functions have no auxiliary measurement, "
                              "toys are generated at the fitted means of the hypothesis")
    return {"n": n, "seed": seed, "ensemble": "plug-in"}


def _alpha(doc) -> float:
    a = doc.get("alpha")
    if not (_num(a) and 0 < a < 1):
        raise BackgroundError("alpha (the size of each order test) is declared in (0, 1); there is no default")
    return float(a)


# ----------------------------------------------------------------------------- runs
class Run:
    def __init__(self, args, options: dict):
        self.args, self.options = args, options
        self.contexts: list = []

    def context(self, op: str):
        ap = _plugin_import("applicability")
        ctx = ap.Context(ap.load(ENTRY, op), self.options, error=BackgroundError)
        self.contexts.append(ctx)
        return ctx


def _fit_record(model, r: dict, counts) -> dict:
    import numpy as np
    BF = _plugin_import("background_families")
    rec = {"function": dict(model.spec), "label": BF.label(model.spec), "n_parameters": model.k,
           "parameter_names": list(model.names), "converged": r["converged"], "verdict": r["verdict"]}
    if r["means"] is not None:
        dev = BF.deviance(r["means"], counts)
        dof = len(counts) - model.k - (1 if r.get("mu") is not None and model.signal is not None else 0)
        rec.update(parameters=r["theta"], deviance=dev, ndf=dof, gof_p=BF.gof_p(dev, dof),
                   min_expected=float(np.min(r["means"])))
        if r["cov"] is not None:
            rec["errors"] = [math.sqrt(max(0.0, float(r["cov"][i, i]))) for i in range(model.k)]
    return rec


def _check_no_peak(ctx, doc) -> bool:
    item = ctx.check("no-peak-comparison", "signal" not in doc,
                     message="order selection compares background functions only: a comparison with against without a "
                             "peak has the peak position and width not identified without it (the Davies problem), "
                             "so neither the F-test nor Wilks gives its global p-value; use signal-fit for the local "
                             "test at a fixed mass and look_elsewhere.py or global_significance.py for the global one")
    return item["result"] == "pass"


def _chain_fits(models, counts, previous=None) -> list:
    """Background-only fits in order; a function nested in the one before starts also from its embedding (and from
    its previous fit, for toys), so a larger nested function never fits worse than the smaller one."""
    BF = _plugin_import("background_families")
    fits = []
    for j, m in enumerate(models):
        starts = []
        if previous is not None:
            starts.append(previous[j]["theta"])
        if j and fits[-1]["theta"] is not None:
            starts.append(BF.embed(models[j - 1].spec, fits[-1]["theta"], m.spec))
            starts += BF.extra_starts(models[j - 1].spec, fits[-1]["theta"], m.spec)
        fits.append(BF.fit(m, counts, None, [s for s in starts if s is not None]))
    return fits


def _background_fits(sp: Spectrum, specs: list) -> tuple:
    models = [_model(s, sp) for s in specs]
    return models, _chain_fits(models, sp.y)


def op_order_select(run: Run, doc: dict) -> dict:
    BF = _plugin_import("background_families")
    ctx = run.context("order-select")
    sp, specs, alpha = Spectrum(doc), _functions(doc), _alpha(doc)
    if len(specs) < 2:
        raise BackgroundError("order selection needs at least two candidates")
    toys = _toys(doc, required=False)
    out = {"operation": "order-select", "test": run.args.order_test, "alpha": alpha}
    if not _check_no_peak(ctx, doc):
        return out
    models, fits = _background_fits(sp, specs)
    out["fits"] = [_fit_record(m, f, sp.y) for m, f in zip(models, fits)]
    ctx.check("fits-converged", all(f["converged"] for f in fits),
              evidence={BF.label(m.spec): f["converged"] for m, f in zip(models, fits)},
              message="a background-only fit did not converge: its deviance is not a minimum")
    if ctx.status() != "ok":
        return out
    pairs, routed = [], []
    min_exp, worst_gof, min_dof = math.inf, 1.0, math.inf
    for j, (a, b) in enumerate(zip(models, models[1:])):
        fa, fb = fits[j], fits[j + 1]
        kind = BF.nesting(a.spec, b.spec)
        da, db = BF.deviance(fa["means"], sp.y), BF.deviance(fb["means"], sp.y)
        rec = {"smaller": BF.label(a.spec), "larger": BF.label(b.spec), "nesting": kind,
               "deviance": [da, db], "n_parameters": [a.k, b.k]}
        if kind == "regular" and b.k > a.k:     # an asymptotic reference only for regular pairs (review r1 N4)
            min_dof = min(min_dof, sp.n - b.k)
            res = BF.f_test(da, db, a.k, b.k, sp.n) if run.args.order_test == "f-test" else BF.wilks(da, db, a.k, b.k)
            rec.update(statistic=res["statistic"], p_value_asymptotic=res["p_value"],
                       reference=(f"F({res['dof'][0]}, {res['dof'][1]})" if run.args.order_test == "f-test"
                                  else f"chi2_{res['dof'][0]}"))
            min_exp = min(min_exp, min(float(min(fa["means"])), float(min(fb["means"]))))
            gp = BF.gof_p(db, sp.n - b.k)
            worst_gof = min(worst_gof, gp if gp is not None else 0.0)
        if kind != "regular":
            routed.append(j)
            rec["asymptotic_reference"] = "none: the pair is not regularly nested (calibrated by toys)"
        pairs.append(rec)
    nested_ok = all(p["nesting"] != "none" for p in pairs)
    regular_ok = all(p["nesting"] == "regular" for p in pairs if p["nesting"] != "none")
    ctx.check("nested-pairs", nested_ok, evidence={"non_nested": [f"{p['smaller']} / {p['larger']}" for p in pairs
                                                                  if p["nesting"] == "none"]},
              message="a tested pair is not nested (different families or not consecutive orders): no F or chi2 "
                      "reference exists; toy calibration (order-toys)")
    ctx.check("regular-nesting", regular_ok,
              evidence={"irregular": [f"{p['smaller']} / {p['larger']}" for p in pairs if p["nesting"] == "irregular"]},
              message="a nested pair is irregular (exp-sum: the extra amplitude on its boundary, the extra slope not "
                      "identified under the smaller function): the asymptotic references do not hold; toy calibration")
    ctx.check("asymptotic-counts", min_exp if math.isfinite(min_exp) else None, evidence={"min_expected": min_exp},
              message=f"the smallest expected bin count is {min_exp:.3g}: the deviance difference is not yet "
                      "chi2 (or F) distributed; toy calibration")
    if run.args.order_test == "f-test" and math.isfinite(min_dof):
        ctx.check("f-test-dof", min_dof, evidence={"smallest_residual_dof": min_dof},
                  message=f"the larger function of a pair leaves {min_dof} residual degrees of freedom: the F reference "
                          "F(dk, n - k) needs at least one; toy calibration")
    if any(ctx.fired.get(c) == "route" for c in ("nested-pairs", "regular-nesting", "asymptotic-counts", "f-test-dof")):
        out["pairs"] = pairs
        ctx.check("toys-for-route", toys is not None,
                  message="a pair needs toy calibration (order-toys): give toys {n, seed, ensemble: plug-in} in the "
                          "input or run order-toys")
        if toys is None:
            return out
        res = _order_toys(run, doc, sp, models, fits, alpha, toys, ctx_name="order-toys")
        res["method_switched_from"] = "order-select"
        return res
    if run.args.order_test == "f-test":
        ctx.check("larger-model-adequate", worst_gof, evidence={"smallest_gof_p_of_larger": worst_gof},
                  message=f"the larger function of a pair fits poorly (goodness-of-fit p {worst_gof:.3g}): the F-test "
                          "denominator then measures misfit, not noise")
    selected = None
    for j, p in enumerate(pairs):
        pv = p.get("p_value_asymptotic")
        if pv is None:                        # cannot happen after the routes above; never compared as a number
            raise BackgroundError(f"no asymptotic p-value for {p['smaller']} / {p['larger']}")
        p["rejects_smaller"] = pv < alpha
        if selected is None and not p["rejects_smaller"]:
            selected = j
    out["pairs"] = pairs
    out.update(_selection(models, pairs, selected))
    return out


def _selection(models, pairs, selected) -> dict:
    BF = _plugin_import("background_families")
    if selected is None:
        return {"selected": BF.label(models[-1].spec), "selection_note": "every test rejected the smaller function: the "
                "largest candidate is selected and may itself be insufficient (add higher orders)"}
    return {"selected": BF.label(models[selected].spec),
            "selection_note": "the first function whose test against the next one does not reject at alpha"}


def _poisson_toys(means, seed: int, n: int):
    import numpy as np
    te = _plugin_import("toy_ensemble")
    for i in range(n):
        yield np.random.default_rng(te.toy_seed(seed, i)).poisson(means).astype(float)


def _calibrate(models, fits, sp, statistic, seed, toys, under, upper, observed):
    """Toys at the fit of models[under]: values of statistic(counts) and the INF-4 p-value."""
    BF = _plugin_import("background_families")
    mc = _model_comparison()
    values, failed = [], 0
    kind = BF.nesting(models[0].spec, models[1].spec)
    nested = kind != "none"
    for counts in _poisson_toys(fits[under]["means"], seed, toys["n"]):
        rs = _chain_fits(models, counts, fits) if nested else \
            [BF.fit(m, counts, None, [f["theta"]]) for m, f in zip(models, fits)]
        # irregular pair: the larger function's fit is used for its minimum value only (its extra terms are flat
        # under the smaller function, so its Hessian may be singular or its gradient test fail on that ridge)
        usable = [BF.minimum_found(rs[0]), BF.minimum_found(rs[1]) or (
            kind == "irregular" and rs[1]["means"] is not None and math.isfinite(rs[1]["nll"]))]
        if not all(usable):
            failed += 1
            continue
        devs = [BF.deviance(r["means"], counts) for r in rs]
        if nested and devs[1] > devs[0] + 1e-6 * max(1.0, devs[0]):
            failed += 1                  # the larger nested function did not reach the smaller one's minimum
            continue
        values.append(statistic(*devs))
    return dict(mc.toy_p_value(values, observed, failed, upper=upper), seed=seed), failed


def _order_toys(run: Run, doc, sp, models, fits, alpha, toys, ctx_name: str = "order-toys") -> dict:
    BF = _plugin_import("background_families")
    ctx = run.context(ctx_name)
    out = {"operation": "order-toys", "alpha": alpha, "toys": toys,
           "fits": [_fit_record(m, f, sp.y) for m, f in zip(models, fits)]}
    _check_no_peak(ctx, doc)
    ctx.check("fits-converged", all(f["converged"] for f in fits),
              evidence={BF.label(m.spec): f["converged"] for m, f in zip(models, fits)},
              message="a background-only fit did not converge: its deviance is not a minimum")
    if ctx.status() != "ok":
        return out
    pairs, selected, total_failed, total = [], None, 0, 0
    gens = []
    for j, (a, b) in enumerate(zip(models, models[1:])):
        fa, fb = fits[j], fits[j + 1]
        da, db = BF.deviance(fa["means"], sp.y), BF.deviance(fb["means"], sp.y)
        kind = BF.nesting(a.spec, b.spec)
        rec = {"smaller": BF.label(a.spec), "larger": BF.label(b.spec), "nesting": kind, "deviance": [da, db],
               "n_parameters": [a.k, b.k]}
        pm, pf = [a, b], [fa, fb]
        if kind != "none":
            q = max(0.0, da - db)
            cal, failed = _calibrate(pm, pf, sp, lambda x, y: max(0.0, x - y), toys["seed"] + 2 * j, toys, 0, True, q)
            rec.update(statistic=q, statistic_definition="q = D_smaller - D_larger", p_value=cal["p_value"],
                       calibration={"under": rec["smaller"], **cal})
            total_failed, total = total_failed + failed, total + toys["n"]
            rec["rejects_smaller"] = cal["p_value"] < alpha
        else:
            t_obs = da - db
            ca, fa_n = _calibrate(pm, pf, sp, lambda x, y: x - y, toys["seed"] + 2 * j, toys, 0, True, t_obs)
            cb, fb_n = _calibrate(pm, pf, sp, lambda x, y: x - y, toys["seed"] + 2 * j + 1, toys, 1, False, t_obs)
            rec.update(statistic=t_obs, statistic_definition="T = D_A - D_B (A the smaller, B the larger)",
                       p_value=ca["p_value"], p_value_under_larger=cb["p_value"],
                       calibration={"under_smaller": ca, "under_larger": cb},
                       note="non-nested (model_comparison.py non-nested, INF-4): p under A is P(T >= T_obs | A), p "
                            "under B is P(T <= T_obs | B); both reported, neither a chi-square p-value")
            total_failed, total = total_failed + fa_n + fb_n, total + 2 * toys["n"]
            rec["rejects_smaller"] = ca["p_value"] < alpha
        gens.append(list(fa["theta"]))
        pairs.append(rec)
        if selected is None and not rec["rejects_smaller"]:
            selected = j
    ctx.check("toy-failures-max", total_failed / total if total else 1.0,
              evidence={"failed": total_failed, "toys": total},
              message=f"{total_failed} of {total} toys failed: the calibrated p-values are not reliable")
    if gens:  # every toy of a pair is drawn at one fixed point (the smaller function's fit): the plug-in signature
        ctx.ensemble(toys["ensemble"], aux=None, generation=[gens[0], gens[0]])
    out["pairs"] = pairs
    out.update(_selection(models, pairs, selected))
    return out


def op_order_toys(run: Run, doc: dict) -> dict:
    sp, specs, alpha = Spectrum(doc), _functions(doc), _alpha(doc)
    if len(specs) < 2:
        raise BackgroundError("order selection needs at least two candidates")
    if "signal" in doc:                       # the Davies refusal before the toy check (review r1 N3)
        ctx = run.context("order-toys")
        _check_no_peak(ctx, doc)
        return {"operation": "order-toys", "alpha": alpha}
    toys = _toys(doc, required=True)
    models, fits = _background_fits(sp, specs)
    return _order_toys(run, doc, sp, models, fits, alpha, toys)


# ----------------------------------------------------------------------------- spurious signal
def settings_record(spec: dict, sp: Spectrum, width: float) -> dict:
    """The settings a signal-fit or discrete-profile must share with the spurious-signal scan (sha256 compared)."""
    return {"function": dict(spec), "fit_range": [sp.lo, sp.hi], "bins": sp.n, "edges": list(sp.edges),
            "signal_width": float(width), "sqrt_s": sp.sqrt_s}


def _scaled_poisson(template, variance, rng):
    """One fluctuation of a weighted template: k ~ Poisson(t^2 / v), toy = k v / t (mean t, variance v; bins with
    v = 0 unchanged)."""
    import numpy as np
    t, v = np.asarray(template, float), np.asarray(variance, float)
    out = t.copy()
    m = (v > 0) & (t > 0)
    out[m] = rng.poisson(t[m] ** 2 / v[m]) * v[m] / t[m]
    return out


def _toy_scan(spec: dict, sp: Spectrum, toy, masses, width: float):
    """Yields of one template toy at every mass: background_families.yield_scan, and a fit that failed from its warm
    start retried once from the background-only fit (review r2 C6; the first mass already starts from it in
    yield_scan, so it is not retried, r3 N18). Returns ([(mass, yield)] or None, retries, rescues)."""
    BF = _plugin_import("background_families")
    ts = BF.yield_scan(spec, sp.edges, toy, masses, width, sp.sqrt_s, None, BackgroundError)
    rows = {r["mass"]: r["yield"] for r in ts["rows"]}
    failed = [m for m in ts["failed_masses"] if float(m) != float(masses[0])]
    rescued = 0
    if failed:
        model = BF.Model(spec, sp.edges, sp.sqrt_s, BackgroundError)
        bkg = BF.fit(model, toy, None)
        for m in failed:
            if bkg["theta"] is None:
                break
            model.signal = BF.signal_template(sp.edges, m, width)
            r = BF.fit(model, toy, "free", [list(bkg["theta"]) + [0.0]])
            if r["converged"]:
                rows[float(m)] = float(r["mu"])
                rescued += 1
    if len(rows) != len(masses):
        return None, len(failed), rescued
    return [(float(m), rows[float(m)]) for m in masses], len(failed), rescued


def op_spurious(run: Run, doc: dict) -> dict:
    import numpy as np
    BF, SS = _plugin_import("background_families"), _plugin_import("spurious_signal")
    args = run.args
    ctx = run.context("spurious-signal")
    need = {"edges", "template", "signal_width", "masses", "threshold", "candidates"}
    if not need <= set(doc):
        raise BackgroundError(f"the input has {sorted(need)} and optional template_variance, sqrt_s")
    sp = Spectrum(doc, "template", integer=False)
    specs = _functions(doc)
    thr = SS.threshold(doc["threshold"], error=BackgroundError)
    width = doc["signal_width"]
    if not (_num(width) and width > 0):
        raise BackgroundError("signal_width is a positive number")
    tv = doc.get("template_variance")
    if tv is not None and not (_nums(tv) and len(tv) == sp.n and min(tv) >= 0):
        raise BackgroundError(f"template_variance is {sp.n} numbers >= 0")
    masses = _masses(doc["masses"])
    for s in specs:
        _model(s, sp, signal=True)                       # rejects a family that cannot run on this range before any fit
    margin = min(_margin(sp, m, width) for m in masses)
    ctx.check("signal-window-inside-range", margin, evidence={"smallest_margin_widths": margin},
              message=f"a scanned mass is {margin:.3g} widths from the edge of the fit range: the background cannot "
                      "be separated from a signal there; restrict the scan")
    ctx.check("template-background-only", message="the template is assumed to contain no signal (a background-only "
                                                  "simulation or Asimov set); declare template-background-only")
    ctx.check("template-normalized-to-data", message="error_data is the yield error of a data set the size of the "
                                                     "template: the template must be normalized to the expected "
                                                     "data yield; declare template-normalized-to-data")
    if ctx.status() == "refused":
        return {"operation": "spurious-signal"}
    if args.mc_toys and args.seed is None:
        raise BackgroundError("--mc-toys needs --seed")
    if args.mc_toys and tv is None:
        raise BackgroundError("--mc-toys needs template_variance")
    if args.mc_toys > MAX_MC_TOYS:
        _plugin_import("_caps").refuse("mc toys", args.mc_toys, MAX_MC_TOYS, BackgroundError,
                                       f"--mc-toys must be at most {MAX_MC_TOYS}", "partitioning")
    cands, worst_precision, not_measured, worst_allowance, toy_failures = {}, 0.0, [], None, {}
    for s in specs:
        lab = BF.label(s)
        scan = BF.yield_scan(s, sp.edges, sp.y, masses, float(width), sp.sqrt_s, tv, BackgroundError)
        rec = {"function": s, "rows": scan["rows"], "failed_masses": scan["failed_masses"],
               "settings": settings_record(s, sp, width)}
        rec["settings_sha256"] = _sha(rec["settings"])
        if scan["failed_masses"] or not scan["rows"]:
            rec.update(verdict="not-measured", accepted=False,
                       note=f"the signal-plus-background fit did not converge at masses {scan['failed_masses']}")
            not_measured.append(lab)
            cands[lab] = rec
            continue
        first = SS.verdict(scan["rows"], thr, None, error=BackgroundError)
        precision = SS.mc_precision(first) if tv is not None else None     # unknown without a variance (r1 C2)
        allowance = None
        if args.mc_toys:
            rng = np.random.default_rng(args.seed)
            base = {r["mass"]: r["yield"] for r in scan["rows"]}
            maxima, retried, rescued = [], 0, 0
            for _ in range(args.mc_toys):
                toy = _scaled_poisson(sp.y, tv, rng)
                rows, n_retry, n_rescue = _toy_scan(s, sp, toy, masses, float(width))
                retried += n_retry
                rescued += n_rescue
                if rows is None:
                    continue
                maxima.append(max(abs(y - base[m]) for m, y in rows))
            failed_toys = args.mc_toys - len(maxima)
            frac = failed_toys / args.mc_toys
            toy_failures[lab] = frac
            rec["mc_toys"] = {"n": args.mc_toys, "used": len(maxima), "failed": failed_toys, "failed_fraction": frac,
                              "masses_retried_from_background_only": retried,
                              "masses_rescued_by_the_retry": rescued, "seed": args.seed,
                              "quantile": args.allowance_quantile}
            if not maxima or frac > ctx.threshold("toy-failures-max"):
                rec.update(verdict="not-measured", accepted=False,
                           note="no template toy succeeded" if not maxima else
                           f"{failed_toys} of {args.mc_toys} template toys failed (more than the toy-failures-max "
                           "threshold)")
                not_measured.append(lab)
                cands[lab] = rec
                continue
            allowance = SS.allowance_from_maxima(maxima, args.allowance_quantile, error=BackgroundError)
            rec["mc_toys"].update(allowance=allowance, mean_max=float(np.mean(maxima)))
        if precision is not None:
            worst_precision = max(worst_precision, precision)
        rs = SS.verdict(scan["rows"], thr, allowance, error=BackgroundError)
        if allowance is not None:              # the allowance against the threshold in events at the maximum (r1 C3)
            # of the threshold comparison: the verdict's worst mass, not the mass of the largest |yield|, which is set
            # by rounding when every yield is numerically 0 (the template is the candidate; PR #481 CI on AMD)
            err_at = {r["mass"]: r["error_data"] for r in scan["rows"]}
            thr_events = thr["value"] if thr["kind"] == "events" else thr["value"] * err_at[rs["worst_mass"]]
            worst_allowance = max(worst_allowance or 0.0, allowance / thr_events)
        if tv is None:                         # the template's MC error is unknown, not 0 (r1 C2)
            rs = dict(rs, mc_error_at_max=None)
            rec["rows"] = [dict(r, error_mc=None) for r in scan["rows"]]
        rec.update(spurious_signal=rs, verdict=rs["verdict"], accepted=rs["verdict"] == "below-threshold",
                   systematic=SS.systematic(rs), mc_precision=precision)
        cands[lab] = rec
    ctx.check("scan-fits-converged", not not_measured, evidence={"not_measured": not_measured},
              message=f"no spurious-signal measurement for {', '.join(not_measured)} (a fit did not converge): those "
                      "candidates are not accepted")
    cal = {"method": "template fluctuation toys", "n_toys": args.mc_toys, "quantile": args.allowance_quantile,
           "outcome": "holds"} if args.mc_toys else None
    if tv is None:
        ctx.check("template-mc-error-negligible",
                  message="no template_variance: the template's MC error of the spurious signal is unknown (reported "
                          "null); give template_variance, or declare template-mc-error-negligible (an analytic, "
                          "smoothed or Asimov template) with the reason")
    if args.mc_toys:
        worst_fail = max(toy_failures.values()) if toy_failures else None
        ctx.check("toy-failures-max", worst_fail,
                  evidence={"failed_fraction": toy_failures, "n_toys": args.mc_toys},
                  message=f"template toys failed for some candidates (failed fractions {toy_failures}): a candidate "
                          "above the threshold is not measured; the remaining fits are kept")
        # not-checked (value None) when no candidate produced an allowance (review r2 N12)
        ctx.check("allowance-below-threshold", worst_allowance, evidence={"allowance_over_threshold": worst_allowance},
                  message=f"the MC allowance is {worst_allowance or 0.0:.3g} of the threshold (events at the maximum): the "
                          "template's statistics cannot decide the threshold comparison; a larger or smoothed "
                          "template is needed")
    ctx.check("template-mc-precision", worst_precision if tv is not None else None,
              evidence={"mc_error_over_threshold": worst_precision if tv is not None else None},
              calibration=cal,
              message=f"the template's MC error at the scan maximum is {worst_precision:.3g} of the threshold: the "
                      "maximum is biased upward by template statistics; give --mc-toys N --seed S for the allowance")
    accepted = [lab for lab, r in cands.items() if r.get("accepted")]
    ctx.check("candidate-below-threshold", bool(accepted),
              evidence={lab: r.get("verdict") for lab, r in cands.items()},
              message="no candidate function has a spurious signal below the declared threshold: every one is "
                      "rejected as a background model")
    return {"operation": "spurious-signal", "signal_width": float(width), "masses": masses, "threshold": thr,
            "candidates": cands, "accepted": accepted,
            "rejected": [lab for lab in cands if lab not in accepted]}


def _read_spurious(path: str, sp: Spectrum, specs: list, width: float, mass: float) -> dict:
    """{label: candidate record} of the spurious-signal output for the given functions (settings must match)."""
    BF = _plugin_import("background_families")
    doc = read_json(path)
    if not isinstance(doc, dict) or doc.get("operation") != "spurious-signal" or not isinstance(doc.get("candidates"),
                                                                                               dict):
        raise BackgroundError("--spurious-signal takes the JSON output of background_functions.py spurious-signal")
    out = {}
    for s in specs:
        lab = BF.label(s)
        rec = doc["candidates"].get(lab)
        if rec is None:
            raise BackgroundError(f"the spurious-signal scan has no candidate {lab}")
        if rec.get("settings_sha256") != _sha(settings_record(s, sp, width)):
            raise BackgroundError(f"the spurious-signal scan of {lab} used other settings (fit range, bins, signal "
                                  "width, sqrt_s or bin edges) than this fit: settings_sha256 differs")
        rs = rec.get("spurious_signal")
        if rs is not None:
            lo, hi = rs["mass_range"]
            if not lo <= mass <= hi:
                raise BackgroundError(f"the signal mass {mass:g} lies outside the scanned range [{lo:g}, {hi:g}]")
        out[lab] = rec
    status = doc.get("status")
    usable = status == "ok" or (status == "refused" and [i.get("name") for i in doc.get("assumption_ledger") or []
                                                         if i.get("result") == "fail" and i.get("action") == "none"]
                                == ["candidate-below-threshold"])
    return {"candidates": out, "status": status, "usable": usable, "warnings": list(doc.get("warnings") or [])}


def op_signal_fit(run: Run, doc: dict) -> dict:
    import numpy as np
    BF, SS = _plugin_import("background_families"), _plugin_import("spurious_signal")
    ctx = run.context("signal-fit")
    if "function" not in doc or "signal" not in doc:
        raise BackgroundError("signal-fit needs function and signal")
    sp = Spectrum(doc)
    spec = _functions({"f": [doc["function"]]}, "f")[0]
    sig = _signal(doc)
    model = _model(spec, sp, signal=True)
    margin = _margin(sp, sig["mass"], sig["width"])
    ctx.check("signal-window-inside-range", margin, evidence={"margin_widths": margin},
              message=f"the signal mass is {margin:.3g} widths from the edge of the fit range: the background cannot be "
                      "separated from the signal there")
    out = {"operation": "signal-fit", "function": BF.label(spec), "signal_model": dict(sig, shape="gaussian")}
    if ctx.status() == "refused":
        return out
    model.signal = BF.signal_template(sp.edges, sig["mass"], sig["width"])
    bkg = BF.fit(model, sp.y, None)
    r = BF.fit(model, sp.y, "free", [list(bkg["theta"]) + [0.0]] if bkg["theta"] is not None else ())
    ctx.check("fit-converged", r["converged"] and bkg["converged"],
              evidence={"signal_plus_background": r["verdict"].get("status"),
                        "background_only": bkg["verdict"].get("status")},
              message="the signal-plus-background or background-only fit did not converge")
    out["fit"] = _fit_record(model, r, sp.y)
    if ctx.status() != "ok":
        return out
    err = math.sqrt(float(r["cov"][-1, -1]))
    q0 = max(0.0, 2.0 * (bkg["nll"] - r["nll"]))
    z = math.copysign(math.sqrt(q0), r["mu"])
    from statistics import NormalDist
    signal = {"yield": r["mu"], "error": err, "local_significance": {
        "q0": q0, "z": z, "p_value_one_sided": 1.0 - NormalDist().cdf(z),
        "reference": "chi2_1 (yield unconstrained, the mass and width fixed): local only",
        "global": "not computed: the global p-value over masses needs toys or the look-elsewhere correction "
                  "(look_elsewhere.py, global_significance.py); the asymptotic local formula is not a global p"}}
    w = np.abs(sp.edges[1] - sp.edges[0])
    near = [i for i, c in enumerate(0.5 * (np.array(sp.edges[1:]) + np.array(sp.edges[:-1])))
            if abs(c - sig["mass"]) <= 2 * sig["width"] + w]
    min_exp = float(min(r["means"][i] for i in near)) if near else float(min(r["means"]))
    ctx.check("asymptotic-counts", min_exp, evidence={"min_expected_in_window": min_exp},
              message=f"the smallest expected count within 2 widths of the mass is {min_exp:.3g}: the chi2_1 local "
                      "p-value is approximate; calibrate with toys")
    gp = out["fit"].get("gof_p")
    ctx.check("goodness-of-fit", gp if gp is not None else None, evidence={"gof_p": gp},
              message=f"the signal-plus-background fit has goodness-of-fit p {gp if gp is not None else float('nan'):.3g}: "
                      "the function may not describe the spectrum")
    spur = None
    problem = None
    if run.args.spurious_signal:
        info = _read_spurious(run.args.spurious_signal, sp, [spec], sig["width"], sig["mass"])
        rec = info["candidates"][BF.label(spec)]
        if not info["usable"]:
            problem = f"the spurious-signal scan has status {info['status']!r}"
        elif rec.get("spurious_signal") is None:
            problem = f"the spurious-signal scan did not measure {BF.label(spec)} ({rec.get('note')})"
        else:
            spur = rec
    ctx.check("spurious-signal-measured", spur is not None, evidence={"scan_problem": problem} if problem else None,
              message=(f"{problem}: not a measurement of the spurious signal" if problem else
                       "a signal yield needs the spurious-signal test of this function with the same settings "
                       "(spurious-signal, then --spurious-signal FILE): without it the bias of the background "
                       "function is unmeasured"))
    if spur is not None:
        rs = spur["spurious_signal"]
        ctx.check("spurious-signal-below-threshold", rs["verdict"] == "below-threshold",
                  evidence={"max_abs_yield": rs["max_abs_yield"], "threshold_ratio": rs["threshold_ratio"]},
                  message=f"the spurious signal {rs['max_abs_yield']:.4g} of {BF.label(spec)} exceeds the declared "
                          f"threshold (ratio {rs['threshold_ratio']:.3g}): this function is rejected")
        signal["spurious_systematic"] = SS.systematic(rs)
        signal["total_error"] = SS.total_error(err, rs)
        signal["spurious_signal_test"] = {"max_abs_yield": rs["max_abs_yield"], "at_mass": rs["at_mass"],
                                          "threshold": rs["threshold"], "verdict": rs["verdict"],
                                          "mc_error_at_max": rs["mc_error_at_max"]}
    else:
        signal["spurious_systematic"] = None
        signal["total_error"] = None
    out["signal"] = signal
    return out


# ----------------------------------------------------------------------------- discrete profiling
def _envelope(models: dict, counts, penalty: float, level: float):
    """The envelope and its interval; the bracketing step is the largest Hessian yield error of the candidates."""
    BF = _plugin_import("background_families")
    env = BF.envelope_profile(models, counts, penalty)
    if not env["converged"]:
        raise BF.FamilyError("no candidate fit converged")
    errs = [math.sqrt(float(f["cov"][-1, -1])) for f in env["fits"].values() if f["converged"]]
    step = max(errs) * math.sqrt(level) if errs else 1.0
    lo, hi = BF.envelope_interval(env, level, step)
    return env, lo, hi


def op_discrete_profile(run: Run, doc: dict) -> dict:
    import numpy as np
    BF = _plugin_import("background_families")
    tail = _plugin_import("tail_estimation")
    args = run.args
    ctx = run.context("discrete-profile")
    for k in ("candidates", "signal", "penalty_per_parameter"):
        if k not in doc:
            raise BackgroundError("discrete-profile needs candidates, signal and penalty_per_parameter (declared; e.g. "
                                  "1 per parameter in -2 ln L, Dauncey et al. 2015)")
    sp, specs, sig = Spectrum(doc), _functions(doc), _signal(doc)
    pen = doc["penalty_per_parameter"]
    if not (_num(pen) and pen >= 0):
        raise BackgroundError("penalty_per_parameter is a number >= 0 (in -2 ln L units per parameter)")
    cl = doc.get("cl", DEFAULT_CL)
    if not (_num(cl) and 0 < cl < 1):
        raise BackgroundError("cl is in (0, 1)")
    from statistics import NormalDist
    level = NormalDist().inv_cdf(0.5 + cl / 2) ** 2
    models = {}
    for s in specs:
        m = _model(s, sp, signal=True)
        m.signal = BF.signal_template(sp.edges, sig["mass"], sig["width"])
        models[BF.label(s)] = m
    margin = _margin(sp, sig["mass"], sig["width"])
    ctx.check("signal-window-inside-range", margin, evidence={"margin_widths": margin},
              message=f"the signal mass is {margin:.3g} widths from the edge of the fit range")
    out = {"operation": "discrete-profile", "penalty_per_parameter": float(pen), "cl": cl, "level_m2lnl": level,
           "candidates": list(models)}
    if ctx.status() == "refused":
        return out
    spur, problem = None, None
    if args.spurious_signal:
        info = _read_spurious(args.spurious_signal, sp, specs, sig["width"], sig["mass"])
        if not info["usable"]:
            problem = f"the spurious-signal scan has status {info['status']!r}"
        else:
            spur = info["candidates"]
    ctx.check("spurious-signal-measured", spur is not None, evidence={"scan_problem": problem} if problem else None,
              message=(f"{problem}: not a measurement of the spurious signal" if problem else
                       "discrete profiling needs the spurious-signal test of the candidates (spurious-signal, then "
                       "--spurious-signal FILE): candidates above the threshold are rejected and the spurious signal "
                       "of the retained ones is carried"))
    if spur is not None:
        dropped = [lab for lab, r in spur.items() if not r.get("accepted")]
        ctx.check("candidates-below-threshold", not dropped, evidence={"dropped": dropped},
                  message=f"candidates {', '.join(dropped)} exceed the spurious-signal threshold (or were not "
                          "measured) and are left out of the envelope")
        models = {lab: m for lab, m in models.items() if lab not in dropped}
        ctx.check("candidate-retained", bool(models), evidence={"retained": list(models)},
                  message="no candidate passes the spurious-signal test: no envelope")
        if ctx.status() == "refused":
            return out
    try:
        env, lo, hi = _envelope(models, sp.y, float(pen), level)
    except BF.FamilyError as exc:
        ctx.check("envelope-fits-converged", False, message=f"the envelope could not be built: {exc}")
        return out
    ctx.check("envelope-fits-converged", True)
    mu0 = env["mu_hat"]
    out["envelope"] = {"mu_hat": mu0, "best": env["best"], "interval": [lo, hi],
                       "penalized_m2lnl": env["penalized"],
                       "fits": {lab: {"converged": f["converged"], "mu": f["mu"], "nll": f["nll"]}
                                for lab, f in env["fits"].items()}}
    if spur is not None:
        S = max(spur[lab]["systematic"] for lab in models)
        out["envelope"]["spurious_systematic"] = S
        out["envelope"]["spurious_systematic_rule"] = "the largest measured max |S_spur| of the retained candidates"
        out["envelope"]["total_interval"] = [mu0 - math.hypot(mu0 - lo, S), mu0 + math.hypot(hi - mu0, S)]
    # coverage toys from each candidate at mu-hat
    cov = None
    if args.coverage_toys:
        if args.seed is None:
            raise BackgroundError("--coverage-toys needs --seed")
        if args.coverage_toys > MAX_COVERAGE_TOYS:
            _plugin_import("_caps").refuse("coverage toys", args.coverage_toys, MAX_COVERAGE_TOYS, BackgroundError,
                                           f"--coverage-toys must be at most {MAX_COVERAGE_TOYS}", "partitioning")
        if args.coverage_toys < MIN_COVERAGE_TOYS:
            raise BackgroundError(f"--coverage-toys must be at least {MIN_COVERAGE_TOYS}")
        te = _plugin_import("toy_ensemble")
        delta = min(0.03, 0.3 * (1 - cl))
        bonf = 1 - (1 - BOUND_CL) / len(models)
        cov, failed, total = {}, 0, 0
        for c_idx, (lab, m) in enumerate(models.items()):
            truth = BF.fit(m, sp.y, float(mu0), [env["fits"][lab]["theta"]])
            if not truth["converged"]:          # only a converged truth fit generates toys (review r1 N8)
                cov[lab] = {"truth_fit": "failed"}
                failed += args.coverage_toys
                total += args.coverage_toys
                continue
            k = f_n = 0
            for i in range(args.coverage_toys):
                counts = np.random.default_rng(te.toy_seed(args.seed + c_idx, i)).poisson(truth["means"]).astype(float)
                try:
                    _, tlo, thi = _envelope(models, counts, float(pen), level)
                except BF.FamilyError:
                    f_n += 1
                    continue
                k += tlo <= mu0 <= thi
            n = args.coverage_toys
            ub = tail.one_sided_upper(k, n, bonf)
            cov[lab] = {"toys": n, "covered": k, "failed": f_n, "coverage": k / n,
                        "upper_bound": ub, "bound_cl": bonf, "seed": args.seed + c_idx,
                        "failure_policy": "count-as-noncovering"}
            failed, total = failed + f_n, total + n
        z_m = NormalDist().inv_cdf(1 - 0.05 / len(models))
        n_rule = math.ceil(z_m ** 2 * cl * (1 - cl) / delta ** 2)
        out["envelope"]["coverage"] = {"nominal": cl, "delta": delta, "per_truth": cov,
                                       "generated_from": "each retained candidate's conditional fit at mu-hat",
                                       "toys_required_section_7_1": n_rule,
                                       "toys_rule": "N >= z^2_(1 - 0.05 / m) C (1 - C) / delta^2, m the candidates"}
        ctx.check("coverage-toy-count", args.coverage_toys / n_rule,
                  evidence={"toys": args.coverage_toys, "required": n_rule},
                  message=f"{args.coverage_toys} coverage toys per candidate, below the {n_rule} the section 7.1 rule "
                          "needs for this cl and delta: the check can miss an under-coverage of delta")
        ctx.check("toy-failures-max", failed / total if total else 1.0, evidence={"failed": failed, "toys": total},
                  message=f"{failed} of {total} coverage toys failed")
        low = [lab for lab, c in cov.items() if c.get("upper_bound", 0.0) < cl - delta]
        ctx.check("envelope-coverage", not low, evidence={"below": low, "threshold": cl - delta},
                  message=f"the envelope interval under-covers for truths {', '.join(low)}: its coverage is clearly "
                          f"below {cl - delta:.4g} (one-sided {BOUND_CL} bound, Bonferroni)")
    cal = None if cov is None else {"method": "toys from each candidate at mu-hat", "n_toys": args.coverage_toys,
                                    "outcome": "holds"}
    ctx.check("coverage-checked", cov is not None, calibration=cal,
              message="the coverage of discrete profiling is checked with toys generated from each candidate "
                      "function: give --coverage-toys N --seed S")
    return out


# ----------------------------------------------------------------------------- command line
def execute(args, doc, options: dict) -> dict:
    run = Run(args, options)
    if not isinstance(doc, dict):
        raise BackgroundError("the input is a JSON object")
    unknown = sorted(set(doc) - KEYS[args.command])
    if unknown:
        raise BackgroundError(f"unknown key(s) {unknown} for {args.command}")
    op = {"order-select": op_order_select, "order-toys": op_order_toys, "spurious-signal": op_spurious,
          "signal-fit": op_signal_fit, "discrete-profile": op_discrete_profile}[args.command]
    result = op(run, doc)
    base = result.get("status", "ok")
    ctx = run.contexts[-1]
    if len(run.contexts) > 1:   # a route: the ledger of the operation routed from comes first
        for c in run.contexts[:-1]:
            ctx.items = [i for i in c.items] + [i for i in ctx.items if all(
                (i["name"], i["source"]) != (j["name"], j["source"]) for j in c.items)]
            ctx.warnings = c.warnings + [w for w in ctx.warnings if w not in c.warnings]
    out = ctx.finish(result, base)
    out.update(_plugin_import("_caps").report())
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"order-select": "F-test or Wilks between consecutive orders (routes to order-toys)",
             "order-toys": "toy-calibrated order selection, nested and non-nested pairs",
             "spurious-signal": "spurious-signal scan of candidate functions on a background-only template",
             "signal-fit": "signal yield on one function with the spurious signal carried",
             "discrete-profile": "envelope over candidate functions with a declared penalty and coverage toys"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        if name == "order-select":
            g.add_argument("--order-test", choices=("f-test", "wilks"), default="f-test",
                           help="asymptotic test between consecutive orders (default f-test)")
        if name in ("signal-fit", "discrete-profile"):
            g.add_argument("--spurious-signal", default=None, help="JSON output of the spurious-signal operation")
        if name == "spurious-signal":
            g.add_argument("--mc-toys", type=int, default=0, help="template fluctuation toys for the MC allowance")
            g.add_argument("--allowance-quantile", type=float, default=DEFAULT_ALLOWANCE_QUANTILE,
                           help=f"quantile of the toy maxima used as allowance (default {DEFAULT_ALLOWANCE_QUANTILE}, "
                                "[Proposal])")
        if name == "discrete-profile":
            g.add_argument("--coverage-toys", type=int, default=0, help="coverage toys per candidate")
        if name in ("spurious-signal", "discrete-profile"):
            g.add_argument("--seed", type=int, default=None,
                           help="seed of the toys (recorded); candidate or pair j uses seed + j (or seed + 2 j (+ 1)), "
                                "so runs with adjacent seeds share toy streams")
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
    if args.command == "spurious-signal" and (not (0 < args.allowance_quantile < 1) or args.mc_toys < 0):
        print(json.dumps({"label": LABEL, "status": "rejected",
                          "error": "--allowance-quantile is in (0, 1) and --mc-toys >= 0"}))
        return 2
    if args.command == "discrete-profile" and args.coverage_toys < 0:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": "--coverage-toys is >= 0"}))
        return 2
    BF = _plugin_import("background_families")
    try:
        options = ap.read_options(args.applicability, BackgroundError)
        out = execute(args, read_json(args.input), options)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except (BackgroundError, BF.FamilyError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps({"label": LABEL, **out}, indent=1, default=float))
    from core.status import exit_code
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
