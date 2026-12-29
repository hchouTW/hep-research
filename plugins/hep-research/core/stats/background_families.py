"""Parametric background families for binned spectra, co-located in one module that tail_extrapolation.py (part 1),
discrete_profile.py (part 2) and background_functions.py (part 3) import (hep-statistics MOD-3). Parts 1 and 2 are
the forms of those tools kept as they were (bit-identical outputs); part 3 is a separate, general parametrization;
tests/core/test_background_families.py checks numerically that they agree where they overlap (the exponential and
the Bernstein polynomial of degree 3). NumPy and SciPy, imported inside the functions (the module imports without
them).

Part 1, the exact bin integrals of tail_extrapolation.py (moved here unchanged): exponential N lam exp(-lam (x - x0)),
power law N (gamma - 1) / x0 (x / x0)^(-gamma), their sum (tail_family, tail_start).

Part 2, the forms of the discrete_profile.py study (moved here unchanged; evaluated at the bin centres of that study):
exp1, pow1, exp2 and bern3 (positive Bernstein of degree 3) as functions of the parameters and the study's variables.

Part 3, the general families of background_functions.py. A function is {"family": F, "order": k}; on a fit range
[lo, hi] with u = (x - lo) / (hi - lo):
  expo-poly  k >= 1, k + 1 parameters: exp(t0 + t1 u + ... + tk u^k) (k = 1 is the exponential)
  power-law  k >= 1, k + 1 parameters: exp(t0 - t1 L - ... - tk L^k), L = ln(x / lo) (x > 0)
  dijet      k = 1..3, k + 2 parameters: exp(t0 + t1 ln(1 - z) - t2 ln z - t3 ln^2 z - t4 ln^3 z), z = x / sqrt_s
             (the 3-, 4- and 5-parameter dijet functions p0 (1 - z)^p1 z^-(p2 + p3 ln z + p4 ln^2 z))
  ua2        k = 1..3, k + 1 parameters: exp(t0 - t1 ln z - t2 z - t3 z^2) (UA2-type: p0 z^-p1 exp(-p2 z - p3 z^2))
  bernstein  k >= 0, k + 1 parameters: sum_j c_j B_{j,k}(u) (coefficients free; the mean must be positive in every bin)
  exp-sum    k >= 1, 2 k parameters: sum_j exp(a_j - b_j u)
  landau     k = 0, 3 parameters: exp(t0) landau((x - t1) / exp(t2)) / exp(t2) (scipy.stats.landau)
The density is a number of events per unit x; its bin integral is a Gauss-Legendre sum with QUAD_NODES nodes per bin
(exact for bernstein up to degree 2 QUAD_NODES - 1). The first parameter is the log normalization except for
bernstein (linear coefficients). The parameters are reported as fitted (t0 = ln p0 and so on).

Nesting (nested): order k of a family is nested in order k + 1 of the same family. Regular nesting (expo-poly,
power-law, dijet, ua2: the extra coefficient fixed at 0, an interior point; bernstein: degree elevation, an affine
subspace) satisfies the conditions of the nested-model tests; exp-sum is irregular (the extra amplitude on its
boundary exp(a) = 0 and the extra slope not identified under the smaller model: Chernoff and Davies), so its order
comparisons go to toys; different families are not nested.

Fits (fit): binned Poisson likelihood -ln L = sum (nu_i - n_i + n_i ln(n_i / nu_i)) + const, nu = background + mu s (s the unit-yield
signal template; mu free, fixed or absent); n may be non-integer (a template). Starts: weighted least squares of
ln max(n, 0.5) on the log-linear families, linear least squares for bernstein; then BFGS and Nelder-Mead, and
core.stats.fit_diagnostics.newton_fit polishes the best point and gives the convergence verdict (the single judge).
The covariance is the inverse of the Hessian of -ln L (poisson_hessian); the linear response of the fitted parameters to the
bin contents, d theta / d n = H^-1 G (G_ji = (d nu_i / d theta_j) / nu_i), gives the template MC error of a fitted
yield (yield_scan).
"""
from __future__ import annotations

import math
from typing import cast

QUAD_NODES = 8
FAMILIES = ("expo-poly", "power-law", "dijet", "ua2", "bernstein", "exp-sum", "landau")
ORDERS = {"expo-poly": (1, 8), "power-law": (1, 6), "dijet": (1, 3), "ua2": (1, 3), "bernstein": (0, 12),
          "exp-sum": (1, 3), "landau": (0, 0)}
REGULAR_NESTING = ("expo-poly", "power-law", "dijet", "ua2", "bernstein")
LOG_LINEAR = ("expo-poly", "power-law", "dijet", "ua2")
_EXP_MAX = 700.0


class FamilyError(ValueError):
    """A malformed function specification or spectrum (the command line rejects it, exit 2)."""


