#!/usr/bin/env python3
"""Hierarchical models and partial pooling of a parameter that is partially shared across groups (periods,
subdetectors, channels): the normal-normal model with an REML / empirical-Bayes route and a full Bayesian route
(hep-statistics INF-5).

Purpose: a parameter measured in G groups is neither one common value (complete pooling) nor G unrelated values (no
pooling). The model y_g ~ N(theta_g, s_g^2), theta_g ~ N(mu, tau^2) (y_g the group estimate, s_g its standard error,
tau the between-group spread) pools the groups partially: tau = 0 is complete pooling (every theta_g equals the
inverse-variance weighted mean) and tau -> infinity no pooling (theta_g = y_g). The simulator-calibration tool keeps
its own pooled fit (simcal_fit.py pool, core/simcal/pooling.py); this is the general form for group estimates.

Subcommands (operations of contracts/tool_contracts/partial_pooling.json):
  reml   REML / empirical Bayes. tau^2 maximizes the restricted (REML) log-likelihood over tau^2 >= 0: a grid of 400
         points on [0, T_max] (T_max = 10 max(range of y, max s), the multistart) refined by a bounded scalar search.
         tau_hat = 0 is a boundary maximum, accepted only when the first-order Karush-Kuhn-Tucker condition holds
         (derivative of the REML log-likelihood at 0 not positive) and, when that derivative is zero within
         tolerance, the second-order one (curvature not positive); the ledger then carries boundary-minimum (plan
         section 3.7) and no curvature error of tau is reported. tau_hat at T_max fails (not identified).
         Intervals: mu by the modified Hartung-Knapp-Sidik-Jonkman (mHK) t interval with G - 1 degrees of freedom,
         variance max(1, q) / sum w (q the weighted residual mean square; Roever, Knapp and Friede 2015): the declared
         correction for the uncertainty of tau_hat (the plug-in Wald interval, which undercovers when tau_hat is
         uncertain or 0, is reported beside it as a labelled reference). The max(1, q) truncation makes mHK
         conservative near tau_hat = 0; with tau above the standard errors, few groups and unequal errors its
         coverage can be slightly below nominal (INF-5 coverage study). tau by the Q-profile interval (Viechtbauer
         2007: the generalized Q statistic is chi2_{G-1} at the true tau, so the interval is exact in this model;
         its ends are 0 when Q(0) is below the chi2 quantile; when both ends are 0 the interval is flagged
         "degenerate": it does not mean tau is known to be 0, and an upper limit is the better summary). Groups: the shrunken estimates mu_hat + (1 - B_g)
         (y_g - mu_hat), B_g = s_g^2 / (s_g^2 + tau_hat^2), and their plug-in standard deviations, conditional on
         tau_hat (no interval); "group_intervals": true routes the group intervals to bayes (the input then needs a
         "bayes" object). "fixed_tau": t gives the result conditional on a declared tau (no estimation, no tau or mu
         interval); fixed_tau 0 is complete pooling, a large fixed_tau no pooling.
  bayes  full Bayesian. Priors on mu and tau (R8 point prior; tau's support must lie in [0, inf)); p(mu, tau | y)
         with the group parameters integrated out analytically, sampled by an R8 sampler (default core-metropolis,
         INF-3 core/stats/mcmc.py) under the INF-3 convergence conditions (R-hat, bulk and tail ESS, quantile MCSE);
         theta_g drawn exactly from N(mu + (1 - B_g)(y_g - mu), (1 - B_g) s_g^2) for every posterior draw (seeds
         toy_ensemble.toy_seed(seed, 2^21 + g)). Equal-tailed credible intervals of mu, tau and every theta_g with the
         MCSE of their ends. A prior-sensitivity report (alternatives in "sensitivity") is required (R8).
Group input: "groups": [{"name", "estimate", "se"}, ...] (summary form), or [{"name", "model": model-spec document,
"data"?, "start"?}, ...] with "parameter": the pooled parameter's name (model form). The model form fits each group
model (model_comparison.py fit, the verdict of core/stats/fit_diagnostics.py) and takes the estimate of the pooled
parameter with its standard error from the observed information over all free parameters (nuisances profiled); the
normal summary then stands for the group likelihood (stage1-gaussian checks the profile against a parabola).
Input JSON (--input):
  reml:  {"groups", "parameter"?, "cl"?: [levels] ([0.68, 0.95]), "fixed_tau"?: t >= 0, "group_intervals"?: bool,
         "bayes"?: the bayes settings below (needed with group_intervals)}
  bayes: {"groups", "parameter"?, "cl"?, "priors": {"mu": PRIOR, "tau": PRIOR}, "sensitivity"?: {"mu"|"tau":
         [PRIOR, ...]}, "seed", "draws"? (5000), "chains"? (4), "burn"? (= draws), "sampler"? (R8 sampler id),
         "sampler_params"?} with PRIOR {"component": <R8 prior id>, "params": {...}}, e.g. {"component": "uniform",
         "params": {"lower": 0, "upper": 5}}; --extension-registry FILE with --allow-plugin adds user priors.
Output JSON: label, status, operation, groups_n, mu, tau, groups (per group: estimate, se, the shrunken or posterior
estimate, the shrinkage factor, intervals), heterogeneity (reml: Cochran Q, its chi2 p-value, I^2), pooling
(complete-pooling mean, no-pooling estimates), stage1 (model form), bayes (after the group-interval route),
assumption_ledger, warnings. The applicability conditions are declared in the tool contract (through
core/stats/applicability_table.json); --applicability FILE gives overrides and declarations
(skills/hep-statistics/references/applicability.md).
Usage:
  python3 partial_pooling.py reml --input periods.json
  python3 partial_pooling.py bayes --input periods_bayes.json
Exit codes: 0 ok; 1 failed or refused (an applicability condition); 2 rejected input; 3 incomplete (NumPy or SciPy
missing, the applicability declaration missing, no prior-sensitivity report).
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

ENTRY = "skills/hep-statistics/scripts/partial_pooling.py"  # key of the declarations in the applicability table
LABEL = "[General method]"
OPERATIONS = ("reml", "bayes")
DEFAULT_CL = (0.68, 0.95)
GRID = 400                  # grid points of the tau search (the multistart of the REML maximization)
TMAX_FACTOR = 10.0          # T_max = TMAX_FACTOR * max(range of the estimates, largest standard error)
KKT_REL = 1e-8              # |dl/dtau2| at 0 below KKT_REL * sum(w) / 2: weakly active (second order decides)
GAUSS_STEPS = (1.0, 2.0)    # profile points theta_hat +- k se of the stage1-gaussian check
TAU_SEED_OFFSET = 1 << 21   # theta_g draws use toy_seed(seed, TAU_SEED_OFFSET + g)
MAX_GROUPS = 100_000


class PoolingInputError(ValueError):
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


def _sibling(name: str):
    """A sibling script of skills/hep-statistics/scripts (model_comparison for the stage-1 fits)."""
    import importlib
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    return importlib.import_module(name)


def _finite_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise PoolingInputError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise PoolingInputError(f"cannot read {path}: {exc.strerror or exc}") from None
    except json.JSONDecodeError as exc:
        raise PoolingInputError(f"{path} is not valid JSON: {exc}") from None


# ----------------------------------------------------------------------------- the normal-normal model
def _arrays(y, s):
    import numpy as np
    return np.asarray(y, float), np.asarray(s, float) ** 2


def mu_hat(y, s2, t2: float) -> float:
    """Inverse-variance weighted mean with weights 1 / (s_g^2 + tau^2)."""
    import numpy as np
    w = 1.0 / (np.asarray(s2, float) + t2)
    return float(np.sum(w * y) / np.sum(w))


def reml_loglik(y, s2, t2: float) -> float:
    """Restricted log-likelihood of tau^2 (constants dropped): -1/2 [sum ln v + ln sum w + sum w (y - mu_hat)^2]."""
    import numpy as np
    v = np.asarray(s2, float) + t2
    w = 1.0 / v
    m = float(np.sum(w * y) / np.sum(w))
    return float(-0.5 * (np.sum(np.log(v)) + math.log(np.sum(w)) + np.sum(w * (y - m) ** 2)))


def reml_gradient(y, s2, t2: float) -> float:
    """d reml_loglik / d tau^2 = 1/2 [sum w^2 r^2 - sum w + sum w^2 / sum w], r = y - mu_hat(tau^2)."""
    import numpy as np
    w = 1.0 / (np.asarray(s2, float) + t2)
    m = float(np.sum(w * y) / np.sum(w))
    r = y - m
    return float(0.5 * (np.sum(w * w * r * r) - np.sum(w) + np.sum(w * w) / np.sum(w)))


def q_generalized(y, s2, t2: float) -> float:
    """Generalized Cochran statistic sum w (y - mu_hat)^2 with w = 1 / (s^2 + tau^2): chi2_{G-1} at the true tau."""
    import numpy as np
    w = 1.0 / (np.asarray(s2, float) + t2)
    m = float(np.sum(w * y) / np.sum(w))
    return float(np.sum(w * (y - m) ** 2))


def reml_tau(y, s) -> dict:
    """REML estimate of tau^2 >= 0 (module docstring): grid, refinement, the boundary KKT verdict at 0, and whether
    the maximum lies at the upper end T_max of the search range (not identified)."""
    import numpy as np
    from scipy import optimize
    y, s2 = _arrays(y, s)
    t_max = TMAX_FACTOR * max(float(np.ptp(y)), float(np.sqrt(s2.max())))
    taus = t_max * (np.arange(GRID) / (GRID - 1)) ** 2
    ll = np.array([reml_loglik(y, s2, t * t) for t in taus])
    k = int(np.argmax(ll))
    local = int(np.sum((ll[1:-1] > ll[:-2]) & (ll[1:-1] >= ll[2:])))
    out = {"t_max": t_max, "grid_points": GRID, "grid_local_maxima": local + int(ll[0] > ll[1])}
    if k == GRID - 1:
        out.update(tau2=float(taus[-1] ** 2), at_upper=True, at_zero=False, boundary=None)
        return out
    lo, hi = float(taus[max(k - 1, 0)] ** 2), float(taus[k + 1] ** 2)
    res = optimize.minimize_scalar(lambda t2: -reml_loglik(y, s2, t2), bounds=(lo, hi), method="bounded",
                                   options={"xatol": 1e-12 * hi})
    t2 = float(res.x)
    if -float(res.fun) < ll[k]:
        t2 = float(taus[k] ** 2)
    g0 = reml_gradient(y, s2, 0.0)
    w0 = 1.0 / s2
    scale = 0.5 * float(np.sum(w0))      # the unit of g0, 1 / tau^2
    tol = KKT_REL * scale
    zero = g0 <= tol and reml_loglik(y, s2, 0.0) >= reml_loglik(y, s2, t2) - 1e-12 * max(1.0, abs(ll[k]))
    out.update(at_upper=False, at_zero=bool(zero))
    if zero:
        h = 1e-4 * float(np.min(s2))
        curv = (reml_loglik(y, s2, 2 * h) - 2 * reml_loglik(y, s2, h) + reml_loglik(y, s2, 0.0)) / (h * h)
        regime = "strict" if g0 < -tol else "weakly-active"
        ok = g0 <= tol and (regime == "strict" or curv <= 0.0)
        out.update(tau2=0.0, boundary={"regime": regime, "gradient_tau2": g0, "tolerance": tol,
                                       "curvature_tau2": curv, "kkt": bool(ok)})
    else:
        out.update(tau2=t2, boundary=None)
    return out


def q_profile(y, s, cl: float) -> dict:
    """Q-profile interval of tau (Viechtbauer 2007) at level cl: the tau^2 with Q(tau^2) between the chi2_{G-1}
    quantiles (1 - cl)/2 and (1 + cl)/2; an end is 0 when Q(0) is already below its quantile ("degenerate" when
    both are)."""
    from scipy import optimize, stats
    y, s2 = _arrays(y, s)
    dof = len(y) - 1
    q_hi, q_lo = float(stats.chi2.ppf((1 + cl) / 2, dof)), float(stats.chi2.ppf((1 - cl) / 2, dof))
    q0 = q_generalized(y, s2, 0.0)

    def solve(target):
        if q0 <= target:
            return 0.0
        b = max(float(s2.max()), 1e-300)
        while q_generalized(y, s2, b) > target:
            b *= 4.0
            if b > 1e300:
                return math.inf
        return float(optimize.brentq(lambda t2: q_generalized(y, s2, t2) - target, 0.0, b, xtol=1e-14 * b,
                                     rtol=1e-12))
    lower, upper = solve(q_hi), solve(q_lo)
    return {"lower": math.sqrt(lower), "upper": math.sqrt(upper) if math.isfinite(upper) else math.inf,
            "method": "Q-profile (Viechtbauer 2007), exact in the normal-normal model with known standard errors",
            "chi2_quantiles": [q_lo, q_hi], "q_at_zero": q0, "degenerate": upper == 0.0,
            **({"note": "both ends are 0 (Q(0) below the lower chi2 quantile): the data do not exclude tau = 0 at "
                        "this level, which does not mean tau = 0; quote an upper limit of tau instead"}
               if upper == 0.0 else {})}


def hartung_knapp_interval(y, s, t2: float, cl: float) -> dict:
    """Modified Hartung-Knapp-Sidik-Jonkman interval of mu: mu_hat +- t_{G-1,(1+cl)/2} sqrt(max(1, q) / sum w)."""
    import numpy as np
    from scipy import stats
    y, s2 = _arrays(y, s)
    w = 1.0 / (s2 + t2)
    m = float(np.sum(w * y) / np.sum(w))
    g = len(y)
    q = float(np.sum(w * (y - m) ** 2) / (g - 1))
    half = float(stats.t.ppf((1 + cl) / 2, g - 1)) * math.sqrt(max(1.0, q) / float(np.sum(w)))
    return {"lower": m - half, "upper": m + half, "q": q, "dof": g - 1,
            "method": "modified Hartung-Knapp-Sidik-Jonkman t interval, variance max(1, q) / sum w (Roever, Knapp "
                      "and Friede 2015)"}


def wald_interval(y, s, t2: float, cl: float) -> dict:
    """Plug-in Wald interval mu_hat +- z sqrt(1 / sum w) (the reference that undercovers when tau_hat is uncertain)."""
    import numpy as np
    from scipy import stats
    y, s2 = _arrays(y, s)
    w = 1.0 / (s2 + t2)
    m = float(np.sum(w * y) / np.sum(w))
    half = float(stats.norm.ppf((1 + cl) / 2)) / math.sqrt(float(np.sum(w)))
    return {"lower": m - half, "upper": m + half,
            "method": "plug-in Wald (tau_hat treated as known): reference only, undercovers when tau_hat is uncertain "
                      "or 0"}


def shrinkage(y, s, t2: float) -> dict:
    """Shrunken group estimates at tau^2 = t2 (math.inf: no pooling): B_g = s^2 / (s^2 + tau^2), estimate
    mu_hat + (1 - B_g)(y_g - mu_hat), plug-in variance (1 - B_g) s_g^2 + B_g^2 / sum w (mu_hat's variance included,
    tau^2 treated as known)."""
    import numpy as np
    y, s2 = _arrays(y, s)
    if math.isinf(t2):
        return {"mu": None, "estimate": y.tolist(), "shrinkage": [0.0] * len(y), "sd_plugin": np.sqrt(s2).tolist()}
    w = 1.0 / (s2 + t2)
    m = float(np.sum(w * y) / np.sum(w))
    b = s2 / (s2 + t2)
    est = m + (1.0 - b) * (y - m)
    var = (1.0 - b) * s2 + b * b / float(np.sum(w))
    return {"mu": m, "estimate": est.tolist(), "shrinkage": b.tolist(), "sd_plugin": np.sqrt(var).tolist()}


def conditional_draws(y, s, mu, tau, rngs):
    """theta_g | mu, tau, y_g ~ N(mu + (1 - B)(y_g - mu), (1 - B) s_g^2), B = s_g^2 / (s_g^2 + tau^2), exact for every
    draw (tau = 0 gives theta_g = mu). mu, tau: arrays of one shape; rngs: one numpy Generator per group. Returns an
    array of shape mu.shape + (G,)."""
    import numpy as np
    y, s2 = _arrays(y, s)
    mu, tau = np.asarray(mu, float), np.asarray(tau, float)
    out = np.empty(mu.shape + (len(y),))
    t2 = tau * tau
    for g in range(len(y)):
        b = s2[g] / (s2[g] + t2)
        z = rngs[g].standard_normal(mu.shape)
        out[..., g] = mu + (1.0 - b) * (y[g] - mu) + np.sqrt((1.0 - b) * s2[g]) * z
    return out


def heterogeneity(y, s) -> dict:
    """Cochran's Q at tau = 0, its chi2_{G-1} p-value and I^2 = max(0, (Q - (G - 1)) / Q)."""
    from scipy import stats
    y, s2 = _arrays(y, s)
    q = q_generalized(y, s2, 0.0)
    dof = len(y) - 1
    return {"Q": q, "dof": dof, "p_value": float(stats.chi2.sf(q, dof)),
            "I2": max(0.0, (q - dof) / q) if q > 0 else 0.0}


