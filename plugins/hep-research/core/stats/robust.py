"""Robust likelihoods, errors-in-variables fits and outlier diagnostics for curve fits to points (hep-statistics
MOD-6). Needs NumPy and SciPy, imported inside the functions; skills/hep-statistics/scripts/robust_fit.py is the
command line.

Data: points (x_i, y_i) with known per-point standard deviations sigma_i of y (and sigma_x,i of x for the
errors-in-variables fit). Model y = f(x; theta) from a built-in family (Model): polynomial in (x - x0), Gaussian peak
(area, mean, width) on a polynomial background in (x - x0), exponential A exp(-b (x - x0)), power law
A (x / x0)^-gamma.

Losses (fit). With r_i = (y_i - f(x_i; theta)) / sigma_i the fit minimizes sum_i rho(r_i):
  gauss      rho = r^2 / 2 (the ordinary chi2 / 2; the baseline and the negative benchmark);
  huber      rho = r^2 / 2 for |r| <= k, k |r| - k^2 / 2 beyond (Huber 1964; default k = 1.345, asymptotic efficiency
             0.95 at the Gaussian). An M-estimator: its covariance is the sandwich A^-1 B A^-1 with
             A = J'diag(psi') J and B = J'diag(psi^2) J n / (n - p) (J the Jacobian of r), never the Hessian alone;
  student-t  rho = (nu + 1) / 2 ln(1 + r^2 / nu), the negative log-likelihood of Student's t with nu degrees of
             freedom and scale sigma_i (nu fixed and declared; default 4). Its model-based covariance is the inverse
             Fisher information ((nu + 1) / (nu + 3) J'J)^-1; the sandwich is reported next to it. Its rho is not
             convex: the fit starts from the start values, the least-squares fit, the Huber fit and least-squares fits of the points
             below and above the median least-squares residual, and reports the distinct minima it found.
Intervals of the robust losses are calibrated with toys (spec Part B section 6.4 MOD-6: Gaussian intervals must not be
applied directly): calibrate() generates n_toys data sets at the fitted point with a DECLARED contamination model
(gaussian, student-t with nu_gen, or a mixture: a fraction eps of the points drawn from N(shift, width^2) in units of
sigma_i, the rest from N(0, 1)), refits each with the same loss and start policy, and returns the studentized
(bootstrap-t) interval [theta - q_hi se, theta - q_lo se] from the quantiles of (theta* - theta) / se*, with se the
loss's approximate standard error (sandwich for huber, Fisher for student-t, chi2 Hessian for gauss), the toy bias
mean(theta*) - theta and the toy standard deviation.

Errors-in-variables (eiv_fit). The true abscissae xi_i are nuisance parameters profiled per point (orthogonal-distance
regression in its weighted maximum-likelihood form):
    chi2(theta, xi) = sum_i (x_i - xi_i)^2 / sigma_x,i^2 + (y_i - f(xi_i; theta))^2 / sigma_y,i^2,
minimized jointly over theta and xi (dof n - p). The covariance of theta is the theta block of the inverse
Gauss-Newton Hessian of the joint problem (the profile curvature at the minimum). Correctness conditions: with xi
profiled per point the maximum-likelihood estimate of a shared error scale is inconsistent (Neyman and Scott 1948;
for the straight line it converges to half the true variance), so no shared scale is fitted here (chi2 / dof is
reported instead, consistent for the linear model); a nonlinear f gives a bias of order sigma_x^2, so the bias is
measured with toys (eiv_calibrate: x* = xi_hat + sigma_x e, y* = f(xi_hat) + sigma_y e) and Wilks is not assumed (the
interval is the studentized toy interval). scipy.odr is not used: it is deprecated in SciPy 1.17 and removed in 1.19.

Outlier diagnostics (outliers). Per point: the residual of the chosen fit, the standardized residual
r_i / sqrt(1 - h_ii) (h the hat matrix of the weighted design J), the leave-one-out (deleted) residual
t_i = (y_i - f_(i)(x_i)) / sqrt(sigma_i^2 + var f_(i)(x_i)) from the fit without point i, its two-sided normal p-value
and the Bonferroni-adjusted p (times n), and the parameter shifts (theta - theta_(i)) / se. Flagged points are
reported, never removed.

Scale and parameterization: the minimizer (scipy.optimize.least_squares, trust-region reflective) works on the
residuals r_i, so a common rescaling of y and sigma changes nothing but the amplitudes; it works on
delta = (z - z_start) / d with d the inverse Jacobian column norms at the start (and x_scale "jac" after it), so
the first trust region is meaningful for any start magnitude and parameters of very different magnitudes (a peak width of 1e-6 at a mean
of 1e3, an amplitude of 1e12) are equally well conditioned; positive parameters (peak width, power-law and exponential
amplitudes are not constrained in sign; only the width is) are fitted as their logarithm internally and reported in
user units; Jacobians are analytic (no finite-difference step to choose).

Usage:
    from core.stats import robust
    m = robust.Model("polynomial", order=1)
    res = robust.fit(m, x, y, sigma, loss="huber")
    cal = robust.calibrate(m, x, sigma, res, {"kind": "mixture", "fraction": 0.1, "width": 10.0}, n_toys=500, seed=1)
"""
from __future__ import annotations

