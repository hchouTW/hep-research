"""Nonparametric smooth backgrounds: Gaussian process, penalized spline and kernel density estimate (hep-statistics
MOD-5). Needs NumPy and SciPy, imported inside the functions; skills/hep-statistics/scripts/nonparametric_background.py
is the command line.

Binned smoothers (gp, spline). A binned spectrum y_i (bin edges e_0 < ... < e_n) is modelled as
    y = r (F beta + g) + mu s + eps,   eps ~ N(0, V),   g ~ N(0, K(theta)),
with r a fixed smooth positive reference (Settings.reference: "log-quadratic", exp of a weighted quadratic fit of
log y with the bins within REFERENCE_WINDOW_WIDTHS signal widths of the mass left out, or "none", r = 1), F a
polynomial trend in x (plus optional extra columns, divided by r), s the unit-yield signal template (a Gaussian of
declared mass and width integrated over each bin), mu its yield, V the bin variances (given, or for counts the
iterated Poisson variance, below) and K the covariance of the smooth relative deviation. The fit runs in the scaled
space y / r (V / r r^T, columns / r), where the model is the plain y' = F beta + mu s' + g + eps'; the reference
makes one amplitude serve a spectrum falling by orders of magnitude:
- gp: squared exponential f^2 exp(-(x_i - x_j)^2 / (2 l^2)), theta = (log f, log l). The hyperparameter posterior is
  the one of the simulator calibration's GP (core/simcal/vmodel_infer.py Objective, reused here): restricted
  marginal likelihood (beta and mu integrated with a flat prior), Jeffreys measure of that likelihood, a Half-Normal
  weight on f, truncated to the declared bounds of l.
- spline: a cubic P-spline (Eilers and Marx) as a mixed model: B-spline basis on equally spaced knots, second-order
  difference penalty; its null space (straight lines) is in F, the penalized part is K = tau^2 Z Z^T (Z the B-spline
  basis times the penalty's non-null eigenvectors scaled by eigenvalue^-1/2, normalized to mean diagonal 1),
  theta = log tau, with the same prior construction (Jeffreys measure times a Half-Normal weight on tau).
Correctness conditions (spec Part B section 6.4 MOD-5):
- the signal cannot be absorbed: the GP length scale has a lower bound of a declared multiple of the signal width
  (the spline's knot spacing likewise), and the hyperparameters are fitted with the signal column in the model (mu
  integrated in the restricted likelihood) or on separate signal-free data;
- the hyperparameter uncertainty is propagated, never fixed and treated as exact: every result is the mixture over a
  grid of theta weighted by the posterior (law of total variance: Cov = E[Cov | theta] + Cov[E | theta]); the
  result at the posterior mode alone is reported next to it for comparison only;
- the spurious signal (the yield fitted on a background-only template, module spurious_signal) is measured with the
  same smoother and carried as a systematic.
The grid: the posterior mode (multistart L-BFGS-B within the bounds), its Laplace standard deviations, and GRID_POINTS
points per hyperparameter over mode +- 5 standard deviations (widened to 10 and 20 while the weight on a grid edge is
not small), clipped to the bounds (the full bounded range when the Laplace curvature is unusable). The posterior is
resolved when the effective number of grid points (1 / sum w^2) is >= MIN_GRID_ESS and the largest weight on a grid edge
that is not a declared bound is <= EDGE_WEIGHT_MAX of the largest weight.
Counts (kind "counts"): V starts at max(y, 1) and is replaced IRLS_ITERATIONS times by the fitted mean (floored at
0.5), which removes most of the Neyman-chi2 bias of V = y.

Unbinned smoother (kde): a Gaussian kernel density estimate of events on a bounded support [lo, hi] with optional
non-negative weights; boundary correction by reflection at both ends (without it the estimate at an edge of a flat
density is about half the truth); bandwidth by Silverman's rule 0.9 min(sd, IQR / 1.34) n_eff^-1/5, Scott's 1.06 sd
n_eff^-1/5, or a number; the smoothing bias h^2 f''/2 is estimated from the estimate itself; bin expectations are exact
integrals of the estimate (the bias is reported relative to the peak density); the covariance of the bin expectations
comes from a bootstrap of the events that re-selects a rule-based bandwidth in every replicate (so the bandwidth
uncertainty is propagated).

Usage:
    from core.stats import nonparametric as NP
    spec = NP.Spectrum(edges, y, kind="counts")
    res = NP.fit(spec, "gp", signal={"mass": 1.2, "width": 0.05}, settings=NP.Settings(length_factor=3.0))
    res["signal"]["yield"], res["signal"]["error"], res["background"]["mean"]
"""
from __future__ import annotations

import math

METHODS = ("gp", "spline")
KINDS = ("counts", "values")
TREND_ORDERS = (0, 1, 2)
LENGTH_FACTOR = 3.0        # [Proposal] lower bound of the GP length scale in signal widths
KNOT_FACTOR = 2.0          # [Proposal] lower bound of the spline knot spacing in signal widths
LENGTH_UPPER_RANGES = 2.0  # default upper bound of the GP length scale in units of the fit range
AMPLITUDE_FACTOR = 3.0     # [Proposal] Half-Normal scale of f (tau) = 3 x the RMS residual of the trend fit
GRID_POINTS = {"gp": 15, "spline": 41}
GRID_SPANS = (5.0, 10.0, 20.0)  # the grid widens until the edge weight is small (or reaches the bounds)
MIN_GRID_ESS = 5.0         # [Proposal]
EDGE_WEIGHT_MAX = 1e-3     # [Proposal]
IRLS_ITERATIONS = 2
REFERENCE_WINDOW_WIDTHS = 3.0  # [Proposal] bins within this many signal widths of the mass do not shape the reference
VARIANCE_FLOOR = 0.5
BOUNDARY_MODES = ("reflection", "none")
REFERENCES = ("log-quadratic", "none")
BANDWIDTH_RULES = ("silverman", "scott")
_BIG = 1e300


