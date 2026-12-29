#!/usr/bin/env python3
"""Multi-template extended Poisson fit with the full per-template Barlow-Beeston treatment.

Purpose: give the "put template statistics in the likelihood" rule an executable form for a
small fit with several templates and free yields. This is not a fitting framework: unweighted
Monte Carlo counts, one yield per template, no shape or normalization nuisances other than the
finite template statistics, at most 6 templates and 60 bins. Output is labeled [General
method]; nothing here is the performance of any experiment. Seed, toy count and configuration are echoed.

Model: data counts n_i are Poisson with mean nu_i = sum_j A_j a_ij, where the yield per
generated event is A_j = Y_j / M_j (M_j = generated MC events of template j) and a_ij is the
true expected MC count of template j in bin i, measured as the Poisson count m_ij. The
nuisances a_ij are profiled bin by bin through the single Lagrange multiplier of Barlow and
Beeston: a_ij = m_ij / (1 + A_j t_i) with t_i the root of (1 - t) sum_j A_j m_ij / (1 + A_j t)
= n_i. Yields are found with a Nelder-Mead search and their covariance from a numerical
Hessian of the profiled log-likelihood.

Subcommands:
  bb-fit    fit data with the naive (templates treated as exact) and the full Barlow-Beeston
            likelihood; report yields, errors and the error inflation.
  bb-toys   seeded toys: MC templates redrawn from the supplied ones, data drawn at given true
            yields; bias, spread, pull width and interval coverage per yield for each fit.
  wbb-fit   the same fit for weighted Monte Carlo (per-bin sums of weights and of squared
            weights; effective-count Barlow-Beeston) and with shape and normalization nuisances
            (Gaussian, vertical interpolation for shapes) fitted jointly with the yields.
  wbb-toys  seeded toys for the weighted, nuisance-carrying fit (naive versus full).
  eff-fit   weighted MC with the Argueelles-Schneider-Yuan effective likelihood as the MC-statistics term (hep-statistics
            MOD-1; JHEP 06 (2019) 030): each bin's Poisson mean is integrated over a gamma distribution matched to the
            scaled MC sum w and sum w^2, no per-bin nuisance; with --mc-bootstrap R --seed S also the MC-statistical
            error of the naive yields from Poisson-bootstrap replicas of event-level templates (the weight scheme of
            core/stats/poisson_bootstrap.py, UNC-2).
  eff-toys  seeded toys for it (naive versus effective likelihood); --mc-fluctuation scaled-poisson (default) or
            bootstrap (event-level templates).

Input JSON: {"data": [counts per bin], "templates": {"sig": [MC counts per bin], "bkg": [...]},
"mc_events": {"sig": M, "bkg": M} (optional; default the sum of the template counts),
"true_yields": {"sig": Y, "bkg": Y} (bb-toys; default the Barlow-Beeston fit of the data)}.
wbb-fit input: the same, with a template given either as counts or as {"sumw": [...], "sumw2": [...]}
(sum of weights and sum of squared weights per bin; "mc_events" is then the total weight generated; positive weights
only: a template declared "weights": "signed", with a negative bin sum or with sumw2 > sumw^2 in a bin, which only
signed weights produce, is refused, since the effective counts sumw^2/sumw2 are then not Poisson counts; mild signed
cancellation cannot be detected from the sums, so declare it),
and an optional "nuisances": [{"name": "jes", "kind": "shape", "template": "sig", "up": [sumw per bin
at +1 sigma], "down": [...]}, {"name": "lumi", "kind": "norm", "template": "bkg", "sigma": 0.1}].

eff-fit and eff-toys input: as wbb-fit, a template also as {"events": {"bin": [...], "w": [...]}} (event level; signed
weights allowed) or {"sumw", "sumw2", "weights": "signed", "sumw_neg"?: [absolute sum of the negative weights per bin]},
and "mc_rules": {"net_weight": "reject" (default) | "merge", "mixed_sign": "reject" (default) | "moment-match",
"empty_bin": "mean-weight" (default) | "merge"}. The effective likelihood needs sum w > 0 and positive weights in each
bin: a template bin with net sum w <= 0 is rejected or merged with its right neighbour (the left one for the last bin),
never truncated to 0; a bin with mixed-sign weights and positive net is rejected or, declared, moment-matched (mu =
sum w, sigma^2 = sum w^2); a bin with no MC in any template (sum w = sum w^2 = 0, where alpha and beta are undefined
and mu = 0 with sigma^2 = wbar^2 would give L = 0) uses alpha = 1, beta = 1 / wbar (zero events of the effective mean
weight wbar = sum a^2 w^2 / sum a w of the scaled MC) or is merged. Applicability (contracts/tool_contracts/
template_fit.json, --applicability FILE): net-weight-positive and positive-weights-per-bin (reject), mixed-sign-moment-
match, empty-mc-bins and effective-mc-entries (10 [Proposal]) (warn), fit-converged (fail), toy-failure-rate and
boundary-fits (warn; eff-toys: boundary fits are left out of the pulls and coverage);
every outcome and rule is written to assumption_ledger.

Usage (from the skill directory):
  python3 core/stats/template_fit.py bb-fit --input fit.json
  python3 core/stats/template_fit.py bb-toys --input fit.json --toys 200 --seed 1
  python3 core/stats/template_fit.py wbb-fit --input weighted.json
  python3 core/stats/template_fit.py wbb-toys --input weighted.json --toys 100 --seed 1
  python3 core/stats/template_fit.py eff-fit --input weighted.json [--mc-bootstrap 500 --seed 1]
  python3 core/stats/template_fit.py eff-toys --input weighted.json --toys 100 --seed 1
Fit outcome: every fit reports "diagnostics" (minimizer convergence and termination reason, whether the objective
is finite at the optimum, covariance quality ("unstable": errors that change with the step of the numerical
derivatives and are not to be used), yields at the boundary) and an "outcome": converged,
converged-at-boundary, covariance-warning, not-converged or infeasible (naive fit only: a bin with data and no MC in
any template, which no yields can describe). A template with no MC count in a bin keeps its true content there as a
Barlow-Beeston nuisance (Barlow and Beeston 1993, sec. 3.3), so the Barlow-Beeston fit describes such bins. The result
"status" follows the Barlow-Beeston fit: "failed" when it is not converged or infeasible; a failed naive comparison is
reported in "naive_fit_failed";
"artifact_fit_status" (converged, converged-with-warnings, failed) and "artifact_status_labels" are what a
statistical-result artifact built from it must carry, so a failed fit stops inference downstream.
Numerical guards (hep-statistics R7b, plan section 7.4): bb-toys and wbb-toys add "warnings" when the toys that
failed or were skipped (empty data or template) exceed the binomial standard error of a 1-sigma coverage on the toys
used, sqrt(0.6827 x 0.3173 / toys_used): the pulls and coverages are then of the toys that succeeded, and the
failures could move them by more than their statistical error. wbb-fit adds "warnings" and
"small_effective_samples" when a weighted template's Kish effective entries (sum w)^2 / sum w^2 are below
MIN_EFFECTIVE_ENTRIES = 10 [Proposal] (the effective-count treatment and the Hessian errors are unreliable there);
the fit status becomes converged-with-warnings. Neither changes a number.
Exit codes: 0 ok; 1 fit failed (infeasible model or no convergence); 2 rejected input; 3 (eff-fit, eff-toys) a
missing applicability declaration. Standard library only.
Importable: bb_fit, bb_toys, fit_yields, wbb_fit, wbb_toys, eff_fit, eff_toys, eff_bin_log_likelihood.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[2])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import sys as _sys
from pathlib import Path as _Path

if __package__ in (None, ""):  # run as a script: put the plugin root on sys.path
    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any

from core import trace
from core.stats import _caps, applicability
from core.stats._linalg import jacobi_eigh, solve
from core.stats.fit_diagnostics import FitError, bounded_minimum
from core.protected.guard import guard, protected_main
from core.stats.statistical_toys import ToyError, _num, _seed, _std, _toys, poisson_draw


def _solve(a, b):
    return solve(a, b, error=ToyError, what="Hessian in the template fit")

LABEL = "[General method]"
MIN_EFFECTIVE_ENTRIES = 10.0   # [Proposal] Kish effective entries of a weighted template below which wbb-fit warns (R7b)
COVERAGE_REF = 0.6827          # the 1-sigma coverage whose binomial error bounds the toy failure fraction (R7b; the
                               # rule "lost fraction above that binomial error" is a [Proposal] threshold)
NEG = -1e300
PENALTY_VARIANCE = 1e-200      # a variance below this comes from the penalty NEG, not from the likelihood
YIELD_FLOOR = 1e-9             # the smallest yield of a fit (the likelihood is taken at yields > 0)
MAX_TEMPLATES, MAX_BINS = 6, 60


# --------------------------------------------------------------------------- minimizer
def _nelder_mead(f, x0, steps, max_iter: int = 600, tol: float = 1e-10, info: dict | None = None):
    """Minimize f; returns (x, f(x)). When `info` is a dict it receives converged, termination and iterations."""
    n = len(x0)
    converged, it = False, 0
    pts = [list(x0)] + [[x0[j] + (steps[j] if j == i else 0.0) for j in range(n)] for i in range(n)]
    vals = [f(p) for p in pts]
    for it in range(max_iter):  # noqa: B007 - read after the loop, for info
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol * (1.0 + abs(vals[0])):
            converged = True
            break
        cen = [sum(p[j] for p in pts[:-1]) / n for j in range(n)]
        refl = [cen[j] + (cen[j] - pts[-1][j]) for j in range(n)]
        fr = f(refl)
        if fr < vals[0]:
            exp = [cen[j] + 2.0 * (cen[j] - pts[-1][j]) for j in range(n)]
            fe = f(exp)
            pts[-1], vals[-1] = (exp, fe) if fe < fr else (refl, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = refl, fr
        else:
            con = [cen[j] + 0.5 * (pts[-1][j] - cen[j]) for j in range(n)]
            fc = f(con)
            if fc < vals[-1]:
                pts[-1], vals[-1] = con, fc
            else:
                pts = [pts[0]] + [[pts[0][j] + 0.5 * (p[j] - pts[0][j]) for j in range(n)] for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    best = min(range(n + 1), key=lambda i: vals[i])
    if info is not None:
        info.update(converged=converged, termination="tolerance" if converged else "max-iterations", iterations=it + 1)
    return pts[best], vals[best]


# ------------------------------------------------------------------------- likelihoods
# Every likelihood below takes `offset`. False: only constants of the Poisson terms are dropped, which leaves terms of
# the size n ln n (data) and w ln w (MC). True: the value is ln L minus the ln L of a model that equals the data and the
# MC in every bin, so its terms are of the size of the deviance. The two differ by a constant. The Hessian uses True: its
# steps change ln L by about 5e-7, which is lost in the rounding of the large terms from about 1e6 data or MC events on.
def _poisson_term(n: float, nu: float, offset: bool) -> float:
    """n ln nu - nu for nu > 0 (n = 0: -nu); with `offset`, minus its value at nu = n."""
    if n <= 0:
        return -nu
    if not offset:
        return n * math.log(nu) - nu
    if 0.5 < nu / n < 2.0:
        r = (nu - n) / n
        return n * (math.log1p(r) - r)
    return n * math.log(nu / n) - (nu - n)


def _content_term(w: float, u: float, offset: bool) -> float:
    """w ln v - v of the MC sum w for the true content v = w / (1 + u); with `offset`, minus its value at v = w."""
    if offset:
        return w * (u / (1.0 + u) - math.log1p(u))
    v = w / (1.0 + u)
    return w * math.log(v) - v if v > 0 else 0.0


def _ll_naive(data, m, mc, y, offset: bool = False) -> float:
    total = 0.0
    for i, n in enumerate(data):
        nu = sum(y[j] * m[j][i] / mc[j] for j in range(len(y)))
        if nu <= 0.0:
            if n > 0:
                return NEG
            continue
        total += _poisson_term(n, nu, offset)
    return total


def _ll_bb(data, m, mc, y, offset: bool = False) -> float:
    """Profiled Barlow-Beeston log-likelihood (unit weights: the weighted per-bin form with c = 1).
    A template with no MC count in a bin keeps its nuisance there (Barlow and Beeston 1993, sec. 3.3)."""
    k = len(y)
    total = 0.0
    for i, n in enumerate(data):
        p = [y[j] / mc[j] for j in range(k)]
        act = [j for j in range(k) if m[j][i] > 0 and p[j] > 0]
        empty = [(p[j], 1.0) for j in range(k) if m[j][i] <= 0 and p[j] > 0]
        val = _bb_bin_w(n, [p[j] for j in act], [m[j][i] for j in act], [1.0] * len(act), 0.0, empty, offset)
        if val <= NEG / 2:
            return NEG
        total += val
    return total


HESSIAN_MIN_CHANGE = 1e-5      # the change of ln L a Hessian step should make: far above its rounding, still a parabola


def _hessian_cov(ll, y, scale: float = 1.0, detail: dict | None = None):
    """The inverse of minus the matrix of second differences of ll at y, or None when it is singular. The steps are 1e-3 of
    the parameter or of its Poisson error; a step that changes ll by less than HESSIAN_MIN_CHANGE (a small yield under a
    large background or a similar template, whose error is far above sqrt(yield)) is enlarged, to at most a quarter of the
    parameter. ll should not carry large constants (`offset` of the likelihoods above). scale multiplies the final steps.
    detail receives the matrix and, from the same values of ll, the slopes, the steps, the slopes above y alone, and
    whether every step reached a change of ll that can be measured."""
    k = len(y)
    h = [max(1e-3 * abs(v), 1e-3 * math.sqrt(abs(v) + 1.0), 1e-6) for v in y]
    hess = [[0.0] * k for _ in range(k)]
    f0 = ll(y)

    def shifted(da, db):
        z = list(y)
        for idx, d in da:
            z[idx] += d
        return ll(z)
    seen = [0.0] * k
    for a in range(k):
        for _ in range(4):
            change = seen[a] = abs(shifted([(a, h[a])], 0) - 2 * f0 + shifted([(a, -h[a])], 0))
            room = 0.25 * abs(y[a]) / h[a]
            if change >= 0.25 * HESSIAN_MIN_CHANGE or room <= 1.0:
                break
            h[a] *= min(max(math.sqrt(HESSIAN_MIN_CHANGE / max(change, 1e-9)), 2.0), room)
    h = [scale * v for v in h]
    slope, above = [0.0] * k, [0.0] * k
    for a in range(k):
        up, down = shifted([(a, h[a])], 0), shifted([(a, -h[a])], 0)
        hess[a][a] = (up - 2 * f0 + down) / h[a] ** 2
        slope[a], above[a] = (up - down) / (2 * h[a]), (up - f0) / h[a]
        for b in range(a + 1, k):
            v = (shifted([(a, h[a]), (b, h[b])], 0) - shifted([(a, h[a]), (b, -h[b])], 0)
                 - shifted([(a, -h[a]), (b, h[b])], 0) + shifted([(a, -h[a]), (b, -h[b])], 0)) / (4 * h[a] * h[b])
            hess[a][b] = hess[b][a] = v
    if detail is not None:
        detail.update(matrix=hess, slope=slope, above=above, step=h,
                      resolved=[change >= 0.25 * HESSIAN_MIN_CHANGE for change in seen])
    try:
        inv = _solve([[-hess[i][j] for j in range(k)] for i in range(k)], [[1.0 if i == j else 0.0 for j in range(k)] for i in range(k)])
    except ToyError:
        return None
    return inv


FLOOR_YIELD = 1e-6        # a yield up to this is reported as at its boundary
COVARIANCE_TOL = 0.02     # change of an error between two Hessian steps above which the errors are not trusted


def _covariance_unstable(ll, y, cov, k: int, resolved=None) -> bool:
    """Whether an error of the first k values of y changes by more than COVARIANCE_TOL when the Hessian is taken again with
    0.7 times the steps. Similar templates magnify the rounding of ll, which is large when the data are far from the model,
    and the curvature within a step. Only tried when two estimates are correlated by more than 0.99. A yield above 0 whose
    quarter changes ll by less than 1e-7 leaves no step that resolves its error (resolved: the yields whose smaller step
    already changed ll by more). A yield on its floor has no error, and neither its row nor its error is compared."""
    if _covariance_quality(cov) != "ok":
        return False
    above = [j for j in range(len(y)) if j >= k or y[j] > FLOOR_YIELD]
    for j in above:
        if j < k and not (resolved and resolved[j]):
            around = [ll([v + d * y[j] if i == j else v for i, v in enumerate(y)]) for d in (0.25, -0.25)]
            if abs(around[0] - 2.0 * ll(y) + around[1]) < 1e-7:
                return True
    if max((abs(cov[i][j]) / math.sqrt(cov[i][i]) / math.sqrt(cov[j][j]) for i in above for j in above if j < i),
           default=0.0) < 0.99:
        return False
    again = _hessian_cov(ll, y, 0.7)
    return again is None or any(not again[j][j] > 0 or abs(math.sqrt(again[j][j] / cov[j][j]) - 1.0) > COVARIANCE_TOL
                                for j in above if j < k)


def _unsupported_bins(data, m) -> list[int]:
    """Bins with data but no template support: no choice of yields can give them a positive mean."""
    return [i for i, n in enumerate(data) if n > 0 and all(row[i] <= 0 for row in m)]


def _covariance_quality(cov) -> str:
    if cov is None:
        return "singular"
    k = len(cov)
    if any(not math.isfinite(cov[i][j]) for i in range(k) for j in range(k)) or any(cov[i][i] <= 0 for i in range(k)):
        return "not-positive-definite"
    for i in range(k):
        for j in range(i + 1, k):
            # two roots: the product of two tiny variances (a yield on its floor) underflows to 0
            if abs(cov[i][j]) / math.sqrt(cov[i][i]) / math.sqrt(cov[j][j]) > 1.0 - 1e-6:
                return "ill-conditioned"
    return "ok"


def _diagnostics(infos, ll_max, cov, y, unsupported, unstable: bool = False) -> dict:
    converged = all(i.get("converged", False) for i in infos)
    valid = math.isfinite(ll_max) and ll_max > NEG / 2 and not unsupported
    covq = "unstable" if unstable else _covariance_quality(cov)
    boundary = [j for j, v in enumerate(y) if v <= FLOOR_YIELD]
    if not valid:
        outcome = "infeasible"
    elif not converged:
        outcome = "not-converged"
    elif covq != "ok":
        outcome = "covariance-warning"
    elif boundary:
        outcome = "converged-at-boundary"
    else:
        outcome = "converged"
    out = {"outcome": outcome, "converged": converged, "termination": [i.get("termination") for i in infos],
           "objective_valid": valid, "covariance": covq, "boundary_yields": boundary, "unsupported_bins": unsupported}
    stalled = next((i["stalled_yields"] for i in infos if "stalled_yields" in i), None)
    if stalled:   # read and removed by _fit_from_naive
        out["stalled_yields"] = stalled
    return out


FAILED_OUTCOMES = {"infeasible", "not-converged"}


POLISH_MIN_GAIN = 1e-4      # a rise of ln L (0.014 standard deviations) below which the end point of the search is kept


def _polish(ll, x, observed, probs, detail=None):
    """The maximum of ll near x (the yields, then any nuisance values) by fit_diagnostics.bounded_minimum when ll is
    higher there than at x by more than POLISH_MIN_GAIN, else x itself. A search whose steps and tolerance suit the large
    yields can stop far from the best value of a yield of a few events. The unit of a yield is 50 times its error with the
    others held; probs: the bin contents of each template for a unit yield. With the slopes and the Hessian at x (detail of
    _hessian_cov) and no yield rising from its floor, Newton steps come first: they cost a fifth of that search."""
    k = len(probs)
    if detail:
        y = _newton_rise(ll, x, k, detail)
        if y is not None:
            return y if ll(y) > ll(x) + POLISH_MIN_GAIN else x
    nu = [sum(v * p[i] for v, p in zip(x, probs)) for i in range(len(observed))]
    info = [sum(n * (p[i] / v) ** 2 for i, (n, v) in enumerate(zip(observed, nu)) if n > 0 and v > 0) for p in probs]
    unit = [50.0 / math.sqrt(v) if v > 0 else max(1.0, y) for v, y in zip(info, x)] + [1.0] * (len(x) - k)

    def point(u):
        z = [t * w for t, w in zip(u, unit)]
        return [max(v, YIELD_FLOOR) for v in z[:k]] + z[k:]

    def neg(u):
        v = ll(point(u))
        return -v if v > NEG / 2 else math.inf
    try:
        best = point(bounded_minimum(neg, [v / w for v, w in zip(x, unit)],
                                     [(YIELD_FLOOR / w, None) for w in unit[:k]] + [(None, None)] * (len(x) - k)))
    except FitError:
        return x
    return best if ll(best) > ll(x) + POLISH_MIN_GAIN else x


def _newton_rise(ll, x, k: int, detail):
    """x after Newton steps of ll, each of which gives at least half of the rise that it promises, until less than
    0.1 POLISH_MIN_GAIN is left; None when a yield leaves or reaches its floor, or a step fails."""
    for _ in range(3):
        slope, matrix = detail["slope"], detail["matrix"]
        floored = [a for a in range(k) if x[a] <= detail["step"][a]]
        free = [a for a in range(len(x)) if a not in floored]
        if not free or any(detail["above"][a] > 0 for a in floored):
            return None
        unit = [math.sqrt(-matrix[a][a]) if matrix[a][a] < 0 else 0.0 for a in free]
        if not all(unit) or not all(map(math.isfinite, unit)):
            return None
        try:
            move = solve([[-matrix[a][b] / (p * q) for b, q in zip(free, unit)] for a, p in zip(free, unit)],
                         [[slope[a] / p] for a, p in zip(free, unit)], error=FitError, what="Hessian")
        except FitError:
            return None
        y = list(x)
        for a, p, (v,) in zip(free, unit, move):
            y[a] += v / p
        promised = 0.5 * sum(slope[a] * (y[a] - x[a]) for a in free)
        if any(y[a] <= 0.5 * x[a] for a in free if a < k) or not promised > 0 or not ll(y) - ll(x) >= 0.5 * promised:
            return None
        x, detail = y, {}
        if promised <= 0.1 * POLISH_MIN_GAIN:
            return x
        _hessian_cov(ll, x, detail=detail)
        if _expected_gain(detail["slope"], detail["above"], detail["matrix"],
                          [a for a in range(k) if x[a] <= detail["step"][a]], [[1.0] * k] * k) <= 0.1 * POLISH_MIN_GAIN:
            return x
    return None


def _information(x, observed, probs) -> list:
    """The matrix of sum_i n_i p_ai p_bi / nu_i^2 of the yields x[:k] when the templates are exact."""
    k = len(probs)
    nu = [sum(v * p[i] for v, p in zip(x, probs)) for i in range(len(observed))]
    part = [n / v / v if n > 0 and v > 0 else 0.0 for n, v in zip(observed, nu)]
    return [[sum(q * a * b for q, a, b in zip(part, probs[i], probs[j])) for j in range(k)] for i in range(k)]


def _expected_gain(slope, above, matrix, floored, info) -> float:
    """The rise of ln L to its maximum expected from the slopes and the matrix of second derivatives (minus a covariance
    inverse) of the parameters off their floor, and for a yield on its floor from the slope above it: that of one event,
    or with a tenth of `info`, its information for exact templates; inf when ln L is not concave there."""
    free = [a for a in range(len(slope)) if a not in floored]
    gain = sum(max(above[a], above[a] ** 2 / (0.2 * info[a][a])) if info[a][a] > 0 else math.inf
               for a in floored if above[a] > 0)
    unit = [math.sqrt(-matrix[a][a]) if matrix[a][a] < 0 else 0.0 for a in free]
    if not all(unit) or not all(map(math.isfinite, unit)):
        return math.inf
    if free:
        w, v = jacobi_eigh([[-matrix[a][b] / (p * q) for b, q in zip(free, unit)] for a, p in zip(free, unit)])
        if not min(w) > 1e-9:
            return math.inf
        gain += sum(0.5 * sum(v[r][m] * slope[a] / unit[r] for r, a in enumerate(free)) ** 2 / w[m] for m in range(len(free)))
    return gain


def _end_point(ll, x, observed, probs):
    """(x, covariance or None, unstable) at the end of a search. The values of ll that give the Hessian give the slopes
    too, so the search of _polish and a second Hessian are paid for only when a rise of ln L is expected."""
    k, detail = len(probs), {}
    cov = _hessian_cov(ll, x, detail=detail)
    floored = [a for a in range(k) if x[a] <= detail["step"][a]]
    if not _expected_gain(detail["slope"], detail["above"], detail["matrix"], floored,
                          _information(x, observed, probs)) <= POLISH_MIN_GAIN:
        better = _polish(ll, x, observed, probs, detail)
        if better is not x:
            x, detail = better, {}
            cov = _hessian_cov(ll, x, detail=detail)
    return x, cov, _covariance_unstable(ll, x, cov, k, detail["resolved"])


def _same_end(y, value: float, known) -> bool:
    """Whether a search ended at the maximum already known (yields, covariance, ln L): within 0.3 errors, and not higher."""
    yields, cov, best = known
    return (cov is not None and value <= best + BB_START_MARGIN and value >= best - 0.5
            and all(cov[j][j] > 0 and abs(a - b) <= 0.3 * math.sqrt(cov[j][j]) for j, (a, b) in enumerate(zip(y, yields))))


def _fit_yields_full(data, m, mc, kind: str, start=None, known=None):
    """(yields, covariance or None, ll_max, diagnostics) for kind 'naive' or 'bb'. None when `known` (_same_end) is a
    result of another start and the search ends there again."""
    k = len(m)
    ll_fn = _ll_naive if kind == "naive" else _ll_bb
    total = max(sum(data), 1.0)
    x0 = list(start) if start else [total / k] * k
    steps = [0.3 * max(v, 1.0) for v in x0]

    def neg(x):
        y = [max(v, 1e-9) for v in x]
        return -ll_fn(data, m, mc, y)
    i1: dict[str, Any] = {}
    i2: dict[str, Any] = {}
    x, val = _nelder_mead(neg, x0, steps, info=i1)
    x, val = _nelder_mead(neg, x, [0.05 * max(v, 1.0) for v in x], info=i2)
    y = [max(v, 1e-9) for v in x]
    if known and _same_end(y, -val, known):
        return None

    def top(z):
        return ll_fn(data, m, mc, [max(v, 1e-9) for v in z], True)
    y, cov, unstable = _end_point(top, y, data, [[c / t for c in row] for row, t in zip(m, mc)])
    val = neg(y)
    # only the naive fit can be infeasible: Barlow-Beeston lets a template's true content be positive where its MC has none
    return y, cov, -val, _diagnostics([i1, i2], -val, cov, y, _unsupported_bins(data, m) if kind == "naive" else [],
                                      unstable)


# Public names for callers outside core/stats (hep-statistics R5b; hep-detector charge_confusion_rate.py used the
# private ones): the same functions, no wrapper, so results are unchanged. They are bound once, at import: patching
# a private name later (a test's mock.patch of template_fit._ll_bb, say) does not reach the public one, and the reverse.
log_likelihood_barlow_beeston = _ll_bb
nelder_mead = _nelder_mead
fit_yields_full = _fit_yields_full
hessian_cov = _hessian_cov


def fit_yields(data, m, mc, kind: str, start=None):
    """(yields, covariance or None, ll_max) for kind 'naive' or 'bb'; _fit_yields_full adds the diagnostics."""
    return _fit_yields_full(data, m, mc, kind, start)[:3]


# ----------------------------------------------------------------------------- input
def _load(doc):
    if not isinstance(doc, dict):
        raise ToyError("input must be a JSON object")
    data, tmpl = doc.get("data"), doc.get("templates")
    if not isinstance(data, list) or len(data) < 2:
        raise ToyError(f"data must be a list of 2 to {MAX_BINS} bin counts")
    if not 2 <= len(data) <= MAX_BINS:
        _caps.exceed("template_fit bins", len(data), MAX_BINS, ToyError, f"data must be a list of 2 to {MAX_BINS} bin counts")
    data = [_num(v, "data", 0.0, 1e6) for v in data]
    if not isinstance(tmpl, dict) or not tmpl:
        raise ToyError(f"templates must map 1 to {MAX_TEMPLATES} names to count lists")
    if not 1 <= len(tmpl) <= MAX_TEMPLATES:
        _caps.exceed("template_fit templates", len(tmpl), MAX_TEMPLATES, ToyError,
                     f"templates must map 1 to {MAX_TEMPLATES} names to count lists")
    names = list(tmpl)
    m = []
    for nme in names:
        row = tmpl[nme]
        if not isinstance(row, list) or len(row) != len(data):
            raise ToyError(f"template {nme} must list {len(data)} counts")
        m.append([_num(v, f"template {nme}", 0.0, 1e7) for v in row])
        if sum(m[-1]) <= 0:
            raise ToyError(f"template {nme} is empty")
    mce = doc.get("mc_events", {})
    mc = []
    for nme, row in zip(names, m):
        v = _num(mce.get(nme, sum(row)), f"mc_events {nme}", 0.0, 1e9, strict_low=True)
        if v < sum(row) - 1e-9:
            raise ToyError(f"mc_events {nme} is below the sum of its template counts")
        mc.append(v)
    return names, data, m, mc


def _yield_error(cov, j: int):
    """The Hessian error of yield j, or None without a positive variance. A yield on its floor has no curvature: its
    Hessian step crosses into the penalty |NEG| at yields <= 0, which leaves a variance of about 1e-306, not an error."""
    return math.sqrt(cov[j][j]) if cov is not None and cov[j][j] > PENALTY_VARIANCE else None


def _report(names, y, cov, diag=None):
    out = {}
    for j, nme in enumerate(names):
        err = _yield_error(cov, j)
        out[nme] = {"yield": y[j], "error": err, "at_boundary": y[j] <= 1e-6}
    if diag is not None:
        out["diagnostics"] = dict(diag, boundary_yields=[names[j] for j in diag["boundary_yields"]])
    return out


def _overall(result: dict, diags, comparison=None) -> dict:
    """Overall status of a fit result and the fit status a statistical-result artifact must carry. `comparison` is the
    naive fit's diagnostics: it is reported but does not decide the status, because a bin with data and no MC makes the
    naive fit infeasible while the Barlow-Beeston fit, which is the result, describes it."""
    if comparison is not None and comparison["outcome"] in FAILED_OUTCOMES:
        result["naive_fit_failed"] = (f"the naive fit is {comparison['outcome']}"
                                      + (f" (bins {', '.join(str(i + 1) for i in comparison['unsupported_bins'])} have data "
                                         "and no MC)" if comparison["unsupported_bins"] else "")
                                      + "; it is a comparison only and its numbers are not a result")
    outcomes = [d["outcome"] for d in diags]
    if any(o in FAILED_OUTCOMES for o in outcomes):
        result["status"], result["artifact_fit_status"], result["artifact_status_labels"] = "failed", "failed", ["failed"]
        why = []
        for d in diags:
            if d["outcome"] == "infeasible" and d["unsupported_bins"]:
                why.append("bins " + ", ".join(f"bin {i + 1}" for i in d["unsupported_bins"])
                           + " have data but no template support (infeasible model)")
            elif d["outcome"] == "infeasible":
                why.append("the likelihood is not finite at the optimum (infeasible model)")
            elif d["outcome"] == "not-converged":
                why.append(f"the minimizer stopped without converging ({', '.join(map(str, d['termination']))})")
        result["error"] = "; ".join(dict.fromkeys(why))
        result["note"] = "FIT FAILED: the yields and errors below are not a result and must not be used for inference. " + result.get("note", "")
    else:
        warn = any(o != "converged" for o in outcomes)
        result["status"] = "ok"
        result["artifact_fit_status"] = "converged-with-warnings" if warn else "converged"
        result["artifact_status_labels"] = []
    return result


# A44 Q4 (CHK-AT-08-01 reproduced against bb_fit): a naive fit trapped at a yield floor starts the Barlow-Beeston fit
# where Nelder-Mead's relative tolerance stops it (|lnL| ~ 1e6), with outcome converged. The BB fit is also run from
# the points of _more_starts (the floored naive point, the equal split, most of the data in one template); another
# start replaces the naive-start fit only when its lnL is higher by more than BB_START_MARGIN (2 dlnL > 0.1), so a fit
# that was not trapped is unchanged bit for bit.
BB_START_MARGIN = 0.05


def _more_starts(yn, total: float) -> list:
    """Starts beside the naive yields yn: yn floored at 1% of the equal share, the equal split, and per template 90% of
    the data on it (with two similar templates the likelihood can have a maximum at each edge)."""
    k = len(yn)
    starts = [[max(v, 0.01 * total / k) for v in yn], [total / k] * k]
    if k > 1:
        starts += [[0.9 * total if i == j else 0.1 * total / (k - 1) for i in range(k)] for j in range(k)]
    return starts


def _naive_maximum_found(y, observed, probs) -> bool:
    """Whether y is the maximum of ln L with exact templates and no nuisance, which is concave in the yields: from its exact
    slopes sum_i n_i p_i / nu_i - 1 and information, without another search."""
    nu = [sum(v * p[i] for v, p in zip(y, probs)) for i in range(len(observed))]
    if any(n > 0 and not v > 0 for n, v in zip(observed, nu)) or any(v < 0 for p in probs for v in p):
        return False
    info = _information(y, observed, probs)
    slope = [sum((n / v if n > 0 else 0.0) * q for n, v, q in zip(observed, nu, p)) - sum(p) for p in probs]
    floored = [a for a, v in enumerate(y) if v <= FLOOR_YIELD]
    return _expected_gain(slope, slope, [[-v for v in row] for row in info], floored, info) <= 0.1 * BB_START_MARGIN


def _fit_naive(fit, total: float, observed, probs, nuisances: bool = False):
    """The naive result fit(start) (ln L and the diagnostics last) from the equal split of the data (start None), and from
    _more_starts when they reach a higher maximum: the search can stop with a yield at its floor although ln L, which is
    concave in the yields, still rises away from it (a small signal, similar templates). Another start replaces the first
    only when its ln L is higher by more than BB_START_MARGIN. No other start is needed where the first is proven to be
    the maximum, or with nuisance parameters when no yield is at its floor."""
    best = fit(None)
    if best[-1]["outcome"] not in FAILED_OUTCOMES and (
            min(best[0]) > FLOOR_YIELD if nuisances else _naive_maximum_found(best[0], observed, probs)):
        return best
    for start in _more_starts(best[0], total):
        cand = fit(start)
        if cand[-1]["outcome"] not in FAILED_OUTCOMES and cand[-2] > best[-2] + BB_START_MARGIN:
            best = cand
    return best


def _fit_naive_yields(counts, m, mc):
    return _fit_naive(lambda start: _fit_yields_full(counts, m, mc, "naive", start), max(sum(counts), 1.0),
                      counts, [[c / t for c in row] for row, t in zip(m, mc)])


def _fit_bb(counts, m, mc, yn):
    """The Barlow-Beeston fit from the naive result yn, and from more starts when they reach a deeper maximum."""
    best = _fit_yields_full(counts, m, mc, "bb", yn)
    total = max(sum(counts), 1.0)
    for start in _more_starts(yn, total):
        if start == list(yn):
            continue
        cand = _fit_yields_full(counts, m, mc, "bb", start, best[:3])
        if cand and cand[3].get("outcome") not in FAILED_OUTCOMES and cand[2] > best[2] + BB_START_MARGIN:
            best = cand
    return best


def bb_fit(doc: dict) -> dict:
    guard("core.stats.template_fit.bb_fit")
    names, data, m, mc = _load(doc)
    yn, cn, lln, dn = _fit_naive_yields(data, m, mc)
    yb, cb, llb, db = _fit_bb(data, m, mc, yn)
    rn, rb = _report(names, yn, cn, dn), _report(names, yb, cb, db)
    infl = {nme: (rb[nme]["error"] / rn[nme]["error"] if rb[nme]["error"] and rn[nme]["error"] else None) for nme in names}
    return _overall({"label": LABEL, "method": "multi-template extended Poisson fit: naive versus full Barlow-Beeston",
            "bins": len(data), "templates": names, "naive": rn, "barlow_beeston": rb, "error_inflation_bb_over_naive": infl,
            "note": ("the naive fit treats the MC templates as exact; the Barlow-Beeston fit profiles one nuisance per bin "
                     "and template with a Poisson constraint from the MC count, so its errors include the template "
                     "statistics and are larger; errors are from a numerical Hessian (symmetric, unreliable at a boundary: "
                     "see at_boundary); templates are unweighted Poisson counts, a bin with no MC in any active template "
                     "cannot absorb data in the naive fit (infeasible there), while the Barlow-Beeston fit keeps a nuisance for the "
                     "true content of every template in every bin, so it describes such bins; the likelihood values of the "
                     "two fits are not comparable")}, [db], dn)


def _mad_width(v):
    if len(v) < 2:
        return None
    med = statistics.median(v)
    return 1.4826 * statistics.median([abs(x - med) for x in v])


def _toy_failure_warning(toys: int, used: int, failed: int, skipped: int, fit: str = "Barlow-Beeston",
                         skipped_as: str = "empty") -> list:
    """The high-toy-failure-rate guard (R7b): a warning when failed plus skipped toys exceed the binomial standard
    error of a 1-sigma coverage on the toys used ([Proposal] threshold; the spec gives none)."""
    lost = failed + skipped
    limit = math.sqrt(COVERAGE_REF * (1.0 - COVERAGE_REF) / used) if used else 0.0
    if not lost or lost / toys <= limit:
        return []
    return [f"{lost} of {toys} toys ({lost / toys:.1%}) failed the {fit} fit ({failed}) or were skipped as "
            f"{skipped_as} ({skipped}), more than the binomial standard error of a 1-sigma coverage ({limit:.1%}): the "
            "pulls and coverages describe only the toys that succeeded, and the failures could move them by more "
            "than their statistical error"]


def bb_toy_draw(rng, mc, p, y_true):
    """One bb-toys draw: the MC counts of every template redrawn, m[j][i] ~ Poisson(mc[j] p[j][i]) (template by
    template, bin by bin), then the data n[i] ~ Poisson(sum_j y_true[j] p[j][i]), in this order (the stream of every
    bb_toys output; the model-spec template-fit generator calls it with a per-toy rng). p[j][i] = template count / MC
    events. Returns (MC counts, data counts)."""
    k, b = len(p), len(p[0]) if p else 0
    mt = [[poisson_draw(rng, mc[j] * p[j][i]) for i in range(b)] for j in range(k)]
    dt = [poisson_draw(rng, sum(y_true[j] * p[j][i] for j in range(k))) for i in range(b)]
    return mt, dt


def bb_toys(doc: dict, toys: int, seed: int) -> dict:
    guard("core.stats.template_fit.bb_toys")
    names, data, m, mc = _load(doc)
    toys, seed = _toys(toys, 20), _seed(seed)
    true = doc.get("true_yields")
    if true is None:
        yb = _fit_bb(data, m, mc, _fit_naive_yields(data, m, mc)[0])[0]
        true = {n: v for n, v in zip(names, yb)}
    if not isinstance(true, dict) or set(true) != set(names):
        raise ToyError("true_yields must give a yield for every template")
    y_true = [_num(true[n], f"true_yields {n}", 0.0, 1e6) for n in names]
    k, b = len(names), len(data)
    p = [[m[j][i] / mc[j] for i in range(b)] for j in range(k)]
    rng = random.Random(seed)
    res: dict[str, list[dict[str, list[Any]]]] = {kind: [{"fits": [], "pulls": [], "cov": []} for _ in range(k)] for kind in ("naive", "barlow_beeston")}
    skipped, failed = 0, {"naive": 0, "barlow_beeston": 0}
    for _ in _caps.timed_range(toys, "template_fit toys"):
        mt, dt = bb_toy_draw(rng, mc, p, y_true)
        if any(sum(row) == 0 for row in mt) or sum(dt) == 0:
            skipped += 1
            continue
        yn, cn, _, dn = _fit_naive_yields(dt, mt, mc)
        yb, cb, _, db = _fit_bb(dt, mt, mc, yn)
        # each fit is scored on the toys where it succeeded: a naive fit that is infeasible (data in a bin without MC)
        # must not remove the toy from the Barlow-Beeston sample, or the toys that need Barlow-Beeston most are dropped
        for kind, y, c, dg in (("naive", yn, cn, dn), ("barlow_beeston", yb, cb, db)):
            if dg["outcome"] in FAILED_OUTCOMES:
                failed[kind] += 1
                continue
            for j in range(k):
                res[kind][j]["fits"].append(y[j])
                if c is not None and c[j][j] > 0:
                    res[kind][j]["pulls"].append((y[j] - y_true[j]) / math.sqrt(c[j][j]))
    used = len(res["barlow_beeston"][0]["fits"])
    if used < 10:
        raise ToyError("too few usable toys; increase the MC sizes or the data")
    out: dict[str, dict[str, Any] | None] = {}
    for kind, rows in res.items():
        if not rows[0]["fits"]:
            out[kind] = None  # every fit of this kind failed
            continue
        out[kind] = {names[j]: {"bias": statistics.fmean(r["fits"]) - y_true[j], "spread": _std(r["fits"]),
                                "mean_pull": statistics.fmean(r["pulls"]) if r["pulls"] else None,
                                "pull_width": _std(r["pulls"]) if len(r["pulls"]) > 1 else None,
                                "pull_width_robust_mad": _mad_width(r["pulls"]),
                                "fraction_without_error": 1.0 - len(r["pulls"]) / used,
                                "coverage_1sigma": (sum(abs(x) <= 1.0 for x in r["pulls"]) / len(r["pulls"])) if r["pulls"] else None}
                     for j, r in enumerate(rows)}
    warn = _toy_failure_warning(toys, used, failed["barlow_beeston"], skipped)
    return {"label": LABEL, "method": "multi-template fit toys: naive versus full Barlow-Beeston", "bins": b,
            "templates": names, "true_yields": dict(zip(names, y_true)), "toys_used": used, "toys_used_naive": len(res["naive"][0]["fits"]), "toys_skipped_empty": skipped,
            "toys_failed_fit": failed["barlow_beeston"], "toys_failed_fit_naive": failed["naive"], "seed": seed, "fits": out,
            **({"warnings": warn} if warn else {}),
            "note": ("the supplied MC counts are taken as the true templates and redrawn each toy; a naive pull width above "
                     "1 with coverage below 0.68 and a Barlow-Beeston width and coverage near 1 and 0.68 are the evidence "
                     "that template statistics must be in the likelihood; pulls use the Hessian error, which is symmetric "
                     "and unreliable for a yield near zero (a few toys with a near-singular Hessian inflate the standard deviation of the pulls, so read the robust MAD width as well); a bias is not removed by the nuisances")}


# ------------------------------------------------------- weighted MC and nuisances
def _bfgs_min(f, x0, scales, max_iter: int = 200, info: dict | None = None):
    """BFGS with numerical central gradients in scaled variables u = x / scale; returns (x, f). When `info` is a
    dict it receives converged and termination (gradient, function-change, line-search-failed, max-iterations)."""
    n = len(x0)
    sc = list(scales)
    u = [x0[i] / sc[i] for i in range(n)]
    fu = lambda v: f([v[i] * sc[i] for i in range(n)])
    val = fu(u)
    hinv = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]

    def grad(v):
        g = []
        for i in range(n):
            h = 1e-5 * max(1.0, abs(v[i]))
            a, b = list(v), list(v)
            a[i] += h
            b[i] -= h
            g.append((fu(a) - fu(b)) / (2 * h))
        return g
    g = grad(u)
    term = "max-iterations"
    for _ in range(max_iter):
        if math.sqrt(sum(x * x for x in g)) < 1e-7:
            term = "gradient"
            break
        p = [-sum(hinv[i][j] * g[j] for j in range(n)) for i in range(n)]
        if sum(a * b for a, b in zip(p, g)) >= 0:
            hinv = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
            p = [-x for x in g]
        step, ok = 1.0, False
        for _t in range(60):
            cand = [u[i] + step * p[i] for i in range(n)]
            fc = fu(cand)
            if fc < val + 1e-4 * step * sum(a * b for a, b in zip(p, g)) and fc < 1e100:
                gn = grad(cand)
                if all(math.isfinite(x) and abs(x) < 1e50 for x in gn):
                    ok = True
                    break
            step *= 0.5
        if not ok:
            term = "line-search-failed"
            break
        s_ = [cand[i] - u[i] for i in range(n)]
        y_ = [gn[i] - g[i] for i in range(n)]
        sy = sum(a * b for a, b in zip(s_, y_))
        if sy > 1e-12:
            hy = [sum(hinv[i][j] * y_[j] for j in range(n)) for i in range(n)]
            yhy = sum(a * b for a, b in zip(y_, hy))
            hinv = [[hinv[i][j] + (sy + yhy) * s_[i] * s_[j] / sy ** 2 - (hy[i] * s_[j] + s_[i] * hy[j]) / sy for j in range(n)] for i in range(n)]
        done = abs(val - fc) < 1e-12 * (1.0 + abs(val))
        u, val, g = cand, fc, gn
        if done:
            term = "function-change"
            break
    if info is not None:
        ok = term in ("gradient", "function-change")
        if term == "line-search-failed":
            # the likelihood has kinks (piecewise-linear shape interpolation at theta = 0), where the line search stops at
            # a minimum with a non-zero one-sided gradient: accept it only if no coordinate step lowers the objective
            tol = 1e-9 * (1.0 + abs(val))
            ok = all(fu(u[:i] + [u[i] + d] + u[i + 1:]) >= val - tol for i in range(n) for d in (1e-4, -1e-4, 1e-2, -1e-2))
            term = "no-descent-direction" if ok else term
        info.update(converged=ok, termination=term)
    return [u[i] * sc[i] for i in range(n)], val


def _joint_min(f, x0, scales, k: int, info: dict):
    """_bfgs_min of the k yields and the nuisance values. The objective is a penalty at yields <= 0, so for a yield
    within the gradient's step of 0 the central difference is no gradient and the search cannot move. When it does not
    converge, it is repeated with such yields held at YIELD_FLOOR and the others free, until no other yield comes that
    close to 0. A search that converges at once is returned unchanged. A held yield is not released: the other starts of
    _fit_from_naive cover a maximum away from 0."""
    stalled, val = _bfgs_min(f, x0, scales, info=info)
    near = lambda z: {j for j in range(k) if z[j] <= 1.01e-5 * max(scales[j], z[j])}  # noqa: E731
    x = list(x0 if near(x0) else stalled)
    held = near(x)
    if info["converged"] or not held:
        return stalled, val
    while True:
        base = [YIELD_FLOOR if i in held else v for i, v in enumerate(x)]
        free = [i for i in range(len(x)) if i not in held]

        def part(z, _free=free, _base=base):
            full = list(_base)
            for i, v in zip(_free, z):
                full[i] = v
            return f(full)
        z, val = _bfgs_min(part, [base[i] for i in free], [scales[i] for i in free], info=info)
        x = list(base)
        for i, v in zip(free, z):
            x[i] = v
        if near(x) == held:
            info["stalled_yields"] = list(stalled[:k])
            return x, val
        held = near(x)


def _fit_from_naive(fit, naive, total: float):
    """The result of fit(start, known), a fit started at the yields of the naive fit (`naive`, its result tuple with the
    diagnostics last), and from more starts when they reach a higher maximum. The likelihood of finite MC can have
    several maxima, and a yield that the naive fit puts at 0 holds the search there. The starts are _more_starts and,
    after a naive search that went on with yields held at the floor (_joint_min) also the point where it first stalled.
    Another start replaces the first only when its ln L is higher by more than BB_START_MARGIN."""
    first = list(naive[0])
    starts = [first, naive[-1].pop("stalled_yields", None), *_more_starts(first, total)]
    best, seen = None, []
    for start in starts:
        if start is None or start in seen:
            continue
        seen.append(start)
        found = fit(start, None if best is None or best[-1]["outcome"] in FAILED_OUTCOMES else (best[0], best[2], best[3]))
        if found is None:
            continue
        found[-1].pop("stalled_yields", None)
        failed = found[-1]["outcome"] in FAILED_OUTCOMES
        if best is None or (not failed and (best[-1]["outcome"] in FAILED_OUTCOMES
                                            or found[3] > best[3] + BB_START_MARGIN)):
            best = found
    return best


def _bb_bin_at_zero(a, w, c, d, empty, offset: bool = False) -> float:
    """_bb_bin_w of a bin without data whose shape shift d < 0 exceeds the profiled contents of t = 1: a mean below 0 is
    outside the model, so the best contents give nu = 0 exactly, sum_j a_j at_j = -d, with at_j = w_j / (1 + c_j a_j t)
    at the t < 1 that solves it. A template without MC (true content observed as 0) takes the rest of -d when that t
    would lie below its -1 / (c_k a_k). What remains of ln L is the constraint of the contents, which keeps ln L
    continuous where nu reaches 0."""
    need = -d
    level, share_at = max([(c[j] * a[j], None) for j in range(len(a))] + [(ck * ak, (ak, ck)) for ak, ck in empty],
                          key=lambda v: v[0], default=(0.0, None))
    if level <= 0.0:
        return NEG   # nothing in the bin can make up for the shift
    given = lambda t: sum(a[j] * w[j] / (1.0 + c[j] * a[j] * t) for j in range(len(a)))
    lo, hi, extra = -1.0 / level, 1.0, 0.0
    if share_at is not None and given(lo) <= need:
        t, extra = lo, (need - given(lo)) / share_at[0] / share_at[1]
    else:
        for _ in range(200):
            t = 0.5 * (lo + hi)
            if t in (lo, hi):
                break
            lo, hi = (t, hi) if given(t) > need else (lo, t)
        t = hi
    return sum(_content_term(w[j], c[j] * a[j] * t, offset) / c[j] for j in range(len(a))) - extra


def _bb_bin_w(n, a, w, c, d=0.0, empty=(), offset: bool = False):
    """Profiled per-bin log-likelihood of the weighted Barlow-Beeston model (constants dropped, `offset`: see above).
    nu = d + sum_j a_j * at_j with the profiled true weight sums at_j = w_j / (1 + c_j a_j t); d is the
    deterministic shape shift sum_j a_j * delta_j. `empty` lists (a_k, c_k) for the templates with no MC in this bin:
    their true sums are nuisances too, observed as zero (Barlow and Beeston 1993, sec. 3.3). When the empty template
    with the largest c_k a_k exceeds every filled one, the stationary point may sit at t = -1/(c_k a_k), where that
    template takes the share nu - d - sum_j a_j at_j of nu = n c_k a_k / (1 + c_k a_k); it is used when that share is
    positive. Otherwise every empty template's true sum is zero and the usual root in t applies."""
    if empty and n > 0:
        ca_k, a_k, c_k = max((ck * ak, ak, ck) for ak, ck in empty)
        if not a or ca_k > max(c[j] * a[j] for j in range(len(a))) * (1.0 + 1e-12):
            t = -1.0 / ca_k
            nuis = [w[j] / (1.0 + c[j] * a[j] * t) for j in range(len(a))]
            nu = n * ca_k / (1.0 + ca_k)
            share = nu - d - sum(a[j] * nuis[j] for j in range(len(a)))
            if share > 0.0:
                ll = _poisson_term(n, nu, offset) - share / a_k / c_k
                return ll + sum(_content_term(w[j], c[j] * a[j] * t, offset) / c[j] for j in range(len(a)) if nuis[j] > 0)
    if n == 0 and d < 0.0 and d + sum(a[j] * w[j] / (1.0 + c[j] * a[j]) for j in range(len(a))) < 0.0:
        return _bb_bin_at_zero(a, w, c, d, empty, offset)
    if not a:
        if d <= 0.0:
            return NEG if n > 0 else 0.0
        return _poisson_term(n, d, offset)
    ca = max(c[j] * a[j] for j in range(len(a)))
    lo, hi = -1.0 / ca + 1e-12, 1.0
    t = 0.5 * (lo + hi)
    for _ in range(100):
        s = sum(a[j] * w[j] / (1.0 + c[j] * a[j] * t) for j in range(len(a))) + d
        sp = -sum(a[j] ** 2 * w[j] * c[j] / (1.0 + c[j] * a[j] * t) ** 2 for j in range(len(a)))
        g = (1.0 - t) * s - n
        gp = -s + (1.0 - t) * sp
        if g > 0:
            lo = t
        else:
            hi = t
        tn = t - g / gp if gp != 0 else 0.5 * (lo + hi)
        if not (lo < tn < hi):
            tn = 0.5 * (lo + hi)
        if abs(tn - t) < 1e-14 * (1.0 + abs(t)):
            t = tn
            break
        t = tn
    nuis = [w[j] / (1.0 + c[j] * a[j] * t) for j in range(len(a))]
    nu = d + sum(a[j] * nuis[j] for j in range(len(a)))
    if nu <= 0.0:
        return NEG if n > 0 else 0.0
    ll = _poisson_term(n, nu, offset)
    ll += sum(_content_term(w[j], c[j] * a[j] * t, offset) / c[j] for j in range(len(a)) if nuis[j] > 0)
    return ll


