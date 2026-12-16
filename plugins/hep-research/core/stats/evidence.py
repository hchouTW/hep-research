"""Bayesian evidence: nested sampling, bridge sampling, analytic Gaussian evidence, Bayes factors (hep-statistics
INF-3). Needs NumPy. No CLI.

  prior_transform(priors)  the map from the unit hypercube to the parameters for proper priors with finite support:
      exact for a uniform prior, otherwise the inverse of the prior's CDF tabulated by the trapezoid rule on
      TABLE_POINTS (4097) equally spaced points of the support (the table is recorded, method "tabulated").
      A prior with infinite support or an improper prior is refused by the caller (an evidence needs proper priors).
  nested_sampling(loglike, transform, d, n_live, seed, n_steps, dlogz)  static nested sampling (Skilling 2004,
      Bayesian Analysis 1 (2006) 833): the worst live point is replaced by a constrained random walk in the unit
      hypercube (Gaussian steps with the covariance of the live points, a global step size tuned to an acceptance of
      0.5), started from another live point, n_steps steps (default 20 + 10 d); prior volume X_i = exp(-i / n_live);
      stops when the live points could add less than dlogz (0.01) to ln Z; the remaining live points are added.
      ln Z error sqrt(H / n_live), H the information (Skilling 2006). Returns ln Z, its error, H, the iteration and
      likelihood-call counts.
  bridge_sampling(log_q, draws, seed)  the iterative bridge estimator of Meng and Wong (1996) with the optimal bridge
      function, as in Gronau et al. (2017, J. Math. Psych. 81, 80): the first half of every chain fits a
      multivariate normal proposal, the second half is the posterior sample (its effective size, the smallest bulk
      ESS over the parameters, enters the weights); ln Z error from the relative mean-square error of
      Fruehwirth-Schnatter (2004, Econometrics Journal 7, 143), with the autocorrelation of the posterior term taken
      from its ESS. draws (chains, n, d) come from a converged sampler (mcmc.py), independent of the nested run.
  gaussian_box_log_evidence(mean, cov, lo, hi)  ln Z of a normalized Gaussian likelihood N(theta; mean, cov) under
      uniform priors on the box [lo, hi]: -sum ln(hi - lo) + ln P(box). Exact (error function) for a diagonal cov;
      for a correlated cov only when every box edge is at least 8 marginal standard deviations from the mean (then
      ln P(box) = 0 to better than 1e-13, an error that is recorded); otherwise BayesError.
  agreement(ln_z_a, err_a, ln_z_b, err_b, z)  |a - b| <= z sqrt(err_a^2 + err_b^2): the nested-versus-bridge check.
Errors: mcmc.BayesError (reject), mcmc.SamplerError (failed).
"""
from __future__ import annotations

import math

from core.stats.mcmc import BayesError, SamplerError, _ess
from core.stats.toy_ensemble import toy_seed

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]  # optional dependency: None marks it absent

__all__ = ["TABLE_POINTS", "AGREEMENT_Z", "prior_transform", "nested_sampling", "bridge_sampling",
           "gaussian_box_log_evidence", "agreement"]

TABLE_POINTS = 4097
AGREEMENT_Z = 3.0         # [Proposal] nested-versus-bridge agreement in combined standard errors
EDGE_SIGMAS = 8.0


def _need_numpy() -> None:
    if np is None:
        raise BayesError("NumPy is required for the evidence engine")


def _ll(loglike, theta) -> float:
    try:
        v = loglike(theta)
    except (BayesError, SamplerError):
        raise
    except Exception as exc:  # noqa: BLE001 - reported, never hidden
        raise SamplerError(f"the log likelihood raised {type(exc).__name__}: {exc}") from exc
    if isinstance(v, bool) or not isinstance(v, (int, float, np.floating)):
        raise SamplerError(f"the log likelihood returned {type(v).__name__}, not a number")
    v = float(v)
    if math.isnan(v) or v == math.inf:
        raise SamplerError(f"the log likelihood is {v} at {list(theta)}")
    return v


