"""Closure gate C5 of the trigger-selection examples (docs/dev/trigger-selection/registrations.md, section C5).

Three clauses on R replicas of B bins, each with a false-fail near 0.1 %: the mean pull, the distribution of the per-replica chi-square,
and the coverage of the reported 68.27 % intervals (one-sided). Pulls use the sigma of the generating model, never one estimated from the
replica. Bins that share events need an ensemble of at least 2000 further replicas from the truth, which gives all three references."""
from __future__ import annotations

import numpy as np
from scipy import stats

Z_BIAS = 3.29                 # two-sided 0.1 %
P_SHAPE = 1e-3
COVERAGE = 0.6827
MINIMUM_ENSEMBLE = 2000


def clopper_pearson(passed, total, level: float = COVERAGE) -> tuple[np.ndarray, np.ndarray]:
    k, n = np.broadcast_arrays(np.asarray(passed, float), np.asarray(total, float))
    tail = (1.0 - level) / 2.0
    with np.errstate(invalid="ignore"):
        low = np.where(k == 0, 0.0, stats.beta.ppf(tail, k, n - k + 1))
        high = np.where(k == n, 1.0, stats.beta.ppf(1.0 - tail, k + 1, n - k))
    return low, high


def closure_gate(estimates, truth, sigma_true, low, high, *, ensemble=None, ensemble_low=None, ensemble_high=None) -> dict:
    """estimates, low, high: (replicas, bins). ensemble*: the same for the truth ensemble, given when bins are correlated."""
    x, truth, sigma = np.asarray(estimates, float), np.asarray(truth, float), np.asarray(sigma_true, float)
    low, high = np.asarray(low, float), np.asarray(high, float)
    if x.ndim != 2 or low.shape != x.shape or high.shape != x.shape:
        raise ValueError("estimates, low and high need the shape (replicas, bins)")
    if not (np.isfinite(x).all() and np.isfinite(truth).all() and np.isfinite(sigma).all() and (sigma > 0).all()):
        raise ValueError("estimates, truth and sigma_true must be finite and sigma_true positive")
    replicas, bins = x.shape
    pulls = (x - truth) / sigma
    chi2 = (pulls ** 2).sum(axis=1)
    covered = float(((low <= truth) & (truth <= high)).mean())
    if ensemble is None:
        spread = 1.0 / np.sqrt(replicas * bins)
        p_values = stats.chi2.sf(chi2, bins)
        coverage_limit = stats.binom.ppf(1e-3, replicas * bins, COVERAGE) / (replicas * bins)
    else:
        e, e_low, e_high = (np.asarray(a, float) for a in (ensemble, ensemble_low, ensemble_high))
        if len(e) < MINIMUM_ENSEMBLE or e.shape[1] != bins or e_low.shape != e.shape or e_high.shape != e.shape:
            raise ValueError(f"the ensemble needs at least {MINIMUM_ENSEMBLE} replicas of the same bins, with their intervals")
        e_pulls = (e - truth) / sigma
        spread = e_pulls.mean(axis=1).std(ddof=1) / np.sqrt(replicas)
        reference = np.sort((e_pulls ** 2).sum(axis=1))
        p_values = (len(e) - np.searchsorted(reference, chi2, side="left") + 1.0) / (len(e) + 1.0)
        per_replica = ((e_low <= truth) & (truth <= e_high)).mean(axis=1)
        coverage_limit = COVERAGE - 3.09 * per_replica.std(ddof=1) / np.sqrt(replicas)
    mean_pull, p_shape = float(pulls.mean()), float(stats.kstest(p_values, "uniform").pvalue)
    clauses = {"bias": bool(abs(mean_pull) <= Z_BIAS * spread), "shape": bool(p_shape > P_SHAPE), "coverage": bool(covered >= coverage_limit)}
    return {"passed": all(clauses.values()), "clauses": clauses, "mean_pull": mean_pull, "mean_pull_limit": float(Z_BIAS * spread),
            "shape_p": p_shape, "coverage": covered, "coverage_limit": float(coverage_limit), "replicas": replicas, "bins": bins}