def _ll_w(data, w, t_tot, c, nuis, x, kind, offset: bool = False):
    """x = yields then nuisance values; kind 'naive' (templates exact) or 'bb' (finite-MC nuisances).
    The observed MC is the nominal sample w; a shape nuisance adds the deterministic shift
    theta * (up - w) (theta >= 0) or -theta * (down - w) (theta < 0) to the expected weight sum."""
    k = len(w)
    y, th = x[:k], x[k:]
    if any(v <= 0 for v in y):
        return NEG
    a = [y[j] / t_tot[j] for j in range(k)]
    shift = [[0.0] * len(data) for _ in range(k)]
    for val, dsp in zip(th, nuis):
        j = dsp["j"]
        if dsp["kind"] == "shape":
            for i in range(len(data)):
                shift[j][i] += val * (dsp["up"][i] - w[j][i]) if val >= 0 else (-val) * (dsp["down"][i] - w[j][i])
        else:
            f = 1.0 + dsp["sigma"] * val
            if f <= 0:
                return NEG
            a[j] *= f
    total = -0.5 * sum(v * v for v in th)
    for i, n in enumerate(data):
        d = sum(a[j] * shift[j][i] for j in range(k))
        if kind == "naive":
            nu = d + sum(a[j] * w[j][i] for j in range(k))
            if nu <= 0:
                if n > 0:
                    return NEG
                continue
            total += _poisson_term(n, nu, offset)
        else:
            act = [j for j in range(k) if w[j][i] > 0 and a[j] > 0]
            empty = [(a[j], c[j][i]) for j in range(k) if w[j][i] <= 0 and a[j] > 0]
            try:
                val = _bb_bin_w(n, [a[j] for j in act], [w[j][i] for j in act], [c[j][i] for j in act], d, empty, offset)
            except OverflowError:   # a trial yield beyond about 1e150: no optimum is there, so the step is refused
                return NEG
            if val <= NEG / 2:
                return NEG
            total += val
    return total


