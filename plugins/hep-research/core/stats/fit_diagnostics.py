#!/usr/bin/env python3
"""Fit results that carry their convergence status, and a record of every fit a computation made.

newton_fit() is the damped Newton search with numerical derivatives that the shape, goodness-of-fit and two-POI
likelihoods use. Its steps are unchanged; what it adds is a verdict. After the search stops, the gradient and
Hessian are evaluated at the returned point and the fit is "converged" only if

- the value is finite (an invalid domain, such as a negative Poisson mean, is +inf and never accepted),
- the Hessian of the free parameters is positive definite (a flat or downward direction fails), and
- the estimated distance to the minimum EDM = g^T H^-1 g / 2 is at most EDM_TOL.

Otherwise it is "failed", with machine-readable reasons: invalid_domain, invalid_domain_nearby,
hessian_not_positive_definite, gradient_not_small, max_iterations, line_search_stalled. The differences use the fixed
step 1e-4 max(1, |x|). A minimum narrower than a few steps is not resolved: the difference quotient then vanishes beside
it. FitResult.step_edm is the EDM of that error of the gradient. newton_fit only reports it; resolved_fit accepts an end only
with a certificate measured in standard deviations (core/stats/scaled_fit.py) and repeats or refuses any other fit. A minimum on a boundary of the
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
- Multistart (multistart, start_points, n_starts). The standard-library form of the multistart of core/simulator_inference/fit.py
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

- Noise-aware verdicts (hep-statistics R7c; moved unchanged from propagation_fit.py, where they were optimizer.noise,
  VALIDATION.md CRPROP-K1, and the F1C campaign verdict, CRFLUX-F1C). For an objective whose evaluations carry a
  numerical noise (a simulator or a provider that prints rounded tables), the 1e-5 EDM rule cannot hold at the true
  minimum: the noise of a finite-difference gradient alone exceeds it. noise_floor measures the noise sigma_m2lnl of
  one -2 ln L evaluation (the residual scatter of a quadratic fitted at 5 points per coordinate, spaced NOISE_STENCIL
  conditional sigma; it assumes noise that is independent from point to point, white), noise_steps sizes the
  difference steps from it (h_i = a / sqrt(F_ii), F the curvature of -ln L, a in NOISE_STEP_RANGE), and
  noise_edm_threshold gives the threshold max(EDM_TOL, NOISE_EDM_FACTOR sigma_m2lnl); bounded_verdict is newton_fit's
  verdict judged in offsets from the best fit with stated steps, boundary_kkt at the bounds and that threshold.
  iterated_verdict (whitened or axis coordinates, at most verdict_iterations stencils, damped Newton trials between
  them, an optional response_surface or response_surface_truncated regression of -2 ln L when the stencils do not
  converge, an optional axis_check) is the iterated verdict for objectives evaluated in batches (a barrier callback
  marks where a batch campaign must evaluate the points asked so far). The threshold is never below EDM_TOL, the other
  conditions are unchanged, and a caller that does not ask for the noise-aware rule keeps EDM_TOL. Noise that is
  correlated from point to point (a random walk, as the step noise of a histogram template) is not what noise_floor
  measures: hep-detector's momentum_scale_fit.py cosmics measures it on chi2 itself (chi2_roughness, second
  differences at the fit points' lag with a polynomial removed).

Standard library only at import; the noise-aware verdicts import NumPy (the response surface also SciPy) inside each
function.
"""
from __future__ import annotations

import math
import warnings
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
SEGMENT_POINTS = 19         # interior points of the segment test (as core/simulator_inference/fit.py)
NOISE_FACTOR = 3.0          # [Proposal] multiple of the measured noise of a finite-difference Hessian that counts as 0
NOISE_FLOOR = 1.0           # [Proposal] floor of that noise, in units of eps max(1, |f|) / (h_i h_j) (one evaluation)
MAX_ENTRY = 1e150           # a larger entry of a Hessian overflows when it is squared
STEP_WIDTH = 0.02           # finite-difference step of a refit, in conditional standard deviations
STEP_REFITS = 4             # refits with a finer step (calorimeter_resolution.py)
STEP_TARGET = 1e-9          # step_edm above which core-newton and calorimeter_resolution.py repeat a fit with a finer step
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
    step_edm: float | None = None     # expected NLL decrease for the step error of the gradient (converged fits only)
    curvature: list | None = None     # diagonal of the finite-difference Hessian that step_edm was computed with
    matrix: list | None = None        # that Hessian (converged fits only)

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
    if not all(math.isfinite(v) for v in g) or not all(abs(v) < MAX_ENTRY for r in hess for v in r):
        reasons.append("invalid_domain_nearby")
    edm = step_edm = None
    report = None
    warnings = []
    if not reasons:
        # the noise of the finite-difference Hessian, measured: the same estimate at the doubled step
        g2, hess2 = _derivatives(f, x, free, fx, 2.0)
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
            # the gradient's truncation error is of order h^2: a third of its change from the step h to 2h
            err = [(b - a) / 3.0 for a, b in zip(g, g2)]
            if all(math.isfinite(v) for v in err):
                step = solve(hess, [[v] for v in err], error=FitError, what="Hessian")
                step_edm = 0.5 * sum(v * s[0] for v, s in zip(err, step))
            else:   # f is not defined at the doubled step
                step_edm = math.inf
    if reasons:
        if stop == "max_iterations":
            reasons.append("max_iterations")
        elif stop == "no_improvement":
            reasons.append("line_search_stalled")
    return FitResult(list(x), fx, "failed" if reasons else "converged", reasons, iterations, edm, stop,
                     warnings if not reasons else [], report, None if reasons else step_edm,
                     None if reasons else [hess[a][a] for a in range(len(free))], None if reasons else hess)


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


def conditional_units(f, x, free, unit=None) -> list:
    """The unit of each free parameter in which the fixed steps and tolerances of this module fit it: the finite-difference
    step 1e-4 is then STEP_WIDTH conditional standard deviations (1 / sqrt of the second derivative of f at x), and never
    coarser than in the parameter's own unit, max(1, |x|). unit: units already in use, only made finer. The derivative is
    one-sided beside a bound, and its step is made smaller where f is not finite or not convex over it."""
    fx = f(x)
    out = []
    for a, i in enumerate(free):
        w = max(1.0, abs(x[i])) if unit is None else unit[a]
        h = 1e-4 * w
        for _ in range(16):
            def at(m, _i=i, _h=h):
                return f([v + m * _h if j == _i else v for j, v in enumerate(x)])
            up, down = at(1.0), at(-1.0)
            curv = up - 2.0 * fx + down
            if not math.isfinite(curv):
                curv = next((c for c in (fx - 2.0 * up + at(2.0), fx - 2.0 * down + at(-2.0)) if math.isfinite(c)), 0.0)
            if curv > 0.0:
                w = min(w, STEP_WIDTH * 1e4 * h / math.sqrt(curv))
                if 1e-4 * w >= 0.5 * h:      # the step was no wider than the width it measured
                    break
                h = 1e-4 * w
            else:
                h /= 4.0
        out.append(w)
    return out