import math
from typing import Any

LOSSES = ("gauss", "huber", "student-t")
FAMILIES = ("polynomial", "gaussian-peak", "exponential", "power-law")
CONTAMINATION_KINDS = ("gaussian", "student-t", "mixture")
HUBER_K = 1.345          # Huber's constant: asymptotic efficiency 0.95 at the Gaussian
STUDENT_NU = 4.0         # Lange, Little and Taylor (1989) default for a fixed-nu t likelihood
MAX_ORDER = 5            # polynomial orders 0..5 (background orders 0..2)
EDM_MAX = 1e-5           # in -ln L units, as core/stats/fit_diagnostics.py
TIE_DELTA_NLL = 0.5      # [Proposal] a second minimum within this Delta(-ln L) and > 1 se away is "not unique"
SQRT2PI = math.sqrt(2.0 * math.pi)


class RobustError(ValueError):
    """A rejected input (exit 2)."""


# ----------------------------------------------------------------------------- losses
def rho(loss: str, r, k: float = HUBER_K, nu: float = STUDENT_NU):
    """The loss per point in -ln L units (gauss r^2/2; huber; student-t (nu+1)/2 ln(1 + r^2/nu))."""
    import numpy as np
    r = np.asarray(r, dtype=float)
    if loss == "gauss":
        return 0.5 * r * r
    if loss == "huber":
        a = np.abs(r)
        return np.where(a <= k, 0.5 * r * r, k * a - 0.5 * k * k)
    if loss == "student-t":
        return 0.5 * (nu + 1.0) * np.log1p(r * r / nu)
    raise RobustError(f"loss is one of {', '.join(LOSSES)}")


def psi(loss: str, r, k: float = HUBER_K, nu: float = STUDENT_NU):
    """d rho / d r."""
    import numpy as np
    r = np.asarray(r, dtype=float)
    if loss == "gauss":
        return r
    if loss == "huber":
        return np.clip(r, -k, k)
    return (nu + 1.0) * r / (nu + r * r)


def dpsi(loss: str, r, k: float = HUBER_K, nu: float = STUDENT_NU):
    """d psi / d r."""
    import numpy as np
    r = np.asarray(r, dtype=float)
    if loss == "gauss":
        return np.ones_like(r)
    if loss == "huber":
        return (np.abs(r) <= k).astype(float)
    return (nu + 1.0) * (nu - r * r) / (nu + r * r) ** 2


def huber_efficiency(k: float) -> float:
    """Asymptotic efficiency of the Huber location M-estimator at the standard normal (closed form):
    (2 Phi(k) - 1)^2 / (2 Phi(k) - 1 - 2 k phi(k) + 2 k^2 (1 - Phi(k)))."""
    phi = math.exp(-0.5 * k * k) / SQRT2PI
    big = 0.5 * (1.0 + math.erf(k / math.sqrt(2.0)))
    num = (2.0 * big - 1.0) ** 2
    return num / (2.0 * big - 1.0 - 2.0 * k * phi + 2.0 * k * k * (1.0 - big))


def student_t_efficiency(nu: float) -> float:
    """Asymptotic efficiency at the standard normal of the fixed-nu Student-t location MLE: 1 / (E psi^2 / (E psi')^2)
    under N(0, 1), by quadrature (SciPy)."""
    from scipy import integrate
    dens = lambda z: math.exp(-0.5 * z * z) / SQRT2PI
    e2 = integrate.quad(lambda z: ((nu + 1.0) * z / (nu + z * z)) ** 2 * dens(z), -math.inf, math.inf)[0]
    e1 = integrate.quad(lambda z: (nu + 1.0) * (nu - z * z) / (nu + z * z) ** 2 * dens(z), -math.inf, math.inf)[0]
    return e1 * e1 / e2


def _scipy_loss(loss: str, k: float, nu: float) -> tuple[str, float]:
    """least_squares loss with the same minimizer: its cost is 0.5 f^2 sum rho_s(r^2 / f^2); huber with f = k is
    Huber's rho; cauchy with f^2 = nu is nu / (nu + 1) times the Student-t rho."""
    if loss == "gauss":
        return "linear", 1.0
    if loss == "huber":
        return "huber", float(k)
    return "cauchy", math.sqrt(nu)