# ----------------------------------------------------------------------------- runs
class Run:
    """One CLI run: the options, one applicability context per operation (and part), the R8 selections."""

    def __init__(self, args, options: dict, base_dir: Path):
        self.args, self.options, self.base_dir = args, options, base_dir
        self.contexts: list = []
        self.selections: list = []
        self.used: set[str] = set()
        self.sources: set[str] = set()

    def context(self, op: str, part: str | None = None):
        ap = _plugin_import("applicability")
        decl = ap.load(ENTRY, op)
        if part:
            decl = dict(decl, method=f"{decl['method']}_{part}")
        own = {c["id"] for c in decl.get("conditions", [])}
        self.used |= own
        opts = dict(self.options, overrides=[o for o in self.options["overrides"] if o["condition"] in own])
        ctx = ap.Context(decl, opts, error=PoolingInputError)
        self.contexts.append(ctx)
        return ctx

    def check_overrides(self) -> None:
        for sel in self.selections:
            self.used |= set(sel.ctx.conditions)
        unknown = sorted({o["condition"] for o in self.options["overrides"]} - self.used)
        if unknown:
            raise PoolingInputError(f"override of {unknown}: no such applicability condition of the operations run")


def _levels(doc: dict) -> tuple:
    cl = doc.get("cl", list(DEFAULT_CL))
    if not isinstance(cl, list) or not cl or not all(_finite_number(c) and 0 < c < 1 for c in cl) \
            or len(set(cl)) != len(cl):
        raise PoolingInputError("cl is a non-empty list of distinct levels in (0, 1)")
    return tuple(float(c) for c in cl)