def resolved_fit(f, x0, lower=None, upper=None) -> FitResult:
    """newton_fit whose result does not depend on the units of the parameters. A fit that passes scaled_fit.certificate, a second
    judgement in steps of one standard deviation along the principal axes of its Hessian, is returned as it is. Any other
    fit is repeated by scaled_fit.minimum, within the bounds when they are given (lists; None for no bound), from x0 and then from
    the end of the first search; without a certificate it is refused."""
    from core.stats import scaled_fit
    r = newton_fit(f, x0)
    if not r.x or r.ok and scaled_fit.certificate(f, r.x, r.matrix, r.fval, lower, upper).ok:
        return r
    found = None
    for start in (list(x0), r.x):
        m = scaled_fit.minimum(f, start, lower, upper)
        if m.ok:
            return FitResult(m.x, m.fval, "converged", [], r.iterations + m.iterations, m.edm, "scaled_search", [], None, 0.0,
                             [1.0 / max(math.fsum(axis[i] ** 2 for axis in m.axes), 1e-300) for i in range(len(m.x))])
        found = found or m
    if r.ok and found is not None:
        r.status, r.reasons, r.warnings = "failed", list(found.reasons), []
    return r


def bounded_minimum(f, x0, bounds) -> list:
    """Minimum of f within bounds [(lower or None, upper or None), ...]: projected Newton, numerical derivatives taken
    inside the bounds. A parameter rests on a bound only while the derivative there points outward, so one that starts
    or lands on a bound is released when the minimum lies inside. A direction in which f does not change keeps its value.
    Accepted when the expected decrease of f over the released parameters is at most EDM_TOL; otherwise FitError.
    A local minimum, as for newton_fit. adapters/pyhf-combine/assets/model_card.py holds the NumPy form."""
    k = len(bounds)
    lo = [-math.inf if b[0] is None else float(b[0]) for b in bounds]
    hi = [math.inf if b[1] is None else float(b[1]) for b in bounds]

    def clip(z, low, high):
        return [min(max(v, a), b) for v, a, b in zip(z, low, high)]

    def value(z):
        v = f(list(z))
        return v if math.isfinite(v) else math.inf

    x = clip([float(v) for v in x0], lo, hi)
    fx, edm = value(x), math.inf
    last = [math.inf] * k       # the steps of the last iteration
    for _ in range(200):
        h = [min(1e-4 * max(1.0, abs(v)), (b - a) / 8, 100 * z) for v, a, b, z in zip(x, lo, hi, last)]
        # a step above 1e-2 of the parameter's own error 1 / sqrt(d2f/dx2) (the factor of a large yield) does not see the
        # minimum, or leaves the domain of f: it is made smaller
        for _shrink in range(9):          # to 1e-12 of its unit
            c = clip(x, [a + 2 * d for a, d in zip(lo, h)], [b - 2 * d for b, d in zip(hi, h)])   # differences stay inside

            def at(*shifts, _c=c, _h=h):
                z = list(_c)
                for i, sign in shifts:
                    z[i] += sign * _h[i]
                return value(z)
            fc, up, down = at(), [at((i, 1)) for i in range(k)], [at((i, -1)) for i in range(k)]
            curv = [(u - 2 * fc + d) / v ** 2 for u, d, v in zip(up, down, h)]
            wide = [not math.isfinite(v) or (v > 0 and d * math.sqrt(v) > 1e-2) for v, d in zip(curv, h)]
            if not any(wide):
                break
            h = [d / 10 if w else d for d, w in zip(h, wide)]
        last = h
        if not all(math.isfinite(v) for v in [fc, *up, *down]):
            break
        hess = [[0.0] * k for _ in range(k)]
        for i in range(k):
            hess[i][i] = curv[i]
            for j in range(i):
                hess[i][j] = hess[j][i] = (at((i, 1), (j, 1)) - at((i, 1), (j, -1)) - at((i, -1), (j, 1))
                                           + at((i, -1), (j, -1))) / (4 * h[i] * h[j])
        if not all(math.isfinite(v) for row in hess for v in row):
            break
        g = [(up[i] - down[i]) / (2 * h[i]) + math.fsum(hess[i][j] * (x[j] - c[j]) for j in range(k)) for i in range(k)]
        move = [i for i in range(k) if not (up[i] == fc == down[i] or (x[i] <= lo[i] and g[i] >= 0)
                                            or (x[i] >= hi[i] and g[i] <= 0))]
        if not move:
            if math.isfinite(fx):
                return x
            break
        unit = [1.0] * len(move)
        w, u = jacobi_eigh([[hess[i][j] for j in move] for i in move])
        if min(abs(v) for v in w) < 1e-10 * max(1.0, max(abs(v) for v in w)):   # parameters of very different size: in
            unit = [math.sqrt(curv[i]) if curv[i] > 0 else 1.0 for i in move]   # units of their errors
            w, u = jacobi_eigh([[hess[i][j] / (unit[a] * unit[b]) for b, j in enumerate(move)] for a, i in enumerate(move)])
        floor = 1e-10 * max(1.0, max(abs(v) for v in w))
        along = [math.fsum(u[a][m] * g[i] / unit[a] for a, i in enumerate(move)) / max(abs(w[m]), floor) for m in range(len(w))]
        step = [0.0] * k
        for a, i in enumerate(move):
            step[i] = -math.fsum(u[a][m] * along[m] for m in range(len(w))) / unit[a]
        edm, t, trial, f_trial = -0.5 * math.fsum(gv * sv for gv, sv in zip(g, step)), 1.0, x, math.inf
        while t > 1e-12:
            trial = clip([v + t * sv for v, sv in zip(x, step)], lo, hi)
            f_trial = value(trial)
            if f_trial < fx:
                break
            t /= 2
        if not f_trial < fx:
            if edm <= EDM_TOL and math.isfinite(fx):
                return x
            break
        x, fx = trial, f_trial
        if edm <= 1e-10:
            return x
    raise FitError(f"the fit within the bounds did not converge (expected decrease {edm:.2g})")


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
    """Number of starts for d free parameters: max(2d, 16), as core/simulator_inference/fit.py."""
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

    def refused(self) -> tuple[int, Counter]:
        """The failures of the current context so far, for superseded."""
        return self.failed[self.context], Counter(self.reasons.get(self.context, ()))

    def superseded(self, before: tuple[int, Counter]) -> None:
        """An accepted fit ended below the fit that failed after `before` (refused()): that failure does not count."""
        self.failed[self.context], self.reasons[self.context] = before[0], Counter(before[1])
        self.events["refused_fit_superseded"] += 1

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