# ----------------------------------------------------------------------------- models
class Model:
    """A built-in curve family. Parameters in user units (names); internal coordinates use ln(width) for the peak
    width (the only parameter constrained positive)."""

    def __init__(self, family: str, *, order: int = 1, background_order: int = 0, x0: float = 0.0):
        if family not in FAMILIES:
            raise RobustError(f"model family is one of {', '.join(FAMILIES)}")
        for name, v, hi in (("order", order, MAX_ORDER), ("background_order", background_order, 2)):
            if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= hi:
                raise RobustError(f"{name} is an integer 0..{hi}")
        if isinstance(x0, bool) or not isinstance(x0, (int, float)) or not math.isfinite(x0):
            raise RobustError("x0 is a finite number")
        if family == "power-law" and x0 <= 0:
            raise RobustError("x0 of the power law is positive (the pivot of A (x / x0)^-gamma)")
        self.family, self.order, self.background_order, self.x0 = family, order, background_order, float(x0)
        if family == "polynomial":
            self.names = [f"c{j}" for j in range(order + 1)]
        elif family == "gaussian-peak":
            self.names = ["area", "mean", "width"] + [f"b{j}" for j in range(background_order + 1)]
        elif family == "exponential":
            self.names = ["amplitude", "slope"]
        else:
            self.names = ["amplitude", "index"]
        self.n_params = len(self.names)
        self.positive = [i for i, n in enumerate(self.names) if n == "width"]
        self.linear = family == "polynomial"

    def record(self) -> dict:
        rec = {"family": self.family, "x0": self.x0, "parameters": list(self.names)}
        if self.family == "polynomial":
            rec["order"] = self.order
        if self.family == "gaussian-peak":
            rec["background_order"] = self.background_order
        return rec

    def check_x(self, x) -> None:
        import numpy as np
        if self.family == "power-law" and np.any(np.asarray(x) <= 0):
            raise RobustError("the power law needs x > 0")

    # -- user <-> internal
    def to_internal(self, theta):
        import numpy as np
        t = np.array(theta, dtype=float)
        for i in self.positive:
            if not t[i] > 0:
                raise RobustError(f"{self.names[i]} must be positive")
            t[i] = math.log(t[i])
        return t

    def to_user(self, phi):
        import numpy as np
        t = np.array(phi, dtype=float)
        for i in self.positive:
            t[i] = math.exp(t[i])
        return t

    # -- evaluation
    def f(self, theta, x):
        import numpy as np
        t, x = np.asarray(theta, dtype=float), np.asarray(x, dtype=float)
        u = x - self.x0
        if self.family == "polynomial":
            return np.polynomial.polynomial.polyval(u, t)
        if self.family == "gaussian-peak":
            area, mean, width = t[0], t[1], t[2]
            z = (x - mean) / width
            return area / (width * SQRT2PI) * np.exp(-0.5 * z * z) + np.polynomial.polynomial.polyval(u, t[3:])
        if self.family == "exponential":
            return t[0] * np.exp(-t[1] * u)
        return t[0] * np.exp(-t[1] * np.log(x / self.x0))

    def jac(self, theta, x):
        """d f / d theta (n, p) in user units."""
        import numpy as np
        t, x = np.asarray(theta, dtype=float), np.asarray(x, dtype=float)
        u = x - self.x0
        if self.family == "polynomial":
            return np.vander(u, self.order + 1, increasing=True)
        if self.family == "gaussian-peak":
            area, mean, width = t[0], t[1], t[2]
            z = (x - mean) / width
            g = np.exp(-0.5 * z * z) / (width * SQRT2PI)
            cols = [g, area * g * z / width, area * g * (z * z - 1.0) / width]
            cols += [u ** j for j in range(self.background_order + 1)]
            return np.column_stack(cols)
        if self.family == "exponential":
            e = np.exp(-t[1] * u)
            return np.column_stack([e, -t[0] * u * e])
        lx = np.log(x / self.x0)
        e = np.exp(-t[1] * lx)
        return np.column_stack([e, -t[0] * lx * e])

    def derivative_in_x(self, theta, x):
        """d f / d x."""
        import numpy as np
        t, x = np.asarray(theta, dtype=float), np.asarray(x, dtype=float)
        u = x - self.x0
        if self.family == "polynomial":
            return np.polynomial.polynomial.polyval(u, np.polynomial.polynomial.polyder(t)) if self.order else \
                np.zeros_like(x)
        if self.family == "gaussian-peak":
            area, mean, width = t[0], t[1], t[2]
            z = (x - mean) / width
            g = area * np.exp(-0.5 * z * z) / (width * SQRT2PI)
            bg = t[3:]
            dbg = np.polynomial.polynomial.polyval(u, np.polynomial.polynomial.polyder(bg)) if len(bg) > 1 else 0.0
            return -g * z / width + dbg
        if self.family == "exponential":
            return -t[1] * t[0] * np.exp(-t[1] * u)
        return -t[1] * t[0] * np.exp(-t[1] * np.log(x / self.x0)) / x

    def jac_internal(self, phi, x):
        theta = self.to_user(phi)
        j = self.jac(theta, x)
        for i in self.positive:
            j[:, i] = j[:, i] * theta[i]
        return j

    # -- start values
    def start(self, x, y, sigma):
        """Data-driven start values (user units)."""
        import numpy as np
        x, y, s = (np.asarray(v, dtype=float) for v in (x, y, sigma))
        w = 1.0 / s
        u = x - self.x0
        if self.family == "polynomial":
            return _wls(np.vander(u, self.order + 1, increasing=True), y, w)
        if self.family == "gaussian-peak":
            bg = np.full(self.background_order + 1, 0.0)
            bg[0] = float(np.median(y))
            excess = y - bg[0]
            i = int(np.argmax(excess))
            height = float(excess[i])
            above = np.nonzero(excess >= 0.5 * height)[0]
            # the contiguous run of bins above half height around the maximum
            lo = hi = i
            while lo - 1 in set(above):
                lo -= 1
            while hi + 1 in set(above):
                hi += 1
            xs = np.sort(x)
            spacing = float(np.min(np.diff(xs))) if len(xs) > 1 else 1.0
            fwhm = max(float(x[hi] - x[lo]), spacing)
            width = fwhm / 2.3548
            return np.concatenate([[height * width * SQRT2PI, float(x[i]), width], bg])
        if self.family == "exponential":
            ok = y > 0
            if ok.sum() >= 2:
                b = _wls(np.column_stack([np.ones(ok.sum()), u[ok]]), np.log(y[ok]), y[ok] / s[ok])
                return np.array([math.exp(b[0]), -b[1]])
            return np.array([float(np.mean(np.abs(y))) or 1.0, 0.0])
        ok = y > 0
        if ok.sum() >= 2:
            b = _wls(np.column_stack([np.ones(ok.sum()), np.log(x[ok] / self.x0)]), np.log(y[ok]), y[ok] / s[ok])
            return np.array([math.exp(b[0]), -b[1]])
        return np.array([float(np.mean(np.abs(y))) or 1.0, 0.0])


