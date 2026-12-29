#!/usr/bin/env python3
"""Post-fit nuisance-parameter diagnostics for a pyhf workspace: pulls and constraints, pre- and post-fit impacts
on the parameter of interest, a ranking, a grouped uncertainty breakdown and the large nuisance correlations.

Purpose: the executable form of the "post-fit nuisance diagnostics" section of
<plugin root>/skills/hep-statistics/references/nuisance-modeling.md. It is a diagnostic around pyhf, not a
fitting framework: the likelihood, the fits and the interpolation codes are pyhf's (Model defaults unless the
workspace says otherwise). Needs pyhf (tested with 0.7.6, numpy backend, scipy optimizer).

Conventions (each echoed in the output):
  pull         (theta_hat - theta_0) / sigma_prefit, with theta_0 the auxiliary datum (nominal) and sigma_prefit the
               constraint width: 1 for normsys/histosys, the staterror width, and 1/sqrt(tau) for Poisson-constrained
               (shapesys) factors, which is a Gaussian approximation and flagged as such.
  constraint   sigma_postfit / sigma_prefit, sigma_postfit from the inverse numerical Hessian of -ln L at the best fit.
  impact       the POI shift when one nuisance component is fixed at theta_hat +- sigma_prefit (pre-fit impact) or
               theta_hat +- sigma_postfit (post-fit impact) and every other free parameter is refitted. Signs kept.
  ranking      by max(|post-fit up|, |post-fit down|).
  breakdown    for each declared group, sigma_group = sqrt(sigma_total^2 - sigma_frozen^2), with the group fixed at its
               best-fit values and the POI uncertainty recomputed from the Hessian of the refitted model; a sequential
               decomposition in the given and in the reversed order; and the closure of the quadrature sum against
               the total. Decompositions depend on method and order: report them as such.
  correlations nuisance pairs with |rho| above --corr-threshold (default 0.5 [Proposal]); |rho| > 0.95 is a warning
               (near-degenerate directions).
Unconstrained parameters (normfactor, shapefactor, lumi with no aux) have no pre-fit width: no pull and no pre-fit
impact, but a post-fit impact. A refit that fails is listed with status "failed", never dropped.
A nominal fit that pyhf's minimizer ends short of the minimum is continued with Newton steps, with a warning; it is
refused when they do not reach the minimum either. The fit has one start: another, deeper minimum is not searched for.

Usage: python3 pyhf_nuisance_diagnostics.py WORKSPACE.json [--measurement NAME] [--groups GROUPS.json]
                                          [--corr-threshold 0.5] [--json OUT.json]
  GROUPS.json: {"group name": ["parameter name", ...], ...} (names as in the pyhf parameter order; a multi-bin
  modifier name stands for all its components).
Output: JSON (stdout, or --json) and a text table (stdout with --json). No random numbers are used; the output
records "seed": null and the pyhf version.
Exit codes: 0 ok; 1 the nominal fit failed or a requested refit failed; 2 rejected input; 3 pyhf not installed
(status missing-dependency).
"""
from __future__ import annotations

import argparse
import json
import math
import sys

try:
    import numpy as np
    import pyhf
    from scipy import optimize
except ImportError:  # pragma: no cover - exercised by the test that hides pyhf
    np = pyhf = optimize = None

TOLERANCE = 1e-10
EDM_MAX = 1e-3      # largest accepted expected decrease of -ln L below the fitted point (0.045 standard errors)
EDM_AT_MINIMUM = 1e-12  # the errors are taken here: with large counts and a strong correlation the curvature changes by
                        # tens of per cent within the 0.045 standard errors above


