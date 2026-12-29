#!/usr/bin/env python3
"""Extended unbinned maximum-likelihood fit (Gaussian signal + exponential background) with a toy coverage check.

Purpose: replace "guidance only" for unbinned fits with a small, tested fitting script. It is a starting point, not a
fitting framework: one observable on a closed range [lo, hi], a Gaussian peak and an exponential background, both
normalized on the range, extended likelihood in the yields. SciPy only (D5); iminuit is not needed.

Model, on lo <= x <= hi:
  -log L = (n_sig + n_bkg) - sum_i log(n_sig g(x_i; mu, sigma) + n_bkg e(x_i; slope))
  g: Gaussian normalized on the range; e: exp(slope (x - lo)) normalized on the range (relative to lo: no overflow).
Uncertainties: the inverse of the numerical Hessian at the minimum (symmetric, "hesse") and the profile-likelihood
interval of one parameter (2 delta(-log L) = 1, other parameters refitted, "profile"). Neither is assumed to cover:
`coverage` measures it with seeded toys generated from the configured truth (Poisson total, multinomial split).

Subcommands:
  fit       --data X.json (a list of x values, or {"x": [...]}) --config C.json   fit result, covariance, profile interval
  coverage  --config C.json --toys N --seed S                                       pull mean/width and interval coverage
  weighted-fit --events E.json --config C.json [--applicability FILE]              weighted extended fit (MOD-1)

Weighted fits (hep-statistics MOD-1): -log L_w = (n_sig + n_bkg) - sum_i w_i log(n_sig g + n_bkg e). config "weights":
{"kind": "known"} with events {"x": [...], "w": [...]} (efficiency or acceptance weights, signed allowed): covariance
H^-1 (sum w^2 s s^T) H^-1, the sandwich of an extended weighted fit (Langenbruch 2022, EPJC 82, 393); or {"kind":
"sweights", "component": c} with events {"x": [...], "discriminant": [[f_1(m_i), ..., f_K(m_i)], ...]} (the normalized
densities of the discriminating variable per component): the sWeights of component c are computed here (sPlot) and
the covariance comes from the stacked estimating equations of the yields, W and the parameters, which carry the
sWeights' own uncertainty (the general form of skills/hep-statistics/scripts/sweighted_fit.py). The inverse weighted
Hessian is reported as errors_naive only; no profile interval for a weighted fit. Applicability
(contracts/tool_contracts/unbinned_fit.json): weights-declared (reject), sweights-factorization (declared, warn),
effective-events (10 [Proposal], warn), fit-converged (fail); assumption_ledger in the output. The model-spec adapter
reads an optional data block w (weighted_events) and then evaluates the weighted -log L.

Config: {"range": [lo, hi], "truth": {"n_sig": .., "n_bkg": .., "mu": .., "sigma": .., "slope": ..},
         "start": {...} (optional, default truth), "profile_parameter": "n_sig" (default)}.
Output JSON is labelled [General method] and, for coverage, SYNTHETIC; seed, toys and config are echoed.
A fit is "failed" (counted, never dropped silently) when -log L still falls on a repeat minimizer pass, the
estimated distance to the minimum (EDM = g^T H^-1 g / 2) exceeds 1e-3, the Hessian is not positive definite, or a
parameter sits on a bound.

Usage: python3 unbinned_fit.py coverage --config cfg.json --toys 300 --seed 1
Exit 0 ok, 1 refused input or failed fit, 2 bad arguments (including an unknown profile_parameter), 3 NumPy or SciPy
not installed (status missing-dependency) or a missing applicability declaration (weighted-fit).
A fit with n_sig on its lower bound is a boundary estimate ("boundary": ["n_sig"]): its profile interval starts at
the bound; coverage counts such toys through the profile interval only (boundary_toys) and not in the Hesse pulls.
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

try:
    import numpy as np
    from scipy import optimize, special
    MISSING = None
except ImportError as _exc:  # reported by main() (exit 3), so --help works without NumPy and SciPy
    MISSING = _exc.name or "numpy or scipy"

LABEL = "[General method]"
NAMES = ["n_sig", "n_bkg", "mu", "sigma", "slope"]


class FitError(ValueError):
    pass


class BadArgument(ValueError):
    """A refused configuration (exit 2), as opposed to a failed fit (exit 1)."""


def _norm_gauss(lo, hi, mu, sigma):
    return 0.5 * (special.erf((hi - mu) / (math.sqrt(2) * sigma)) - special.erf((lo - mu) / (math.sqrt(2) * sigma)))


def _norm_exp(lo, hi, slope):
    """Normalization of exp(slope (x - lo)) on [lo, hi]: relative to lo, so a range far from 0 cannot overflow."""
    w = hi - lo
    if abs(slope) * w < 1e-8:
        return w
    return math.expm1(slope * w) / slope


def nll(theta, x, lo, hi):
    n_sig, n_bkg, mu, sigma, slope = theta
    g = np.exp(-0.5 * ((x - mu) / sigma) ** 2) / (math.sqrt(2 * math.pi) * sigma * _norm_gauss(lo, hi, mu, sigma))
    e = np.exp(slope * (x - lo)) / _norm_exp(lo, hi, slope)
    dens = n_sig * g + n_bkg * e
    if np.any(dens <= 0) or not np.all(np.isfinite(dens)):
        return 1e300
    return float(n_sig + n_bkg - np.sum(np.log(dens)))


def _bounds(lo, hi, n):
    width = hi - lo
    return [(1e-6, 10 * n + 10), (1e-6, 10 * n + 10), (lo, hi), (width * 1e-3, width), (-50 / width, 50 / width)]


def _scales(start, lo, hi):
    """Typical step of each parameter: yields move by sqrt(N), the shape parameters by a fraction of their scale."""
    return np.array([math.sqrt(max(start["n_sig"], 1.0)), math.sqrt(max(start["n_bkg"], 1.0)), 0.1 * start["sigma"],
                     0.1 * start["sigma"], 0.1 / (hi - lo)])


def _minimize(f, x0, bounds, scale):
    """L-BFGS-B in scaled variables on f - f(x0), so the tolerance is not lost against a large -log L; repeated
    from its own result until -log L stops falling (a second pass guards against an early stop)."""
    f0 = f(x0)
    g = lambda z: f(z * scale) - f0  # noqa: E731
    zb = [(a / s, b / s) for (a, b), s in zip(bounds, scale)]
    z, best, stable = x0 / scale, None, False
    for _ in range(5):
        r = optimize.minimize(g, z, method="L-BFGS-B", bounds=zb, options={"maxiter": 5000, "ftol": 1e-15, "gtol": 1e-9})
        if best is not None and best.fun - r.fun < 1e-7:
            best, stable = (r if r.fun < best.fun else best), True
            break
        best, z = r, r.x
    best.x, best.fun, best.stable = best.x * scale, best.fun + f0, stable
    return best


def _hessian(f, x0, steps):
    k = len(x0)
    h = np.zeros((k, k))
    for i in range(k):
        for j in range(i, k):
            ei, ej = np.eye(k)[i] * steps[i], np.eye(k)[j] * steps[j]
            h[i, j] = h[j, i] = (f(x0 + ei + ej) - f(x0 + ei - ej) - f(x0 - ei + ej) + f(x0 - ei - ej)) / (4 * steps[i] * steps[j])
    return h


def _inverse_positive(h):
    """Inverse of a symmetric matrix that must be positive definite (LinAlgError otherwise). The eigenvalues are taken
    after scaling to a unit diagonal: parameters in very different units (a yield and a width in TeV) spread the raw
    eigenvalues beyond the rounding of eigvalsh, while the scaling does not change their signs."""
    d = np.sqrt(np.diag(h)) if np.all(np.diag(h) > 0) else None
    if d is None or not np.all(np.isfinite(h)):
        raise np.linalg.LinAlgError
    unit = 0.5 * (h + h.T) / np.outer(d, d)
    if np.any(np.linalg.eigvalsh(unit) <= 0):
        raise np.linalg.LinAlgError
    return np.linalg.inv(unit) / np.outer(d, d)


def fit(x, lo, hi, start, profile_parameter="n_sig"):
    x = np.asarray(x, dtype=float)
    if x.size == 0 or np.any(x < lo) or np.any(x > hi):
        raise FitError("data must be non-empty and inside the range")
    bounds = _bounds(lo, hi, x.size)
    f = lambda t: nll(t, x, lo, hi)  # noqa: E731
    res = _minimize(f, np.array([start[k] for k in NAMES], float), bounds, _scales(start, lo, hi))
    theta = res.x
    # L-BFGS-B often ends with "ABNORMAL" (line search) at a true minimum when ftol is this tight, so convergence is
    # judged by a repeat pass that no longer lowers -log L and by the estimated distance to the minimum (EDM) below
    problems = [] if res.stable else ["-log L still falling after 5 minimizer passes"]
    on_bound = [NAMES[i] for i, (a, b) in enumerate(bounds) if min(theta[i] - a, b - theta[i]) < 1e-6 * (b - a)]
    # n_sig at its lower bound is a boundary estimate, not a failed fit: the profile interval then starts at the bound
    # and the Hesse error is not used (coverage counts the toy through the profile interval only; STH-T3.2)
    signal_boundary = on_bound == ["n_sig"] and theta[0] - bounds[0][0] < 1e-6 * (bounds[0][1] - bounds[0][0])
    if on_bound and not signal_boundary:
        problems.append(f"on a bound: {on_bound}")
    # Hessian steps on each parameter's natural scale (yields ~ sqrt(N), mu and sigma ~ sigma, slope ~ 1/width), so the
    # steps neither vanish nor swamp a parameter when the range is far from 0 or wide (STH-T3.2)
    steps = 1e-3 * _scales(dict(zip(NAMES, theta)), lo, hi)
    hess = _hessian(f, theta, steps)
    try:
        cov = _inverse_positive(hess)
        grad = np.array([(f(theta + e) - f(theta - e)) / (2 * s) for e, s in zip(np.diag(steps), steps)])
        free = [i for i in range(len(theta)) if NAMES[i] not in on_bound]
        edm = float(0.5 * grad[free] @ cov[np.ix_(free, free)] @ grad[free])
        if edm > 1e-3:
            problems.append(f"estimated distance to minimum {edm:.2g} > 1e-3")
    except np.linalg.LinAlgError:
        cov = None
        if not signal_boundary:
            problems.append("Hessian is not positive definite")
    out = {"parameters": dict(zip(NAMES, map(float, theta))), "nll_min": float(res.fun), "problems": problems,
           "boundary": ["n_sig"] if signal_boundary else []}
    if cov is not None:
        out["edm"] = edm
    k = NAMES.index(profile_parameter)
    if cov is not None:
        out["hesse_errors"] = dict(zip(NAMES, map(float, np.sqrt(np.abs(np.diag(cov))))))
        out["covariance"] = cov.tolist()
    if cov is not None or signal_boundary:
        err = float(np.sqrt(abs(cov[k][k]))) if cov is not None else _scales(dict(zip(NAMES, theta)), lo, hi)[k]
        out["profile_interval"] = {profile_parameter: _profile(f, theta, bounds, _scales(start, lo, hi), k, err)}
    return out


def _profile(f, theta, bounds, scale, k, err):
    """Profile interval of parameter k at 2 delta(-log L) = 1; None on a side where it is not found inside the bounds."""
    others = [i for i in range(len(theta)) if i != k]
    fmin = f(theta)
    start = theta[others].copy()

    def prof(v):
        nonlocal start
        g = lambda t: f(np.insert(t, k, v))  # noqa: E731
        r = _minimize(g, start, [bounds[i] for i in others], scale[others])
        start = r.x
        return r.fun - fmin - 0.5

    ends = []
    for sign in (-1, 1):
        start = theta[others].copy()
        a, b = theta[k], theta[k] + sign * err
        lim = bounds[k][0] if sign < 0 else bounds[k][1]
        # one bracket policy on both sides: step out by err (doubling after the third step) for at most 12 steps or to
        # the bound; a lower side of n_sig that reaches its bound below the level ends at the bound (the physical
        # boundary), any other side reaching its bound is None (open within the parameter's bounds)
        step, at_bound = err, False
        for i in range(12):
            if (sign < 0 and b <= lim) or (sign > 0 and b >= lim):
                b = lim
            if prof(b) > 0:
                break
            if b == lim:
                at_bound = True
                break
            step = step * 2 if i >= 2 else step
            a, b = b, b + sign * step
        if at_bound and k == 0 and sign < 0:
            ends.append(float(lim))
            continue
        if at_bound:
            b = None
        if b is None:
            ends.append(None)
            continue
        start = theta[others].copy()
        try:
            ends.append(float(optimize.brentq(prof, min(a, b), max(a, b), xtol=1e-6 * abs(err))))
        except ValueError:
            # the refitted profile is not monotonic between the bracket ends (another local minimum of the other
            # parameters): the interval is not established; the fit is reported as failed and counted, never dropped
            raise FitError(f"profile interval of {NAMES[k]} not bracketed (non-monotonic profile)") from None
    return ends


def generate(truth, lo, hi, rng):
    n_s, n_b = rng.poisson(truth["n_sig"]), rng.poisson(truth["n_bkg"])
    sig = []
    while len(sig) < n_s:
        draw = rng.normal(truth["mu"], truth["sigma"], size=2 * (n_s - len(sig)) + 10)
        sig.extend(draw[(draw >= lo) & (draw <= hi)][: n_s - len(sig)])
    u = rng.random(n_b)
    s = truth["slope"]
    bkg = lo + u * (hi - lo) if abs(s) * (hi - lo) < 1e-8 else lo + np.log1p(u * np.expm1(s * (hi - lo))) / s
    return np.concatenate([np.array(sig), bkg])


def coverage(cfg, toys, seed):
    lo, hi = map(float, cfg["range"])
    truth, start = cfg["truth"], cfg.get("start", cfg["truth"])
    pp = cfg.get("profile_parameter", "n_sig")
    rng = np.random.default_rng(seed)
    pulls = {k: [] for k in NAMES}
    hesse_cov, prof_cov, failed, boundary_toys = {k: 0 for k in NAMES}, 0, [], 0
    for t in range(toys):
        x = generate(truth, lo, hi, rng)
        try:
            r = fit(x, lo, hi, start, pp)
        except FitError as exc:
            failed.append({"toy": t, "problems": [str(exc)]})
            continue
        if r["problems"]:
            failed.append({"toy": t, "problems": r["problems"]})
            continue
        if r["boundary"] or "hesse_errors" not in r:
            boundary_toys += 1  # n_sig on its lower bound: counted through the profile interval, no Hesse pull
            lo_end, hi_end = r["profile_interval"][pp]
            prof_cov += (lo_end is not None and hi_end is not None and lo_end <= truth[pp] <= hi_end)
            continue
        for k in NAMES:
            p = (r["parameters"][k] - truth[k]) / r["hesse_errors"][k]
            pulls[k].append(p)
            hesse_cov[k] += abs(p) <= 1
        lo_end, hi_end = r["profile_interval"][pp]
        prof_cov += (lo_end is not None and hi_end is not None and lo_end <= truth[pp] <= hi_end)
    good = toys - len(failed)
    if good == 0:
        raise FitError("every toy fit failed")
    hesse_good = good - boundary_toys
    se = math.sqrt(0.6827 * 0.3173 / good)
    return {"label": LABEL, "data": "SYNTHETIC toys from the configured truth", "toys": toys, "seed": seed,
            "config": cfg, "fits_used": good, "fits_failed": len(failed), "failed": failed[:20],
            "boundary_toys": boundary_toys,
            "pull_mean": {k: float(np.mean(v)) if v else None for k, v in pulls.items()},
            "pull_width": {k: float(np.std(v, ddof=1)) if len(v) > 1 else None for k, v in pulls.items()},
            "pull_mean_standard_error": 1 / math.sqrt(max(hesse_good, 1)),
            "hesse_68_coverage": {k: v / hesse_good if hesse_good else None for k, v in hesse_cov.items()},
            "profile_68_coverage": {pp: prof_cov / good}, "coverage_standard_error": se,
            "note": ("coverage is the fraction of successful toy fits whose interval contains the truth; nominal 0.6827 "
                     "with the binomial standard error given; failed fits are excluded from the fractions and counted "
                     "separately, so a large failure count makes the coverage optimistic; toys with n_sig on its lower "
                     "bound (boundary_toys) enter the profile coverage with the interval starting at the bound and are "
                     "left out of the Hesse pulls and coverage, which are undefined there")}


# ------------------------------------------------------------------- weighted fits (hep-statistics MOD-1)
WEIGHT_KINDS = ("known", "sweights")


def weighted_nll(theta, x, w, lo, hi):
    """Weighted extended -log L: (n_sig + n_bkg) - sum_i w_i log(n_sig g(x_i) + n_bkg e(x_i)); with w = 1 it is nll().
    Its minimum gives n_sig + n_bkg = sum w (efficiency-corrected yields for w = 1/efficiency)."""
    n_sig, n_bkg, mu, sigma, slope = theta
    g = np.exp(-0.5 * ((x - mu) / sigma) ** 2) / (math.sqrt(2 * math.pi) * sigma * _norm_gauss(lo, hi, mu, sigma))
    e = np.exp(slope * (x - lo)) / _norm_exp(lo, hi, slope)
    dens = n_sig * g + n_bkg * e
    if np.any(dens <= 0) or not np.all(np.isfinite(dens)):
        return 1e300
    return float(n_sig + n_bkg - np.sum(w * np.log(dens)))


def _log_dens(theta, x, lo, hi):
    n_sig, n_bkg, mu, sigma, slope = theta
    g = np.exp(-0.5 * ((x - mu) / sigma) ** 2) / (math.sqrt(2 * math.pi) * sigma * _norm_gauss(lo, hi, mu, sigma))
    e = np.exp(slope * (x - lo)) / _norm_exp(lo, hi, slope)
    return np.log(n_sig * g + n_bkg * e)


def event_scores(theta, x, lo, hi, steps):
    """(events x parameters) gradients of log(n_sig g + n_bkg e) at theta, central differences with the given steps."""
    theta = np.asarray(theta, float)
    cols = []
    for k, h in enumerate(steps):
        d = np.zeros_like(theta)
        d[k] = h
        cols.append((_log_dens(theta + d, x, lo, hi) - _log_dens(theta - d, x, lo, hi)) / (2 * h))
    return np.column_stack(cols)


def sweights(F):
    """sPlot (Pivk and Le Diberder 2005) for per-event component densities F (events x K) of the discriminating
    variable: extended-ML yields N (Newton, a step halved until every event density is positive and -log L does not rise:
    -log L is convex, but a full step can leave its domain and end at another stationary point), W_kl = sum F_ik F_il / D_i^2, V = W^-1, sWeights w_ic = sum_k V_ck F_ik / D_i.
    Returns (N, W, all sWeights events x K)."""
    n, kc = F.shape
    y = np.full(kc, n / kc)

    def neg_log_l(v):
        dens = F @ v
        return float(np.sum(v) - np.sum(np.log(dens))) if np.all(dens > 0) else math.inf

    value = neg_log_l(y)
    if not math.isfinite(value):
        raise FitError("an event has zero density in every component of the discriminating variable")
    small = 0
    for _ in range(200):
        D = F @ y
        g = (F / D[:, None]).sum(axis=0) - 1.0
        H = -(F[:, :, None] * F[:, None, :] / (D ** 2)[:, None, None]).sum(axis=0)
        try:
            step = np.linalg.solve(H, -g)
        except np.linalg.LinAlgError:
            raise FitError("the yield fit of the discriminating variable is singular: its components are not distinct") from None
        trial_value = neg_log_l(y + step)
        for _ in range(60):
            if trial_value <= value + 1e-12 * (1.0 + abs(value)):  # rounding of a sum over the events
                break
            step = 0.5 * step
            trial_value = neg_log_l(y + step)
        y, value = y + step, trial_value
        # done when the step is below 1e-12 of the yields, or when two steps in a row are below 1e-8 of the yields' error
        # (g . step is the step squared in units of that error): in a large sample rounding holds the step above 1e-12
        small = small + 1 if abs(float(g @ step)) < 1e-16 else 0
        if np.max(np.abs(step) / np.maximum(1.0, np.abs(y))) < 1e-12 or small == 2:
            break
    else:
        raise FitError("the yield fit of the discriminating variable did not converge in 200 Newton steps")
    D = F @ y
    W = (F[:, :, None] * F[:, None, :] / (D ** 2)[:, None, None]).sum(axis=0)
    return y, W, (F @ np.linalg.inv(W)) / D[:, None]


def _sweight_first_stage(phi, F, kc):
    """Per-event first-stage terms u (events x (K + K(K+1)/2)) and constants c at phi = (N, upper W): the yield
    equations sum F_ik / D_i - 1 = 0 and the W equations sum F_ik F_il / D_i^2 - W_kl = 0."""
    N = phi[:kc]
    iu = np.triu_indices(kc)
    D = F @ N
    pair = (F[:, :, None] * F[:, None, :] / (D ** 2)[:, None, None])[:, iu[0], iu[1]]
    return np.column_stack([F / D[:, None], pair]), np.concatenate([np.ones(kc), phi[kc:]])


def _sweight_of(phi, F, kc, comp):
    N = phi[:kc]
    iu = np.triu_indices(kc)
    W = np.zeros((kc, kc))
    W[iu] = phi[kc:]
    W = W + W.T - np.diag(np.diag(W))
    return (F @ np.linalg.inv(W)[:, comp]) / (F @ N)


def sweights_covariance(F, comp, theta, scores, hessian, nu_gradient):
    """Asymptotic covariance of theta from a fit with the sWeights of component comp (Langenbruch 2022, EPJC 82, 393,
    arXiv:1911.01303): the stacked estimating equations of the yields N, the matrix W and theta, V = A^-1 B A^-T,
    with B = sum_i u_i u_i^T over events (Poisson process) and A = d(sum u - c)/d(phi) (exact derivatives for the
    first stage and for the dependence of the weights on N and W, which has entries of order 1/N, below any fixed
    step; the theta block is minus the Hessian of the weighted -log L). scores: events x p gradients of the per-event log density at theta; hessian: p x p Hessian of the
    weighted -log L; nu_gradient: gradient of the extended term (zeros for a non-extended fit). Returns the p x p
    block of theta. The general form of sweighted_fit.py's chain() (which stacks a single lifetime)."""
    n, kc = F.shape
    N, W, _ = sweights(F)
    iu = np.triu_indices(kc)
    phi = np.concatenate([N, W[iu]])
    m, p = phi.size, len(theta)
    u1, _ = _sweight_first_stage(phi, F, kc)
    w = _sweight_of(phi, F, kc, comp)
    U = np.column_stack([u1, w[:, None] * scores])
    A = np.zeros((m + p, m + p))
    D = F @ N
    G = F / D[:, None]
    inv = np.linalg.inv(W)
    GV = G @ inv
    for j in range(kc):  # D = sum_k N_k F_k, so dD/dN_j = F_j
        A[:kc, j] = -(G * G[:, [j]]).sum(axis=0)
        A[kc:m, j] = -2.0 * (G[:, iu[0]] * G[:, iu[1]] * G[:, [j]]).sum(axis=0)
        A[m:, j] = -(w * G[:, j]) @ scores
    for q, (a, b) in enumerate(zip(*iu)):  # d(W^-1) = -W^-1 dW W^-1 with dW symmetric in (a, b)
        A[kc + q, kc + q] = -1.0
        dw = -(GV[:, a] * inv[b, comp] + (GV[:, b] * inv[a, comp] if a != b else 0.0))
        A[m:, kc + q] = dw @ scores
    A[m:, m:] = -np.asarray(hessian)
    Ai = np.linalg.inv(A)
    V = Ai @ (U.T @ U) @ Ai.T
    del nu_gradient  # constant in phi: enters neither A nor B (kept in the signature for the reader)
    return V[m:, m:]