# ----------------------------------------------------------------------------- noise-aware verdicts (R7c)
# Moved unchanged from hep-statistics' propagation_fit.py (optimizer.noise, VALIDATION.md CRPROP-K1; the F1C campaign
# verdict, CRFLUX-F1C) and from core/simcal/engine.py (the quadratic regression of the response surface, R3a), so that
# every engine can use them; propagation_fit.py and the engine keep their old names as aliases. They need NumPy (the
# response surface also SciPy), imported inside each function, so importing this module stays standard library only.
NOISE_EDM_FACTOR = 0.5           # k: the EDM may not exceed the noise of one -ln L evaluation (CRPROP-K1)
NOISE_STENCIL = 0.02             # stencil spacing of the noise measurement, in conditional sigma (1 / sqrt(F_ii))
NOISE_STEP_RANGE = (0.1, 1.0)    # the step factor a of the verdict's differences, in conditional sigma
NOISE_BUDGET = 40                # default per-fit evaluation budget of the noise measurement (4 per coordinate)
RESPONSE_SURFACE_MAHALANOBIS_MAX = 0.055   # F1C-R7: the regression minimum within 0.055 Mahalanobis sigma of the judged point
RESPONSE_SURFACE_CHECK_QUANTILE = 0.99     # F1C-R7: chi^2 of the direct checks below its 99% quantile
RESPONSE_SURFACE_CHECK_OFFSET = 0.5        # F1C-R7: direct checks at the regression minimum and +-0.5 whitened sigma per axis
RESPONSE_SURFACE_CANDIDATES = 4096         # F1C-R11: Sobol candidates drawn per round to fill the truncated design


def _no_barrier(_stage) -> None:
    """The default barrier: every point is evaluated at once (no record mode)."""


def round_sig(x):
    """x rounded to 10 significant digits (None stays None): the form in which verdict records store derivatives."""
    return None if x is None else float(f"{float(x):.10g}")


def _check_sigma(sigma_m2lnl) -> float:
    """sigma_m2lnl as a float; ValueError unless it is finite and >= 0 (an infinite noise would accept any point)."""
    s = float(sigma_m2lnl)
    if not (math.isfinite(s) and s >= 0.0):
        raise ValueError(f"sigma_m2lnl must be finite and >= 0, got {sigma_m2lnl!r}")
    return s


def noise_edm_threshold(sigma_m2lnl) -> float:
    """The noise-aware EDM threshold max(EDM_TOL, NOISE_EDM_FACTOR sigma_m2lnl) on -ln L, sigma_m2lnl the noise of
    one -2 ln L evaluation (CRPROP-K1: never below EDM_TOL, so it only loosens where the noise forbids EDM_TOL).
    sigma_m2lnl must be finite and >= 0 (ValueError otherwise)."""
    return max(EDM_TOL, NOISE_EDM_FACTOR * _check_sigma(sigma_m2lnl))


def grid_offset(v, grid):
    """An offset from the best fit; on the grid (noise-aware fits) rounded to 10 significant digits, so that the
    verdict, the noise stencil and the Fisher matrix ask an expensive objective (a provider) for bit-identical points
    (one cached run)."""
    return float(f"{v:.10g}") if grid else v


def bounded_verdict(nll_abs, x_abs, bounds_abs, held, steps=None, polish=0, edm_tol=None, grid=False):
    """newton_fit's verdict on the interior, non-held coordinates of nll_abs at x_abs; boundary_kkt on the coordinates at
    a bound of bounds_abs; held (a set of indices) is neither moved nor judged. Judged in offsets from x_abs, so the
    verdict's difference steps are 1e-4 in every coordinate whatever its value (newton_fit steps 1e-4 x max(1, |x|),
    which for a log-scaled parameter near 66 would be a sizeable fraction of sigma).
    With steps (an objective with numerical noise: stated steps, or noise_steps) the offsets are measured in units of
    step / 1e-4, so the Hessian's difference step is the stated step and boundary_kkt's is 1e-2 of it.
    With polish > 0, newton_fit first takes up to that many damped Newton steps in the interior coordinates (kept
    inside the bounds) and the verdict is on the point it reaches, returned as "x".
    edm_tol (noise-aware fits: noise_edm_threshold) replaces EDM_TOL and is recorded as edm_threshold;
    grid puts the offsets on the grid of grid_offset (10 significant digits, so that repeated evaluations of an
    expensive objective ask for bit-identical points and a cache can serve them). Returns {"status": "converged" |
    "failed", "reasons", "edm", "judged", "held", "at_bound", "kkt"} (plus "edm_threshold" and "x" as stated). (Moved
    unchanged from propagation_fit.py's _verdict, hep-statistics R7c.)"""
    x0 = [float(v) for v in x_abs]
    unit = [1.0 if steps is None or steps[i] is None else steps[i] / 1e-4 for i in range(len(x0))]
    kkt_scale = 1.0 if steps is None else 1e-2

    tol = EDM_TOL if edm_tol is None else float(edm_tol)

    def nll(d):
        return nll_abs([a + grid_offset(b * u, grid) for a, b, u in zip(x0, d, unit)])
    x = [0.0] * len(x0)
    bounds = [((lo - c) / u, (hi - c) / u) for (lo, hi), c, u in zip(bounds_abs, x0, unit)]
    at_bound, kkt = [], []
    for i, (lo, hi) in enumerate(bounds):
        if i in held:
            continue
        span = hi - lo
        if x[i] <= lo + 1e-9 * span:
            ok, d = boundary_kkt(nll, x, i, lo, scale=kkt_scale)
            at_bound.append(i)
            kkt.append({"index": i, "bound": "lower", "ok": bool(ok), "derivative": round_sig(d)})
        elif x[i] >= hi - 1e-9 * span:
            def flipped(z, i=i):
                w = list(z)
                w[i] = -w[i]
                return nll(w)
            z = list(x)
            z[i] = -z[i]
            ok, d = boundary_kkt(flipped, z, i, -hi, scale=kkt_scale)
            at_bound.append(i)
            kkt.append({"index": i, "bound": "upper", "ok": bool(ok), "derivative": round_sig(d)})
    judged = [i for i in range(len(x)) if i not in held and i not in at_bound]

    def reduced(z):
        w = list(x)
        for i, v in zip(judged, z):
            w[i] = v
        return nll(w)
    if polish:
        def clipped(z):
            return reduced([min(max(v, bounds[i][0]), bounds[i][1]) for i, v in zip(judged, z)])
        start = [x[i] for i in judged]
        res = newton_fit(clipped, start, max_iter=polish, edm_tol=tol)
        moved = [min(max(v, bounds[i][0]), bounds[i][1]) for i, v in zip(judged, res.x)]
        if all(math.isfinite(v) for v in moved) and moved != list(res.x):
            res = newton_fit(reduced, moved, max_iter=0, edm_tol=tol)    # judged where it was clipped back
        elif not all(math.isfinite(v) for v in moved):
            moved = start
            res = newton_fit(reduced, moved, max_iter=0, edm_tol=tol)
        for i, v in zip(judged, moved):
            x[i] = v
    else:
        res = newton_fit(reduced, [x[i] for i in judged], max_iter=0, edm_tol=tol)
    ok = res.ok and all(k["ok"] for k in kkt)
    reasons = list(res.reasons) + [f"kkt_{k['bound']}_{k['index']}" for k in kkt if not k["ok"]]
    out = {"status": "converged" if ok else "failed", "reasons": reasons, "edm": round_sig(res.edm),
           "judged": judged, "held": sorted(held), "at_bound": at_bound, "kkt": kkt}
    if edm_tol is not None:
        out["edm_threshold"] = tol
    if polish:
        out["x"] = [a + grid_offset(b * u, grid) for a, b, u in zip(x0, x, unit)]
    return out