class NonparametricError(ValueError):
    """An input the smoothers cannot use (the command line maps it to exit 2)."""


# ----------------------------------------------------------------------------- inputs
def _finite_list(v) -> bool:
    return isinstance(v, (list, tuple)) and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                and math.isfinite(x) for x in v)


class Spectrum:
    """A binned spectrum: edges (n + 1, increasing), y (n), variance (n, > 0; None for counts: iterated Poisson)."""

    def __init__(self, edges, y, variance=None, kind: str = "counts"):
        if kind not in KINDS:
            raise NonparametricError(f"kind must be one of {', '.join(KINDS)}")
        if not (_finite_list(edges) and _finite_list(y)) or len(edges) != len(y) + 1 or len(y) < 5:
            raise NonparametricError("edges (n + 1 finite numbers) and y (n >= 5 finite numbers) are required")
        if any(b <= a for a, b in zip(edges, edges[1:])):
            raise NonparametricError("edges must be strictly increasing")
        if variance is not None:
            if not _finite_list(variance) or len(variance) != len(y) or min(variance) <= 0:
                raise NonparametricError(f"variance must be {len(y)} finite positive numbers")
        elif kind == "values":
            raise NonparametricError("kind values needs a variance per bin")
        if kind == "counts" and min(y) < 0:
            raise NonparametricError("counts cannot be negative")
        self.edges = [float(e) for e in edges]
        self.y = [float(v) for v in y]
        self.variance = None if variance is None else [float(v) for v in variance]
        self.kind = kind
        self.n = len(self.y)
        self.centers = [0.5 * (a + b) for a, b in zip(self.edges, self.edges[1:])]
        self.lo, self.hi = self.edges[0], self.edges[-1]

    @property
    def width(self) -> float:
        return self.hi - self.lo


class Settings:
    """The declared smoother settings (their canonical record is what a spurious-signal result must match)."""

    def __init__(self, trend_order: int = 1, length_factor: float = LENGTH_FACTOR, length_bounds=None,
                 knot_factor: float = KNOT_FACTOR, knot_spacing=None, amplitude_scale=None, extra_trend=None,
                 reference: str = "log-quadratic"):
        if trend_order not in TREND_ORDERS:
            raise NonparametricError(f"trend order must be one of {TREND_ORDERS}")
        self.trend_order = trend_order
        self.length_factor = float(length_factor)
        self.length_bounds = None if length_bounds is None else [float(length_bounds[0]), float(length_bounds[1])]
        self.knot_factor = float(knot_factor)
        self.knot_spacing = None if knot_spacing is None else float(knot_spacing)
        self.amplitude_scale = None if amplitude_scale is None else float(amplitude_scale)
        self.extra_trend = extra_trend  # list of columns (each n values) or None
        if reference not in REFERENCES:
            raise NonparametricError(f"reference must be one of {', '.join(REFERENCES)}")
        self.reference = reference
        if self.length_bounds is not None and not (0 < self.length_bounds[0] < self.length_bounds[1]):
            raise NonparametricError("length bounds must be 0 < lower < upper")
        if self.knot_spacing is not None and not self.knot_spacing > 0:
            raise NonparametricError("the knot spacing must be positive")
        if self.amplitude_scale is not None and not self.amplitude_scale > 0:
            raise NonparametricError("the amplitude scale must be positive")
        if not (self.length_factor > 0 and self.knot_factor > 0):
            raise NonparametricError("the length and knot factors must be positive")

    def record(self, method: str) -> dict:
        rec = {"method": method, "trend_order": self.trend_order, "reference": self.reference,
               "extra_trend_columns": 0 if not self.extra_trend else len(self.extra_trend)}
        if method == "gp":
            rec.update(length_factor=self.length_factor, length_bounds=self.length_bounds)
        else:
            rec.update(knot_factor=self.knot_factor, knot_spacing=self.knot_spacing)
        rec["amplitude_scale"] = self.amplitude_scale
        return rec


def gaussian_template(edges, mass: float, width: float):
    """Unit-yield Gaussian signal integrated over each bin (NumPy array, n)."""
    import numpy as np
    from scipy.special import ndtr
    e = (np.asarray(edges, float) - mass) / width
    return np.diff(ndtr(e))


def trend_basis(spec: Spectrum, order: int, extra=None):
    """Polynomial columns u^k, k = 0..order, u = (x - mid) / (half range), plus the extra columns."""
    import numpy as np
    x = np.asarray(spec.centers)
    u = (x - 0.5 * (spec.lo + spec.hi)) / (0.5 * spec.width)
    cols = [u ** k for k in range(order + 1)]
    for c in extra or []:
        if not _finite_list(c) or len(c) != spec.n:
            raise NonparametricError(f"every extra trend column has {spec.n} finite numbers")
        cols.append(np.asarray(c, float))
    F = np.column_stack(cols)
    if np.linalg.matrix_rank(F) < F.shape[1]:
        raise NonparametricError("the trend columns are linearly dependent")
    return F