def _wls(design, y, w):
    import numpy as np
    sol = np.linalg.lstsq(design * w[:, None], y * w, rcond=None)[0]
    return np.asarray(sol, dtype=float)


# ----------------------------------------------------------------------------- the M-estimation fit
def _solve(model, x, y, sigma, loss, k, nu, start_user):
    """One local minimization from start_user; returns (theta_user, converged flag, message)."""
    import numpy as np
    from scipy.optimize import least_squares
    lname, fscale = _scipy_loss(loss, k, nu)
    try:
        phi0 = model.to_internal(start_user)
    except RobustError:
        return None, False, "start outside the domain"
    if not np.all(np.isfinite(phi0)):
        return None, False, "non-finite start"

    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        j0 = model.jac_internal(phi0, x) / sigma[:, None]
    d = _step_scales(j0, phi0)

    def resid(delta):
        return (y - model.f(model.to_user(phi0 + d * delta), x)) / sigma

    def jac(delta):
        return -model.jac_internal(phi0 + d * delta, x) / sigma[:, None] * d[None, :]
    try:
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            if not np.all(np.isfinite(resid(np.zeros_like(phi0)))):
                return None, False, "the model is not finite at the start"
            sol = least_squares(resid, np.zeros_like(phi0), jac=jac, loss=lname, f_scale=fscale, x_scale="jac",
                                method="trf", ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=2000)
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
        return None, False, f"minimizer error: {exc}"
    if not np.all(np.isfinite(sol.x)):
        return None, False, "non-finite solution"
    return model.to_user(phi0 + d * sol.x), bool(sol.status > 0), sol.message


def _step_scales(j0, z0):
    """Internal rescaling: the minimizer works on delta = (z - z0) / d with d_j = 1 / |column j of the residual
    Jacobian at the start|, so a unit change of every delta changes the residuals by about one standard deviation and
    the first trust region (radius 1 at delta = 0) is meaningful whatever the magnitude of z0 (a start of 1e-16, an
    amplitude of 1e15). A column that vanishes at the start keeps d_j = max(|z0_j|, 1)."""
    import numpy as np
    norms = np.sqrt(np.sum(j0 * j0, axis=0)) if j0.size else np.zeros(len(z0))
    ok = np.isfinite(norms) & (norms > 0)
    return np.where(ok, 1.0 / np.where(ok, norms, 1.0), np.maximum(np.abs(z0), 1.0))


def objective(model, x, y, sigma, theta, loss, k=HUBER_K, nu=STUDENT_NU) -> float:
    """sum_i rho(r_i) in -ln L units (the constant terms of the densities left out)."""
    import numpy as np
    with np.errstate(over="ignore", invalid="ignore"):
        r = (y - model.f(theta, x)) / sigma
        v = float(np.sum(rho(loss, r, k, nu)))
    return v if math.isfinite(v) else math.inf


