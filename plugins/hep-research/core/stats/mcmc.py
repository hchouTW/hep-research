"""General Bayesian sampling engine and MCMC convergence diagnostics (hep-statistics INF-3). Needs NumPy. No CLI.

Diagnostics (Vehtari, Gelman, Simpson, Carpenter, Buerkner 2021, Bayesian Analysis 16, doi:10.1214/20-BA1221), moved
unchanged from bayes_diagnostics.py, which re-exports them under the same names: rank-normalized split R-hat (the
larger of the bulk and the folded version), bulk ESS, tail ESS (the smaller ESS of the 5% and 95% quantile
indicators) and the Monte Carlo standard error (MCSE) of quantiles. diagnose_param(x (chains, draws), quantiles) and
classify(result, rhat_max, min_ess_per_chain) keep the behaviour of bayes_diagnostics.py diagnose.

Sampler (the general version of the two domain-bound random-walk Metropolis samplers of the plugin, the posterior of
propagation_fit.py and metropolis_posterior of core/simcal/interval.py):
  metropolis_chain(logp, x0, n, seed, burn=, scales=, cov=)  one chain of n kept draws after burn (default n) burn-in
      draws; Gaussian proposal (2.38^2 / d) x cov (cov from scales^2 on the diagonal when not given); during burn-in
      only, the proposal covariance is re-estimated from the chain every 100 steps and a global scale is tuned to
      the acceptance 0.234 (0.44 in one dimension); after burn-in the kernel is fixed, so the kept draws are a valid
      Markov chain. A proposal with log density -inf (outside the support) is rejected.
  random_walk_metropolis(logp, x, lp, steps, rng, propose, keep_from=, inside=)  the fixed-kernel random-walk
      Metropolis loop shared by the three domain-bound samplers (hep-statistics R5b): propagation_fit.py
      run_posterior, metropolis_posterior of core/simcal/interval.py and bayes_diagnostics.py demo_sampler. One step
      draws y = propose(x, rng); when inside is given and inside(y) is false, y is rejected without evaluating logp
      or drawing u; otherwise y is accepted when log(u) < logp(y) - lp, u = rng.random(). The state after every step
      from keep_from on is kept (arrays copied). Neither the kernel nor the caller's density is checked or wrapped,
      and the random numbers are drawn in the callers' former order, so their outputs are unchanged bit for bit for
      burn_fraction in [0, 1) (propagation_fit.py; demo_sampler's burn >= 0) (golden tests in
      tests/core/test_mcmc_shared_kernel.py). A negative burn-in is not checked by the callers: before R5b it gave a
      silently padded posterior (propagation_fit.py) or uninitialized draws (demo_sampler); now it raises ValueError.
  core_metropolis(logp, x0, n, seed, params)  the R8 sampler interface of the built-in component core-metropolis
      (extension_points.py point sampler-optimizer); params: burn, scales, cov.
  sample_chains(logp, x0, n, chains=, seed=, sample=, scales=)  several chains from dispersed starts (x0 + scales z,
      redrawn until the log density is finite); chain c uses the seed toy_ensemble.toy_seed(seed, c), so a run is
      reproducible and independent of the chain count; sample is any R8 sampler (Selection.sample), default
      core_metropolis. Returns an array (chains, n, d).
Engine:
  posterior(log_likelihood, priors, names, x0, ctx, ...)  log posterior = sum of log priors + log likelihood;
      samples, checks the convergence conditions through the applicability Context ctx of the calling operation
      (conditions chains-min, draws-min, rhat-max, ess-bulk-min, ess-tail-min, quantile-mcse; on_fail fail for the
      convergence ones, so an unconverged posterior is failed, exit 1), reports every quantile with its MCSE, and the
      prior-sensitivity report (importance reweighting of the draws to alternative priors) when alternatives are
      given. The caller fulfils the R8 prior-sensitivity obligation with prior_sensitivity()'s outcome.
  prior_sensitivity(flat_draws, names, base, alternatives, quantiles)  quantile shifts and weight ESS per alternative
      prior; an alternative is representable when its weight ESS is at least 10% [Proposal] of the draws and its
      support lies inside the base prior's support; otherwise the answer is a rerun with that prior.
Errors: BayesError (unusable input: reject, exit 2); SamplerError (the sampler or the density failed: failed, exit 1).
"""
from __future__ import annotations