# ============================================================================ part 1: tail_extrapolation.py families
def exp_integral(n, lam, x0, lo, hi):
    return n * (math.exp(-lam * (lo - x0)) - math.exp(-lam * (hi - x0)))


def pow_integral(n, g, x0, lo, hi):
    if abs(g - 1.0) < 1e-9:
        return 0.0  # the normalized form has no mass on a finite range at gamma = 1 (the fit stays away from it)
    return n * ((lo / x0) ** (1.0 - g) - (hi / x0) ** (1.0 - g))


def tail_family(name: str, x0: float, plugin=None):
    """(bin_integral(theta, lo, hi), number of parameters) of a tail_extrapolation.py model family."""
    if name == "exponential":
        return (lambda t, lo, hi: exp_integral(t[0], t[1], x0, lo, hi)), 2
    if name == "power-law":
        return (lambda t, lo, hi: pow_integral(t[0], t[1], x0, lo, hi)), 2
    if name == "exp+power":
        return (lambda t, lo, hi: exp_integral(t[0], t[1], x0, lo, hi) + pow_integral(t[2], t[3], x0, lo, hi)), 4
    return (lambda t, lo, hi: float(plugin.bin_integral(list(t), lo, hi))), len(plugin.START)


def tail_start(name, counts, centers, x0, plugin=None):
    """Start values of a tail_extrapolation.py family from the control-region counts."""
    import numpy as np
    total = float(sum(counts)) or 1.0
    c = np.asarray(counts, float) + 0.5
    xs = np.asarray(centers, float)
    slope = -np.polyfit(xs, np.log(c), 1)[0]
    lam = max(abs(slope), 1e-6)
    lslope = -np.polyfit(np.log(xs / x0), np.log(c), 1)[0]
    gamma = max(lslope + 1.0, 1.05)
    if name == "exponential":
        return [total, lam]
    if name == "power-law":
        return [total, gamma]
    if name == "exp+power":
        return [total / 2, lam, total / 2, gamma]
    return [float(v) for v in plugin.START]


# ============================================================================ part 2: discrete_profile.py forms
def dp_exp1(p, u):
    import numpy as np
    return np.exp(p[0] - p[1] * u)


def dp_pow1(p, x):
    import numpy as np
    return np.exp(p[0]) * (x / 100.0) ** (-abs(p[1]))


def dp_exp2(p, u):
    import numpy as np
    return np.exp(p[0] - p[1] * u) + np.exp(p[2] - p[3] * u)


def dp_bern3(p, u):
    import numpy as np
    c = np.exp(p)                       # positive coefficients: a positive background
    return (c[0] * (1 - u) ** 3 + 3 * c[1] * u * (1 - u) ** 2 + 3 * c[2] * u ** 2 * (1 - u) + c[3] * u ** 3)


# ============================================================================ part 3: general families
def parse_function(spec, error: type[Exception] = FamilyError) -> dict:
    """{"family", "order"} checked against FAMILIES and ORDERS."""
    if not isinstance(spec, dict) or set(spec) != {"family", "order"} or spec.get("family") not in FAMILIES:
        raise error(f"a function is {{\"family\": one of {', '.join(FAMILIES)}, \"order\": k}}")
    fam = spec["family"]
    lo, hi = ORDERS[fam]
    k = spec["order"]
    if isinstance(k, bool) or not isinstance(k, int) or not lo <= k <= hi:
        raise error(f"{fam}: order is an integer in [{lo}, {hi}]")
    return {"family": fam, "order": k}


def label(spec: dict) -> str:
    return f"{spec['family']}-{spec['order']}"


def n_parameters(spec: dict) -> int:
    fam, k = spec["family"], spec["order"]
    return {"expo-poly": k + 1, "power-law": k + 1, "dijet": k + 2, "ua2": k + 1, "bernstein": k + 1,
            "exp-sum": 2 * k, "landau": 3}[fam]


def parameter_names(spec: dict) -> list:
    fam, k = spec["family"], spec["order"]
    if fam == "bernstein":
        return [f"c{j}" for j in range(k + 1)]
    if fam == "exp-sum":
        return [n for j in range(k) for n in (f"a{j}", f"b{j}")]
    if fam == "landau":
        return ["ln_norm", "mpv", "ln_width"]
    return ["ln_p0"] + [f"p{j}" for j in range(1, n_parameters(spec))]


def nesting(a: dict, b: dict) -> str:
    """How a relates to b: "regular" (a nested in b, b one order higher, regular), "irregular" (nested, but the
    extra parameters sit on a boundary or are not identified under a: exp-sum), or "none"."""
    if a["family"] != b["family"] or b["order"] != a["order"] + 1:
        return "none"
    return "regular" if a["family"] in REGULAR_NESTING else "irregular"