def weighted_fit(x, w, lo, hi, start, kind="known", F=None, comp=0):
    """Weighted extended unbinned fit. kind known: per-event weights treated as known (efficiency or acceptance
    weights), covariance H^-1 (sum w_i^2 s_i s_i^T) H^-1 (Langenbruch 2022 for an extended fit; s_i the per-event
    score of log density). kind sweights: the weights are the sWeights of component comp from the per-event densities
    F of the discriminating variable (computed here), covariance from the stacked estimating equations, which carry
    the sWeights' own uncertainty. The inverse weighted Hessian is reported as covariance_naive only (not for
    inference); weighted fits give no profile-likelihood interval (the weighted -log L is not a log-likelihood)."""
    x = np.asarray(x, dtype=float)
    if x.size == 0 or np.any(x < lo) or np.any(x > hi) or not np.all(np.isfinite(x)):
        raise BadArgument("data must be non-empty, finite and inside the range")
    if kind == "sweights":
        F = np.asarray(F, dtype=float)
        if F.ndim != 2 or F.shape[0] != x.size or F.shape[1] < 2 or not np.all(np.isfinite(F)) or np.any(F < 0):
            raise BadArgument("discriminant must give, per event, the non-negative densities of at least 2 components")
        if not (isinstance(comp, int) and not isinstance(comp, bool) and 0 <= comp < F.shape[1]):
            raise BadArgument("component must be an index of a discriminant component")
        _, _, allw = sweights(F)
        w = allw[:, comp]
    else:
        w = np.asarray(w, dtype=float)
        if w.shape != x.shape or not np.all(np.isfinite(w)):
            raise BadArgument("w must give one finite weight per event")
    if not np.sum(w) > 0:
        raise BadArgument("the sum of weights must be positive")
    bounds = _bounds(lo, hi, max(x.size, int(abs(np.sum(np.abs(w))))))
    f = lambda t: weighted_nll(t, x, w, lo, hi)  # noqa: E731
    res = _minimize(f, np.array([start[k] for k in NAMES], float), bounds, _scales(start, lo, hi))
    theta = res.x
    problems = [] if res.stable else ["-log L still falling after 5 minimizer passes"]
    on_bound = [NAMES[i] for i, (a, b) in enumerate(bounds) if min(theta[i] - a, b - theta[i]) < 1e-6 * (b - a)]
    if on_bound:
        problems.append(f"on a bound: {on_bound}")
    steps = 1e-3 * _scales(dict(zip(NAMES, theta)), lo, hi)
    hess = _hessian(f, theta, steps)
    out = {"parameters": dict(zip(NAMES, map(float, theta))), "weights": kind, "sum_w": float(np.sum(w)),
           "sum_w2": float(np.sum(w * w)), "kish_effective_events": float(np.sum(w) ** 2 / np.sum(w * w)),
           "negative_weights": int(np.sum(w < 0)), "problems": problems}
    try:
        hinv = _inverse_positive(hess)
    except np.linalg.LinAlgError:
        problems.append("the weighted Hessian is not positive definite")
        return out
    grad = np.array([(f(theta + e) - f(theta - e)) / (2 * s) for e, s in zip(np.diag(steps), steps)])
    edm = float(0.5 * grad @ hinv @ grad)
    out["edm"] = edm
    if edm > 1e-3:
        problems.append(f"estimated distance to minimum {edm:.2g} > 1e-3")
    sc = event_scores(theta, x, lo, hi, 1e-2 * steps)
    if kind == "sweights":
        cov = sweights_covariance(F, comp, theta, sc, hess, np.array([1.0, 1.0, 0.0, 0.0, 0.0]))
        method = "asymptotic (Langenbruch 2022: stacked yield, W and parameter equations; carries the sWeights' uncertainty)"
    else:
        C = (sc * (w * w)[:, None]).T @ sc
        cov = hinv @ C @ hinv
        method = "sandwich H^-1 (sum w^2 s s^T) H^-1 (weights known; Langenbruch 2022, extended)"
    cov = 0.5 * (cov + cov.T)
    if np.any(np.diag(cov) <= 0) or not np.all(np.isfinite(cov)):
        problems.append("the weighted covariance is not positive")
        return out
    out.update(covariance=cov.tolist(), covariance_method=method,
               errors=dict(zip(NAMES, map(float, np.sqrt(np.diag(cov))))),
               covariance_naive=hinv.tolist(), errors_naive=dict(zip(NAMES, map(float, np.sqrt(np.abs(np.diag(hinv)))))))
    return out