def _key(c: float) -> str:
    return f"{c:g}"


class Groups:
    """The group estimates y_g with standard errors s_g, and the stage-1 records of the model form."""

    def __init__(self, names, y, s, stage1=None, form="summary"):
        self.names, self.y, self.s, self.stage1, self.form = names, y, s, stage1, form


def read_groups(run: Run, ctx, doc: dict) -> Groups:
    """The groups of the input (summary or model form, module docstring); the model form runs the stage-1 fits and
    their conditions in ctx."""
    groups = doc.get("groups")
    if not isinstance(groups, list) or len(groups) < 2:
        raise PoolingInputError("groups is a list of at least two groups")
    if len(groups) > MAX_GROUPS:
        raise PoolingInputError(f"at most {MAX_GROUPS} groups")
    if not all(isinstance(g, dict) for g in groups):
        raise PoolingInputError("every group is an object")
    names = [g.get("name") for g in groups]
    if not all(isinstance(n, str) and n for n in names) or len(set(names)) != len(names):
        raise PoolingInputError("every group has a distinct, non-empty name")
    model_form = ["model" in g for g in groups]
    if any(model_form) and not all(model_form):
        raise PoolingInputError("all groups use one form: {name, estimate, se} or {name, model, data?, start?}")
    if not any(model_form):
        if "parameter" in doc:
            raise PoolingInputError("parameter belongs to the model form (groups with a model)")
        for g in groups:
            unknown = sorted(set(g) - {"name", "estimate", "se"})
            if unknown:
                raise PoolingInputError(f"group {g['name']}: unknown key(s) {unknown}")
            if not _finite_number(g.get("estimate")) or not _finite_number(g.get("se")) or g["se"] <= 0:
                raise PoolingInputError(f"group {g['name']}: estimate is a finite number and se a positive one")
        return Groups(names, [float(g["estimate"]) for g in groups], [float(g["se"]) for g in groups])
    par = doc.get("parameter")
    if not isinstance(par, str) or not par:
        raise PoolingInputError("the model form needs parameter, the name of the pooled parameter")
    return _stage1(run, ctx, groups, names, par)