import math

from core.stats.tail_estimation import beta_ppf
from core.stats.toy_ensemble import toy_seed

try:
    import numpy as np
except ImportError:  # pragma: no cover - the engine needs NumPy; importing the module does not
    np = None  # type: ignore[assignment]  # optional dependency: None marks it absent

__all__ = ["MIN_CHAINS", "MIN_DRAWS", "RECOMMENDED_CHAINS", "RHAT_MAX", "ESS_MIN", "MIN_ESS_FRACTION", "BayesError",
           "SamplerError", "diagnose_param", "classify", "weighted_quantile", "metropolis_chain", "random_walk_metropolis",
           "core_metropolis",
           "sample_chains", "summarize", "posterior", "prior_sensitivity"]

RHAT_MAX = 1.01            # [Proposal] rank-normalized split R-hat limit (spec INF-3); applicability rhat-max
ESS_MIN = 400              # [Proposal] bulk and tail ESS floor (spec INF-3); applicability ess-bulk-min, ess-tail-min
MIN_ESS_FRACTION = 0.10    # [Proposal] weight-ESS fraction below which a reweighted prior needs a rerun
_ADAPT_EVERY = 100


class BayesError(ValueError):
    """Unusable input for the Bayesian engine (reject, exit 2)."""


class SamplerError(RuntimeError):
    """The log density or the sampler failed during the run (failed, exit 1)."""


MIN_CHAINS, MIN_DRAWS, RECOMMENDED_CHAINS = 2, 50, 4


# ---------------------------------------------------------------- diagnostics (Vehtari et al. 2021)
def _normal_quantile(p):
    """Inverse standard normal CDF (Acklam's rational approximation refined by one Newton step)."""
    p = np.asarray(p, float)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01,
         -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    q = np.empty_like(p)
    lo, hi = p < 0.02425, p > 1 - 0.02425
    mid = ~(lo | hi)
    r = p[mid] - 0.5
    s = r * r
    q[mid] = (((((a[0] * s + a[1]) * s + a[2]) * s + a[3]) * s + a[4]) * s + a[5]) * r / \
             (((((b[0] * s + b[1]) * s + b[2]) * s + b[3]) * s + b[4]) * s + 1)
    for mask, sign, pp in ((lo, 1, p[lo]), (hi, -1, 1 - p[hi])):
        t = np.sqrt(-2 * np.log(pp))
        q[mask] = sign * (((((c[0] * t + c[1]) * t + c[2]) * t + c[3]) * t + c[4]) * t + c[5]) / \
            ((((d[0] * t + d[1]) * t + d[2]) * t + d[3]) * t + 1)
    erfc = np.vectorize(math.erfc)
    e = 0.5 * erfc(-q / math.sqrt(2)) - p
    return q - e * math.sqrt(2 * math.pi) * np.exp(q * q / 2)


def _rank_normalize(x):
    flat = x.ravel()
    order = flat.argsort(kind="mergesort")
    ranks = np.empty(flat.size)
    ranks[order] = np.arange(1, flat.size + 1)
    # average ranks over ties
    _, inv, counts = np.unique(flat, return_inverse=True, return_counts=True)
    sums = np.bincount(inv, weights=ranks)
    ranks = (sums / counts)[inv]
    return _normal_quantile((ranks - 3 / 8) / (flat.size + 1 / 4)).reshape(x.shape)


def _split(x):
    n = x.shape[1] // 2
    return np.concatenate([x[:, :n], x[:, x.shape[1] - n:]], axis=0)