def _load_w(doc):
    if not isinstance(doc, dict):
        raise ToyError("input must be a JSON object")
    data, tmpl = doc.get("data"), doc.get("templates")
    if not isinstance(data, list) or len(data) < 2:
        raise ToyError(f"data must be a list of 2 to {MAX_BINS} bin counts")
    if not 2 <= len(data) <= MAX_BINS:
        _caps.exceed("template_fit bins", len(data), MAX_BINS, ToyError, f"data must be a list of 2 to {MAX_BINS} bin counts")
    data = [_num(v, "data", 0.0, 1e6) for v in data]
    if not isinstance(tmpl, dict) or not tmpl:
        raise ToyError(f"templates must map 1 to {MAX_TEMPLATES} names to histograms")
    if not 1 <= len(tmpl) <= MAX_TEMPLATES:
        _caps.exceed("template_fit templates", len(tmpl), MAX_TEMPLATES, ToyError,
                     f"templates must map 1 to {MAX_TEMPLATES} names to histograms")
    names, w, c = list(tmpl), [], []
    for nme in names:
        row = tmpl[nme]
        if isinstance(row, dict):
            sw, sw2 = row.get("sumw"), row.get("sumw2")
            if not isinstance(sw, list) or not isinstance(sw2, list) or len(sw) != len(data) or len(sw2) != len(data):
                raise ToyError(f"template {nme}: sumw and sumw2 must each list {len(data)} values")
            if row.get("weights", "positive") != "positive":
                raise ToyError(f"template {nme}: weights '{row.get('weights')}' are not supported: the effective-count "
                               "Barlow-Beeston likelihood treats sumw^2/sumw2 as Poisson counts, which signed weights are "
                               "not; use a Gaussian MC-statistics term (likelihood_limits.py shape-limit, mc_stat = "
                               "sqrt(sumw2)) or an event-level treatment")
            if any(isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0 for v in sw):
                raise ToyError(f"template {nme}: a negative sum of weights in a bin is a signed-weight template, which the "
                               "effective-count Barlow-Beeston likelihood does not support (see 'weights')")
            sw = [_num(v, f"{nme} sumw", 0.0, 1e9) for v in sw]
            sw2 = [_num(v, f"{nme} sumw2", 0.0, 1e12) for v in sw2]
            for a_, b_ in zip(sw, sw2):
                if (a_ > 0) != (b_ > 0):
                    raise ToyError(f"template {nme}: sumw2 must be positive exactly where sumw is")
                if b_ > a_ * a_ * (1.0 + 1e-9) + 1e-300:
                    raise ToyError(f"template {nme}: sumw2 {b_:g} exceeds sumw^2 {a_ * a_:g} in a bin, which positive "
                                   "weights cannot produce: the template has signed weights, not supported by the "
                                   "effective-count Barlow-Beeston likelihood (see 'weights')")
        elif isinstance(row, list) and len(row) == len(data):
            sw = [_num(v, f"template {nme}", 0.0, 1e7) for v in row]
            sw2 = list(sw)
        else:
            raise ToyError(f"template {nme} must list {len(data)} counts or give sumw and sumw2")
        if sum(sw) <= 0:
            raise ToyError(f"template {nme} is empty")
        w.append(sw)
        c.append([(b_ / a_) if a_ > 0 else sum(sw2) / sum(sw) for a_, b_ in zip(sw, sw2)])  # empty bin: the template's mean scale
    mce = doc.get("mc_events", {})
    t_tot = []
    for nme, row in zip(names, w):
        v = _num(mce.get(nme, sum(row)), f"mc_events {nme}", 0.0, 1e9, strict_low=True)
        if v < sum(row) - 1e-9 * max(1.0, v):
            raise ToyError(f"mc_events {nme} is below the sum of its template weights")
        t_tot.append(v)
    nuis = []
    raw = doc.get("nuisances", [])
    if not isinstance(raw, list):
        raise ToyError("nuisances must be a list of at most 8 entries")
    if len(raw) > 8:
        _caps.exceed("template_fit nuisances", len(raw), 8, ToyError, "nuisances must be a list of at most 8 entries")
    for k_, d in enumerate(raw):
        if not isinstance(d, dict) or d.get("kind") not in ("shape", "norm") or d.get("template") not in names:
            raise ToyError(f"nuisance {k_}: kind must be shape or norm and template one of {names}")
        j = names.index(d["template"])
        spec = {"kind": d["kind"], "j": j, "name": str(d.get("name", f"nuisance{k_}"))}
        if d["kind"] == "norm":
            spec["sigma"] = _num(d.get("sigma"), "sigma", 0.0, 0.9, strict_low=True)
        else:
            up, dn = d.get("up"), d.get("down")
            if not isinstance(up, list) or not isinstance(dn, list) or len(up) != len(data) or len(dn) != len(data):
                raise ToyError(f"nuisance {k_}: up and down must list {len(data)} per-bin weight sums")
            spec["up"] = [_num(v, "up", 0.0, 1e9) for v in up]
            spec["down"] = [_num(v, "down", 0.0, 1e9) for v in dn]
        nuis.append(spec)
    return names, data, w, c, t_tot, nuis


