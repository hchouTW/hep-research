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
  hessian_singular; whether the parameters are identified is then decided by a profile scan, profile_scan()).
- Boundary minima (boundary_minimum). The first-order KKT sign test of boundary_kkt(), then the second-order
  conditions: under strict complementarity (the outward derivative clearly nonzero) the Hessian of the free
  parameters must be positive definite; when the bound is weakly active (the derivative within the EDM tolerance of
  zero) the full Hessian of the free parameters plus the bounded one must be positive definite, its bounded row
  estimated with one-sided differences from the feasible side (the likelihood need not exist beyond the bound).
  Checking the two blocks separately is not enough. A zero eigenvalue is not decided here: reason
  boundary_hessian_singular, and the identifiability profile scan decides.
- Multistart (multistart, start_points, n_starts). The standard-library form of the multistart of core/simcal/fit.py
  (section 7.4 there): max(2d, 16) low-discrepancy starts in a box, the converged endpoints grouped into basins by a
  barrier on the straight segment between them (MULTISTART_BARRIER in NLL units, simcal's tau_bar = 0.1 in -2 ln L
  without noise), the lowest basin reported with ties within MULTISTART_TIE broken in the lexicographic order of x,
  flags multimodal and tie. core/simcal keeps its own implementation (NumPy, scrambled Sobol) unchanged.