def _rhat(x):
    m, n = x.shape
    w = x.var(axis=1, ddof=1).mean()
    b = n * x.mean(axis=1).var(ddof=1)
    if w <= 0:
        return math.inf if b > 0 else float("nan")   # constant chains: R-hat is undefined, never 1.0
    return math.sqrt(((n - 1) / n * w + b / n) / w)


def _autocov(chain):
    n = chain.size
    f = np.fft.rfft(chain - chain.mean(), n=2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n] / n
    return ac


def _ess(x):
    """ESS of chains x (m, n): Geyer's initial positive sequence, the improved last term and the initial monotone
    sequence by pair averaging, as in Vehtari et al. (2021) and Stan (and ArviZ 0.23, checked to 1e-9 by the
    ArviZ oracle test of bayes_diagnostics.py, test_bayes_arviz_oracle)."""
    m, n = x.shape
    if n < 4:
        return float("nan")
    acov = np.array([_autocov(c) for c in x])
    mean_var = acov[:, 0].mean() * n / (n - 1)
    var_plus = mean_var * (n - 1) / n + (x.mean(axis=1).var(ddof=1) if m > 1 else 0.0)
    if var_plus <= 0:
        return float("nan")
    rho = np.zeros(n)
    rho_even, rho[0] = 1.0, 1.0
    rho_odd = 1.0 - (mean_var - acov[:, 1].mean()) / var_plus
    rho[1] = rho_odd
    t = 1
    while t < n - 3 and rho_even + rho_odd > 0.0:
        rho_even = 1.0 - (mean_var - acov[:, t + 1].mean()) / var_plus
        rho_odd = 1.0 - (mean_var - acov[:, t + 2].mean()) / var_plus
        if rho_even + rho_odd >= 0:
            rho[t + 1], rho[t + 2] = rho_even, rho_odd
        t += 2
    max_t = t - 2
    if rho_even > 0:
        rho[max_t + 1] = rho_even
    t = 1
    while t <= max_t - 2:
        if rho[t + 1] + rho[t + 2] > rho[t - 1] + rho[t]:
            rho[t + 1] = rho[t + 2] = (rho[t - 1] + rho[t]) / 2.0
        t += 2
    tau = -1.0 + 2.0 * rho[: max_t + 1].sum() + rho[max_t + 1: max_t + 2].sum()
    tau = max(tau, 1 / math.log10(m * n))
    return m * n / tau




def _beta_ppf(q, a, b):
    return beta_ppf(q, a, b)