def _fit_w(data, w, t_tot, c, nuis, kind, start=None):
    """(yields, nuisance values, yield covariance or None, ll); _fit_w_full adds the diagnostics."""
    return _fit_w_full(data, w, t_tot, c, nuis, kind, start)[:4]


def _fit_w_full(data, w, t_tot, c, nuis, kind, start=None, known=None):
    k, nth = len(w), len(nuis)
    # nominal start: Nelder-Mead on the yields with the nuisances fixed at zero
    total = max(sum(data), 1.0)
    x0 = list(start) if start else [total / k] * k
    neg = lambda x: -_ll_w(data, w, t_tot, c, nuis, [max(v, 1e-9) for v in x] + [0.0] * nth, kind)
    i1, i2, i3 = {}, {}, {}
    x, _ = _nelder_mead(neg, x0, [0.3 * max(v, 1.0) for v in x0], info=i1)
    x, _ = _nelder_mead(neg, x, [0.05 * max(v, 1.0) for v in x], info=i2)
    y0 = [max(v, 1e-9) for v in x]
    full0 = y0 + [0.0] * nth
    infos = [i1, i2]
    if nth:
        fneg = lambda x: -_ll_w(data, w, t_tot, c, nuis, x, kind) if min(x[:k]) > 0 else 1e300
        full, _ = _joint_min(fneg, full0, [max(abs(v), 1.0) for v in y0] + [1.0] * nth, k, i3)
        # the yields-only search is a start for the joint fit; only the joint fit's convergence counts
        infos = [i3]
    else:
        full = full0
    top = lambda z: _ll_w(data, w, t_tot, c, nuis, z, kind, True)  # noqa: E731
    ll = lambda z: _ll_w(data, w, t_tot, c, nuis, z, kind)
    if known and _same_end(full[:k], ll(full), known):
        return None
    full, inv, unstable = _end_point(top, full, data, [[v / t for v in row] for row, t in zip(w, t_tot)])
    cov = [row[:k] for row in inv[:k]] if inv is not None else None
    llv = ll(full)
    unsupported = [i for i, n in enumerate(data) if n > 0 and all(row[i] <= 0 for row in w)
                   and not any(d["kind"] == "shape" and d["up"][i] + d["down"][i] > 0 for d in nuis)] if kind == "naive" else []
    return full[:k], full[k:], cov, llv, _diagnostics(infos, llv, cov, full[:k], unsupported, unstable)