def reference_shape(spec: Spectrum, V, mode: str, signal=None):
    """The fixed positive reference r of the relative-deviation model (background = r (trend + g)): log-quadratic
    is exp of a weighted least-squares quadratic in u fitted to log y (weights y^2 / V, the inverse variance of
    log y); none is r = 1. It is smooth on the scale of the fit range, far wider than any signal. With a signal the
    bins within REFERENCE_WINDOW_WIDTHS widths of its mass get weight 0: a reference that follows part of the peak
    would be a fixed background bump the deviation g is shrunk away from removing (the yield biased low)."""
    import numpy as np
    n = spec.n
    if mode == "none":
        return np.ones(n)
    y = np.asarray(spec.y, float)
    Vd = np.diag(V) if np.ndim(V) == 2 else np.asarray(V, float)
    if spec.kind == "counts":
        yy = np.maximum(y, 0.5)
    else:
        if np.any(y <= 0):
            raise NonparametricError("reference log-quadratic needs positive y in every bin; use reference none")
        yy = y
    x = np.asarray(spec.centers)
    u = (x - 0.5 * (spec.lo + spec.hi)) / (0.5 * spec.width)
    A = np.column_stack([np.ones(n), u, u * u])
    w = yy * yy / Vd
    if signal is not None:
        w = np.where(np.abs(x - float(signal["mass"])) < REFERENCE_WINDOW_WIDTHS * float(signal["width"]), 0.0, w)
        if np.count_nonzero(w) < 6:
            raise NonparametricError("fewer than 6 bins outside the signal window to fit the reference")
    coef = np.linalg.lstsq(A * np.sqrt(w)[:, None], np.log(yy) * np.sqrt(w), rcond=None)[0]
    return np.exp(A @ coef)


# ----------------------------------------------------------------------------- kernels
def squared_exponential_kernel(x, f: float, length: float):
    import numpy as np
    x = np.asarray(x, float)
    return f * f * np.exp(-0.5 * (x[:, None] - x[None, :]) ** 2 / (length * length))


def pspline_basis(spec: Spectrum, spacing: float):
    """(Z, null): the normalized penalized part of a cubic P-spline on knots of the given spacing (n x q), and the
    knot count. Z Z^T has mean diagonal 1; the penalty's null space (straight lines) is left to the trend."""
    import numpy as np
    from scipy.interpolate import BSpline
    m = knot_intervals(spec, spacing)
    step = spec.width / m
    k = 3
    t = np.r_[[spec.lo - step * i for i in range(k, 0, -1)], spec.lo + step * np.arange(m + 1),
              [spec.hi + step * i for i in range(1, k + 1)]]
    x = np.clip(np.asarray(spec.centers, float), spec.lo, spec.hi)
    B = BSpline.design_matrix(x, t, k).toarray()             # n x (m + 3)
    p = B.shape[1]
    D = np.diff(np.eye(p), n=2, axis=0)
    lam, U = np.linalg.eigh(D.T @ D)
    keep = lam > 1e-10 * lam.max()
    Z = B @ (U[:, keep] / np.sqrt(lam[keep]))
    Z /= math.sqrt(float(np.mean(np.einsum("ij,ij->i", Z, Z))))
    return Z, m


# ----------------------------------------------------------------------------- restricted likelihood
def restricted(y, Sigma, X):
    """-ln of the restricted marginal likelihood (X columns integrated with a flat prior), up to a constant, and the
    GLS pieces: {nll, b (coefficients), cov_b, cf (Cholesky of Sigma), Siy_res (Sigma^-1 (y - X b))}. None if
    Sigma or X^T Sigma^-1 X is not positive definite."""
    import numpy as np
    from scipy import linalg
    try:
        cf = linalg.cho_factor(Sigma, lower=True)
    except (linalg.LinAlgError, ValueError):
        return None
    SiX = linalg.cho_solve(cf, X)
    A = X.T @ SiX
    try:
        ca = linalg.cho_factor(A, lower=True)
    except (linalg.LinAlgError, ValueError):
        return None
    Siy = linalg.cho_solve(cf, y)
    b = linalg.cho_solve(ca, X.T @ Siy)
    res = y - X @ b
    Sires = linalg.cho_solve(cf, res)
    nll = 0.5 * (2.0 * float(np.log(np.diag(cf[0])).sum()) + 2.0 * float(np.log(np.diag(ca[0])).sum())
                 + float(res @ Sires))
    cov_b = linalg.cho_solve(ca, np.eye(A.shape[0]))
    return {"nll": nll, "b": b, "cov_b": cov_b, "cf": cf, "SiX": SiX, "Sires": Sires}


def _jeffreys_1d(Sigma, X, d_sigma):
    """0.5 log I for one hyperparameter: I = 0.5 tr(P d_sigma P d_sigma)."""
    import numpy as np
    from scipy import linalg
    cf = linalg.cho_factor(Sigma, lower=True)
    P = linalg.cho_solve(cf, np.eye(len(Sigma)))
    if X.shape[1]:
        B = P @ X
        P = P - B @ np.linalg.solve(X.T @ B, B.T)
    M = P @ d_sigma
    info = 0.5 * float(np.sum(M * M.T))
    return 0.5 * math.log(info) if info > 0 else None


