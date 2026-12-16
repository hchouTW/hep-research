#!/usr/bin/env python3
"""Fit results that carry their convergence status, and a record of every fit a computation made.

newton_fit() is the damped Newton search with numerical derivatives that the shape, goodness-of-fit and two-POI
likelihoods use. Its steps are unchanged; what it adds is a verdict. After the search stops, the gradient and
Hessian are evaluated at the returned point and the fit is "converged" only if

- the value is finite (an invalid domain, such as a negative Poisson mean, is +inf and never accepted),
- the Hessian of the free parameters is positive definite (a flat or downward direction fails), and
- the estimated distance to the minimum EDM = g^T H^-1 g / 2 is at most EDM_TOL.

Otherwise it is "failed", with machine-readable reasons: invalid_domain, invalid_domain_nearby,
hessian_not_positive_definite, gradient_not_small, max_iterations, line_search_stalled. A minimum on a boundary of the
parameter space is not judged by this interior criterion: the caller checks it with the constrained (KKT) condition,
see boundary_kkt().

EDM_TOL = 1e-5 in units of the negative log-likelihood is the threshold ROOT's Minuit2 applies with its default
tolerance (EDM < 0.002 * 0.01 * UP, UP = 0.5); a test statistic q = 2 Delta NLL is then known to about 2e-5, far below
the z^2 = 2.7 that defines a 95% limit. DNLL_TOL = 1e-4 is the largest global-minus-conditional NLL violation accepted
as floating-point and EDM noise (five times EDM_TOL); larger violations trigger a refit or a failure.

FitLog counts fits by context ("observed" for the data being reported, "toy" for pseudo-experiments) so a result can
state how many fits failed and why, and the CLI can set its status and exit code from it.

Numerical guards shared by every engine (hep-statistics R7a; the numerical-guard layer of the plan):

- Hessian rules (hessian_report). The verdict also classifies the free-parameter Hessian by its eigenvalues:
  positive-definite; ill-conditioned (positive definite with condition number above COND_MAX: the fit stays
  converged and carries the warning hessian_ill_conditioned, so a caller reports profile intervals rather than
  Hessian errors); indefinite (an eigenvalue below -ZERO_EIG_REL times the largest: a saddle point or not yet a
  minimum, failed, reason hessian_negative_eigenvalue besides hessian_not_positive_definite); singular (an
  eigenvalue within ZERO_EIG_REL of zero: a flat direction or a non-quadratic minimum, failed, reason
  hessian_singular; whether the parameters are identified is then decided by a profile scan, profile_scan()). The
  zero tolerance of a finite-difference Hessian is NOISE_FACTOR times its noise measured as the difference of the
  estimates at steps h and 2h (_fd_noise), floored at the rounding of one evaluation (NOISE_FLOOR eps |f| / h^2,
  since one draw of the difference can be small by chance), so a large |f| alone does not make a well-conditioned
  Hessian singular and an exactly flat direction is not taken for a small positive curvature.
- Boundary minima (boundary_minimum, one or several bounds). The first-order KKT sign test of boundary_kkt(), then
  the second-order conditions: under strict complementarity (the outward derivative clearly nonzero) the Hessian of
  the free parameters must be positive definite; over the free parameters and the weakly active bounds (derivative
  within the EDM tolerance of zero) the Hessian must be positive on every feasible direction: positive definite, or
  a positive-definite free block with a copositive Schur complement over the weak bounds; the bounded rows are
  estimated with one-sided differences from the feasible side (the likelihood need not exist beyond the bound).
  Checking the two blocks separately, or several bounds one at a time, is not enough. A zero eigenvalue is not
  decided here: reason boundary_hessian_singular, and the identifiability profile scan decides.
- Multistart (multistart, start_points, n_starts). The standard-library form of the multistart of core/simcal/fit.py
  (section 7.4 there): max(2d, 16) low-discrepancy starts in a box, the converged endpoints grouped into basins by a
  barrier on the straight segment between them (MULTISTART_BARRIER in NLL units, simcal's tau_bar = 0.1 in -2 ln L
  without noise), the lowest basin reported with ties within MULTISTART_TIE broken in the lexicographic order of x,
  flags multimodal and tie. core/simcal keeps its own implementation (NumPy, scrambled Sobol) unchanged.
- Identifiability (profile_scan). A parameter is identified when its profile -ln L rises by at least FLAT_DELTA_NLL
  (0.5, the one-dimensional 68% level) somewhere in the declared range; otherwise the result field is
  identified: false and the scan itself is the result (for example unconstrained over the whole range). An engine
  with its own minimizer passes it as profile_scan(fit=...) (hep-statistics R7b: isotope_fraction.py).
- Boundary-minimum ledger item (hep-statistics R7b). FitLog.boundary_minimum(regime) counts the valid boundary
  minima of each context; boundary_ledger_item() turns the observed ones into the assumption-ledger item
  boundary-minimum (source numerical-guard, result pass, summary true) that the migrated tools write.

Standard library only.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from core.stats._linalg import cholesky, jacobi_eigh, solve

EDM_TOL = 1e-5
DNLL_TOL = 1e-4
INVALID = math.inf
COND_MAX = 1e6          # [Proposal] condition number above which a positive-definite Hessian is ill-conditioned
#                        (a finite-difference Hessian at h = 1e-4 resolves relative eigenvalues to about 1e-7)
ZERO_EIG_REL = 1e-9     # [Proposal] an eigenvalue within this fraction of the largest |eigenvalue| counts as zero
FLAT_DELTA_NLL = 0.5         # [Proposal] profile rise below which a parameter is not identified over its declared range
MULTISTART_BARRIER = 0.05   # NLL rise on the segment between two endpoints that separates basins (simcal: 0.1 in -2lnL)
MULTISTART_TIE = 0.005      # basins within this NLL of the lowest are tied (simcal tau_tie 0.01 in -2 ln L)
SEGMENT_POINTS = 19         # interior points of the segment test (as core/simcal/fit.py)
NOISE_FACTOR = 3.0          # [Proposal] multiple of the measured noise of a finite-difference Hessian that counts as 0
NOISE_FLOOR = 1.0           # [Proposal] floor of that noise, in units of eps max(1, |f|) / (h_i h_j) (one evaluation)
COPOSITIVE_MAX = 12         # [Proposal] weakly active bounds above which copositivity (2^k subsets) is not decided
_EPS = 2.220446049250313e-16


class FitError(ValueError):
    """Raised by the linear algebra inside the fit (caught: a singular step is retried with more damping)."""


@dataclass
class FitResult:
    x: list
    fval: float
    status: str                       # "converged" | "failed"
    reasons: list = field(default_factory=list)
    iterations: int = 0
    edm: float | None = None
    stop: str = ""                    # why the search stopped: step_small, no_improvement, max_iterations, invalid_start
    warnings: list = field(default_factory=list)   # converged fits only: hessian_ill_conditioned
    hessian: dict | None = None       # hessian_report() of the free parameters at x (None when not evaluated)

    @property
    def ok(self) -> bool:
        return self.status == "converged"

    def as_dict(self) -> dict:
        out = {"status": self.status, "reasons": list(self.reasons), "iterations": self.iterations,
               "edm": self.edm, "stop": self.stop, "fval": self.fval if math.isfinite(self.fval) else None}
        if self.warnings:
            out["warnings"] = list(self.warnings)
        if self.hessian is not None:
            keys = ("class", "min_eigenvalue", "max_eigenvalue", "condition_number")
            out["hessian"] = {k: self.hessian[k] for k in keys}
        return out


def hessian_report(hess, noise=None) -> dict:
    """Eigenvalue classification of a symmetric Hessian (module docstring): class positive-definite,
    ill-conditioned, singular or indefinite, the extreme eigenvalues and the condition number (None unless positive
    definite) of its unit-diagonal form (scaled: True; the raw matrix when a diagonal entry is not positive), and the
    unit eigenvectors of the zero eigenvalues in the original coordinates (null_vectors, the flat directions).
    noise: optional matrix of the absolute error of each entry (a finite-difference Hessian: the difference of the
    estimates at steps h and 2h, _fd_noise); an eigenvalue of the unit-diagonal form within NOISE_FACTOR times the
    largest scaled entry error also counts as zero, so an exactly flat direction is not taken for a tiny positive
    curvature made of rounding noise."""
    n = len(hess)
    if n == 0:
        return {"class": "positive-definite", "min_eigenvalue": None, "max_eigenvalue": None, "condition_number": 1.0,
                "null_vectors": []}
    if any(not math.isfinite(v) for row in hess for v in row):
        return {"class": "indefinite", "min_eigenvalue": None, "max_eigenvalue": None, "condition_number": None,
                "null_vectors": [], "note": "non-finite entry"}
    sym = [[0.5 * (hess[i][j] + hess[j][i]) for j in range(n)] for i in range(n)]
    diag = [sym[i][i] for i in range(n)]
    if any(v < 0 for v in diag):
        cls_forced = "indefinite"
    elif any(v == 0 for v in diag):
        cls_forced = "singular"
    else:
        cls_forced = None
    # eigenvalues of the unit-diagonal form D^-1/2 H D^-1/2, so the classification does not depend on the units of
    # the parameters (a Hessian diag(1e6, 1e-6) is well conditioned); the raw matrix when a diagonal entry is <= 0
    sc = [1.0 / math.sqrt(v) for v in diag] if cls_forced is None else [1.0] * n
    unit = [[sym[i][j] * sc[i] * sc[j] for j in range(n)] for i in range(n)]
    vals, vecs = jacobi_eigh(unit, criterion="frobenius")
    top = max(abs(v) for v in vals)
    zero = ZERO_EIG_REL * top
    if noise is not None:
        scaled = [abs(noise[i][j]) * sc[i] * sc[j] for i in range(n) for j in range(n)]
        scaled = [v for v in scaled if math.isfinite(v)]   # _fd_noise keeps entries finite; a caller's NaN is ignored
        if scaled:
            zero = max(zero, NOISE_FACTOR * max(scaled))
    lo, hi = vals[0], vals[-1]
    if top == 0.0 or lo < -zero:
        cls = "singular" if top == 0.0 else "indefinite"
    elif lo <= zero:
        cls = "singular"
    else:
        cls = "ill-conditioned" if hi / lo > COND_MAX else "positive-definite"
    if cls_forced == "indefinite" or (cls_forced == "singular" and cls != "indefinite"):
        cls = cls_forced
    null = []
    for c in range(n):
        if abs(vals[c]) <= zero:
            v = [vecs[r][c] * sc[r] for r in range(n)]
            norm = math.sqrt(sum(t * t for t in v)) or 1.0
            null.append([t / norm for t in v])
    return {"class": cls, "min_eigenvalue": lo, "max_eigenvalue": hi,
            "condition_number": hi / lo if lo > zero else None, "null_vectors": null,
            "scaled": cls_forced is None, "zero_tolerance": zero}


def _derivatives(f, x, free, fx, mult: float = 1.0):
    h = {i: mult * 1e-4 * max(1.0, abs(x[i])) for i in free}

    def at(d):
        z = list(x)
        for i, v in d.items():
            z[i] += v
        return f(z)
    g = [(at({i: h[i]}) - at({i: -h[i]})) / (2 * h[i]) for i in free]
    hess = [[0.0] * len(free) for _ in free]
    for a, i in enumerate(free):
        hess[a][a] = (at({i: h[i]}) - 2 * fx + at({i: -h[i]})) / h[i] ** 2
        for b2 in range(a + 1, len(free)):
            j = free[b2]
            v = (at({i: h[i], j: h[j]}) - at({i: h[i], j: -h[j]}) - at({i: -h[i], j: h[j]}) + at({i: -h[i], j: -h[j]})) / (4 * h[i] * h[j])
            hess[a][b2] = hess[b2][a] = v
    return g, hess


def _fd_noise(a, b, fx: float, steps) -> list:
    """Entry-wise error estimate of a finite-difference Hessian a (steps h) from the same estimate b at steps 2h: the
    rounding error of a second difference scales as 1/h^2 and its truncation error as h^2, so |a - b| measures the
    noise actually present in f. One draw of that difference can be small by chance, so it is floored at the
    rounding of a single evaluation, NOISE_FLOOR * eps * max(1, |f|) / (h_i h_j); a non-finite entry of b (f not
    defined at the doubled step) falls back to the a-priori bound 4 eps max(1, |f|) / (h_i h_j). The floor is
    relative to |f|, not to the size of the summands: an NLL formed as a difference of large sums with |f| near 0
    can round above it, and then only the measured difference covers that noise."""
    fn = _EPS * max(1.0, abs(fx)) if math.isfinite(fx) else math.inf
    out = []
    for i, (ra, rb) in enumerate(zip(a, b)):
        row = []
        for j, (u, v) in enumerate(zip(ra, rb)):
            scale = fn / (steps[i] * steps[j])
            d = abs(u - v)
            row.append(max(d, NOISE_FLOOR * scale) if math.isfinite(d) else 4.0 * scale)
        out.append(row)
    return out


def _verdict(f, x, free, fx, stop, iterations, edm_tol) -> FitResult:
    reasons = []
    if not math.isfinite(fx):
        return FitResult(list(x), fx, "failed", ["invalid_domain"], iterations, None, stop)
    if not free:
        return FitResult(list(x), fx, "converged", [], iterations, 0.0, stop)
    g, hess = _derivatives(f, x, free, fx)
    if not all(math.isfinite(v) for v in g) or not all(math.isfinite(v) for r in hess for v in r):
        reasons.append("invalid_domain_nearby")
    edm = None
    report = None
    warnings = []
    if not reasons:
        # the noise of the finite-difference Hessian, measured: the same estimate at the doubled step
        _, hess2 = _derivatives(f, x, free, fx, 2.0)
        report = hessian_report(hess, _fd_noise(hess, hess2, fx, [1e-4 * max(1.0, abs(x[i])) for i in free]))
        try:
            cholesky(hess, "Hessian", error=FitError)
        except FitError:
            reasons.append("hessian_not_positive_definite")
            # the refinement: a negative eigenvalue (saddle, or not yet at the minimum) or a zero one (flat direction:
            # the identifiability profile scan decides); a matrix the factorization refuses but whose eigenvalues are
            # all clearly positive keeps only the original reason
            if report["class"] == "indefinite":
                reasons.append("hessian_negative_eigenvalue")
            elif report["class"] == "singular":
                reasons.append("hessian_singular")
        else:
            step = solve(hess, [[v] for v in g], error=FitError, what="Hessian")
            edm = 0.5 * sum(gv * s[0] for gv, s in zip(g, step))
            if not edm <= edm_tol:
                reasons.append("gradient_not_small")
            if report["class"] in ("ill-conditioned", "singular"):
                warnings.append("hessian_ill_conditioned")
    if reasons:
        if stop == "max_iterations":
            reasons.append("max_iterations")
        elif stop == "no_improvement":
            reasons.append("line_search_stalled")
    return FitResult(list(x), fx, "failed" if reasons else "converged", reasons, iterations, edm, stop,
                     warnings if not reasons else [], report)


def newton_fit(f, x0, fixed_first: bool = False, max_iter: int = 60, edm_tol: float = EDM_TOL) -> FitResult:
    """Minimize f over x (damped Newton, numerical derivatives) and judge convergence (module docstring).
    With fixed_first the first coordinate is held and excluded from the verdict."""
    x = list(x0)
    free = list(range(1 if fixed_first else 0, len(x)))
    fx = f(x)
    lam = 1e-3
    stop, it = "max_iterations", 0
    if max_iter <= 0:
        return _verdict(f, x, free, fx, "max_iterations", 0, edm_tol)
    for it in range(1, max_iter + 1):  # noqa: B007 (it is the iteration count reported after the loop)
        g, hess = _derivatives(f, x, free, fx)
        improved = False
        dx = math.inf
        for _try in range(12):
            try:
                step = solve([[hess[a][c] + (lam * (1 + abs(hess[a][a])) if a == c else 0.0) for c in range(len(free))]
                              for a in range(len(free))], [[-v] for v in g], error=FitError, what="damped Hessian")
            except Exception:  # a singular or overflowing step: retry with more damping
                lam *= 10.0
                continue
            z = list(x)
            for a, i in enumerate(free):
                z[i] += step[a][0]
            fz = f(z)
            if fz < fx:
                dx = max(abs(step[a][0]) for a in range(len(free)))
                x, fx, lam, improved = z, fz, max(lam / 5.0, 1e-9), True
                break
            lam *= 10.0
        if not improved:
            stop = "no_improvement"
            break
        if dx < 1e-9:
            stop = "step_small"
            break
    return _verdict(f, x, free, fx, stop, it, edm_tol)


def boundary_kkt(f, x, index: int, bound: float, scale: float = 1.0, tol: float = 1e-4) -> tuple[bool, float]:
    """KKT check of a minimum on the lower bound x[index] = bound: the one-sided derivative into the allowed region
    must not be negative (beyond tol * scale). Returns (ok, derivative). The other coordinates are assumed to be at
    their conditional minimum (checked by that fit's own verdict), so by the envelope theorem the partial derivative
    equals the derivative of the profile."""
    h = 1e-6 * max(1.0, abs(bound)) / max(scale, 1e-12)
    z = list(x)
    z[index] = bound + h
    fz, f0 = f(z), f(x)
    d = (fz - f0) / h
    return (math.isfinite(d) and d >= -tol * max(scale, 1.0)), d


@dataclass
class BoundaryResult:
    """boundary_minimum(): ok only when the first- and second-order conditions hold (module docstring)."""
    ok: bool
    derivative: float | list[float]   # boundary_kkt's one-sided derivative into the allowed region (a list for k > 1)
    regime: str                       # strict, weakly-active, or not-a-minimum (first-order test failed)
    reasons: list = field(default_factory=list)
    hessian: dict | None = None       # hessian_report() of the matrix the second-order test used
    needs_profile_scan: bool = False  # a zero eigenvalue: identifiability is decided by profile_scan()
    warnings: list = field(default_factory=list)   # ok results only: boundary_hessian_singular (within rounding noise)

    def as_dict(self) -> dict:
        out = {"ok": self.ok, "derivative": self.derivative, "regime": self.regime, "reasons": list(self.reasons)}
        if self.warnings:
            out["warnings"] = list(self.warnings)
        if self.hessian is not None:
            out["hessian_class"] = self.hessian["class"]
            out["min_eigenvalue"] = self.hessian["min_eigenvalue"]
        if self.needs_profile_scan:
            out["needs_profile_scan"] = True
        return out


def _as_list(v, k: int) -> list:
    return list(v) if isinstance(v, (list, tuple)) else [v] * k


def _copositive(m, zero: float) -> str:
    """Copositivity of a small symmetric matrix m (d^T m d >= 0 for every d >= 0), by Kaplan's criterion: m is
    copositive unless a principal submatrix has an eigenvector with all entries of one sign and a negative
    eigenvalue. Returns "violated" (a descent direction inside the cone, eigenvalue below -zero), "singular" (the
    smallest such eigenvalue within zero of 0: the second-order test cannot decide) or "copositive". Undecided
    ("singular") as well when zero or an entry is not finite, or above COPOSITIVE_MAX bounds (2^k subsets)."""
    k = len(m)
    if k > COPOSITIVE_MAX or not math.isfinite(zero) or any(not math.isfinite(v) for row in m for v in row):
        return "singular"
    worst = math.inf
    for mask in range(1, 1 << k):
        sub = [i for i in range(k) if mask >> i & 1]
        vals, vecs = jacobi_eigh([[m[i][j] for j in sub] for i in sub], criterion="frobenius")
        for c, lam in enumerate(vals):
            col = [vecs[r][c] for r in range(len(sub))]
            if all(t > 0 for t in col) or all(t < 0 for t in col):
                worst = min(worst, lam)
    if worst < -zero:
        return "violated"
    return "singular" if worst <= zero else "copositive"


def _schur(mat, nf: int) -> list:
    """Schur complement H_WW - H_WF H_FF^-1 H_FW of the trailing block of mat (the first nf rows are F)."""
    hff = [row[:nf] for row in mat[:nf]]
    hwf = [row[:nf] for row in mat[nf:]]
    sol = solve(hff, [list(col) for col in zip(*hwf)], error=FitError, what="free Hessian")
    k = len(mat) - nf
    return [[mat[nf + a][nf + c] - sum(hwf[a][t] * sol[t][c] for t in range(nf)) for c in range(k)] for a in range(k)]


def boundary_minimum(f, x, index, bound, free=None, *, upper=False, scale=1.0, tol: float = 1e-4,
                     edm_tol: float = EDM_TOL, free_verified: bool = False) -> BoundaryResult:
    """First- and second-order conditions of a minimum with one or several coordinates on a bound.

    index, bound, upper, scale: one value, or lists of equal length for several bounded coordinates (each lower, or
    upper with upper=True). free: the indices of the other free coordinates (default every other coordinate). First
    order: boundary_kkt for each bound (the outward derivative into the allowed region must not be negative beyond
    tol * scale). A bound is weakly active when that derivative, estimated to second order from the feasible side
    with a step 1e-4 max(1, |bound|) / min(scale, 1), is at most max(sqrt(2 edm_tol H_bb), tol * max(scale, 1)) (the
    drop the unconstrained quadratic could still give is within the EDM tolerance; H_bb is the one-sided curvature).
    Second order: the strictly active coordinates stay on their bounds; over the free coordinates F and the weakly
    active ones W the Hessian must be positive definite on every direction with d_W >= 0. Without weakly active
    bounds that is the free-parameter Hessian (skipped with free_verified=True, when the caller's conditional fit at
    the bound already passed newton_fit's verdict there). With them: the full Hessian over F and W positive definite
    suffices; otherwise H_FF must be positive definite and the Schur complement H_WW - H_WF H_FF^-1 H_FW copositive
    (_copositive, Kaplan's criterion over 2^k subsets; for one bound simply positive; above COPOSITIVE_MAX = 12
    weakly active bounds, or with a non-finite entry, not decided: boundary_hessian_singular and
    needs_profile_scan). The bounded rows use one-sided differences from the feasible side (the likelihood need not
    exist beyond the bound); the zero tolerance comes from the noise measured at the doubled step. Checking the
    bounds one at a time is not enough. A matrix the test cannot decide (an eigenvalue within noise of zero) gives
    reason boundary_hessian_singular and needs_profile_scan; one that factorizes but has such an eigenvalue stays ok
    with that warning and needs_profile_scan (as the interior verdict)."""
    n = len(x)
    idx = _as_list(index, 1)
    k = len(idx)
    bnd, upp, scl = _as_list(bound, k), _as_list(upper, k), _as_list(scale, k)
    if not len(bnd) == len(upp) == len(scl) == k:
        raise ValueError("boundary_minimum: index, bound, upper and scale need equal lengths")
    free = [i for i in (range(n) if free is None else free) if i not in idx]
    flip = [i for i, u in zip(idx, upp) if u]
    if flip:
        def g(z):
            w = list(z)
            for i in flip:
                w[i] = -w[i]
            return f(w)
        y = list(x)
        for i in flip:
            y[i] = -x[i]
        nb = [-b if u else b for b, u in zip(bnd, upp)]
        return boundary_minimum(g, y, idx if k > 1 else idx[0], nb if k > 1 else nb[0], free, scale=scl if k > 1
                                else scl[0], tol=tol, edm_tol=edm_tol, free_verified=free_verified)
    derivs = []
    for i, b, sc_i in zip(idx, bnd, scl):
        ok1, d = boundary_kkt(f, x, i, b, sc_i, tol)
        derivs.append(d)
        if not ok1:
            return BoundaryResult(False, derivs[0] if k == 1 else derivs, "not-a-minimum", ["boundary_kkt_violated"])
    deriv = derivs[0] if k == 1 else derivs
    f0 = f(x)

    def at(shift: dict):
        z = list(x)
        for i, v in shift.items():
            z[i] += v
        return f(z)
    # the bound step grows when the scale of the derivative is small (a coordinate whose natural unit is large, as
    # boundary_kkt), and stays at 1e-4 otherwise: a smaller step only adds rounding noise to the second differences
    hb = {i: 1e-4 * max(1.0, abs(b)) / min(max(s_i, 1e-12), 1.0) for i, b, s_i in zip(idx, bnd, scl)}
    weak = []
    for i, s_i in zip(idx, scl):
        f1, f2 = at({i: hb[i]}), at({i: 2 * hb[i]})
        hbb = (f2 - 2 * f1 + f0) / hb[i] ** 2
        d2 = (-3 * f0 + 4 * f1 - f2) / (2 * hb[i])
        if not (math.isfinite(hbb) and math.isfinite(d2)):
            return BoundaryResult(False, deriv, "weakly-active", ["invalid_domain_nearby"])
        if d2 <= max(math.sqrt(2.0 * edm_tol * max(hbb, 0.0)), tol * max(s_i, 1.0)):
            weak.append(i)
    regime = "weakly-active" if weak else "strict"
    if not weak and (free_verified or not free):
        return BoundaryResult(True, deriv, "strict")

    def matrix(mult: float):
        hf = {i: mult * 1e-4 * max(1.0, abs(x[i])) for i in free}
        hw = {i: mult * hb[i] for i in weak}
        block = _derivatives(f, x, free, f0, mult)[1] if free else []
        nf = len(free)
        mat = [list(block[a]) + [0.0] * len(weak) for a in range(nf)] + [[0.0] * (nf + len(weak)) for _ in weak]
        for a, i in enumerate(weak):
            r = nf + a
            mat[r][r] = (at({i: 2 * hw[i]}) - 2 * at({i: hw[i]}) + f0) / hw[i] ** 2
            for c, j in enumerate(free):   # one-sided in the bound, central in the free coordinate
                v = ((at({i: hw[i], j: hf[j]}) - at({i: hw[i], j: -hf[j]})) - (at({j: hf[j]}) - at({j: -hf[j]}))) \
                    / (2 * hf[j] * hw[i])
                mat[r][c] = mat[c][r] = v
            for c2 in range(a + 1, len(weak)):   # one-sided in both bounds
                j = weak[c2]
                v = (at({i: hw[i], j: hw[j]}) - at({i: hw[i]}) - at({j: hw[j]}) + f0) / (hw[i] * hw[j])
                mat[r][nf + c2] = mat[nf + c2][r] = v
        return mat
    mat = matrix(1.0)
    if any(not math.isfinite(v) for row in mat for v in row):
        return BoundaryResult(False, deriv, regime, ["invalid_domain_nearby"])
    mat2 = matrix(2.0)
    steps = [1e-4 * max(1.0, abs(x[i])) for i in free] + [hb[i] for i in weak]
    noise = _fd_noise(mat, mat2, f0, steps)
    report = hessian_report(mat, noise)
    try:
        cholesky(mat, "boundary Hessian", error=FitError)
    except FitError:
        pass
    else:
        if report["class"] == "singular":   # factorizable, but an eigenvalue within noise of zero
            return BoundaryResult(True, deriv, regime, [], report, True, ["boundary_hessian_singular"])
        return BoundaryResult(True, deriv, regime, [], report)
    nf = len(free)
    if weak and nf:
        hff = [row[:nf] for row in mat[:nf]]
        rep_ff = hessian_report(hff, [row[:nf] for row in noise[:nf]])
        try:
            cholesky(hff, "free Hessian", error=FitError)
        except FitError:
            report = rep_ff   # a descent (or flat) direction among the free coordinates alone
        else:
            schur = _schur(mat, nf)
            floor = [row[nf:] for row in noise[nf:]]
            try:   # the noise of the Schur complement itself: the same complement at the doubled steps
                s2 = _schur(mat2, nf)
                s_noise = [[max(abs(u - v), w) if math.isfinite(u - v) else w for u, v, w in zip(ra, rb, rf)]
                           for ra, rb, rf in zip(schur, s2, floor)]
            except FitError:
                s_noise = floor
            report = hessian_report(schur, s_noise)
    elif weak:
        schur = mat
    if weak and (not nf or report is not rep_ff):
        sw = [schur[a][a] for a in range(len(weak))]
        unit = ([[schur[a][c] / math.sqrt(sw[a] * sw[c]) for c in range(len(weak))] for a in range(len(weak))]
                if all(v > 0 for v in sw) else schur)
        verdict = _copositive(unit, report.get("zero_tolerance") or 0.0)
        if verdict == "copositive":   # the negative curvature points out of the feasible cone: a valid minimum
            return BoundaryResult(True, deriv, regime, [], report)
        if verdict == "singular":
            return BoundaryResult(False, deriv, regime, ["boundary_hessian_singular"], report, True)
        return BoundaryResult(False, deriv, regime, ["boundary_second_order_violated"], report)
    if report["class"] == "singular":
        return BoundaryResult(False, deriv, regime, ["boundary_hessian_singular"], report, True)
    return BoundaryResult(False, deriv, regime, ["boundary_second_order_violated"], report)


def profile_scan(f, x_hat, index: int, lo: float, hi: float, *, points: int = 21, flat_dnll: float = FLAT_DELTA_NLL,
                 max_iter: int = 60, fit=None, grid=None) -> dict:
    """Profile of f along coordinate index over [lo, hi] (the other coordinates refitted by newton_fit at each
    point, warm-started from the last converged one; fit(g, start), if given, replaces newton_fit and returns an
    object with ok, x and fval, for an engine with its own minimizer and verdict (hep-statistics R7b), for example a
    bounded simplex search) and the identifiability verdict. grid, if given, replaces the points equally spaced
    values (sorted, inside [lo, hi]; for example with the best-fit value added, R7b). Only converged points count:
    dnll is measured from the lowest of them (and f(x_hat)), None at a failed or undefined point. identified: True
    when the converged profile rises by at least flat_dnll; False when every point converged and it does not; None
    (inconclusive) otherwise. below_x_hat: how far the profile falls below f(x_hat) (more than DNLL_TOL: x_hat was
    not the minimum, noted). Returns {"method": "profile-scan", "grid", "dnll", "identified", "flat_dnll",
    "failed_points", "below_x_hat", "note"}."""
    if points < 2 or not hi > lo:
        raise ValueError("profile_scan needs points >= 2 and hi > lo")
    if grid is not None:
        grid = [float(v) for v in grid]
        if len(grid) < 2 or grid != sorted(grid) or grid[0] < lo or grid[-1] > hi:
            raise ValueError("profile_scan grid needs at least 2 sorted values inside [lo, hi]")
    f_hat = f(list(x_hat))
    others = [i for i in range(len(x_hat)) if i != index]
    if grid is None:
        grid = [lo + (hi - lo) * k / (points - 1) for k in range(points)]
    start = [x_hat[i] for i in others]
    vals, failed = [], 0
    for v in grid:
        def g(z, v=v):
            w = list(x_hat)
            w[index] = v
            for i, zi in zip(others, z):
                w[i] = zi
            return f(w)
        if others:
            r = newton_fit(g, start, max_iter=max_iter) if fit is None else fit(g, start)
            if r.ok:
                start = list(r.x)
                val = r.fval
            else:
                failed += 1
                val = None
        else:
            val = g([])
        vals.append(val if val is not None and math.isfinite(val) else None)
    finite = [v for v in vals if v is not None]
    base = min(finite + ([f_hat] if math.isfinite(f_hat) else [])) if finite or math.isfinite(f_hat) else 0.0
    dnll = [None if v is None else v - base for v in vals]
    below = (f_hat - base) if math.isfinite(f_hat) else None
    rises = bool(finite) and max(finite) - base >= flat_dnll
    complete = not failed and len(finite) == len(vals)
    identified = True if rises else (False if complete else None)
    note = ("the converged profile rises by at least flat_dnll in the range" if rises else
            "unconstrained over the whole range: no point estimate; the scan is the result" if identified is False
            else "an inner fit failed or the likelihood is undefined at a point: identifiability not decided")
    if below is not None and below > DNLL_TOL:
        note += f"; the profile falls {below:.3g} below f(x_hat): x_hat is not the minimum"
    return {"method": "profile-scan", "grid": grid, "dnll": dnll, "identified": identified, "flat_dnll": flat_dnll,
            "failed_points": failed, "below_x_hat": below, "note": note}


# ----------------------------------------------------------------------------- multistart
def n_starts(d: int) -> int:
    """Number of starts for d free parameters: max(2d, 16), as core/simcal/fit.py."""
    return max(2 * d, 16)


_PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61, 67, 71, 73, 79, 83, 89, 97)


def start_points(box, n: int, seed: int) -> list:
    """n low-discrepancy points in box = [(lo, hi), ...]: the Halton sequence (bases the first primes) with a seeded
    random shift modulo 1 (Cranley-Patterson rotation), so different seeds give different, equally uniform designs.
    The standard-library counterpart of simcal's scrambled Sobol starts."""
    import random
    d = len(box)
    if d > len(_PRIMES):
        raise ValueError(f"start_points supports at most {len(_PRIMES)} dimensions")
    rng = random.Random(seed)
    shift = [rng.random() for _ in range(d)]
    out = []
    for k in range(1, n + 1):
        u = []
        for j in range(d):
            b, f_, r, i = _PRIMES[j], 1.0, 0.0, k
            while i > 0:
                f_ /= b
                r += f_ * (i % b)
                i //= b
            u.append((r + shift[j]) % 1.0)
        out.append([lo + uj * (hi - lo) for uj, (lo, hi) in zip(u, box)])
    return out


@dataclass
class MultistartResult:
    best: FitResult
    basins: list                      # [{"x", "fval", "delta_nll", "starts"}] lowest first
    flags: list                       # multimodal (two or more basins), tie (the lowest basins within MULTISTART_TIE)
    n_starts: int
    n_converged: int
    failed_reasons: dict

    def as_dict(self) -> dict:
        return {"n_starts": self.n_starts, "n_converged": self.n_converged, "flags": list(self.flags),
                "basins": [{"x": list(b["x"]), "delta_nll": b["delta_nll"], "starts": b["starts"]}
                           for b in self.basins],
                "failed_reasons": dict(self.failed_reasons), "best": self.best.as_dict()}


def _separated(f, a, b, barrier: float, points: int) -> bool:
    top = max(f(list(a)), f(list(b)))
    for k in range(1, points + 1):
        t = k / (points + 1)
        v = f([(1 - t) * ai + t * bi for ai, bi in zip(a, b)])
        if not math.isfinite(v) or v > top + barrier:
            return True
    return False


def multistart(f, starts, *, fit=None, barrier: float = MULTISTART_BARRIER, tie: float = MULTISTART_TIE,
               segment_points: int = SEGMENT_POINTS) -> MultistartResult:
    """Fit f from every start (fit(f, start) -> FitResult; default newton_fit) and report the lowest converged
    minimum with its basins (module docstring). With no converged start, best is the lowest failed fit with the
    reason no_start_converged added."""
    from collections import Counter as _Counter
    fit = fit or (lambda fun, s: newton_fit(fun, s))
    results = [fit(f, list(s)) for s in starts]
    conv = sorted((r for r in results if r.ok), key=lambda r: r.fval)
    failed = _Counter(reason for r in results if not r.ok for reason in r.reasons)
    if not conv:
        finite = [r for r in results if math.isfinite(r.fval)] or results
        worst = min(finite, key=lambda r: r.fval)
        best = FitResult(list(worst.x), worst.fval, "failed", list(worst.reasons) + ["no_start_converged"],
                         worst.iterations, worst.edm, worst.stop, [], worst.hessian)
        return MultistartResult(best, [], [], len(results), 0, dict(failed))
    basins: list = []
    for r in conv:
        for b in basins:
            if not _separated(f, b["x"], r.x, barrier, segment_points):
                b["starts"] += 1
                break
        else:
            basins.append({"x": list(r.x), "fval": r.fval, "starts": 1, "result": r})
    low = basins[0]["fval"]
    for b in basins:
        b["delta_nll"] = b["fval"] - low
    tied = sorted((b for b in basins if b["delta_nll"] <= tie), key=lambda b: tuple(b["x"]))
    best = tied[0]["result"]
    flags = (["multimodal"] if len(basins) >= 2 else []) + (["tie"] if len(tied) >= 2 else [])
    out = [{k: v for k, v in b.items() if k != "result"} for b in basins]
    return MultistartResult(best, out, flags, len(results), len(conv), dict(failed))


class FitLog:
    """Counts of fits and their failure reasons, by context ("observed" or "toy"), plus named events."""

    def __init__(self) -> None:
        self.context = "observed"
        self.fits: Counter = Counter()
        self.failed: Counter = Counter()
        self.reasons: dict[str, Counter] = {"observed": Counter(), "toy": Counter()}
        self.events: Counter = Counter()
        self.warned: dict[str, Counter] = {"observed": Counter(), "toy": Counter()}
        self.boundary: dict[str, Counter] = {"observed": Counter(), "toy": Counter()}

    def record(self, r: FitResult) -> FitResult:
        self.fits[self.context] += 1
        if r.ok and getattr(r, "warnings", None):
            self.warned.setdefault(self.context, Counter()).update(r.warnings)
        if not r.ok:
            self.failed[self.context] += 1
            self.reasons.setdefault(self.context, Counter()).update(r.reasons)
        return r

    def fail(self, reason: str) -> None:
        """A failure found outside a single fit (for example the global minimum above a conditional one)."""
        self.failed[self.context] += 1
        self.reasons.setdefault(self.context, Counter())[reason] += 1

    def boundary_minimum(self, regime: str) -> None:
        """A valid boundary minimum (boundary_minimum ok) of the current context, by regime (strict or weakly-active):
        the evidence of the boundary-minimum ledger item (hep-statistics R7b, boundary_ledger_item)."""
        self.boundary.setdefault(self.context, Counter())[regime] += 1

    def failures(self, context: str | None = None) -> int:
        return self.failed[context or self.context]

    def summary(self) -> dict:
        out = {c: {"fits": self.fits[c], "failed": self.failed[c], "reasons": dict(self.reasons.get(c, {}))}
               for c in ("observed", "toy")}
        for c in ("observed", "toy"):
            if self.warned.get(c):   # converged fits with a warning (hessian_ill_conditioned); absent when none
                out[c]["warnings"] = dict(self.warned[c])
            if self.boundary.get(c):  # valid boundary minima by regime (R7b); absent when none
                out[c]["boundary_minima"] = dict(self.boundary[c])
        out["events"] = dict(self.events)
        return out


def boundary_ledger_item(parameters, minima: dict | None, *, note: str | None = None) -> dict | None:
    """The boundary-minimum item of the assumption ledger (source numerical-guard, result pass, listed in the summary)
    for the valid boundary minima of the reported fit (hep-statistics R7b; plan section 3.7): minima is the count by
    regime ({"strict": n, "weakly-active": m}, FitLog.summary()["observed"]["boundary_minima"]); None when there is
    none. A valid boundary minimum is a correct result, but its Hessian errors do not apply: intervals there come from
    a toy-calibrated profile likelihood ratio or Feldman-Cousins, never from the Hessian."""
    if not minima or not any(minima.values()):
        return None
    return {"name": "boundary-minimum", "source": "numerical-guard", "result": "pass", "action": "none",
            "summary": True, "evidence": {"parameters": list(parameters), "minima": dict(minima)},
            "note": note or ("the reported fit stopped on a parameter bound where the first- and second-order "
                             "Karush-Kuhn-Tucker conditions hold (a valid boundary minimum): no Hessian error applies "
                             "there; use a toy-calibrated profile likelihood ratio or Feldman-Cousins interval")}