def embed(small: dict, theta, large: dict) -> list | None:
    """Parameters of the larger function equal to the smaller one at theta (a start that makes the larger fit at least
    as good): a zero extra coefficient (log-linear families), degree elevation (bernstein), a negligible extra term
    (exp-sum, amplitude exp(-20) of the first); None when the two are not nested."""
    if nesting(small, large) == "none" or theta is None:
        return None
    th = [float(v) for v in theta]
    fam = small["family"]
    if fam in LOG_LINEAR:
        return th + [0.0]
    if fam == "bernstein":
        n = small["order"]
        c = [0.0] + th + [0.0]
        return [(j / (n + 1)) * c[j] + (1 - j / (n + 1)) * c[j + 1] for j in range(n + 2)]
    return th + [th[0] - 20.0, th[1]]                 # exp-sum


def extra_starts(small: dict, theta, large: dict) -> list:
    """Further starts of the larger function of an irregular pair (exp-sum): the extra term at a quarter, four times,
    and 3 below or above the first slope, with amplitude exp(-2) of the first (its likelihood can have several
    minima, so the embedding alone may stop on the ridge where the two slopes coincide)."""
    if nesting(small, large) != "irregular" or theta is None:
        return []
    th = [float(v) for v in theta]
    b = th[1]
    return [th + [th[0] - 2.0, s] for s in (0.25 * b, 4.0 * b, b - 3.0, b + 3.0)]


MINIMUM_REASONS = {"hessian_singular", "hessian_not_positive_definite"}


def minimum_found(r: dict) -> bool:
    """A fit whose minimum value can be used in a test statistic: converged, or failed only because the Hessian is
    singular (a flat direction, as for the extra terms of an irregular nested pair under the smaller function), with
    no negative eigenvalue and a finite value. Parameters and errors of such a fit are not reported as estimates."""
    v = r.get("verdict") or {}
    reasons = set(v.get("reasons") or [])
    return r.get("means") is not None and math.isfinite(r.get("nll", math.inf)) and (
        r.get("converged") or (bool(reasons) and reasons <= MINIMUM_REASONS))