def _stage1(run: Run, ctx, groups, names, par) -> Groups:
    """Fit every group model; the estimate of par and its standard error from the observed information."""
    import numpy as np
    mc = _sibling("model_comparison")
    allow = bool(getattr(run.args, "allow_plugin", False))
    y, s, records, failed, bound, worst = [], [], [], [], [], 0.0
    for g in groups:
        where = f"group {g['name']}"
        try:
            model = mc.load_model({k: g[k] for k in ("model", "data", "start") if k in g}, where, allow, run.base_dir)
        except mc.ComparisonError as exc:
            raise PoolingInputError(str(exc)) from None
        free = [p.name for p in model.parameters if p.role != "fixed"]
        if par not in free:
            raise PoolingInputError(f"{where}: {par} is not a free parameter of the model")
        fit = mc.fit(model, {})
        rec = {"name": g["name"], "fit": fit.record(model)}
        est = fit.theta[model.index(par)]
        se = math.nan
        if fit.ok:
            try:
                info, units = mc.scaled_information(model, fit.theta, free)
                cov = np.linalg.inv(info) * np.outer(units, units)
                se = float(math.sqrt(cov[free.index(par), free.index(par)])) \
                    if cov[free.index(par), free.index(par)] > 0 else math.nan
            except np.linalg.LinAlgError:
                se = math.nan
        if not (fit.ok and math.isfinite(se) and se > 0):
            failed.append(g["name"])
        if par in fit.active:
            bound.append(g["name"])
        rec.update(estimate=est, se=se if math.isfinite(se) else None)
        if fit.ok and math.isfinite(se) and se > 0 and par not in fit.active:
            dev = _parabola_deviation(mc, model, par, est, se, fit.nll)
            rec["profile_check"] = dev
            if dev["max_relative_deviation"] is not None:
                worst = max(worst, dev["max_relative_deviation"])
        records.append(rec)
        y.append(float(est))
        s.append(se)
    ctx.check("stage1-converged", not failed, evidence={"groups_failed": failed})
    if failed:
        raise _Stop(Groups(names, y, s, records, "model"))
    ctx.check("stage1-interior", not bound, evidence={"groups_on_bound": bound})
    if bound:
        raise _Stop(Groups(names, y, s, records, "model"))
    ctx.check("stage1-gaussian", worst)   # the largest |2 dNLL / k^2 - 1| over the groups, k = 1, 2
    return Groups(names, y, s, records, "model")