def interior_coordinates(t, bounds, held) -> list:
    """Coordinates the verdict judges by the interior criterion: not held, not on a domain bound (as in bounded_verdict)."""
    out = []
    for i, (lo, hi) in enumerate(bounds):
        span = hi - lo
        if i not in held and lo + 1e-9 * span < t[i] < hi - 1e-9 * span:
            out.append(i)
    return out


def noise_floor(nll, t, F, held, bounds, cfg) -> dict:
    """Noise floor of -2 ln L at the best fit t of nll (-ln L; propagation_fit.py optimizer.noise, VALIDATION.md
    CRPROP-K1). cfg: {"mode": "declared", "sigma_m2lnl": s} or {"mode": "measure", "max_evaluations": n}; held and
    bounds as in bounded_verdict. Declared: taken as given.
    Measured: for each interior coordinate i (at most max_evaluations / 4 of them, in order), -ln L at
    t + j s_i e_i, j = -2..2, s_i = NOISE_STENCIL / sqrt(F_ii) (F the least-squares Fisher matrix), a quadratic in j
    fitted by least squares, and sigma_f^2 = sum RSS_i / (2 m) (2 residual degrees of freedom per coordinate): over
    +-0.04 conditional sigma the smooth part of -ln L is a quadratic far below the noise, so the residual is the
    non-smooth part (a deterministic provider gives nothing by repeating a point). sigma_m2lnl = 2 sigma_f, or None
    with a reason when no coordinate can be measured (then the fit keeps EDM_TOL). The estimate assumes white noise
    (independent from point to point); F is any positive curvature of -ln L at t (propagation_fit.py: J^T J)."""
    import numpy as np
    if cfg["mode"] == "declared":
        return {"mode": "declared", "sigma_m2lnl": cfg["sigma_m2lnl"], "evaluations": 0}
    t = [float(v) for v in t]
    budget = cfg["max_evaluations"]
    cand = []
    for i in interior_coordinates(t, bounds, held):
        if not F[i, i] > 0:
            continue
        s = float(f"{NOISE_STENCIL / math.sqrt(F[i, i]):.3g}")
        if bounds[i][0] <= t[i] - 2 * s and t[i] + 2 * s <= bounds[i][1]:
            cand.append((i, s))
    cand = cand[:budget // 4]
    rec = {"mode": "measure", "method": "residual scatter of a quadratic fitted to -ln L at 5 points (j = -2..2) "
                                        "spaced NOISE_STENCIL conditional sigma along each coordinate",
           "stencil_conditional_sigma": NOISE_STENCIL, "max_evaluations": budget}
    if not cand:
        return dict(rec, sigma_m2lnl=None, evaluations=0, reason="no interior coordinate has room for the stencil "
                    "within the budget; fit_diagnostics' threshold and the stated steps are kept")
    f0 = nll(t)
    design = np.array([[1.0, j, j * j] for j in (-2, -1, 0, 1, 2)])
    rss, per = 0.0, []
    for i, s in cand:
        vals = []
        for j in (-2, -1, 0, 1, 2):
            w = list(t)
            w[i] = t[i] + grid_offset(j * s, True)
            vals.append(0.0 if j == 0 else nll(w) - f0)
        coef = np.linalg.lstsq(design, np.asarray(vals), rcond=None)[0]
        r = float(np.sum((np.asarray(vals) - design @ coef) ** 2))
        rss += r
        per.append({"index": i, "spacing": s, "rms_m2lnl": 2 * math.sqrt(r / 2)})
    dof = 2 * len(cand)
    return dict(rec, sigma_m2lnl=2 * math.sqrt(rss / dof), dof=dof, evaluations=4 * len(cand), coordinates=per)


def noise_steps(sigma_m2lnl, F, t, bounds, held, stated) -> dict:
    """Difference steps sized from the noise floor, h_i = a / sqrt(F_ii), a = clip(2 sqrt(sigma_f V), NOISE_STEP_RANGE)
    with sigma_f = sigma_m2lnl / 2 and V = sum_i F_ii (F^-1)_ii over the interior coordinates: the expected noise part
    of the verdict's EDM, sigma_f^2 V / (4 a^2), is then at most sigma_f / 16 unless a is capped at one conditional
    sigma (truncation). Rounded to 3 significant digits, at most half the distance to a domain bound; a coordinate
    with no curvature keeps its stated step. sigma_m2lnl must be finite and >= 0 (ValueError otherwise)."""
    import numpy as np
    sigma_f = 0.5 * _check_sigma(sigma_m2lnl)
    judged = [i for i in interior_coordinates(t, bounds, held) if F[i, i] > 0]
    V = math.inf
    if judged:
        try:
            Fj = F[np.ix_(judged, judged)]
            V = float(np.sum(np.diag(Fj) * np.diag(np.linalg.inv(Fj))))
        except np.linalg.LinAlgError:
            V = math.inf
    lo_a, hi_a = NOISE_STEP_RANGE
    a = hi_a if not (math.isfinite(V) and V > 0) else min(max(2.0 * math.sqrt(sigma_f * V), lo_a), hi_a)
    steps = []
    for i, (lo, hi) in enumerate(bounds):
        if not F[i, i] > 0:
            steps.append(stated[i] if stated is not None else None)
            continue
        h = a / math.sqrt(F[i, i])
        room = min(t[i] - lo, hi - t[i])
        if room > 0:
            h = min(h, 0.5 * room)
        steps.append(float(f"{h:.3g}"))
    return {"step_factor": a, "variance_inflation_sum": V if math.isfinite(V) else None, "steps": steps}


def stencil_offsets(n, h):
    """The points of the verdict's central differences in offset space, in a fixed order: centre, +-h_a e_a, and the
    four corners (+-h_a, +-h_b) of every pair a < b (2 n^2 + 1 points; core/stats/fit_diagnostics._derivatives)."""
    import numpy as np
    pts = [np.zeros(n)]
    for a in range(n):
        for s in (1.0, -1.0):
            d = np.zeros(n)
            d[a] = s * h[a]
            pts.append(d)
    for a in range(n):
        for b in range(a + 1, n):
            for sa, sb in ((1.0, 1.0), (1.0, -1.0), (-1.0, 1.0), (-1.0, -1.0)):
                d = np.zeros(n)
                d[a], d[b] = sa * h[a], sb * h[b]
                pts.append(d)
    return pts


def stencil_derivatives(vals, h):
    """(gradient, Hessian) from the values at stencil_offsets, with fit_diagnostics' formulas."""
    import numpy as np
    n = len(h)
    f0 = vals[0]
    plus = [vals[1 + 2 * a] for a in range(n)]
    minus = [vals[2 + 2 * a] for a in range(n)]
    g = np.array([(plus[a] - minus[a]) / (2 * h[a]) for a in range(n)])
    H = np.zeros((n, n))
    k = 1 + 2 * n
    for a in range(n):
        H[a, a] = (plus[a] - 2 * f0 + minus[a]) / h[a] ** 2
    for a in range(n):
        for b in range(a + 1, n):
            pp, pm, mp, mm = vals[k:k + 4]
            k += 4
            H[a, b] = H[b, a] = (pp - pm - mp + mm) / (4 * h[a] * h[b])
    return g, H


def stencil_edm(g, H):
    """(EDM = g^T H^-1 g / 2 or None, positive definite, Hessian eigenvalues)."""
    import numpy as np
    if not (np.all(np.isfinite(g)) and np.all(np.isfinite(H))):
        return None, False, None
    eig = np.linalg.eigvalsh(H)
    try:
        np.linalg.cholesky(H)
    except np.linalg.LinAlgError:
        return None, False, eig
    return float(0.5 * g @ np.linalg.solve(H, g)), True, eig


def iterated_verdict(nll, t_start, F, bounds, held, sigma_m2lnl, axis_steps, opt, barrier=None, surfaces=None):
    """Iterated convergence verdict for a provider fit run as batch campaigns (F1C, VALIDATION.md CRFLUX-F1C; moved
    unchanged from propagation_fit.py's _campaign_verdict, hep-statistics R7c). nll is -ln L, F its curvature at
    t_start (positive definite on the judged coordinates for "whitened"), axis_steps the noise_steps steps, opt the
    options {"coordinates": "whitened" | "axis", "verdict_iterations", "axis_check", "response_surface"} (the
    optimizer block of propagation_fit.py), barrier(stage) a callback at every batch boundary (default: none),
    surfaces the pair (response_surface, response_surface_truncated) used by step 4 (default: this module's; a caller
    passes its own names so that patching them reaches the verdict, as propagation_fit.py's _campaign_verdict does).
    sigma_m2lnl must be finite and >= 0 (ValueError otherwise).

    The verdict works in offsets d of the interior, non-held coordinates J: t_J = t_start_J + B d. coordinates
    "whitened": B = (L^T)^-1 with F_JJ = L L^T (F = J^T J of the least-squares residuals with priors at the start
    point), so u = L^T (t - t_start) has unit Fisher matrix and every coordinate has variance inflation 1; the steps are
    h = a in every coordinate, a = clip(2 sqrt(sigma_f n_J), 0.1, 1) (K1's step rule with V = n_J). coordinates
    "axis": B = 1 and the K1 noise-sized steps (h_i = a / sqrt(F_ii)), i.e. K1's verdict. Each iteration evaluates the
    2 n_J^2 + 1 stencil points at the current point (a barrier: in record mode the campaign evaluates them), forms
    the central-difference gradient and Hessian, and accepts when the Hessian is positive definite and
    EDM = g^T H^-1 g / 2 <= max(1e-5, 0.5 sigma_m2lnl) (K1's threshold; EDM does not depend on the coordinates).
    Otherwise one damped Newton step (fit_diagnostics.newton_fit's damping, lambda from 1e-3 up by 10, at most 12
    trials) is tried, kept inside the box; a trial is accepted when -ln L falls, and the next iteration's stencil is
    centred on it. In record mode a trial point is recorded together with its own stencil, so one campaign evaluates
    both. At most optimizer.verdict_iterations (default 3) iterations; with optimizer.axis_check (whitened only) the
    axis verdict (K1's, one stencil, no polish) is also evaluated at the accepted point and recorded beside.
    optimizer.hold (a list of free parameter names) holds those coordinates for the verdict as well, beside the
    exactly flat directions: they keep their start values and are not judged (F1C-R10, BIG-Vc0 with V_A held as in
    K1)."""
    import numpy as np
    barrier = barrier or _no_barrier
    surface, surface_truncated = surfaces or (response_surface, response_surface_truncated)
    t_start = np.asarray(t_start, dtype=float)
    lo = np.array([b[0] for b in bounds])
    hi = np.array([b[1] for b in bounds])
    judged = interior_coordinates(list(t_start), bounds, held)
    at_bound = [i for i in range(len(t_start)) if i not in held and i not in judged]
    thr = noise_edm_threshold(sigma_m2lnl)
    coords = opt["coordinates"]
    n = len(judged)
    out = {"coordinates": coords, "judged": judged, "held": sorted(held), "at_bound": at_bound, "edm_threshold": thr,
           "iterations": [], "trials": [], "kkt": []}
    Fj = F[np.ix_(judged, judged)]
    if coords == "whitened":
        try:
            L = np.linalg.cholesky(Fj)
        except np.linalg.LinAlgError:
            return dict(out, status="failed", reasons=["fisher_not_positive_definite"], edm=None, x=list(t_start))
        B = np.linalg.inv(L.T)
        lo_a, hi_a = NOISE_STEP_RANGE
        a = float(f"{min(max(2.0 * math.sqrt(0.5 * float(sigma_m2lnl) * n), lo_a), hi_a):.3g}")
        h = np.full(n, a)
        out.update(step_factor=a, variance_inflation_sum=float(n), basis="(L^T)^-1, F_JJ = L L^T at the start point")
    else:
        B = np.eye(n)
        h = np.array([axis_steps[i] for i in judged], dtype=float)
        out.update(basis="identity (fit coordinates)")
    out["steps"] = h.tolist()

    def t_of(d, base=t_start, basis=B):
        t = base.copy()
        t[judged] = base[judged] + basis @ np.asarray(d, dtype=float)
        return t

    def stencil(center, hh, base=t_start, basis=B):
        return [t_of(center + d, base, basis) for d in stencil_offsets(n, hh)]

    def d_of(t):
        return np.linalg.solve(B, np.asarray(t, dtype=float)[judged] - t_start[judged])

    iterations = opt.get("verdict_iterations", 3)
    # F1C-R6a: every Newton trial is evaluated with its own stencil (one campaign), so a rejected trial spends a
    # stencil too; at most `iterations` stencils (gradient and Hessian evaluations) per family, accepted or not
    stencils_used = 1
    d_c = np.zeros(n)
    status, reasons, edm = "failed", ["not_judged"], None
    for it in range(iterations):
        pts = stencil(d_c, h)
        vals = [nll(p) for p in pts]
        barrier(f"verdict-iteration-{it + 1}")
        g, H = stencil_derivatives(vals, h)
        edm, pd, eig = stencil_edm(g, H)
        ok = pd and edm is not None and edm <= thr
        rec = {"iteration": it + 1, "point": t_of(d_c).tolist(), "m2lnl": 2 * vals[0], "edm": edm,
               "hessian_positive_definite": pd, "hessian_eigenvalues": None if eig is None else eig.tolist(),
               "gradient": g.tolist(), "evaluations": len(pts)}
        out["iterations"].append(rec)
        if ok:
            status, reasons = "converged", []
            break
        reasons = (["hessian_not_positive_definite"] if not pd else ["gradient_not_small"])
        if it == iterations - 1 or not (np.all(np.isfinite(g)) and np.all(np.isfinite(H))):
            reasons.append("verdict_iteration_cap" if it == iterations - 1 else "invalid_values")
            break
        lam, moved = 1e-3, False
        for trial in range(12):
            if stencils_used >= iterations:
                break
            try:
                step = np.linalg.solve(H + np.diag(lam * (1.0 + np.abs(np.diag(H)))), -g)
            except np.linalg.LinAlgError:
                lam *= 10.0
                continue
            t_z = np.clip(t_of(d_c + step), lo, hi)
            d_z = d_of(t_z)
            f_z = nll(t_z)
            stencils_used += 1
            if not np.isfinite(f_z):   # record mode: the trial and its own stencil go to one campaign
                for p in stencil(d_z, h):
                    nll(p)
            barrier(f"newton-trial-{it + 1}.{trial + 1}")
            out["trials"].append({"iteration": it + 1, "trial": trial + 1, "lambda": lam, "point": t_z.tolist(),
                                  "m2lnl": 2 * f_z, "predicted_change_m2lnl": float(2 * (g @ step + 0.5 * step @ H @ step)),
                                  "accepted": bool(f_z < vals[0])})
            if f_z < vals[0]:
                d_c, moved = d_z, True
                break
            lam *= 10.0
        if not moved:
            reasons.append("verdict_stencil_cap" if stencils_used >= iterations else "line_search_stalled")
            break
    x = t_of(d_c)
    out["stencils_used"] = stencils_used
    if status != "converged" and opt.get("response_surface") and coords == "whitened":   # F1C step 4
        method = (surface_truncated if opt["response_surface"].get("truncate") else surface)
        rs = method(nll, x, B, judged, lo, hi, float(sigma_m2lnl), thr, opt["response_surface"], barrier)
        out["response_surface"] = rs
        if rs["status"] == "converged":
            status, reasons, x = "converged", [], np.asarray(rs["x"], dtype=float)
            out["converged_by"] = "response-surface"
        else:
            reasons = reasons + [f"response_surface_{rs['reason']}"]
    for i in at_bound:   # boundary_kkt at the accepted point, as bounded_verdict does
        lower = x[i] <= lo[i] + 1e-9 * (hi[i] - lo[i])
        if lower:
            okk, dd = boundary_kkt(lambda z: nll(np.asarray(z, dtype=float)), list(x), i, lo[i])
        else:
            def flipped(z, i=i):
                w = np.asarray(z, dtype=float).copy()
                w[i] = -w[i]
                return nll(w)
            z = x.copy()
            z[i] = -z[i]
            okk, dd = boundary_kkt(flipped, list(z), i, -hi[i])
        out["kkt"].append({"index": i, "bound": "lower" if lower else "upper", "ok": bool(okk), "derivative": round_sig(dd)})
    barrier("boundary-kkt")
    if any(not k["ok"] for k in out["kkt"]):
        status = "failed"
        reasons = reasons + [f"kkt_{k['bound']}_{k['index']}" for k in out["kkt"] if not k["ok"]]
    if status == "converged" and coords == "whitened" and opt.get("axis_check") and "converged_by" not in out:
        ha = np.array([axis_steps[i] for i in judged], dtype=float)
        vals = [nll(p) for p in stencil(np.zeros(n), ha, base=x, basis=np.eye(n))]
        barrier("axis-check")
        g, H = stencil_derivatives(vals, ha)
        e2, pd2, eig2 = stencil_edm(g, H)
        out["axis_check"] = {"edm": e2, "hessian_positive_definite": pd2, "steps": ha.tolist(),
                             "status": "converged" if (pd2 and e2 is not None and e2 <= thr) else "failed",
                             "rule": "K1's axis-aligned verdict (noise-sized steps, same threshold) at the accepted "
                                     "point, one stencil, no polish"}
    out.update(status=status, reasons=reasons, edm=edm, x=x.tolist(),
               evaluations=sum(r["evaluations"] for r in out["iterations"]) + len(out["trials"]))
    return out


def quadratic_features(U):
    """Rows (1, u_i, u_i u_j for i <= j) of a full quadratic in u."""
    import numpy as np
    U = np.atleast_2d(np.asarray(U, dtype=float))
    n = U.shape[1]
    cols = [np.ones(len(U))] + [U[:, i] for i in range(n)]
    cols += [U[:, i] * U[:, j] for i in range(n) for j in range(i, n)]
    return np.column_stack(cols)


def quadratic_parts(beta, n):
    """(b, A) of q(u) = c + b.u + u^T A u / 2 from the coefficients of quadratic_features."""
    import numpy as np
    b = np.asarray(beta[1:1 + n], dtype=float)
    A = np.zeros((n, n))
    k = 1 + n
    for i in range(n):
        for j in range(i, n):
            if i == j:
                A[i, i] = 2 * beta[k]
            else:
                A[i, j] = A[j, i] = beta[k]
            k += 1
    return b, A


def quadratic_edm(beta, n):
    """EDM on -ln L of the regression of -2 ln L at u = 0: g = b/2, H = A/2, EDM = g^T H^-1 g / 2 = b^T A^-1 b / 4."""
    import numpy as np
    b, A = quadratic_parts(beta, n)
    return float(b @ np.linalg.solve(A, b) / 4.0)


def response_surface(nll, x0, B, judged, lo, hi, sigma_m2lnl, thr, cfg, barrier=None):
    """F1C step 4 (VALIDATION.md CRFLUX-F1C, rule F1C-R7): quadratic regression of -2 ln L on 2 (n+1)(n+2)/2
    scrambled Sobol points in the cube of +-1 whitened sigma around the judged point (u = 0, the same basis as the
    whitened verdict), the centre included. Accepted when the regression is positive definite, its minimum lies within
    0.055 Mahalanobis sigma (metric: the regression's -ln L Hessian) of the judged point, its EDM on -ln L is at most
    the threshold with a standard error (white noise sigma_m2lnl per point) below half of it, and the 2n + 1 direct
    evaluations at the minimum and +-0.5 whitened sigma along each axis agree: sum r^2 / (sigma_m2lnl^2 + prediction
    variance) below the chi^2 99% quantile. Otherwise the next round is centred on the regression minimum; at most
    cfg["rounds"] rounds. A design point outside the provider domain stops the method (reason design-outside-domain):
    the fit's -ln L would be evaluated at the clipped point, not at the design point, so the regression would not
    describe -2 ln L. In record mode the checks of a round and the design of the next go to one campaign."""
    from scipy.stats import chi2 as chi2d
    from scipy.stats import qmc
    import numpy as np
    barrier = barrier or _no_barrier
    n = len(judged)
    rounds, seed = int(cfg.get("rounds", 3)), int(cfg.get("seed", 0))
    n_design = (n + 1) * (n + 2)
    out = {"rounds": [], "design_points": n_design, "checks": 2 * n + 1, "threshold": thr,
           "mahalanobis_max": RESPONSE_SURFACE_MAHALANOBIS_MAX, "check_quantile": RESPONSE_SURFACE_CHECK_QUANTILE}
    centre = np.asarray(x0, dtype=float)

    def t_at(c, u):
        t = c.copy()
        t[judged] = c[judged] + B @ np.asarray(u, dtype=float)
        return t

    def design(r):
        with warnings.catch_warnings():   # the card fixes the design size, not a power of 2
            warnings.simplefilter("ignore", UserWarning)
            return qmc.Sobol(n, scramble=True, seed=seed + r).random(n_design) * 2.0 - 1.0

    def inside(t):
        return bool(np.all(t >= lo) and np.all(t <= hi))

    for r in range(1, rounds + 1):
        U = design(r)
        pts = [t_at(centre, u) for u in U]
        outside = sum(not inside(p) for p in pts)
        if outside:
            return dict(out, status="failed", reason="design-outside-domain", x=centre.tolist(),
                        outside_points=outside, round=r,
                        detail=f"{outside} of {n_design} design points of round {r} leave the provider domain")
        y = np.array([2 * nll(centre)] + [2 * nll(p) for p in pts])
        barrier(f"response-surface-{r}-design")
        X = quadratic_features(np.vstack([np.zeros(n), U]))
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        cov = sigma_m2lnl ** 2 * np.linalg.pinv(X.T @ X)
        b, A = quadratic_parts(beta, n)
        rec = {"round": r, "centre": centre.tolist(), "residual_rms_m2lnl": float(np.sqrt(np.mean((y - X @ beta) ** 2)))}
        try:
            np.linalg.cholesky(A)
        except np.linalg.LinAlgError:
            out["rounds"].append(dict(rec, status="failed", reason="regression-not-positive-definite"))
            return dict(out, status="failed", reason="regression-not-positive-definite", x=centre.tolist())
        u_min = -np.linalg.solve(A, b)
        edm = quadratic_edm(beta, n)
        grad = np.zeros(len(beta))
        for k in range(len(beta)):   # delta method for the standard error of the EDM
            e = np.zeros(len(beta))
            e[k] = 1e-6 * max(1.0, abs(beta[k]))
            grad[k] = (quadratic_edm(beta + e, n) - quadratic_edm(beta - e, n)) / (2 * e[k])
        se = float(math.sqrt(max(grad @ cov @ grad, 0.0)))
        maha = float(math.sqrt(max(u_min @ (A / 2.0) @ u_min, 0.0)))
        checks_u = [u_min] + [u_min + sg * RESPONSE_SURFACE_CHECK_OFFSET * np.eye(n)[i] for i in range(n) for sg in (1.0, -1.0)]
        checks = [t_at(centre, u) for u in checks_u]
        if not all(inside(p) for p in checks):
            out["rounds"].append(dict(rec, status="failed", reason="design-outside-domain"))
            return dict(out, status="failed", reason="design-outside-domain", x=centre.tolist(),
                        detail=f"a direct check of round {r} leaves the provider domain")
        yc = np.array([2 * nll(p) for p in checks])
        if r < rounds and not np.all(np.isfinite(yc)):   # record mode: the next design goes with these checks
            nxt = t_at(centre, u_min)
            for u in design(r + 1):
                p = t_at(nxt, u)
                if inside(p):
                    nll(p)
        barrier(f"response-surface-{r}-checks")
        Xc = quadratic_features(np.vstack(checks_u))
        var = np.einsum("ij,jk,ik->i", Xc, cov, Xc)
        chi2v = float(np.sum((yc - Xc @ beta) ** 2 / (sigma_m2lnl ** 2 + var)))
        q99 = float(chi2d.ppf(RESPONSE_SURFACE_CHECK_QUANTILE, len(checks)))
        ok = maha <= RESPONSE_SURFACE_MAHALANOBIS_MAX and edm <= thr and se < 0.5 * thr and chi2v < q99
        out["rounds"].append(dict(rec, status="converged" if ok else "failed", edm=edm, edm_se=se, mahalanobis=maha,
                                  checks_chi2=chi2v, checks_q99=q99, minimum=t_at(centre, u_min).tolist()))
        if ok:
            return dict(out, status="converged", x=centre.tolist())
        centre = t_at(centre, u_min)
    return dict(out, status="failed", reason="round-cap", x=centre.tolist())


def response_surface_truncated(nll, x0, B, judged, lo, hi, sigma_m2lnl, thr, cfg, barrier=None):
    """F1C step 4 restricted to the provider domain (VALIDATION.md CRFLUX-F1C, rule F1C-R11; option (b) of
    escalation 21). As response_surface (F1C-R7), except: the design is truncated, not reflected: the scrambled Sobol
    sequence (seed + round) in the cube of +-1 whitened sigma is taken in order and a point is kept only when it lies
    in the provider domain, until (n+1)(n+2) points are kept (at most RESPONSE_SURFACE_CANDIDATES drawn, else the
    method stops, design-cannot-fill); direct checks outside the domain are dropped and the chi^2 quantile counts the
    checks kept. The surface minimum is taken over the domain: the unconstrained minimum when it lies inside
    (interior, F1C-R7's criteria), else the minimum on the one domain face it crosses (boundary; a lower bound only,
    else minimum-outside-domain). On the face the criteria are the same with the constrained minimum u* in place of
    u_min (EDM = (q(0) - q(u*)) / 2 on -ln L, the expected decrease from the centre), and the face's coordinate is
    judged by F1C-R10's sign test from direct probes at the face value + h and + 2h (h = cfg["boundary_step"]) with
    every other value at u*: D1 >= 0 and g >= 0, no noise allowance. The next round is centred on the minimum (on the
    face for a boundary minimum). In record mode the checks and probes of a round and the design of the next go to
    one campaign."""
    from scipy.stats import chi2 as chi2d
    from scipy.stats import qmc
    import numpy as np
    barrier = barrier or _no_barrier
    n = len(judged)
    rounds, seed, h = int(cfg.get("rounds", 3)), int(cfg.get("seed", 0)), float(cfg["boundary_step"])
    n_design = (n + 1) * (n + 2)
    out = {"rounds": [], "design_points": n_design, "checks": 2 * n + 1, "threshold": thr, "truncated": True,
           "boundary_step": h, "mahalanobis_max": RESPONSE_SURFACE_MAHALANOBIS_MAX,
           "check_quantile": RESPONSE_SURFACE_CHECK_QUANTILE, "rule": "VALIDATION.md CRFLUX-F1C F1C-R11"}
    centre = np.asarray(x0, dtype=float)

    def t_at(c, u):
        t = c.copy()
        t[judged] = c[judged] + B @ np.asarray(u, dtype=float)
        return t

    def inside(t):
        return bool(np.all(t >= lo) and np.all(t <= hi))

    def design(c, r):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            cand = qmc.Sobol(n, scramble=True, seed=seed + r).random(RESPONSE_SURFACE_CANDIDATES) * 2.0 - 1.0
        kept = [u for u in cand if inside(t_at(c, u))][:n_design]
        return np.array(kept), len(cand)

    def face_minimum(beta, c):
        """(u, face) of the regression minimum over the domain: face None inside, else (coordinate, bound)."""
        b, A = quadratic_parts(beta, n)
        u = -np.linalg.solve(A, b)
        t = t_at(c, u)
        if inside(t):
            return u, None
        crossed = [(i, "lower") for i in range(len(t)) if t[i] < lo[i]] + \
                  [(i, "upper") for i in range(len(t)) if t[i] > hi[i]]
        if len(crossed) != 1 or crossed[0][1] != "lower" or crossed[0][0] not in judged:
            return u, ("outside", crossed)
        i = crossed[0][0]
        a = B[judged.index(i), :]
        a_solved = np.linalg.solve(A, a)
        u_star = u + a_solved * ((lo[i] - c[i]) - a @ u) / (a @ a_solved)
        return u_star, (i, "lower")

    def edm_of(beta, c):
        b, A = quadratic_parts(beta, n)
        u, _ = face_minimum(beta, c)
        return float(-(b @ u + 0.5 * u @ A @ u) / 2.0)

    def on_face(t, face):
        if face is not None and face[0] != "outside":
            t = t.copy()
            t[face[0]] = lo[face[0]]   # exactly on the bound
        return t

    U, drawn = design(centre, 1)
    for r in range(1, rounds + 1):
        if len(U) < n_design:
            return dict(out, status="failed", reason="design-cannot-fill", x=centre.tolist(), round=r,
                        detail=f"{len(U)} of {drawn} Sobol candidates of round {r} lie in the provider domain")
        pts = [t_at(centre, u) for u in U]
        y = np.array([2 * nll(centre)] + [2 * nll(p) for p in pts])
        barrier(f"response-surface-{r}-design")
        X = quadratic_features(np.vstack([np.zeros(n), U]))
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        cov = sigma_m2lnl ** 2 * np.linalg.pinv(X.T @ X)
        b, A = quadratic_parts(beta, n)
        rec = {"round": r, "centre": centre.tolist(), "design_kept": len(U), "candidates_drawn": drawn,
               "residual_rms_m2lnl": float(np.sqrt(np.mean((y - X @ beta) ** 2)))}
        try:
            np.linalg.cholesky(A)
        except np.linalg.LinAlgError:
            out["rounds"].append(dict(rec, status="failed", reason="regression-not-positive-definite"))
            return dict(out, status="failed", reason="regression-not-positive-definite", x=centre.tolist())
        u_min, face = face_minimum(beta, centre)
        if face is not None and face[0] == "outside":
            out["rounds"].append(dict(rec, status="failed", reason="minimum-outside-domain", crossed=face[1]))
            return dict(out, status="failed", reason="minimum-outside-domain", x=centre.tolist())
        edm = edm_of(beta, centre)
        grad = np.zeros(len(beta))
        for k in range(len(beta)):   # delta method for the standard error of the EDM
            e = np.zeros(len(beta))
            e[k] = 1e-6 * max(1.0, abs(beta[k]))
            grad[k] = (edm_of(beta + e, centre) - edm_of(beta - e, centre)) / (2 * e[k])
        se = float(math.sqrt(max(grad @ cov @ grad, 0.0)))
        maha = float(math.sqrt(max(u_min @ (A / 2.0) @ u_min, 0.0)))
        t_min = on_face(t_at(centre, u_min), face)
        checks_u = [u_min] + [u_min + sg * RESPONSE_SURFACE_CHECK_OFFSET * np.eye(n)[i] for i in range(n)
                              for sg in (1.0, -1.0)]
        kept_u = [u for k, u in enumerate(checks_u) if k == 0 or inside(t_at(centre, u))]
        checks = [t_min] + [t_at(centre, u) for u in kept_u[1:]]
        yc = np.array([2 * nll(p) for p in checks])
        probes = []
        if face is not None:   # F1C-R10's sign test on the face: the face value + h, + 2h, all else at u*
            for k in (1, 2):
                p = t_min.copy()
                p[face[0]] = lo[face[0]] + k * h
                probes.append(2 * nll(p))
        nxt = t_min
        if r < rounds:   # record mode: the next design goes with these checks
            U_next, drawn_next = design(nxt, r + 1)
            if not (np.all(np.isfinite(yc)) and np.all(np.isfinite(probes))):
                for u in U_next:
                    nll(t_at(nxt, u))
        barrier(f"response-surface-{r}-checks")
        Xc = quadratic_features(np.vstack(kept_u))
        var = np.einsum("ij,jk,ik->i", Xc, cov, Xc)
        chi2v = float(np.sum((yc - Xc @ beta) ** 2 / (sigma_m2lnl ** 2 + var)))
        q99 = float(chi2d.ppf(RESPONSE_SURFACE_CHECK_QUANTILE, len(checks)))
        ok = maha <= RESPONSE_SURFACE_MAHALANOBIS_MAX and edm <= thr and se < 0.5 * thr and chi2v < q99
        rr = dict(rec, edm=edm, edm_se=se, mahalanobis=maha, checks_kept=len(checks), checks_chi2=chi2v,
                  checks_q99=q99, minimum=t_min.tolist(),
                  minimum_on=("interior" if face is None else {"index": face[0], "bound": face[1]}))
        if face is not None:
            m0, m1, m2 = yc[0], probes[0], probes[1]
            d1, g = float(m1 - m0), float((-3.0 * m0 + 4.0 * m1 - m2) / (2.0 * h))
            sign = {"m2lnl": [float(m0), float(m1), float(m2)], "h": h, "D1": d1, "gradient_m2lnl": g,
                    "passed": bool(d1 >= 0.0 and g >= 0.0), "se_D1": sigma_m2lnl * math.sqrt(2.0),
                    "se_gradient": sigma_m2lnl * math.sqrt(26.0) / (2.0 * h)}
            rr["sign_test"] = sign
            ok = ok and sign["passed"]
        out["rounds"].append(dict(rr, status="converged" if ok else "failed"))
        if ok:
            return dict(out, status="converged", x=centre.tolist(),
                        **({"bound_index": face[0]} if face is not None else {}))
        centre = nxt
        if r < rounds:
            U, drawn = U_next, drawn_next
    return dict(out, status="failed", reason="round-cap", x=centre.tolist())