def diagnose_param(x, quantiles=(0.05, 0.5, 0.95)):
    x = np.asarray(x, float)
    m, n = x.shape
    flags = []
    if m < RECOMMENDED_CHAINS:
        flags.append(f"{m} chain(s): at least {RECOMMENDED_CHAINS} are recommended")
    if m < MIN_CHAINS or n < MIN_DRAWS:
        return {"chains": m, "draws_per_chain": n, "status": "incomplete",
                "flags": flags + [f"needs >= {MIN_CHAINS} chains and >= {MIN_DRAWS} draws per chain"]}
    if not np.all(np.isfinite(x)):
        return {"chains": m, "draws_per_chain": n, "status": "incomplete", "flags": flags + ["non-finite draws"]}
    if np.any(x.std(axis=1) == 0):
        const = int(np.sum(x.std(axis=1) == 0))
        return {"chains": m, "draws_per_chain": n, "rhat": float("nan"), "ess_bulk": float("nan"), "ess_tail": float("nan"),
                "quantiles": {}, "constant_chains": const,
                "flags": flags + [f"{const} chain(s) never move: the diagnostics are undefined and say nothing about "
                                  "convergence (a stuck sampler, a fixed parameter or a bug)"]}
    xs = _split(x)
    z = _rank_normalize(xs)
    folded = _rank_normalize(np.abs(xs - np.median(xs)))
    rhat = max(_rhat(z), _rhat(folded))
    ess_bulk = _ess(z)
    q05, q95 = np.quantile(x, [0.05, 0.95])
    ess_tail = min(_ess(_split((x <= q05).astype(float))), _ess(_split((x >= q95).astype(float))))
    out_q = {}
    for p in quantiles:
        ind = _split((x <= np.quantile(x, p)).astype(float))
        e = _ess(ind)
        se_p = math.sqrt(p * (1 - p) / e) if e and e > 0 else float("nan")
        if not math.isfinite(se_p):
            out_q[str(p)] = {"value": float(np.quantile(x, p)), "mcse": None, "ess": None,
                             "note": "undefined: the quantile indicator is constant (ties or a degenerate quantile)"}
            flags.append(f"MCSE of the {p} quantile is undefined (ties or a degenerate quantile)")
            continue
        # Vehtari et al. (2021): the MCSE of a quantile from the Beta(e p + 1, e (1 - p) + 1) interval of its rank
        srt = np.sort(x.ravel())
        lo_q, hi_q = (_beta_ppf(c, e * p + 1, e * (1 - p) + 1) * srt.size - 1 for c in (0.15865525393145707, 0.8413447460685429))
        th1 = srt[int(math.floor(max(lo_q, 0.0)))]
        th2 = srt[int(math.ceil(min(hi_q, srt.size - 1)))]
        out_q[str(p)] = {"value": float(np.quantile(x, p)), "mcse": float((th2 - th1) / 2), "ess": float(e)}
    return {"chains": m, "draws_per_chain": n, "rhat": float(rhat), "ess_bulk": float(ess_bulk),
            "ess_tail": float(ess_tail), "quantiles": out_q, "flags": flags}


def classify(res, rhat_max=1.01, min_ess_per_chain=100):
    if res.get("status") == "incomplete":
        return "incomplete"
    need = min_ess_per_chain * res["chains"]
    finite = all(math.isfinite(res[k]) for k in ("rhat", "ess_bulk", "ess_tail"))
    ok = finite and res["rhat"] < rhat_max and res["ess_bulk"] >= need and res["ess_tail"] >= need
    if not ok:
        res["flags"].append(f"converged requires R-hat < {rhat_max} and bulk and tail ESS >= {need}")
    return "converged" if ok else "not-converged"



def weighted_quantile(x, w, p):
    o = np.argsort(x)
    cw = np.cumsum(w[o])
    cw /= cw[-1]
    return float(np.interp(p, cw, x[o]))



# ---------------------------------------------------------------- sampler
def _need_numpy() -> None:
    if np is None:
        raise BayesError("NumPy is required for the Bayesian engine")


def _eval(logp, x) -> float:
    try:
        v = logp(x.tolist())
    except (BayesError, SamplerError):
        raise
    except Exception as exc:  # noqa: BLE001 - a density's failure is reported, never hidden
        raise SamplerError(f"the log density raised {type(exc).__name__}: {exc}") from exc
    if isinstance(v, bool) or not isinstance(v, (int, float, np.floating)):
        raise SamplerError(f"the log density returned {type(v).__name__}, not a number")
    v = float(v)
    if math.isnan(v) or v == math.inf:
        raise SamplerError(f"the log density is {v} at {x.tolist()}")
    return v


def _cholesky(cov):
    cov = np.asarray(cov, float)
    cov = 0.5 * (cov + cov.T)
    scale = float(np.max(np.abs(np.diag(cov)))) if cov.size else 0.0
    if not (math.isfinite(scale) and scale > 0):
        return None
    try:
        return np.linalg.cholesky(cov + 1e-12 * scale * np.eye(cov.shape[0]))
    except np.linalg.LinAlgError:
        return None


