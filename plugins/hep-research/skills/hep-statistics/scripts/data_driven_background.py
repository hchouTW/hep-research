#!/usr/bin/env python3
"""Statistical treatment of data-driven backgrounds: ABCD, sidebands and transfer factors, ON/OFF, matrix method and
fake factors (hep-statistics MOD-7). Standard library only (the --cutflow input of kappa needs NumPy and SciPy, through
cutflow_factorization.py). The topic text (region definitions, closure, validation) is hep-measurement's
backgrounds.md; the command reference is core-stats-commands.md, section "Data-driven backgrounds".

Every likelihood is a product of Poisson terms with log-normal (Gaussian in the log) or binomial constraints for the
auxiliary measurements; intervals are profile-likelihood intervals, -2 Delta ln L = z^2 at --cl (Wilks, one
parameter), found by a one-dimensional search over the target with every nuisance profiled
(core/stats/fit_diagnostics.py resolved_fit, whose convergence verdict is reported). Estimates are never truncated: a
negative estimate is reported as it is, with a warning, and a limit is a separate question of the full likelihood.

abcd           joint fit of the four regions A (target), B, C, D with b_A = kappa b_B b_C / b_D and the signal in every
               region, lambda_X = mu s_X + b_X (s_X: expected signal at mu = 1, --signal sA,sB,sC,sD; contamination of
               B, C, D enters the fit). The non-independence factor kappa = (A D)/(B C) of the background is always in
               the model: --kappa K --kappa-rel-unc R (log-normal constraint, R > 0) estimated in MC, validation regions
               or sidebands (--kappa-source; the kappa operation computes it), never in the blinded region A. Blinded
               (--counts blind,nB,nC,nD) the target is b_A, predicted from B, C, D at the assumed signal strength --blind-mu
               (default 0). The region-by-region subtraction mu = (n_A - kappa n_B n_C / n_D) / s_A, which ignores
               contamination, is reported for comparison.
kappa          kappa = (A D)/(B C) with its uncertainty from four region yields (--yields FILE: counts, or weight sums
               and sums of squared weights) or from the event table of a cutflow/1 document (--cutflow FILE --pair X:Y,
               A = X and Y pass; the odds ratio of cutflow_factorization.py factorization): delta method on ln kappa
               (Var = sum_c S_c / W_c^2), a test of kappa = 1 (unweighted: two-sided Fisher exact; weighted: Wald on
               ln kappa) and the deviation the test detects with 80% power. The test decides only whether an extra
               systematic uncertainty is needed; not rejecting does not show independence. kappa and its uncertainty
               go into abcd in either case.
transfer       b_SR = alpha n_CR with alpha from --alpha (with --alpha-rel-unc), from the widths of a flat background
               (--sr-width, --cr-width: Li-Ma alpha = w_SR / w_SB, Cousins-Linnemann-Tucker tau = 1 / alpha), from two
               sidebands under a flat or linear background shape (--sidebands, the linear-minus-flat difference is the
               shape term), or from MC (--mc-sr W,S --mc-cr W,S, weight sum and sum of squared weights). Variance
               alpha^2 n_CR plus the transfer-factor terms (MC statistics, declared --syst components, the shape term).
               With --n-sr the signal n_SR - b_SR with the Gaussian error; at low counts this routes to on-off.
on-off         joint likelihood of n_on ~ Poisson(s + alpha b) and n_off ~ Poisson(b), alpha log-normal with
               --alpha-rel-unc (0: exact): the estimate of s with its profile-likelihood interval and the signed
               significance sqrt(q0) (equal to Li & Ma eq. 17 when alpha is exact).
matrix-method  fakes among tight objects from N_T tight and N_L loose-not-tight objects with the real and fake
               efficiencies r, f (values with uncertainties, or measurement counts k/n): the traditional inversion
               f ((r - 1) N_T + r N_L) / (r - f) with its delta-method error (can be negative; the variance grows as
               1 / (r - f)^2), and the likelihood form N_T ~ Poisson(r nu_r + f nu_f), N_L ~ Poisson((1 - r) nu_r +
               (1 - f) nu_f), nu >= 0, with r and f constrained, whose estimate f nu_f >= 0 is the primary result.
fake-factor    fakes in the tight region F (N - p) from N anti-tight objects, a prompt contamination p (MC, --prompt with
               --prompt-rel-unc) and the fake factor F (--fake-factor with --fake-factor-rel-unc, or measurement counts
               T,A with F = T / A): the traditional estimate with its delta-method error, and the likelihood form
               N ~ Poisson(t / F + p), t >= 0, with F and p constrained (primary).

Every operation checks its declared applicability conditions (contracts/tool_contracts/data_driven_background.json,
through core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives
overrides and declarations (for example the declaration no-signal-contamination for abcd).

Usage: data_driven_background.py abcd --counts nA,nB,nC,nD | --counts blind,nB,nC,nD  --signal sA,sB,sC,sD --kappa K
                                  --kappa-rel-unc R --kappa-source mc|validation|sideband [--blind-mu 0 --cl 0.6827]
       data_driven_background.py kappa (--yields FILE | --cutflow FILE --pair X:Y [--sample S --base STEP])
                                  --source mc|validation|sideband [--cl 0.6827 --level 0.05]
       data_driven_background.py transfer --n-cr N (--alpha A [--alpha-rel-unc R] | --sr-width W --cr-width W |
                                  --sidebands LO,HI,LO,HI --signal-window LO,HI --n-left N --n-right N --shape flat|linear
                                  | --mc-sr W,S --mc-cr W,S) [--shape-rel-unc R --syst NAME=R ... --n-sr N --cl]
       data_driven_background.py on-off --n-on N --n-off N --alpha A [--alpha-rel-unc R --cl]
       data_driven_background.py matrix-method --n-tight N --n-loose-not-tight N (--real-eff R,S | --real-counts K/N)
                                  (--fake-eff F,S | --fake-counts K/N) [--cl]
       data_driven_background.py fake-factor --n-anti N (--fake-factor F --fake-factor-rel-unc R | --fake-counts T,A)
                                  [--prompt P --prompt-rel-unc R --cl]
Exit codes: 0 ok; 1 refused or failed (a control region is empty, a fit did not converge, the kappa cells are not all
positive); 2 bad input (also a reject condition); 3 incomplete (the applicability declaration is missing; NumPy or
SciPy missing for --cutflow). Output JSON labelled [General method].
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import importlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/data_driven_background.py"  # key of the declarations in the applicability table
DEFAULT_CL = 0.6827
POWER = 0.8              # power at which kappa reports the detectable deviation (the usual design value)
REL_TOL = 1e-7           # tolerance of the one-dimensional searches in units of the step; for the minimum also of |t|
Q_TOL = 1e-4             # tolerance on -2 Delta ln L of the endpoint search (|g| < Q_TOL / 2 in -ln L)
ENDPOINT_Q_TOL = 1e-3    # re-evaluated q at a returned endpoint must equal z^2 within this (refit noise ~ EDM 1e-5)
GRID_POINTS = 13         # profile points of the post-check over [lower, upper] (plus one beyond each end)
MAX_RESTARTS = 2         # restarts of the minimization from a grid point found below the minimum
MINIMUM_SLACK = 1e-4          # a profile point below the minimum by more than this means the minimum was not found
MAX_EXPAND = 60          # doublings of the search step before an endpoint is declared unbounded
FISHER_RTOL = 1e-7       # tables as probable as the observed one within this relative tolerance count (scipy's choice)
REGIONS = ("A", "B", "C", "D")
CELL_OF = {"A": "11", "B": "10", "C": "01", "D": "00"}   # A = X and Y pass, B = X only, C = Y only, D = neither
SOURCES = ("mc", "validation", "sideband")
CAP_COUNT = 10 ** 9      # counts above this are not a validated use of the double-precision Poisson terms
GARWOOD_MAX = 500        # the exact Poisson interval of a control count is summed directly only up to this count


class BackgroundError(ValueError):
    """Malformed or out-of-range input (exit 2)."""


class Incomplete(Exception):
    """The input lacks what the operation needs (exit 3, status incomplete)."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def _plugin_root() -> str:
    return str(Path(__file__).resolve().parents[3])


def _import(name: str):
    """A plugin module (core.stats.*), with the plugin root added only if the import needs it."""
    try:
        return importlib.import_module(name)
    except ImportError:
        if _plugin_root() not in sys.path:
            sys.path.insert(0, _plugin_root())
        return importlib.import_module(name)


def _applicability():
    return _import("core.stats.applicability")


def _context(operation: str, options: dict):
    ap = _applicability()
    return ap.Context(ap.load(ENTRY, operation), options, error=BackgroundError)


def _finite(x):
    return float(x) if x is not None and math.isfinite(x) else None


def z_of(cl: float) -> float:
    """Two-sided normal quantile: the interval -2 Delta ln L <= z^2 has coverage cl for one parameter (Wilks)."""
    return NormalDist().inv_cdf(0.5 + cl / 2)


# ------------------------------------------------------------------------------------------------- likelihood terms
def pois(n: float, lam: float) -> float:
    """-ln Poisson(n | lam) above its minimum over lam (at lam = n); +inf outside the domain (lam < 0, or lam = 0 with
    n > 0). Without that offset, n ln n, the rounding of -ln L at 1e8 events would hide the curvature."""
    if lam > 0 and lam < math.inf:
        return lam - n - n * (math.log1p((lam - n) / n) if abs(lam - n) < 0.5 * n else math.log(lam / n)) if n > 0 else lam
    if lam == 0 and n == 0:
        return 0.0
    return math.inf