def _fit_w_naive(observed, w, t_tot, c, nuis):
    """The naive fit of the weighted model, _fit_naive."""
    return _fit_naive(lambda start: _fit_w_full(observed, w, t_tot, c, nuis, "naive", start), max(sum(observed), 1.0),
                      observed, [[v / t for v in row] for row, t in zip(w, t_tot)], bool(nuis))


def _fit_w_bb(observed, w, t_tot, c, nuis, naive):
    """The Barlow-Beeston fit of the weighted model, _fit_from_naive."""
    return _fit_from_naive(lambda y, known: _fit_w_full(observed, w, t_tot, c, nuis, "bb", y, known), naive, max(sum(observed), 1.0))


def wbb_fit(doc: dict) -> dict:
    guard("core.stats.template_fit.wbb_fit")
    names, data, w, c, t_tot, nuis = _load_w(doc)
    yn, thn, cn, _, dn = naive = _fit_w_naive(data, w, t_tot, c, nuis)
    yb, thb, cb, _, db = _fit_w_bb(data, w, t_tot, c, nuis, naive)
    rn, rb = _report(names, yn, cn, dn), _report(names, yb, cb, db)
    infl = {nme: (rb[nme]["error"] / rn[nme]["error"] if rb[nme]["error"] and rn[nme]["error"] else None) for nme in names}
    result = _overall({"label": LABEL, "method": "weighted-MC extended Poisson fit with shape and normalization nuisances: naive versus full Barlow-Beeston",
            "bins": len(data), "templates": names, "nuisances": [d["name"] for d in nuis],
            "naive": rn, "barlow_beeston": rb, "error_inflation_bb_over_naive": infl,
            "nuisance_values_naive": dict(zip([d["name"] for d in nuis], thn)),
            "nuisance_values_barlow_beeston": dict(zip([d["name"] for d in nuis], thb)),
            "note": ("weighted MC is treated by effective counts per bin and template (m_eff = (sum w)^2 / sum w^2, scale "
                     "c = sum w^2 / sum w), which is exact for equal weights in a bin and an approximation otherwise, and the "
                     "per-bin nuisance constraint is the matching scaled-Poisson term; shape nuisances morph the per-bin weight "
                     "sums linearly between the down, nominal and up templates with the squared-weight sums held at nominal; "
                     "normalization nuisances scale a template's yield per unit weight linearly; all nuisances have a unit "
                     "Gaussian constraint and are profiled with the yields; errors are the yield block of the inverse "
                     "numerical Hessian of the full parameter vector (symmetric, unreliable near a boundary)")}, [db], dn)
    return _small_effective_samples(result, names, w, c)


def _small_effective_samples(result: dict, names, w, c) -> dict:
    """The small-effective-sample guard of wbb-fit (R7b): Kish effective entries (sum w)^2 / sum w^2 of each
    weighted template (sum w^2 = c sum w per bin); below MIN_EFFECTIVE_ENTRIES a warning, and an ok fit becomes
    converged-with-warnings."""
    neff = {}
    for nme, wj, cj in zip(names, w, c):
        sw, sw2 = math.fsum(wj), math.fsum(ci * wi for ci, wi in zip(cj, wj))
        neff[nme] = sw * sw / sw2 if sw2 > 0 else 0.0
    small = {k: v for k, v in neff.items() if v < MIN_EFFECTIVE_ENTRIES}
    if small:
        result["small_effective_samples"] = small
        result.setdefault("warnings", []).append(
            "templates " + ", ".join(f"{k} ({v:.3g})" for k, v in small.items()) + " have fewer than "
            f"{MIN_EFFECTIVE_ENTRIES:g} effective entries (sum w)^2 / sum w^2: the effective-count treatment and the "
            "Hessian yield errors are unreliable there; check the result with wbb-toys or more simulated events")
        if result.get("status") == "ok":
            result["artifact_fit_status"] = "converged-with-warnings"
    return result


def wbb_toys(doc: dict, toys: int, seed: int) -> dict:
    guard("core.stats.template_fit.wbb_toys")
    names, data, w, c, t_tot, nuis = _load_w(doc)
    toys, seed = _toys(toys, 20), _seed(seed)
    true = doc.get("true_yields")
    if true is None:
        yb = _fit_w_bb(data, w, t_tot, c, nuis, _fit_w_naive(data, w, t_tot, c, nuis))[0]
        true = dict(zip(names, yb))
    if not isinstance(true, dict) or set(true) != set(names):
        raise ToyError("true_yields must give a yield for every template")
    y_true = [_num(true[n], f"true_yields {n}", 0.0, 1e6) for n in names]
    k, b = len(names), len(data)
    eff = [[(w[j][i] / c[j][i]) if w[j][i] > 0 else 0.0 for i in range(b)] for j in range(k)]
    p = [[w[j][i] / t_tot[j] for i in range(b)] for j in range(k)]
    rng = random.Random(seed)
    res: dict[str, list[dict[str, list[Any]]]] = {kind: [{"fits": [], "pulls": []} for _ in range(k)] for kind in ("naive", "barlow_beeston")}
    skipped, failed = 0, {"naive": 0, "barlow_beeston": 0}
    for _ in _caps.timed_range(toys, "template_fit toys"):
        mt = [[c[j][i] * poisson_draw(rng, eff[j][i]) for i in range(b)] for j in range(k)]
        dt = [poisson_draw(rng, sum(y_true[j] * p[j][i] for j in range(k))) for i in range(b)]
        if any(sum(row) == 0 for row in mt) or sum(dt) == 0:
            skipped += 1
            continue
        # sum of squared weights = c * sumw: the toy MC keeps the nominal c, so sumw2 / sumw = c and T is unchanged
        wt = mt
        yn, _, cn, _, dn = naive = _fit_w_naive(dt, wt, t_tot, c, nuis)
        yb, _, cb, _, db = _fit_w_bb(dt, wt, t_tot, c, nuis, naive)
        # each fit is scored on the toys where it succeeded: a naive fit that is infeasible (data in a bin without MC)
        # must not remove the toy from the Barlow-Beeston sample, or the toys that need Barlow-Beeston most are dropped
        for kind, y, cv, dg in (("naive", yn, cn, dn), ("barlow_beeston", yb, cb, db)):
            if dg["outcome"] in FAILED_OUTCOMES:
                failed[kind] += 1
                continue
            for j in range(k):
                res[kind][j]["fits"].append(y[j])
                err = _yield_error(cv, j)
                if err is not None:
                    res[kind][j]["pulls"].append((y[j] - y_true[j]) / err)
    used = len(res["barlow_beeston"][0]["fits"])
    if used < 10:
        raise ToyError("too few usable toys; increase the MC sizes or the data")
    out: dict[str, dict[str, Any] | None] = {}
    for kind, rows in res.items():
        if not rows[0]["fits"]:
            out[kind] = None  # every fit of this kind failed
            continue
        out[kind] = {names[j]: {"bias": statistics.fmean(r["fits"]) - y_true[j], "spread": _std(r["fits"]),
                                "mean_pull": statistics.fmean(r["pulls"]) if r["pulls"] else None,
                                "pull_width_robust_mad": _mad_width(r["pulls"]),
                                "coverage_1sigma": (sum(abs(x) <= 1.0 for x in r["pulls"]) / len(r["pulls"])) if r["pulls"] else None}
                     for j, r in enumerate(rows)}
    warn = _toy_failure_warning(toys, used, failed["barlow_beeston"], skipped)
    return {"label": LABEL, "method": "weighted-MC fit toys with nuisances: naive versus full Barlow-Beeston", "bins": b,
            "templates": names, "nuisances": [d["name"] for d in nuis], "true_yields": dict(zip(names, y_true)),
            "toys_used": used, "toys_used_naive": len(res["naive"][0]["fits"]), "toys_skipped_empty": skipped, "toys_failed_fit": failed["barlow_beeston"], "toys_failed_fit_naive": failed["naive"], "seed": seed, "fits": out,
            **({"warnings": warn} if warn else {}),
            "note": ("toy MC is redrawn as scaled Poisson counts: the effective count of each bin and template is Poisson and "
                     "the scale c = sum w^2 / sum w is kept at its nominal value (so weight fluctuations inside a bin are not "
                     "simulated); data are drawn at the true yields with every nuisance at zero, so a pull width above 1 for "
                     "the fit with nuisances would indicate over-constraint rather than a missing systematic; the "
                     "robust MAD width is the one to read when a few toys have a near-singular Hessian")}