class Model:
    """One smoother on one spectrum with fixed V and columns X (the signal column last when present)."""

    def __init__(self, method: str, spec: Spectrum, V, X, settings: Settings, signal=None, scale=None,
                 signal_column: bool | None = None, r=None):
        """V, X: in the scaled space of the reference r (y / r, V / r r^T, columns of the scaled model)."""
        import numpy as np
        self.method, self.spec, self.settings, self.signal = method, spec, settings, signal
        self.signal_column = (signal is not None) if signal_column is None else bool(signal_column)
        self.r = np.ones(spec.n) if r is None else np.asarray(r, float)
        self.y = np.asarray(spec.y, float) / self.r
        self.V = np.asarray(V, float)
        if self.V.ndim == 1:
            self.V = np.diag(self.V)
        self.X = X
        self.x = np.asarray(spec.centers, float)
        self.scale = scale
        if method == "gp":
            self.length_range = length_bounds(spec, settings, signal)
            from core.simcal import vmodel_infer as VI
            comp = {"z": self.x, "rows": np.arange(spec.n), "f_scale": scale, "bounds": tuple(self.length_range)}
            self.objective = VI.Objective(self.y, self.V, [comp], np.zeros_like(self.V), X)
            self.bounds = self.objective.bounds()
            self.names: tuple[str, ...] = ("log_f", "log_length")
        elif method == "spline":
            self.spacing = knot_spacing(spec, settings, signal)
            self.Z, self.knots = pspline_basis(spec, self.spacing)
            self.basis_outer = self.Z @ self.Z.T
            self.bounds = [(math.log(scale * 1e-6), math.log(scale * 1e2))]
            self.names = ("log_tau",)
        else:
            raise NonparametricError(f"method must be one of {', '.join(METHODS)}")

    def K(self, theta):
        if self.method == "gp":
            return squared_exponential_kernel(self.x, math.exp(theta[0]), math.exp(theta[1]))
        return math.exp(2 * theta[0]) * self.basis_outer

    def neg_log_posterior(self, theta) -> float:
        """-ln p(theta | y) + const (restricted likelihood, Jeffreys measure, Half-Normal weight)."""
        theta = [float(t) for t in theta]
        if any(not (lo - 1e-12 <= t <= hi + 1e-12) for t, (lo, hi) in zip(theta, self.bounds)):
            return _BIG
        if self.method == "gp":
            v = float(self.objective(theta))
            return v if math.isfinite(v) else _BIG
        K = self.K(theta)
        r = restricted(self.y, self.V + K, self.X)
        if r is None:
            return _BIG
        j = _jeffreys_1d(self.V + K, self.X, 2.0 * K)
        if j is None:
            return _BIG
        return r["nll"] - j + 0.5 * (math.exp(theta[0]) / self.scale) ** 2

    def at(self, theta) -> dict:
        """GLS coefficients, the background (trend plus smooth deviation, no signal) and its covariance at theta."""
        import numpy as np
        K = self.K(theta)
        r = restricted(self.y, self.V + K, self.X)
        if r is None:
            raise NonparametricError("the covariance is not positive definite at a grid point")
        from scipy import linalg
        nf = self.X.shape[1] - (1 if self.signal_column else 0)
        R = np.zeros_like(self.X)
        R[:, :nf] = self.X[:, :nf]
        KSiX = K @ r["SiX"]
        mean = R @ r["b"] + K @ r["Sires"]
        G = R - KSiX
        cov = K - K @ linalg.cho_solve(r["cf"], K) + G @ r["cov_b"] @ G.T
        cov = 0.5 * (cov + cov.T) * np.outer(self.r, self.r)
        return {"b": r["b"], "cov_b": r["cov_b"], "mean": self.r * mean, "cov": cov, "nll": r["nll"],
                "SiX": r["SiX"], "cf": r["cf"]}

    # ---------------------------------------------------------------- posterior grid
    def mode(self):
        import numpy as np
        from scipy import optimize
        best = None
        starts = []
        if self.method == "gp":
            lo_f, hi_f = self.bounds[0]
            lo_l, hi_l = self.bounds[1]
            for ff, fl in ((0.45, 0.15), (0.45, 0.5), (0.45, 0.85), (0.7, 0.5)):
                starts.append([lo_f + ff * (hi_f - lo_f), lo_l + fl * (hi_l - lo_l)])
        else:
            lo, hi = self.bounds[0]
            starts = [[lo + f * (hi - lo)] for f in (0.3, 0.6, 0.8, 0.9)]
        for s in starts:
            r = optimize.minimize(self.neg_log_posterior, np.asarray(s), method="L-BFGS-B", bounds=self.bounds)
            if best is None or r.fun < best.fun:
                best = r
        if best is None or not best.fun < _BIG:
            raise NonparametricError("no hyperparameter value gives a positive-definite covariance")
        return np.asarray(best.x, float), float(best.fun)

    def grid(self, points: int | None = None) -> dict:
        """The posterior grid: theta points, normalized weights, the mode, Laplace sd and the resolution checks."""
        import numpy as np
        from core.simcal.vmodel_infer import _hessian
        points = points or GRID_POINTS[self.method]
        x0, f0 = self.mode()
        h = 1e-3
        xs = np.array([min(max(v, lo + 2 * h), hi - 2 * h) for v, (lo, hi) in zip(x0, self.bounds)])
        H = _hessian(self.neg_log_posterior, xs, h)
        sd = None
        if np.all(np.isfinite(H)):
            try:
                lam = np.linalg.eigvalsh(H)
                if lam[0] > 0:
                    sd = np.sqrt(np.diag(np.linalg.inv(H)))
            except np.linalg.LinAlgError:
                sd = None
        for span in GRID_SPANS:
            g = self._grid_at(x0, sd, span, points)
            if g["edge_weight"] <= EDGE_WEIGHT_MAX or g["all_bounds"]:
                break
        thetas, w, ess, edge_rel, axes = g["thetas"], g["weights"], g["ess"], g["edge_weight"], g["axes"]
        return {"thetas": thetas, "weights": w, "mode": x0, "mode_nlp": f0, "sd": None if sd is None else sd,
                "ess": ess, "edge_weight": edge_rel, "axes": axes, "span_sd": span,
                "resolved": bool(ess >= MIN_GRID_ESS and edge_rel <= EDGE_WEIGHT_MAX)}

    def _grid_at(self, x0, sd, span: float, points: int) -> dict:
        import numpy as np
        d = len(x0)
        axes, edge_is_bound = [], []
        for i, (lo, hi) in enumerate(self.bounds):
            if sd is not None and np.isfinite(sd[i]) and sd[i] > 0:
                a, b = max(lo, x0[i] - span * sd[i]), min(hi, x0[i] + span * sd[i])
            else:
                a, b = lo, hi
            axes.append(np.linspace(a, b, points))
            edge_is_bound.append((a <= lo + 1e-12, b >= hi - 1e-12))
        mesh = np.meshgrid(*axes, indexing="ij")
        thetas = np.stack([m.ravel() for m in mesh], axis=1)
        nlp = np.array([self.neg_log_posterior(t) for t in thetas])
        ok = nlp < _BIG
        if not ok.any():
            raise NonparametricError("the hyperparameter posterior is zero on the whole grid")
        lw = -(nlp - nlp[ok].min())
        w = np.where(ok, np.exp(np.where(ok, lw, -np.inf)), 0.0)
        w /= w.sum()
        W = w.reshape(mesh[0].shape)
        edge = 0.0
        for i in range(d):
            for side, is_bound in zip((0, -1), edge_is_bound[i]):
                if not is_bound:
                    edge = max(edge, float(np.take(W, side, axis=i).max()))
        return {"thetas": thetas, "weights": w, "ess": float(1.0 / np.sum(w ** 2)),
                "edge_weight": edge / float(W.max()),
                "axes": axes, "all_bounds": all(a and b for a, b in edge_is_bound)}

    def marginal_quantiles(self, grid: dict, levels=(0.025, 0.158655, 0.5, 0.841345, 0.975)) -> dict:
        """Per hyperparameter: quantiles of exp(theta_i) from the grid weights (piecewise-linear CDF)."""
        import numpy as np
        out = {}
        for i, name in enumerate(self.names):
            vals = np.unique(grid["thetas"][:, i])
            mass = np.array([grid["weights"][grid["thetas"][:, i] == v].sum() for v in vals])
            cdf = np.cumsum(mass) - 0.5 * mass
            q = np.interp(levels, cdf, vals)
            out[name[4:]] = [math.exp(float(v)) for v in q]
        return out