def binom(k: float, n: float, p: float) -> float:
    """-ln Binomial(k | n, p) without the binomial coefficient; +inf outside 0 < p < 1 (p = 0 or 1 allowed when the
    corresponding count term vanishes)."""
    out = 0.0
    if k > 0:
        if p <= 0:
            return math.inf
        out -= k * math.log(p)
    if n - k > 0:
        if p >= 1:
            return math.inf
        out -= (n - k) * math.log1p(-p)
    return out


def _expit(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


def _exp(x: float) -> float:
    return math.exp(x) if x < 700 else math.inf


# ------------------------------------------------------------------------------------------------- profile engine
class Profile:
    """Profile likelihood of a scalar target t: nll(t, nuisances) -> -ln L (+inf outside the domain). value(t) is
    min over the nuisances (resolved_fit with the target fixed) from two starts, the last good point and start(t) (a
    feasible point of the model), keeping the lowest converged fit. boundary(t), when the model has one, gives the
    nuisance minimum on a face of the domain where a region with zero observed events has expectation 0 (a valid
    boundary minimum, section 7.4; it is used when no interior fit converges or when it is lower) as (value,
    nuisances, FitResult). The target's own domain is [lo, hi]."""

    def __init__(self, nll, start, lo: float = -math.inf, hi: float = math.inf, boundary=None, extra_starts=None):
        self.nll, self.start, self.lo, self.hi, self.boundary = nll, start, lo, hi, boundary
        self.extra_starts = extra_starts  # extra_starts(t) -> further starting points (multi-start), or None
        self.last = None
        self.evaluations = 0
        self.on_boundary: set = set()
        self._fd = _import("core.stats.fit_diagnostics")

    def fit(self, t: float):
        """(value, nuisances, FitResult or None) at fixed t."""
        if t < self.lo or t > self.hi or not math.isfinite(t):
            return math.inf, None, None
        self.evaluations += 1
        cold = self.start(t)
        if not cold:  # no nuisance
            return self.nll(t, []), [], None
        best = None
        more = self.extra_starts(t) if self.extra_starts is not None else []
        for s in [x for x in (self.last, cold) if x is not None] + list(more):
            # resolved: the error of ln b is 1 / sqrt(count), below newton_fit's step from about 1e6 events
            res = self._fd.resolved_fit(lambda x: self.nll(t, x), list(s))
            if best is None or (res.ok and not best[2].ok) or (res.ok == best[2].ok and res.fval < best[0]):
                best = (res.fval, res.x, res)
        if self.boundary is not None:
            cand = self.boundary(t)
            if cand is not None and cand[2] is not None and cand[2].ok and math.isfinite(cand[0]) and (
                    not best[2].ok or cand[0] < best[0]):
                best = cand
                self.on_boundary.add(t)
            else:
                self.on_boundary.discard(t)
        if best[2].ok:
            self.last = list(best[1])
        return best

    def value(self, t: float) -> float:
        return self.fit(t)[0]


def _minimize(prof: Profile, t0: float, step: float) -> tuple[float, float, bool]:
    """Minimum of the profile over the target: bracket from t0 with the scale step, then Brent's method. Returns
    (t_hat, value, at_lower_bound)."""
    f0 = prof.value(t0)
    if not math.isfinite(f0):  # the start is outside the domain: move towards the inside
        for k in range(MAX_EXPAND):
            for t in (t0 + step * 2 ** k, t0 - step * 2 ** k):
                if math.isfinite(prof.value(t)):
                    t0, f0 = t, prof.value(t)
                    break
            if math.isfinite(f0):
                break
        if not math.isfinite(f0):
            raise BackgroundError("the likelihood is not finite anywhere near the starting value")
    a, fa = t0 - step, prof.value(t0 - step) if t0 - step >= prof.lo else math.inf
    c, fc = t0 + step, prof.value(t0 + step)
    b, fb = t0, f0
    if t0 - step < prof.lo:
        a, fa = prof.lo, prof.value(prof.lo)
    k = 0
    while fa < fb and k < MAX_EXPAND:  # walk left
        if a <= prof.lo:
            return prof.lo, fa, True
        c, fc, b, fb = b, fb, a, fa
        a = max(prof.lo, b - step * 2 ** (k + 1))
        fa = prof.value(a)
        k += 1
    k = 0
    while fc < fb and k < MAX_EXPAND:  # walk right
        a, fa, b, fb = b, fb, c, fc
        c = b + step * 2 ** (k + 1)
        fc = prof.value(c)
        k += 1
    if fc < fb or fa < fb:
        raise BackgroundError("the profile likelihood has no minimum in a bounded range of the target")
    # Brent's method on [a, c] with b inside
    gold = 0.3819660112501051
    x = w = v = b
    fx = fw = fv = fb
    d = e = 0.0
    tol_abs = REL_TOL * max(abs(step), 1e-300)
    for _ in range(200):
        m = 0.5 * (a + c)
        tol = min(REL_TOL * abs(x), 1e-5 * abs(step)) + tol_abs   # a large count is far above its error, the step
        if abs(x - m) <= 2 * tol - 0.5 * (c - a):
            break
        use_golden = True
        if abs(e) > tol:
            r = (x - w) * (fx - fv) if all(map(math.isfinite, (fx, fw, fv))) else 0.0
            q = (x - v) * (fx - fw) if all(map(math.isfinite, (fx, fw, fv))) else 0.0
            p = (x - v) * q - (x - w) * r
            q = 2.0 * (q - r)
            if q > 0:
                p = -p
            q = abs(q)
            if q != 0 and abs(p) < abs(0.5 * q * e) and a * q < p + x * q < c * q:
                e, d = d, p / q
                u = x + d
                if u - a < 2 * tol or c - u < 2 * tol:
                    d = tol if x < m else -tol
                use_golden = False
        if use_golden:
            e = (a - x) if x >= m else (c - x)
            d = gold * e
        u = x + (d if abs(d) >= tol else (tol if d > 0 else -tol))
        fu = prof.value(u)
        if fu <= fx:
            if u >= x:
                a = x
            else:
                c = x
            v, fv, w, fw, x, fx = w, fw, x, fx, u, fu
        else:
            if u < x:
                a = u
            else:
                c = u
            if fu <= fw or w == x:
                v, fv, w, fw = w, fw, u, fu
            elif fu <= fv or v == x or v == w:
                v, fv = u, fu
    if math.isfinite(prof.lo):  # a minimum on the lower bound: Brent stops within its tolerance of it
        f_lo = prof.value(prof.lo)
        if f_lo <= fx:
            return prof.lo, f_lo, True
    return x, fx, False


def _endpoint(prof: Profile, t_hat: float, f_hat: float, half: float, step: float, side: int) -> dict:
    """The endpoint on one side (side -1 or +1) where the profile rises by half = z^2 / 2 above its minimum: bracket,
    then bisection while the outer end is outside the domain and the Illinois variant of regula falsi (the function
    value of an end kept twice in a row is halved). converged is False unless |g| < Q_TOL / 2 at the returned point
    (a domain edge or the lower bound inside the interval are reported as such)."""
    def g(t):
        return prof.value(t) - f_hat - half
    inner, g_in = t_hat, -half
    for k in range(MAX_EXPAND):
        t = t_hat + side * step * 2 ** k
        if side < 0 and t <= prof.lo:
            g_lo = g(prof.lo)
            if math.isfinite(g_lo) and g_lo < 0:
                return {"value": prof.lo, "at_bound": True, "converged": True}
            t = prof.lo
        gt = g(t)
        if not math.isfinite(gt) or gt >= 0:
            outer, g_out = t, gt
            break
        inner, g_in = t, gt
    else:
        return {"value": None, "unbounded": True, "converged": True}
    best_t, best_g = (outer, g_out) if math.isfinite(g_out) and abs(g_out) < abs(g_in) else (inner, g_in)
    kept = None
    for _ in range(300):
        if abs(best_g) < Q_TOL / 2:
            return {"value": best_t, "converged": True}
        if abs(outer - inner) <= max(REL_TOL * abs(step), 4 * math.ulp(inner)):
            break
        if math.isfinite(g_out):
            t = (inner * g_out - outer * g_in) / (g_out - g_in)
            if not (min(inner, outer) < t < max(inner, outer)):
                t = 0.5 * (inner + outer)
        else:
            t = 0.5 * (inner + outer)
        gt = g(t)
        if math.isfinite(gt) and abs(gt) < abs(best_g):
            best_t, best_g = t, gt
        if not math.isfinite(gt) or gt > 0:
            outer, g_out = t, gt
            if kept == "inner" and math.isfinite(g_out):
                g_in *= 0.5
            kept = "inner"
        else:
            inner, g_in = t, gt
            if kept == "outer" and math.isfinite(g_out):
                g_out *= 0.5
            kept = "outer"
    if abs(best_g) < Q_TOL / 2:
        return {"value": best_t, "converged": True}
    if side < 0 and g_in < 0 and math.isfinite(prof.lo) and \
            abs(inner - prof.lo) <= REL_TOL * (abs(inner) + abs(step)) + 1e-9 * abs(step):
        # the profile stays below z^2 / 2 up to the lower bound, where the likelihood is only a limit
        return {"value": prof.lo, "at_bound": True, "limit": True, "converged": True, "q_inner": 2 * (g_in + half)}
    if not math.isfinite(g_out) and g_in < 0:
        return {"value": inner, "at_domain_edge": True, "converged": True, "g": g_in}
    return {"value": best_t, "converged": False, "g": best_g}


def profile_estimate(prof: Profile, t0: float, step: float, cl: float) -> dict:
    """Estimate, profile-likelihood interval at cl and the fit verdicts of the points that define them."""
    if not (step > 0 and math.isfinite(step)):
        step = max(1.0, abs(t0)) * 0.1
    half = z_of(cl) ** 2 / 2
    restarts, grid_low = 0, None
    t_hat, f_hat, at_lo = _minimize(prof, t0, step)
    while True:
        lo = _endpoint(prof, t_hat, f_hat, half, step, -1)
        hi = _endpoint(prof, t_hat, f_hat, half, step, +1)
        grid_low = _grid_check(prof, t_hat, f_hat, lo, hi, step)
        if grid_low is None or restarts >= MAX_RESTARTS:
            break
        restarts += 1  # a point below the minimum: restart the minimization there
        t_hat, f_hat, at_lo = _minimize(prof, grid_low[0], step)
    fits = {}
    converged = lo["converged"] and hi["converged"] and grid_low is None
    boundary = []
    for key, t, end in (("estimate", t_hat, None), ("lower", lo.get("value"), lo), ("upper", hi.get("value"), hi)):
        if t is None or (end is not None and end.get("limit")):
            continue
        v, nuis, res = prof.fit(t)
        fits[key] = res.as_dict() if res is not None else {"status": "converged", "reasons": [], "note": "no nuisance"}
        if t in prof.on_boundary:
            fits[key]["boundary_minimum"] = True
            boundary.append(key)
        converged = converged and math.isfinite(v) and (res is None or res.ok)
        if math.isfinite(v) and v < f_hat - MINIMUM_SLACK:  # a lower point than the minimum: the search did not find it
            converged = False
            fits[key]["below_minimum"] = v - f_hat
        if end is not None and math.isfinite(v):  # self-consistency of every crossing endpoint: q = z^2
            end["q"] = 2 * (v - f_hat)
            crossing = not (end.get("at_bound") or end.get("at_domain_edge"))
            if (crossing and abs(end["q"] - 2 * half) > ENDPOINT_Q_TOL) or end["q"] > 2 * half + ENDPOINT_Q_TOL:
                end["converged"] = False
                converged = False
    v, nuis, _ = prof.fit(t_hat)
    return {"estimate": t_hat, "interval": [lo.get("value"), hi.get("value")], "cl": cl, "nll_min": f_hat,
            "estimate_at_lower_bound": at_lo, "lower": lo, "upper": hi, "nuisances_at_estimate": nuis,
            "grid_check": {"points": GRID_POINTS, "restarts": restarts,
                           "below_minimum_at": (None if grid_low is None else grid_low[0])},
            "fits": fits, "converged": converged, "boundary_minimum_at": boundary, "evaluations": prof.evaluations}


def _grid_check(prof: Profile, t_hat: float, f_hat: float, lo: dict, hi: dict, step: float):
    """Scan the target over the interval and a margin beyond each end (GRID_POINTS points): (t, value) of the lowest
    point below f_hat - MINIMUM_SLACK, or None. A lower point means the minimization or a nuisance fit missed the
    global minimum (it would make the estimate and the interval wrong)."""
    a = lo.get("value") if lo.get("value") is not None else t_hat - 4 * step
    b = hi.get("value") if hi.get("value") is not None else t_hat + 4 * step
    width = max(b - a, step)
    pts = [a + (b - a) * k / (GRID_POINTS - 1) for k in range(GRID_POINTS)]
    pts += [a - 0.25 * width, b + 0.25 * width]
    worst = None
    for t in pts:
        if t < prof.lo or t > prof.hi or not math.isfinite(t):
            continue
        v = prof.value(t)
        if math.isfinite(v) and v < f_hat - MINIMUM_SLACK and (worst is None or v < worst[1]):
            worst = (t, v)
    return worst


def _q_at(prof: Profile, t: float, f_hat: float):
    v = prof.value(t)
    return max(0.0, 2 * (v - f_hat)) if math.isfinite(v) else None


# ------------------------------------------------------------------------------------------------- ABCD
def abcd_unblinded(n: dict, s: dict, kappa: float, rel: float):
    """Profile of mu: nuisances ln b_B, ln b_C, ln b_D, theta (kappa = K exp(R theta), theta ~ N(0, 1))."""
    lk = math.log(kappa)

    def nll(mu, x):
        bb, bc, bd = _exp(x[0]), _exp(x[1]), _exp(x[2])
        th = x[3]
        if not (bd > 0 and math.isfinite(bb * bc)):
            return math.inf
        ba = _exp(lk + rel * th) * bb * bc / bd
        return (pois(n["A"], mu * s["A"] + ba) + pois(n["B"], mu * s["B"] + bb) + pois(n["C"], mu * s["C"] + bc)
                + pois(n["D"], mu * s["D"] + bd) + 0.5 * th * th)

    def start(mu):  # feasible: lambda_X >= n_X >= 0 for B, C, D and lambda_A > 0 (b_D lowered when mu s_A < 0)
        bb, bc, bd = (max(n[x] - mu * s[x], 0.5) for x in ("B", "C", "D"))
        need = 0.5 - mu * s["A"]
        if kappa * bb * bc / bd < need:
            bd = kappa * bb * bc / need
        return [math.log(bb), math.log(bc), math.log(bd), 0.0]

    if not (n["A"] == 0 and s["A"] > 0):
        return nll, start, None
    b_nll, b_start = abcd_blinded(n, s, kappa, rel, None)
    fd = _import("core.stats.fit_diagnostics")

    def boundary(mu):
        """lambda_A = 0 (n_A = 0): b_A = -mu s_A > 0, the other regions profiled at signal strength mu."""
        ba = -mu * s["A"]
        if not ba > 0:
            return None
        res = fd.resolved_fit(lambda x: b_nll(ba, x, mu), b_start(ba, mu))
        if not res.ok:
            return None
        lb, lc, th = res.x
        ld = lk + rel * th + lb + lc - math.log(ba)
        return res.fval, [lb, lc, ld, th], res
    return nll, start, boundary


def abcd_blinded(n: dict, s: dict, kappa: float, rel: float, mu_c: float):
    """Profile of b_A: nuisances ln b_B, ln b_C, theta; b_D = kappa b_B b_C / b_A; A not used."""
    lk = math.log(kappa)

    def nll(ba, x, mu=None):
        m = mu_c if mu is None else mu
        if not ba > 0:
            return math.inf
        bb, bc, th = _exp(x[0]), _exp(x[1]), x[2]
        bd = _exp(lk + rel * th) * bb * bc / ba
        return (pois(n["B"], m * s["B"] + bb) + pois(n["C"], m * s["C"] + bc) + pois(n["D"], m * s["D"] + bd)
                + 0.5 * th * th)

    def start(ba, mu=None):
        m = mu_c if mu is None else mu
        return [math.log(max(n[x] - m * s[x], 0.5)) for x in ("B", "C")] + [0.0]
    return nll, start


def region_by_region(n: dict, s: dict, kappa: float, rel: float) -> dict:
    """mu = (n_A - kappa n_B n_C / n_D) / s_A with first-order (delta-method) error; ignores contamination."""
    if min(n["B"], n["C"], n["D"]) <= 0:
        return {"estimate": None, "reason": "undefined: n_B, n_C or n_D is zero"}
    b = kappa * n["B"] * n["C"] / n["D"]
    var_b = b * b * (1 / n["B"] + 1 / n["C"] + 1 / n["D"] + rel * rel)
    out = {"background_A": b, "background_A_sigma": math.sqrt(var_b),
           "method": "b_A = kappa n_B n_C / n_D, Poisson errors of B, C, D and the kappa uncertainty to first order; "
                     "signal contamination of B, C, D ignored"}
    if n.get("A") is not None and s["A"] > 0:
        out.update(estimate=(n["A"] - b) / s["A"], sigma=math.sqrt(n["A"] + var_b) / s["A"])
    return out


def run_abcd(a, opts):
    ctx = _context("abcd", opts)
    counts = _counts4(a.counts)
    sig = _floats4(a.signal, "--signal")
    if any(v < 0 for v in sig.values()):
        raise BackgroundError("--signal yields must be >= 0")
    blinded = counts["A"] is None
    if not blinded and not sig["A"] > 0:
        raise BackgroundError("the signal yield of region A (first value of --signal) must be > 0 to estimate mu")
    if not (a.kappa is not None and a.kappa > 0 and math.isfinite(a.kappa)):
        raise BackgroundError("--kappa must be a finite number > 0 (the non-independence factor of the background)")
    rel = a.kappa_rel_unc
    if rel is None or not math.isfinite(rel) or rel < 0:
        raise BackgroundError("--kappa-rel-unc must be a finite number >= 0")
    ctx.check("kappa-uncertainty", rel > 0, evidence={"kappa": a.kappa, "kappa_rel_unc": rel, "source": a.kappa_source})
    if not math.isfinite(a.blind_mu):
        raise BackgroundError("--blind-mu must be finite")
    contaminated = any(sig[x] > 0 for x in ("B", "C", "D"))
    if not contaminated:  # the contamination is in the model when given; otherwise its absence is a declaration
        ctx.check("signal-contamination")
    controls = {x: counts[x] for x in ("B", "C", "D")}
    out = {"label": LABEL, "operation": "abcd", "blinded": blinded, "counts": counts, "signal": sig,
           "kappa": {"value": a.kappa, "rel_unc": rel, "source": a.kappa_source,
                     "constraint": "log-normal: kappa = K exp(R theta), theta ~ N(0, 1)"},
           "model": ("lambda_X = mu s_X + b_X, b_A = kappa b_B b_C / b_D" if not blinded else
                     "lambda_X = mu_c s_X + b_X for X in B, C, D with b_D = kappa b_B b_C / b_A; region A not used")}
    ctx.check("control-regions-nonempty", min(controls.values()) >= 1, evidence=controls,
              message=("an empty control region leaves b_A unidentified (b_D -> 0 makes b_A unbounded): more "
                       "control-region statistics or an external constraint on the empty region is needed"
                       if min(controls.values()) < 1 else None))
    if ctx.fired.get("control-regions-nonempty"):
        return ctx.finish(out)
    used = [counts[x] for x in REGIONS if counts[x] is not None]
    ctx.check("asymptotic-counts", min(used), evidence={"min_count": min(used)})
    if blinded:
        nll, start = abcd_blinded(counts, sig, a.kappa, rel, a.blind_mu)
        b0 = a.kappa * max(counts["B"] - a.blind_mu * sig["B"], 0.5) * max(counts["C"] - a.blind_mu * sig["C"], 0.5) / \
            max(counts["D"] - a.blind_mu * sig["D"], 0.5)
        step = b0 * math.sqrt(1 / max(counts["B"], 1) + 1 / max(counts["C"], 1) + 1 / max(counts["D"], 1) + rel * rel)
        prof = Profile(nll, start, lo=0.0)
        res = profile_estimate(prof, b0, step, a.cl)
        res["target"] = "b_A"
        res["assumed_mu"] = a.blind_mu
        if contaminated and a.blind_mu == 0:
            out["contamination_note"] = ("the contamination of B, C, D is given but enters only at --blind-mu != 0: "
                                         "at the default 0 the prediction of b_A is the background-only one")
        out["background_A"] = _public(res)
        bb, bc, th = (_exp(res["nuisances_at_estimate"][0]), _exp(res["nuisances_at_estimate"][1]),
                      res["nuisances_at_estimate"][2]) if res["nuisances_at_estimate"] else (None, None, None)
        if bb is not None:
            out["background_A"]["profiled"] = {"b_B": bb, "b_C": bc, "kappa": a.kappa * _exp(rel * th),
                                               "b_D": a.kappa * _exp(rel * th) * bb * bc / res["estimate"]}
    else:
        nll, start, boundary = abcd_unblinded(counts, sig, a.kappa, rel)
        rr = region_by_region(counts, sig, a.kappa, rel)
        mu0 = rr.get("estimate") if rr.get("estimate") is not None else 0.0
        step = rr.get("sigma") or 1.0
        prof = Profile(nll, start, boundary=boundary)
        res = profile_estimate(prof, mu0, step, a.cl)
        res["target"] = "mu"
        q0 = _q_at(prof, 0.0, res["nll_min"])
        out["mu"] = _public(res)
        out["mu"]["q0"] = q0
        out["mu"]["significance"] = (math.copysign(math.sqrt(q0), res["estimate"]) if q0 is not None else None)
        x = res["nuisances_at_estimate"]
        if x:
            kap = a.kappa * _exp(rel * x[3])
            bb, bc, bd = _exp(x[0]), _exp(x[1]), _exp(x[2])
            out["mu"]["profiled"] = {"b_A": kap * bb * bc / bd, "b_B": bb, "b_C": bc, "b_D": bd, "kappa": kap}
        out["region_by_region"] = rr
        ctx.check("estimate-nonnegative", res["estimate"] >= 0, evidence={"estimate": res["estimate"]},
                  message=("mu is negative: reported as it is, never truncated to 0; a limit is computed from the "
                           "full likelihood" if res["estimate"] < 0 else None))
    ctx.check("fit-converged", res["converged"], evidence=_fit_evidence(res))
    _boundary_item(ctx, res)
    return ctx.finish(out)


def _fit_evidence(res: dict) -> dict:
    ev = {k: v["status"] for k, v in res["fits"].items()}
    for side in ("lower", "upper"):
        if not res[side].get("converged", True):
            ev[f"{side}_endpoint"] = "not converged"
    return ev


def _boundary_item(ctx, res: dict) -> None:
    """The ledger item boundary-minimum (numerical guard, section 7.4) when a nuisance minimum lay on lambda = 0 of a
    region with no observed events at the estimate or an endpoint."""
    if res.get("boundary_minimum_at"):
        ctx.guard_item({"name": "boundary-minimum", "source": "numerical-guard", "result": "pass", "action": "none",
                        "summary": True, "evidence": {"at": res["boundary_minimum_at"]},
                        "note": "the nuisance minimum lies on the boundary lambda = 0 of a region with n = 0 (a valid "
                                "boundary minimum); the profile value there is exact"})


def _public(res: dict) -> dict:
    keep = ("target", "estimate", "interval", "cl", "estimate_at_lower_bound", "lower", "upper", "fits", "converged",
            "assumed_mu")
    return {k: res[k] for k in keep if k in res}


# ------------------------------------------------------------------------------------------------- kappa
def _lfact(k: int) -> float:
    return math.lgamma(k + 1)


def fisher_pvalue(n11: int, n10: int, n01: int, n00: int) -> float:
    """Two-sided Fisher exact p-value: the hypergeometric probability of the tables (same margins) at most as
    probable as the observed one, within FISHER_RTOL."""
    r1, c1, tot = n11 + n10, n11 + n01, n11 + n10 + n01 + n00
    lo, hi = max(0, r1 + c1 - tot), min(r1, c1)
    base = _lfact(r1) + _lfact(tot - r1) + _lfact(c1) + _lfact(tot - c1) - _lfact(tot)

    def lp(x):
        return base - _lfact(x) - _lfact(r1 - x) - _lfact(c1 - x) - _lfact(tot - r1 - c1 + x)
    obs = lp(n11)
    p = sum(math.exp(lp(x)) for x in range(lo, hi + 1) if lp(x) <= obs + math.log1p(FISHER_RTOL))
    return min(1.0, p)


def kappa_from_cells(w: dict, s: dict, counts: dict | None, cl: float, level: float) -> dict:
    """kappa = W_A W_D / (W_B W_C), Var(ln kappa) = sum_c S_c / W_c^2 (independent Poisson cells; Woolf for counts)."""
    if not all(w[x] > 0 for x in REGIONS):
        return {"value": None, "reason": "undefined: a region yield is not positive"}
    k = w["A"] * w["D"] / (w["B"] * w["C"])
    sig = math.sqrt(sum(s[x] / w[x] ** 2 for x in REGIONS))
    z = z_of(cl)
    za, zp = NormalDist().inv_cdf(1 - level / 2), NormalDist().inv_cdf(POWER)
    if counts is not None:
        p = fisher_pvalue(counts["A"], counts["B"], counts["C"], counts["D"])
        kappa_test = {"method": "two-sided Fisher exact test of kappa = 1 (unweighted counts)", "p_value": p}
    else:
        zt = math.log(k) / sig if sig > 0 else math.inf
        kappa_test = {"method": "Wald test of ln kappa = 0 (weighted yields, delta-method variance)",
                "p_value": math.erfc(abs(zt) / math.sqrt(2.0))}
    kappa_test["level"] = level
    kappa_test["rejects"] = kappa_test["p_value"] < level
    return {"value": k, "sigma_log": sig, "interval": [k * math.exp(-z * sig), k * math.exp(z * sig)], "cl": cl,
            "method": "delta method on ln kappa over the four regions (Var = sum S_c / W_c^2)", "test": kappa_test,
            "detectable_deviation": math.exp((za + zp) * sig),
            "detectable_deviation_definition": (f"approximate (Wald on ln kappa, also for the Fisher test, which is "
                                                f"conservative, so its real factor is somewhat larger): the factor "
                                                f"kappa (or 1/kappa) that the test at level {level} detects "
                                                f"with power {POWER}: exp((z_(1-level/2) + z_power) sigma_log)")}


def _yields(path: str):
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BackgroundError(f"no such file: {path}") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackgroundError(f"cannot read {path}: {exc}") from None
    if not isinstance(doc, dict) or set(doc.get("regions", {})) != set(REGIONS):
        raise BackgroundError('the yields file needs {"regions": {"A": ..., "B": ..., "C": ..., "D": ...}}')
    w, s, counts = {}, {}, {}
    for x in REGIONS:
        r = doc["regions"][x]
        if isinstance(r, bool) or not isinstance(r, (int, dict)):
            raise BackgroundError(f"region {x}: a count (integer >= 0) or {{sumw, sumw2}}")
        if isinstance(r, int):
            if r < 0:
                raise BackgroundError(f"region {x}: the count must be >= 0")
            w[x], s[x], counts[x] = float(r), float(r), r
        else:
            sw, s2 = r.get("sumw"), r.get("sumw2")
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (sw, s2)) \
                    or s2 < 0:
                raise BackgroundError(f"region {x}: sumw and sumw2 must be finite numbers, sumw2 >= 0")
            if sw != 0 and s2 <= 0:  # sumw2 >= sumw^2 / N > 0 for any non-empty weighted region
                raise BackgroundError(f"region {x}: sumw {sw} with sumw2 {s2} is inconsistent (sumw2 > 0 when "
                                      "sumw != 0)")
            w[x], s[x] = float(sw), float(s2)
    if any(not isinstance(doc["regions"][x], int) for x in REGIONS):
        counts = None
    return w, s, counts