ENTRY = "adapters/unbinned-fit/assets/unbinned_fit.py"   # key of the applicability declarations (MOD-1)


def run_weighted(d, cfg, lo, hi, applicability_file=None) -> dict:
    """weighted-fit with its applicability conditions (contracts/tool_contracts/unbinned_fit.json)."""
    from core.stats import applicability
    ctx = applicability.Context(applicability.load(ENTRY, "weighted-fit"),
                                applicability.read_options(applicability_file, BadArgument), error=BadArgument)
    wcfg = cfg.get("weights")
    kind = wcfg.get("kind") if isinstance(wcfg, dict) else None
    ctx.check("weights-declared", kind in WEIGHT_KINDS, evidence={"kind": kind},
              message="config weights.kind must declare known (weights given per event) or sweights (computed from "
                      "the discriminant densities); a weighted fit has no default weight model")
    if not isinstance(d, dict) or "x" not in d:
        raise BadArgument('data must be {"x": [...], "w": [...]} or {"x": [...], "discriminant": [[...], ...]}')
    if kind == "known" and "w" not in d:
        raise BadArgument("weights kind known needs w (one weight per event)")
    if kind == "sweights" and "discriminant" not in d:
        raise BadArgument("weights kind sweights needs discriminant (per-event component densities)")
    r = weighted_fit(d["x"], d.get("w"), lo, hi, cfg.get("start", cfg["truth"]), kind, d.get("discriminant"),
                     wcfg.get("component", 0))
    if kind == "sweights":
        ctx.check("sweights-factorization", None)
    ctx.check("effective-events", r["kish_effective_events"],
              message=f"{r['kish_effective_events']:.3g} Kish effective events (sum w)^2 / sum w^2: the asymptotic "
                      "weighted covariance is unreliable; check it with toys or a bootstrap")
    ctx.check("fit-converged", not r["problems"], evidence={"problems": r["problems"]})
    r["status"] = "failed" if r["problems"] else "ok"
    r["label"] = LABEL
    r["note"] = ("quote errors (the sandwich or asymptotic covariance); errors_naive, the inverse weighted Hessian, "
                 "ignores the weights' variance and is not for inference; no profile interval is given for a weighted "
                 "fit (the weighted -log L is not a log-likelihood)")
    return ctx.finish(r)