def _parabola_deviation(mc, model, par, est, se, nll0) -> dict:
    """Profile NLL of the pooled parameter at est +- k se (k in GAUSS_STEPS) against the parabola k^2 / 2."""
    p = model.parameters[model.index(par)]
    rows, worst = [], None
    for k in GAUSS_STEPS:
        for sign in (-1.0, 1.0):
            v = est + sign * k * se
            if not p.inside(v):
                rows.append({"k": sign * k, "skipped": "outside the parameter's bounds"})
                continue
            prof = mc.fit(model, {par: v})
            if not prof.ok:
                rows.append({"k": sign * k, "skipped": "the profile fit did not converge"})
                continue
            dnll = prof.nll - nll0
            dev = abs(2.0 * dnll / (k * k) - 1.0)
            rows.append({"k": sign * k, "delta_nll": dnll, "relative_deviation": dev})
            worst = dev if worst is None else max(worst, dev)
    return {"points": rows, "max_relative_deviation": worst}


class _Stop(Exception):
    """A stage-1 condition fired fail or refuse: the operation reports the stage-1 records and stops."""

    def __init__(self, groups: Groups):
        super().__init__("stage 1 stopped")
        self.groups = groups


def _group_rows(groups: Groups) -> list:
    return [{"name": n, "estimate": y, "se": s} for n, y, s in zip(groups.names, groups.y, groups.s)]


def op_reml(run: Run, doc: dict) -> dict:
    import numpy as np
    allowed = {"groups", "parameter", "cl", "fixed_tau", "group_intervals", "bayes"}
    unknown = sorted(set(doc) - allowed)
    if unknown:
        raise PoolingInputError(f"unknown key(s) {unknown} for reml (module --help)")
    levels = _levels(doc)
    fixed = doc.get("fixed_tau")
    if fixed is not None and not (_finite_number(fixed) and fixed >= 0) and fixed != "inf":
        raise PoolingInputError("fixed_tau is a number >= 0 or \"inf\"")
    want = doc.get("group_intervals", False)
    if not isinstance(want, bool):
        raise PoolingInputError("group_intervals is true or false")
    if want and not isinstance(doc.get("bayes"), dict):
        raise PoolingInputError("group_intervals routes to bayes: give its settings in \"bayes\" (priors, seed, ...)")
    if "bayes" in doc and not want:
        raise PoolingInputError("bayes settings are used only with group_intervals: true")
    ctx = run.context("reml")
    out = {"operation": "reml", "paradigm": "frequentist",
           "method": "normal-normal hierarchical model: REML tau, mHK interval of mu, Q-profile interval of tau, "
                     "empirical-Bayes shrinkage of the groups"}
    try:
        groups = read_groups(run, ctx, doc)
    except _Stop as stop:
        out["stage1"] = stop.groups.stage1
        return out
    if groups.stage1 is not None:
        out["stage1"] = groups.stage1
    g = len(groups.y)
    out["groups_n"] = g
    ctx.check("groups-min", g)
    ctx.check("groups-independent")
    y, s = groups.y, groups.s
    het = heterogeneity(y, s)
    out["heterogeneity"] = het
    out["pooling"] = {"complete_pooling_mean": mu_hat(*_arrays(y, s), 0.0), "no_pooling_estimates": list(y)}
    if fixed is not None:
        t2 = math.inf if fixed == "inf" else float(fixed) ** 2
        out["tau"] = {"fixed": fixed, "estimator": "declared (no estimation): the result is conditional on it"}
        sh = shrinkage(y, s, t2)
        out["mu"] = {"estimate": sh["mu"], "note": "conditional on the declared tau; no interval"}
        out["groups"] = [dict(r, shrunk=e, shrinkage=b, sd_plugin=d) for r, e, b, d in
                         zip(_group_rows(groups), sh["estimate"], sh["shrinkage"], sh["sd_plugin"])]
        return out
    est = reml_tau(y, s)
    ctx.check("tau-identified", not est["at_upper"], evidence={"t_max": est["t_max"], "at_upper": est["at_upper"]})
    tau_rec = {"estimate": math.sqrt(est["tau2"]), "tau2": est["tau2"], "estimator": "REML",
               "search": {"t_max": est["t_max"], "grid_points": est["grid_points"],
                          "grid_local_maxima": est["grid_local_maxima"]}}
    out["tau"] = tau_rec
    if est["at_upper"]:
        return out
    if est["at_zero"]:
        b = est["boundary"]
        tau_rec["boundary"] = b
        ctx.check("tau-boundary-kkt", b["kkt"], evidence=b)
        if not b["kkt"]:
            return out
        fd = _plugin_import("fit_diagnostics")
        ctx.guard_item(fd.boundary_ledger_item(["tau"], {b["regime"]: 1}, note=(
            "tau_hat = 0 is a boundary maximum of the REML likelihood where the Karush-Kuhn-Tucker conditions hold: "
            "no curvature error of tau applies; the tau interval is the Q-profile interval and the mu interval the "
            "mHK interval, neither from the curvature")))
    t2 = est["tau2"]
    tau_rec["intervals"] = {_key(c): q_profile(y, s, c) for c in levels}
    m = mu_hat(*_arrays(y, s), t2)
    w = 1.0 / (np.asarray(s, float) ** 2 + t2)
    out["mu"] = {"estimate": m, "se_plugin": float(1.0 / math.sqrt(float(np.sum(w)))),
                 "intervals": {_key(c): hartung_knapp_interval(y, s, t2, c) for c in levels},
                 "plugin_intervals": {_key(c): wald_interval(y, s, t2, c) for c in levels}}
    sh = shrinkage(y, s, t2)
    out["groups"] = [dict(r, shrunk=e, shrinkage=b, sd_plugin=d, note="conditional on tau_hat (plug-in): no interval")
                     for r, e, b, d in zip(_group_rows(groups), sh["estimate"], sh["shrinkage"], sh["sd_plugin"])]
    if want:
        ctx.check("group-intervals-plugin", False, evidence={"requested": True})
        sub = dict(doc["bayes"], groups=doc["groups"], cl=list(levels))
        if "parameter" in doc:
            sub["parameter"] = doc["parameter"]
        out["bayes"] = op_bayes(run, sub, part="route", groups=groups)
        out["method_switched_to"] = {"group_intervals": "bayes"}
    return out


