"""Euler characteristic of excursion sets of a 2D scan and the Vitells-Gross expansion of its global p-value.

The global p-value of the maximum of a local test statistic q over a two-dimensional scan is approximated by the mean
Euler characteristic of the excursion set A_u = {q > u} (Vitells and Gross 2011; Adler and Taylor 2007):

  p_global(u) ~= E[phi(A_u)] = rho0(u) + N1 c1(u) + N2 c2(u),

with the Euler-characteristic densities of the declared local null:
  chi2 with s degrees of freedom (s parameters fitted freely at each point, two-sided):
      rho0 = P(chi2_s > u), c1 = e^(-u/2) u^((s-1)/2), c2 = e^(-u/2) u^((s-2)/2) (u - s + 1);
      for s = 1 this is the Vitells-Gross form P(chi2_1 > u) + e^(-u/2) (N1 + N2 sqrt(u));
  q0 (one-sided, 1/2 chi2_0 + 1/2 chi2_1): rho0 = P(chi2_1 > u) / 2, c1 = e^(-u/2), c2 = e^(-u/2) sqrt(u).
A one-sided statistic with s >= 2 (a chi-bar-square field) is not covered (covered() is False): use toys.
The s = 1 form must not be used for s >= 2: it underestimates the global p-value (the forms differ in c2).

N1 and N2 depend on the scan (its size and the correlation length of the field) and are estimated from the mean Euler
characteristic of background-only toy fields at two or more low thresholds: solved exactly for two thresholds, by
generalized least squares with the sample covariance of the per-toy Euler characteristics for more; their covariance
comes with them, and global_p() propagates it. The expansion is asymptotic in the threshold: it is meant for global
p below about 0.1. On a lattice it overestimates (the conservative direction): in the TST-5 study (Gaussian fields of
kernel width 3 grid units on a 50 x 50 grid) by about +4% to +21% over p in [1e-3, 0.1] and +8% to +12% at p = 0.1;
the cause is not established.

The Euler characteristic of a thresholded grid is computed on the cubical complex of the grid points: phi = V - E + F,
with V the points above threshold, E the pairs of neighbouring points (along either axis) both above, F the unit
squares with all four corners above. The domain is the full rectangle of the grid, boundary included (its Euler
characteristic is 1, the coefficient of rho0); a periodic or masked domain is not covered.

Importable: chi2_sf, covered, euler_terms, euler_characteristic, fit_coefficients, global_p, neighbour_correlation,
marginal_tail_deviation, approximation_tolerance, toy_check. Needs NumPy (imported when first used); chi2_sf, covered, euler_terms
and approximation_tolerance use the standard library only.
"""
from __future__ import annotations

import math
from typing import cast

LOCAL_NULLS = ("chi2", "q0", "one-sided-chi2")
TAU_LOW, TAU_HIGH = 0.20, 0.15   # allowed relative approximation error at p <= 1e-2 and at p = 0.1 (spec TST-5 example)
P_LOW, P_HIGH = 1e-2, 1e-1
CHECK_EXCEEDANCES = 10   # toy_check uses the highest level the toys resolve with at least this many exceedances
CHECK_Z = 1.959964       # z_{1-alpha/2} at alpha = 0.05 for that single run-time comparison


class EulerError(ValueError):
    """Malformed fields, thresholds or local null."""


def _np():
    import numpy
    return numpy


def local_null(spec) -> dict:
    """Validate a local-null declaration {"kind": "chi2", "dof": s} | {"kind": "q0"} | {"kind": "one-sided-chi2",
    "dof": s}; returns it normalized (q0 carries dof 1)."""
    if not isinstance(spec, dict) or spec.get("kind") not in LOCAL_NULLS:
        raise EulerError(f"local_null must be an object with kind one of {', '.join(LOCAL_NULLS)}")
    kind = spec["kind"]
    if kind == "q0":
        if spec.get("dof", 1) != 1:
            raise EulerError("q0 has one degree of freedom")
        return {"kind": "q0", "dof": 1}
    dof = spec.get("dof")
    if isinstance(dof, bool) or not isinstance(dof, int) or not 1 <= dof <= 50:
        raise EulerError("local_null.dof must be an integer in [1, 50]")
    if kind == "one-sided-chi2" and dof == 1:
        return {"kind": "q0", "dof": 1}  # the one-sided statistic with one parameter is q0
    return {"kind": kind, "dof": dof}