def covariances(model, x, y, sigma, theta, loss, k=HUBER_K, nu=STUDENT_NU) -> dict:
    """A (Gauss-Newton curvature of sum rho), the sandwich, the model-based (Fisher) covariance, EDM, leverage."""
    import numpy as np
    n, p = len(y), model.n_params
    r = (y - model.f(theta, x)) / sigma
    jw = model.jac(theta, x) / sigma[:, None]        # d f/d theta / sigma = -d r / d theta
    ps, dps = psi(loss, r, k, nu), dpsi(loss, r, k, nu)
    a = jw.T @ (dps[:, None] * jw)
    b = jw.T @ ((ps * ps)[:, None] * jw) * (n / (n - p) if n > p else math.inf)
    grad = -jw.T @ ps
    fisher_scale = {"gauss": 1.0, "huber": None, "student-t": (nu + 1.0) / (nu + 3.0)}[loss]
    out = {"pd": False, "edm": None, "sandwich": None, "fisher": None, "a": a, "grad": grad}
    ainv, out["pd"] = inverse_pd(a)
    if out["pd"]:
        out["edm"] = float(0.5 * grad @ ainv @ grad)
        out["sandwich"] = ainv @ b @ ainv
    jtj = jw.T @ jw
    jinv, jpd = inverse_pd(jtj)
    if jpd and fisher_scale is not None:
        out["fisher"] = jinv / fisher_scale
    out["leverage"] = np.clip(np.einsum("ij,jk,ik->i", jw, jinv, jw), 0.0, 1.0) if jpd else None
    return out


def inverse_pd(a):
    """(inverse, positive definite) of a symmetric matrix, judged and inverted in its correlation form
    D^-1/2 a D^-1/2 (D = diag a), so that parameters of very different magnitudes do not make a well-determined
    curvature look singular. Positive definite: smallest eigenvalue of the correlation form > 1e-12."""
    import numpy as np
    a = 0.5 * (a + a.T)
    d = np.diag(a)
    if not np.all(np.isfinite(a)) or np.any(d <= 0):
        return None, False
    s = 1.0 / np.sqrt(d)
    c = a * s[:, None] * s[None, :]
    try:
        if np.linalg.eigvalsh(c)[0] <= 1e-12:
            return None, False
        return np.linalg.inv(c) * s[:, None] * s[None, :], True
    except np.linalg.LinAlgError:
        return None, False


def approximate_covariance(loss: str, cov: dict):
    """The covariance a Gaussian interval would use: chi2 Hessian (gauss), sandwich (huber), Fisher (student-t)."""
    return cov["sandwich"] if loss == "huber" else cov["fisher"]


def fit(model, x, y, sigma, loss="gauss", *, k=HUBER_K, nu=STUDENT_NU, start=None, multistart=True) -> dict:
    """The M-estimate with the loss; starts: start (or the data-driven start), and with multistart also the
    least-squares and (for student-t) the Huber solutions. Returns theta, objective, minima, covariances, flags."""
    import numpy as np
    x, y, sigma = (np.asarray(v, dtype=float) for v in (x, y, sigma))
    n, p = len(y), model.n_params
    if n <= p:
        raise RobustError(f"{n} points for {p} parameters: at least p + 1 points are needed")
    starts = [np.asarray(start, dtype=float) if start is not None else model.start(x, y, sigma)]
    if multistart and loss != "gauss":
        ls, ok, _ = _solve(model, x, y, sigma, "gauss", k, nu, starts[0])
        if ls is not None:
            starts.append(ls)
        if loss == "student-t" and ls is not None:
            hb, ok, _ = _solve(model, x, y, sigma, "huber", k, nu, ls)
            if hb is not None:
                starts.append(hb)
            # residual-split starts: least squares on the points below and above the median least-squares residual
            # (a non-convex loss can have one minimum per cluster of points; these starts reach both)
            res_ls = (y - model.f(ls, x)) / sigma
            med = float(np.median(res_ls))
            for half in (res_ls <= med, res_ls > med):
                if half.sum() > p:
                    th, ok, _ = _solve(model, x[half], y[half], sigma[half], "gauss", k, nu, ls)
                    if th is not None:
                        starts.append(th)
    sols = []
    for s0 in starts:
        th, conv, msg = _solve(model, x, y, sigma, loss, k, nu, s0)
        if th is not None:
            sols.append((objective(model, x, y, sigma, th, loss, k, nu), th, conv, msg))
    if not sols:
        return {"converged": False, "theta": None, "message": "no start converged to a finite solution",
                "n_points": n, "n_params": p}
    sols.sort(key=lambda s: s[0])
    best_obj, theta, conv, msg = sols[0]
    cov = covariances(model, x, y, sigma, theta, loss, k, nu)
    vapprox = approximate_covariance(loss, cov)
    se = np.sqrt(np.clip(np.diag(vapprox), 0, None)) if vapprox is not None else None
    minima: list[dict[str, Any]] = [{"theta": [float(v) for v in theta], "delta_nll": 0.0}]
    unique = True
    for nll_value, th, _, _ in sols[1:]:
        if se is not None and np.all(np.abs(th - theta) <= 1e-3 * np.maximum(se, 1e-300)):
            continue
        if any(np.allclose(th, m["theta"], rtol=1e-6, atol=0) for m in minima):
            continue
        d = float(nll_value - best_obj)
        minima.append({"theta": [float(v) for v in th], "delta_nll": d})
        far = se is None or np.any(np.abs(th - theta) > se)
        if d < TIE_DELTA_NLL and far:
            unique = False
    converged = bool(conv) and cov["pd"] and cov["edm"] is not None and cov["edm"] <= EDM_MAX
    return {"theta": theta, "objective": best_obj, "converged": converged, "message": str(msg),
            "edm": cov["edm"], "positive_definite": cov["pd"], "minima": minima, "unique_minimum": unique,
            "cov": cov, "approx_cov": vapprox, "se": se, "n_points": n, "n_params": p,
            "residuals": (y - model.f(theta, x)) / sigma}