# ------------------------------------------- effective likelihood for weighted MC (MOD-1)
EFF_STIRLING_MIN = 10.0        # alpha from which ln Gamma differences use the Stirling series (no cancellation)
NET_WEIGHT_RULES = ("reject", "merge")
MIXED_SIGN_RULES = ("reject", "moment-match")
EMPTY_BIN_RULES = ("mean-weight", "merge")
MC_FLUCTUATIONS = ("scaled-poisson", "bootstrap")
MAX_MC_EVENTS = 200000         # event-level templates (bootstrap option): events summed over all templates
MAX_MC_BOOTSTRAP = 5000        # replicas of --mc-bootstrap (partition and combine beyond)


def _stirling_tail(x: float) -> float:
    x2 = x * x
    return (1.0 / 12.0 - (1.0 / 360.0 - (1.0 / 1260.0 - 1.0 / (1680.0 * x2)) / x2) / x2) / x


def _lgamma_ratio(alpha: float, k: float) -> float:
    """ln Gamma(alpha + k) - ln Gamma(alpha) for alpha > 0, k >= 0; the Stirling series from EFF_STIRLING_MIN on,
    so that a large alpha (nearly exact MC) loses no digits to cancellation (series error below 1e-12 there)."""
    if k == 0:
        return 0.0
    if alpha < EFF_STIRLING_MIN:
        return math.lgamma(alpha + k) - math.lgamma(alpha)
    return (alpha - 0.5) * math.log1p(k / alpha) + k * math.log(alpha + k) - k + _stirling_tail(alpha + k) - _stirling_tail(alpha)


def eff_bin_log_likelihood_ab(k: float, alpha: float, beta: float) -> float:
    """ln of beta^alpha Gamma(k + alpha) / ((1 + beta)^(k + alpha) Gamma(alpha)) (the k! of the data dropped)."""
    return _lgamma_ratio(alpha, k) - alpha * math.log1p(1.0 / beta) - k * math.log1p(beta)


def eff_bin_log_likelihood(k: float, mu: float, var: float) -> float:
    """Argueelles-Schneider-Yuan effective likelihood of a data count k (JHEP 06 (2019) 030, arXiv:1901.04645, eq.
    3.15): the Poisson mean is integrated over a gamma distribution with alpha = mu^2 / var + 1 and beta = mu / var,
    mu = sum w and var = sum w^2 of the MC in the bin (yield scale included). Needs mu > 0; var = 0 is the Poisson
    limit k ln mu - mu. The k! of the data is dropped, as in the other likelihoods of this module."""
    if not mu > 0.0:
        raise ToyError("the effective likelihood needs a positive MC expectation sum w in the bin")
    if var <= 0.0:
        return (k * math.log(mu) if k > 0 else 0.0) - mu
    return eff_bin_log_likelihood_ab(k, mu * mu / var + 1.0, mu / var)


def _classify(sw: float, s2: float, neg: float | None, signed: bool) -> str:
    """empty (no MC), positive, mixed (positive net from signed weights) or nonpositive (net sum w <= 0)."""
    if sw == 0.0 and s2 == 0.0:
        return "empty"
    if sw <= 0.0:
        return "nonpositive"
    if neg is not None:
        return "mixed" if neg > 0.0 else "positive"
    if signed or s2 > sw * sw * (1.0 + 1e-9):
        return "mixed"
    return "positive"


def _template_eff(nme: str, row, nb: int) -> dict:
    """One template of eff-fit: counts, {"sumw", "sumw2", "weights"?, "sumw_neg"?} or {"events": {"bin", "w"}}."""
    sw: list[float] | None   # the dict form reads sumw and sumw_neg from the row before checking them
    neg: list[float] | None
    if isinstance(row, list):
        if len(row) != nb:
            raise ToyError(f"template {nme} must list {nb} counts")
        sw = [_num(v, f"template {nme}", 0.0, 1e7) for v in row]
        return {"sumw": sw, "sumw2": list(sw), "neg": [0.0] * nb, "signed": False, "events": None}
    if not isinstance(row, dict):
        raise ToyError(f"template {nme} must list {nb} counts, give sumw and sumw2, or give events")
    if "events" in row:
        ev = row["events"]
        if not isinstance(ev, dict) or not isinstance(ev.get("bin"), list) or not isinstance(ev.get("w"), list) \
                or len(ev["bin"]) != len(ev["w"]) or not ev["bin"]:
            raise ToyError(f"template {nme}: events must give equal-length non-empty lists bin and w")
        bins, ws = [], []
        for b_, w_ in zip(ev["bin"], ev["w"]):
            if isinstance(b_, bool) or not isinstance(b_, int) or not 0 <= b_ < nb:
                raise ToyError(f"template {nme}: an event bin must be an integer 0 to {nb - 1}")
            bins.append(b_)
            ws.append(_num(w_, f"{nme} event weight", -1e6, 1e6))
        sw, s2, neg = [0.0] * nb, [0.0] * nb, [0.0] * nb
        for b_, w_ in zip(bins, ws):
            sw[b_] += w_
            s2[b_] += w_ * w_
            neg[b_] += -w_ if w_ < 0 else 0.0
        return {"sumw": sw, "sumw2": s2, "neg": neg, "signed": any(v < 0 for v in ws), "events": (bins, ws)}
    sw, sw2 = row.get("sumw"), row.get("sumw2")
    if not isinstance(sw, list) or not isinstance(sw2, list) or len(sw) != nb or len(sw2) != nb:
        raise ToyError(f"template {nme}: sumw and sumw2 must each list {nb} values")
    kind = row.get("weights", "positive")
    if kind not in ("positive", "signed"):
        raise ToyError(f"template {nme}: weights must be positive or signed")
    sw = [_num(v, f"{nme} sumw", -1e9, 1e9) for v in sw]
    sw2 = [_num(v, f"{nme} sumw2", 0.0, 1e12) for v in sw2]
    neg = row.get("sumw_neg")
    if neg is not None:
        if not isinstance(neg, list) or len(neg) != nb:
            raise ToyError(f"template {nme}: sumw_neg must list {nb} values (the absolute sum of negative weights)")
        neg = [_num(v, f"{nme} sumw_neg", 0.0, 1e9) for v in neg]
    for i, (a_, b_) in enumerate(zip(sw, sw2)):
        if b_ == 0.0 and a_ != 0.0:
            raise ToyError(f"template {nme}: bin {i} has sum w {a_:g} but sum w^2 0")
        if kind == "positive" and a_ < 0.0:
            raise ToyError(f"template {nme}: a negative sum of weights in bin {i}: declare \"weights\": \"signed\"")
    return {"sumw": sw, "sumw2": sw2, "neg": neg, "signed": kind == "signed", "events": None}


def _merge_groups(groups: list, flagged: list) -> list:
    """Merge each flagged group with its right neighbour (the left one for the last group)."""
    i = flagged[0]
    j = i + 1 if i + 1 < len(groups) else i - 1
    a, b = sorted((i, j))
    return groups[:a] + [groups[a] + groups[b]] + groups[b + 1:]


def _load_eff(doc) -> dict:
    """Input of eff-fit and eff-toys, with the declared rules for bins with net weight <= 0, mixed signs and no MC."""
    if not isinstance(doc, dict):
        raise ToyError("input must be a JSON object")
    counts, tmpl = doc.get("data"), doc.get("templates")
    if not isinstance(counts, list) or len(counts) < 2:
        raise ToyError(f"data must be a list of 2 to {MAX_BINS} bin counts")
    if not 2 <= len(counts) <= MAX_BINS:
        _caps.exceed("template_fit bins", len(counts), MAX_BINS, ToyError, f"data must be a list of 2 to {MAX_BINS} bin counts")
    counts = [_num(v, "data", 0.0, 1e6) for v in counts]
    nb = len(counts)
    if not isinstance(tmpl, dict) or not tmpl:
        raise ToyError(f"templates must map 1 to {MAX_TEMPLATES} names to histograms")
    if not 1 <= len(tmpl) <= MAX_TEMPLATES:
        _caps.exceed("template_fit templates", len(tmpl), MAX_TEMPLATES, ToyError,
                     f"templates must map 1 to {MAX_TEMPLATES} names to histograms")
    rules_in = doc.get("mc_rules", {})
    if not isinstance(rules_in, dict) or set(rules_in) - {"net_weight", "mixed_sign", "empty_bin"}:
        raise ToyError("mc_rules must be an object with optional net_weight, mixed_sign and empty_bin")
    rules = {"net_weight": rules_in.get("net_weight", "reject"), "mixed_sign": rules_in.get("mixed_sign", "reject"),
             "empty_bin": rules_in.get("empty_bin", "mean-weight")}
    for key, allowed in (("net_weight", NET_WEIGHT_RULES), ("mixed_sign", MIXED_SIGN_RULES), ("empty_bin", EMPTY_BIN_RULES)):
        if rules[key] not in allowed:
            raise ToyError(f"mc_rules {key} must be one of {', '.join(allowed)}")
    names = list(tmpl)
    parts = [_template_eff(nme, tmpl[nme], nb) for nme in names]
    if sum(len(p["events"][0]) for p in parts if p["events"]) > MAX_MC_EVENTS:
        raise ToyError(f"event-level templates hold more than {MAX_MC_EVENTS} events in all; give sumw and sumw2")
    t_tot = []
    mce = doc.get("mc_events", {})
    if not isinstance(mce, dict):
        raise ToyError("mc_events must map template names to the total generated weight")
    for nme, p in zip(names, parts):
        net = math.fsum(p["sumw"])
        if not net > 0.0:
            raise ToyError(f"template {nme} has no positive net sum of weights")
        v = _num(mce.get(nme, net), f"mc_events {nme}", 0.0, 1e9, strict_low=True)
        if v < net - 1e-9 * max(1.0, v):
            raise ToyError(f"mc_events {nme} is below the net sum of its template weights")
        t_tot.append(v)
    nuis = _load_nuisances(doc.get("nuisances", []), names, nb)
    groups = [[i] for i in range(nb)]

    def status_of(g):
        rows = []
        for p in parts:
            sw = math.fsum(p["sumw"][i] for i in g)
            s2 = math.fsum(p["sumw2"][i] for i in g)
            neg = None if p["neg"] is None else math.fsum(p["neg"][i] for i in g)
            rows.append(_classify(sw, s2, neg, p["signed"]))
        return rows

    while True:
        flagged = []
        for gi, g in enumerate(groups):
            st = status_of(g)
            if (rules["net_weight"] == "merge" and "nonpositive" in st) or \
                    (rules["empty_bin"] == "merge" and all(s == "empty" for s in st)):
                flagged.append(gi)
        if not flagged:
            break
        if len(groups) < 3:
            raise ToyError("merging bins with net weight <= 0 or without MC would leave fewer than 2 bins")
        groups = _merge_groups(groups, flagged)
    status = [status_of(g) for g in groups]
    agg = lambda arr: [math.fsum(arr[i] for i in g) for g in groups]  # noqa: E731
    w = [agg(p["sumw"]) for p in parts]
    s2 = [agg(p["sumw2"]) for p in parts]
    dmerged = agg(counts)
    for d in nuis:
        if d["kind"] == "shape":
            d["up"], d["down"] = agg(d["up"]), agg(d["down"])
    nonpos = [(names[j], gi) for gi, st in enumerate(status) for j, s in enumerate(st) if s == "nonpositive"]
    mixed = [(names[j], gi) for gi, st in enumerate(status) for j, s in enumerate(st) if s == "mixed"]
    empty = [gi for gi, st in enumerate(status) if all(s == "empty" for s in st)]
    neff = {}
    for nme, wj, sj in zip(names, w, s2):
        a_, b_ = math.fsum(wj), math.fsum(sj)
        neff[nme] = a_ * a_ / b_ if b_ > 0 else 0.0
    return {"names": names, "data": dmerged, "w": w, "s2": s2, "t_tot": t_tot, "nuis": nuis, "rules": rules,
            "groups": groups, "merged": [g for g in groups if len(g) > 1], "nonpositive": nonpos, "mixed": mixed,
            "empty": empty, "neff": neff, "parts": parts, "bins_input": nb}


def _load_nuisances(raw, names, nb):
    if not isinstance(raw, list):
        raise ToyError("nuisances must be a list of at most 8 entries")
    if len(raw) > 8:
        _caps.exceed("template_fit nuisances", len(raw), 8, ToyError, "nuisances must be a list of at most 8 entries")
    nuis = []
    for k_, d in enumerate(raw):
        if not isinstance(d, dict) or d.get("kind") not in ("shape", "norm") or d.get("template") not in names:
            raise ToyError(f"nuisance {k_}: kind must be shape or norm and template one of {names}")
        spec = {"kind": d["kind"], "j": names.index(d["template"]), "name": str(d.get("name", f"nuisance{k_}"))}
        if d["kind"] == "norm":
            spec["sigma"] = _num(d.get("sigma"), "sigma", 0.0, 0.9, strict_low=True)
        else:
            up, dn = d.get("up"), d.get("down")
            if not isinstance(up, list) or not isinstance(dn, list) or len(up) != nb or len(dn) != nb:
                raise ToyError(f"nuisance {k_}: up and down must list {nb} per-bin weight sums")
            spec["up"] = [_num(v, "up", -1e9, 1e9) for v in up]
            spec["down"] = [_num(v, "down", -1e9, 1e9) for v in dn]
        nuis.append(spec)
    return nuis