# ------------------------------------------------------------------------------------------- prior transform
def prior_transform(priors):
    """priors: list of (kind, logpdf, (lo, hi)) with kind "uniform" or "tabulated". Returns (transform(u) -> list,
    records)."""
    _need_numpy()
    maps, records = [], []
    for kind, logpdf, (lo, hi) in priors:
        if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
            raise BayesError("an evidence needs every prior proper with a finite support [lo, hi]; truncate the "
                             "prior explicitly and record it")
        if kind == "uniform":
            maps.append(lambda u, lo=lo, hi=hi: lo + u * (hi - lo))
            records.append({"method": "exact", "support": [lo, hi]})
            continue
        grid = np.linspace(lo, hi, TABLE_POINTS)
        dens = np.array([math.exp(v) if v > -math.inf else 0.0 for v in (logpdf(float(x)) for x in grid)])
        if not np.all(np.isfinite(dens)):
            raise BayesError("the prior density is not finite on its support")
        cdf = np.concatenate([[0.0], np.cumsum(0.5 * (dens[1:] + dens[:-1]) * np.diff(grid))])
        if not cdf[-1] > 0:
            raise BayesError("the prior has no mass on its support")
        cdf /= cdf[-1]
        maps.append(lambda u, cdf=cdf, grid=grid: float(np.interp(u, cdf, grid)))
        records.append({"method": "tabulated", "points": TABLE_POINTS, "support": [lo, hi]})

    def transform(u):
        return [float(m(float(v))) for m, v in zip(maps, u)]
    return transform, records


# ------------------------------------------------------------------------------------------- nested sampling
def _walk(loglike, transform, u0, l0, lmin, chol, step, n_steps, rng):
    u, lv, acc = u0.copy(), l0, 0
    d = u.size
    for _ in range(n_steps):
        prop = u + step * (chol @ rng.standard_normal(d))
        if np.any(prop < 0.0) or np.any(prop > 1.0):
            continue
        lp = _ll(loglike, transform(prop))
        if lp > lmin:
            u, lv = prop, lp
            acc += 1
    return u, lv, acc


def _live_chol(u):
    d = u.shape[1]
    cov = np.atleast_2d(np.cov(u, rowvar=False)) if u.shape[0] > d else np.eye(d) / 12.0
    s = float(np.max(np.diag(cov)))
    try:
        return np.linalg.cholesky(cov + 1e-12 * max(s, 1e-300) * np.eye(d))
    except np.linalg.LinAlgError:
        return np.diag(np.sqrt(np.maximum(np.diag(cov), 1e-300)))