# ----------------------------------------------------------------------------- toy calibration
def check_contamination(c) -> dict:
    """Validate a declared contamination model (the toys' error distribution, in units of sigma_i)."""
    if not isinstance(c, dict) or c.get("kind") not in CONTAMINATION_KINDS:
        raise RobustError(f"contamination is {{\"kind\": {' | '.join(CONTAMINATION_KINDS)}, ...}}")
    kind = c["kind"]
    allowed = {"gaussian": {"kind"}, "student-t": {"kind", "nu"}, "mixture": {"kind", "fraction", "width", "shift"}}
    extra = set(c) - allowed[kind]
    if extra:
        raise RobustError(f"contamination {kind}: unknown key(s) {', '.join(sorted(extra))}")
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    if kind == "student-t" and not (num(c.get("nu")) and c["nu"] > 0):
        raise RobustError("contamination student-t needs nu > 0")
    if kind == "mixture":
        if not (num(c.get("fraction")) and 0 <= c["fraction"] < 0.5):
            raise RobustError("contamination mixture needs 0 <= fraction < 0.5")
        if not (num(c.get("width")) and c["width"] > 0):
            raise RobustError("contamination mixture needs width > 0 (standard deviation of the outlier component in "
                              "units of sigma_i)")
        if "shift" in c and not num(c["shift"]):
            raise RobustError("contamination mixture shift is a finite number")
    return dict(c)


def draw_errors(rng, contamination: dict, n: int):
    """n standardized errors from the declared contamination model."""
    import numpy as np
    kind = contamination["kind"]
    if kind == "gaussian":
        return rng.standard_normal(n)
    if kind == "student-t":
        return rng.standard_t(contamination["nu"], n)
    e = rng.standard_normal(n)
    out = rng.random(n) < contamination["fraction"]
    e = np.where(out, contamination.get("shift", 0.0) + contamination["width"] * rng.standard_normal(n), e)
    return e


def studentized_interval(theta, se, theta_toys, se_toys, cl: float) -> list:
    """Bootstrap-t interval per parameter from the toy refits (rows: toys)."""
    import numpy as np
    out: list[list[float] | None] = []
    a = 0.5 * (1.0 - cl)
    for j in range(len(theta)):
        tj = (theta_toys[:, j] - theta[j]) / se_toys[:, j]
        tj = tj[np.isfinite(tj)]
        if len(tj) < 2 or not (se[j] > 0):
            out.append(None)
            continue
        q_lo, q_hi = np.quantile(tj, [a, 1.0 - a])
        out.append([float(theta[j] - q_hi * se[j]), float(theta[j] - q_lo * se[j])])
    return out


def _summary(theta, se, ths, ses, cl, n_toys, n_failed):
    import numpy as np
    ths, ses = np.asarray(ths), np.asarray(ses)
    good = len(ths)
    res = {"n_toys": n_toys, "n_failed": n_failed, "failure_fraction": n_failed / n_toys if n_toys else None,
           "cl": cl}
    if good >= 2:
        res["interval"] = studentized_interval(theta, se, ths, ses, cl)
        res["bias"] = [float(v) for v in ths.mean(axis=0) - theta]
        res["bias_error"] = [float(v) for v in ths.std(axis=0, ddof=1) / math.sqrt(good)]
        res["toy_sd"] = [float(v) for v in ths.std(axis=0, ddof=1)]
        res["sd_over_se"] = [float(a / b) if b > 0 else None for a, b in zip(res["toy_sd"], se)]
    else:
        res.update(interval=None, bias=None, bias_error=None, toy_sd=None, sd_over_se=None)
    return res


def calibrate(model, x, sigma, result: dict, contamination: dict, *, loss: str, n_toys: int, seed: int,
              k=HUBER_K, nu=STUDENT_NU, cl: float = 0.6827) -> dict:
    """Toys at the fitted point with the declared contamination model; each refitted with the loss (start: the
    generating point, and for student-t also the toy's Huber fit). Returns interval, bias, toy_sd, failures."""
    import numpy as np
    x, sigma = np.asarray(x, dtype=float), np.asarray(sigma, dtype=float)
    theta, se = np.asarray(result["theta"]), np.asarray(result["se"])
    mu = model.f(theta, x)
    rng = np.random.default_rng(seed)
    ths, ses, failed = [], [], 0
    for _ in range(n_toys):
        y = mu + sigma * draw_errors(rng, contamination, len(x))
        r = toy_refit(model, x, y, sigma, loss, theta, k, nu)
        if r is None:
            failed += 1
            continue
        ths.append(r[0])
        ses.append(r[1])
    return _summary(theta, se, ths, ses, cl, n_toys, failed)


