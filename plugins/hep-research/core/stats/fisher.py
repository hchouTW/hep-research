"""Fisher-information algebra shared by the forecast, the degeneracy screen and simcal (hep-statistics UNC-5). Needs NumPy.

One implementation of the Fisher steps that were spread over three tools:
- eigen_screen: the eigen-decomposition screen of degeneracy.py (flat directions of a Fisher matrix), moved here;
  degeneracy.fisher_screen calls it (covariance_fit.py and propagation_fit.py reach it through that name).
- correlation_measures: the identifiability measures of core/simcal/identify.py (lambda_min of the correlation matrix
  of Sigma, sigma_post / sigma_prior), moved here unchanged; identify.measures calls it.
- the forecast algebra of skills/hep-statistics/scripts/fisher_forecast.py (below). project_uncertainty.py keeps its
  own scaling classes; a Fisher forecast of statistical information alone scales as its statistical-like class
  (sigma / sqrt(k)), which the forecast's tests check against it.

Conventions: F is the expected (Asimov) information of -ln L, F_ij = E[d2(-ln L) / dtheta_i dtheta_j] at theta0, so the
Cramer-Rao covariance is Sigma = F^-1 (simcal works with D = -2 ln L and Sigma = 2 F_D^-1, the same matrix).
- Gaussian data y ~ N(mu(theta), C): F = J^T C^-1 J, J_ij = d mu_i / d theta_j (fisher_gaussian; C must be symmetric
  positive definite: it is never repaired, SFA-2026-010 COV-NOREPAIR).
- Poisson counts n_i ~ Pois(nu_i(theta)): F = J^T diag(1 / nu) J (fisher_poisson; every nu_i > 0).
- A Gaussian prior or constraint of width s on theta_i adds 1 / s^2 to F_ii (add_gaussian_priors).
- Marginal errors sqrt(Sigma_ii) profile every other free parameter; conditional errors 1 / sqrt(F_ii) hold them
  fixed (conditional <= marginal always; forgetting to profile is the classic optimistic forecast).
- covariance() inverts F through its eigen-decomposition and returns None when F is not positive definite or any
  eigenvalue is at most degenerate_eig times the largest (a degenerate direction: no marginal error exists).
  The eigenvalues of F depend on the units (a yield of 1e4 and a mass in TeV give a ratio of 1e-10 or less without any
  degeneracy), so a matrix that fails the ratio is judged again, and inverted, in units of the conditional errors
  1 / sqrt(F_ii), where its diagonal is 1. eigen_screen does the same.
- jacobian(): central differences with step h_i = step * max(1, |theta_i|), one-sided at a declared bound. A column that
  changes by more than JACOBIAN_TOL when the step is halved is refused (a parameter in a unit far from its scale).
- Comparison with toys (the R1 approximation rule of the hep-statistics plan, section R2): relative difference
  delta = sigma_forecast / sigma_toys - 1, sigma_comb = the relative standard error of the toy standard deviation by the
  delta method with the sample kurtosis, sqrt((m4 / m2^2 - 1) / (4 N)); fails when |delta| > tau + z_{1-alpha/(2m)}
  sigma_comb; otherwise holds, unless (z_{1-alpha/(2m)} + z_{1-beta}) sigma_comb > tau (too few toys for power
  1 - beta at tau, beta = 0.2): then undecided.

Usage:
    from core.stats import fisher as FI
    F = FI.fisher_gaussian(J, C); cov = FI.covariance(F); err = FI.marginal_errors(cov)
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

DEGENERATE_EIG = 1e-10     # eigenvalue / largest eigenvalue below which a direction is degenerate (degeneracy.py's value)
JACOBIAN_TOL = 0.01        # largest change of a Jacobian column between the step h and h / 2, relative to its largest entry
SYMMETRY_TOL = 1e-12       # |C - C^T| <= SYMMETRY_TOL * max|C|
BETA = 0.2                 # the plan's power convention (R2: beta = 0.2 [Proposal])


class FisherError(ValueError):
    """An input the Fisher algebra cannot use (a malformed or non-positive-definite covariance, a non-positive count)."""


def _matrix(x, what: str, rows: int | None = None, cols: int | None = None) -> np.ndarray:
    try:
        a = np.array(x, dtype=float)
    except (TypeError, ValueError) as exc:
        raise FisherError(f"{what} must be a matrix of numbers") from exc
    if a.ndim != 2 or a.size == 0:
        raise FisherError(f"{what} must be a non-empty matrix (a list of rows)")
    if not np.all(np.isfinite(a)):
        raise FisherError(f"{what} has a non-finite entry")
    if rows is not None and a.shape[0] != rows:
        raise FisherError(f"{what} has {a.shape[0]} rows, expected {rows}")
    if cols is not None and a.shape[1] != cols:
        raise FisherError(f"{what} has {a.shape[1]} columns, expected {cols}")
    return a


def check_covariance(cov, n: int, what: str = "covariance") -> np.ndarray:
    """The covariance as a symmetric positive-definite n x n array; refuses anything else (no repair)."""
    c = _matrix(cov, what, n, n)
    scale = float(np.max(np.abs(c)))
    if scale == 0.0 or float(np.max(np.abs(c - c.T))) > SYMMETRY_TOL * scale:
        raise FisherError(f"{what} must be symmetric and non-zero")
    try:
        np.linalg.cholesky(c)
    except np.linalg.LinAlgError:
        raise FisherError(f"{what} is not positive definite (it is never repaired: fix the input)") from None
    return c


def fisher_gaussian(jac, cov) -> np.ndarray:
    """F = J^T C^-1 J for Gaussian data with covariance C (n x n) and Jacobian J (n x p)."""
    j = _matrix(jac, "jacobian")
    c = check_covariance(cov, j.shape[0])
    lower = np.linalg.cholesky(c)
    w = np.linalg.solve(lower, j)          # L^-1 J, so F = (L^-1 J)^T (L^-1 J)
    f = w.T @ w
    return 0.5 * (f + f.T)


def fisher_poisson(jac, expected) -> np.ndarray:
    """F = J^T diag(1 / nu) J for independent Poisson counts with expectations nu (all > 0) and Jacobian J."""
    j = _matrix(jac, "jacobian")
    nu = np.array(expected, dtype=float).reshape(-1)
    if nu.size != j.shape[0]:
        raise FisherError(f"expected has {nu.size} values, the jacobian {j.shape[0]} rows")
    if not np.all(np.isfinite(nu)) or np.any(nu <= 0.0):
        raise FisherError("every expected count must be finite and > 0 (a zero expectation carries no Fisher information "
                          "and makes the Poisson information undefined)")
    f = j.T @ (j / nu[:, None])
    return 0.5 * (f + f.T)


def add_gaussian_priors(fisher, widths) -> np.ndarray:
    """F + diag(1 / s_i^2) for the parameters with a Gaussian prior or constraint width s_i (None: no prior)."""
    f = np.array(fisher, dtype=float).copy()
    for i, s in enumerate(widths):
        if s is None:
            continue
        if not (isinstance(s, (int, float)) and math.isfinite(s) and s > 0):
            raise FisherError("a prior width must be a finite number > 0")
        f[i, i] += 1.0 / (s * s)
    return f


def _unit_diagonal(f: np.ndarray, degenerate_eig: float):
    """The eigenvalues and eigenvectors of F in units u_i = 1 / sqrt(F_ii) (unit diagonal), and u; None when a diagonal
    element is not positive or F has a degenerate direction in these units too."""
    d = np.diag(f)
    if not np.all(d > 0.0):
        return None
    u = 1.0 / np.sqrt(d)
    ev, evec = np.linalg.eigh(f * u * u[:, None])
    return None if float(ev[0]) <= degenerate_eig * float(ev[-1]) else (ev, evec, u)


def covariance(fisher, degenerate_eig: float = DEGENERATE_EIG) -> np.ndarray | None:
    """Sigma = F^-1, or None when F has a degenerate direction (an eigenvalue <= degenerate_eig x the largest, or <= 0,
    also with the parameters in units of their conditional errors)."""
    f = np.array(fisher, dtype=float)
    f = 0.5 * (f + f.T)
    ev, evec = np.linalg.eigh(f)
    lam_max = float(ev[-1])
    if not lam_max > 0.0 or float(ev[0]) <= degenerate_eig * lam_max:
        scaled = _unit_diagonal(f, degenerate_eig)
        if scaled is None:
            return None
        ev, evec, u = scaled
        evec = evec * u[:, None]
    s = (evec / ev) @ evec.T
    return 0.5 * (s + s.T)


def marginal_errors(cov) -> list:
    return [float(math.sqrt(v)) for v in np.diag(np.asarray(cov, dtype=float))]


def conditional_errors(fisher) -> list:
    """1 / sqrt(F_ii): the error of theta_i with every other parameter fixed (None when F_ii <= 0)."""
    return [float(1.0 / math.sqrt(v)) if v > 0 else None for v in np.diag(np.asarray(fisher, dtype=float))]


def correlation(cov) -> list:
    c = np.asarray(cov, dtype=float)
    s = np.sqrt(np.diag(c))
    return (c / np.outer(s, s)).tolist()


def scale_information(parts: dict, k: float) -> np.ndarray:
    """The information at k times the exposure: k F_data + F_fixed (constraints and priors do not grow with it)."""
    return k * np.asarray(parts["data"], dtype=float) + np.asarray(parts["fixed"], dtype=float)


def jacobian(func, theta, lower=None, upper=None, step: float = 1e-5) -> np.ndarray:
    """d func / d theta by central differences (one-sided where theta +- h would cross a bound); func returns a vector.
    A column that is not stable under halving of the step because of the rounding of func is taken with a larger step;
    any other such column is refused, and so is a 0 that only the rounding makes (_slope_lost)."""
    out = _differences(func, theta, lower, upper, step)
    half = _differences(func, theta, lower, upper, 0.5 * step)
    if not (np.all(np.isfinite(out)) and np.all(np.isfinite(half))):
        raise FisherError("the Jacobian has a non-finite entry at theta0")
    for i in range(out.shape[1]):
        change, top = np.max(np.abs(out[:, i] - half[:, i])), np.max(np.abs(out[:, i]))
        h = step * max(1.0, abs(float(theta[i])))
        rounding = np.finfo(float).eps * np.max(np.abs(np.asarray(func(np.array(theta, dtype=float)), dtype=float)))
        lost = top == 0.0 and _slope_lost(func, theta, lower, upper, step, i, 4.0 * rounding / h)
        if lost or change > JACOBIAN_TOL * top or 0.0 < top * h < 50.0 * rounding:
            if min(change, top) * h <= 50.0 * rounding:
                column = _enlarged_step(func, theta, lower, upper, step, i)
                if column is not None:
                    out[:, i] = column
                    continue
            raise FisherError(f"parameter {i}: the finite-difference step {step * max(1.0, abs(float(theta[i]))):.3g} does not "
                              "resolve the derivative (it changes when the step is halved): give the parameter in a unit "
                              "in which its error is between about 1e-3 and 1e6")
    return out


def _slope_lost(func, theta, lower, upper, step: float, i: int, resolution: float) -> bool:
    """Whether column i, which is 0 at the step, has a slope that the rounding of func hides there: with 10 to 1e5
    times the step func changes, by a slope below `resolution`. A larger slope would have been seen at the step itself, so
    it belongs to another place (a threshold nearby) and the 0 is right."""
    for grow in (10.0, 100.0, 1e3, 1e4, 1e5):
        try:
            with np.errstate(all="ignore"):
                top = np.max(np.abs(_differences(func, theta, lower, upper, grow * step, (i,))[:, i]))
        except Exception:            # outside the domain of func
            return False
        if top > 0.0:
            return bool(top <= resolution)
    return False


def _enlarged_step(func, theta, lower, upper, step: float, i: int):
    """Column i of the Jacobian with the first of 10, 100 and 1000 times the step at which it is stable under halving and
    at least 1000 times the rounding of func; None when there is none."""
    for grow in (10.0, 100.0, 1000.0):
        try:
            wide, narrow = (_differences(func, theta, lower, upper, f * grow * step, (i,))[:, i] for f in (1.0, 0.5))
            size = np.max(np.abs(np.asarray(func(np.array(theta, dtype=float)), dtype=float)))
        except (FisherError, ArithmeticError, ValueError):
            return None
        top = np.max(np.abs(wide))
        if (np.all(np.isfinite(wide)) and np.all(np.isfinite(narrow))
                and top * grow * step * max(1.0, abs(float(theta[i]))) >= 1000.0 * np.finfo(float).eps * size
                and np.max(np.abs(wide - narrow)) <= JACOBIAN_TOL * top):
            return wide
    return None


def _differences(func, theta, lower, upper, step: float, columns=None) -> np.ndarray:
    th = np.array(theta, dtype=float)
    base = np.asarray(func(th), dtype=float)
    out = np.empty((base.size, th.size))
    for i in range(th.size) if columns is None else columns:
        h = step * max(1.0, abs(th[i]))
        up_ok = upper is None or upper[i] is None or th[i] + h <= upper[i]
        lo_ok = lower is None or lower[i] is None or th[i] - h >= lower[i]
        hi_t, lo_t = th.copy(), th.copy()
        if up_ok and lo_ok:
            hi_t[i] += h
            lo_t[i] -= h
            out[:, i] = (np.asarray(func(hi_t), dtype=float) - np.asarray(func(lo_t), dtype=float)) / (2.0 * h)
        elif up_ok:
            hi_t[i] += h
            out[:, i] = (np.asarray(func(hi_t), dtype=float) - base) / h
        elif lo_ok:
            lo_t[i] -= h
            out[:, i] = (base - np.asarray(func(lo_t), dtype=float)) / h
        else:
            raise FisherError(f"parameter {i}: the bounds leave no room for a finite difference")
    return out


# ----------------------------------------------- moved from degeneracy.py; the unit-diagonal axes were added later
def _unit_axes(scaled, names, span):
    """The result of eigen_screen from the axes of _unit_diagonal; None when the 1-sigma half-width of one of them is
    beyond half the box (then the direction is flat and the ordinary screen reports it)."""
    ev, evec, u = scaled
    eig, keep = [], []
    for lam, v in zip(ev, evec.T):
        chord = float(min(span[i] / (u[i] * abs(v[i])) for i in range(len(names)) if abs(v[i]) > 1e-12))
        sigma = float(1 / math.sqrt(lam))
        if sigma > chord / 2:
            return None
        raw = u * v
        length = float(np.linalg.norm(raw))
        raw = raw / length
        raw = raw * (1 if raw[np.argmax(np.abs(raw))] > 0 else -1)
        entry = {"eigenvalue": float(lam) / length ** 2, "eigenvector": dict(zip(names, map(float, raw))),
                 "sigma": sigma * length, "grid_chord": chord * length, "degenerate": False, "axes": "unit-diagonal"}
        eig.append(entry)
        keep.append((entry, raw, entry["eigenvalue"]))
    return float(ev[-1] / ev[0]), eig, [], keep


def eigen_screen(fisher, names, span, degenerate_eig=DEGENERATE_EIG):
    """Eigen-decomposition of a Fisher matrix in the fit coordinates. Returns (condition number, eigen entries,
    degenerate [(entry, v, lambda)], kept [(entry, v, lambda)]); span = the box width per coordinate. Where an eigenvalue
    fails the ratio only because of the units (no flat axis with the parameters in units of 1 / sqrt(F_ii)), the entries
    are those axes instead, marked "axes": "unit-diagonal" and written in the fit coordinates: unit vectors v, in general
    not orthogonal, with sum v v^T / lambda = F^-1; the condition number is that of the rescaled matrix."""
    k = len(names)
    fisher = 0.5 * (fisher + fisher.T)
    ev, evec = np.linalg.eigh(fisher)
    if float(ev[0]) <= degenerate_eig * max(float(ev[-1]), 1e-300):
        scaled = _unit_diagonal(fisher, degenerate_eig)
        if scaled is not None:
            axes = _unit_axes(scaled, names, span)
            if axes is not None:
                return axes
    lam_max = max(float(ev[-1]), 1e-300)
    cond = float(lam_max / ev[0]) if ev[0] > 0 else None
    eig, degenerate, keep = [], [], []
    for lam, v in zip(ev, evec.T):
        v = v * (1 if v[np.argmax(np.abs(v))] > 0 else -1)
        sigma = float(1 / math.sqrt(lam)) if lam > 0 else None
        chord = float(min(span[i] / abs(v[i]) for i in range(k) if abs(v[i]) > 1e-12))
        flat = lam <= degenerate_eig * lam_max or sigma is None or sigma > chord / 2
        entry = {"eigenvalue": float(lam), "eigenvector": dict(zip(names, map(float, v))), "sigma": sigma,
                 "grid_chord": chord, "degenerate": bool(flat)}
        eig.append(entry)
        (degenerate if flat else keep).append((entry, v, lam))
    return cond, eig, degenerate, keep


# ------------------------------------------------------------------- moved unchanged from core/simcal/identify.py
def correlation_measures(cov_theta: np.ndarray, sigma_prior) -> dict:
    s = np.sqrt(np.diag(cov_theta))
    R = cov_theta / np.outer(s, s)
    w, V = np.linalg.eigh(0.5 * (R + R.T))
    return {"lambda_min": float(w.min()), "direction": V[:, 0].tolist(),
            "ratio": (s / np.asarray(sigma_prior, float)).tolist(), "sigma_post": s.tolist()}


# ----------------------------------------------------------------------------------- comparison with toys
def moment_sums(values) -> dict:
    """Additive sums of a sample (n, s1..s4 of the values), mergeable across partitions."""
    x = [float(v) for v in values]
    return {"n": len(x), "s1": math.fsum(x), "s2": math.fsum(v * v for v in x), "s3": math.fsum(v ** 3 for v in x),
            "s4": math.fsum(v ** 4 for v in x)}


def spread_from_sums(sums: dict) -> dict:
    """Toy standard deviation (n - 1 denominator) and its relative standard error from the moment sums:
    sqrt((m4 / m2^2 - 1) / (4 n)), m2 and m4 the central sample moments (delta method; heavy tails widen it)."""
    n = sums["n"]
    if n < 4:
        raise FisherError("at least 4 converged toys are needed for a spread and its error")
    mu = sums["s1"] / n
    m2 = sums["s2"] / n - mu * mu
    m4 = (sums["s4"] - 4 * mu * sums["s3"] + 6 * mu * mu * sums["s2"]) / n - 3 * mu ** 4
    if not m2 > 0:
        raise FisherError("the toy estimates do not vary: no spread")
    kurt = m4 / (m2 * m2)
    sd = math.sqrt(m2 * n / (n - 1))
    return {"n": n, "sd": sd, "kurtosis": kurt, "rel_se": math.sqrt(max(kurt - 1.0, 0.0) / (4.0 * n))}


def z_bonferroni(alpha: float, m: int) -> float:
    return NormalDist().inv_cdf(1.0 - alpha / (2.0 * m))


def approximation_rule(forecast: float, toys: dict, tau: float, alpha: float = 0.05, m: int = 1) -> dict:
    """The R1 approximation rule for one spread: holds, fails or undecided (too few toys for power 1 - beta at tau)."""
    z = z_bonferroni(alpha, m)
    delta = forecast / toys["sd"] - 1.0
    sig = toys["rel_se"]
    bound = tau + z * sig
    if abs(delta) > bound:
        verdict = "fails"
    elif (z + NormalDist().inv_cdf(1.0 - BETA)) * sig > tau:
        verdict = "undecided"
    else:
        verdict = "holds"
    return {"delta": delta, "sigma_comb": sig, "bound": bound, "tau": tau, "z": z, "alpha": alpha, "m": m,
            "verdict": verdict}
