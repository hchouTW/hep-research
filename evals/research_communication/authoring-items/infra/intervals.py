"""Intervals for rates near their ceiling (EV2).

The interval registered for detection D is BCa over instances. Reason: with 11 to 20 instances and D of 0.9 to 0.97 the
studentized bootstrap covers the true value in 68 to 95 % of simulated evaluations, BCa in 89 to 97 % (nominal 95 %).
When all values are equal no bootstrap says anything: the interval is flagged `degenerate` and the exact interval of the
majority-detection count stands in, if given."""
from __future__ import annotations

import math
from fractions import Fraction

import numpy as np
from scipy.stats import beta, norm


def clopper_pearson(k: int, n: int, level: float = 0.95) -> tuple:
    a = (1 - level) / 2
    return (float(beta.ppf(a, k, n - k + 1)) if k else 0.0), (float(beta.ppf(1 - a, k + 1, n - k)) if k < n else 1.0)


def bca(x: np.ndarray, rng, boot: int, level: float) -> tuple:
    n, m = len(x), x.mean()
    b = x[rng.integers(0, n, (boot, n))].mean(axis=1)
    p = ((b < m).sum() + 0.5 * (b == m).sum()) / boot
    z0 = norm.ppf(np.clip(p, 1 / boot, 1 - 1 / boot))
    d = m - (x.sum() - x) / (n - 1)
    acc = (d ** 3).sum() / (6 * (d ** 2).sum() ** 1.5)
    z = z0 + norm.ppf([(1 - level) / 2, (1 + level) / 2])
    lo, hi = np.quantile(b, norm.cdf(z0 + z / (1 - acc * z)))
    return float(np.clip(lo, 0, 1)), float(np.clip(hi, 0, 1))


def mean_interval(values, *, seed: int, boot: int = 9999, level: float = 0.95, exact: tuple | None = None) -> dict:
    """Mean of instance-level values in [0, 1] with its interval. EXACT = (k, n), the majority-detection count."""
    x = np.asarray(values, float)
    out = {"N": len(x), "mean": float(x.mean()) if len(x) else None, "low": None, "high": None, "level": level,
           "degenerate": bool(len(x) and np.ptp(x) == 0), "method": "none (N < 3)"}
    if len(x) >= 3 and not out["degenerate"]:
        out["low"], out["high"] = bca(x, np.random.default_rng(seed), boot, level)
        out["method"] = "BCa bootstrap over instances"
    elif out["degenerate"]:
        out["method"] = "none (all values equal)"
        if exact and exact[1]:
            out["low"], out["high"] = clopper_pearson(*exact, level)
            out["method"] = "Clopper-Pearson on the majority-detection count (all values equal)"
            out["exact"] = {"k": exact[0], "n": exact[1]}
    return out


def sign_flip(diffs: list) -> float | None:
    """One-sided exact p-value that the mean of DIFFS (one per paper) is below zero: the share of the 2^n sign patterns whose
    sum is at most the observed one. It asks about papers in general; a permutation within papers only asks whether any
    paper changed, and rejects too often for the mean when the change differs between papers."""
    if not diffs:
        return None
    x = [Fraction(d) for d in diffs]
    m = math.lcm(*(d.denominator for d in x))
    dist = {0: 1}
    for v in (abs(int(d * m)) for d in x):
        new = {}
        for t, k in dist.items():
            for u in (t - v, t + v):
                new[u] = new.get(u, 0) + k
        dist = new
    obs = sum(int(d * m) for d in x)
    return sum(k for t, k in dist.items() if t <= obs) / 2 ** len(x)