def toy_refit(model, x, y, sigma, loss, start, k=HUBER_K, nu=STUDENT_NU):
    """(theta, se) of one toy fit, or None when it does not converge."""
    import numpy as np
    sols = []
    th, conv, _ = _solve(model, x, y, sigma, loss, k, nu, start)
    if th is not None and conv:
        sols.append(th)
    if loss == "student-t":
        hb, ok, _ = _solve(model, x, y, sigma, "huber", k, nu, start)
        if hb is not None:
            t2, conv2, _ = _solve(model, x, y, sigma, loss, k, nu, hb)
            if t2 is not None and conv2:
                sols.append(t2)
    if not sols:
        return None
    th = min(sols, key=lambda t: objective(model, x, y, sigma, t, loss, k, nu))
    cov = covariances(model, x, y, sigma, th, loss, k, nu)
    v = approximate_covariance(loss, cov)
    if not cov["pd"] or v is None or cov["edm"] is None or cov["edm"] > EDM_MAX:
        return None
    return th, np.sqrt(np.clip(np.diag(v), 0, None))


# ----------------------------------------------------------------------------- errors in variables
def _eiv_parts(model, x, y, sx, sy, z):
    p = model.n_params
    theta = model.to_user(z[:p])
    xi = z[p:]
    return theta, xi


def eiv_solve(model, x, y, sx, sy, start_theta, start_xi=None):
    """Joint minimization over (theta, xi); returns (theta, xi, converged, message) or Nones."""
    import numpy as np
    from scipy.optimize import least_squares
    n, p = len(x), model.n_params
    try:
        z0 = np.concatenate([model.to_internal(start_theta), x if start_xi is None else start_xi])
    except RobustError:
        return None, None, False, "start outside the domain"

    def resid_z(z):
        theta, xi = _eiv_parts(model, x, y, sx, sy, z)
        return np.concatenate([(x - xi) / sx, (y - model.f(theta, xi)) / sy])

    def jac_z(z):
        theta, xi = _eiv_parts(model, x, y, sx, sy, z)
        j = np.zeros((2 * n, p + n))
        j[np.arange(n), p + np.arange(n)] = -1.0 / sx
        j[n:, :p] = -model.jac_internal(z[:p], xi) / sy[:, None]
        j[n + np.arange(n), p + np.arange(n)] = -model.derivative_in_x(theta, xi) / sy
        return j
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        d = _step_scales(jac_z(z0), z0)
    try:
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            if not np.all(np.isfinite(resid_z(z0))):
                return None, None, False, "the model is not finite at the start"
            sol = least_squares(lambda dl: resid_z(z0 + d * dl), np.zeros_like(z0),
                                jac=lambda dl: jac_z(z0 + d * dl) * d[None, :], x_scale="jac", method="trf",
                                ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=4000)
    except (ValueError, FloatingPointError, np.linalg.LinAlgError) as exc:
        return None, None, False, f"minimizer error: {exc}"
    if not np.all(np.isfinite(sol.x)):
        return None, None, False, "non-finite solution"
    theta, xi = _eiv_parts(model, x, y, sx, sy, z0 + d * sol.x)
    return theta, xi, bool(sol.status > 0), sol.message


def eiv_curvature(model, x, y, sx, sy, theta, xi):
    """chi2, theta covariance (theta block of the inverse Gauss-Newton Hessian, user units), EDM, positive-definite."""
    import numpy as np
    n, p = len(x), model.n_params
    rx, ry = (x - xi) / sx, (y - model.f(theta, xi)) / sy
    j = np.zeros((2 * n, p + n))
    j[np.arange(n), p + np.arange(n)] = -1.0 / sx
    j[n:, :p] = -model.jac(theta, xi) / sy[:, None]
    j[n + np.arange(n), p + np.arange(n)] = -model.derivative_in_x(theta, xi) / sy
    r = np.concatenate([rx, ry])
    h = j.T @ j                       # Hessian of chi2 / 2
    g = j.T @ r
    out = {"chi2": float(r @ r), "pd": False, "edm": None, "cov": None}
    hinv, out["pd"] = inverse_pd(h)
    if out["pd"]:
        out["edm"] = float(0.5 * g @ hinv @ g)
        out["cov"] = hinv[:p, :p]
    return out