# ----------------------------------------------------------------------------- bayes
def _retag(sel, tag: str, run: Run) -> None:
    """Give an R8 Selection's ledger items the source applicability:<point>_<id>_<tag>, so that two priors of the same
    component (mu and tau) do not repeat (source, name) in the ledger (as bayes_diagnostics.py does)."""
    old = sel.ctx.source
    base = sel.ctx.decl["method"]
    method, k = f"{base}_{tag}"[:63], 0
    while method in run.sources:
        k += 1
        method = f"{base[:50]}_{hashlib.sha256(f'{tag}#{k}'.encode()).hexdigest()[:12]}"
    run.sources.add(method)
    sel.ctx.decl = dict(sel.ctx.decl, method=method)
    for item in sel.ctx.items:
        if item["source"] == old:
            item["source"] = sel.ctx.source


def _select(run: Run, xp, reg, point, cid, params):
    comp = reg.get(point, cid)
    t = xp.POINT_TABLE[point]
    conds = list(t["conditions"]) + list(t.get("user_conditions" if comp.user_supplied else "builtin_conditions", []))
    conds += list(comp.applicability.get("conditions", []))
    own = {c["id"] for c in conds}
    opts = dict(run.options, overrides=[o for o in run.options["overrides"] if o["condition"] in own])
    return xp.select(reg, point, cid, params=params, options=opts, error=PoolingInputError)


def _prior(run: Run, xp, reg, spec, where):
    if not isinstance(spec, dict) or not isinstance(spec.get("component"), str) or not isinstance(
            spec.get("params", {}), dict) or set(spec) - {"component", "params"}:
        raise PoolingInputError(f"{where}: a prior is {{'component': <id>, 'params': {{...}}}}")
    try:
        sel = _select(run, xp, reg, "prior", spec["component"], spec.get("params", {}))
    except xp.ExtensionError as exc:
        raise PoolingInputError(f"{where}: {exc}") from None
    lp = sel.prior()
    return sel, lp, tuple(float(v) for v in sel.notes["support"])


def _int(doc, key, default, lo=1):
    v = doc.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int) or v < lo:
        raise PoolingInputError(f"{key} must be an integer >= {lo}")
    return v


def _quantiles(levels) -> tuple:
    qs = {0.5}
    for c in levels:
        qs |= {round((1 - c) / 2, 12), round((1 + c) / 2, 12)}
    return tuple(sorted(qs))


def _credible(summary: dict, levels) -> dict:
    """Equal-tailed credible intervals from the diagnosed quantiles (with the MCSE of each end)."""
    qs = summary.get("quantiles") or {}

    def at(p):
        for k, v in qs.items():
            if abs(float(k) - p) < 1e-9:
                return v
        return None
    out = {}
    for c in levels:
        lo, hi = at(round((1 - c) / 2, 12)), at(round((1 + c) / 2, 12))
        out[_key(c)] = {"lower": lo and lo.get("value"), "upper": hi and hi.get("value"),
                        "mcse": [lo and lo.get("mcse"), hi and hi.get("mcse")], "kind": "equal-tailed credible"}
    return out