- Identifiability (profile_scan). A parameter is identified when its profile -ln L rises by at least FLAT_DELTA_NLL
  (0.5, the one-dimensional 68% level) somewhere in the declared range; otherwise the result field is
  identified: false and the scan itself is the result (for example unconstrained over the whole range).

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
COND_MAX = 1e8          # [Proposal] condition number above which a positive-definite Hessian is ill-conditioned
ZERO_EIG_REL = 1e-9     # [Proposal] an eigenvalue within this fraction of the largest |eigenvalue| counts as zero
FLAT_DELTA_NLL = 0.5         # [Proposal] profile rise below which a parameter is not identified over its declared range
MULTISTART_BARRIER = 0.05   # NLL rise on the segment between two endpoints that separates basins (simcal: 0.1 in -2lnL)
MULTISTART_TIE = 0.005      # basins within this NLL of the lowest are tied (simcal tau_tie 0.01 in -2 ln L)
SEGMENT_POINTS = 19         # interior points of the segment test (as core/simcal/fit.py)
NOISE_FACTOR = 10.0         # [Proposal] multiple of a finite-difference Hessian entry's rounding error that counts as 0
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
    noise: optional matrix of the absolute rounding error of each entry (a finite-difference Hessian, see _verdict);
    an eigenvalue of the unit-diagonal form within NOISE_FACTOR times the largest scaled entry error also counts as
    zero, so an exactly flat direction is not taken for a tiny positive curvature made of rounding noise."""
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
        zero = max(zero, NOISE_FACTOR * max(abs(noise[i][j]) * sc[i] * sc[j] for i in range(n) for j in range(n)))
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


def _derivatives(f, x, free, fx):
    h = {i: 1e-4 * max(1.0, abs(x[i])) for i in free}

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
        # rounding error of the central second differences of _derivatives: about 4 eps |f| / (h_i h_j)
        h = [1e-4 * max(1.0, abs(x[i])) for i in free]
        fn = 4.0 * _EPS * max(1.0, abs(fx))
        report = hessian_report(hess, [[fn / (hi * hj) for hj in h] for hi in h])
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
    derivative: float                 # boundary_kkt's one-sided derivative into the allowed region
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


def boundary_minimum(f, x, index: int, bound: float, free=None, *, upper: bool = False, scale: float = 1.0,
                     tol: float = 1e-4, edm_tol: float = EDM_TOL, free_verified: bool = False) -> BoundaryResult:
    """First- and second-order conditions of a minimum with x[index] on a bound (lower, or upper with upper=True).

    free: the indices of the other free coordinates (default every coordinate but index). First order: boundary_kkt
    (the outward derivative into the allowed region must not be negative beyond tol * scale). The bound is weakly
    active when that derivative, estimated to second order from the feasible side, is at most
    max(sqrt(2 edm_tol H_bb), tol * max(scale, 1)) (the drop the unconstrained quadratic could still give is within
    the EDM tolerance; H_bb is the one-sided curvature). Second order, strict: the Hessian of the free coordinates
    must be positive definite (skipped with free_verified=True, when the caller's conditional fit at the bound has
    already passed newton_fit's verdict there); weakly active: the full Hessian (free coordinates plus the bounded
    one) must be positive definite. A singular matrix gives reason boundary_hessian_singular and needs_profile_scan;
    one that factorizes but has an eigenvalue within rounding noise of zero stays ok with that warning and
    needs_profile_scan (as the interior verdict: the factorization decides the status, the eigenvalues the reasons)."""
    n = len(x)
    free = [i for i in (range(n) if free is None else free) if i != index]
    if upper:
        def g(z):
            w = list(z)
            w[index] = -w[index]
            return f(w)
        y = list(x)
        y[index] = -x[index]
        return boundary_minimum(g, y, index, -bound, free, scale=scale, tol=tol, edm_tol=edm_tol,
                                free_verified=free_verified)
    ok1, d = boundary_kkt(f, x, index, bound, scale, tol)
    if not ok1:
        return BoundaryResult(False, d, "not-a-minimum", ["boundary_kkt_violated"])
    hb = 1e-4 * max(1.0, abs(bound))
    f0 = f(x)

    def at(shift: dict):
        z = list(x)
        for i, v in shift.items():
            z[i] += v
        return f(z)
    f1, f2 = at({index: hb}), at({index: 2 * hb})
    hbb = (f2 - 2 * f1 + f0) / hb ** 2
    d2 = (-3 * f0 + 4 * f1 - f2) / (2 * hb)
    if not (math.isfinite(hbb) and math.isfinite(d2)):
        return BoundaryResult(False, d, "weakly-active", ["invalid_domain_nearby"])
    weak = d2 <= max(math.sqrt(2.0 * edm_tol * max(hbb, 0.0)), tol * max(scale, 1.0))
    if not weak and (free_verified or not free):
        return BoundaryResult(True, d, "strict")
    hf = {i: 1e-4 * max(1.0, abs(x[i])) for i in free}
    block = []
    if free:
        _, block = _derivatives(f, x, free, f0)
    if weak:
        cross = [((at({index: hb, i: hf[i]}) - at({index: hb, i: -hf[i]})) - (at({i: hf[i]}) - at({i: -hf[i]})))
                 / (2 * hf[i] * hb) for i in free]
        k = len(free)
        mat = [list(block[a]) + [cross[a]] for a in range(k)] + [cross + [hbb]]
    else:
        mat = block
    if any(not math.isfinite(v) for row in mat for v in row):
        return BoundaryResult(False, d, "weakly-active" if weak else "strict", ["invalid_domain_nearby"])
    steps = [hf[i] for i in free] + ([hb] if weak else [])
    fn = 4.0 * _EPS * max(1.0, abs(f0))
    report = hessian_report(mat, [[fn / (a * b) for b in steps] for a in steps])
    regime = "weakly-active" if weak else "strict"
    try:
        cholesky(mat, "boundary Hessian", error=FitError)
    except FitError:
        if report["class"] == "indefinite":
            return BoundaryResult(False, d, regime, ["boundary_second_order_violated"], report)
        if report["class"] == "singular":
            return BoundaryResult(False, d, regime, ["boundary_hessian_singular"], report, True)
        return BoundaryResult(False, d, regime, ["boundary_second_order_violated"], report)
    if report["class"] == "singular":   # factorizable, but an eigenvalue within rounding noise of zero
        return BoundaryResult(True, d, regime, [], report, True, ["boundary_hessian_singular"])
    return BoundaryResult(True, d, regime, [], report)


def profile_scan(f, x_hat, index: int, lo: float, hi: float, *, points: int = 21, flat_dnll: float = FLAT_DELTA_NLL,
                 max_iter: int = 60) -> dict:
    """Profile of f along coordinate index over [lo, hi] (the other coordinates refitted by newton_fit at each
    point, warm-started from the previous one) and the identifiability verdict: identified when the profile rises
    by at least flat_dnll above f(x_hat) somewhere in the range; identified None (inconclusive) when an inner fit
    failed. Returns {"grid", "dnll", "identified", "flat_dnll", "failed_points", "method": "profile-scan"}."""
    if points < 2 or not hi > lo:
        raise ValueError("profile_scan needs points >= 2 and hi > lo")
    f_hat = f(list(x_hat))
    others = [i for i in range(len(x_hat)) if i != index]
    grid = [lo + (hi - lo) * k / (points - 1) for k in range(points)]
    start = [x_hat[i] for i in others]
    dnll, failed = [], 0
    for v in grid:
        def g(z, v=v):
            w = list(x_hat)
            w[index] = v
            for i, zi in zip(others, z):
                w[i] = zi
            return f(w)
        if others:
            r = newton_fit(g, start, max_iter=max_iter)
            if r.ok:
                start = list(r.x)
            else:
                failed += 1
            val = r.fval
        else:
            val = g([])
        dnll.append(val - f_hat if math.isfinite(val) else None)
    finite = [v for v in dnll if v is not None]
    rises = bool(finite) and max(finite) >= flat_dnll
    identified = True if rises else (None if failed or len(finite) < len(dnll) else False)
    return {"method": "profile-scan", "grid": grid, "dnll": dnll, "identified": identified, "flat_dnll": flat_dnll,
            "failed_points": failed,
            "note": ("the profile rises by at least flat_dnll in the range" if rises else
                     "unconstrained over the whole range: no point estimate; the scan is the result"
                     if identified is False else "an inner fit failed or the likelihood is undefined at a point: "
                                                 "identifiability not decided")}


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

    def failures(self, context: str | None = None) -> int:
        return self.failed[context or self.context]

    def summary(self) -> dict:
        out = {c: {"fits": self.fits[c], "failed": self.failed[c], "reasons": dict(self.reasons.get(c, {}))}
               for c in ("observed", "toy")}
        for c in ("observed", "toy"):
            if self.warned.get(c):   # converged fits with a warning (hessian_ill_conditioned); absent when none
                out[c]["warnings"] = dict(self.warned[c])
        out["events"] = dict(self.events)
        return out