def length_bounds(spec: Spectrum, settings: Settings, signal) -> list:
    """[lower, upper] of the GP length scale: lower = max(declared lower, factor x signal width)."""
    lo = hi = None
    if settings.length_bounds is not None:
        lo, hi = settings.length_bounds
    if signal is not None:
        lo = max(lo or 0.0, settings.length_factor * signal["width"]) if settings.length_bounds is None \
            else lo
    if lo is None:
        raise NonparametricError("declare the signal width or explicit length bounds: the lower bound of the length "
                                 "scale keeps the GP from absorbing structure at the signal scale")
    if hi is None:
        hi = LENGTH_UPPER_RANGES * spec.width
    if not hi > lo:
        raise NonparametricError(f"the length-scale upper bound {hi:g} must exceed the lower bound {lo:g}")
    return [float(lo), float(hi)]


def knot_intervals(spec: Spectrum, spacing: float) -> int:
    """Equal knot intervals over the range with a realized step >= the declared spacing (floor, at least 1): the
    guard holds for the step actually used (review r1 N1)."""
    return max(int(math.floor(spec.width / spacing + 1e-9)), 1)


def realized_knot_step(spec: Spectrum, spacing: float) -> float:
    return spec.width / knot_intervals(spec, spacing)


def knot_spacing(spec: Spectrum, settings: Settings, signal) -> float:
    if settings.knot_spacing is not None:
        s = settings.knot_spacing
    elif signal is not None:
        s = settings.knot_factor * signal["width"]
    else:
        raise NonparametricError("declare the signal width or an explicit knot spacing: the knot spacing keeps the "
                                 "spline from absorbing structure at the signal scale")
    if s > spec.width:
        raise NonparametricError("the knot spacing exceeds the fit range")
    return float(s)


def default_scale(y, V, F) -> float:
    """Half-Normal scale of f (tau): AMPLITUDE_FACTOR x the RMS residual of the weighted trend fit, at least the
    median bin error (in the scaled space of the reference)."""
    import numpy as np
    y = np.asarray(y, float)
    w = 1.0 / np.diag(V)
    A = F.T @ (F * w[:, None])
    beta = np.linalg.solve(A, F.T @ (w * y))
    rms = float(np.sqrt(np.mean((y - F @ beta) ** 2)))
    return float(max(AMPLITUDE_FACTOR * rms, math.sqrt(float(np.median(np.diag(V))))))