try:
    from core.stats.applicability import DeclarationMissing as _DeclarationMissing
except ImportError:  # copied outside the plugin: no declarations to miss
    class _DeclarationMissing(RuntimeError):
        pass


def _check_cfg(cfg):
    lo, hi = map(float, cfg["range"])
    t = cfg["truth"]
    if not hi > lo or any(k not in t for k in NAMES) or t["sigma"] <= 0 or t["n_sig"] <= 0 or t["n_bkg"] <= 0:
        raise FitError("config needs range [lo < hi] and truth with positive n_sig, n_bkg, sigma, and mu, slope")
    if cfg.get("profile_parameter", "n_sig") not in NAMES:
        raise BadArgument(f"profile_parameter must be one of {NAMES}, got {cfg.get('profile_parameter')!r}")
    return lo, hi


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    pf = sub.add_parser("fit")
    pf.add_argument("--data", type=Path, required=True)
    pf.add_argument("--config", type=Path, required=True)
    pw = sub.add_parser("weighted-fit", help="weighted extended fit: sandwich (known weights) or asymptotic "
                                             "sWeights covariance (hep-statistics MOD-1)")
    pw.add_argument("--events", type=Path, required=True, help='JSON: {"x": [...], "w": [...]} or {"x": [...], '
                    '"discriminant": [[...], ...]}')
    pw.add_argument("--config", type=Path, required=True)
    pw.add_argument("--applicability", default=None, metavar="FILE",
                    help="JSON with overrides (justified) and declarations for the weighted-fit applicability "
                         "conditions (hep-statistics reference applicability.md)")
    pc = sub.add_parser("coverage")
    pc.add_argument("--config", type=Path, required=True)
    pc.add_argument("--toys", type=int, default=200)
    pc.add_argument("--seed", type=int, default=1)
    opts = ap.parse_args(argv)
    if MISSING:  # exit 3, a missing dependency (hep-computing script contract)
        print(json.dumps({"status": "missing-dependency", "reason": f"{MISSING} is not installed: pip install numpy scipy"}))
        return 3
    try:
        cfg = json.loads(opts.config.read_text(encoding="utf-8"))
        lo, hi = _check_cfg(cfg)
        if opts.cmd == "weighted-fit":
            out = run_weighted(json.loads(opts.events.read_text(encoding="utf-8")), cfg, lo, hi, opts.applicability)
            print(json.dumps(out, indent=1))
            return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(out["status"], 0)
        if opts.cmd == "fit":
            d = json.loads(opts.data.read_text(encoding="utf-8"))
            r = fit(d["x"] if isinstance(d, dict) else d, lo, hi, cfg.get("start", cfg["truth"]),
                    cfg.get("profile_parameter", "n_sig"))
            out = {"label": LABEL, **r}
            print(json.dumps(out, indent=1))
            return 1 if r["problems"] else 0
        if not 10 <= opts.toys <= 20000:
            raise FitError("--toys must be between 10 and 20000")
        print(json.dumps(coverage(cfg, opts.toys, opts.seed), indent=1))
        return 0
    except BadArgument as exc:
        print(json.dumps({"status": "rejected", "reason": str(exc)}))
        return 2
    except _DeclarationMissing as exc:  # a missing applicability declaration: never ok (exit 3, incomplete)
        print(json.dumps({"status": "incomplete", "reason": str(exc)}))
        return 3
    except (FitError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}))
        return 1