def _fulfil(sels_by_name: dict, report) -> None:
    for n, sel in sels_by_name.items():
        rows = [r for r in (report or {}).get("alternatives", []) if r["parameter"] == n]
        if not rows:
            continue
        bad = [r for r in rows if not r["representable"]]
        shifts = [abs(q["shift"]) for r in rows for q in r["quantiles"].values()]
        sel.fulfil("prior-sensitivity", {
            "method": "importance reweighting to alternative priors", "outcome": "undecided" if bad else "holds",
            "verdict": (f"{len(bad)} alternative(s) not representable by reweighting: rerun with them" if bad else
                        f"{len(rows)} alternative(s); largest quantile shift {max(shifts) if shifts else 0:.4g}")})


def op_bayes(run: Run, doc: dict, part: str | None = None, groups: Groups | None = None) -> dict:
    import numpy as np
    xp = _plugin_import("extension_points")
    mcmc = _plugin_import("mcmc")
    te = _plugin_import("toy_ensemble")
    allowed = {"groups", "parameter", "cl", "priors", "sensitivity", "seed", "draws", "chains", "burn", "sampler",
               "sampler_params"}
    unknown = sorted(set(doc) - allowed)
    if unknown:
        raise PoolingInputError(f"unknown key(s) {unknown} for bayes (module --help)")
    levels = _levels(doc)
    priors = doc.get("priors")
    if not isinstance(priors, dict) or set(priors) != {"mu", "tau"}:
        raise PoolingInputError("priors names exactly mu and tau (a missing prior is not a flat prior)")
    seed = doc.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise PoolingInputError("seed is a non-negative integer (required)")
    draws, chains = _int(doc, "draws", 5000), _int(doc, "chains", 4)
    burn = doc.get("burn")
    if burn is not None and (isinstance(burn, bool) or not isinstance(burn, int) or burn < 0):
        raise PoolingInputError("burn is an integer >= 0")
    reg = xp.registry()
    if getattr(run.args, "extension_registry", None):
        try:
            xp.load_user_file(reg, run.args.extension_registry, allow_plugin=bool(run.args.allow_plugin))
        except xp.ExtensionError as exc:
            raise PoolingInputError(f"extension registry: {exc}") from None
    ctx = run.context("bayes", part)
    out = {"operation": "bayes", "paradigm": "bayesian",
           "method": "normal-normal hierarchical model, p(mu, tau | y) with the group parameters integrated out, "
                     "theta_g drawn exactly given (mu, tau)"}
    if groups is None:
        try:
            groups = read_groups(run, ctx, doc)
        except _Stop as stop:
            out["stage1"] = stop.groups.stage1
            return out
        if groups.stage1 is not None:
            out["stage1"] = groups.stage1
    y, s2 = _arrays(groups.y, groups.s)
    out["groups_n"] = len(y)
    sels, lps = {}, {}
    for name in ("mu", "tau"):
        sel, lp, support = _prior(run, xp, reg, priors[name], f"priors.{name}")
        _retag(sel, f"{part + '-' if part else ''}{name}", run)
        run.selections.append(sel)
        sels[name] = sel
        lps[name] = (lp, support)
    if lps["tau"][1][0] < 0:
        raise PoolingInputError("priors.tau: the support of the tau prior must lie in [0, inf)")
    alts = doc.get("sensitivity", {})
    if not isinstance(alts, dict) or set(alts) - {"mu", "tau"}:
        raise PoolingInputError("sensitivity maps mu and/or tau to lists of alternative priors")
    alternatives, alt_records = {}, []
    for n, lst in alts.items():
        if not isinstance(lst, list) or not lst:
            raise PoolingInputError(f"sensitivity.{n} is a non-empty list of priors")
        rows = []
        for k, spec in enumerate(lst):
            sel, lp, support = _prior(run, xp, reg, spec, f"sensitivity.{n}[{k}]")
            label = f"{spec['component']}{json.dumps(spec.get('params', {}), sort_keys=True)}"
            rows.append((label, lp, support))
            alt_records.append(dict(sel.record(), parameter=n, alternative=label))
        alternatives[n] = rows
    sid, sparams = doc.get("sampler", "core-metropolis"), doc.get("sampler_params", {})
    if not isinstance(sid, str) or not isinstance(sparams, dict):
        raise PoolingInputError("sampler is a component id and sampler_params an object")
    # start and step sizes: mu at the complete-pooling mean, tau at the REML estimate, both moved inside the priors
    t_start = math.sqrt(reml_tau(groups.y, groups.s)["tau2"]) if len(y) > 2 else float(np.sqrt(s2.min()))
    x0, scales = [], []
    for name, v, sc in (("mu", mu_hat(y, s2, t_start ** 2), math.sqrt(1.0 / float(np.sum(1.0 / (s2 + t_start ** 2))))),
                        ("tau", t_start, max(t_start, float(np.sqrt(np.median(s2)))) / 2.0)):
        lo, hi = lps[name][1]
        width = hi - lo
        if math.isfinite(width):
            v = min(max(v, lo + 1e-3 * width), hi - 1e-3 * width)
            sc = min(sc, width / 4.0)
        elif v <= lo:
            v = lo + sc
        x0.append(v)
        scales.append(sc)
    if sid == "core-metropolis":
        sparams = dict(sparams, scales=scales, burn=burn)
    try:
        smp = _select(run, xp, reg, "sampler-optimizer", sid, sparams)
    except xp.ExtensionError as exc:
        raise PoolingInputError(f"sampler: {exc}") from None
    if smp.component.declares.get("kind") != "sampler":
        raise PoolingInputError(f"sampler {sid!r} is an optimizer, not a sampler")
    _retag(smp, part or "pooling", run)
    run.selections.append(smp)

    def log_likelihood(theta):
        m, t = float(theta[0]), float(theta[1])
        v = s2 + t * t
        return float(-0.5 * np.sum(np.log(2 * math.pi * v) + (y - m) ** 2 / v))
    quantiles = _quantiles(levels)
    try:
        res = mcmc.posterior(log_likelihood, lps, ["mu", "tau"], x0, ctx, draws=draws, chains=chains, seed=seed,
                             quantiles=quantiles, sample=smp.sample, scales=scales, burn=burn,
                             alternatives=alternatives or None)
    except mcmc.BayesError as exc:
        raise PoolingInputError(str(exc)) from None
    except mcmc.SamplerError as exc:
        out["error"] = str(exc)
        ctx._raise_status("failed")
        return out
    _fulfil(sels, res.get("prior_sensitivity"))
    arr = res["draws"]
    rngs = [np.random.default_rng(te.toy_seed(seed, TAU_SEED_OFFSET + g)) for g in range(len(y))]
    theta = conditional_draws(y, np.sqrt(s2), arr[:, :, 0], arr[:, :, 1], rngs)
    gsum = mcmc.summarize(theta, groups.names, quantiles)
    for j, name in enumerate(("mu", "tau")):
        summ = res["summary"][name]
        out[name] = dict(summ, mean=float(arr[:, :, j].mean()), sd=float(arr[:, :, j].std(ddof=1)),
                         intervals=_credible(summ, levels))
    bmean = [float(np.mean(s2[g] / (s2[g] + arr[:, :, 1] ** 2))) for g in range(len(y))]
    out["groups"] = [dict(r, posterior_mean=float(theta[:, :, j].mean()), posterior_sd=float(theta[:, :, j].std(ddof=1)),
                          shrinkage_mean=bmean[j], rhat=gsum[n].get("rhat"), ess_bulk=gsum[n].get("ess_bulk"),
                          intervals=_credible(gsum[n], levels))
                     for j, (r, n) in enumerate(zip(_group_rows(groups), groups.names))]
    out["convergence"] = res["convergence"]
    out["sampler"] = dict(res["sampler"], name=smp.component.component_id)
    out["priors"] = {n: {"component": sels[n].component.component_id, "params": sels[n].params,
                         "support": list(lps[n][1])} for n in ("mu", "tau")}
    if "prior_sensitivity" in res:
        out["prior_sensitivity"] = res["prior_sensitivity"]
    if alt_records:
        out["sensitivity_priors"] = alt_records
    out["pooling"] = {"complete_pooling_mean": mu_hat(y, s2, 0.0), "no_pooling_estimates": list(groups.y)}
    return out