def nested_sampling(loglike, transform, d: int, *, n_live: int = 400, seed: int, n_steps: int | None = None,
                    dlogz: float = 0.01, max_iter: int = 2_000_000) -> dict:
    """Static nested sampling; see the module docstring. loglike(theta list) -> ln L (may be -inf)."""
    _need_numpy()
    if d < 1 or n_live < d + 2 or n_live < 10:
        raise BayesError("nested sampling needs d >= 1 and at least max(10, d + 2) live points")
    if not dlogz > 0:
        raise BayesError("dlogz must be > 0")
    n_steps = 20 + 10 * d if n_steps is None else int(n_steps)
    if n_steps < 1:
        raise BayesError("n_steps must be >= 1")
    rng = np.random.default_rng(toy_seed(seed, 0))
    u = rng.random((n_live, d))
    logl = np.array([_ll(loglike, transform(r)) for r in u])
    calls = n_live
    logz, h, log_x = -math.inf, 0.0, 0.0
    log_shrink = math.log(-math.expm1(-1.0 / n_live))     # ln(1 - e^(-1/N))
    step, chol, it = 0.5, _live_chol(u), 0
    refresh = max(1, n_live // 10)

    def add(lw, lval):
        nonlocal logz, h
        logz_next = np.logaddexp(logz, lw)
        if lw == -math.inf:
            return
        t1 = math.exp(lw - logz_next) * lval
        t2 = math.exp(logz - logz_next) * (h + logz) if logz > -math.inf else 0.0
        h = t1 + t2 - logz_next
        logz = float(logz_next)

    while True:
        if it >= max_iter:
            raise SamplerError(f"nested sampling did not terminate within {max_iter} iterations")
        worst = int(np.argmin(logl))
        lmin = float(logl[worst])
        add(log_x + log_shrink + lmin, lmin)
        log_x -= 1.0 / n_live
        it += 1
        lmax = float(np.max(logl))
        if logz > -math.inf and np.logaddexp(logz, lmax + log_x) - logz < dlogz:
            break
        if it % refresh == 0:
            chol = _live_chol(u)
        others = [k for k in range(n_live) if k != worst and logl[k] > lmin]
        if not others:
            raise SamplerError("every live point has the same likelihood: the likelihood is flat on a plateau and "
                               "nested sampling cannot shrink the prior volume")
        j = others[int(rng.integers(len(others)))]
        nu, nl, acc = _walk(loglike, transform, u[j], float(logl[j]), lmin, chol, step, n_steps, rng)
        calls += n_steps
        step *= math.exp(acc / n_steps - 0.5)
        step = min(max(step, 1e-6), 2.0)
        u[worst], logl[worst] = nu, nl
    # the remaining live points share the last volume
    for lv in sorted(logl):
        add(log_x - math.log(n_live) + float(lv), float(lv))
    h = max(h, 0.0)
    return {"ln_z": logz, "ln_z_error": math.sqrt(h / n_live), "information": h, "iterations": it,
            "likelihood_calls": calls, "n_live": n_live, "n_steps": n_steps, "dlogz": dlogz,
            "method": "static nested sampling (Skilling 2006), constrained random walk in the unit hypercube"}


# ------------------------------------------------------------------------------------------- bridge sampling
def _logmeanexp(v):
    m = float(np.max(v))
    if m == -math.inf:
        return -math.inf
    return m + math.log(float(np.mean(np.exp(v - m))))


def bridge_sampling(log_q, draws, seed: int, *, tol: float = 1e-10, max_iter: int = 1000) -> dict:
    """Bridge-sampling ln Z of the unnormalized log posterior log_q(theta list); draws (chains, n, d) from a converged
    sampler. See the module docstring."""
    _need_numpy()
    draws = np.asarray(draws, float)
    if draws.ndim != 3 or draws.shape[1] < 100:
        raise BayesError("bridge sampling needs draws (chains, n >= 100, d)")
    c, n, d = draws.shape
    half = n // 2
    fit = draws[:, :half].reshape(-1, d)
    post = draws[:, half:2 * half]
    mean = fit.mean(axis=0)
    cov = np.atleast_2d(np.cov(fit, rowvar=False))
    try:
        chol = np.linalg.cholesky(cov)
    except np.linalg.LinAlgError:
        raise SamplerError("the posterior draws have a singular covariance: no normal proposal") from None
    logdet = 2.0 * float(np.sum(np.log(np.diag(chol))))
    inv = np.linalg.inv(chol)

    def log_g(x):
        z = inv @ (x - mean)
        return -0.5 * float(z @ z) - 0.5 * logdet - 0.5 * d * math.log(2 * math.pi)

    flat = post.reshape(-1, d)
    n1 = flat.shape[0]
    rng = np.random.default_rng(toy_seed(seed, 1))
    prop = mean + rng.standard_normal((n1, d)) @ chol.T
    q1 = np.array([float(log_q(x.tolist())) for x in flat])
    if not np.all(np.isfinite(q1)):
        raise SamplerError("the log posterior is not finite at a posterior draw")
    q2 = np.array([float(log_q(x.tolist())) for x in prop])
    if np.any(np.isnan(q2)):
        raise SamplerError("the log posterior is NaN at a proposal draw")
    g1 = np.array([log_g(x) for x in flat])
    g2 = np.array([log_g(x) for x in prop])
    l1, l2 = q1 - g1, q2 - g2
    ess1 = min(_ess(post[:, :, k]) for k in range(d))
    ess1 = min(float(ess1), float(n1)) if math.isfinite(ess1) and ess1 > 0 else float(n1)
    n2 = float(n1)
    s1, s2 = ess1 / (ess1 + n2), n2 / (ess1 + n2)
    lstar = float(np.median(l1))
    a1, a2 = l1 - lstar, l2 - lstar
    r, converged = 0.0, False
    for _ in range(max_iter):
        num = _logmeanexp(a2 - np.logaddexp(math.log(s1) + a2, math.log(s2) + r))
        den = _logmeanexp(-np.logaddexp(math.log(s1) + a1, math.log(s2) + r))
        r_next = num - den
        if abs(r_next - r) < tol:
            r, converged = r_next, True
            break
        r = r_next
    if not converged:
        raise SamplerError(f"the bridge iteration did not converge in {max_iter} iterations")
    ln_z = r + lstar
    # relative mean-square error (Fruehwirth-Schnatter 2004)
    f1 = np.exp(g1 - np.logaddexp(math.log(s1) + q1 - ln_z, math.log(s2) + g1))
    f2 = np.exp(q2 - ln_z - np.logaddexp(math.log(s1) + q2 - ln_z, math.log(s2) + g2))
    ess_f1 = _ess(f1.reshape(c, half)) if np.std(f1) > 0 else float(n1)
    ess_f1 = float(ess_f1) if math.isfinite(ess_f1) and ess_f1 > 0 else float(n1)
    m1, m2 = float(np.mean(f1)), float(np.mean(f2))
    re2 = (float(np.var(f2)) / (n2 * m2 * m2) if m2 > 0 else math.inf) + \
        (float(np.var(f1)) / (ess_f1 * m1 * m1) if m1 > 0 else math.inf)
    return {"ln_z": float(ln_z), "ln_z_error": math.sqrt(re2), "posterior_draws": n1, "posterior_ess": ess1,
            "proposal_draws": int(n2), "method": "iterative bridge sampling (Meng and Wong 1996; Gronau et al. 2017), "
                                                 "normal proposal fitted to the first half of each chain"}


# ------------------------------------------------------------------------------------------- analytic and checks
def gaussian_box_log_evidence(mean, cov, lo, hi) -> dict:
    """ln Z of N(theta; mean, cov) under uniform priors on [lo, hi]; see the module docstring."""
    _need_numpy()
    mean, cov = np.asarray(mean, float).ravel(), np.atleast_2d(np.asarray(cov, float))
    lo, hi = np.asarray(lo, float).ravel(), np.asarray(hi, float).ravel()
    d = mean.size
    if cov.shape != (d, d) or lo.shape != (d,) or hi.shape != (d,) or np.any(hi <= lo):
        raise BayesError("mean, cov, lo, hi need matching shapes and lo < hi")
    sig = np.sqrt(np.diag(cov))
    log_v = float(np.sum(np.log(hi - lo)))
    if np.allclose(cov, np.diag(np.diag(cov)), rtol=0, atol=0):
        p = [0.5 * (math.erf((h - m) / (s * math.sqrt(2))) - math.erf((l - m) / (s * math.sqrt(2))))
             for m, s, l, h in zip(mean, sig, lo, hi)]
        return {"ln_z": -log_v + float(sum(math.log(x) for x in p)), "error_bound": 0.0, "method": "exact (erf)"}
    edge = float(np.min(np.minimum(mean - lo, hi - mean) / sig))
    if edge < EDGE_SIGMAS:
        raise BayesError(f"a correlated Gaussian needs every box edge >= {EDGE_SIGMAS} standard deviations from the "
                         f"mean (nearest {edge:.3g})")
    bound = d * math.erfc(EDGE_SIGMAS / math.sqrt(2))
    return {"ln_z": -log_v, "error_bound": bound, "method": f"box edges >= {EDGE_SIGMAS} sigma: ln P(box) = 0 within "
                                                            "the error bound"}


def agreement(ln_z_a: float, err_a: float, ln_z_b: float, err_b: float, z: float = AGREEMENT_Z) -> dict:
    comb = math.hypot(err_a, err_b)
    diff = ln_z_a - ln_z_b
    return {"difference": diff, "combined_error": comb, "z": z,
            "agree": bool(math.isfinite(diff) and math.isfinite(comb) and abs(diff) <= z * comb)}