def _components(model):
    """One row per scalar parameter: name, owner set, index, kind, theta_0, sigma_prefit, gaussian flag."""
    rows = []
    for name in model.config.par_order:
        ps = model.config.param_set(name)
        sl = model.config.par_slice(name)
        n = ps.n_parameters
        for k, idx in enumerate(range(sl.start, sl.stop)):
            label = name if n == 1 else f"{name}[{k}]"
            row = {"name": label, "set": name, "index": idx, "constrained": bool(ps.constrained),
                   "theta_0": None, "sigma_prefit": None, "gaussian": None}
            if ps.constrained:
                aux = list(ps.auxdata)
                if getattr(ps, "pdf_type", None) == "poisson":
                    tau = float(ps.factors[k])
                    row.update(theta_0=aux[k] / tau, sigma_prefit=1 / math.sqrt(tau), gaussian=False)
                else:
                    sig = ps.sigmas[k] if getattr(ps, "sigmas", None) is not None else 1.0
                    row.update(theta_0=float(aux[k]), sigma_prefit=float(sig), gaussian=True)
            rows.append(row)
    return rows


def _fit(data, model, fixed=None, init=None):
    fixed_params = list(model.config.suggested_fixed())
    init_pars = list(model.config.suggested_init() if init is None else init)
    for idx, value in (fixed or {}).items():
        fixed_params[idx] = True
        init_pars[idx] = value
    pars, twice_nll = pyhf.infer.mle.fit(data, model, init_pars=init_pars, fixed_params=fixed_params,
                                         return_fitted_val=True)
    return np.asarray(pars, float), float(twice_nll) / 2.0


def _nll_from(observed, model, reference):
    """-ln L(q) + ln L(reference) as a function of q, summed over the differences of each bin and each constraint. In the
    sum over the bins itself, n ln n, the rounding at 1e6 events is as large as the changes that give the errors."""
    n_main = model.config.nmaindata
    counts, auxiliary = np.asarray(observed[:n_main], float), list(observed[n_main:])
    reference = np.asarray(reference, float)
    expected = np.asarray(model.expected_actualdata(reference), float)
    constraints, k = [], 0      # (parameter indices, auxiliary data, Gaussian widths or None, Poisson factors or None)
    for name in model.config.auxdata_order:
        ps, sl = model.config.param_set(name), model.config.par_slice(name)
        aux, k = np.asarray(auxiliary[k:k + ps.n_parameters], float), k + ps.n_parameters
        if getattr(ps, "pdf_type", None) == "poisson":
            constraints.append((sl, aux, None, np.asarray(ps.factors, float)))
        else:
            constraints.append((sl, aux, np.asarray(getattr(ps, "sigmas", None) or [1.0] * ps.n_parameters, float), None))

    def poisson(n, mean, before):
        if np.any(~np.isfinite(mean)) or np.any((n > 0) & ((mean <= 0) | (before <= 0))):
            return math.inf
        ratio = np.divide(mean - before, before, out=np.zeros_like(mean), where=n > 0)
        return float(np.sum(mean - before - n * np.log1p(ratio)))

    def nll(q):
        q = np.asarray(q, float)
        total = poisson(counts, np.asarray(model.expected_actualdata(q), float), expected)
        for sl, aux, sigma, factor in constraints:
            if sigma is None:
                total += poisson(aux, q[sl] * factor, reference[sl] * factor)
            else:
                total += float(np.sum((q[sl] - reference[sl]) * (q[sl] + reference[sl] - 2 * aux) / (2 * sigma ** 2)))
        return total
    return nll


def _steps(nll, p, free):
    """Finite-difference step of each free parameter: 1e-4 max(1, |p|), kept when it lies between 1e-3 and 1e-2 of the
    parameter's own error s = 1 / sqrt(d2(-ln L)/dp2) (the second difference is h^2 / s^2), otherwise 3e-3 s. A signal
    strength of a large nominal yield has s far below 1e-4, so a fixed step spans many errors; for a small yield, or a
    large -ln L, the second difference of a fixed step is lost in rounding. A parameter without a
    positive curvature keeps the first step; the Hessian is refused later if it is not positive definite."""
    steps = []
    for i in free:
        first = h = max(1e-4, 1e-4 * abs(p[i]))
        for _ in range(60):
            q = np.array([p, p, p], float)
            q[1, i] += h
            q[2, i] -= h
            mid, up, down = (nll(v) for v in q)
            d = up + down - 2 * mid
            if not math.isfinite(d):        # a step out of the likelihood's domain
                h /= 10
            elif d <= 1e-12 * (1.0 + abs(mid)):   # the rounding of -ln L: the step is too small, or there is no curvature
                h *= 10
                if h > 1e12 * first:
                    break
            elif 1e-6 <= d <= 1e-4:         # 1e-3 <= h / s <= 1e-2
                first = h
                break
            else:
                h *= 3e-3 / math.sqrt(d)
        steps.append(first)
    return steps