def _cutflow_cells(a):
    """The four region yields from a cutflow/1 event table, through cutflow_factorization.py (needs NumPy, SciPy)."""
    try:
        import numpy  # noqa: F401  (cutflow_factorization needs it)
        import scipy  # noqa: F401
    except ImportError:
        raise Incomplete("dependency-missing", "--cutflow needs NumPy and SciPy (cutflow_factorization.py)") from None
    mod = sys.modules.get("cutflow_factorization")
    if mod is None:
        spec = importlib.util.spec_from_file_location("cutflow_factorization",
                                                      Path(__file__).with_name("cutflow_factorization.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["cutflow_factorization"] = mod
        spec.loader.exec_module(mod)
    if not a.pair or a.pair.count(":") != 1:
        raise BackgroundError("--pair X:Y names the two cuts that define the ABCD plane (A = both pass)")
    x, y = (p.strip() for p in a.pair.split(":"))
    try:
        doc, view, sample, sel, _ = mod.load(a.cutflow, a.sample)
        base, cuts = sel.resolve(f"{x},{y}", None, a.base, 2)
        pred, wts = sel.predicates(base, cuts)
    except mod.Incomplete as exc:
        raise Incomplete(exc.reason, str(exc)) from None
    except mod.FactorizationError as exc:
        raise BackgroundError(str(exc)) from None
    cw, cs, cn = mod.table_of(pred[cuts.index(x)], pred[cuts.index(y)], wts)
    w = {r: cw[CELL_OF[r]] for r in REGIONS}
    s = {r: cs[CELL_OF[r]] for r in REGIONS}
    counts = {r: cn[CELL_OF[r]] for r in REGIONS} if sel.unweighted else None
    return w, s, counts, {"cutflow_id": doc.get("cutflow_id"), "sample": sample["name"], "base": base, "pair": [x, y]}


def run_kappa(a, opts):
    ctx = _context("kappa", opts)
    if (a.yields is None) == (a.cutflow is None):
        raise BackgroundError("give exactly one of --yields and --cutflow")
    if a.yields is not None:
        w, s, counts = _yields(a.yields)
        origin = {"yields": a.yields}
    else:
        w, s, counts, origin = _cutflow_cells(a)
    res = kappa_from_cells(w, s, counts, a.cl, a.level)
    out = {"label": LABEL, "operation": "kappa", "source": a.source, "origin": origin,
           "yields": {x: {"sumw": w[x], "sumw2": s[x]} for x in REGIONS}, "kappa": res,
           "statement": ("kappa and its uncertainty enter the ABCD likelihood whatever the test says (abcd --kappa "
                         "--kappa-rel-unc); the test decides only whether an extra systematic uncertainty is needed, "
                         "and a test that does not reject does not show independence")}
    if counts is not None:
        out["counts"] = counts
    ctx.check("kappa-defined", res["value"] is not None, evidence={x: w[x] for x in REGIONS})
    if res["value"] is not None:
        out["for_abcd"] = {"kappa": res["value"], "kappa_rel_unc": res["sigma_log"], "kappa_source": a.source}
        # the power matters only when the test does not reject: then the detectable deviation is judged
        shown = 1.0 if res["test"]["rejects"] else res["detectable_deviation"]
        ctx.check("independence-test-power", shown,
                  evidence={"detectable_deviation": res["detectable_deviation"], "rejects": res["test"]["rejects"]})
        out["extra_systematic_indicated"] = res["test"]["rejects"]
    return ctx.finish(out)


# ------------------------------------------------------------------------------------------------- transfer, on-off
def on_off_b_hat(n_on: int, n_off: int, sv: float, al: float) -> float:
    """The b maximizing Poisson(n_on | s + alpha b) Poisson(n_off | b) at fixed s and alpha, on the domain
    s + alpha b >= 0, b >= 0: the larger root of alpha (1 + alpha) b^2 + ((1 + alpha) s - alpha (n_on + n_off)) b -
    n_off s = 0 (with n_on = 0 the roots are n_off / (1 + alpha) and -s / alpha, so the boundary s + alpha b = 0 is the
    root when it is the larger one: a valid boundary minimum)."""
    if n_on == 0:  # the two roots in closed form; the boundary root -s / alpha exactly when it is the larger
        return max(n_off / (1 + al), -sv / al, 0.0)
    qa = al * (1 + al)
    qb = (1 + al) * sv - al * (n_on + n_off)
    qc = -n_off * sv
    disc = max(qb * qb - 4 * qa * qc, 0.0)
    root = (-qb + math.sqrt(disc)) / (2 * qa)
    return max(root, 0.0, -sv / al)


def on_off_profile(n_on: int, n_off: int, alpha: float, rel: float):
    """Profile of s: b in closed form (on_off_b_hat); theta (alpha = A exp(R theta)) the only nuisance when R > 0."""
    la = math.log(alpha)

    def nll(sv, x):
        al = _exp(la + rel * x[0]) if rel > 0 else alpha
        if not (0 < al < math.inf):
            return math.inf
        b = on_off_b_hat(n_on, n_off, sv, al)
        lam = sv + al * b
        if n_on == 0 and b == -sv / al:  # the boundary root: lambda_on = 0 exactly (rounding gives a tiny negative)
            lam = 0.0
        out = pois(n_on, lam) + pois(n_off, b)
        return out + (0.5 * x[0] * x[0] if rel > 0 else 0.0)

    def start(sv):
        return [0.0] if rel > 0 else []
    return nll, start


def garwood(n: int, cl: float) -> list | None:
    """Central exact (Garwood) interval of a Poisson mean from n (stdlib: bisection on the Poisson CDF); None above
    GARWOOD_MAX counts, where the direct CDF sum is not used (the Gaussian error applies there)."""
    if n > GARWOOD_MAX:
        return None
    tail = (1 - cl) / 2

    def cdf(k, mu):
        if k < 0:
            return 0.0
        term, tot = math.exp(-mu), math.exp(-mu)
        for i in range(1, k + 1):
            term *= mu / i
            tot += term
        return tot

    def solve(fun, target, lo, hi):
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            if fun(mid) > target:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)
    hi_mu = n + 20 + 10 * math.sqrt(n + 1)
    # both CDFs decrease in m: lower bound P(N >= n | m) = tail, upper bound P(N <= n | m) = tail
    lower = 0.0 if n == 0 else solve(lambda m: cdf(n - 1, m), 1 - tail, 0.0, hi_mu)
    upper = solve(lambda m: cdf(n, m), tail, 0.0, hi_mu)
    return [lower, upper]


def run_on_off(a, opts, ctx=None, extra=None):
    ctx = ctx or _context("on-off", opts)
    n_on, n_off, alpha = a.n_on, a.n_off, a.alpha
    rel = a.alpha_rel_unc or 0.0
    _count(n_on, "--n-on")
    _count(n_off, "--n-off")
    if not (alpha is not None and alpha > 0 and math.isfinite(alpha)):
        raise BackgroundError("--alpha must be a finite number > 0")
    if not (math.isfinite(rel) and rel >= 0):
        raise BackgroundError("--alpha-rel-unc must be a finite number >= 0")
    ctx2 = _context("on-off", opts) if extra is not None else ctx
    ctx2.check("asymptotic-counts", min(n_on, n_off), evidence={"min_count": min(n_on, n_off)})
    nll, start = on_off_profile(n_on, n_off, alpha, rel)
    s0 = n_on - alpha * n_off
    step = math.sqrt(n_on + alpha * alpha * n_off + (alpha * n_off * rel) ** 2) or 1.0
    prof = Profile(nll, start)
    res = profile_estimate(prof, s0, step, a.cl)
    q0 = _q_at(prof, 0.0, res["nll_min"])
    res["target"] = "s"
    out = {"label": LABEL, "operation": "on-off", "n_on": n_on, "n_off": n_off, "alpha": alpha, "alpha_rel_unc": rel,
           "model": "n_on ~ Poisson(s + alpha b), n_off ~ Poisson(b)" + (", alpha log-normal" if rel > 0 else ""),
           "signal": _public(res), "q0": q0,
           "significance": math.copysign(math.sqrt(q0), res["estimate"]) if q0 is not None else None,
           "significance_definition": "sqrt(q0) with the sign of s_hat, q0 = -2 ln lambda(s = 0) (Li & Ma eq. 17 when "
                                      "alpha is exact); read as a normal deviate it is asymptotic"}
    x = res["nuisances_at_estimate"]
    if x is not None:
        al = alpha * _exp(rel * x[0]) if rel > 0 else alpha
        out["signal"]["profiled"] = {"b": on_off_b_hat(n_on, n_off, res["estimate"], al), "alpha": al}
    ctx2.check("estimate-nonnegative", res["estimate"] >= 0, evidence={"estimate": res["estimate"]},
               message=("s is negative: reported as it is, never truncated to 0" if res["estimate"] < 0 else None))
    ctx2.check("fit-converged", res["converged"], evidence=_fit_evidence(res))
    if n_on == 0:  # lambda_on = 0 (b on its boundary root -s / alpha) at the estimate or an endpoint: boundary minimum
        on_face = []
        for key, t in (("estimate", res["estimate"]), ("lower", res["interval"][0]), ("upper", res["interval"][1])):
            if t is None or (key != "estimate" and res[key].get("limit")):
                continue
            v, xs, _ = prof.fit(t)
            if xs is None or not math.isfinite(v):
                continue
            al = alpha * _exp(rel * xs[0]) if rel > 0 else alpha
            if on_off_b_hat(n_on, n_off, t, al) == -t / al:
                on_face.append(key)
        res["boundary_minimum_at"] = on_face
    _boundary_item(ctx2, res)
    if extra is not None:  # routed from transfer: the origin's ledger first, then this one's
        out = ctx2.finish(out)
        extra["on_off"] = out
        extra["assumption_ledger"] = ctx.ledger() + out["assumption_ledger"]
        extra["warnings"] = list(dict.fromkeys(ctx.warnings + out.get("warnings", [])))
        extra["status"] = ctx.status(out["status"])
        if not extra["warnings"]:
            extra.pop("warnings")
        return extra
    return ctx2.finish(out)


def _pair(text: str, name: str, n: int = 2) -> list:
    try:
        vals = [float(v) for v in text.split(",")]
    except (AttributeError, ValueError):
        raise BackgroundError(f"{name} needs {n} comma-separated numbers") from None
    if len(vals) != n or not all(math.isfinite(v) for v in vals):
        raise BackgroundError(f"{name} needs {n} comma-separated finite numbers")
    return vals


def sidebands_linear(left, right, window, n_left, n_right):
    """Coefficients c_L, c_R of b_SR = c_L n_L + c_R n_R for a linear density a + b (x - x0) fitted exactly to the two
    sideband counts (two equations, two unknowns), and the flat-shape coefficient w_SR / (w_L + w_R)."""
    x0 = 0.5 * (window[0] + window[1])

    def mom(lo, hi):  # integral of 1 and of (x - x0) over [lo, hi]
        return hi - lo, 0.5 * ((hi - x0) ** 2 - (lo - x0) ** 2)
    wl, ml = mom(*left)
    wr, mr = mom(*right)
    ws, msr = mom(*window)
    det = wl * mr - wr * ml
    if abs(det) <= 1e-12 * (abs(wl * mr) + abs(wr * ml)):
        raise BackgroundError("the two sidebands do not determine a linear shape (same first moment)")
    # [a, b] = M^-1 [n_L, n_R], M = [[wl, ml], [wr, mr]]; b_SR = ws a + msr b
    cl_ = (ws * mr - msr * wr) / det
    cr_ = (-ws * ml + msr * wl) / det
    return cl_, cr_, ws / (wl + wr)


def run_transfer(a, opts):
    ctx = _context("transfer", opts)
    modes = [a.alpha is not None, a.sr_width is not None or a.cr_width is not None, a.sidebands is not None,
             a.mc_sr is not None or a.mc_cr is not None]
    if sum(modes) != 1:
        raise BackgroundError("give exactly one source of the transfer factor: --alpha, --sr-width/--cr-width, "
                              "--sidebands (with --signal-window, --n-left, --n-right) or --mc-sr/--mc-cr")
    comps = {}
    shape_given = a.shape_rel_unc is not None
    shape_rel = a.shape_rel_unc or 0.0
    if shape_given and not (math.isfinite(shape_rel) and shape_rel >= 0):
        raise BackgroundError("--shape-rel-unc must be a finite number >= 0")
    out = {"label": LABEL, "operation": "transfer"}
    if modes[2]:
        if a.signal_window is None or a.n_left is None or a.n_right is None:
            raise BackgroundError("--sidebands needs --signal-window, --n-left and --n-right")
        edges = _pair(a.sidebands, "--sidebands", 4)
        left, right, window = edges[:2], edges[2:], _pair(a.signal_window, "--signal-window")
        for lo, hi in (left, right, window):
            if not hi > lo:
                raise BackgroundError("every window needs LO < HI")
        _count(a.n_left, "--n-left")
        _count(a.n_right, "--n-right")
        c_l, c_r, a_flat = sidebands_linear(left, right, window, a.n_left, a.n_right)
        b_flat = a_flat * (a.n_left + a.n_right)
        b_lin = c_l * a.n_left + c_r * a.n_right
        var_flat = a_flat * a_flat * (a.n_left + a.n_right)
        var_lin = c_l * c_l * a.n_left + c_r * c_r * a.n_right
        if a.shape == "linear":
            b, var_stat = b_lin, var_lin
        else:
            b, var_stat = b_flat, var_flat
        shape_term = abs(b_lin - b_flat)
        comps["shape_linear_minus_flat"] = shape_term
        n_cr = a.n_left + a.n_right
        alpha = b / n_cr if n_cr > 0 else None
        out["sidebands"] = {"left": left, "right": right, "signal_window": window, "n_left": a.n_left,
                            "n_right": a.n_right, "shape": a.shape, "flat": {"estimate": b_flat, "sigma": math.sqrt(var_flat)},
                            "linear": {"estimate": b_lin, "sigma": math.sqrt(var_lin), "c_left": c_l, "c_right": c_r},
                            "shape_term": shape_term,
                            "shape_term_definition": "|linear - flat|: the background-shape term of the transfer factor"}
        rel_alpha = 0.0
        shape_given = True
    else:
        if a.n_cr is None:
            raise BackgroundError("--n-cr (the control-region count) is required")
        _count(a.n_cr, "--n-cr")
        n_cr = a.n_cr
        if modes[0]:
            alpha = a.alpha
            rel_alpha = a.alpha_rel_unc or 0.0
            how = "given"
        elif modes[1]:
            if a.sr_width is None or a.cr_width is None or not (a.sr_width > 0 and a.cr_width > 0) or \
                    not (math.isfinite(a.sr_width) and math.isfinite(a.cr_width)):
                raise BackgroundError("--sr-width and --cr-width must both be finite and > 0")
            alpha, rel_alpha, how = a.sr_width / a.cr_width, 0.0, "widths of a flat background (geometric)"
        else:
            if a.mc_sr is None or a.mc_cr is None:
                raise BackgroundError("--mc-sr and --mc-cr are both needed (W,S: weight sum, sum of squared weights)")
            (w1, s1), (w2, s2) = _pair(a.mc_sr, "--mc-sr"), _pair(a.mc_cr, "--mc-cr")
            if not (w1 > 0 and w2 > 0 and s1 >= 0 and s2 >= 0):
                raise BackgroundError("MC weight sums must be > 0 and sums of squared weights >= 0")
            alpha, how = w1 / w2, "MC ratio W_SR / W_CR"
            rel_alpha = math.sqrt(s1 / w1 ** 2 + s2 / w2 ** 2)
            comps["mc_statistics"] = rel_alpha
            rel_alpha = 0.0  # carried as a component below
        if not (alpha is not None and alpha > 0 and math.isfinite(alpha)):
            raise BackgroundError("the transfer factor alpha must be finite and > 0")
        if not (math.isfinite(rel_alpha) and rel_alpha >= 0):
            raise BackgroundError("--alpha-rel-unc must be a finite number >= 0")
        if rel_alpha > 0:
            comps["alpha_given"] = rel_alpha
        b = alpha * n_cr
        var_stat = alpha * alpha * n_cr
        out["alpha"] = {"value": alpha, "source": how, "tau": 1 / alpha}
    for item in a.syst or []:
        if "=" not in item:
            raise BackgroundError(f"--syst NAME=REL, got {item!r}")
        name, val = item.split("=", 1)
        try:
            r = float(val)
        except ValueError:
            raise BackgroundError(f"--syst {name}: not a number") from None
        if not (math.isfinite(r) and r >= 0) or not name or name in comps:
            raise BackgroundError(f"--syst {name!r}: a new name and a finite relative uncertainty >= 0")
        comps[name] = r
    if not modes[2] and shape_given:
        comps["shape_declared"] = shape_rel
    abs_terms = {}
    for name, r in comps.items():
        abs_terms[name] = r if name == "shape_linear_minus_flat" else abs(b) * r
    var_syst = sum(v * v for v in abs_terms.values())
    out["background_SR"] = {"estimate": b, "sigma_stat": math.sqrt(var_stat), "sigma_transfer": math.sqrt(var_syst),
                            "sigma": math.sqrt(var_stat + var_syst), "components_abs": abs_terms,
                            "stat_definition": "alpha^2 n_CR (Poisson control count); the sideband shape uses its own "
                                               "linear coefficients",
                            "stat_interval_exact": None}
    if n_cr is not None and not modes[2]:
        g = garwood(n_cr, a.cl)
        out["background_SR"]["stat_interval_exact"] = [alpha * g[0], alpha * g[1]] if g is not None else None
    ctx.check("shape-term", shape_given or modes[3], evidence={"shape_term_given": shape_given},
              message=None)
    ctx.check("estimate-nonnegative", b >= 0, evidence={"background": b},
              message=("the background estimate is negative (linear extrapolation): reported as it is, never "
                       "truncated to 0" if b < 0 else None))
    ctx.check("control-counts", n_cr, evidence={"n_control": n_cr},
              message=(None if n_cr is None or n_cr >= ctx.threshold("control-counts") else
                       "the Gaussian sigma_stat = alpha sqrt(n_CR) is not valid at this control count: use "
                       "stat_interval_exact (Garwood) for the background, and the ON/OFF likelihood (--n-sr routes "
                       "to it) for a signal"))
    if a.n_sr is None:
        return ctx.finish(out)
    _count(a.n_sr, "--n-sr")
    sig = a.n_sr - b
    out["signal_gaussian"] = {"estimate": sig, "sigma": math.sqrt(a.n_sr + var_stat + var_syst),
                              "definition": "n_SR - b_SR with sigma^2 = n_SR + Var(b_SR) (Gaussian approximation)"}
    item = ctx.check("gaussian-counts", min(a.n_sr, n_cr), evidence={"min_count": min(a.n_sr, n_cr)})
    if ctx.fired.get("gaussian-counts") == "route":
        if modes[2]:  # two sidebands: one common alpha = b_SR / (n_left + n_right)
            usable = b > 0 and n_cr > 0
            ctx.check("routable-transfer", usable, evidence={"background": b, "n_control": n_cr},
                      message=(None if usable else "the two-sideband estimate is not positive (or the sidebands are "
                               "empty): no ON/OFF transfer factor alpha > 0 exists, and n_SR - b_SR with Gaussian "
                               "errors is not valid at these counts; refused"))
            if not usable:  # no switch happened: the gaussian-counts item records that
                item.update(action="none", note="not switched: the ON/OFF route is refused (routable-transfer)")
                item.pop("method_switched_to", None)
                ctx.fired.pop("gaussian-counts", None)
                return ctx.finish(out)
            alpha_on = b / n_cr
            # the variance of the linear estimate beyond the common factor's alpha^2 n_CR goes into alpha's width
            excess = max(0.0, var_stat - alpha_on * alpha_on * n_cr)
            tot_rel = math.sqrt(sum((v / b) ** 2 for v in abs_terms.values()) + excess / (b * b))
            ctx.check("sideband-extrapolation", c_l * c_r >= 0, evidence={"c_left": c_l, "c_right": c_r},
                      message=(None if c_l * c_r >= 0 else
                               "the linear sideband coefficients have opposite signs (an extrapolation): the ON/OFF "
                               "route uses one common alpha with the excess linear variance in its log-normal width, "
                               "an approximation"))
        else:  # alpha known without the control count (also for n_CR = 0)
            alpha_on = alpha
            tot_rel = math.sqrt(sum(r * r for r in comps.values()))
        routed = argparse.Namespace(n_on=a.n_sr, n_off=n_cr, alpha=alpha_on, alpha_rel_unc=tot_rel, cl=a.cl)
        out["signal_gaussian"]["valid"] = False
        out["signal_gaussian"]["note"] = "not valid at these counts (gaussian-counts): the ON/OFF result on_off applies"
        out["routed_note"] = item.get("note")
        if modes[2]:
            out["routed_note"] += ("; with two sidebands alpha = b_SR / (n_left + n_right), which approximates the "
                                   "linear coefficients by one common factor")
            if c_l * c_r < 0:
                out["routed_note"] += (" (here the linear coefficients have opposite signs: the excess linear "
                                       "variance is folded into alpha's log-normal width; sideband-extrapolation)")
        return run_on_off(routed, opts, ctx=ctx, extra=out)
    ctx.check("signal-nonnegative", sig >= 0, evidence={"signal": sig},
              message=("n_SR - b_SR is negative: reported as it is, never truncated to 0" if sig < 0 else None))
    return ctx.finish(out)


# ------------------------------------------------------------------------------------------------- fake rates
def _eff_input(value: str | None, counts: str | None, name: str):
    """(estimate, sigma, counts) from 'R,S' or 'K/N'."""
    if (value is None) == (counts is None):
        raise BackgroundError(f"give exactly one of --{name}-eff and --{name}-counts")
    if value is not None:
        est, sig = _pair(value, f"--{name}-eff")
        if not (0 < est < 1 and sig > 0):
            raise BackgroundError(f"--{name}-eff needs 0 < value < 1 and an uncertainty > 0")
        return est, sig, None
    try:
        k, n = (int(v) for v in counts.split("/"))
    except ValueError:
        raise BackgroundError(f"--{name}-counts needs K/N (integers)") from None
    if not (0 <= k <= n and n > 0):
        raise BackgroundError(f"--{name}-counts needs 0 <= K <= N, N > 0")
    if k in (0, n):
        raise BackgroundError(f"--{name}-counts: K = 0 or K = N leaves the efficiency on the boundary of (0, 1)")
    est = k / n
    return est, math.sqrt(est * (1 - est) / n), (k, n)


def _eff_nll(est, sig, counts):
    if counts is None:
        return lambda p: 0.5 * ((p - est) / sig) ** 2 if 0 < p < 1 else math.inf
    k, n = counts
    return lambda p: binom(k, n, p)


def nu_real_hat(n_t, n_l, t, r, f):
    """Maximum over nu_r >= 0 of the matrix-method likelihood at fixed fake yield t (tight) and efficiencies r, f."""
    u = (1 - f) * t / f
    a_, c_ = r, 1 - r
    big_n = n_t + n_l
    qa = a_ * c_
    qb = a_ * u + c_ * t - qa * big_n
    qc = t * u - a_ * n_t * u - c_ * n_l * t
    disc = qb * qb - 4 * qa * qc
    if qa <= 0 or disc < 0:
        return 0.0
    root = (-qb + math.sqrt(disc)) / (2 * qa)
    return max(root, 0.0)


def matrix_profile(n_t, n_l, r_nll, f_nll):
    def nll(t, x):
        if t < 0:
            return math.inf
        r, f = _expit(x[0]), _expit(x[1])
        if not (0 < f < r < 1):
            return math.inf
        nu = nu_real_hat(n_t, n_l, t, r, f)
        return pois(n_t, r * nu + t) + pois(n_l, (1 - r) * nu + (1 - f) * t / f) + r_nll(r) + f_nll(f)
    return nll


def run_matrix(a, opts):
    ctx = _context("matrix-method", opts)
    _count(a.n_tight, "--n-tight")
    _count(a.n_loose_not_tight, "--n-loose-not-tight")
    r, sr, rc = _eff_input(a.real_eff, a.real_counts, "real")
    f, sf, fc = _eff_input(a.fake_eff, a.fake_counts, "fake")
    ctx.check("efficiencies-ordered", r > f, evidence={"real": r, "fake": f})
    nt, nl = a.n_tight, a.n_loose_not_tight
    d = r - f
    trad = f * ((r - 1) * nt + r * nl) / d
    var_stat = (f * (r - 1) / d) ** 2 * nt + (f * r / d) ** 2 * nl
    big = nt + nl
    dr = f * (nt - f * big) / d ** 2
    dfk = r * (r * big - nt) / d ** 2
    var_eff = (dr * sr) ** 2 + (dfk * sf) ** 2
    out = {"label": LABEL, "operation": "matrix-method", "n_tight": nt, "n_loose_not_tight": nl,
           "real_efficiency": {"value": r, "sigma": sr, "counts": rc}, "fake_efficiency": {"value": f, "sigma": sf,
                                                                                         "counts": fc},
           "traditional": {"estimate": trad, "sigma_stat": math.sqrt(var_stat), "sigma_eff": math.sqrt(var_eff),
                           "sigma": math.sqrt(var_stat + var_eff),
                           "event_weights": {"tight": f * (r - 1) / d, "loose_not_tight": f * r / d},
                           "definition": "f ((r - 1) N_T + r N_L) / (r - f); Poisson errors of N_T, N_L and the "
                                         "efficiency uncertainties to first order"}}
    ctx.check("efficiency-separation", d, evidence={"r_minus_f": d})
    ctx.check("estimate-nonnegative", trad >= 0, evidence={"traditional": trad},
              message=("the traditional matrix-method estimate is negative: reported as it is, never truncated; the "
                       "likelihood form (fakes >= 0) is the primary result" if trad < 0 else None))
    ctx.check("asymptotic-counts", min(nt, nl), evidence={"min_count": min(nt, nl)})
    nll = matrix_profile(nt, nl, _eff_nll(r, sr, rc), _eff_nll(f, sf, fc))
    lr, lf = _logit(r), _logit(f)
    def start(t):  # f no larger than the loose-not-tight count allows for t fakes: (1 - f) t / f >= N_L
        f0 = min(f, t / (t + max(nl, 0.5))) if t > 0 else f
        return [lr, _logit(max(f0, 1e-12))]
    def more(t):  # multi-start in r and f: the nuisance surface has several basins at small t
        mid = 0.5 * (r + f)
        out = [[lr, lf]]
        for rr in (r, min(0.999, mid + 0.01)):
            for ff in (f, max(1e-9, mid - 0.01), f0_of(t)):
                out.append([_logit(rr), _logit(ff)])
        return out

    def f0_of(t):
        return max(min(f, t / (t + max(nl, 0.5))) if t > 0 else f, 1e-9)
    prof = Profile(nll, start, lo=0.0, extra_starts=more)
    step = max(math.sqrt(var_stat + var_eff), 1.0)
    res = profile_estimate(prof, max(trad, 0.0), step, a.cl)
    res["target"] = "fakes in the tight sample (f nu_f)"
    out["likelihood"] = _public(res)
    out["likelihood"]["model"] = ("N_T ~ Poisson(r nu_r + f nu_f), N_L ~ Poisson((1 - r) nu_r + (1 - f) nu_f), "
                                  "nu_r, nu_f >= 0 (nu_r profiled exactly), r and f constrained")
    x = res["nuisances_at_estimate"]
    if x:
        rr_, ff_ = _expit(x[0]), _expit(x[1])
        out["likelihood"]["profiled"] = {"real_efficiency": rr_, "fake_efficiency": ff_,
                                         "nu_real": nu_real_hat(nt, nl, res["estimate"], rr_, ff_),
                                         "nu_fake": res["estimate"] / ff_}
    out["estimate"] = res["estimate"]
    out["default_reason"] = ("the likelihood form is the primary estimate: it is non-negative by construction and stays "
                             "defined as r - f -> 0, where the inversion's variance grows as 1 / (r - f)^2")
    ctx.check("fit-converged", res["converged"], evidence=_fit_evidence(res))
    return ctx.finish(out)


def fake_factor_profile(n_anti, ff, ff_rel, ff_counts, prompt, prompt_rel):
    """Nuisances: [theta_F] (value) or [ln F, ln a] (counts), then [eta] when the prompt yield is uncertain."""
    def nll(t, x):
        if t < 0:
            return math.inf
        k = 0
        if ff_counts is None:
            fac = ff * _exp(ff_rel * x[0])
            cons = 0.5 * x[0] * x[0]
            k = 1
        else:
            fac, aa = _exp(x[0]), _exp(x[1])
            cons = pois(ff_counts[0], fac * aa) + pois(ff_counts[1], aa)
            k = 2
        if not fac > 0:
            return math.inf
        p = prompt
        if prompt > 0 and prompt_rel > 0:
            p = prompt * _exp(prompt_rel * x[k])
            cons += 0.5 * x[k] * x[k]
        return pois(n_anti, t / fac + p) + cons

    def start(t):
        x = [0.0] if ff_counts is None else [math.log(ff), math.log(max(ff_counts[1], 0.5))]
        if prompt > 0 and prompt_rel > 0:
            x.append(0.0)
        return x
    return nll, start


def run_fake_factor(a, opts):
    ctx = _context("fake-factor", opts)
    _count(a.n_anti, "--n-anti")
    if (a.fake_factor is None) == (a.fake_counts is None):
        raise BackgroundError("give exactly one of --fake-factor (with --fake-factor-rel-unc) and --fake-counts T,A")
    counts = None
    if a.fake_factor is not None:
        ff, rel = a.fake_factor, a.fake_factor_rel_unc
        if not (math.isfinite(ff) and ff > 0):
            raise BackgroundError("--fake-factor must be finite and > 0")
        if rel is None or not math.isfinite(rel) or rel < 0:
            raise BackgroundError("--fake-factor-rel-unc must be a finite number >= 0")
    else:
        try:
            tt, aa = (int(v) for v in a.fake_counts.split(","))
        except ValueError:
            raise BackgroundError("--fake-counts needs T,A (integers: tight and anti-tight counts of the "
                                  "measurement region)") from None
        if not (tt > 0 and aa > 0):
            raise BackgroundError("--fake-counts needs T > 0 and A > 0")
        counts, ff = (tt, aa), tt / aa
        rel = math.sqrt(1 / tt + 1 / aa)
    ctx.check("fake-factor-uncertainty", rel > 0, evidence={"fake_factor": ff, "rel_unc": rel})
    prompt = a.prompt or 0.0
    prel = a.prompt_rel_unc or 0.0
    if not (math.isfinite(prompt) and prompt >= 0 and math.isfinite(prel) and prel >= 0):
        raise BackgroundError("--prompt and --prompt-rel-unc must be finite numbers >= 0")
    n = a.n_anti
    trad = ff * (n - prompt)
    var_stat = ff * ff * n
    var_prompt = (ff * prompt * prel) ** 2
    var_ff = ((n - prompt) * ff * rel) ** 2
    out = {"label": LABEL, "operation": "fake-factor", "n_anti": n, "fake_factor": {"value": ff, "rel_unc": rel,
                                                                                   "counts": counts},
           "prompt": {"value": prompt, "rel_unc": prel},
           "traditional": {"estimate": trad, "sigma_stat": math.sqrt(var_stat), "sigma_prompt": math.sqrt(var_prompt),
                           "sigma_fake_factor": math.sqrt(var_ff), "sigma": math.sqrt(var_stat + var_prompt + var_ff),
                           "definition": "F (N - p); Poisson error of N, the prompt and fake-factor uncertainties to "
                                         "first order"}}
    ctx.check("estimate-nonnegative", trad >= 0, evidence={"traditional": trad},
              message=("the prompt subtraction exceeds the anti-tight count: the traditional estimate is negative, "
                       "reported as it is; the likelihood form (fakes >= 0) is the primary result" if trad < 0 else None))
    ctx.check("asymptotic-counts", n, evidence={"min_count": n})
    nll, start = fake_factor_profile(n, ff, rel, counts, prompt, prel)
    prof = Profile(nll, start, lo=0.0)
    res = profile_estimate(prof, max(trad, 0.0), max(math.sqrt(var_stat + var_prompt + var_ff), 0.1), a.cl)
    res["target"] = "fakes in the tight region (F nu)"
    out["likelihood"] = _public(res)
    out["likelihood"]["model"] = "N ~ Poisson(t / F + p), t >= 0, F and p constrained"
    out["estimate"] = res["estimate"]
    out["default_reason"] = "the likelihood form is the primary estimate: non-negative by construction"
    ctx.check("fit-converged", res["converged"], evidence=_fit_evidence(res))
    return ctx.finish(out)


# ------------------------------------------------------------------------------------------------- input helpers
def _count(v, name):
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise BackgroundError(f"{name} must be an integer >= 0")
    if v > CAP_COUNT:
        raise BackgroundError(f"{name} above {CAP_COUNT} is outside the validated range of this tool")


def _counts4(text: str) -> dict:
    parts = text.split(",") if isinstance(text, str) else []
    if len(parts) != 4:
        raise BackgroundError("--counts needs four comma-separated values nA,nB,nC,nD (nA is 'blind' when region A is blinded)")
    out = {}
    for x, p in zip(REGIONS, parts):
        p = p.strip()
        if x == "A" and p == "blind":
            out[x] = None
            continue
        try:
            v = int(p)
        except ValueError:
            raise BackgroundError(f"--counts: region {x} needs an integer count, got {p!r}") from None
        _count(v, f"--counts region {x}")
        out[x] = v
    return out


def _floats4(text: str, name: str) -> dict:
    return dict(zip(REGIONS, _pair(text, name, 4)))


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True, parser_class=_Parser)
    p = sub.add_parser("abcd")
    p.add_argument("--counts", required=True)
    p.add_argument("--signal", required=True)
    p.add_argument("--kappa", type=float, required=True)
    p.add_argument("--kappa-rel-unc", type=float, required=True)
    p.add_argument("--kappa-source", choices=SOURCES, required=True)
    p.add_argument("--blind-mu", type=float, default=0.0)
    p = sub.add_parser("kappa")
    p.add_argument("--yields", default=None)
    p.add_argument("--cutflow", default=None)
    p.add_argument("--pair", default=None)
    p.add_argument("--sample", default=None)
    p.add_argument("--base", default=None)
    p.add_argument("--source", choices=SOURCES, required=True)
    p.add_argument("--level", type=float, default=0.05)
    p = sub.add_parser("transfer")
    p.add_argument("--n-cr", type=int, default=None)
    p.add_argument("--n-sr", type=int, default=None)
    p.add_argument("--alpha", type=float, default=None)
    p.add_argument("--alpha-rel-unc", type=float, default=None)
    p.add_argument("--sr-width", type=float, default=None)
    p.add_argument("--cr-width", type=float, default=None)
    p.add_argument("--sidebands", default=None)
    p.add_argument("--signal-window", default=None)
    p.add_argument("--n-left", type=int, default=None)
    p.add_argument("--n-right", type=int, default=None)
    p.add_argument("--shape", choices=("flat", "linear"), default="linear")
    p.add_argument("--mc-sr", default=None)
    p.add_argument("--mc-cr", default=None)
    p.add_argument("--shape-rel-unc", type=float, default=None)
    p.add_argument("--syst", action="append", default=None)
    p = sub.add_parser("on-off")
    p.add_argument("--n-on", type=int, required=True)
    p.add_argument("--n-off", type=int, required=True)
    p.add_argument("--alpha", type=float, required=True)
    p.add_argument("--alpha-rel-unc", type=float, default=0.0)
    p = sub.add_parser("matrix-method")
    p.add_argument("--n-tight", type=int, required=True)
    p.add_argument("--n-loose-not-tight", type=int, required=True)
    p.add_argument("--real-eff", default=None)
    p.add_argument("--real-counts", default=None)
    p.add_argument("--fake-eff", default=None)
    p.add_argument("--fake-counts", default=None)
    p = sub.add_parser("fake-factor")
    p.add_argument("--n-anti", type=int, required=True)
    p.add_argument("--fake-factor", type=float, default=None)
    p.add_argument("--fake-factor-rel-unc", type=float, default=None)
    p.add_argument("--fake-counts", default=None)
    p.add_argument("--prompt", type=float, default=None)
    p.add_argument("--prompt-rel-unc", type=float, default=None)
    for name, sp in sub.choices.items():
        sp.add_argument("--cl", type=float, default=DEFAULT_CL)
        _applicability().add_argument(sp)
    return ap


RUNNERS = {"abcd": run_abcd, "kappa": run_kappa, "transfer": run_transfer, "on-off": run_on_off,
           "matrix-method": run_matrix, "fake-factor": run_fake_factor}
EXIT = {"ok": 0, "refused": 1, "failed": 1, "incomplete": 3}


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    for name in ("cl", "level"):
        v = getattr(a, name, None)
        if v is not None and not (0 < v < 1):  # also refuses NaN
            print(json.dumps({"status": "rejected", "error": f"--{name} must lie in (0, 1), got {v}"}))
            return 2
    try:
        opts = _applicability().read_options(a.applicability, BackgroundError)
        out = RUNNERS[a.command](a, opts)
    except Incomplete as exc:
        print(json.dumps({"status": "incomplete", "incomplete_reasons": [exc.reason], "error": str(exc)}))
        return 3
    except (BackgroundError, ValueError, KeyError, ZeroDivisionError, OverflowError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    except RuntimeError as exc:  # DeclarationMissing is a RuntimeError
        print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                          "error": str(exc)}))
        return 3
    out.setdefault("status", "ok")
    print(json.dumps(out, indent=1))
    return EXIT.get(out["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