class Model:
    """One function on the bins of a spectrum (edges), with an optional unit-yield signal template."""

    def __init__(self, spec: dict, edges, sqrt_s: float | None = None, error: type[Exception] = FamilyError):
        import numpy as np
        self.spec = parse_function(spec, error)
        self.family, self.order = self.spec["family"], self.spec["order"]
        self.k = n_parameters(self.spec)
        self.names = parameter_names(self.spec)
        e = np.asarray(edges, float)
        if e.ndim != 1 or len(e) < 3 or not np.all(np.isfinite(e)) or np.any(np.diff(e) <= 0):
            raise error("edges must be at least three increasing finite numbers")
        self.edges, self.lo, self.hi = e, float(e[0]), float(e[-1])
        t, w = np.polynomial.legendre.leggauss(QUAD_NODES)
        half = 0.5 * np.diff(e)
        mid = 0.5 * (e[1:] + e[:-1])
        self.nodes = mid[:, None] + half[:, None] * t[None, :]          # (bins, Q)
        self.weights = half[:, None] * w[None, :]                        # (bins, Q)
        self.centers = mid
        x = self.nodes
        u = (x - self.lo) / (self.hi - self.lo)
        fam = self.family
        if fam in ("power-law",) and self.lo <= 0:
            raise error("power-law needs a positive variable (edges[0] > 0)")
        if fam in ("dijet", "ua2"):
            if not isinstance(sqrt_s, (int, float)) or isinstance(sqrt_s, bool) or not math.isfinite(sqrt_s) \
                    or sqrt_s <= self.hi or self.lo <= 0:
                raise error(f"{fam} needs sqrt_s > the upper fit edge and a positive variable (z = x / sqrt_s in (0, 1))")
        self.sqrt_s = float(sqrt_s) if sqrt_s is not None else None
        self.basis = None
        if fam == "expo-poly":
            self.basis = np.stack([u ** j for j in range(self.k)], axis=-1)
        elif fam == "power-law":
            L = np.log(x / self.lo)
            self.basis = np.stack([np.ones_like(x)] + [-(L ** j) for j in range(1, self.k)], axis=-1)
        elif fam == "dijet":
            z = x / self.sqrt_s
            lz = np.log(z)
            cols = [np.ones_like(x), np.log1p(-z)] + [-(lz ** j) for j in range(1, self.k - 1)]
            self.basis = np.stack(cols, axis=-1)
        elif fam == "ua2":
            z = x / self.sqrt_s
            cols = [np.ones_like(x), -np.log(z), -z, -z * z][: self.k]
            self.basis = np.stack(cols, axis=-1)
        elif fam == "bernstein":
            from math import comb
            n = self.order
            b = np.stack([comb(n, j) * u ** j * (1 - u) ** (n - j) for j in range(n + 1)], axis=-1)
            self.linear = np.einsum("bq,bqj->bj", self.weights, b)       # (bins, k): exact bin integrals
        elif fam == "landau":
            from scipy import stats
            if not hasattr(stats, "landau"):  # SciPy < 1.15
                raise error("landau needs scipy.stats.landau (SciPy 1.15 or later)")
        self.u = u
        self.signal = None
        # internal coordinates phi = T^-1 theta: the columns of the linear part orthonormalized at the bin centres
        # (QR, R upper triangular, so the first j coordinates span the same functions as the first j parameters and
        # the nesting is kept); the fits run in phi, which removes the near-collinearity of ln z, ln^2 z, ...
        lin = self.linear if fam == "bernstein" else (self.basis[:, QUAD_NODES // 2, :] if self.basis is not None
                                                      else None)
        self.T = np.eye(self.k)
        if fam == "landau":                      # the most probable value in units of the fit range (any unit of x)
            self.T[1, 1] = self.hi - self.lo
        if lin is not None:
            r = np.linalg.qr(lin, mode="r")
            if np.all(np.abs(np.diag(r)) > 1e-12 * np.max(np.abs(r))):
                self.T = np.linalg.inv(r) * np.sign(np.diag(r))[None, :]

    # ------------------------------------------------------------------ evaluation
    def background(self, theta):
        """Expected background counts per bin (NumPy array); None where the parameters give no valid mean."""
        import numpy as np
        th = np.asarray(theta, float)
        fam = self.family
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            if self.basis is not None:
                expo = self.basis @ th
                if not np.all(np.isfinite(expo)) or np.max(expo) > _EXP_MAX:
                    return None
                nu = np.sum(self.weights * np.exp(expo), axis=1)
            elif fam == "bernstein":
                nu = self.linear @ th
            elif fam == "exp-sum":
                a, b = th[0::2], th[1::2]
                expo = a[None, None, :] - b[None, None, :] * self.u[:, :, None]
                if not np.all(np.isfinite(expo)) or np.max(expo) > _EXP_MAX:
                    return None
                nu = np.sum(self.weights * np.sum(np.exp(expo), axis=-1), axis=1)
            else:  # landau
                from scipy import stats
                if th[0] > _EXP_MAX or abs(th[2]) > 50:
                    return None
                width = math.exp(th[2])
                nu = math.exp(th[0]) * np.sum(self.weights * stats.landau.pdf((self.nodes - th[1]) / width) / width,
                                              axis=1)
                nu = np.maximum(nu, 1e-200)      # the far lower tail underflows to 0, which is no limit of the parameters
        if not np.all(np.isfinite(nu)):
            return None
        return nu

    def means(self, theta, mu=None):
        nu = self.background(theta)
        if nu is None:
            return None
        if mu is not None and self.signal is not None:
            nu = nu + mu * self.signal
        return nu

    def background_jacobian(self, theta):
        """d background_i / d theta_j (bins x k) where it is analytic (log-linear families, bernstein); else None."""
        import numpy as np
        th = np.asarray(theta, float)
        if self.basis is not None:
            with np.errstate(over="ignore", invalid="ignore"):
                expo = self.basis @ th
                if not np.all(np.isfinite(expo)) or np.max(expo) > _EXP_MAX:
                    return None
                return np.einsum("bq,bqj->bj", self.weights * np.exp(expo), self.basis)
        if self.family == "bernstein":
            return self.linear
        return None

    # ------------------------------------------------------------------ starts
    def start(self, counts) -> list:
        """Start values from the bin contents (module docstring)."""
        import numpy as np
        n = np.maximum(np.asarray(counts, float), 0.0)
        width = np.diff(self.edges)
        dens = np.maximum(n, 0.5) / width                     # events per unit x at the bin centre
        fam = self.family
        if fam == "bernstein":
            sol, *_ = np.linalg.lstsq(self.linear, n, rcond=None)
            return [float(v) for v in sol]
        if fam == "landau":
            i = int(np.argmax(n))
            width_guess = max(0.1 * (self.hi - self.lo), float(width[i]))
            mpv = float(self.centers[i])
            return [math.log(max(float(n.sum()), 1.0)), mpv, math.log(width_guess)]
        if fam == "exp-sum":
            ex = Model({"family": "expo-poly", "order": 1}, self.edges)
            a, b = ex.start(counts)
            out = []
            for j in range(self.order):
                out += [a - math.log(self.order), -b * (0.5 + j) / max(1, self.order - 0.5)]
            return out
        # log-linear: weighted least squares of ln(density) at the bin centres
        basis = cast("np.ndarray", self.basis)   # set for every family that reaches here
        mid_basis = basis[:, QUAD_NODES // 2, :] * 0.5 + basis[:, QUAD_NODES // 2 - 1, :] * 0.5
        wts = np.sqrt(np.maximum(n, 0.5))
        sol, *_ = np.linalg.lstsq(mid_basis * wts[:, None], np.log(dens) * wts, rcond=None)
        return [float(v) for v in sol]


def signal_template(edges, mass: float, width: float):
    """Unit-yield Gaussian signal integrated over each bin (core.stats.nonparametric.gaussian_template, MOD-5)."""
    from core.stats.nonparametric import gaussian_template
    return gaussian_template(edges, mass, width)


# ============================================================================ fits
def nll_value(nu, counts) -> float:
    """-ln L of the Poisson bins up to the constant sum (n ln n - n - ln n!): half the Baker-Cousins deviance, so the
    value is small near a good fit and finite differences keep their precision at large counts; +inf for a mean
    <= 0."""
    import numpy as np
    if nu is None or np.any(nu <= 0):
        return math.inf
    n = np.asarray(counts, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(n > 0, n * np.log(n / nu), 0.0)
    return float(np.sum(nu - n + t))


def deviance(nu, counts) -> float:
    """Baker-Cousins Poisson deviance 2 sum (nu - n + n ln(n / nu)) (0 ln 0 = 0)."""
    import numpy as np
    n = np.asarray(counts, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(n > 0, n * np.log(n / nu), 0.0)
    return float(2.0 * np.sum(nu - n + t))


def _jacobian(nu_fn, z, rel: float = 1e-6):
    """d nu_i / d z_j (central differences), shape (len(z), bins)."""
    import numpy as np
    z = np.asarray(z, float)
    out = []
    for j in range(len(z)):
        d = rel * max(1.0, abs(z[j]))
        e = np.zeros(len(z))
        e[j] = d
        out.append((nu_fn(z + e) - nu_fn(z - e)) / (2 * d))
    return np.array(out)


def means_jacobian(model: Model, z, free_mu: bool):
    """d nu_i / d z_j, shape (len(z), bins), at the internal coordinates z = (phi, mu) (Model.T). The mean is linear in
    the signal yield, so its row is the signal template itself: a difference quotient with a step relative to the
    yield is lost in the rounding of the background when the yield is near 0. The background's rows are analytic where
    the family allows it, else central differences."""
    import numpy as np
    z = np.asarray(z, float)
    k = model.k
    jb = model.background_jacobian(model.T @ z[:k])
    rows = (jb @ model.T).T if jb is not None else _jacobian(lambda phi: model.background(model.T @ phi), z[:k])
    return np.vstack([rows, cast(np.ndarray, model.signal)]) if free_mu else rows


def poisson_hessian(model: Model, z, counts, mu="free", rel: float = 1e-4):
    """Observed information of the Poisson bins at z (mu as in fit: free, held at a number, or None):
    J diag(n / nu^2) J^T + sum_i (1 - n_i / nu_i) d2 nu_i, with J = means_jacobian and the second derivatives of the
    means from central differences of J (0 for a linear coordinate)."""
    import numpy as np
    n = np.asarray(counts, float)
    z = np.asarray(z, float)
    free_mu = mu == "free"
    nu = model.means(model.T @ z[:model.k], z[model.k] if free_mu else mu)
    jac = means_jacobian(model, z, free_mu)
    r = 1.0 - n / nu
    with np.errstate(over="ignore", invalid="ignore"):
        h = (jac * (n / nu / nu)) @ jac.T    # not nu^2: 0 for a mean of 1e-170 in an empty bin
    for j in range(model.k):
        d = rel * max(1.0, abs(z[j]))
        e = np.zeros(len(z))
        e[j] = d
        h[:, j] += (means_jacobian(model, z + e, free_mu) @ r - means_jacobian(model, z - e, free_mu) @ r) / (2 * d)
    return 0.5 * (h + h.T)


def nll_rise(nu, nu0, counts) -> float:
    """nll_value(nu) - nll_value(nu0) from the differences in each bin: with 1e9 events the two values share all digits
    that a step of a small part of an error changes."""
    import numpy as np
    d = np.asarray(nu, float) - nu0
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        out = float(np.sum(d - np.asarray(counts, float) * np.log1p(d / nu0)))
    return out if math.isfinite(out) else math.inf


FLAT = 1e-6      # an eigenvalue of an information matrix with unit diagonal that its numerical derivatives leave undecided


def _inverse(h):
    """Inverse of an information matrix, taken with unit diagonal (a yield of 1e4 events beside a logarithm to 1e-4). An
    eigenvalue that is negative within FLAT belongs to a direction without curvature (two equal exponentials): its size is
    used, so that the direction keeps a large error; None for a matrix that is not finite or has a negative curvature."""
    import numpy as np
    d = np.diag(h)
    if not (np.all(np.isfinite(h)) and np.all(d > 0)):
        return None
    d = 1.0 / np.sqrt(d)
    w, v = np.linalg.eigh(h * np.outer(d, d))
    if w[0] <= -FLAT * w[-1] or np.any(w == 0.0):
        return None
    return (v / np.abs(w)) @ v.T * np.outer(d, d)


def _newton_step(model: Model, z, counts, mu, held=()):
    """(g, step, information) of -ln L at z from the derivatives of the means (exact for all families but landau); the
    observed information, or the expected one where that is not positive definite. Coordinates in `held` do not move."""
    import numpy as np
    z = np.asarray(z, float)
    n = np.asarray(counts, float)
    free_mu = mu == "free"
    nu = model.means(model.T @ z[:model.k], z[model.k] if free_mu else mu)
    jac = means_jacobian(model, z, free_mu)
    g = jac @ (1.0 - n / nu)
    move = np.array([i for i in range(len(z)) if i not in held])
    for h in (poisson_hessian(model, z, n, mu), (jac / nu) @ jac.T):
        inverse = _inverse(h[np.ix_(move, move)])
        if inverse is not None and np.all(np.diag(h) > 0):
            step = np.zeros(len(z))
            step[move] = -inverse @ g[move]
            return g, step, np.diag(h)
    raise np.linalg.LinAlgError("the information matrix is singular")


def _expected_decrease(model: Model, z, counts, mu) -> float:
    """The expected decrease of -ln L to its minimum (EDM); inf without a positive definite information matrix."""
    import numpy as np
    try:
        g, step, _ = _newton_step(model, z, counts, mu)
    except (np.linalg.LinAlgError, TypeError):
        return math.inf
    return float(-0.5 * g @ step)


def _refined(model: Model, z, counts, mu):
    """(z, unit): z moved to the minimum by damped Newton steps, and for each coordinate the unit in which the
    finite-difference step of fit_diagnostics is STEP_WIDTH of its conditional error. A search in the given units leaves
    the signal yield at its start beside logarithms that are known to 1e-4 and better."""
    import numpy as np
    from core.stats.fit_diagnostics import STEP_WIDTH
    n = np.asarray(counts, float)
    free_mu = mu == "free"
    z = np.asarray(z, float)

    def means(v):
        return model.means(model.T @ v[:model.k], v[model.k] if free_mu else mu)

    def moved(step):                 # the first of the halved steps that lowers -ln L; None without one
        nu0, t = means(z), 1.0
        while t > 1e-6:
            nu = means(z + t * step)
            if nu is not None and np.all(nu > 0) and nll_rise(nu, nu0, n) < 0.0:
                return z + t * step
            t /= 2.0
        return None
    unit = np.maximum(1.0, np.abs(z))
    for _ in range(60):
        try:
            g, step, info = _newton_step(model, z, n, mu)
            unit = 1e4 * STEP_WIDTH / np.sqrt(info)
            if not -g @ step > 1e-14:
                break
            to = moved(step)
            if to is None and free_mu:       # a negative yield where the background is 0: the background moves alone
                to = moved(_newton_step(model, z, n, mu, (model.k,))[1])
        except (np.linalg.LinAlgError, TypeError):
            break
        if to is None:
            break
        z = to
    return z, unit


def fit(model: Model, counts, mu: str | float | None = None, starts=()) -> dict:
    """Poisson fit of the model to the bin contents. mu: None (background only), "free" (signal yield fitted; needs
    model.signal) or a number (yield held). Returns theta, mu, nll, converged, verdict (fit_diagnostics), cov (of the
    free parameters, theta then mu, or None), means."""
    import numpy as np
    from scipy.optimize import minimize
    from core.stats.fit_diagnostics import EDM_TOL, resolved_fit
    n = np.asarray(counts, float)
    free_mu = mu == "free"
    held = None if mu in (None, "free") else float(mu)
    if (free_mu or held is not None) and model.signal is None:
        raise FamilyError("a signal yield needs the signal template")
    k = model.k
    T = model.T
    Tinv = np.linalg.inv(T)

    def nu_z(z):                     # z = (phi, mu): internal coordinates (Model.T)
        z = np.asarray(z, float)
        return model.means(T @ z[:k], z[k] if free_mu else held)

    def nll_z(z):
        return nll_value(nu_z(z), n)

    def to_z(c):
        c = list(c)
        return list(Tinv @ np.asarray(c[:k], float)) + c[k:]

    def big(z):
        v = nll_z(z)
        return v if math.isfinite(v) else 1e300

    analytic = model.basis is not None or model.family == "bernstein"

    def grad(z):                     # analytic gradient J^T (1 - n / nu) in z where the family allows it
        z = np.asarray(z, float)
        th = T @ z[:k]
        jb = model.background_jacobian(th)
        nu = nu_z(z)
        if jb is None or nu is None or np.any(nu <= 0):
            return np.zeros(len(z))
        r = 1.0 - n / nu
        g = list((jb @ T).T @ r)
        if free_mu:
            g.append(float(model.signal @ r))
        return np.asarray(g, float)

    cands = [to_z(s) for s in starts if s is not None]
    st = to_z(model.start(n))
    if free_mu:
        cands = [c if len(c) == k + 1 else list(c[:k]) + [0.0] for c in cands] + [st + [0.0]]
    else:
        cands = [list(c[:k]) for c in cands] + [st]
    best, clean = None, False
    for i0, z0 in enumerate(cands):
        if i0 == len(cands) - 1 and clean and len(cands) > 1:
            break                        # the default start only when no given start ended at a stationary point
        if not math.isfinite(nll_z(z0)):
            continue
        z = np.asarray(z0, float)
        for method in ("BFGS", "Nelder-Mead"):
            if method == "BFGS":
                r = minimize(big, z, method="BFGS", jac=grad if analytic else None, options={"gtol": 1e-7})
            else:
                if math.isfinite(nll_z(r.x)) and (r.success or (analytic and float(np.max(np.abs(grad(r.x)))) < 1e-4)):
                    clean = True
                    break                # Nelder-Mead only when BFGS did not end at a stationary point
                r = minimize(big, z, method="Nelder-Mead", options={"xatol": 1e-8, "fatol": 1e-10, "maxiter": 4000})
            if math.isfinite(nll_z(r.x)):
                z = r.x
                if best is None or r.fun < best[1]:
                    best = (list(map(float, r.x)), float(r.fun))
    if best is None:
        return {"theta": None, "mu": None, "nll": math.inf, "converged": False,
                "verdict": {"status": "failed", "reasons": ["invalid_start"]}, "cov": None, "means": None}
    want = "free" if free_mu else held

    def judged(start):
        """The fit in units of the errors from `start`, with -ln L taken above its value there."""
        z0, unit = _refined(model, start, n, want)
        nu0 = nu_z(z0)

        def rise(y):
            nu = nu_z(z0 + unit * np.asarray(y, float))
            return math.inf if nu is None or np.any(nu <= 0) else nll_rise(nu, nu0, n)
        r = resolved_fit(rise, [0.0] * len(z0))
        r.x = [float(v) for v in (z0 + unit * np.asarray(r.x) if r.fval <= 1e-9 else z0)]
        r.fval = nll_z(r.x)
        # the derivatives of the means decide where the differences of -ln L are lost (a direction without curvature)
        if r.ok or set(r.reasons) <= {"gradient_not_small", "line_search_stalled"}:
            small = _expected_decrease(model, r.x, n, want) <= EDM_TOL
            r.status, r.reasons = ("converged", []) if small else ("failed", r.reasons or ["gradient_not_small"])
        return r
    res = judged(best[0])
    if not res.ok:                   # stopped beside a point without a likelihood: from the end of the simple steps, and
        tries = [lambda: resolved_fit(nll_z, best[0]).x]          # with the background fitted alone first
        if free_mu:
            tries.append(lambda: to_z([*(fit(model, n)["theta"] or best[0][:k]), 0.0]))
        for start in tries:
            again = judged(start())
            if again.ok and again.fval <= res.fval + EDM_TOL:
                res = again
                break
    x = list(res.x)
    fx = nll_z(x)
    cov = None
    full = np.eye(len(x))
    full[:k, :k] = T
    if res.ok:
        try:
            c = _inverse(poisson_hessian(model, x, n, want))
            cov = None if c is None else full @ c @ full.T       # of (theta, mu)
        except np.linalg.LinAlgError:
            cov = None
    th = [float(v) for v in T @ np.asarray(x[:k], float)]
    m = x[k] if free_mu else held
    return {"theta": th, "mu": m, "nll": fx, "converged": bool(res.ok and cov is not None),
            "verdict": res.as_dict(), "cov": cov, "means": model.means(th, m), "x": th + x[k:]}


def response(model: Model, x, counts, free_mu: bool):
    """d x_hat / d n (parameters x = theta (+ mu) at the fit) for a Poisson fit: H^-1 G, G_ji = d nu_i / d x_j / nu_i."""
    import numpy as np
    n = np.asarray(counts, float)
    k = model.k
    full = np.eye(len(x))
    full[:k, :k] = model.T
    x = np.linalg.solve(full, np.asarray(x, float))      # internal coordinates (Model.T)
    nu = model.means(model.T @ x[:k], x[k] if free_mu else None)
    h = poisson_hessian(model, x, n, "free" if free_mu else None)
    return full @ np.linalg.solve(h, means_jacobian(model, x, free_mu) / nu[None, :])


# ============================================================================ tests between functions
def f_test(dev_small: float, dev_large: float, k_small: int, k_large: int, n_bins: int) -> dict:
    """F = ((D_s - D_l) / (k_l - k_s)) / (D_l / (n - k_l)) with Poisson deviances; p = P(F' >= F), F' ~ F(dk, n - k_l)."""
    from core.stats.tail_estimation import betainc
    dk, dof = k_large - k_small, n_bins - k_large
    if dk <= 0 or dof <= 0 or dev_large <= 0:
        return {"statistic": None, "p_value": None, "dof": [dk, dof]}
    f = max(0.0, (dev_small - dev_large) / dk) / (dev_large / dof)
    # the upper tail itself (1 - f_cdf rounds to 0 below 1e-16)
    p = betainc(dof / 2.0, dk / 2.0, dof / (dk * f + dof)) if f > 0 else 1.0
    return {"statistic": f, "p_value": p, "dof": [dk, dof]}


def wilks(dev_small: float, dev_large: float, k_small: int, k_large: int) -> dict:
    """q = D_s - D_l = 2 (NLL_s - NLL_l), p = P(chi2_dk >= q)."""
    from scipy.stats import chi2
    dk = k_large - k_small
    q = max(0.0, dev_small - dev_large)
    return {"statistic": q, "p_value": float(chi2.sf(q, dk)), "dof": [dk]}


def gof_p(dev: float, dof: int) -> float | None:
    from scipy.stats import chi2
    return float(chi2.sf(dev, dof)) if dof > 0 else None


# ============================================================================ spurious signal and envelope
def yield_scan(spec: dict, edges, template, masses, width: float, sqrt_s=None, template_variance=None,
               error: type[Exception] = FamilyError) -> dict:
    """Spurious-signal rows of one function on a background-only template: at each mass the signal-plus-background
    fit, its yield, error_data (sqrt of the yield's covariance from the Poisson Hessian, the template normalized to
    the data expectation) and error_mc (the template's MC variance propagated through the linear response; 0 without
    template_variance). Rows in the format of core.stats.spurious_signal."""
    import numpy as np
    model = Model(spec, edges, sqrt_s, error)
    n = np.asarray(template, float)
    bkg = fit(model, n, None)
    rows, failed = [], []
    prev = bkg["theta"]
    for m in masses:
        model.signal = signal_template(edges, m, width)
        r = fit(model, n, "free", [list(prev) + [0.0]] if prev is not None else ())
        if not r["converged"]:
            failed.append(float(m))
            continue
        err = math.sqrt(float(r["cov"][-1, -1]))
        emc = 0.0
        if template_variance is not None:
            g = response(model, r["x"], n, True)[-1]
            emc = math.sqrt(max(0.0, float(np.sum(g * g * np.asarray(template_variance, float)))))
        rows.append({"mass": float(m), "width": float(width), "yield": float(r["mu"]), "error_data": err,
                     "error_mc": emc})
        prev = r["theta"]
    return {"rows": rows, "failed_masses": failed, "background_fit": {"converged": bkg["converged"],
                                                                      "theta": bkg["theta"], "nll": bkg["nll"]}}


def envelope_profile(models: dict, counts, penalty: float, mu_grid=None) -> dict:
    """Discrete profiling (Dauncey, Kenzie, Wardle, Davies 2015): Lambda(mu) = min_f [2 NLL_f(mu) + penalty k_f]
    over the functions (each with its signal template set). Returns the best fit (mu_hat, function) and
    lam(mu), a callable of the envelope relative to its minimum."""
    fits = {lab: fit(m, counts, "free") for lab, m in models.items()}
    ok = {lab: f for lab, f in fits.items() if f["converged"]}
    if not ok:
        return {"fits": fits, "converged": False}
    pen = {lab: 2.0 * f["nll"] + penalty * models[lab].k for lab, f in ok.items()}
    best = min(pen, key=pen.__getitem__)
    lam0 = pen[best]
    cache = {lab: f["theta"] for lab, f in ok.items()}

    def lam(mu: float) -> tuple:
        vals = {}
        for lab, m in models.items():
            if lab not in ok:
                continue
            r = fit(m, counts, float(mu), [cache[lab]])
            if r["theta"] is None or not math.isfinite(r["nll"]):
                continue
            cache[lab] = r["theta"]
            vals[lab] = 2.0 * r["nll"] + penalty * m.k
        if not vals:
            return math.inf, None
        f = min(vals, key=vals.__getitem__)
        return vals[f] - lam0, f
    return {"fits": fits, "converged": True, "mu_hat": ok[best]["mu"], "best": best, "lambda_min": lam0,
            "penalized": pen, "lam": lam}


def envelope_interval(env: dict, level: float, step: float, max_steps: int = 200) -> tuple:
    """{mu: Lambda(mu) - min <= level} around mu_hat (brentq on each side). Raises FamilyError when no bracket."""
    from scipy.optimize import brentq
    mu0 = env["mu_hat"]

    def g(m):
        return env["lam"](m)[0] - level
    if g(mu0) > -0.5 * level:
        raise FamilyError("the conditional envelope at the best-fit yield is above the threshold (a fit failure)")
    ends = []
    for sign in (-1.0, 1.0):
        a, b = mu0, mu0 + sign * step
        i = 0
        while g(b) < 0:
            a, b = b, b + sign * step
            i += 1
            if i > max_steps:
                raise FamilyError("no bracket for the envelope interval end within the search range")
        lo_, hi_ = (b, a) if sign < 0 else (a, b)
        ends.append(brentq(g, lo_, hi_, xtol=1e-4 * max(step, 1e-9)))
    return ends[0], ends[1]