def eiv_fit(model, x, y, sx, sy, *, start=None) -> dict:
    """The errors-in-variables fit (xi profiled per point). Starts: start (or the fit ignoring x errors)."""
    import numpy as np
    x, y, sx, sy = (np.asarray(v, dtype=float) for v in (x, y, sx, sy))
    n, p = len(x), model.n_params
    if n <= p:
        raise RobustError(f"{n} points for {p} parameters: at least p + 1 points are needed")
    if start is None:
        s0 = model.start(x, y, sy)
        th, _, _ = _solve(model, x, y, sy, "gauss", HUBER_K, STUDENT_NU, s0)
        start = th if th is not None else s0
    theta, xi, conv, msg = eiv_solve(model, x, y, sx, sy, start)
    if theta is None:
        return {"converged": False, "theta": None, "message": msg, "n_points": n, "n_params": p}
    cur = eiv_curvature(model, x, y, sx, sy, theta, xi)
    converged = conv and cur["pd"] and cur["edm"] is not None and cur["edm"] <= 2 * EDM_MAX
    se = np.sqrt(np.clip(np.diag(cur["cov"]), 0, None)) if cur["cov"] is not None else None
    return {"theta": theta, "xi": xi, "chi2": cur["chi2"], "ndf": n - p, "converged": bool(converged),
            "edm": None if cur["edm"] is None else cur["edm"] / 2.0, "positive_definite": cur["pd"],
            "cov": cur["cov"], "se": se, "message": str(msg), "n_points": n, "n_params": p}


def eiv_calibrate(model, x, sx, sy, result: dict, *, n_toys: int, seed: int, cl: float = 0.6827) -> dict:
    """Toys at (theta_hat, xi_hat) with Gaussian x and y errors; studentized interval, bias, toy sd."""
    import numpy as np
    x, sx, sy = (np.asarray(v, dtype=float) for v in (x, sx, sy))
    theta, se, xi = np.asarray(result["theta"]), np.asarray(result["se"]), np.asarray(result["xi"])
    mu = model.f(theta, xi)
    rng = np.random.default_rng(seed)
    ths, ses, failed = [], [], 0
    for _ in range(n_toys):
        xt = xi + sx * rng.standard_normal(len(xi))
        yt = mu + sy * rng.standard_normal(len(xi))
        th, xh, conv, _ = eiv_solve(model, xt, yt, sx, sy, theta, xt)
        if th is None or not conv:
            failed += 1
            continue
        cur = eiv_curvature(model, xt, yt, sx, sy, th, xh)
        if not cur["pd"] or cur["cov"] is None or cur["edm"] is None or cur["edm"] > 2 * EDM_MAX:
            failed += 1
            continue
        ths.append(th)
        ses.append(np.sqrt(np.clip(np.diag(cur["cov"]), 0, None)))
    return _summary(theta, se, ths, ses, cl, n_toys, failed)


def neyman_scott_scale_mle(chi2: float, n: int) -> float:
    """The maximum-likelihood estimate of a common scale factor s^2 of (sigma_x, sigma_y) with xi profiled:
    chi2 / (2 n). Inconsistent (Neyman-Scott): it tends to s^2 (n - p) / (2 n), about half; for reference only."""
    return chi2 / (2.0 * n)


# ----------------------------------------------------------------------------- outlier diagnostics
def outliers(model, x, y, sigma, result: dict, *, loss="gauss", k=HUBER_K, nu=STUDENT_NU) -> dict:
    """Standardized and leave-one-out residuals, Bonferroni p-values, parameter shifts. result: the fit of all points."""
    import numpy as np
    from scipy.special import ndtr
    x, y, sigma = (np.asarray(v, dtype=float) for v in (x, y, sigma))
    n = len(y)
    theta, se = np.asarray(result["theta"]), np.asarray(result["se"])
    r = (y - model.f(theta, x)) / sigma
    lev = result["cov"].get("leverage")
    std = r / np.sqrt(np.clip(1.0 - lev, 1e-12, None)) if lev is not None else np.full(n, np.nan)
    rows, failed = [], 0
    for i in range(n):
        keep = np.arange(n) != i
        th, conv, _ = _solve(model, x[keep], y[keep], sigma[keep], loss, k, nu, theta)
        row: dict[str, Any] = {"index": i, "x": float(x[i]), "y": float(y[i]), "residual": float(r[i]),
               "standardized_residual": float(std[i]) if math.isfinite(std[i]) else None,
               "leverage": float(lev[i]) if lev is not None else None}
        cov = covariances(model, x[keep], y[keep], sigma[keep], th, loss, k, nu) if th is not None else None
        v = approximate_covariance(loss, cov) if cov is not None and cov["pd"] else None
        if th is None or not conv or v is None:
            failed += 1
            row.update(deleted_residual=None, p_value=None, p_bonferroni=None, parameter_shift_in_se=None)
            rows.append(row)
            continue
        ji = model.jac(th, x[i:i + 1])[0]
        var_pred = float(ji @ v @ ji)
        t = float((y[i] - model.f(th, x[i:i + 1])[0]) / math.sqrt(sigma[i] ** 2 + max(var_pred, 0.0)))
        pv = float(2.0 * ndtr(-abs(t)))
        row.update(deleted_residual=t, p_value=pv, p_bonferroni=min(1.0, pv * n),
                   parameter_shift_in_se=[float((a - b) / s) if s > 0 else None for a, b, s in zip(theta, th, se)])
        rows.append(row)
    return {"points": rows, "n_failed_refits": failed,
            "max_leverage": float(np.max(lev)) if lev is not None else None}