def _hessian(data, model, p, free):
    """Central-difference Hessian of -ln L in the free parameters, the steps scaled to their errors (_steps)."""
    nll = _nll_from(data, model, p)
    lo_b = [b[0] for b in model.config.suggested_bounds()]
    hi_b = [b[1] for b in model.config.suggested_bounds()]
    h = _steps(nll, p, free)
    n = len(free)
    H = np.zeros((n, n))
    for a in range(n):
        for b in range(a, n):
            i, j = free[a], free[b]
            val = 0.0
            for si, sj, w in ((1, 1, 1), (1, -1, -1), (-1, 1, -1), (-1, -1, 1)):
                q = np.array(p, float)
                q[i] += si * h[a]
                q[j] += sj * h[b]
                val += w * nll(q)
            H[a, b] = H[b, a] = val / (4 * h[a] * h[b])
    at_bound = [model.config.par_names[i] if hasattr(model.config, "par_names") else i
                for i in free if p[i] - h[free.index(i)] < lo_b[i] or p[i] + h[free.index(i)] > hi_b[i]]
    return H, at_bound


def _step_to_minimum(observed, model, p, free, cov):
    """(decrease, shift): expected decrease of -ln L down to its minimum within the bounds, and the shift of the free
    parameters that reaches it. The decrease is the largest -(g^T d + d^T H d / 2) over the shifts
    d that keep every parameter inside its bounds, H = cov^-1. A parameter on a bound, or within rounding of it (the
    minimizer often returns 1e-15 for 0), whose slope points outward has nowhere to go and does not count.
    Unlike the minimizer's own test it does not depend on the scale of the parameters."""
    nll = _nll_from(observed, model, p)
    bounds, g = model.config.suggested_bounds(), []
    for i, h in zip(free, _steps(nll, p, free)):
        up, down = np.array(p, float), np.array(p, float)
        up[i] += h
        down[i] -= h
        g.append((nll(up) - nll(down)) / (2 * h))
    if not np.all(np.isfinite(g)):
        return math.nan, np.zeros(len(free))
    sigma = np.sqrt(np.diag(cov))       # shifts in units of the errors
    g = np.array(g) * sigma
    lower = np.array([min(bounds[i][0] - p[i], 0.0) for i in free]) / sigma
    upper = np.array([max(bounds[i][1] - p[i], 0.0) for i in free]) / sigma
    root = np.linalg.cholesky(np.linalg.inv(np.asarray(cov) / np.outer(sigma, sigma)))   # H = root root^T
    d = optimize.lsq_linear(root.T, -np.linalg.solve(root, g), bounds=(lower, upper), method="bvls", tol=1e-14).x
    return float(-(g @ d + 0.5 * np.sum((root.T @ d) ** 2))), d * sigma


def _distance_to_minimum(observed, model, p, free, cov):
    return _step_to_minimum(observed, model, p, free, cov)[0]