def _mean_weight(a, w, s2) -> float:
    """The effective mean weight sum w^2 / sum w of all MC, every template scaled by its yield per unit weight a_j:
    the weight of the zero events assumed in a bin without MC (mean-weight prescription)."""
    num = math.fsum(a[j] * a[j] * math.fsum(s2[j]) for j in range(len(a)))
    den = math.fsum(a[j] * math.fsum(w[j]) for j in range(len(a)))
    return num / den if den > 0 and num > 0 else 1.0


def _ll_eff(counts, w, s2, t_tot, nuis, x, empty=(), offset: bool = False):
    """Effective log-likelihood: x = yields then nuisance values. mu_i = sum_j a_j w_ij (+ shape shifts), var_i =
    sum_j a_j^2 sumw2_ij (held at nominal under shape nuisances), a_j = Y_j / T_j. Bins listed in `empty` (no MC in
    any template) use alpha = 1, beta = 1 / wbar (zero events of the effective mean weight wbar of the scaled MC).
    A bin with mu_i <= 0 at this parameter point is outside the model (NEG): never clipped."""
    k = len(w)
    y, th = x[:k], x[k:]
    if any(v <= 0 for v in y):
        return NEG
    a = [y[j] / t_tot[j] for j in range(k)]
    shift = [[0.0] * len(counts) for _ in range(k)]
    for val, dsp in zip(th, nuis):
        j = dsp["j"]
        if dsp["kind"] == "shape":
            for i in range(len(counts)):
                shift[j][i] += val * (dsp["up"][i] - w[j][i]) if val >= 0 else (-val) * (dsp["down"][i] - w[j][i])
        else:
            f = 1.0 + dsp["sigma"] * val
            if f <= 0:
                return NEG
            a[j] *= f
    total = -0.5 * sum(v * v for v in th)
    wbar: Any = _mean_weight(a, w, s2) if empty else None
    for i, n in enumerate(counts):
        if offset and n > 0:
            total -= n * math.log(n) - n
        if i in empty:
            total += eff_bin_log_likelihood_ab(n, 1.0, 1.0 / wbar)
            continue
        mu = math.fsum(a[j] * (w[j][i] + shift[j][i]) for j in range(k))
        if not mu > 0.0:
            return NEG
        var = math.fsum(a[j] * a[j] * s2[j][i] for j in range(k))
        try:
            total += eff_bin_log_likelihood(n, mu, var)
        except (OverflowError, ZeroDivisionError):   # a trial yield beyond about 1e150: refused, as in _ll_w
            return NEG
    return total


def _fit_eff_full(counts, w, s2, t_tot, nuis, empty=(), start=None, known=None):
    """(yields, nuisance values, yield covariance or None, ll, diagnostics) of the effective-likelihood fit."""
    k, nth = len(w), len(nuis)
    total = max(sum(counts), 1.0)
    x0 = list(start) if start else [total / k] * k
    neg = lambda x: -_ll_eff(counts, w, s2, t_tot, nuis, [max(v, 1e-9) for v in x] + [0.0] * nth, empty)  # noqa: E731
    i1, i2, i3 = {}, {}, {}
    x, _ = _nelder_mead(neg, x0, [0.3 * max(v, 1.0) for v in x0], info=i1)
    x, _ = _nelder_mead(neg, x, [0.05 * max(v, 1.0) for v in x], info=i2)
    y0 = [max(v, 1e-9) for v in x]
    full, infos = y0 + [0.0] * nth, [i1, i2]
    if nth:
        fneg = lambda z: -_ll_eff(counts, w, s2, t_tot, nuis, z, empty) if min(z[:k]) > 0 else 1e300  # noqa: E731
        full, _ = _joint_min(fneg, full, [max(abs(v), 1.0) for v in y0] + [1.0] * nth, k, i3)
        infos = [i3]
    top = lambda z: _ll_eff(counts, w, s2, t_tot, nuis, z, empty, True)  # noqa: E731
    ll = lambda z: _ll_eff(counts, w, s2, t_tot, nuis, z, empty)  # noqa: E731
    if known and _same_end(full[:k], ll(full), known):
        return None
    full, inv, unstable = _end_point(top, full, counts, [[v / t for v in row] for row, t in zip(w, t_tot)])
    cov = [row[:k] for row in inv[:k]] if inv is not None else None
    llv = ll(full)
    return full[:k], full[k:], cov, llv, _diagnostics(infos, llv, cov, full[:k], [], unstable)


def _naive_signed(counts, w, t_tot, nuis, start=None):
    """The naive comparison fit (templates exact): the wbb naive likelihood, which reads only the per-bin sums."""
    c = [[1.0] * len(counts) for _ in w]
    if start is None:
        return _fit_w_naive(counts, w, t_tot, c, nuis)
    return _fit_w_full(counts, w, t_tot, c, nuis, "naive", start)


def _bootstrap_scheme(seed: int):
    from core.stats import poisson_bootstrap as pb
    return pb, pb.normalize_scheme({"scope": "single-analysis", "seed": seed})


def _bootstrap_hashes(parts, seed: int):
    """Per template, the event hashes of the UNC-2 Poisson-bootstrap weight scheme (single-analysis, the running
    event index over all templates in input order as the key)."""
    pb, scheme = _bootstrap_scheme(seed)
    out, g = [], 0
    for p in parts:
        hs = []
        for _ in p["events"][0]:
            hs.append(pb.event_hash(scheme, [g]))
            g += 1
        out.append(hs)
    return pb, scheme, out


def _replica_templates(pb, parts, hashes, groups, r: int):
    """sum w and sum w^2 per (merged) bin of every template in Poisson-bootstrap replica r."""
    index = {i: gi for gi, g in enumerate(groups) for i in g}
    w, s2 = [], []
    for p, hs in zip(parts, hashes):
        sw, sq = [0.0] * len(groups), [0.0] * len(groups)
        for b_, w_, h in zip(p["events"][0], p["events"][1], hs):
            m = pb.poisson_weight(h, r)
            if m:
                sw[index[b_]] += m * w_
                sq[index[b_]] += m * w_ * w_
        w.append(sw)
        s2.append(sq)
    return w, s2


def _eff_report(inp: dict) -> dict:
    return {"rules": dict(inp["rules"]), "merged_bins": [[i + 1 for i in g] for g in inp["merged"]],
            "mixed_sign_bins": [{"template": t, "bin": gi + 1} for t, gi in inp["mixed"]],
            "nonpositive_bins": [{"template": t, "bin": gi + 1} for t, gi in inp["nonpositive"]],
            "empty_mc_bins": [gi + 1 for gi in inp["empty"]], "kish_effective_entries": inp["neff"]}


RULE_MESSAGES = {
    "net-weight-positive": ("bins with net sum of weights <= 0 in a template ({bins}): the effective likelihood needs "
                            "sum w > 0; declare mc_rules net_weight merge (merge with the neighbouring bin) or "
                            "rebin; such bins are never truncated to 0"),
    "positive-weights-per-bin": ("bins with mixed-sign weights ({bins}): the effective likelihood assumes positive "
                                 "weights; declare mc_rules mixed_sign moment-match (mu = sum w, sigma^2 = sum w^2, "
                                 "a declared method) or merge or rebin"),
}


def rule_violations(inp: dict) -> dict:
    """{condition id: message} for the bins the declared mc_rules leave outside the effective likelihood."""
    out = {}
    fmt = lambda rows: ", ".join(f"{t} bin {gi + 1}" for t, gi in rows)  # noqa: E731
    if inp["nonpositive"]:
        out["net-weight-positive"] = RULE_MESSAGES["net-weight-positive"].format(bins=fmt(inp["nonpositive"]))
    if inp["mixed"] and inp["rules"]["mixed_sign"] == "reject":
        out["positive-weights-per-bin"] = RULE_MESSAGES["positive-weights-per-bin"].format(bins=fmt(inp["mixed"]))
    return out


def eff_fit(doc: dict, mc_bootstrap: int = 0, seed: int | None = None) -> dict:
    """Weighted-MC template fit with the effective likelihood as the MC-statistics term, against the naive fit; with
    mc_bootstrap > 0 also the MC-statistical spread of the naive yields over Poisson-bootstrap replicas of the
    event-level templates (UNC-2 weight scheme). Bins are those after the declared mc_rules (merged bins numbered
    in the merged order). A bin the rules leave outside the model raises ToyError."""
    guard("core.stats.template_fit.eff_fit")
    inp = _load_eff(doc)
    bad = rule_violations(inp)
    if bad:
        raise ToyError("; ".join(f"{k}: {v}" for k, v in bad.items()))
    return eff_fit_loaded(inp, mc_bootstrap, seed)


def eff_fit_loaded(inp: dict, mc_bootstrap: int = 0, seed: int | None = None) -> dict:
    """eff_fit on an input already loaded by _load_eff and checked by rule_violations."""
    names, counts, w, s2, t_tot, nuis = inp["names"], inp["data"], inp["w"], inp["s2"], inp["t_tot"], inp["nuis"]
    result: dict[str, Any] = {"label": LABEL, "method": "weighted-MC extended Poisson fit: naive versus the "
                              "Argueelles-Schneider-Yuan effective likelihood", "bins": len(counts),
                              "bins_input": inp["bins_input"], "templates": names, "nuisances": [d["name"] for d in nuis],
                              "mc_handling": _eff_report(inp)}
    yn, thn, cn, _, dn = naive = _naive_signed(counts, w, t_tot, nuis)
    ye, the, ce, _, de = _fit_from_naive(
        lambda y, known: _fit_eff_full(counts, w, s2, t_tot, nuis, set(inp["empty"]), y, known), naive, max(sum(counts), 1.0))
    rn, re_ = _report(names, yn, cn, dn), _report(names, ye, ce, de)
    infl = {nme: (re_[nme]["error"] / rn[nme]["error"] if re_[nme]["error"] and rn[nme]["error"] else None) for nme in names}
    result.update({"naive": rn, "effective_likelihood": re_, "error_inflation_eff_over_naive": infl,
                   "nuisance_values_naive": dict(zip([d["name"] for d in nuis], thn)),
                   "nuisance_values_effective_likelihood": dict(zip([d["name"] for d in nuis], the)),
                   "note": ("the effective likelihood integrates each bin's Poisson mean over a gamma distribution "
                            "matched to the MC sum w and sum w^2 (alpha = mu^2/sigma^2 + 1, beta = mu/sigma^2), so "
                            "no per-bin nuisance is profiled; errors are from the numerical Hessian (symmetric, "
                            "unreliable near a boundary); shape nuisances shift sum w with sum w^2 held at nominal")})
    _overall(result, [de], dn)
    if mc_bootstrap:
        result["mc_bootstrap"] = _mc_bootstrap(inp, yn, cn, mc_bootstrap, seed)
    return result


def _mc_bootstrap(inp, yn, cn, replicas: int, seed: int | None) -> dict:
    if any(p["events"] is None for p in inp["parts"]):
        raise ToyError("--mc-bootstrap needs every template as events {\"bin\": [...], \"w\": [...]} (event level)")
    if seed is None:
        raise ToyError("--mc-bootstrap needs --seed (recorded)")
    if not 20 <= replicas <= MAX_MC_BOOTSTRAP:   # a replica-count cap: partition and combine, never lifted
        raise ToyError(f"--mc-bootstrap must be 20 to {MAX_MC_BOOTSTRAP} replicas")
    names, counts, t_tot, nuis = inp["names"], inp["data"], inp["t_tot"], inp["nuis"]
    pb, scheme, hashes = _bootstrap_hashes(inp["parts"], _seed(seed))
    vals, failed = [], 0
    for r in _caps.timed_range(replicas, "template_fit mc bootstrap"):
        wr, _ = _replica_templates(pb, inp["parts"], hashes, inp["groups"], r)
        if any(math.fsum(row) <= 0 for row in wr):
            failed += 1
            continue
        y, _, _, _, dg = _naive_signed(counts, wr, t_tot, nuis, yn)
        if dg["outcome"] in FAILED_OUTCOMES:
            failed += 1
            continue
        vals.append(y)
    if len(vals) < 10:
        raise ToyError("fewer than 10 bootstrap replicas gave a converged naive fit")
    out = {}
    for j, nme in enumerate(names):
        sd = _std([v[j] for v in vals])
        stat = _yield_error(cn, j)
        out[nme] = {"mc_statistical_error": sd, "data_statistical_error_naive": stat,
                    "combined_error": math.sqrt(sd * sd + stat * stat) if stat is not None else None}
    return {"method": "Poisson bootstrap of the MC events (core/stats/poisson_bootstrap.py weight scheme, "
                      "single-analysis scope), naive fit per replica with the data fixed", "replicas": replicas,
            "replicas_used": len(vals), "replicas_failed": failed, "seed": seed,
            "scheme_digest": pb.scheme_digest(scheme), "yields": out,
            "note": ("the spread of the naive yields over replicas estimates the MC-statistical error at fixed data; "
                     "combined_error adds it in quadrature to the naive (data-only) Hessian error; plug-in, "
                     "conditional on the simulated sample")}


def eff_toys(doc: dict, toys: int, seed: int, fluctuation: str = "scaled-poisson") -> dict:
    """Seeded toys of the effective-likelihood fit against the naive fit: the MC templates are redrawn (scaled
    Poisson per bin and template, or Poisson-bootstrap replicas of event-level templates) and the data drawn at the
    true yields from the supplied templates."""
    guard("core.stats.template_fit.eff_toys")
    inp = _load_eff(doc)
    bad = rule_violations(inp)
    if bad:
        raise ToyError("; ".join(f"{k}: {v}" for k, v in bad.items()))
    return eff_toys_loaded(inp, doc.get("true_yields"), toys, seed, fluctuation)