# ----------------------------------------------------------------------------- the binned fit
def _mixture(model: Model, grid: dict, with_signal: bool) -> dict:
    """Law of total variance over the grid (only points with weight > 1e-12 of the total are evaluated)."""
    import numpy as np
    w = grid["weights"]
    use = np.flatnonzero(w > 1e-12)
    ws = w[use] / w[use].sum()
    n = model.spec.n
    m1 = np.zeros(n)
    m2 = np.zeros((n, n))
    mu1 = mu2 = var_mu = 0.0
    for wi, t in zip(ws, grid["thetas"][use]):
        r = model.at(t)
        m1 += wi * r["mean"]
        m2 += wi * (r["cov"] + np.outer(r["mean"], r["mean"]))
        if with_signal:
            mu, v = float(r["b"][-1]), float(r["cov_b"][-1, -1])
            mu1 += wi * mu
            mu2 += wi * mu * mu
            var_mu += wi * v
    cov = m2 - np.outer(m1, m1)
    out = {"mean": m1, "cov": 0.5 * (cov + cov.T), "points_used": int(len(use))}
    if with_signal:
        out.update(mu=mu1, var_within=var_mu, var_between=max(mu2 - mu1 * mu1, 0.0))
    return out


def build_model(method: str, spec: Spectrum, settings: Settings, signal=None, V=None,
                signal_column: bool = True, r=None) -> Model:
    """signal: the declared peak (it sets the length or knot bound); signal_column False leaves its column out
    (hyperparameters on signal-free data). r: the reference (default: reference_shape of this spectrum)."""
    import numpy as np
    if method == "spline" and settings.trend_order < 1:
        raise NonparametricError("the spline's unpenalized straight line needs trend order >= 1")
    if V is None:
        V = np.asarray(spec.variance if spec.variance is not None else np.maximum(spec.y, 1.0), float)
    Vm = np.diag(V) if np.ndim(V) == 1 else np.asarray(V, float)
    if r is None:
        r = reference_shape(spec, Vm, settings.reference)
    r = np.asarray(r, float)
    F = trend_basis(spec, settings.trend_order, None)
    cols = [F] + [np.asarray(c, float)[:, None] / r[:, None] for c in (settings.extra_trend or [])]
    if settings.extra_trend:
        for c in settings.extra_trend:
            if not _finite_list(c) or len(c) != spec.n:
                raise NonparametricError(f"every extra trend column has {spec.n} finite numbers")
    use_signal = signal is not None and signal_column
    if use_signal:
        cols.append((gaussian_template(spec.edges, signal["mass"], signal["width"]) / r)[:, None])
    X = np.column_stack(cols)
    if np.linalg.matrix_rank(X) < X.shape[1]:
        raise NonparametricError("the trend and signal columns are linearly dependent")
    Vs = Vm / np.outer(r, r)
    nf = X.shape[1] - (1 if use_signal else 0)
    ys = np.asarray(spec.y, float) / r
    scale = settings.amplitude_scale or default_scale(ys, Vs, X[:, :nf])
    return Model(method, spec, Vs, X, settings, signal, scale, signal_column=use_signal, r=r)


def fit(spec: Spectrum, method: str, signal=None, settings: Settings | None = None, hyper_spec: Spectrum | None = None,
        grid_points: int | None = None) -> dict:
    """The background (and signal yield) with the hyperparameter uncertainty propagated (module docstring).
    hyper_spec: separate signal-free data on the same binning whose posterior replaces the fit's own (declared
    signal-free by the caller)."""
    import numpy as np
    settings = settings or Settings()
    if signal is not None:
        _check_signal(signal)
    V = None
    iterations = IRLS_ITERATIONS if (spec.kind == "counts" and spec.variance is None) else 0
    V0 = np.asarray(spec.variance if spec.variance is not None else np.maximum(spec.y, 1.0), float)
    r = reference_shape(spec, V0, settings.reference, signal)
    sig_t = gaussian_template(spec.edges, signal["mass"], signal["width"]) if signal is not None else 0.0
    for _ in range(iterations):  # IRLS of the Poisson variance at the posterior mode (the grid only at the end)
        m = build_model(method, spec, settings, signal, V, r=r)
        at = m.at(m.mode()[0])
        pred = at["mean"] + (float(at["b"][-1]) * sig_t if signal is not None else 0.0)
        V = np.maximum(pred, VARIANCE_FLOOR)
    model = build_model(method, spec, settings, signal, V, r=r)
    if hyper_spec is not None:
        hmodel = build_model(method, hyper_spec, settings, signal, signal_column=False)
        hmodel = Model(method, hyper_spec, hmodel.V, hmodel.X, settings, signal, model.scale, signal_column=False,
                       r=hmodel.r)
        grid = hmodel.grid(grid_points)
    else:
        grid = model.grid(grid_points)
    mix = _mixture(model, grid, signal is not None)
    mode_r = model.at(grid["mode"])
    bkg_err = np.sqrt(np.clip(np.diag(mix["cov"]), 0, None))
    resid = np.asarray(spec.y) - mix["mean"]
    if signal is not None:
        resid = resid - mix["mu"] * gaussian_template(spec.edges, signal["mass"], signal["width"])
    out = {"method": method, "settings": settings.record(method), "bins": spec.n,
           "variance_model": ("given" if spec.variance is not None else
                              f"counts: max(y, 1) then the fitted mean (floor {VARIANCE_FLOOR}), "
                              f"{IRLS_ITERATIONS} iterations at the posterior mode"),
           "background": {"mean": mix["mean"].tolist(), "error": bkg_err.tolist(), "covariance": mix["cov"].tolist()},
           "residuals": resid.tolist(),
           "hyperparameters": _hyper_record(model, grid, mix, hyper_spec is not None),
           "_grid": grid, "_model": model}
    if method == "gp":
        out["length_bounds"] = list(model.length_range)
    else:
        out["knot_spacing"] = model.spacing
        out["knot_intervals"] = model.knots
    if signal is not None:
        err = math.sqrt(mix["var_within"] + mix["var_between"])
        out["signal"] = {"mass": signal["mass"], "width": signal["width"], "yield": mix["mu"], "error": err,
                         "error_within": math.sqrt(mix["var_within"]), "error_between": math.sqrt(mix["var_between"]),
                         "yield_at_mode": float(mode_r["b"][-1]),
                         "error_at_mode": math.sqrt(float(mode_r["cov_b"][-1, -1]))}
    return out