def _continue_fit(observed, model, p, fixed_idx=(), steps=100):
    """Newton steps within the bounds from a point where the minimizer stopped short of the minimum. Returns the point
    with -ln L; the caller tests its distance to the minimum (a kink of -ln L can stop these steps too)."""
    lo, hi = np.array(model.config.suggested_bounds(), float).T
    p = np.array(p, float)
    for _ in range(steps):
        cov, free, _, _ = _covariance(observed, model, p, fixed_idx)
        convex = cov is not None
        if not convex:      # far from the minimum: the size of each curvature gives a step that lowers -ln L
            H = _hessian(observed, model, p, free)[0]
            if not np.all(np.isfinite(H)):
                break
            unit = 1 / np.sqrt(np.maximum(np.abs(np.diag(H)), 1e-300))
            w, u = np.linalg.eigh(H * np.outer(unit, unit))
            cov = (u / np.maximum(np.abs(w), 1e-6 * np.abs(w).max())) @ u.T * np.outer(unit, unit)
        decrease, shift = _step_to_minimum(observed, model, p, free, cov)
        if convex and not decrease > EDM_AT_MINIMUM or not np.any(shift):
            break
        nll = _nll_from(observed, model, p)
        for halving in range(30):
            q = p.copy()
            q[free] = np.clip(p[free] + shift / 2 ** halving, lo[free], hi[free])
            if nll(q) < 0:
                break
        else:
            break
        p = q
    return p, -float(model.logpdf(p, observed)[0])


def _covariance_at_minimum(observed, model, p, fixed_idx=()):
    """(p, _covariance there) for an accepted fit, after Newton steps from it down to the rounding of -ln L."""
    result = _covariance(observed, model, p, fixed_idx)
    if result[0] is not None and _distance_to_minimum(observed, model, p, result[1], result[0]) > EDM_AT_MINIMUM:
        p = _continue_fit(observed, model, p, fixed_idx, steps=10)[0]
        result = _covariance(observed, model, p, fixed_idx)
    return p, result


def _held_at_bounds(observed, model, p, free):
    """The free parameters that lie on a bound with -ln L rising from there into the allowed range: they stay on the bound,
    and only the curvature in the other parameters decides whether p is a minimum."""
    nll, bounds, held = _nll_from(observed, model, p), model.config.suggested_bounds(), []
    for i, h in zip(free, _steps(nll, p, free)):
        for bound, inward in ((bounds[i][0], h), (bounds[i][1], -h)):
            if p[i] == bound:
                q = np.array([p, p], float)
                q[0, i] += inward
                q[1, i] += inward / 2
                if nll(q[0]) > 0 and nll(q[1]) > 0:
                    held.append(i)
    return held


def _refit(observed, model, p_hat, fixed, cov_hat):
    """Fit with parameters fixed, from the best fit. Its distance to the minimum is taken with cov_hat, the covariance of
    the best fit; one that stopped short is continued, and raises an error when it does not reach its minimum."""
    p, value = _fit(observed, model, fixed=fixed, init=p_hat)
    every = [i for i, f in enumerate(model.config.suggested_fixed()) if not f]
    keep = [k for k, i in enumerate(every) if i not in fixed]
    if not keep:
        return p, value
    sigma = np.sqrt(np.diag(cov_hat))
    information = np.linalg.inv(np.asarray(cov_hat) / np.outer(sigma, sigma))[np.ix_(keep, keep)]
    conditional = np.linalg.inv(information) * np.outer(sigma[keep], sigma[keep])
    if not _distance_to_minimum(observed, model, p, [every[k] for k in keep], conditional) <= 0.1 * EDM_MAX:
        p, value = _continue_fit(observed, model, p, tuple(fixed))
        cov, free, _, _ = _covariance(observed, model, p, tuple(fixed))
        if cov is None:
            held = _held_at_bounds(observed, model, p, free)
            if held and len(held) == len(free):
                return p, value
            if held:
                cov, free, _, _ = _covariance(observed, model, p, tuple(fixed) + tuple(held))
        if cov is None or not _distance_to_minimum(observed, model, p, free, cov) <= EDM_MAX:
            raise RuntimeError("the refit stopped before its minimum")
    return p, value


def _covariance(data, model, p, fixed_idx=()):
    free = [i for i, f in enumerate(model.config.suggested_fixed()) if not f and i not in set(fixed_idx)]
    H, at_bound = _hessian(data, model, p, free)
    eig = np.linalg.eigvalsh(H)
    if eig.min() <= 0:
        return None, free, at_bound, float(eig.min())
    cov = np.linalg.inv(H)
    return cov, free, at_bound, float(eig.min())


