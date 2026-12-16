"""Multiple-testing corrections shared across the plugin (hep-statistics TST-2). Standard library only.

One implementation of the familywise (FWER) and false-discovery-rate (FDR) procedures, used by
skills/hep-statistics/scripts/multiple_testing.py (the CLI with the applicability declarations), by the G8 Holm decision
of core/simcal/closure.py and by the per-bin levels and cross-round error control of hep-computing's
check_definitions.py. Every function takes p-values as plain floats in [0, 1] and returns results in input order.

Procedures (m tests, level alpha for the FWER, q for the FDR):
  bonferroni  reject p_i <= alpha / m; adjusted min(1, m p_i). FWER under any dependence.
  sidak       reject p_i <= 1 - (1 - alpha)^(1/m); adjusted 1 - (1 - p_i)^m. FWER exactly alpha under independence;
              valid (conservative) when P(no false rejection) >= the product of the marginals: independent tests,
              two-sided tests of jointly Gaussian statistics with any correlation (Sidak 1967), one-sided tests of
              jointly Gaussian statistics with non-negative correlations (Slepian). Not guaranteed otherwise.
  holm        step-down: sort p ascending; reject p_(i) while p_(i) <= alpha / (m - i + 1); adjusted
              max_{j<=i} min(1, (m - j + 1) p_(j)). FWER under any dependence (Holm 1979).
  bh          step-up: reject p_(1..k), k = max{i: p_(i) <= i q / m}; adjusted min_{j>=i} min(1, m p_(j) / j).
              FDR <= q m0 / m under independence or PRDS (Benjamini-Hochberg 1995, Benjamini-Yekutieli 2001).
  by          bh with q replaced by q / c(m), c(m) = sum_{k=1}^m 1/k. FDR <= q under any dependence (BY 2001).
Rejections are decided by the comparison of the step rule above (so a p-value exactly at a threshold is rejected);
adjusted p-values are reported for reading and may differ from the rule only by floating-point rounding at a
threshold. The intersection-union test (the null is the union of the component nulls: pass only when every component
rejects its null) keeps the per-test level alpha (Berger 1982); familywise_rate gives the rate of R tests each at
alpha: 1 - (1 - alpha)^R for independent tests (fresh samples), the Bonferroni bound min(1, R alpha) otherwise.
"""
from __future__ import annotations

import math

METHODS = ("bonferroni", "holm", "sidak", "bh", "by")
ERROR_RATE = {"bonferroni": "FWER", "holm": "FWER", "sidak": "FWER", "bh": "FDR", "by": "FDR"}


def _level(alpha) -> float:
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 < alpha < 1:
        raise ValueError("the level must be a number in (0, 1)")
    return float(alpha)


def _count(m) -> int:
    if isinstance(m, bool) or not isinstance(m, int) or m < 1:
        raise ValueError("the number of tests must be an integer >= 1")
    return m


def _pvalues(pvalues) -> list[float]:
    vals = list(pvalues)
    if not vals:
        raise ValueError("at least one p-value is needed")
    for p in vals:
        if isinstance(p, bool) or not isinstance(p, (int, float)) or not math.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("every p-value must be a finite number in [0, 1]")
    return [float(p) for p in vals]


def _method(method: str) -> str:
    if method not in METHODS:
        raise ValueError(f"method must be one of {', '.join(METHODS)}")
    return method


def bonferroni_level(alpha: float, m: int) -> float:
    """Per-test level alpha / m."""
    return _level(alpha) / _count(m)


def sidak_level(alpha: float, m: int) -> float:
    """Per-test level 1 - (1 - alpha)^(1/m), computed without cancellation. It is >= alpha / m; max() removes a
    last-ulp undershoot of the rounded form (alpha = 0.25, m = 1 gives 0.24999999999999997)."""
    a, m = _level(alpha), _count(m)
    return max(a / m, -math.expm1(math.log1p(-a) / m))


def intersection_union_level(alpha: float) -> float:
    """Per-test level of an intersection-union test: alpha, unchanged (Berger 1982)."""
    return _level(alpha)


def familywise_rate(alpha: float, n: int, independent: bool) -> float:
    """Probability of at least one false rejection among n tests at level alpha: 1 - (1 - alpha)^n when the tests are
    independent, else the Bonferroni bound min(1, n alpha)."""
    alpha, n = _level(alpha), _count(n)
    if independent:
        return -math.expm1(n * math.log1p(-alpha))
    return min(1.0, n * alpha)


def by_constant(m: int) -> float:
    """c(m) = sum_{k=1}^m 1/k, the Benjamini-Yekutieli factor."""
    return math.fsum(1.0 / k for k in range(1, _count(m) + 1))


def _order(vals: list[float]) -> list[int]:
    return sorted(range(len(vals)), key=vals.__getitem__)  # stable: ties keep the input order


def adjust(pvalues, method: str) -> list[float]:
    """Adjusted p-values of `method`, in input order (a test is rejected at level a when its adjusted p <= a, up to
    rounding at a threshold; reject() decides by the step rule itself)."""
    vals, method = _pvalues(pvalues), _method(method)
    m = len(vals)
    if method == "bonferroni":
        return [min(1.0, m * p) for p in vals]
    if method == "sidak":
        # 1 - (1 - p)^m >= p for m >= 1; max() removes a last-ulp undershoot of some libm builds (macOS, m = 1)
        return [1.0 if p >= 1 else max(p, -math.expm1(m * math.log1p(-p))) for p in vals]
    order = _order(vals)
    out = [0.0] * m
    if method == "holm":
        running = 0.0
        for rank, i in enumerate(order):
            running = max(running, min(1.0, (m - rank) * vals[i]))
            out[i] = running
        return out
    c = by_constant(m) if method == "by" else 1.0
    running = 1.0
    for rank in range(m - 1, -1, -1):
        i = order[rank]
        p = vals[i]  # the factor m / (rank + 1) of reject(); never below p itself (rounding)
        running = min(running, min(1.0, max(p, p * (c * (m / (rank + 1))))))
        out[i] = running
    return out


def reject(pvalues, method: str, level: float) -> list[bool]:
    """Rejections of `method` at `level` (alpha for FWER methods, q for FDR methods), in input order."""
    vals, method, level = _pvalues(pvalues), _method(method), _level(level)
    m = len(vals)
    if method == "bonferroni":
        cut = level / m
        return [p <= cut for p in vals]
    if method == "sidak":
        cut = sidak_level(level, m)
        return [p <= cut for p in vals]
    order = _order(vals)
    out = [False] * m
    if method == "holm":  # the step-down loop of the former core/simcal/closure.py holm()
        for rank, i in enumerate(order):
            if not vals[i] <= level / (m - rank):
                break
            out[i] = True
        return out
    q = level / by_constant(m) if method == "by" else level
    k = 0
    for rank, i in enumerate(order):
        if vals[i] <= q / (m / (rank + 1)):  # rank 0 gives q / m and rank m - 1 gives q exactly, as in holm
            k = rank + 1
    for i in order[:k]:
        out[i] = True
    return out


def holm(pvals: dict, alpha: float) -> dict:
    """Holm step-down over a {test: p} mapping: {test: rejected}, keyed in ascending p (ties in input order)."""
    names, vals = list(pvals), list(pvals.values())
    rej = reject(vals, "holm", alpha)
    return {names[i]: rej[i] for i in _order(_pvalues(vals))}