# ------------------------------------------------------------------------------- model-spec/1 adapter (R1b)
MODEL_SPEC_ID = "unbinned-gauss-exp"


def _model_spec_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter of nll() (extended, already -ln L; its 1e300 sentinel becomes +inf): data blocks x (the
    events), optional w (one weight per event: the weighted -log L weighted_nll(), property weighted_events) and range [lo, hi]; parameters n_sig n_bkg mu sigma slope (bounds of fit() when the document gives
    none). Normalization is analytic (erf and exp), so the integration term of the R1 tolerance is 0. Toys from
    generate() with a NumPy generator (numpy-pcg64), plug-in only."""
    from core.stats.model_spec import Binding, ModelSpecError, Toy, parameters_from
    if MISSING:
        raise ModelSpecError(f"{MODEL_SPEC_ID} needs NumPy and SciPy ({MISSING} is missing)")
    if "x" not in blocks or len(blocks.get("range", [])) != 2:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: data blocks x and range [lo, hi] are required")
    lo, hi = map(float, blocks["range"])
    params = None
    if not doc.get("parameters"):
        b = _bounds(lo, hi, len(blocks["x"]))
        params = parameters_from([{"name": nm, "role": "poi" if nm == "n_sig" else "nuisance",
                                   "init": 0.5 * (a + c), "lower": a, "upper": c} for nm, (a, c) in zip(NAMES, b)])
    elif [p.get("name") for p in doc["parameters"]] != NAMES:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: the parameters are {NAMES} in this order")

    if "w" in blocks and len(blocks["w"]) != len(blocks["x"]):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: the weight block w needs one weight per event of x")

    def value(th, b):
        x = np.asarray(b["x"], dtype=float)
        v = weighted_nll(list(th), x, np.asarray(b["w"], dtype=float), lo, hi) if "w" in b else nll(list(th), x, lo, hi)
        return math.inf if v >= 1e300 else v

    def magnitude(th, b):
        n_sig, n_bkg, mu, sigma, slope = th
        x = np.asarray(b["x"], dtype=float)
        g = np.exp(-0.5 * ((x - mu) / sigma) ** 2) / (math.sqrt(2 * math.pi) * sigma * _norm_gauss(lo, hi, mu, sigma))
        e = np.exp(slope * (x - lo)) / _norm_exp(lo, hi, slope)
        w = np.abs(np.asarray(b["w"], dtype=float)) if "w" in b else 1.0
        return float(abs(n_sig) + abs(n_bkg) + np.sum(w * np.abs(np.log(n_sig * g + n_bkg * e))))

    def generator(kind, th, aux_obs):
        truth = dict(zip(NAMES, th))

        def generate(rng, index):
            return Toy({"x": generate_events(truth, rng)}, (), tuple(th))
        return generate

    def generate_events(truth, rng):
        return generate(truth, lo, hi, rng).tolist()

    shapes = {"x": [len(blocks["x"])], "range": [2], **({"w": [len(blocks["w"])]} if "w" in blocks else {})}
    return Binding(value, dict(blocks), shapes, magnitude, generator, None, ("plug-in",), "numpy-pcg64", None,
                   {"tool": "adapters/unbinned-fit/assets/unbinned_fit.py nll"}), params


def register_model_spec_adapter() -> bool:
    """Register the unbinned-gauss-exp adapter when the plugin's core is importable; idempotent."""
    try:
        from core.stats.model_spec import register_adapter
    except ImportError:  # copied outside the plugin
        return False
    register_adapter(MODEL_SPEC_ID, _model_spec_factory)
    return True


register_model_spec_adapter()


if __name__ == "__main__":
    import sys as _sys
    try:
        sys.exit(main())
    except OSError as _exc:  # a missing or unreadable input: one line, no traceback
        print(f"unbinned_fit.py: error: {_exc}", file=_sys.stderr)
        raise SystemExit(2)