def eff_toys_loaded(inp: dict, true, toys: int, seed: int, fluctuation: str = "scaled-poisson") -> dict:
    """eff_toys on an input already loaded by _load_eff and checked by rule_violations."""
    if fluctuation not in MC_FLUCTUATIONS:
        raise ToyError(f"--mc-fluctuation must be one of {', '.join(MC_FLUCTUATIONS)}")
    names, counts, w, s2, t_tot, nuis = inp["names"], inp["data"], inp["w"], inp["s2"], inp["t_tot"], inp["nuis"]
    head = {"label": LABEL, "method": "weighted-MC fit toys: naive versus the effective likelihood", "bins": len(counts),
            "templates": names, "mc_handling": _eff_report(inp), "mc_fluctuation": fluctuation}
    toys, seed = _toys(toys, 20), _seed(seed)
    if true is None:
        true = dict(zip(names, _fit_from_naive(
            lambda y, known: _fit_eff_full(counts, w, s2, t_tot, nuis, set(inp["empty"]), y, known),
            _naive_signed(counts, w, t_tot, nuis), max(sum(counts), 1.0))[0]))
    if not isinstance(true, dict) or set(true) != set(names):
        raise ToyError("true_yields must give a yield for every template")
    y_true = [_num(true[n], f"true_yields {n}", 0.0, 1e6) for n in names]
    k, b = len(names), len(counts)
    p = [[w[j][i] / t_tot[j] for i in range(b)] for j in range(k)]
    if any(sum(y_true[j] * p[j][i] for j in range(k)) < 0 for i in range(b)):
        raise ToyError("the true expectation is negative in a bin")
    if fluctuation == "bootstrap":
        if any(pp["events"] is None for pp in inp["parts"]):
            raise ToyError("--mc-fluctuation bootstrap needs every template as events (event level)")
        pb, _, hashes = _bootstrap_hashes(inp["parts"], seed)
    rng = random.Random(seed)
    res: dict[str, list[dict[str, Any]]] = {kind: [{"fits": [], "pulls": [], "boundary": 0} for _ in range(k)]
                                            for kind in ("naive", "effective_likelihood")}
    skipped, failed = 0, {"naive": 0, "effective_likelihood": 0}
    for t in _caps.timed_range(toys, "template_fit toys"):
        if fluctuation == "bootstrap":
            wt, st = _replica_templates(pb, inp["parts"], hashes, inp["groups"], t)
        else:
            wt, st = [], []
            for j in range(k):
                rw, rs = [], []
                for i in range(b):
                    if w[j][i] > 0 and s2[j][i] > 0:
                        cj = s2[j][i] / w[j][i]
                        m_ = poisson_draw(rng, w[j][i] * w[j][i] / s2[j][i])
                        rw.append(cj * m_)
                        rs.append(cj * cj * m_)
                    else:
                        rw.append(0.0)
                        rs.append(0.0)
                wt.append(rw)
                st.append(rs)
        dt = [poisson_draw(rng, max(sum(y_true[j] * p[j][i] for j in range(k)), 0.0)) for i in range(b)]
        if any(math.fsum(row) <= 0 for row in wt) or sum(dt) == 0:
            skipped += 1
            continue
        empty_t = {i for i in range(b) if all(wt[j][i] == 0.0 and st[j][i] == 0.0 for j in range(k))}
        if any(wt[j][i] <= 0.0 and st[j][i] > 0.0 for j in range(k) for i in range(b)):
            skipped += 1      # a replica bin with net weight <= 0: outside the effective likelihood (never clipped)
            continue
        yn, _, cn, _, dn = naive = _naive_signed(dt, wt, t_tot, nuis)
        ye, _, ce, _, de = _fit_from_naive(
            lambda y, known, _dt=dt, _wt=wt, _st=st, _e=empty_t: _fit_eff_full(_dt, _wt, _st, t_tot, nuis, _e, y, known), naive,
            max(sum(dt), 1.0))
        for kind, y, cv, dg in (("naive", yn, cn, dn), ("effective_likelihood", ye, ce, de)):
            if dg["outcome"] in FAILED_OUTCOMES:
                failed[kind] += 1
                continue
            for j in range(k):
                res[kind][j]["fits"].append(y[j])
                if j in dg["boundary_yields"]:   # a yield on its bound has no Hessian error: counted, no pull
                    res[kind][j]["boundary"] += 1
                elif (err := _yield_error(cv, j)) is not None:
                    res[kind][j]["pulls"].append((y[j] - y_true[j]) / err)
    used = len(res["effective_likelihood"][0]["fits"])
    if used < 10:
        raise ToyError("too few usable toys; increase the MC sizes or the data")
    out: dict[str, dict[str, Any] | None] = {}
    for kind, rows in res.items():
        if not rows[0]["fits"]:
            out[kind] = None
            continue
        out[kind] = {names[j]: {"bias": statistics.fmean(r["fits"]) - y_true[j], "spread": _std(r["fits"]),
                                "mean_pull": statistics.fmean(r["pulls"]) if r["pulls"] else None,
                                "pull_width": _std(r["pulls"]) if len(r["pulls"]) > 1 else None,
                                "pull_width_robust_mad": _mad_width(r["pulls"]),
                                "coverage_1sigma": (sum(abs(x) <= 1.0 for x in r["pulls"]) / len(r["pulls"])) if r["pulls"] else None,
                                "boundary_fits": r["boundary"], "pulls_used": len(r["pulls"])}
                     for j, r in enumerate(rows)}
    warn = _toy_failure_warning(toys, used, failed["effective_likelihood"], skipped, "effective-likelihood",
                                "empty or with a bin of net weight <= 0")
    nb = {names[j]: r["boundary"] for j, r in enumerate(res["effective_likelihood"])}
    boundary = {"fits": nb, "fraction_max": max(nb.values()) / used,
                "limit": math.sqrt(COVERAGE_REF * (1.0 - COVERAGE_REF) / used)}
    return {**head, "true_yields": dict(zip(names, y_true)), "toys_used": used, "toys_skipped": skipped,
            "toys_failed_fit": failed["effective_likelihood"], "toys_failed_fit_naive": failed["naive"], "seed": seed,
            "fits": out, "boundary_fits_effective_likelihood": boundary, **({"warnings": warn} if warn else {}),
            "note": ("scaled-Poisson toys keep each bin's weight scale sum w^2 / sum w at nominal (weight fluctuations "
                     "inside a bin are not simulated); bootstrap toys reweight the supplied MC events with Poisson(1) "
                     "weights, so they are conditional on the simulated sample; data are drawn at the true yields "
                     "from the supplied templates with every nuisance at zero; toys with a bin of net weight <= 0 "
                     "after redrawing are skipped and counted; a yield on its bound (boundary_fits) has no Hessian "
                     "error and is left out of the pulls and the coverage (pulls_used counts the rest), so they are "
                     "conditional on not being at the boundary; boundary-fits warns when that is frequent")}


# --------------------------------------------------------------------------------- CLI
BB_INPUT_HELP = ('JSON file: {"data": [counts per bin], "templates": {NAME: [MC counts per bin]}, "mc_events"?: {NAME: M}, '
                 '"true_yields"?: {NAME: Y}} (module --help)')
EFF_INPUT_HELP = ('JSON file: as wbb-fit, a template as counts, {"sumw", "sumw2", "weights"?: "positive" | "signed", '
                  '"sumw_neg"?} or {"events": {"bin": [...], "w": [...]}}, optional "mc_rules": {"net_weight": "reject" | '
                  '"merge", "mixed_sign": "reject" | "moment-match", "empty_bin": "mean-weight" | "merge"} (module --help)')
WBB_INPUT_HELP = ('JSON file: as bb-fit, a template as counts or {"sumw": [...], "sumw2": [...]}, optional "nuisances": '
                  '[{"name", "kind": "shape" | "norm", "template", "up"/"down" | "sigma"}] (module --help)')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("bb-fit", help="naive versus Barlow-Beeston fit of the supplied data")
    a.add_argument("--input", required=True, help=BB_INPUT_HELP)
    b = sub.add_parser("bb-toys", help="seeded toys comparing the two fits")
    b.add_argument("--input", required=True, help=BB_INPUT_HELP)
    b.add_argument("--toys", type=int, default=200)
    b.add_argument("--seed", type=int, required=True, help="required: every toy study records its seed")
    c = sub.add_parser("wbb-fit", help="weighted-MC fit with nuisances: naive versus full Barlow-Beeston")
    c.add_argument("--input", required=True, help=WBB_INPUT_HELP)
    d = sub.add_parser("wbb-toys", help="seeded toys for the weighted-MC fit with nuisances")
    d.add_argument("--input", required=True, help=WBB_INPUT_HELP)
    d.add_argument("--toys", type=int, default=100)
    d.add_argument("--seed", type=int, required=True, help="required: every toy study records its seed")
    e = sub.add_parser("eff-fit", help="weighted-MC fit with the effective likelihood (Argueelles-Schneider-Yuan) "
                                       "versus the naive fit")
    e.add_argument("--input", required=True, help=EFF_INPUT_HELP)
    e.add_argument("--mc-bootstrap", type=int, default=0, help="Poisson-bootstrap replicas of event-level templates "
                                                               "for the MC-statistical error of the naive yields (0: none)")
    e.add_argument("--seed", type=int, default=None, help="seed of the bootstrap weight scheme (required with --mc-bootstrap)")
    f = sub.add_parser("eff-toys", help="seeded toys for the effective-likelihood fit")
    f.add_argument("--input", required=True, help=EFF_INPUT_HELP)
    f.add_argument("--toys", type=int, default=100)
    f.add_argument("--seed", type=int, required=True, help="required: every toy study records its seed")
    f.add_argument("--mc-fluctuation", choices=MC_FLUCTUATIONS, default="scaled-poisson",
                   help="how the toy MC templates are redrawn (bootstrap: event-level templates)")
    for sp in sub.choices.values():
        _caps.add_argument(sp)
    for name in EFF_OPERATIONS:
        applicability.add_argument(sub.choices[name])
    return parser


ENTRY = "core/stats/template_fit.py"  # the key of this module's declarations in the applicability table (MOD-1)
EFF_OPERATIONS = ("eff-fit", "eff-toys")


def _eff_applicability(args, doc) -> tuple:
    """Load the eff-fit / eff-toys input and evaluate the declared conditions that need no fit; returns (ctx, inp)."""
    ctx = applicability.Context(applicability.load(ENTRY, args.command),
                                applicability.read_options(args.applicability, ToyError), error=ToyError)
    inp = _load_eff(doc)
    bad = rule_violations(inp)
    rules = inp["rules"]
    ctx.check("net-weight-positive", "net-weight-positive" not in bad,
              evidence={"rule": rules["net_weight"], "merged_bins": [[i + 1 for i in g] for g in inp["merged"]],
                        "nonpositive_bins": len(inp["nonpositive"])}, message=bad.get("net-weight-positive"))
    ctx.check("positive-weights-per-bin", "positive-weights-per-bin" not in bad,
              evidence={"rule": rules["mixed_sign"], "mixed_sign_bins": len(inp["mixed"])},
              message=bad.get("positive-weights-per-bin"))
    ctx.check("mixed-sign-moment-match", not inp["mixed"],
              evidence={"rule": rules["mixed_sign"], "mixed_sign_bins": len(inp["mixed"])},
              message=(f"{len(inp['mixed'])} template bins with mixed-sign weights use the declared moment match "
                       "(mu = sum w, sigma^2 = sum w^2); the effective likelihood was derived and validated for "
                       "positive weights only"))
    ctx.check("empty-mc-bins", not inp["empty"],
              evidence={"rule": rules["empty_bin"], "bins": [gi + 1 for gi in inp["empty"]]},
              message=(f"bins {', '.join(str(gi + 1) for gi in inp['empty'])} have no MC in any template: the "
                       "mean-weight prescription (alpha = 1, beta = 1 / wbar: zero events of the scaled MC's effective "
                       "mean weight) keeps their likelihood finite; declare mc_rules empty_bin merge to merge them "
                       "instead"))
    small = min(inp["neff"].values())
    ctx.check("effective-mc-entries", small,
              message=(f"a template has {small:.3g} Kish effective entries (sum w)^2 / sum w^2, below the threshold: "
                       "the Hessian errors are unreliable there; check with eff-toys or more simulated events"))
    return ctx, inp


def _run_eff(args, doc) -> dict:
    ctx, inp = _eff_applicability(args, doc)
    if args.command == "eff-fit":
        result = eff_fit_loaded(inp, args.mc_bootstrap, args.seed)
        ctx.check("fit-converged", result["status"] != "failed",
                  evidence={"outcome": result["effective_likelihood"]["diagnostics"]["outcome"]})
    else:
        result = eff_toys_loaded(inp, doc.get("true_yields"), args.toys, args.seed, args.mc_fluctuation)
        lost = result["toys_failed_fit"] + result["toys_skipped"]
        bd = result["boundary_fits_effective_likelihood"]
        ctx.check("toy-failure-rate", not result.get("warnings"),
                  evidence={"lost": lost, "toys": args.toys, "boundary_fits": bd["fits"]},
                  message=(result.get("warnings") or [None])[0])
        ctx.check("boundary-fits", bd["fraction_max"] <= bd["limit"],
                  evidence={"boundary_fits": bd["fits"], "toys_used": result["toys_used"],
                            "fraction_max": bd["fraction_max"], "limit": bd["limit"]},
                  message=(f"a template's effective-likelihood yield sits on its bound in {bd['fraction_max']:.1%} of "
                           f"the used toys, more than the binomial standard error of a 1-sigma coverage "
                           f"({bd['limit']:.1%}): those fits have no Hessian error, so the pulls and the coverage "
                           "describe only the toys off the boundary (see boundary_fits and pulls_used)"))
        result.pop("warnings", None)   # the condition's warning replaces the module's own text
    result.setdefault("status", "ok")
    return ctx.finish(result)


@protected_main("core.stats.template_fit")
def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _caps.allow_outside(args.allow_outside_validated_range)
    try:
        try:
            doc = json.loads(Path(args.input).read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise ToyError(f"cannot read {args.input}: {exc}") from None
        if args.command in EFF_OPERATIONS:
            result = _run_eff(args, doc)
        elif args.command == "wbb-fit":
            result = wbb_fit(doc)
        elif args.command == "wbb-toys":
            result = wbb_toys(doc, args.toys, args.seed)
        else:
            result = bb_fit(doc) if args.command == "bb-fit" else bb_toys(doc, args.toys, args.seed)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
        return 3
    except ToyError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=2))
        return 2
    result.setdefault("status", "ok")  # the fits set ok or failed; toy studies report failed toys as a count
    result.update(_caps.report())
    print(json.dumps({**result, "trace": trace.provenance()}, indent=2))
    return {"failed": 1, "refused": 1, "incomplete": 3}.get(result["status"], 0)


if __name__ == "__main__":
    sys.exit(main())