def diagnostics(spec, measurement=None, groups=None, corr_threshold=0.5):
    pyhf.set_backend("numpy", pyhf.optimize.scipy_optimizer(tolerance=TOLERANCE))
    ws = pyhf.Workspace(spec)
    model = ws.model(measurement_name=measurement) if measurement else ws.model()
    data = ws.data(model)
    poi = model.config.poi_index
    poi_name = model.config.poi_name
    comps = _components(model)
    out = {"tool": "pyhf_nuisance_diagnostics", "pyhf_version": pyhf.__version__, "seed": None,
           "poi": poi_name, "conventions": {
               "pull": "(theta_hat - theta_0) / sigma_prefit",
               "constraint": "sigma_postfit / sigma_prefit (inverse numerical Hessian)",
               "impact": "POI shift with the nuisance fixed at theta_hat +- sigma and all other free parameters refitted",
               "breakdown": "sqrt(sigma_total^2 - sigma_frozen^2), group fixed at best fit, Hessian of the refit",
               "corr_threshold": corr_threshold},
           "status": "ok", "failures": [], "warnings": []}
    try:
        p_hat, nll_hat = _fit(data, model)
    except Exception as exc:  # pyhf raises FailedMinimization
        out.update(status="failed", failures=[{"fit": "nominal", "error": str(exc)}])
        return out, 1
    cov, free, at_bound, min_eig = _covariance(data, model, p_hat)
    stopped = math.nan
    if cov is None:     # no minimum at the end of the minimizer
        stopped, (p_hat, nll_hat) = math.inf, _continue_fit(data, model, p_hat)
        cov, free, at_bound, min_eig = _covariance(data, model, p_hat)
    if cov is None:
        out.update(status="failed", failures=[{"fit": "nominal Hessian", "error": f"not positive definite (min eigenvalue {min_eig:.3g})"}])
        return out, 1
    edm = _distance_to_minimum(data, model, p_hat, free, cov)
    if not edm <= EDM_MAX:
        stopped, (p_hat, nll_hat) = edm, _continue_fit(data, model, p_hat)
        cov, free, at_bound, min_eig = _covariance(data, model, p_hat)
        edm = stopped if cov is None else _distance_to_minimum(data, model, p_hat, free, cov)
    if not math.isnan(stopped):
        short = f"expected decrease of -ln L {stopped:.3g}" if stopped < math.inf else "no minimum: the curvature is not positive"
        out["warnings"].append(f"the minimizer of pyhf stopped before the minimum ({short}); the fit "
                               "was continued with Newton steps. A fit by pyhf alone gives other values")
    if not edm <= EDM_MAX:
        out.update(status="failed", failures=[{"fit": "nominal", "error": f"the minimizer stopped before the minimum (expected "
                   f"decrease of -ln L {edm:.3g} > {EDM_MAX:g}): rescale the nominal yields so that the parameters are of order 1"}])
        return out, 1
    if edm > EDM_AT_MINIMUM:
        p_hat, (cov, free, at_bound, min_eig) = _covariance_at_minimum(data, model, p_hat)
        nll_hat = -float(model.logpdf(p_hat, data)[0])
        if cov is None:
            out.update(status="failed", failures=[{"fit": "nominal Hessian", "error": f"not positive definite (min eigenvalue {min_eig:.3g})"}])
            return out, 1
    if at_bound:
        out["warnings"].append(f"parameters within one Hessian step of a bound: {at_bound}; errors there are unreliable")
    sig_post = {i: math.sqrt(cov[k, k]) for k, i in enumerate(free)}
    sigma_total = sig_post[poi]
    out["best_fit"] = {"poi_hat": float(p_hat[poi]), "poi_sigma_hessian": sigma_total, "nll": nll_hat}

    rows = []
    for c in comps:
        i = c["index"]
        if i == poi or i not in sig_post:
            continue
        r = {"name": c["name"], "theta_hat": float(p_hat[i]), "sigma_postfit": sig_post[i], "constrained": c["constrained"]}
        if c["constrained"]:
            r["pull"] = (p_hat[i] - c["theta_0"]) / c["sigma_prefit"]
            r["constraint"] = sig_post[i] / c["sigma_prefit"]
            r["sigma_prefit"] = c["sigma_prefit"]
            if not c["gaussian"]:
                r["note"] = "Poisson constraint: the Gaussian pull scale is an approximation"
        else:
            r["note"] = "unconstrained: no pre-fit width, no pull, no pre-fit impact"
        impacts = {}
        kinds = [("postfit", sig_post[i])] + ([("prefit", c["sigma_prefit"])] if c["constrained"] else [])
        for kind, s in kinds:
            for sign, label in ((1, "up"), (-1, "down")):
                try:
                    p_fix, _ = _refit(data, model, p_hat, {i: float(p_hat[i] + sign * s)}, cov)
                    impacts[f"{kind}_{label}"] = float(p_fix[poi] - p_hat[poi])
                except Exception as exc:
                    impacts[f"{kind}_{label}"] = None
                    out["failures"].append({"fit": f"{c['name']} {kind} {label}", "status": "failed", "error": str(exc)})
        r["impacts"] = impacts
        rows.append(r)
    ranked = sorted(rows, key=lambda r: -max(abs(r["impacts"].get("postfit_up") or 0),
                                               abs(r["impacts"].get("postfit_down") or 0)))
    out["nuisances"] = ranked
    out["ranking"] = [r["name"] for r in ranked]

    # correlations among nuisance components
    idx_name = {c["index"]: c["name"] for c in comps}
    pairs = []
    for a in range(len(free)):
        for b in range(a + 1, len(free)):
            i, j = free[a], free[b]
            if poi in (i, j):
                continue
            rho = cov[a, b] / math.sqrt(cov[a, a] * cov[b, b])
            if abs(rho) > corr_threshold:
                pairs.append({"pair": [idx_name[i], idx_name[j]], "rho": float(rho)})
                if abs(rho) > 0.95:
                    out["warnings"].append(f"near-degenerate nuisances {idx_name[i]} and {idx_name[j]} (rho = {rho:.3f})")
    out["correlations"] = sorted(pairs, key=lambda x: -abs(x["rho"]))
    out["poi_correlations"] = sorted(({"name": idx_name[i], "rho": float(cov[free.index(poi), k] / math.sqrt(cov[k, k] * cov[free.index(poi), free.index(poi)]))}
                                      for k, i in enumerate(free) if i != poi), key=lambda x: -abs(x["rho"]))

    if groups:
        out["breakdown"] = _breakdown(data, model, p_hat, comps, groups, sigma_total, out, cov)
    if out["failures"]:
        out["status"] = "failed"
        return out, 1
    return out, 0