def metropolis_chain(logp, x0, n: int, seed: int, *, burn: int | None = None, scales=None, cov=None,
                     adapt: bool = True):
    """One random-walk Metropolis chain: (draws (n, d), info). See the module docstring."""
    _need_numpy()
    x = np.asarray(x0, float).ravel()
    d = x.size
    if d < 1 or n < 1:
        raise BayesError("a chain needs at least one parameter and one draw")
    burn = n if burn is None else int(burn)
    if burn < 0:
        raise BayesError("burn must be >= 0")
    if cov is not None:
        base = np.asarray(cov, float)
        if base.shape != (d, d):
            raise BayesError(f"cov must be {d} x {d}")
    else:
        s = np.ones(d) if scales is None else np.asarray(scales, float).ravel()
        if s.shape != (d,) or not np.all(np.isfinite(s)) or np.any(s <= 0):
            raise BayesError("scales must be positive, one per parameter")
        base = np.diag(s * s)
    chol = _cholesky((2.38 ** 2 / d) * base)
    if chol is None:
        raise BayesError("the proposal covariance is not positive definite")
    rng = np.random.default_rng(seed)
    lp = _eval(logp, x)
    if lp == -math.inf:
        raise BayesError(f"the start point {x.tolist()} has zero posterior density")
    target = 0.44 if d == 1 else 0.234
    log_lam = 0.0
    hist: list = []
    out = np.empty((n, d))
    accepted = 0
    for i in range(burn + n):
        prop = x + math.exp(log_lam) * (chol @ rng.standard_normal(d))
        lq = _eval(logp, prop)
        log_a = lq - lp if lq > -math.inf else -math.inf
        u = rng.random()
        ok = log_a >= 0 or (log_a > -math.inf and math.log(u) < log_a)
        if ok:
            x, lp = prop, lq
        if i < burn:
            if adapt:
                alpha = 1.0 if log_a >= 0 else (math.exp(log_a) if log_a > -math.inf else 0.0)
                log_lam = min(10.0, max(-10.0, log_lam + (alpha - target) * (i + 1) ** -0.6))
                hist.append(x.copy())
                if (i + 1) % _ADAPT_EVERY == 0 and len(hist) >= 2 * _ADAPT_EVERY:
                    recent = np.asarray(hist[len(hist) // 2:])
                    refit = _cholesky((2.38 ** 2 / d) * np.atleast_2d(np.cov(recent, rowvar=False)))
                    if refit is not None:
                        chol = refit
        else:
            out[i - burn] = x
            accepted += ok
    return out, {"acceptance": accepted / n, "burn": burn, "proposal_scale": math.exp(log_lam), "adapted": adapt}


def random_walk_metropolis(logp, x, lp, steps: int, rng, propose, *, keep_from: int = 0, inside=None) -> dict:
    """Fixed-kernel random-walk Metropolis from state x with log density lp (see the module docstring). Returns
    {kept: [state after step s for s >= keep_from], x, lp (the final state), accepted, outside}."""
    kept: list = []
    accepted = outside = 0
    for s in range(steps):
        y = propose(x, rng)
        if inside is not None and not inside(y):
            outside += 1
        else:
            ly = logp(y)
            if math.log(rng.random()) < ly - lp:
                x, lp = y, ly
                accepted += 1
        if s >= keep_from:
            kept.append(x.copy() if hasattr(x, "copy") else x)
    return {"kept": kept, "x": x, "lp": lp, "accepted": accepted, "outside": outside}


def core_metropolis(logp, x0, n, seed, params):
    """R8 sampler interface: n draws of one chain (lists of floats)."""
    draws, _ = metropolis_chain(logp, x0, int(n), int(seed), burn=params.get("burn"), scales=params.get("scales"),
                                cov=params.get("cov"), adapt=params.get("adapt", True))
    return draws.tolist()


def sample_chains(logp, x0, n: int, *, chains: int = 4, seed: int, sample=None, scales=None, burn: int | None = None,
                  max_start_tries: int = 100):
    """Draws (chains, n, d) from dispersed starts; see the module docstring. Returns (draws, info)."""
    _need_numpy()
    x0 = np.asarray(x0, float).ravel()
    d = x0.size
    s = np.ones(d) if scales is None else np.asarray(scales, float).ravel()
    if s.shape != (d,) or not np.all(np.isfinite(s)) or np.any(s <= 0):
        raise BayesError("scales must be positive, one per parameter")
    if chains < 1:
        raise BayesError("chains must be >= 1")
    rng = np.random.default_rng(toy_seed(seed, 1 << 20))
    starts, dispersed = [], True
    for _ in range(chains):
        for _try in range(max_start_tries):
            cand = x0 + s * rng.standard_normal(d)
            if _eval(logp, cand) > -math.inf:
                break
        else:
            cand, dispersed = x0.copy(), False
        starts.append(cand)
    out = np.empty((chains, n, d))
    infos = []
    for c, st in enumerate(starts):
        cs = toy_seed(seed, c)
        if sample is None:
            dr, info = metropolis_chain(logp, st, n, cs, burn=burn, scales=s)
            infos.append(info)
        else:
            raw = sample(logp, st.tolist(), n, cs)
            try:
                dr = np.asarray([[float(v) for v in (r if isinstance(r, (list, tuple)) else [r])] for r in raw])
            except (TypeError, ValueError) as exc:
                raise SamplerError(f"the sampler returned draws that are not numbers: {exc}") from None
            if dr.shape != (n, d) or not np.all(np.isfinite(dr)):
                raise SamplerError(f"the sampler returned draws of shape {dr.shape}, not {(n, d)} finite numbers")
        out[c] = dr
    info = {"chains": chains, "draws_per_chain": n, "dispersed_starts": dispersed, "seed": seed,
            "chain_seeds": "toy_ensemble.toy_seed(seed, chain)"}
    if infos:
        info["acceptance"] = [round(i["acceptance"], 4) for i in infos]
        info["burn"] = infos[0]["burn"]
    if not dispersed:
        info["note"] = "no dispersed start with a finite density was found: some chains start at x0"
    return out, info


# ---------------------------------------------------------------- engine
def summarize(draws, names, quantiles) -> dict:
    """Per parameter: diagnose_param of its (chains, draws) slice."""
    return {nm: diagnose_param(draws[:, :, j], quantiles) for j, nm in enumerate(names)}


def _worst(summary: dict, key: str, fn) -> float:
    vals = []
    for r in summary.values():
        v = r.get(key)
        vals.append(v if isinstance(v, (int, float)) and math.isfinite(v) else math.nan)
    if any(math.isnan(v) for v in vals):
        return math.inf if fn is max else -math.inf
    return fn(vals)


def convergence(summary: dict, ctx, chains: int, draws: int) -> dict:
    """Check the convergence conditions of the calling operation through its applicability Context. A reject
    (too few chains or draws) raises the Context's error."""
    ctx.check("chains-min", chains)
    ctx.check("draws-min", draws)
    rhat = _worst(summary, "rhat", max)
    bulk = _worst(summary, "ess_bulk", min)
    tail = _worst(summary, "ess_tail", min)
    ctx.check("rhat-max", rhat, evidence={"value": rhat if math.isfinite(rhat) else None, "threshold": ctx.threshold(
        "rhat-max"), "op": "<=", "note": "maximum over parameters; undefined (constant chains) counts as a failure"})
    ctx.check("ess-bulk-min", bulk)
    ctx.check("ess-tail-min", tail)
    mcse_ok = all(q.get("mcse") is not None for r in summary.values() for q in (r.get("quantiles") or {}).values()) \
        and all(r.get("quantiles") for r in summary.values())
    ctx.check("quantile-mcse", mcse_ok)
    return {"rhat_max_seen": rhat if math.isfinite(rhat) else None, "ess_bulk_min_seen": bulk if math.isfinite(bulk)
            else None, "ess_tail_min_seen": tail if math.isfinite(tail) else None,
            "rhat_max": ctx.threshold("rhat-max"), "ess_bulk_min": ctx.threshold("ess-bulk-min"),
            "ess_tail_min": ctx.threshold("ess-tail-min")}


def prior_sensitivity(flat, names, base: dict, alternatives: dict, quantiles, min_ess_fraction: float = MIN_ESS_FRACTION):
    """Importance reweighting of posterior draws flat (N, d) from the base priors {name: (logpdf, (lo, hi))} to each
    alternative {name: [(label, logpdf, (lo, hi)), ...]}; one row per alternative with the shift of every requested
    quantile of that parameter, the weight ESS and whether the reweighting represents the alternative."""
    _need_numpy()
    rows, representable = [], True
    n = flat.shape[0]
    for name, alts in alternatives.items():
        if name not in names:
            raise BayesError(f"prior sensitivity: unknown parameter {name!r}")
        j = names.index(name)
        x = flat[:, j]
        old_lp, (olo, ohi) = base[name]
        lo_old = np.array([old_lp(float(v)) for v in x])
        if not np.all(np.isfinite(lo_old)):
            raise SamplerError(f"prior sensitivity: draws of {name} lie outside its prior's support")
        for label, new_lp, (nlo, nhi) in alts:
            lw = np.array([new_lp(float(v)) for v in x]) - lo_old
            finite = np.isfinite(lw)
            w = np.zeros(n)
            if finite.any():
                w[finite] = np.exp(lw[finite] - lw[finite].max())
            ess = float(w.sum() ** 2 / np.sum(w * w)) if w.sum() > 0 else 0.0
            row = {"parameter": name, "alternative": label, "weight_ess": ess, "weight_ess_fraction": ess / n,
                   "quantiles": {}}
            if w.sum() > 0:
                for p in quantiles:
                    old_q = float(np.quantile(x, p))
                    new_q = weighted_quantile(x, w, p)
                    row["quantiles"][str(p)] = {"base": old_q, "alternative": new_q, "shift": new_q - old_q}
            problems = []
            if ess < min_ess_fraction * n:
                problems.append(f"weight ESS {ess:.1f} is below {min_ess_fraction:.0%} of the draws")
            if nlo < olo or nhi > ohi:
                problems.append("the alternative prior has support where the base prior has none")
            row["representable"] = not problems
            if problems:
                row["reason"] = "; ".join(problems) + ": rerun the sampler with this prior, do not reweight"
                representable = False
            rows.append(row)
    return {"method": "importance reweighting of the posterior draws to each alternative prior",
            "min_ess_fraction": min_ess_fraction, "alternatives": rows, "representable": representable}


def posterior(log_likelihood, priors: dict, names, x0, ctx, *, draws: int, chains: int, seed: int, quantiles,
              sample=None, scales=None, burn: int | None = None, alternatives: dict | None = None) -> dict:
    """Sample the posterior and summarize it; see the module docstring. priors: {name: (logpdf, (lo, hi))} for every
    name. Returns a dict with draws (the array), summary, convergence, sampler info and, with alternatives, the
    prior-sensitivity report. The Context ctx collects the ledger; the caller calls ctx.finish."""
    _need_numpy()
    names = list(names)
    missing = [n for n in names if n not in priors]
    if missing:
        raise BayesError(f"every parameter needs a prior: missing {missing}")
    lps = [priors[n][0] for n in names]

    def logp(theta):
        lp = 0.0
        for f, v in zip(lps, theta):
            lp += f(float(v))
            if lp == -math.inf:
                return -math.inf
        if math.isnan(lp):
            raise SamplerError("a log prior is NaN")
        ll = log_likelihood(theta)
        return lp + ll

    arr, info = sample_chains(logp, x0, draws, chains=chains, seed=seed, sample=sample, scales=scales, burn=burn)
    summ = summarize(arr, names, quantiles)
    conv = convergence(summ, ctx, chains, draws)
    out = {"draws": arr, "summary": summ, "convergence": conv, "sampler": info}
    if alternatives:
        out["prior_sensitivity"] = prior_sensitivity(arr.reshape(-1, len(names)), names,
                                                     {n: priors[n] for n in names}, alternatives, quantiles)
    return out