def _hyper_record(model: Model, grid: dict, mix: dict, separate: bool) -> dict:
    rec = {"names": [n[4:] for n in model.names], "mode": [math.exp(float(v)) for v in grid["mode"]],
           "quantiles": model.marginal_quantiles(grid), "quantile_levels": [0.025, 0.158655, 0.5, 0.841345, 0.975],
           "grid_points": int(len(grid["weights"])), "grid_points_used": mix["points_used"],
           "effective_grid_points": grid["ess"], "edge_weight": grid["edge_weight"], "resolved": grid["resolved"],
           "propagated": "mixture over the posterior grid (law of total variance)",
           "prior": ("Jeffreys measure of the restricted likelihood x Half-Normal(scale) weight on the amplitude, "
                     "truncated to the bounds"),
           "amplitude_scale": model.scale,
           "fitted_on": "separate signal-free data" if separate else
           ("this spectrum with the signal column in the model" if model.signal is not None else "this spectrum")}
    if model.method == "gp":
        import numpy as np
        lo = math.log(model.length_range[0])
        near = grid["thetas"][:, 1] < lo + math.log(1.25)
        rec["weight_near_lower_length_bound"] = float(np.sum(grid["weights"][near]))
    return rec


def _check_signal(signal) -> None:
    if not isinstance(signal, dict) or not all(isinstance(signal.get(k), (int, float)) and
                                               not isinstance(signal.get(k), bool) and math.isfinite(signal[k])
                                               for k in ("mass", "width")) or signal["width"] <= 0:
        raise NonparametricError("signal is {mass, width > 0} (a Gaussian peak)")


def window_margin(spec: Spectrum, mass: float, width: float) -> float:
    """Distance of the signal mass to the nearer edge of the fit range, in signal widths."""
    return min(mass - spec.lo, spec.hi - mass) / width


# ----------------------------------------------------------------------------- signal scan (spurious signal)
def yield_scan(template: Spectrum, method: str, masses, width: float, settings: Settings, data_variance,
               template_variance=None, grid_points: int | None = None) -> dict:
    """The yield fitted at each mass on a background-only template (MOD-3 and MOD-5 spurious signal), for one signal
    width. The hyperparameter posterior is taken from the template without a signal column (signal-free data by
    construction; the length or knot bound is the one the signal width implies) with the data-like weights
    data_variance; at each mass the signal yield is the posterior mixture of the GLS estimates. Each row: mass,
    width, yield, error_data (its error with the data variance, hyperparameter uncertainty included), error_mc (the
    template's own statistical error propagated through the same linear estimator; 0 without template_variance)."""
    import numpy as np
    spec = Spectrum(template.edges, template.y, data_variance, kind="values")
    sig = {"mass": float(masses[0]), "width": float(width)}
    bmodel = build_model(method, spec, settings, sig, signal_column=False)
    grid = bmodel.grid(grid_points)
    w = grid["weights"]
    use = np.flatnonzero(w > 1e-12)
    ws = w[use] / w[use].sum()
    smooth = _mixture(bmodel, grid, False)["mean"]
    Vd = np.asarray(data_variance, float)
    Vmc = None if template_variance is None else np.asarray(template_variance, float)
    ty = np.asarray(template.y, float)
    nf = bmodel.X.shape[1]
    F = trend_basis(spec, settings.trend_order, None)
    rows, A = [], []
    Ks = [bmodel.K(t) for t in grid["thetas"][use]]
    for m in masses:
        wd = float(width)
        rm = reference_shape(spec, Vd, settings.reference, {"mass": float(m), "width": wd})  # as the fit would
        cols = [F] + [np.asarray(c, float)[:, None] / rm[:, None] for c in (settings.extra_trend or [])]
        X = np.column_stack(cols + [(gaussian_template(spec.edges, m, wd) / rm)[:, None]])
        assert X.shape[1] == nf + 1
        Vm = np.diag(Vd / rm ** 2)
        ym = ty / rm
        a_mix = np.zeros(spec.n)
        mu1 = mu2 = var = 0.0
        for wi, K in zip(ws, Ks):
            r = restricted(ym, Vm + K, X)
            if r is None:
                raise NonparametricError("the covariance is not positive definite at a grid point")
            a = (r["cov_b"] @ r["SiX"].T)[-1] / rm     # mu-hat = a^T y on the unscaled template
            mu = float(a @ ty)
            a_mix += wi * a
            mu1 += wi * mu
            mu2 += wi * mu * mu
            var += wi * float(r["cov_b"][-1, -1])
        A.append(a_mix)
        mc = 0.0 if Vmc is None else float(a_mix @ (Vmc * a_mix))   # the mixture is linear in y for a fixed grid
        rows.append({"mass": float(m), "width": float(wd), "yield": mu1,
                     "error_data": math.sqrt(var + max(mu2 - mu1 * mu1, 0.0)), "error_mc": math.sqrt(mc)})
    return {"rows": rows, "smooth_template": (smooth * 1.0).tolist(), "grid": grid, "model": bmodel, "A": np.asarray(A)}