def covered(null: dict) -> bool:
    """chi2 fields (any s) and q0 fields have closed-form densities; one-sided fields with s >= 2 do not."""
    return null["kind"] in ("chi2", "q0")


def chi2_sf(u: float, dof: int) -> float:
    """P(chi2_dof > u) for integer dof >= 1 (closed forms; standard library only)."""
    if u <= 0:
        return 1.0
    half = u / 2.0
    if dof % 2 == 0:
        term, total = 1.0, 1.0
        for k in range(1, dof // 2):
            term *= half / k
            total += term
        return math.exp(-half) * total
    total = math.erfc(math.sqrt(half))
    term = math.sqrt(2.0 * u / math.pi) * math.exp(-half)  # k = 1 term: sqrt(2u/pi) e^(-u/2)
    for k in range(1, (dof - 1) // 2 + 1):
        if k > 1:
            term *= u / (2 * k - 1)
        total += term
    return min(1.0, total)


def euler_terms(u: float, null: dict) -> tuple[float, float, float]:
    """(rho0, c1, c2) at threshold u > 0: E[phi(A_u)] = rho0 + N1 c1 + N2 c2 for the declared local null."""
    if not u > 0:
        raise EulerError("thresholds must be positive")
    if not covered(null):
        raise EulerError(f"no Euler-characteristic densities for a {null['kind']} field with {null['dof']} degrees "
                         "of freedom (one-sided statistics with s >= 2): use toys")
    e = math.exp(-u / 2.0)
    if null["kind"] == "q0":
        return 0.5 * chi2_sf(u, 1), e, e * math.sqrt(u)
    s = null["dof"]
    return chi2_sf(u, s), e * u ** ((s - 1) / 2.0), e * u ** ((s - 2) / 2.0) * (u - s + 1)


def euler_characteristic(mask):
    """phi = V - E + F of the excursion set given as a boolean array [..., n1, n2] (leading axes: toys or thresholds);
    returns an integer array over the leading axes (a scalar for one 2D mask)."""
    np = _np()
    m = np.asarray(mask, dtype=bool)
    if m.ndim < 2 or m.shape[-1] < 2 or m.shape[-2] < 2:
        raise EulerError("the grid must have at least 2 x 2 points")
    v = m.sum(axis=(-2, -1), dtype=np.int64)
    e = (m[..., :-1, :] & m[..., 1:, :]).sum(axis=(-2, -1), dtype=np.int64) + \
        (m[..., :, :-1] & m[..., :, 1:]).sum(axis=(-2, -1), dtype=np.int64)
    f = (m[..., :-1, :-1] & m[..., 1:, :-1] & m[..., :-1, 1:] & m[..., 1:, 1:]).sum(axis=(-2, -1), dtype=np.int64)
    return v - e + f


def euler_samples(fields, thresholds):
    """Per-field Euler characteristics at each threshold: array [n_fields, n_thresholds] (fields: [n, n1, n2])."""
    np = _np()
    q = np.asarray(fields, float)
    return np.stack([euler_characteristic(q > u) for u in thresholds], axis=-1)


def fit_coefficients(ec, thresholds, null: dict) -> dict:
    """N1, N2 and their covariance from per-toy Euler characteristics ec [n_toys, k] at k >= 2 thresholds.

    Two thresholds: the exact solution of the two linear equations; more: generalized least squares with the sample
    covariance of the per-toy values (its inverse as weight). The returned "linear_map" L (2 x k) gives
    (N1, N2) = L (mean_ec - rho0), so a quantity linear in the mean Euler characteristics can be propagated per toy."""
    np = _np()
    ec = np.asarray(ec, float)
    us = [float(u) for u in thresholds]
    if ec.ndim != 2 or ec.shape[1] != len(us) or len(us) < 2:
        raise EulerError("need per-toy Euler characteristics at two or more thresholds")
    if len(set(us)) != len(us):
        raise EulerError("thresholds must be distinct")
    n = ec.shape[0]
    if n < 2:
        raise EulerError("need at least two toy fields")
    terms = [euler_terms(u, null) for u in us]
    rho0 = np.array([t[0] for t in terms])
    design = np.array([[t[1], t[2]] for t in terms])
    mean = ec.mean(axis=0)
    cov_mean = np.atleast_2d(np.cov(ec, rowvar=False, ddof=1)) / n
    if len(us) == 2:
        cond = float(np.linalg.cond(design))
        if not math.isfinite(cond) or cond > 1e12:
            raise EulerError("the two thresholds do not separate N1 and N2 (singular design)")
        lin = np.linalg.inv(design)
    else:
        try:
            w = np.linalg.inv(cov_mean)
            lin = np.linalg.solve(design.T @ w @ design, design.T @ w)
        except np.linalg.LinAlgError:
            raise EulerError("the per-toy Euler characteristics have a singular covariance: use two thresholds or "
                             "more toys") from None
    coef = lin @ (mean - rho0)
    cov = lin @ cov_mean @ lin.T
    return {"n1": float(coef[0]), "n2": float(coef[1]),
            "covariance": [[float(cov[0, 0]), float(cov[0, 1])], [float(cov[1, 0]), float(cov[1, 1])]],
            "thresholds": us, "mean_ec": [float(x) for x in mean],
            "mean_ec_error": [float(math.sqrt(max(cov_mean[i, i], 0.0))) for i in range(len(us))],
            "n_toys": int(n), "linear_map": lin.tolist(), "local_null": dict(null)}


def global_p(u: float, coef: dict, null: dict | None = None) -> tuple[float, float]:
    """(E[phi(A_u)], its standard error from the covariance of N1 and N2); not clipped to [0, 1]."""
    null = null or coef["local_null"]
    rho0, c1, c2 = euler_terms(u, null)
    p = rho0 + coef["n1"] * c1 + coef["n2"] * c2
    cv = coef["covariance"]
    var = c1 * c1 * cv[0][0] + 2 * c1 * c2 * cv[0][1] + c2 * c2 * cv[1][1]
    return p, math.sqrt(max(var, 0.0))


def local_tail(u: float, null: dict) -> float:
    """The local p-value at u under the declared local null (rho0 without the domain factor)."""
    if null["kind"] == "q0":
        return 0.5 * chi2_sf(u, 1)
    return chi2_sf(u, null["dof"])


def neighbour_correlation(fields) -> dict:
    """Lag-1 correlation of the local statistic between neighbouring grid points along each axis, pooled over the
    toy fields [n, n1, n2] (each point centred by its own mean over the toys). A grid much finer than the correlation
    length of the field has values near 1."""
    np = _np()
    q = np.asarray(fields, float)
    c = q - q.mean(axis=0, keepdims=True)

    def corr(a, b):
        den = math.sqrt(float(np.sum(a * a)) * float(np.sum(b * b)))
        return float(np.sum(a * b)) / den if den > 0 else 0.0
    ax1 = corr(c[:, :-1, :], c[:, 1:, :])
    ax2 = corr(c[:, :, :-1], c[:, :, 1:])
    return {"axis_1": ax1, "axis_2": ax2, "min": min(ax1, ax2)}


def marginal_tail_deviation(fields, thresholds, null: dict) -> dict:
    """Pooled fraction of grid points above each threshold over the toy fields, against the declared local null's
    tail: the largest relative deviation |fraction / tail - 1| (the local statistic is asymptotic only if it is small)."""
    np = _np()
    q = np.asarray(fields, float)
    rows, worst = [], 0.0
    for u in thresholds:
        frac = float(np.mean(q > u))
        tail = local_tail(float(u), null)
        dev = abs(frac / tail - 1.0) if tail > 0 else math.inf
        worst = max(worst, dev)
        rows.append({"threshold": float(u), "fraction": frac, "null_tail": tail, "relative_deviation": dev})
    return {"max_relative_deviation": worst, "thresholds": rows}


def approximation_tolerance(p: float) -> float:
    """tau_approx(p): 0.20 at p <= 1e-2, 0.15 at p = 0.1, log-linear in p between them and constant outside
    (the spec's TST-5 example of the R1 approximation rule)."""
    if not p > 0 or p <= P_LOW:
        return TAU_LOW
    if p >= P_HIGH:
        return TAU_HIGH
    x = (math.log10(p) - math.log10(P_LOW)) / (math.log10(P_HIGH) - math.log10(P_LOW))
    return TAU_LOW + x * (TAU_HIGH - TAU_LOW)


def toy_check(maxima, coef: dict, null: dict | None = None, observed: float | None = None) -> dict:
    """The expansion against the toy maxima by the R1 approximation rule (one comparison):
    |p_ec / p_toy - 1| <= tau_approx(p_toy) + CHECK_Z sigma_rel. The level is the observed statistic when the toys
    reach it (CHECK_EXCEEDANCES or more toy maxima at or above it, toy p <= P_HIGH), otherwise the highest level they
    resolve with CHECK_EXCEEDANCES exceedances (R6 / spec 3.6: the quantile actually used, else the largest feasible).
    sigma_rel combines the binomial error of the toys and the error of N1, N2 as if independent. Both come from the
    same toys; their covariance is ignored, and in the TST-5 study geometry it changes sigma by about 1% (either sign).
    outcome: holds, fails, or undecided (too few toys to resolve such a level)."""
    null = null or coef["local_null"]
    srt = sorted((float(m) for m in maxima), reverse=True)
    n = len(srt)
    if n < CHECK_EXCEEDANCES or CHECK_EXCEEDANCES / n > P_HIGH:
        return {"outcome": "undecided", "verdict": f"{n} toys do not resolve a level with toy p <= {P_HIGH} "
                                                   f"({CHECK_EXCEEDANCES} exceedances need {int(CHECK_EXCEEDANCES / P_HIGH)} toys)"}
    at = "highest-resolved"
    if observed is not None and math.isfinite(observed) and observed > 0:
        k_obs = sum(1 for m in srt if m >= observed)
        if k_obs >= CHECK_EXCEEDANCES and k_obs / n <= P_HIGH:
            at = "observed"
    if at == "observed":
        level = float(cast(float, observed))   # at == "observed" only when observed is a number
        k = sum(1 for m in srt if m >= level)
    else:
        level = srt[CHECK_EXCEEDANCES - 1] - 1e-9 * max(1.0, abs(srt[CHECK_EXCEEDANCES - 1]))
        k = sum(1 for m in srt if m > level)
    p_toy = k / n
    if not level > 0 or p_toy > P_HIGH:
        return {"outcome": "undecided", "verdict": f"ties at the check level leave toy p = {p_toy:.3g} above {P_HIGH}"}
    p_ec, s_ec = global_p(level, coef, null)
    s_toy = math.sqrt(p_toy * (1 - p_toy) / n)
    rel = p_ec / p_toy - 1.0
    s_rel = math.sqrt((s_ec / p_toy) ** 2 + (p_ec * s_toy / p_toy ** 2) ** 2)
    tau = approximation_tolerance(p_toy)
    holds = abs(rel) <= tau + CHECK_Z * s_rel
    return {"outcome": "holds" if holds else "fails", "level": level, "at": at, "toy_p": p_toy, "toy_exceedances": k,
            "euler_p": p_ec, "relative_difference": rel, "sigma_relative": s_rel, "tolerance": tau, "z": CHECK_Z,
            "verdict": f"|{rel:.3f}| {'<=' if holds else '>'} {tau:.3f} + {CHECK_Z:.2f} x {s_rel:.3f}"}