RUNNERS = {"reml": op_reml, "bayes": op_bayes}


def finish(run: Run, result: dict) -> dict:
    """The ledgers of every operation run (the routing one first) and of the R8 selections, warnings, worst status."""
    xp = _plugin_import("extension_points")
    ledger, warnings, status, reasons = [], [], "ok", []
    for ctx in run.contexts:
        part = ctx.finish({"status": "ok"})
        ledger += [i for i in part["assumption_ledger"] if i not in ledger]
        warnings += [w for w in part.get("warnings", []) if w not in warnings]
        status = ctx.status(status)
        reasons += [r for r in part.get("incomplete_reasons", []) if r not in reasons]
    result["status"] = status
    result["assumption_ledger"] = ledger
    if warnings:
        result["warnings"] = warnings
    if reasons:
        result["incomplete_reasons"] = reasons
    if run.selections:
        result = xp.finish(result, run.selections)
    return result


def execute(args, doc: dict, options: dict, base_dir: Path) -> dict:
    """Run one operation on a parsed input document. Raises PoolingInputError for a rejected input."""
    if not isinstance(doc, dict):
        raise PoolingInputError("the input is a JSON object")
    run = Run(args, options, base_dir)
    xp = _plugin_import("extension_points")
    try:
        result = RUNNERS[args.command](run, doc)
    except xp.ComponentRefused as exc:
        if exc.selection not in run.selections:
            run.selections.append(exc.selection)
        result = {"operation": args.command, "error": str(exc)}
        out = finish(run, result)
        out["status"] = "refused"
        return out
    run.check_overrides()
    return finish(run, result)


def _json_safe(x):
    """NaN and infinities as null (strict JSON parsers refuse NaN)."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_safe(v) for v in x]
    try:
        import numpy as np
        if isinstance(x, np.generic):
            return _json_safe(x.item())
        if isinstance(x, np.ndarray):
            return _json_safe(x.tolist())
    except ImportError:
        pass
    return x


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"reml": "REML / empirical Bayes: tau, the mHK interval of mu, the Q-profile interval of tau, shrinkage",
             "bayes": "full Bayesian: posterior of mu, tau and every group parameter (R8 priors and sampler)"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        g.add_argument("--allow-plugin", action="store_true", help="run plugin NLLs or user R8 components (your code)")
        g.add_argument("--extension-registry", help="extension-registry/1 file of user priors and samplers (R8)")
        _plugin_import("applicability").add_argument(g)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        print(json.dumps({"label": LABEL, "status": "incomplete",
                          "error": "NumPy and SciPy are required: pip install numpy scipy"}))
        return 3
    ap = _plugin_import("applicability")
    try:
        options = ap.read_options(args.applicability, PoolingInputError)
        doc = read_json(args.input)
        out = execute(args, doc, options, Path(args.input).resolve().parent)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except (PoolingInputError, ap.ApplicabilityError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "operation": args.command, "error": str(exc)}))
        return 2
    print(json.dumps(_json_safe({"label": LABEL, **out}), indent=1, default=float, allow_nan=False))
    from core.status import exit_code
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