def _expand(model, comps, names):
    idx = []
    for n in names:
        hit = [c["index"] for c in comps if c["set"] == n or c["name"] == n]
        if not hit:
            raise ValueError(f"unknown parameter in groups: {n}")
        idx += hit
    return idx


def _sigma_frozen(data, model, p_hat, idx, out, label, cov_hat):
    poi = model.config.poi_index
    try:
        p, _ = _refit(data, model, p_hat, {i: float(p_hat[i]) for i in idx}, cov_hat)
    except Exception as exc:
        out["failures"].append({"fit": f"breakdown {label}", "status": "failed", "error": str(exc)})
        return None
    p, (cov, free, _, min_eig) = _covariance_at_minimum(data, model, p, idx)
    if cov is None:
        out["failures"].append({"fit": f"breakdown {label} Hessian", "status": "failed", "error": f"min eigenvalue {min_eig:.3g}"})
        return None
    return math.sqrt(cov[free.index(poi), free.index(poi)])


def _breakdown(data, model, p_hat, comps, groups, sigma_total, out, cov_hat):
    nuis = [c["index"] for c in comps if c["index"] != model.config.poi_index and not model.config.suggested_fixed()[c["index"]]]
    res = {"sigma_total": sigma_total, "freeze_one": {}, "sequential": {}}
    for g, names in groups.items():
        s = _sigma_frozen(data, model, p_hat, _expand(model, comps, names), out, g, cov_hat)
        res["freeze_one"][g] = None if s is None else math.sqrt(max(sigma_total ** 2 - s ** 2, 0.0))
    s_stat = _sigma_frozen(data, model, p_hat, nuis, out, "all nuisances", cov_hat)
    res["sigma_stat_all_frozen"] = s_stat
    for order_name, order in (("given", list(groups)), ("reversed", list(groups)[::-1])):
        frozen, prev, seq = [], sigma_total, {}
        for g in order:
            frozen += _expand(model, comps, groups[g])
            s = _sigma_frozen(data, model, p_hat, frozen, out, f"sequential {g}", cov_hat)
            seq[g] = None if s is None or prev is None else math.sqrt(max(prev ** 2 - s ** 2, 0.0))
            prev = s
        res["sequential"][order_name] = seq
    vals = [v for v in res["freeze_one"].values() if v is not None]
    if s_stat is not None and len(vals) == len(groups):
        quad = math.sqrt(sum(v * v for v in vals) + s_stat ** 2)
        res["closure"] = {"quadrature_sum_with_stat": quad, "ratio_to_total": quad / sigma_total,
                          "note": "freeze-one groups plus the all-frozen statistical part in quadrature; a ratio away "
                                  "from 1 means the groups are correlated and the decomposition is not unique"}
    return res