def scan_toy_maxima(scan: dict, template: Spectrum, masses, width: float, template_variance, toys: int, rng) -> list:
    """max over the masses of |yield(toy) - yield(smooth template)| for templates fluctuated by their own
    statistical variance around the smoothed template (hyperparameter grid of the template kept fixed): the
    distribution of the upward bias of the scan maximum from template statistics alone."""
    import numpy as np
    smooth = np.asarray(scan["smooth_template"], float)
    sd = np.sqrt(np.asarray(template_variance, float))
    A = scan["A"]                                 # per mass, the linear map of the mixture yield
    base = A @ smooth
    out = []
    for _ in range(toys):
        yt = smooth + sd * rng.standard_normal(template.n)
        out.append(float(np.max(np.abs(A @ yt - base))))
    return out


# ----------------------------------------------------------------------------- kernel density estimate
def bandwidth(events, weights, rule):
    """Silverman 0.9 min(sd, IQR/1.34) n_eff^-1/5, Scott 1.06 sd n_eff^-1/5 (weighted), or the number given."""
    import numpy as np
    if not isinstance(rule, str):
        return float(rule)
    x = np.asarray(events, float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, float)
    w = w / w.sum()
    n_eff = 1.0 / float(np.sum(w ** 2))
    mean = float(np.sum(w * x))
    sd = math.sqrt(float(np.sum(w * (x - mean) ** 2)))
    if rule == "scott":
        return 1.06 * sd * n_eff ** -0.2
    order = np.argsort(x)
    cw = np.cumsum(w[order])
    q1, q3 = np.interp([0.25, 0.75], cw - 0.5 * w[order], x[order])
    spread = min(sd, (q3 - q1) / 1.34) if q3 > q1 else sd
    return 0.9 * spread * n_eff ** -0.2


def _kde_parts(x, w, h, lo, hi, reflect: bool):
    import numpy as np
    xs = [x]
    if reflect:
        xs += [2 * lo - x, 2 * hi - x]
    return np.concatenate(xs), np.concatenate([w] * len(xs)), h


def kde_density(events, weights, h, lo, hi, at, reflect=True, derivative=0):
    """The estimate (or its second derivative) at the points `at`, normalized on [lo, hi] for reflect=True (the
    uncorrected estimate leaks mass beyond the edges, which is its boundary bias)."""
    import numpy as np
    x = np.asarray(events, float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, float)
    w = w / w.sum()
    pts, wts, _ = _kde_parts(x, w, h, lo, hi, reflect)
    z = (np.asarray(at, float)[:, None] - pts[None, :]) / h
    phi = np.exp(-0.5 * z * z) / math.sqrt(2 * math.pi)
    if derivative == 2:
        phi = phi * (z * z - 1.0) / (h * h)
    return (phi * wts[None, :]).sum(axis=1) / h


def kde_bin_probabilities(events, weights, h, edges, reflect=True):
    import numpy as np
    from scipy.special import ndtr
    x = np.asarray(events, float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, float)
    w = w / w.sum()
    lo, hi = float(edges[0]), float(edges[-1])
    pts, wts, _ = _kde_parts(x, w, h, lo, hi, reflect)
    cdf = (ndtr((np.asarray(edges, float)[:, None] - pts[None, :]) / h) * wts[None, :]).sum(axis=1)
    return np.diff(cdf)


def kde(events, edges, weights=None, rule="silverman", reflect=True, resamples=199, rng=None) -> dict:
    """Bin expectations of a KDE on the support [edges[0], edges[-1]] with a bootstrap covariance (module docstring)."""
    import numpy as np
    x = np.asarray(events, float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, float)
    total = float(w.sum())
    lo, hi = float(edges[0]), float(edges[-1])
    h = bandwidth(x, None if weights is None else w, rule)
    if not h > 0:
        raise NonparametricError("the bandwidth is zero (every event has the same value?)")
    centers = 0.5 * (np.asarray(edges[1:], float) + np.asarray(edges[:-1], float))
    prob = kde_bin_probabilities(x, w, h, edges, reflect)
    dens = kde_density(x, w, h, lo, hi, centers, reflect)
    d2 = kde_density(x, w, h, lo, hi, centers, reflect, derivative=2)
    bias = 0.5 * h * h * d2
    rel_bias = float(np.max(np.abs(bias)) / dens.max()) if dens.max() > 0 else 0.0   # relative to the peak density
    boot_rows = []
    rng = rng or np.random.default_rng(0)
    n = len(x)
    for _ in range(resamples):
        idx = rng.integers(0, n, n)
        xb, wb = x[idx], w[idx]
        hb = bandwidth(xb, None if weights is None else wb, rule)
        if not hb > 0:
            continue
        boot_rows.append(float(wb.sum()) * kde_bin_probabilities(xb, wb, hb, edges, reflect))
    boot = np.asarray(boot_rows)
    cov = np.cov(boot, rowvar=False) if len(boot) > 1 else np.full((len(prob), len(prob)), np.nan)
    wn = w / w.sum()
    return {"bandwidth": h, "n_events": n, "n_eff": float(1.0 / np.sum(wn ** 2)), "total_weight": total,
            "density": dens.tolist(), "expected": (total * prob).tolist(),
            "expected_error": np.sqrt(np.clip(np.diag(cov), 0, None)).tolist(), "covariance": cov.tolist(),
            "bias_estimate": bias.tolist(), "max_relative_bias": rel_bias, "replicates": int(len(boot)),
            "mass_inside_support": float(prob.sum())}