def table(out):
    lines = [f"POI {out['poi']} = {out['best_fit']['poi_hat']:.5g} +- {out['best_fit']['poi_sigma_hessian']:.3g} "
             f"(pyhf {out['pyhf_version']}, status {out['status']})",
             f"{'nuisance':32s} {'pull':>8s} {'constr':>7s} {'pre+':>9s} {'pre-':>9s} {'post+':>9s} {'post-':>9s}"]

    def f(x):
        return f"{x:9.4f}" if isinstance(x, float) else f"{'-':>9s}"
    for r in out["nuisances"]:
        im = r["impacts"]
        lines.append(f"{r['name'][:32]:32s} {f(r.get('pull'))[1:]:>8s} {f(r.get('constraint'))[2:]:>7s} "
                     f"{f(im.get('prefit_up'))} {f(im.get('prefit_down'))} {f(im.get('postfit_up'))} {f(im.get('postfit_down'))}")
    for w in out["warnings"]:
        lines.append(f"warning: {w}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog=__doc__.split("\n\n", 1)[1])
    parser.add_argument("workspace")
    parser.add_argument("--measurement")
    parser.add_argument("--groups")
    parser.add_argument("--corr-threshold", type=float, default=0.5)
    parser.add_argument("--json", dest="json_out")
    args = parser.parse_args(argv)
    if pyhf is None:
        print(json.dumps({"status": "missing-dependency",
                          "error": "pyhf not installed: these diagnostics need pyhf (tested 0.7.6)"}))
        return 3
    try:
        with open(args.workspace, encoding="utf-8") as fh:
            spec = json.load(fh)
        groups = None
        if args.groups:
            with open(args.groups, encoding="utf-8") as fh:
                groups = json.load(fh)
            if not isinstance(groups, dict) or not all(isinstance(v, list) and v for v in groups.values()):
                raise ValueError("groups must map a name to a non-empty list of parameter names")
        if not 0 < args.corr_threshold < 1:
            raise ValueError("--corr-threshold must be in (0, 1)")
        out, code = diagnostics(spec, args.measurement, groups, args.corr_threshold)
    except (OSError, ValueError, KeyError, pyhf.exceptions.InvalidSpecification) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    text = json.dumps(out, indent=1)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        if "best_fit" in out:
            print(table(out))
    else:
        print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
