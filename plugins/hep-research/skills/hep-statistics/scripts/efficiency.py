#!/usr/bin/env python3
"""Efficiencies and ratios with their intervals, one tool on the statistics side (hep-statistics SEL-1).
Needs NumPy and SciPy. Built on pcl_efficiency_ratio.py (Clopper-Pearson, Beta credible, Fieller) and
core/stats/batch_means.py (conditional binomial ratio of Poisson rates); the topic reference is hep-measurement's
histograms-efficiencies.md.

interval           k of n unweighted: Wilson (default) or Jeffreys, each with the Brown-Cai-DasGupta (2001) boundary
                   modification (--no-boundary-modification to drop it), Clopper-Pearson (pointwise coverage >= cl), or
                   Wald (only on request, with a warning: erratic coverage, zero width at k = 0 or n). At k = 0 or n a
                   one-sided bound at level cl is reported beside the interval and labelled as a one-sided statement.
coverage           exact coverage of an interval method at n, by summation over the binomial distribution on the
                   pre-registered efficiency grid (or --efficiencies): mean, minimum and the one-sided criterion
                   mean >= cl - 0.02 [Proposal].
weighted           weighted events (--input JSON {"passed": [0/1 ...], "weights": [...]}): the binomial likelihood does not
                   hold. Default ess-clopper-pearson: the Clopper-Pearson form at (eps n, n) with n the smaller of the
                   Kish count W^2/sum w^2 and n_eff = eps(1 - eps)/Var, Var = [(1-eps)^2 S_pass + eps^2 S_fail]/W^2.
                   On request a Wilson or Jeffreys interval at (eps n_eff, n_eff), narrower and covering less with few
                   events of the rarer outcome, or the normal approximation. Signed or zero weights route to
                   weighted-bootstrap. Both warn when the Kish count of the passing or of the failing events is below 10
                   [Proposal]: the sample may then miss large weights, and no interval from it can show that.
                   With --max-weight W, the largest weight any event of the population can have (from the generator or the
                   weight formula, not from the sample), the method is gamma-max-weight, which allows for one unseen event
                   of weight W on either side. Studied at the levels 0.6827, 0.95, 0.97, 0.99 and 0.9973 (wider limits above 0.95); above
                   0.9973 the run is refused, with the numbers under not_used. At 0.95 one end alone can miss in up to
                   about 0.05 of the cases (twice the nominal 0.025). Without --max-weight every run of weighted and
                   weighted-bootstrap warns that classes missing from the sample are not covered.
weighted-bootstrap event-level Poisson bootstrap percentile interval (signed weights allowed; never clipped to [0, 1]).
turn-on            binomial maximum-likelihood fit of eps(x) = A Phi((x - mu)/sigma) to points {"x", "k", "n"}
                   (--input JSON {"points": [...]}), A fixed (--plateau, default 1) or free (--free-plateau); inverse
                   Fisher covariance; deviance goodness of fit (asymptotic p-value only when every expected count is
                   at least 5 [Proposal]). Opt-in extension (any of --shape, --with-falling-edge, --range,
                   --threshold-fraction, --shape-spread, --secondary-bins, --weighted-events; without them nothing
                   changes): eps(x) = A G((x - mu)/sigma) with G erf, logistic or Gompertz exp(-exp(-z)), times
                   1 - Phi((x - mu_high)/sigma_high) with a falling edge, 0 < A <= 1. With --range LOW HIGH also the
                   fitted curve as a table, the plateau value (maximum of the curve over that range, not A), the
                   threshold where the rising side reaches the fraction (default 0.99) of it with a profile-likelihood
                   interval, the inverse-Fisher interval labelled beside it, and with --shape-spread the largest
                   deviation of the logistic and Gompertz thresholds from the erf one, combined in quadrature per side.
                   With a free A on its bound 1, or less than 3 of its errors below it, amplitude_lower_limit gives the A
                   where the profile deviance is 1 higher (no fixed coverage), and a warning compares it with the error.
                   At most 10000 distinct x (1500 with a falling edge): fill more events into bins of x.
turn-on-chi2       the same model by a Neyman chi2 fit to the efficiency points; when any point has fewer than 10
                   [Proposal] passing or failing events it routes to turn-on (the binomial likelihood).
corrected-yield    N = sum_b n_b / eps_b and its variance: the counts (Poisson, or binomial with --count-model binomial)
                   plus the efficiencies' own uncertainty; events of one efficiency bin share eps_b, so their 1/eps
                   errors add linearly (n_b^2 Var eps_b), never as independent per-event terms (--input JSON
                   {"bins": [{"n_obs", "efficiency", "efficiency_sigma"} or {"n_obs", "pass", "total"}],
                   optional "efficiency_covariance", optional "events": [bin index per event]}).
ratio              R = mu_x / mu_y from Gaussian x, y with correlation rho: Fieller's confidence set (bounded,
                   complement or the whole line) and the delta method beside it; --overlap shared|subset with rho = 0
                   is refused (numerator and denominator from the same events are not independent).
poisson-ratio      ratio of two Poisson rates from counts n1, n2 and exposures, conditional on n1 + n2 (exact,
                   Clopper-Pearson on the binomial fraction).

Every operation checks its declared applicability conditions (contracts/tool_contracts/efficiency.json, through
core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives overrides,
declarations and evidence (skills/hep-statistics/references/applicability.md).

Usage: efficiency.py interval --k K --n N [--cl 0.6827 --method wilson|jeffreys|clopper-pearson|wald]
       efficiency.py coverage --n N [--cl 0.6827 --method ... --efficiencies E1,E2,...]
       efficiency.py weighted --input FILE [--cl --method ess-clopper-pearson|ess-wilson|ess-jeffreys|normal | --max-weight W]
                                 [--n-boot 2000 --seed 1]
       efficiency.py weighted-bootstrap --input FILE [--cl --n-boot 2000 --seed 1]
       efficiency.py turn-on --input FILE [--cl --plateau 1 | --free-plateau]
                     [--shape erf|logistic|gompertz --with-falling-edge --range LOW HIGH --threshold-fraction 0.99
                      --shape-spread --secondary-bins --weighted-events]
       efficiency.py turn-on-chi2 --input FILE [--cl --plateau 1 | --free-plateau]
       efficiency.py corrected-yield --input FILE [--count-model poisson|binomial]
       efficiency.py ratio --x X --sx SX --y Y --sy SY --overlap disjoint|shared|subset [--rho 0 --cl 0.6827]
       efficiency.py poisson-ratio --n1 N1 --n2 N2 [--exposure1 1 --exposure2 1 --cl 0.6827]
Exit codes: 0 ok; 1 refused or failed (an applicability condition); 2 bad input; 3 incomplete (applicability
declaration missing). Output JSON labelled [General method].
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
import importlib.util
import json
import math
import sys
from pathlib import Path

try:  # --help works without them; main() refuses to run without them
    import numpy as np
    from scipy import optimize, special, stats
except ImportError:  # pragma: no cover
    np = optimize = special = stats = None  # type: ignore[assignment]

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/efficiency.py"  # key of the declarations in the applicability table
DEFAULT_CL = 0.6827
COVERAGE_DELTA = 0.02  # [Proposal] one-sided tolerance of the mean-coverage criterion (spec SEL-1)
MAX_COVERAGE_N = 100000
# The pre-registered efficiency grid of the exact-coverage criterion (SEL-1, grid v1): 99 uniform points
# 0.01 ... 0.99, and 8 log-spaced points 1e-4 ... 10^-2.25 mirrored at 1 - eps.
_LOG = [10.0 ** (-4.0 + 0.25 * j) for j in range(8)]
COVERAGE_GRID = sorted([i / 100 for i in range(1, 100)] + _LOG + [1.0 - e for e in _LOG])
METHODS = ("wilson", "jeffreys", "clopper-pearson", "wald")
WEIGHTED_METHODS = ("ess-clopper-pearson", "ess-wilson", "ess-jeffreys", "normal")  # the first is the default
MAX_WEIGHT_METHOD = "gamma-max-weight"  # the method with a declared largest weight; only with --max-weight
MAX_WEIGHT_LEVEL = 0.9973  # no interval of that method above this level; the contract holds the same threshold
MAX_WEIGHT_LEVEL_PLAIN = 0.95  # above this level the limits of that method also use the shifted gamma


class EfficiencyError(ValueError):
    """Malformed or out-of-range input (exit 2)."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def _pcl():
    """The sibling pcl_efficiency_ratio.py (Clopper-Pearson, Beta credible, Fieller), loaded from this folder."""
    mod = sys.modules.get("pcl_efficiency_ratio")
    if mod is None:
        spec = importlib.util.spec_from_file_location("pcl_efficiency_ratio", Path(__file__).with_name("pcl_efficiency_ratio.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["pcl_efficiency_ratio"] = mod
        spec.loader.exec_module(mod)
    return mod


def _applicability():
    """core.stats.applicability, imported when first used (the plugin root is added only if the import needs it)."""
    try:
        from core.stats import applicability
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        from core.stats import applicability
    return applicability


def _context(operation: str, options: dict):
    ap = _applicability()
    return ap.Context(ap.load(ENTRY, operation), options, error=EfficiencyError)


def _cl(cl: float) -> float:
    if not (isinstance(cl, (int, float)) and 0 < cl < 1):
        raise EfficiencyError(f"--cl must lie in (0, 1), got {cl}")
    return float(cl)


def _counts(k, n) -> tuple[int, int]:
    if isinstance(k, bool) or isinstance(n, bool) or not (isinstance(k, int) and isinstance(n, int)):
        raise EfficiencyError("k and n must be integers")
    if n < 1 or not 0 <= k <= n:
        raise EfficiencyError(f"need n >= 1 and 0 <= k <= n, got k = {k}, n = {n}")
    return k, n


# ------------------------------------------------------------------------------------------------ intervals
def wilson_score(p: float, n: float, cl: float) -> tuple[float, float]:
    """The Wilson score interval at proportion p and (possibly real) size n."""
    z = float(stats.norm.ppf(0.5 + cl / 2))
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(max(p * (1 - p) / n + z * z / (4 * n * n), 0.0)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def wilson_x_star(n: int) -> int:
    """x* of the Brown-Cai-DasGupta modification: 2 for n <= 50, 3 for n >= 51 (DescTools BinomCI above n = 100)."""
    return 2 if n <= 50 else 3


def wilson(k: int, n: int, cl: float, modified: bool = True) -> tuple[float, float]:
    """Wilson interval; modified: lower bound min(Wilson's, chi2_{2x}(alpha)/(2n)) for x = 1 ... x* and upper bound
    max(Wilson's, 1 - chi2_{2(n-x)}(alpha)/(2n)) for x = n - 1 ... n - x* (alpha = 1 - cl, two-sided; the alpha
    quantile). When the two ranges overlap (n <= 2 x*), both apply, each to its own bound (as DescTools BinomCI).
    The min/max guard (hep-statistics SEL-1 step 8) keeps the modification from narrowing Wilson: Brown, Cai and
    DasGupta derived it for 95%; below about 85% CL the chi2 bound for x = 2, 3 lies inside Wilson's own and would
    lower coverage. At every CL >= 0.85 (n <= 1000) the guard never acts and the bounds are the literal rule's."""
    lo, hi = wilson_score(k / n, n, cl)
    if modified:
        alpha, xs = 1 - cl, wilson_x_star(n)
        if 1 <= k <= xs:
            lo = min(lo, float(stats.chi2.ppf(alpha, 2 * k)) / (2 * n))
        if n - xs <= k <= n - 1:
            hi = max(hi, 1 - float(stats.chi2.ppf(alpha, 2 * (n - k))) / (2 * n))
    return lo, hi


def jeffreys(k: int, n: int, cl: float, modified: bool = True) -> tuple[float, float]:
    """Jeffreys interval (Beta(k + 1/2, n - k + 1/2) quantiles, l(0) = 0, u(n) = 1); modified: u(0) = 1 - (alpha/2)^(1/n),
    l(n) = (alpha/2)^(1/n), l(1) = 0 and u(n - 1) = 1. Where they overlap (n <= 2), the x = 0 and x = n rules take
    precedence over the x = 1 and x = n - 1 rules. Every replacement widens the interval (l(1) = 0, u(n - 1) = 1, and
    the x = 0, n values are the Clopper-Pearson ends, outside Jeffreys'), so no min/max guard is needed."""
    alpha = 1 - cl
    lo = 0.0 if k == 0 else float(stats.beta.ppf(alpha / 2, k + 0.5, n - k + 0.5))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - alpha / 2, k + 0.5, n - k + 0.5))
    if modified:
        if k == 1:
            lo = 0.0
        if k == n - 1:
            hi = 1.0
        if k == 0:
            hi = 1 - (alpha / 2) ** (1 / n)
        if k == n:
            lo = (alpha / 2) ** (1 / n)
    return lo, hi


def wald(k: int, n: int, cl: float) -> tuple[float, float]:
    """p +- z sqrt(p(1 - p)/n), not clipped (it can leave [0, 1]; its width is 0 at k = 0 or n)."""
    z = float(stats.norm.ppf(0.5 + cl / 2))
    p = k / n
    h = z * math.sqrt(p * (1 - p) / n)
    return p - h, p + h


def interval_of(method: str, k: int, n: int, cl: float, modified: bool = True) -> tuple[float, float]:
    if method == "wilson":
        return wilson(k, n, cl, modified)
    if method == "jeffreys":
        return jeffreys(k, n, cl, modified)
    if method == "clopper-pearson":
        return _pcl().clopper_pearson(k, n, cl)
    if method == "wald":
        return wald(k, n, cl)
    raise EfficiencyError(f"unknown method {method!r}; one of {', '.join(METHODS)}")


def one_sided(k: int, n: int, cl: float) -> dict | None:
    """At k = 0 the upper bound 1 - (1 - cl)^(1/n), at k = n the lower bound (1 - cl)^(1/n): one-sided statements at
    level cl, reported beside the two-sided interval and never in its place."""
    if k == 0:
        return {"kind": "upper", "bound": 1 - (1 - cl) ** (1 / n), "level": cl, "statement": "one-sided"}
    if k == n:
        return {"kind": "lower", "bound": (1 - cl) ** (1 / n), "level": cl, "statement": "one-sided"}
    return None


def interval(k: int, n: int, cl: float = DEFAULT_CL, method: str = "wilson", modified: bool = True) -> dict:
    k, n = _counts(k, n)
    cl = _cl(cl)
    lo, hi = interval_of(method, k, n, cl, modified)
    applies = method in ("wilson", "jeffreys")
    out = {"label": LABEL, "k": k, "n": n, "cl": cl, "estimate": k / n, "method": method, "interval": [lo, hi],
           "boundary_modification": (modified if applies else None),
           "kind": ("confidence interval, pointwise coverage >= cl" if method == "clopper-pearson" else
                    "approximate confidence interval (mean coverage near cl; pointwise dips)"),
           "comparison": {m: list(interval_of(m, k, n, cl, True)) for m in ("wilson", "jeffreys", "clopper-pearson")}}
    if method == "jeffreys":
        out["kind"] = "Jeffreys interval (equal-tailed Beta posterior quantiles, used as a confidence interval)"
    if method == "wald":
        out["kind"] = "Wald interval (normal approximation, not clipped)"
    bound = one_sided(k, n, cl)
    if bound is not None:
        out["one_sided"] = bound
    return out


def coverage_rows(method: str, n: int, cl: float, grid, modified: bool = True) -> list[float]:
    """Exact coverage at each efficiency of grid: sum over k of Bin(k; n, eps) for intervals containing eps."""
    ivs = np.array([interval_of(method, k, n, cl, modified) for k in range(n + 1)])
    ks = np.arange(n + 1)
    out = []
    for e in grid:
        p = stats.binom.pmf(ks, n, e)
        inside = (ivs[:, 0] <= e) & (e <= ivs[:, 1])
        out.append(float(p[inside].sum()))
    return out


def coverage(n: int, cl: float = DEFAULT_CL, method: str = "wilson", grid=None, modified: bool = True) -> dict:
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise EfficiencyError(f"n must be an integer >= 1, got {n}")
    cl = _cl(cl)
    if method not in METHODS:
        raise EfficiencyError(f"unknown method {method!r}; one of {', '.join(METHODS)}")
    pre = grid is None
    grid = list(COVERAGE_GRID if grid is None else grid)
    if not grid or any(not (isinstance(e, (int, float)) and 0 < e < 1) for e in grid):
        raise EfficiencyError("every efficiency of the grid must lie in (0, 1)")
    cov = coverage_rows(method, n, cl, grid, modified)
    mean = sum(cov) / len(cov)
    i = min(range(len(cov)), key=cov.__getitem__)
    return {"label": LABEL, "n": n, "cl": cl, "method": method,
            "boundary_modification": modified if method in ("wilson", "jeffreys") else None,
            "grid": "pre-registered SEL-1 grid v1 (99 uniform, 8 + 8 log-spaced to 1e-4 and 1 - 1e-4)" if pre else "user",
            "points": len(grid), "mean_coverage": mean, "min_coverage": cov[i], "min_at": grid[i],
            "criterion": {"rule": "mean coverage >= cl - delta (one-sided)", "delta": COVERAGE_DELTA, "proposal": True,
                          "met": mean >= cl - COVERAGE_DELTA},
            "rows": [{"efficiency": e, "coverage": c} for e, c in zip(grid, cov)],
            "computation": "exact summation over the binomial distribution (no toys)"}


# ------------------------------------------------------------------------------------------- weighted events
def _weighted_input(doc) -> tuple["np.ndarray", "np.ndarray"]:
    if not isinstance(doc, dict) or not isinstance(doc.get("passed"), list) or not isinstance(doc.get("weights"), list):
        raise EfficiencyError("the input is a JSON object with lists passed (0 or 1 per event) and weights")
    passed, weights = doc["passed"], doc["weights"]
    if not passed or len(passed) != len(weights):
        raise EfficiencyError("passed and weights need one entry per event (at least one)")
    if any(isinstance(p, bool) or p not in (0, 1) for p in passed):
        raise EfficiencyError("passed holds 0 or 1 per event")
    if any(isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w) for w in weights):
        raise EfficiencyError("weights must be finite numbers")
    p = np.asarray(passed, dtype=bool)
    w = np.asarray(weights, dtype=float)
    if not w.sum() > 0:
        raise EfficiencyError("the total weight must be positive")
    return p, w


def weighted_summary(p, w) -> dict:
    tot, wp = float(w.sum()), float(w[p].sum())
    eps = wp / tot
    s_pass, s_fail = float(np.sum(w[p] ** 2)), float(np.sum(w[~p] ** 2))
    var = ((1 - eps) ** 2 * s_pass + eps ** 2 * s_fail) / tot ** 2
    kish = tot ** 2 / (s_pass + s_fail)
    n_eff = eps * (1 - eps) / var if 0 < eps < 1 and var > 0 else kish
    outcome_kish = [float(w[at].sum()) ** 2 / s2 if s2 > 0 else 0.0 for at, s2 in ((p, s_pass), (~p, s_fail))]
    return {"events": int(p.size), "sum_w": tot, "sum_w_pass": wp, "sum_w2_pass": s_pass, "sum_w2_fail": s_fail,
            "estimate": eps, "sigma_normal": math.sqrt(max(var, 0.0)), "n_eff": n_eff, "n_eff_kish": kish,
            "n_eff_kish_pass": outcome_kish[0], "n_eff_kish_fail": outcome_kish[1],
            "n_eff_definition": ("eps(1 - eps)/Var (variance-matching)" if 0 < eps < 1 and var > 0 else
                                 "Kish (sum w)^2/sum w^2 (eps at 0 or 1)"),
            "all_weights_positive": bool(np.all(w > 0))}


def _gamma_of(w, unit: float) -> tuple[float, float]:
    """Mean sum(w)/unit and shape (sum w)^2 / sum w^2 of the gamma of a weight sum; the shape does not depend on the unit, so
    it is taken in units of the largest weight, where no square underflows to a zero sum."""
    if not w.size:
        return 0.0, 0.0
    r = w / w.max()
    return float(r.sum()) * (float(w.max()) / unit), float(r.sum()) ** 2 / float(np.sum(r ** 2))


def _gamma_share_low(y1, shape1, y2, shape2, tail: float) -> float:
    """Quantile `tail` of G1/(G1 + G2) for independent gammas with means y and these shapes (G1/G2 is a scaled F)."""
    if y1 <= 0:
        return 0.0
    ratio = y1 / y2 * float(stats.f.ppf(tail, 2 * shape1, 2 * shape2))
    return ratio / (1 + ratio)


def _gamma_nodes(shape: float):
    """Quantiles of a gamma of unit scale at equal steps of the normal quantile, with their probabilities (trapezoid rule)."""
    z = np.arange(-68, 69) * 0.125
    x = np.where(z < 0, special.gammaincinv(shape, special.ndtr(z)), special.gammainccinv(shape, special.ndtr(-z)))
    return x, 0.125 * np.exp(-z ** 2 / 2) / math.sqrt(2 * math.pi)


def _shifted_below(shape1: float, shift: float, b: float):
    """The function r -> P(G1 <= r (shift + G2)), G1 a gamma of mean 1 and shape shape1, G2 a gamma of shape b and scale 1. The
    integral runs over the relatively narrower of the two, so that the other's probability is a smooth function."""
    if 1 / shape1 < b / (shift + b) ** 2:
        x, q = _gamma_nodes(shape1)
        return lambda r: float(q @ special.gammaincc(b, np.maximum(x / shape1 / r - shift, 0.0)))
    x, q = _gamma_nodes(b)
    return lambda r: float(q @ special.gammainc(shape1, shape1 * r * (shift + x)))


def _shifted_share_low(y1, shape1, y2, v2, tail: float, start: float) -> float:
    """Quantile `tail` of G1/(G1 + B): G1 a gamma of mean y1, B = y2 - v2 + Gamma(v2 + 1), which has mean y2 + 1 and variance
    v2 + 1. All in units of the declared largest weight, so v2 <= y2. start: the quantile with a plain gamma for B."""
    if start <= 0:
        return 0.0
    below = _shifted_below(shape1, max(y2 - v2, 0.0), v2 + 1)
    low = high = math.log(start / (1 - start)) - math.log(y1)
    while below(math.exp(low)) > tail:
        low -= 0.5
    while below(math.exp(high)) < tail:
        high += 0.5
    root = low if low == high else optimize.brentq(lambda t: below(math.exp(t)) - tail, low, high, xtol=1e-13, rtol=1e-14)
    ratio = y1 * math.exp(root)
    return ratio / (1 + ratio)


def _max_weight_low(y1, shape1, y2, v2, tail: float, shifted: bool) -> float:
    """Lower limit of the share of weight sum 1 (mean y1, shape1) against weight sum 2 (mean y2, variance v2) with one more
    event of the largest weight, in units of that weight."""
    plain = _gamma_share_low(y1, shape1, y2 + 1, (y2 + 1) ** 2 / (v2 + 1), tail)
    if not shifted or y2 - v2 <= 1e-12 * y2:  # all weights of sum 2 are the largest one: both forms are the same
        return plain
    return min(plain, _shifted_share_low(y1, shape1, y2, v2, tail, plain))


def gamma_max_weight(p, w, cl: float, max_weight: float, shifted: bool | None = None) -> tuple[float, float]:
    """Interval with a declared largest weight W. The passing and failing weight sums get the gamma limits of Fay and Feuer
    (Stat. Med. 16 (1997) 791, Eq. 11): mean y and variance v for the lower limit, y + W and v + W^2 for the upper one.
    Each end of the efficiency combines the lower gamma of one sum with the upper gamma of the other (melding, Fay and
    Hunsberger, arXiv:1904.05416, section 7). With all weights equal to W this is Clopper-Pearson. No proof of
    coverage is known for unequal weights. Studied at the levels 0.6827 and 0.95, and in a second study
    at 0.97, 0.99 and 0.9973; nothing is known above 0.9973. Above 0.95 the plain limits cover less than their level (0.9954 at 0.9973 for 3000 events of weight 1 and on average 5 of weight 100). At 0.95 one end alone can miss in up
    to about 0.05 of the cases, twice the nominal 0.025: 0.0445 with 1e6 events (two-sided coverage 0.955), 0.049 with 1e8
    (0.951). The two-sided coverage falls slightly below 0.95 with 1e7 events or more (lowest found 0.949, 0.946 with 1e10).
    Above 0.95 the sum that pulls an end outwards is also taken as y - v/W + W Gamma(v/W^2 + 1), which has the same mean and
    variance and the longer tail of a Poisson number of events of weight W, and the wider limit is used. This step is ours,
    without a published source or proof. Its study (30 to 1e8 events) found no point below the level, two-sided or for one end
    alone. shifted: True or False forces this step on or off (for studies)."""
    if isinstance(max_weight, bool) or not isinstance(max_weight, (int, float)) or not (math.isfinite(max_weight) and max_weight > 0):
        raise EfficiencyError(f"--max-weight must be a positive finite number, got {max_weight}")
    if not np.all(w > 0):
        raise EfficiencyError("--max-weight needs positive weights: leave out events of weight zero; signed weights have no such interval")
    if w.max() > max_weight:
        raise EfficiencyError(f"--max-weight {max_weight} is below the largest weight in the sample, {float(w.max())}")
    y_pass, shape_pass, y_fail, shape_fail = *_gamma_of(w[p], max_weight), *_gamma_of(w[~p], max_weight)
    v_pass, v_fail = (y ** 2 / shape if y > 0 else 0.0 for y, shape in ((y_pass, shape_pass), (y_fail, shape_fail)))
    if shifted is None:
        shifted = cl > MAX_WEIGHT_LEVEL_PLAIN
    tail = (1 - cl) / 2
    return (_max_weight_low(y_pass, shape_pass, y_fail, v_fail, tail, shifted),
            1 - _max_weight_low(y_fail, shape_fail, y_pass, v_pass, tail, shifted))


def weighted(p, w, cl: float = DEFAULT_CL, method: str | None = None, max_weight: float | None = None) -> dict:
    cl = _cl(cl)
    if max_weight is not None and method not in (None, MAX_WEIGHT_METHOD):
        raise EfficiencyError(f"--max-weight has its own method, {MAX_WEIGHT_METHOD}; {method} does not use it")
    if method is None:
        method = WEIGHTED_METHODS[0] if max_weight is None else MAX_WEIGHT_METHOD
    if method == MAX_WEIGHT_METHOD:
        if max_weight is None:
            raise EfficiencyError(f"{MAX_WEIGHT_METHOD} needs --max-weight, the largest weight an event can have")
        ends = list(gamma_max_weight(p, w, cl, max_weight))
        usable = cl <= MAX_WEIGHT_LEVEL
        given = {"interval": ends} if usable else {"interval": None, "not_used": {
            "interval": ends, "reason": f"no interval is given above the level {MAX_WEIGHT_LEVEL}: the coverage was not studied there"}}
        one_end = ("At 0.95 one end alone can miss in up to about 0.05 of the cases (twice the nominal 0.025), so do not quote one end as "
                   "a limit" if cl <= MAX_WEIGHT_LEVEL_PLAIN else
                   "At 0.97, 0.99 and 0.9973 each end alone missed no more often than (1 - level)/2 in the study")
        return {"label": LABEL, "cl": cl, **weighted_summary(p, w), "method": method, "n_eff_used": None, **given,
                "max_weight": {"declared": float(max_weight), "largest_in_sample": float(w.max())}, "binomial_likelihood": False,
                "method_note": "gamma limits of the passing and failing weight sums, one unseen event of the declared largest "
                               "weight added to the sum that pulls each end outwards; valid only if no event can weigh more. "
                               "Studied at the levels 0.6827, 0.95, 0.97, 0.99 and 0.9973 with synthetic events; no proof of coverage. " + one_end}
    s = weighted_summary(p, w)
    eps, n_eff = s["estimate"], s["n_eff"]
    n_used = n_eff
    if method == "ess-clopper-pearson":
        if not 0 <= eps <= 1:
            raise EfficiencyError("ess-clopper-pearson needs an estimate in [0, 1]; use weighted-bootstrap for signed weights")
        n_used = min(n_eff, s["n_eff_kish"])
        a, k_eff = 1 - cl, eps * n_used
        lo = 0.0 if eps <= 0 else float(stats.beta.ppf(a / 2, k_eff, n_used - k_eff + 1))
        hi = 1.0 if eps >= 1 else float(stats.beta.ppf(1 - a / 2, k_eff + 1, n_used - k_eff))
    elif method == "ess-wilson":
        lo, hi = wilson_score(eps, n_eff, cl)
    elif method == "ess-jeffreys":
        a = 1 - cl
        k_eff = eps * n_eff
        lo = 0.0 if eps <= 0 else float(stats.beta.ppf(a / 2, k_eff + 0.5, n_eff - k_eff + 0.5))
        hi = 1.0 if eps >= 1 else float(stats.beta.ppf(1 - a / 2, k_eff + 0.5, n_eff - k_eff + 0.5))
    elif method == "normal":
        z = float(stats.norm.ppf(0.5 + cl / 2))
        lo, hi = eps - z * s["sigma_normal"], eps + z * s["sigma_normal"]
    else:
        raise EfficiencyError(f"unknown method {method!r}; one of {', '.join(WEIGHTED_METHODS)}")
    return {"label": LABEL, "cl": cl, **s, "method": method, "n_eff_used": None if method == "normal" else n_used,
            "interval": [lo, hi], "binomial_likelihood": False,
            "method_note": {"ess-clopper-pearson": "Clopper-Pearson form at the effective counts (eps n, n), n the smaller of "
                                                   "n_eff and n_eff_kish; wider than ess-wilson",
                            "ess-wilson": "Wilson score interval at the effective counts (eps n_eff, n_eff)",
                            "ess-jeffreys": "Beta(eps n_eff + 1/2, (1 - eps) n_eff + 1/2) quantiles at the effective counts",
                            "normal": "eps +- z sigma, first-order variance of a weighted ratio (not clipped)"}[method]}


def weighted_bootstrap(p, w, cl: float = DEFAULT_CL, n_boot: int = 2000, seed: int = 1) -> dict:
    cl = _cl(cl)
    if isinstance(n_boot, bool) or not isinstance(n_boot, int) or n_boot < 100:
        raise EfficiencyError(f"--n-boot must be an integer >= 100, got {n_boot}")
    rng = np.random.default_rng(seed)
    wp = np.where(p, w, 0.0)
    reps = []
    nonpositive = 0
    for start in range(0, n_boot, 200):
        m = rng.poisson(1.0, size=(min(200, n_boot - start), p.size))
        den = m @ w
        num = m @ wp
        ok = den > 0  # a replicate with total weight <= 0 has no efficiency: counted and left out
        nonpositive += int(np.count_nonzero(~ok))
        reps.extend((num[ok] / den[ok]).tolist())
    if len(reps) < n_boot // 2:
        raise EfficiencyError("most bootstrap replicates have total weight <= 0: the efficiency is not defined")
    r = np.asarray(reps)
    a = 1 - cl
    s = weighted_summary(p, w)
    lo, hi = float(np.quantile(r, a / 2)), float(np.quantile(r, 1 - a / 2))
    return {"label": LABEL, "cl": cl, **s, "method": "poisson-bootstrap-percentile", "interval": [lo, hi],
            "bootstrap": {"replicates": n_boot, "used": int(r.size), "nonpositive_total_weight": nonpositive,
                          "nonpositive_fraction": nonpositive / n_boot, "seed": seed,
                          "standard_error": float(r.std(ddof=1))},
            "binomial_likelihood": False,
            "method_note": "event-level Poisson(1) bootstrap, percentile interval; not clipped to [0, 1] (signed weights)"}


# ------------------------------------------------------------------------------------------------- turn-on
class _ShortScan(EfficiencyError):
    """Too few or too many points: bad input for one scan (exit 2), a failed fit for one of several secondary bins."""


def _points(doc) -> tuple[list[float], list[int], list[int]]:
    if not isinstance(doc, dict) or not isinstance(doc.get("points"), list) or len(doc["points"]) < 3:
        short = isinstance(doc, dict) and isinstance(doc.get("points"), list)
        raise (_ShortScan if short else EfficiencyError)("the input is a JSON object with a list points of at least 3 {x, k, n}")
    xs, ks, ns = [], [], []
    for pt in doc["points"]:
        if not isinstance(pt, dict):
            raise EfficiencyError("each point is an object {x, k, n}")
        x, k, n = pt.get("x"), pt.get("k"), pt.get("n")
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise EfficiencyError("x must be a finite number")
        _counts(k, n)
        xs.append(float(x)), ks.append(k), ns.append(n)
    if len(set(xs)) < 3:
        raise _ShortScan("at least 3 distinct x are needed")
    order = sorted(range(len(xs)), key=xs.__getitem__)
    return [xs[i] for i in order], [ks[i] for i in order], [ns[i] for i in order]


def _model(x, mu, sigma, plateau):
    return plateau * stats.norm.cdf((np.asarray(x) - mu) / sigma)


def _grad(x, mu, sigma, plateau, free):
    zz = (np.asarray(x) - mu) / sigma
    phi = stats.norm.pdf(zz)
    cols = [-plateau * phi / sigma, -plateau * phi * zz / sigma]
    if free:
        cols.append(stats.norm.cdf(zz))
    return np.stack(cols, axis=1)


def _start(xs, ks, ns, plateau):
    frac = [k / n / plateau for k, n in zip(ks, ns)]
    if not (min(frac) <= 0.5 <= max(frac) and min(frac) < max(frac)):
        return None
    mu0 = next((xs[i] + (0.5 - frac[i]) * (xs[i + 1] - xs[i]) / (frac[i + 1] - frac[i])
                for i in range(len(xs) - 1) if frac[i] <= 0.5 <= frac[i + 1] and frac[i + 1] > frac[i]),
               xs[min(range(len(xs)), key=lambda i: abs(frac[i] - 0.5))])
    lo = [x for x, f in zip(xs, frac) if f <= 0.16]
    hi = [x for x, f in zip(xs, frac) if f >= 0.84]
    span = xs[-1] - xs[0]
    s0 = (min(hi) - max(lo)) / 2 if lo and hi and min(hi) > max(lo) else span / 10
    return mu0, max(s0, span * 1e-3)


def _unpack(u, free, plateau):
    mu, sigma = u[0], math.exp(u[1])
    a = 1 / (1 + math.exp(-u[2])) if free else plateau
    return mu, sigma, a


def turn_on(xs, ks, ns, cl: float = DEFAULT_CL, plateau: float = 1.0, free: bool = False, method: str = "binomial") -> dict:
    """Fit of eps(x) = A Phi((x - mu)/sigma); method binomial (likelihood) or chi2 (Neyman, efficiency points)."""
    cl = _cl(cl)
    if not (0 < plateau <= 1):
        raise EfficiencyError(f"--plateau must lie in (0, 1], got {plateau}")
    start = _start(xs, ks, ns, plateau if not free else max(k / n for k, n in zip(ks, ns)) or 1.0)
    out = {"label": LABEL, "model": "eps(x) = A Phi((x - mu)/sigma)", "points": len(xs), "cl": cl,
           "plateau": "free" if free else plateau, "scan_crosses_midpoint": start is not None}
    if start is None:
        return out
    k, n, x = np.asarray(ks, float), np.asarray(ns, float), np.asarray(xs, float)
    phat = k / n
    if method == "chi2":
        var = phat * (1 - phat) / n
        if np.any(var <= 0):
            raise EfficiencyError("a point with k = 0 or k = n has zero Neyman variance: the chi2 fit is undefined there "
                                  "(use turn-on, the binomial likelihood)")

    def objective(u):
        mu, sigma, a = _unpack(u, free, plateau)
        e = np.clip(_model(x, mu, sigma, a), 1e-15, 1 - 1e-15)
        if method == "chi2":
            return float(np.sum((phat - e) ** 2 / var))
        return float(-np.sum(k * np.log(e) + (n - k) * np.log(1 - e)))

    a0 = max(min(max(phat) if free else plateau, 1 - 1e-6), 1e-6)
    u0 = [start[0], math.log(start[1])] + ([math.log(a0 / (1 - a0))] if free else [])
    res = optimize.minimize(objective, u0, method="Nelder-Mead",
                            options={"xatol": 1e-10, "fatol": 1e-12, "maxiter": 20000, "maxfev": 40000})
    res2 = optimize.minimize(objective, res.x, method="BFGS", options={"gtol": 1e-9})
    best = res2 if res2.fun <= res.fun else res
    mu, sigma, a = _unpack(best.x, free, plateau)
    theta = [mu, sigma, a] if free else [mu, sigma, plateau]
    e = np.clip(_model(x, mu, sigma, a), 1e-15, 1 - 1e-15)
    g = _grad(x, mu, sigma, a, free)
    if method == "chi2":
        info = (g / var[:, None]).T @ g
        score = (g * ((phat - e) / var)[:, None]).sum(axis=0)
    else:
        info = (g * (n / (e * (1 - e)))[:, None]).T @ g
        score = (g * ((k - n * e) / (e * (1 - e)))[:, None]).sum(axis=0)
    names = ["mu", "sigma"] + (["plateau"] if free else [])
    try:
        cov = np.linalg.inv(info)
        ok_cov = bool(np.all(np.isfinite(cov)) and np.all(np.diag(cov) > 0))
    except np.linalg.LinAlgError:
        cov, ok_cov = None, False
    norm_score = float(np.max(np.abs(score) / np.sqrt(np.maximum(np.diag(info), 1e-300)))) if ok_cov else math.inf
    converged = bool(ok_cov and math.isfinite(best.fun) and norm_score < 1e-3 and sigma > 0)
    z = float(stats.norm.ppf(0.5 + cl / 2))
    params = {nm: {"value": float(v), "sigma": (float(math.sqrt(cov[i, i])) if ok_cov else None),
                   "interval": ([float(v - z * math.sqrt(cov[i, i])), float(v + z * math.sqrt(cov[i, i]))] if ok_cov else None)}
              for i, (nm, v) in enumerate(zip(names, theta))}
    expected = np.minimum(n * e, n * (1 - e))
    dof = len(xs) - len(names)
    if method == "chi2":
        stat = float(best.fun)
        gof = {"statistic": "Neyman chi2", "value": stat, "dof": dof}
    else:
        with np.errstate(divide="ignore", invalid="ignore"):
            t1 = np.where(k > 0, k * np.log(k / (n * e)), 0.0)
            t2 = np.where(n - k > 0, (n - k) * np.log((n - k) / (n * (1 - e))), 0.0)
        gof = {"statistic": "binomial deviance", "value": float(2 * np.sum(t1 + t2)), "dof": dof}
    gof["p_value_asymptotic"] = float(stats.chi2.sf(gof["value"], dof)) if dof > 0 else None
    out.update({"method": "binomial maximum likelihood" if method == "binomial" else "Neyman chi2 on efficiency points",
                "parameters": params, "parameter_order": names,
                "covariance": cov.tolist() if ok_cov else None,
                "covariance_source": "inverse expected Fisher information at the fit" if method == "binomial" else
                                     "inverse Gauss-Newton matrix J^T W J of the chi2",
                "goodness_of_fit": gof, "fit_converged": converged, "max_normalized_score": norm_score,
                "min_expected_count": float(expected.min()),
                "min_pass_or_fail_count": int(min(min(kk, nn - kk) for kk, nn in zip(ks, ns))),
                "fitted_efficiency": e.tolist()})
    return out


# ------------------------------------------------------------------------ turn-on, opt-in extension (gate C3)
TURN_ON_SHAPES = ("erf", "logistic", "gompertz")
TURN_ON_OPTIONS = ("shape", "with_falling_edge", "range", "threshold_fraction", "shape_spread", "secondary_bins",
                   "weighted_events")
TURN_ON_CLIP = 1e-12   # the efficiency lies in [1e-12, 1 - 1e-12] inside the likelihood
MAX_DISTANCE = 1e-5    # a fit has converged when its Newton step is below this many standard errors; with a plateau close to 1 the steps are short
                       # and the minimum can be some hundred steps away, still far below a standard error
MIN_AMPLITUDE_GAP = 3.0   # (1 - A) in units of its error; below it, or on the bound, A gets a note that compares this error with the profile deviance
NEWTON_STEPS = 2000    # at most; with a plateau close to 1 a step can shorten the distance by less than 1 %
LONG_SCAN = 300        # with more points the scan of the cells adds up the points far from the edge; the result is the same
MAX_DISTINCT_X = {False: 10000, True: 1500}  # more are refused, without and with a falling edge: minutes per fit
FAR_OFFSET = 1e6       # from this max |x| / (length of the scan) on, a failure names the rounding of x - mu as a cause
MAX_WIDTH_ERROR = 3.0  # largest standard error of a log width in a result; positions: the length of the scan


class _NoRoot(Exception):
    """An endpoint of the profile-likelihood interval was not found."""


class _LowerMinimum(Exception):
    """A constrained fit lies below the free fit, which therefore was not the lowest minimum; args[0]: its theta."""


def _usable(theta, x):
    """Finite parameters with log widths between 1e-13 and 1e+7 times the length of the scan; a fit cannot leave this box."""
    span = math.log(x[-1] - x[0])
    return theta is not None and bool(np.all(np.isfinite(theta))) and all(-30 < w - span < 16 for w in theta[2::2])


def _log_rise(shape, z):
    """log G(z) and its derivative; G = Phi(z), 1/(1 + exp(-z)) or exp(-exp(-z))."""
    if shape == "erf":
        value = special.log_ndtr(z)
        return value, np.exp(-0.5 * z * z - value) / math.sqrt(2 * math.pi)
    if shape == "logistic":
        return special.log_expit(z), special.expit(-z)
    tail = np.exp(np.minimum(-z, 700.0))
    return -tail, tail


def _log_curve(shape, v, x):
    """log of eps(x)/A, its slope in x and its derivatives in v = (mu, log sigma[, mu_high, log sigma_high])."""
    s = math.exp(v[1])
    z = (x - v[0]) / s
    value, d = _log_rise(shape, z)
    slope, grad = d / s, [-d / s, -d * z]
    if len(v) == 4:
        s = math.exp(v[3])
        y = (v[2] - x) / s
        fall, d = _log_rise("erf", y)
        value, slope = value + fall, slope - d / s
        grad += [d / s, -d * y]
    return value, slope, grad


def _peak(shape, v, low, high):
    """Where the curve is largest in [low, high]; log eps is concave, so its slope changes sign at most once."""
    def slope(x):
        return _log_curve(shape, v, x)[1]
    if len(v) == 2 or slope(high) >= 0:
        return high
    return low if slope(low) <= 0 else optimize.brentq(slope, low, high, xtol=1e-13 * (high - low))


def _bracketed_root(f, start, step, limit=None):
    """Root of f going from start (f > 0) in the direction of step, with a doubling step; None if there is none."""
    a = b = start
    for _ in range(80):
        a, b = b, b + step
        if limit is not None and (b - limit) * step >= 0:
            b = limit
        if f(b) <= 0:
            return optimize.brentq(f, a, b, xtol=1e-13 * abs(step))
        if b == limit:
            return None
        step *= 2
    return None


def _crossing(shape, v, low, high, fraction, side=-1):
    """x where the curve is `fraction` of its largest value in [low, high], left (-1) or right (+1) of the peak, and
    its derivatives in v. None right of the peak when the curve stays above that level inside the range."""
    top = _peak(shape, v, low, high)
    level, _, at_top = _log_curve(shape, v, top)
    level += math.log(fraction)
    x = None
    if side < 0 or top < high:
        x = _bracketed_root(lambda t: _log_curve(shape, v, t)[0] - level, top, side * math.exp(v[1]),
                            high if side > 0 else None)
    if x is None:
        return None, None
    _, slope, grad = _log_curve(shape, v, x)
    return x, (np.array(at_top, float) - np.array(grad, float)) / slope


def _location(shape, v, t, low, high, fraction):
    """mu that puts the threshold at t for the other entries of v, and its derivatives in them; None if there is none."""
    def excess(mu):
        w = [mu, *v[1:]]
        return _log_curve(shape, w, t)[0] - _log_curve(shape, w, _peak(shape, w, low, high))[0] - math.log(fraction)
    step = 0.25 * math.exp(v[1])
    if excess(v[0]) > 0:
        mu = _bracketed_root(excess, v[0], step)
    else:
        mu = _bracketed_root(lambda m: -excess(m), v[0], -step)
    if mu is None:
        return None, None
    w = [mu, *v[1:]]
    top = _peak(shape, w, low, high)
    if t >= top:  # the falling side
        return None, None
    d = np.array(_log_curve(shape, w, t)[2], float) - np.array(_log_curve(shape, w, top)[2], float)
    return mu, -d[1:] / d[0]


def _likelihood(shape, x, k, n, theta, clip=TURN_ON_CLIP):
    """Efficiency, its derivatives in theta = (A, mu, log sigma, ...), signed deviance residuals and score weights."""
    value, _, grad = _log_curve(shape, theta[1:], x)
    raw = theta[0] * np.exp(value)
    p = np.clip(raw, clip, 1 - max(clip, 1e-15))
    dp = np.where((raw == p)[:, None], raw[:, None] * np.stack([np.full_like(x, 1 / theta[0]), *grad], axis=1), 0.0)
    var = p * (1 - p)
    score = (k - n * p) / var
    deviance = 2 * (special.xlogy(k, k / (n * p)) + special.xlogy(n - k, (n - k) / (n * (1 - p))))
    near = deviance < 1e-8  # there the deviance is lost to rounding and equals the Pearson term
    root = np.where(near, (k - n * p) * np.sqrt(1 / (n * var)), np.sign(k - n * p) * np.sqrt(np.maximum(deviance, 0.0)))
    weight = np.where(near, np.sqrt(n / var), score / np.where(near, 1.0, root))
    return p, dp, root, weight, score


def _minimize(shape, x, k, n, start, expand, bounded, clip):
    """Least squares of the signed deviance residuals (their sum of squares is the binomial deviance, so this is the
    maximum-likelihood fit). expand(u) gives (theta, d theta/d u) or (None, None); bounded: u[0] is A <= 1."""
    cache: dict = {}

    def evaluate(u):
        key = u.tobytes()
        if key not in cache:
            cache.clear()
            theta, chain = expand(u)
            if not _usable(theta, x):
                cache[key] = (np.full(len(x), np.inf), None)
            else:
                _, dp, root, weight, _ = _likelihood(shape, x, k, n, theta, clip)
                slope = -weight[:, None] * (dp @ chain)
                cache[key] = (root if np.all(np.isfinite(slope)) else np.full(len(x), np.inf), slope)
        return cache[key]
    start = np.asarray(start, float)
    if not np.all(np.isfinite(evaluate(start)[0])):
        return None
    lower, upper = np.full(len(start), -np.inf), np.full(len(start), np.inf)
    if bounded:
        lower[0], upper[0] = 0.0, 1.0
    return optimize.least_squares(lambda u: evaluate(u)[0], start, jac=lambda u: evaluate(u)[1], bounds=(lower, upper),
                                  x_scale="jac", ftol=1e-15, xtol=1e-14, gtol=1e-13, max_nfev=300).x


def _solve_turn_on(shape, x, k, n, theta0, free, fixed_threshold=None, clip=TURN_ON_CLIP):
    """Binomial fit of theta = (A, mu, log sigma[, mu_high, log sigma_high]); A fixed unless free. fixed_threshold
    (t, low, high, fraction): mu follows from the condition that the threshold is t. Returns a dict or None."""
    theta0 = np.asarray(theta0, float)

    def attempt(first, a_free):
        kept = [j for j in range(len(first)) if (j > 0 or a_free) and (j != 1 or fixed_threshold is None)]
        last_mu = [first[1]]

        def expand(u):
            theta, chain = np.array(first), np.zeros((len(first), len(u)))
            theta[kept] = u
            chain[kept, range(len(u))] = 1.0
            if not _usable(theta, x):
                return None, None
            if fixed_threshold is not None:
                theta[1] = last_mu[0]
                mu, d = _location(shape, list(theta[1:]), *fixed_threshold)
                if mu is None:
                    return None, None
                theta[1] = last_mu[0] = mu
                chain[1, [kept.index(j) for j in range(2, len(first))]] = d
            return theta, chain
        u = _minimize(shape, x, k, n, first[kept], expand, a_free, clip)
        if u is None:
            return None
        best = None
        for _ in range(NEWTON_STEPS):  # on the score, which rounding of the deviance does not limit
            theta, chain = expand(u)
            if theta is None:
                break
            p, dp, root, _, score = _likelihood(shape, x, k, n, theta, clip)
            d = dp @ chain
            info, gradient = d.T @ ((n / (p * (1 - p)))[:, None] * d), d.T @ score
            scale = np.sqrt(np.maximum(np.diag(info), 0.0))
            distance, step = math.inf, None  # distance: length of the next Newton step in standard errors
            if np.all(scale > 0):
                eigen, axes = np.linalg.eigh(info / np.outer(scale, scale))
                if eigen[0] > 1e-12:
                    along = (axes.T @ (gradient / scale)) / np.sqrt(eigen)
                    distance, step = float(np.linalg.norm(along)), (axes @ (along / np.sqrt(eigen))) / scale
            if best is None or distance < best[0]:
                best = (distance, theta, p, dp, root, score)
            if step is None or distance > best[0] or distance < 0.1 * MAX_DISTANCE or (a_free and not 0 < u[0] + step[0] < 1):
                break
            u = u + step
        if best is None:
            return None
        distance, theta, p, dp, root, score = best
        full = dp.T @ ((n / (p * (1 - p)))[:, None] * dp)
        return {"theta": theta, "deviance": float(root @ root), "efficiency": p, "information": full, "free": free,
                "converged": distance < MAX_DISTANCE, "distance": distance, "at_bound": bool(free and not a_free),
                "largest_term": float(np.max(root ** 2))}

    fit = attempt(theta0, free)
    if free and (fit is None or fit["theta"][0] > 0.999 or not fit["converged"]):
        # the minimum can lie on the bound A = 1. The score there says nothing about points that are clipped (k = n), so
        # the deviance decides: an interior minimum counts when it was found and lies lower
        on_bound = attempt(np.array([1.0, *(theta0 if fit is None else fit["theta"])[1:]]), False)
        return _lowest([fit, on_bound], n)
    return fit


def _rounding(n):
    """Differences of the deviance below this are not looked at."""
    return 1e-6 + 1e-13 * float(n.sum())


def _lowest(fits, n):
    """The fit with the lowest deviance; the first converged one when none lies below it by more than rounding."""
    fits = [f for f in fits if f is not None]
    if not fits:
        return None
    limit = min(f["deviance"] for f in fits) + _rounding(n)
    return next((f for f in fits if f["converged"] and f["deviance"] <= limit), min(fits, key=lambda f: f["deviance"]))


def _profiled_amplitude(curve, k, n):
    """The A <= 1 that is best for every row of curve (the likelihood is concave in log A)."""
    a = np.clip(k.sum() / np.maximum(curve @ n, 1e-300), 1e-6, 1.0)
    for _ in range(3):  # Newton steps in log A
        p = np.clip(a[:, None] * curve, TURN_ON_CLIP, 1 - TURN_ON_CLIP)
        slope = np.sum((k - n * p) / (1 - p), axis=1)
        a = np.clip(a * np.exp(np.clip(slope / np.maximum(np.sum(n * p / (1 - p), axis=1), 1e-300), -1.0, 1.0)), 1e-6, 1.0)
    return a


def _blocks(rows, points):
    """Slices that cut a table rows x points into parts of about 1 MB, so that its size does not limit the scan. Their
    length is a multiple of 64 rows: then every row gets bit for bit the sums that it gets in one large table."""
    step = 64 * max(1, 2 ** 17 // (64 * points))
    return [slice(i, i + step) for i in range(0, rows, step)]


def _near_the_edge(x, k, n, other, cells, falling):
    """x, k, n and other for these cells with the points more than 28 widths from every edge as one point at each end: at
    -inf and +inf, where the curve is 0 and 1. Points of equal efficiency have the likelihood of their sums, and 1 - G is
    below 1e-12 there for every shape. Points on the high side stay single when the other edge gives them different values."""
    reach = 28 * np.exp(cells[:, 1])
    first, last = np.searchsorted(x, (np.min(cells[:, 0] - reach), np.max(cells[:, 0] + reach)))
    if np.ndim(other):
        first, last = (0, last) if falling else (first, len(x))
        other = np.r_[1.0, other[first:last], 1.0]
    k, n = (np.r_[q[:first].sum(), q[first:last], q[last:].sum()] for q in (k, n))
    return np.r_[-math.inf, x[first:last], math.inf], k, n, other


def _scan(shape, x, k, n, plateau, free, other=1.0, falling=False, count=24):
    """Dense scan in position and width of one edge, the curve of the other edge given as `other` at the points. The widths
    go from a step between two points to several times the scan; the positions follow the points in units of the width, so
    that every point can lie anywhere on the edge. Returns the `count` lowest cells, apart from each other by more than
    about one width, as rows (A, position, log width)."""
    at = np.unique(x)
    span = at[-1] - at[0]
    gap = max(float(np.diff(at).min()), 1e-6 * span)
    offsets = np.array([-12, -8, -5, -3.5, -2.5, -1.75, -1, -0.5, 0, 0.5, 1, 1.75, 2.5, 3.5, 5, 8, 12])
    cells = []
    for width in np.geomspace(0.03 * gap, 4 * span, 2 + int(math.log(133 * span / gap) / 0.35)):
        regular = int((span + 6 * width) / (0.5 * width)) + 1
        position = (np.linspace(at[0] - 3 * width, at[-1] + 3 * width, regular) if regular < len(at) * len(offsets) else
                    (at[:, None] + width * offsets).ravel())
        cells.append(np.stack([position, np.full(len(position), math.log(width))], axis=1))
    cells = np.concatenate(cells)
    a, size = np.full(len(cells), float(plateau)), np.empty(len(cells))
    for part in _blocks(len(cells), min(len(x), LONG_SCAN)):
        xs, ks, ns, held = (x, k, n, other) if len(x) <= LONG_SCAN else _near_the_edge(x, k, n, other, cells[part], falling)
        z = (xs - cells[part, :1]) / np.exp(cells[part, 1:])
        curve = np.exp(_log_rise("erf", -z)[0] if falling else _log_rise(shape, z)[0]) * held
        if free:
            a[part] = _profiled_amplitude(curve, ks, ns)
        p = np.clip(a[part, None] * curve, TURN_ON_CLIP, 1 - TURN_ON_CLIP)
        size[part] = -(np.log(p) @ ks + np.log1p(-p) @ (ns - ks))
    chosen = []
    while len(chosen) < count and np.isfinite(size).any():
        c = int(np.argmin(size))
        chosen.append(c)
        apart = np.abs(cells - cells[c])
        size[(apart[:, 1] < 0.8) & (apart[:, 0] < 1.2 * np.exp(np.maximum(cells[:, 1], cells[c, 1])))] = math.inf
    return np.column_stack([a[chosen], cells[chosen]])


def _polish(shape, x, k, n, starts, free):
    """Fisher scoring with a damped step for all rows of starts at once; returns the rows sorted by the deviance."""
    theta, span = np.array(starts, float), math.log(x[-1] - x[0])

    def evaluate(q):
        with np.errstate(all="ignore"):
            width = np.exp(q[:, 2::2])
            z = (x - q[:, 1:2]) / width[:, :1]
            log, d = _log_rise(shape, z)
            grad = [np.broadcast_to(1 / q[:, :1], z.shape), -d / width[:, :1], -d * z]
            if q.shape[1] == 5:
                y = (q[:, 3:4] - x) / width[:, 1:]
                fall, d = _log_rise("erf", y)
                log = log + fall
                grad += [d / width[:, 1:], -d * y]
            raw = q[:, :1] * np.exp(log)
            p = np.clip(raw, TURN_ON_CLIP, 1 - TURN_ON_CLIP)
            slope = np.where((raw == p)[..., None], raw[..., None] * np.stack(grad, axis=-1), 0.0)
        return -2 * (np.log(p) @ k + np.log1p(-p) @ (n - k)), p, np.nan_to_num(slope, posinf=0.0, neginf=0.0)
    size, p, slope = evaluate(theta)
    damping, ready = np.full(len(theta), 1e-2), []
    for turn in range(30):
        var = p * (1 - p)
        weighted = np.swapaxes(slope, 1, 2)
        score = (weighted @ ((k - n * p) / var)[..., None])[..., 0]
        info = weighted @ (slope * (n / var)[..., None])
        diagonal = np.einsum("bjj->bj", info).copy()
        held = diagonal <= 1e-300
        held[:, 0] |= (not free) | ((theta[:, 0] >= 1) & (score[:, 0] > 0))
        score[held] = 0.0
        info[held[:, :, None] | held[:, None, :]] = 0.0
        scale = np.sqrt(np.where(held, 1.0, diagonal))
        matrix = info / (scale[:, :, None] * scale[:, None, :])
        matrix += np.eye(theta.shape[1]) * (damping[:, None] + held)[:, None, :]
        trial = theta + np.linalg.solve(matrix, (score / scale)[..., None])[..., 0] / scale
        trial[:, 0] = np.clip(trial[:, 0], 1e-6, 1.0)
        widths = theta[:, 2::2]
        trial[:, 2::2] = np.clip(trial[:, 2::2], np.maximum(widths - 2, span - 29), np.minimum(widths + 2, span + 15))
        after, new_p, new_slope = evaluate(trial)
        better = after < size
        done = np.where(better, (size - after < 1e-7) & (damping < 1e-3), damping > 1e4)
        theta[better], p[better], slope[better], size[better] = trial[better], new_p[better], new_slope[better], after[better]
        damping = np.where(better, 0.1 * damping, 10 * damping).clip(1e-12, None)
        if turn % 4 == 3:  # rows that have run into the same minimum go on as one
            order = np.argsort(size, kind="stable")
            same = np.all(np.abs(np.diff(theta[order], axis=0)) < 0.01 * np.exp(theta[order][1:, 2:3]), axis=1)
            done[order[1:][same & (np.diff(size[order]) < 0.01)]] = True
        ready.append((size[done], theta[done]))
        size, theta, p, slope, damping = (q[~done] for q in (size, theta, p, slope, damping))
        if not len(size):
            break
    size, theta = (np.concatenate(q) for q in zip(*ready, (size, theta)))
    return theta[np.argsort(size, kind="stable")]


def _coarse_starts(shape, x, k, n, plateau, free, falling, count):
    """The `count` most likely points, at least two steps apart, of a coarse grid in the positions and widths, with A from
    the total counts. A falling edge can also start beyond the last point: only its beginning may be in the scan."""
    span = x[-1] - x[0]

    def grid(points, widths, beyond=()):
        at = np.r_[np.interp(np.linspace(0, 1, points), np.linspace(0, 1, len(x)), x), [x[-1] + span * q for q in beyond]]
        return (np.array([(m, math.log(s)) for m in at for s in span * np.geomspace(0.005, 1.0, widths)]),
                np.array([(i, j) for i in range(len(at)) for j in range(widths)]))
    rise, cells = grid(13, 6) if falling else grid(30, 12)
    up, down = np.exp(_log_rise(shape, (x - rise[:, :1]) / np.exp(rise[:, 1:]))[0]), np.ones((1, 1))
    if falling:
        fall, more = grid(13, 6, (0.03, 0.08, 0.15, 0.3))
        down = np.exp(_log_rise("erf", (fall[:, :1] - x) / np.exp(fall[:, 1:]))[0])
        rise, cells = (np.concatenate([np.repeat(a, len(b), axis=0), np.tile(b, (len(a), 1))], axis=1)
                       for a, b in ((rise, fall), (cells, more)))
    amplitude, likelihood = np.full(len(rise), float(plateau)), np.empty(len(rise))
    for part in _blocks(len(rise), len(x)):
        first, second = np.divmod(np.arange(len(rise))[part], len(down))
        curve = up[first] * down[second]
        if free:
            amplitude[part] = np.clip(k.sum() / np.maximum(curve @ n, 1e-300), 0.01, 0.999)
        p = np.clip(amplitude[part, None] * curve, TURN_ON_CLIP, 1 - TURN_ON_CLIP)
        likelihood[part] = np.log(p) @ k + np.log1p(-p) @ (n - k)
    chosen: list = []
    while len(chosen) < count and np.any(likelihood > -np.inf):
        chosen.append(int(np.argmax(likelihood)))
        likelihood[np.max(np.abs(cells - cells[chosen[-1]]), axis=1) < 2] = -np.inf
    return [np.array([amplitude[i], *rise[i]]) for i in chosen]


def _minima(shape, x, k, n, plateau, free, falling, fit):
    """The minima of a search that does not look at how good `fit` is: rows theta, the lowest first."""
    if not falling:
        return _polish(shape, x, k, n, _scan(shape, x, k, n, plateau, free), free)
    found = _polish(shape, x, k, n, _coarse_starts(shape, x, k, n, plateau, free, True, 16), free)[:4]
    if fit is not None:
        found = np.concatenate([fit["theta"][None], found])
    base = min(found, key=lambda q: float(np.sum(_likelihood(shape, x, k, n, q)[2] ** 2)))
    # the edges hardly depend on each other: a dense scan of each one with the other one held
    fall = np.exp(_log_rise("erf", (base[3] - x) / math.exp(base[4]))[0])
    rise = np.exp(_log_rise(shape, (x - base[1]) / math.exp(base[2]))[0])
    up, down = (_scan(shape, x, k, n, plateau, free, fall, False, 10), _scan(shape, x, k, n, plateau, free, rise, True, 10))
    starts = np.concatenate([np.column_stack([up, np.tile(base[3:], (len(up), 1))]),
                             np.column_stack([down[:, 0], np.tile(base[1:3], (len(down), 1)), down[:, 1:]]), found])
    return _polish(shape, x, k, n, starts, free)


def _best_turn_on(shape, x, k, n, plateau, free, falling):
    """The lowest minimum of the deviance, which can have several: with few events a curve that is steep between two points
    can describe them better than a wide one, and a point with events costs the same wherever the curve is clipped there.
    So the scan always runs, however good the first fit looks. When the lowest place is no converged fit (for example a
    step whose width the points do not determine), that place is returned, not converged."""
    first = _solve_turn_on(shape, x, k, n, _coarse_starts(shape, x, k, n, plateau, free, falling, 1)[0], free)
    fits, rows = [first], _minima(shape, x, k, n, plateau, free, falling, first)
    for theta in rows[:6]:
        best = _lowest(fits, n)
        size = float(np.sum(_likelihood(shape, x, k, n, theta)[2] ** 2))
        if best is None or not best["converged"] or size < best["deviance"] - _rounding(n):
            fits.append(_solve_turn_on(shape, x, k, n, theta, free))
    return _lowest(fits, n)


def _covariance(fit):
    """Inverse expected Fisher information in (A, mu, log sigma, ...). A fixed A has zero variance, and so has a fitted
    A = 1 when the efficiency of a point is 1 as well, since there the information on A has no limit, or when only the
    bound determines the other parameters ("held"). Otherwise a fitted A on its bound is treated as free."""
    saturated = fit["at_bound"] and (fit["efficiency"].max() >= 1 - 2 * TURN_ON_CLIP or fit.get("held", False))
    keep = np.arange(0 if fit["free"] and not saturated else 1, len(fit["theta"]))
    cov = np.zeros_like(fit["information"])
    cov[np.ix_(keep, keep)] = np.linalg.inv(fit["information"][np.ix_(keep, keep)])
    return cov


def _width_scan(shape, x, k, n, theta, free, t, bounds):
    """Starts for the fits with the threshold at t: the lowest local minima, at most three, of a scan over the width of the
    rise, from far below the distance of t to the nearest point up to a curve that is flat over the scan and the range. A falling
    edge stays as in theta."""
    low, high, fraction = bounds
    span, apart = x[-1] - x[0], np.abs(x - t)
    least = max(0.03 * float(apart[apart > 0].min()), 1e-9 * span)
    most = 4 * max(span, float(apart.max()) / (1 - fraction))
    logs = np.linspace(math.log(least), math.log(most), 2 + int(math.log(most / least) / 0.2))
    width = np.exp(logs)
    if len(theta) == 3:  # the curve is largest at the end of the range
        top, fall, fall_at = np.array([high]), np.zeros(1), 0.0
    else:  # a table is enough: the fits find the exact place
        top = np.linspace(low, high, 121)
        fall, fall_at = (_log_rise("erf", (theta[3] - q) / math.exp(theta[4]))[0] for q in (top, t))
    # u = (t - mu)/width from log curve(t) = log(fraction) + the largest log curve; the left side less the right one rises
    reach, below, above = (top - t) / width[:, None], np.full(len(logs), -600.0), np.full(len(logs), 60.0)
    for _ in range(40):
        u = 0.5 * (below + above)
        over = (_log_rise(shape, u)[0] + fall_at - np.max(_log_rise(shape, u[:, None] + reach)[0] + fall, axis=1)
                > math.log(fraction))
        below, above = np.where(over, below, u), np.where(over, u, above)
    rows = np.tile(np.asarray(theta, float), (len(logs), 1))
    rows[:, 1], rows[:, 2] = t - 0.5 * (below + above) * width, logs
    curve = np.exp(_log_rise(shape, (x - rows[:, 1:2]) / width[:, None])[0])
    if len(theta) == 5:
        curve = curve * np.exp(_log_rise("erf", (theta[3] - x) / math.exp(theta[4]))[0])
    if free:
        rows[:, 0] = _profiled_amplitude(curve, k, n)
    p = np.clip(rows[:, :1] * curve, TURN_ON_CLIP, 1 - TURN_ON_CLIP)
    size = np.r_[math.inf, -(np.log(p) @ k + np.log1p(-p) @ (n - k)), math.inf]
    lowest = np.flatnonzero((size[1:-1] <= size[:-2]) & (size[1:-1] < size[2:]))
    return list(rows[lowest[np.argsort(size[1:-1][lowest])][:3]])


def _profile_endpoint(shape, x, k, n, fit, t, error, z, bounds, side):
    """t where the profile deviance lies z^2 above its minimum, below (-1) or above (+1) the fitted threshold."""
    known = {t: (fit["theta"], -z)}  # the fits so far; each new one starts from the nearest
    scanned = {t}   # the thresholds where the widths were scanned, too
    careful = False  # set when following the last fit has missed a lower minimum: from then on every fit scans

    def excess(at, thorough=False):
        """Square root of the rise of the profile deviance at the threshold `at`, minus z. thorough: compare the minima of
        a scan over all widths, too, instead of only following the last fit."""
        thorough = thorough or careful
        if at not in known or (thorough and at not in scanned):
            near = known[min(known, key=lambda q: abs(q - at))][0]
            within = known[min((q for q in known if known[q][1] < 0), key=lambda q: abs(q - at))][0]
            tried: list = []  # (start, fit)
            seen: list = []  # deviances of the scan

            def attempt(start):
                if any(np.array_equal(start, q) or (
                        thorough and f["converged"] and np.all(np.abs(start[2::2] - f["theta"][2::2]) < 0.2)
                        and np.all(np.abs(start[3:4] - f["theta"][3:4]) < 0.2 * np.exp(start[4:5]))) for q, f in tried):
                    return
                try:
                    found = _solve_turn_on(shape, x, k, n, start, fit["free"], (at, *bounds))
                except (np.linalg.LinAlgError, ArithmeticError, ValueError):  # not finite on the way: only this start fails
                    found = None
                if found is not None:
                    tried.append((start, found))

            def scan(theta):
                for start in _width_scan(shape, x, k, n, theta, fit["free"], at, bounds):
                    seen.append(float(np.sum(_likelihood(shape, x, k, n, start)[2] ** 2)))
                    attempt(start)

            def alone(inner):  # no other start and no scan reaches the deviance of this fit
                sizes = [f["deviance"] for _, f in tried] + seen
                if seen and min(sizes) > fit["deviance"] + 4 * z * z:  # far outside, whatever its exact value is
                    return False
                return sum(q < inner["deviance"] + 1e-3 for q in sizes) < 2
            for start in (near, within):
                if not any(f["converged"] for _, f in tried):
                    attempt(start)
            inner = _lowest([f for _, f in tried], n)
            if thorough or inner is None or not inner["converged"]:
                scan(fit["theta"])
                if len(near) == 5 and not np.array_equal(near[3:], fit["theta"][3:]):  # another falling edge
                    scan(near)
            inner = _lowest([f for _, f in tried], n)
            if thorough and inner is not None and len(near) == 5:  # the falling edge can have more minima, too
                _, mu, width, *_ = inner["theta"]
                rise = np.exp(_log_rise(shape, (x - mu) / math.exp(width))[0])
                for a, edge, fall in _scan(shape, x, k, n, inner["theta"][0], fit["free"], rise, True, 6):
                    attempt(np.array([a, mu, width, edge, fall]))
                inner = _lowest([f for _, f in tried], n)
            # When another parameter has no determined value at this threshold, the fit does not converge, but only the
            # deviance counts here: it is enough that two starts, or a start and the scan, reach the same deviance.
            if inner is not None and not inner["converged"] and alone(inner):
                scan(inner["theta"])
                inner = _lowest([f for _, f in tried], n)
            if inner is None or not inner["converged"] and alone(inner):
                raise _NoRoot("a fit at a fixed threshold did not converge")
            rise = inner["deviance"] - fit["deviance"]
            if rise < -_rounding(n):
                raise _LowerMinimum(inner["theta"])
            known[at] = (inner["theta"], math.sqrt(max(rise, 0.0)) - z)
            if thorough:
                scanned.add(at)
        return known[at][1]

    def nearest(within):
        """The outermost fit inside the interval, or the innermost one outside."""
        return side * (max(side * q for q in known if known[q][1] < 0) if within else
                       min(side * q for q in known if known[q][1] >= 0))
    inside, step, refused = t, z * error, 0
    for _ in range(60):
        outside = inside + side * step
        if side < 0 and inside < x[0] - 1000 * (x[-1] - x[0]):  # an almost constant efficiency is still allowed
            raise _NoRoot("the likelihood does not limit the threshold from below")
        if outside >= bounds[1]:  # the threshold cannot pass the end of the range
            outside = 0.5 * (inside + bounds[1])
        try:
            found = excess(outside) >= 0
        except _NoRoot:
            refused += 1
            if refused > 12:
                raise
            step = 0.3 * abs(outside - inside)
            continue
        if found:
            root = None
            try:
                root = optimize.brentq(excess, inside, outside, xtol=1e-7 * error)
            except _NoRoot:
                if side * (nearest(False) - nearest(True)) > 3e-4 * error:
                    raise
            inside, outside = nearest(True), nearest(False)
            if known[outside][1] - known[inside][1] < 0.01 * z and root is not None:
                # the constrained fit can have a second, lower minimum with another width: then the interval goes on
                if excess(root, True) > -1e-3 * z:
                    return root
                for q in [q for q in known if known[q][1] >= 0]:
                    del known[q]
                inside, step, careful = root, 0.1 * z * error, True
                continue
            # The deviance jumps, as it does where a point drops out of a steep rise. That is the endpoint, unless the fits
            # outside only missed the minimum: then a fit from the last one inside, or from the scan, gets past the jump.
            for q in [q for q in known if known[q][1] >= 0]:
                del known[q]
            for shift in (1e-5, 1e-3, 1e-2):
                try:
                    if excess(outside + side * shift * error, True) < 0:
                        inside, step, careful = outside + side * shift * error, 0.1 * z * error, True
                        break
                except _NoRoot:
                    pass
            else:
                return 0.5 * (inside + outside)
            continue
        inside, step = outside, max(0.3 * z * error, 1.5 * step)
    if side > 0 and bounds[1] - inside < 1e-6 * (bounds[1] - t):
        raise _NoRoot("the likelihood does not limit the threshold below the end of the range")
    raise _NoRoot("the endpoint lies beyond the last step of the search")


def _threshold_block(shape, x, k, n, fit, z, bounds):
    """Plateau value, threshold with both intervals, high end of the plateau and the tabulated curve."""
    low, high, fraction = bounds
    v, cov = list(fit["theta"][1:]), _covariance(fit)
    top = _peak(shape, v, low, high)
    value, _, grad = _log_curve(shape, v, top)
    plateau = float(fit["theta"][0] * math.exp(value))
    g = plateau * np.array([1 / fit["theta"][0], *grad], float)

    def crossing(side):
        at, d = _crossing(shape, v, low, high, fraction, side)
        if at is None:
            return None, None
        return float(at), math.sqrt(max(float(d @ cov[1:, 1:] @ d), 0.0))
    t, error = crossing(-1)
    end, end_error = crossing(+1)
    ends, reasons = [], []
    for side in (-1, 1):
        try:
            ends.append(float(_profile_endpoint(shape, x, k, n, fit, t, error, z, bounds, side)))
        except (_NoRoot, ArithmeticError, ValueError, np.linalg.LinAlgError) as exc:
            ends.append(None)
            reasons.append(f"{'lower' if side < 0 else 'upper'} endpoint: {exc}")
    xs = sorted({*np.linspace(low, high, 201).tolist(), float(top), *(q for q in (t, end) if q is not None and low < q < high)})
    curve = fit["theta"][0] * np.exp(_log_curve(shape, v, np.array(xs))[0])
    return {"plateau_value": {"value": plateau, "x": float(top), "sigma": math.sqrt(max(float(g @ cov @ g), 0.0)),
                              "definition": "maximum of the fitted curve over the declared range"},
            "threshold": {"value": t, "fraction": fraction, "interval": None if reasons else ends,
                          "interval_method": "profile likelihood", "sigma_inverse_fisher": error,
                          "interval_inverse_fisher": [t - z * error, t + z * error],
                          "definition": "x on the rising side where the fitted curve reaches fraction * plateau_value"},
            "plateau_end": (None if end is None else {"value": end, "sigma_inverse_fisher": end_error}),
            "curve": [{"x": q, "efficiency": float(e)} for q, e in zip(xs, curve)]}, reasons


def _amplitude_limit(shape, x, k, n, fit, falling):
    """The A below the fitted one where the deviance, minimized over the other parameters, lies 1 above its minimum. None when it was not found."""
    top, least = float(fit["theta"][0]), fit["deviance"]
    known = {0.0: (fit["theta"], -1.0)}  # by the distance below the fitted A: theta and the rise of the deviance less 1

    def excess(down, thorough=False):
        """thorough: search all positions and widths instead of only following the nearest fit."""
        if down not in known or thorough:
            near = known[min(known, key=lambda q: abs(q - down))][0]
            found = None if thorough else _solve_turn_on(shape, x, k, n, [top - down, *near[1:]], False)
            if found is None or not found["converged"]:
                found = _best_turn_on(shape, x, k, n, top - down, False, falling)
            if found is None or not found["converged"]:
                raise _NoRoot
            if down not in known or found["deviance"] - least - 1 < known[down][1]:
                known[down] = (found["theta"], found["deviance"] - least - 1)
        return known[down][1]
    inside, step = 0.0, 0.5 / float(n.sum())
    try:
        for _ in range(200):  # enough to double and halve the step over the whole range
            if top - inside <= 1e-6 * top:
                break
            step = min(step, 0.5 * (top - inside))
            if excess(inside + step) < 0:
                inside, step = inside + step, 2 * step
                continue
            root = optimize.brentq(excess, inside, inside + step, xtol=1e-15, rtol=1e-7)
            if excess(root, True) > -1e-3:
                return top - root
            for q in [q for q in known if q > root]:  # another minimum lies lower there: go on from it
                del known[q]
            inside, step = root, 0.1 * root
    except (_NoRoot, ArithmeticError, ValueError, np.linalg.LinAlgError):
        pass
    return None


def _amplitude_note(shape, x, k, n, theta, limit, error, at_bound, plateau=None):
    """What the lower limit of A says about its error and, where it lies on the plateau, about that of plateau_value (its report entry, if a range
    is declared); with the points where the edge does not matter, if there are any."""
    text = "A is on its bound 1, which its error ignores" if at_bound else f"1 - A is {(1 - theta[0]) / error:.2g} of the error of A" if error > 0 else "the error of A is 0"
    if limit is None:
        return text + "; the A where the deviance is 1 higher was not found, so this error is not checked"
    down = float(theta[0]) - limit

    def judged(error, whose):
        ratio = down / error
        verdict = "too small" if ratio > 1.1 else "too large" if ratio < 0.9 else "about right"
        return f"{ratio:.2g} times {whose} quoted error: on the lower side that error is {verdict}"

    def flat(at):  # there the edge costs less than a tenth of the distance
        return -np.expm1(_log_curve(shape, list(theta[1:]), at)[0]) < 0.1 * down
    text += f"; the deviance is 1 higher at A - {down:.2g} (amplitude_lower_limit)"
    if error > 0:
        text += f", which is {judged(error, 'the')}"
    else:
        text += ", while the quoted error is 0"
    if plateau is not None and flat(np.array([plateau["x"]]))[0]:  # its error contains the slope of the edge, that of A on the bound does not
        text += ". plateau_value has the same lower distance, " + (f"which is {judged(plateau['sigma'], 'its')}" if plateau["sigma"] > 0 else "and its quoted error is 0")
    elif plateau is not None:
        text += f". plateau_value lies at x = {plateau['x']:g}, where the edge still matters: its error is not checked"
    on = flat(x)
    if on.any():
        text += (f". Points on the plateau: {on.sum()}, from x = {x[on][0]:g} to {x[on][-1]:g}, with {(n - k)[on].sum():.10g} failures in "
                 f"{n[on].sum():.10g} events: for an interval with a stated coverage use `interval --method clopper-pearson` on them (`weighted` for weighted events)")
    else:
        text += ". No point lies so far on the plateau that the edge does not matter there: A depends on the fitted shape"
    return text + ". The threshold interval does not use this error"


def turn_on_extended(xs, ks, ns, cl: float = DEFAULT_CL, plateau: float = 1.0, free: bool = False, shape: str = "erf",
                     falling: bool = False, declared_range=None, fraction: float = 0.99, spread: bool = False) -> dict:
    """Binomial fit of eps(x) = A G((x - mu)/sigma)[1 - Phi((x - mu_high)/sigma_high)]; k and n may be effective
    counts. A fit or an interval endpoint that was not found is counted in "failures" and its result is null."""
    cl = _cl(cl)
    if not 0 < plateau <= 1:
        raise EfficiencyError(f"--plateau must lie in (0, 1], got {plateau}")
    if shape not in TURN_ON_SHAPES:
        raise EfficiencyError(f"unknown shape {shape!r}; one of {', '.join(TURN_ON_SHAPES)}")
    if not 0 < fraction < 1:
        raise EfficiencyError(f"--threshold-fraction must lie in (0, 1), got {fraction}")
    if spread and (declared_range is None or shape != "erf"):
        raise EfficiencyError("--shape-spread needs --range and the erf shape: it is defined as the largest deviation of "
                              "the logistic and Gompertz thresholds from the erf threshold")
    if declared_range is not None:
        low, high = (float(q) for q in declared_range)
        if not (math.isfinite(low) and math.isfinite(high) and low < high):
            raise EfficiencyError("--range needs two finite numbers LOW < HIGH")
    x, k, n = (np.asarray(q, float) for q in (xs, ks, ns))
    ratio = k / n
    half = 0.5 * (float(ratio.max()) if free else plateau)
    out = {"label": LABEL, "model": "eps(x) = A G((x - mu)/sigma)" + (" [1 - Phi((x - mu_high)/sigma_high)]" if falling else ""),
           "shape": shape, "points": len(x), "cl": cl, "amplitude": "free, 0 < A <= 1" if free else plateau,
           "scan_crosses_midpoint": bool(ratio.max() > 0 and np.any((np.minimum.accumulate(ratio) <= half) & (ratio >= half)))}
    names = ["mu", "sigma"] + ["amplitude"] * free + ["mu_high", "sigma_high"] * falling
    if not out["scan_crosses_midpoint"]:
        return out
    if len(set(x.tolist())) < len(names):
        raise _ShortScan(f"{len(names)} parameters need at least as many distinct x")
    if len(set(x.tolist())) > MAX_DISTINCT_X[falling]:
        raise _ShortScan(f"{len(set(x.tolist()))} distinct x, more than the {MAX_DISTINCT_X[falling]} that this fit takes: add up "
                         "k and n in bins of x (x: the mean of a bin); bins much narrower than the edges lose nothing")
    offset = float(np.max(np.abs(x))) / (x[-1] - x[0])
    far = "" if offset < FAR_OFFSET else (f"; x lies {offset:.1g} times the length of the scan away from 0, so rounding of x - mu "
                                          "can be the cause: subtract a constant from x and from the range")
    z = float(stats.norm.ppf(0.5 + cl / 2))

    def fitted(which, start=None):
        with np.errstate(all="ignore"):
            try:
                fit = (_best_turn_on(which, x, k, n, plateau, free, falling) if start is None else
                       _solve_turn_on(which, x, k, n, start, free))
                if fit is not None and not fit["converged"]:
                    return fit, False, (f"{which} fit: " + (f"the search did not converge{far}" if far else
                                        "the lowest deviance belongs to a curve whose position and width the points do not "
                                        "determine, such as a step between two points"))
                for held in (False, True) if fit is not None and fit["at_bound"] else (False,) if fit is not None else ():
                    fit["held"] = held
                    try:
                        errors = np.sqrt(np.diag(_covariance(fit))[1:])
                    except np.linalg.LinAlgError:  # singular
                        continue
                    if np.all(errors[::2] < x[-1] - x[0]) and np.all(errors[1::2] < MAX_WIDTH_ERROR):  # False for NaN
                        return fit, True, None
                if fit is not None:
                    return fit, False, f"{which} fit: the points do not determine every position and width{far}"
            except (np.linalg.LinAlgError, ArithmeticError, ValueError):
                fit = None
        return fit, False, f"{which} fit: no minimum was found with every parameter determined{far}"
    fit, ok, why = fitted(shape)
    block, reasons = None, []
    for _ in range(4 if ok and declared_range is not None else 0):
        try:
            with np.errstate(all="ignore"):
                block, reasons = _threshold_block(shape, x, k, n, fit, z, (low, high, fraction))
            break
        except _LowerMinimum as exc:  # the search for an endpoint came upon a lower minimum: the fit starts again there
            fit, ok, why = fitted(shape, exc.args[0])
            if not ok:
                break
    else:
        if ok and declared_range is not None:
            ok, why = False, f"{shape} fit: the search did not settle on the lowest minimum"
    out.update({"method": "binomial maximum likelihood", "fit_converged": ok, "parameter_order": names,
                "parameters": None, "covariance": None, "goodness_of_fit": None,
                "next_newton_step": fit["distance"] if fit is not None and math.isfinite(fit["distance"]) else None,
                "failures": {"fits": int(not ok), "interval_roots": 0, "reasons": [] if ok else [why]}})
    if not ok:
        return out
    theta, p = fit["theta"], fit["efficiency"]
    order = [1, 2] + [0] * free + [3, 4] * falling
    width = np.array([1.0, 1.0, math.exp(theta[2])] + ([1.0, math.exp(theta[4])] if falling else []))
    value = np.where(np.isin(np.arange(len(theta)), (2, 4)), width, theta)
    cov = (_covariance(fit) * np.outer(width, width))[np.ix_(order, order)]
    expected = np.minimum(n * p, n * (1 - p))
    dof = len(x) - len(names)
    out.update({"parameters": {nm: {"value": float(value[j]), "sigma": math.sqrt(cov[i, i])}
                               for i, (nm, j) in enumerate(zip(names, order))},
                "covariance": cov.tolist(), "amplitude_at_bound": fit["at_bound"],
                "covariance_source": ("inverse expected Fisher information at the fit (the bound A <= 1 is ignored, except "
                                      "that A = 1 has no error when a point has efficiency 1 too or when only the bound "
                                      "determines the other parameters)"),
                "goodness_of_fit": {"statistic": "binomial deviance", "value": fit["deviance"], "dof": dof,
                                    "p_value_asymptotic": float(stats.chi2.sf(fit["deviance"], dof)) if dof > 0 else None},
                "min_expected_count": float(expected.min()), "fitted_efficiency": p.tolist()})
    gap_of_amplitude = math.inf if not free else 0.0 if fit["at_bound"] or not cov[2, 2] > 0 else (1 - theta[0]) / math.sqrt(cov[2, 2])
    if gap_of_amplitude < MIN_AMPLITUDE_GAP:
        with np.errstate(all="ignore"):
            limit = _amplitude_limit(shape, x, k, n, fit, falling)
        out["amplitude_lower_limit"] = {"value": limit, "delta_deviance": 1.0,
                                        "definition": "the A below the fitted one where the profile deviance lies 1 above its minimum; its coverage depends on the "
                                                      "number of failures expected on the plateau and is no fixed level; null: not found"}
        out["amplitude_error_note"] = _amplitude_note(shape, x, k, n, theta, limit, math.sqrt(cov[2, 2]), fit["at_bound"], block and block["plateau_value"])
    if falling:
        rising = int(np.argmax(ratio <= half))  # a point before the rise can have the highest ratio by chance
        out["scan_reaches_falling_midpoint"] = bool(ratio[rising + int(np.argmax(ratio[rising:])):].min() <= half)
    if declared_range is None:
        return out
    reasons = [why + far for why in reasons]
    gap = np.diff(np.unique(x))
    out["declared_range"] = [low, high]
    out["range_covered_by_points"] = bool(low >= x[0] - gap[0] and high <= x[-1] + gap[-1])
    out.update(block)
    out["plateau_to_amplitude"] = out["plateau_value"]["value"] / float(theta[0])
    out["failures"]["interval_roots"], out["failures"]["reasons"] = len(reasons), reasons
    if spread:
        others = {}
        for name in TURN_ON_SHAPES[1:]:
            other, good, why = fitted(name)
            others[name] = _crossing(name, list(other["theta"][1:]), low, high, fraction)[0] if good else None
            if not good:
                out["failures"]["fits"] += 1
                reasons.append(why)
        t, ends = out["threshold"]["value"], out["threshold"]["interval"]
        size = None if None in others.values() else max(abs(q - t) for q in others.values())
        out["shape_systematic"] = {
            "definition": "largest |threshold - erf threshold| of the logistic and Gompertz fits",
            "thresholds": {"erf": t, **others}, "spread": size,
            "combined_interval": (None if size is None or ends is None else
                                  [t - math.hypot(t - ends[0], size), t + math.hypot(ends[1] - t, size)]),
            "combination": "statistical distance and spread in quadrature, per side; the spread need not cover the bias of a "
                           "wrong shape"}
    return out


def _fixed_amplitude_cost(xs, ks, ns, shape, falling, deviance):
    """How much the deviance falls when A is left free, 0 < A <= 1; None when that fit was not found."""
    x, k, n = np.array([xs, ks, ns], float)
    try:
        with np.errstate(all="ignore"):
            fit = _best_turn_on(shape, x, k, n, 1.0, True, falling)
    except (np.linalg.LinAlgError, ArithmeticError, ValueError):
        return None
    return max(0.0, deviance - fit["deviance"]) if fit is not None and fit["converged"] else None


def _weighted_points(doc):
    """Points {x, passed: [0/1 ...], weights: [...]}: x, the effective counts (eps n_eff, n_eff) of `weighted`, whether
    every weight is positive, and the smallest (sum w)^2/(sum w^2 * events), 1 for equal weights."""
    if not isinstance(doc, dict) or not isinstance(doc.get("points"), list) or len(doc["points"]) < 3:
        short = isinstance(doc, dict) and isinstance(doc.get("points"), list)
        raise (_ShortScan if short else EfficiencyError)(
            "the input is a JSON object with a list points of at least 3 {x, passed, weights}")
    rows = []
    for pt in doc["points"]:
        passed, weights = _weighted_input(pt)
        s = weighted_summary(passed, weights)
        rows.append((_num(pt.get("x"), "x"), min(s["estimate"], 1.0) * s["n_eff"], s["n_eff"], s["all_weights_positive"],
                     float(weights.sum()) ** 2 / (float(weights @ weights) * len(weights))))
    if len({r[0] for r in rows}) < 3:
        raise _ShortScan("at least 3 distinct x are needed")
    x, k, n, positive, equality = zip(*sorted(rows, key=lambda r: r[0]))
    return list(x), list(k), list(n), all(positive), min(equality)


# ------------------------------------------------------------------------------------------ corrected yield
def _num(v, what, positive=False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or (positive and v <= 0):
        raise EfficiencyError(f"{what} must be a finite{' positive' if positive else ''} number, got {v!r}")
    return float(v)


def corrected_yield(doc, count_model: str = "poisson") -> dict:
    """N = sum_b n_b/eps_b; Var = sum_b var(n_b)/eps_b^2 + g^T V_eps g with g_b = -n_b/eps_b^2."""
    if count_model not in ("poisson", "binomial"):
        raise EfficiencyError("--count-model is poisson or binomial")
    if not isinstance(doc, dict) or not isinstance(doc.get("bins"), list) or not doc["bins"]:
        raise EfficiencyError("the input is a JSON object with a non-empty list bins")
    bins = doc["bins"]
    events = doc.get("events")
    if events is not None:
        if not isinstance(events, list) or any(isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(bins)
                                               for i in events):
            raise EfficiencyError("events lists the efficiency-bin index (0 ... number of bins - 1) of each event")
        if any(isinstance(b, dict) and "n_obs" in b for b in bins):
            raise EfficiencyError("give n_obs per bin or events, not both")
    eff, var_eff, n_obs, from_counts = [], [], [], []
    for j, b in enumerate(bins):
        if not isinstance(b, dict):
            raise EfficiencyError("each bin is an object")
        if events is None:
            nb = b.get("n_obs")
            if isinstance(nb, bool) or not isinstance(nb, int) or nb < 0:
                raise EfficiencyError(f"bin {j}: n_obs must be an integer >= 0")
        else:
            nb = sum(1 for i in events if i == j)
        if "efficiency" in b:
            e = _num(b["efficiency"], f"bin {j} efficiency")
            s = _num(b.get("efficiency_sigma", 0.0), f"bin {j} efficiency_sigma")
            if s < 0:
                raise EfficiencyError(f"bin {j}: efficiency_sigma must be >= 0")
            var_e = s * s
            from_counts.append(False)
        elif "pass" in b and "total" in b:
            kk, mm = _counts(b["pass"], b["total"])
            e = kk / mm
            var_e = e * (1 - e) / mm
            from_counts.append(True)
        else:
            raise EfficiencyError(f"bin {j}: give efficiency (and efficiency_sigma) or pass and total")
        eff.append(e), var_eff.append(var_e), n_obs.append(nb)
    m = len(bins)
    cov_e = np.diag(var_eff)
    if "efficiency_covariance" in doc:
        c = doc["efficiency_covariance"]
        if not (isinstance(c, list) and len(c) == m and all(isinstance(r, list) and len(r) == m for r in c)):
            raise EfficiencyError("efficiency_covariance must be a square matrix with one row per bin")
        cov_e = np.array([[_num(v, "efficiency_covariance entry") for v in r] for r in c])
        d = np.diag(cov_e)                         # judged as a correlation: a small block is not hidden by a large one
        root = np.sqrt(np.where(d > 0, d, 1.0))
        corr = cov_e / root[:, None] / root
        if not np.allclose(corr, corr.T, rtol=1e-10, atol=1e-12):
            raise EfficiencyError("efficiency_covariance must be symmetric")
        if np.any(d < 0) or np.any(cov_e[d == 0]) or np.min(np.linalg.eigvalsh(corr)) < -1e-8:
            raise EfficiencyError("efficiency_covariance is not positive semi-definite (not repaired)")
        var_eff = list(np.diag(cov_e))
    e_arr, n_arr = np.asarray(eff), np.asarray(n_obs, float)
    positive = bool(np.all(e_arr > 0) and np.all(e_arr <= 1))
    out = {"label": LABEL, "bins": m, "count_model": count_model, "efficiency_positive": positive}
    if not positive:
        return out
    yields = n_arr / e_arr
    var_n = n_arr / e_arr ** 2 if count_model == "poisson" else n_arr * (1 - e_arr) / e_arr ** 2
    g = -n_arr / e_arr ** 2
    v_eff = float(g @ cov_e @ g)
    rel = np.sqrt(np.asarray(var_eff)) / e_arr
    out.update({"corrected_yield": float(yields.sum()), "variance_counts": float(var_n.sum()),
                "variance_efficiency": v_eff, "sigma": math.sqrt(float(var_n.sum()) + v_eff),
                "per_bin": [{"n_obs": int(nb), "efficiency": float(e), "efficiency_sigma": float(math.sqrt(ve)),
                             "corrected": float(y), "variance_counts": float(vn),
                             "variance_efficiency": float(gg * gg * ve)}
                            for nb, e, ve, y, vn, gg in zip(n_obs, eff, var_eff, yields, var_n, g)],
                "max_relative_efficiency_sigma": float(rel.max()),
                "efficiency_variance_positive": bool(all(v > 0 for v in var_eff)),
                "variance_note": ("events of one efficiency bin share eps_b: their 1/eps errors add linearly "
                                  "(n_b^2 Var eps_b / eps_b^4); counts and efficiencies are assumed independent; "
                                  + ("counts Poisson: Var n_b/eps_b = n_b/eps_b^2" if count_model == "poisson" else
                                     "counts binomial given the true number: Var = n_b (1 - eps_b)/eps_b^2"))})
    return out


# ------------------------------------------------------------------------------------------------- ratios
def ratio(x, sx, y, sy, rho=0.0, cl=DEFAULT_CL, overlap="disjoint") -> dict:
    if overlap not in ("disjoint", "shared", "subset"):
        raise EfficiencyError("--overlap is disjoint, shared or subset")
    cl = _cl(cl)
    out = _pcl().fieller(x, sx, y, sy, rho, cl)
    out["label"] = LABEL
    out["overlap"] = overlap
    out["rho"] = rho
    return out


def poisson_ratio(n1, n2, exposure1=1.0, exposure2=1.0, cl=DEFAULT_CL) -> dict:
    for v, nm in ((n1, "n1"), (n2, "n2")):
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise EfficiencyError(f"{nm} must be an integer >= 0")
    _num(exposure1, "--exposure1", positive=True), _num(exposure2, "--exposure2", positive=True)
    cl = _cl(cl)
    from core.stats import batch_means
    lo, hi = batch_means.rate_ratio_interval(n1, n2, cl, exposure1, exposure2)
    est = (n1 / exposure1) / (n2 / exposure2) if n2 > 0 else (math.inf if n1 > 0 else None)
    return {"label": LABEL, "n1": n1, "n2": n2, "exposure1": exposure1, "exposure2": exposure2, "cl": cl,
            "estimate": est, "interval": [lo, hi],
            "method": "conditional on n1 + n2: n1 ~ Bin(n1 + n2, p), Clopper-Pearson on p mapped to r = p t2/((1 - p) t1)"}


# ------------------------------------------------------------------------------------------------- driver
def _no_constant(name):
    raise EfficiencyError(f"{name} is not allowed in the input")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, parse_constant=_no_constant)
    except OSError as exc:
        raise EfficiencyError(f"cannot read {path}: {exc}") from None
    except json.JSONDecodeError as exc:
        raise EfficiencyError(f"{path} is not JSON: {exc}") from None


def _merge(first, second):
    """A routed run: the origin's ledger (with its method-switched item) followed by the target's."""
    out = second
    out["assumption_ledger"] = first.ledger() + out.get("assumption_ledger", [])
    if first.warnings:
        out["warnings"] = first.warnings + [w for w in out.get("warnings", []) if w not in first.warnings]
    out["status"] = first.status(out.get("status", "ok"))
    return out


def run_interval(a, opts):
    ctx = _context("interval", opts)
    out = interval(a.k, a.n, a.cl, a.method, not a.no_boundary_modification)
    ctx.check("wald-requested", a.method == "wald")
    ctx.check("boundary-modification", not (a.no_boundary_modification and a.method in ("wilson", "jeffreys")),
              message=("the boundary modification was dropped; at 95% CL Wilson's pointwise coverage then dips to "
                       "about 0.84 near eps = 0 and 1 (about 0.92 with it), Jeffreys likewise" if a.cl >= 0.85 else
                       f"the boundary modification was dropped; at cl = {a.cl} (below 0.85, where Brown-Cai-DasGupta "
                       "did not derive it) it only widens Wilson at x <= x* and Jeffreys at x = 0, 1, n - 1, n, so "
                       "dropping it narrows those intervals"))
    ctx.flip_flopping()
    return ctx.finish(out)


def run_coverage(a, opts):
    ctx = _context("coverage", opts)
    ctx.check("summation-size", a.n if isinstance(a.n, int) else None)
    grid = None
    if a.efficiencies:
        try:
            grid = [float(t) for t in a.efficiencies.split(",")]
        except ValueError:
            raise EfficiencyError("--efficiencies is a comma-separated list of numbers in (0, 1)") from None
    out = coverage(a.n, a.cl, a.method, grid, not a.no_boundary_modification)
    return ctx.finish(out)


def _check_rarer_outcome(ctx, s: dict) -> None:
    counts = {"passing": s["n_eff_kish_pass"], "failing": s["n_eff_kish_fail"]}
    ctx.check("rarer-outcome-effective-count", min(counts.values()), evidence=counts)


def _warn_missing_class(ctx, w, cl: float) -> None:
    """Warn in every run without a declared largest weight; advise --max-weight only where the tool accepts it."""
    advice = ""
    if cl <= MAX_WEIGHT_LEVEL and np.all(w >= 0):
        advice = ("; with a known largest weight of all possible events use weighted --max-weight (studied with 30 to 3000 events, "
                  "a rare class of up to 250 times the common weight, and with larger samples; levels 0.6827 to 0.9973)"
                  + ("" if np.all(w > 0) else ", without the events of weight zero"))
    ctx.check("largest-weight-declared", False, message=ctx.conditions["largest-weight-declared"]["reason"] + advice)


def run_weighted_bootstrap(a, opts, p=None, w=None):
    ctx = _context("weighted-bootstrap", opts)
    if p is None:
        p, w = _weighted_input(_read_json(a.input))
    out = weighted_bootstrap(p, w, a.cl, a.n_boot, a.seed)
    ctx.check("bootstrap-replicates", a.n_boot)
    ctx.check("bootstrap-total-weight-positive", out["bootstrap"]["nonpositive_fraction"])
    lo, hi = out["interval"]
    ctx.check("interval-inside-unit", bool(lo >= 0 and hi <= 1),
              evidence={"interval": out["interval"]})
    _check_rarer_outcome(ctx, out)
    _warn_missing_class(ctx, w, a.cl)
    return ctx.finish(out)


def run_weighted(a, opts):
    ctx = _context("weighted", opts)
    p, w = _weighted_input(_read_json(a.input))
    if a.max_weight is not None:  # before any route: a declaration is used or refused, never dropped
        out = weighted(p, w, a.cl, a.method, a.max_weight)
        ctx.check("largest-weight-declared", True)
        ctx.check("declared-maximum-level", a.cl)
        return ctx.finish(out)
    s = weighted_summary(p, w)
    ctx.check("normal-approximation-requested", a.method == "normal")
    ctx.check("event-weights-positive", s["all_weights_positive"])
    if ctx.fired.get("event-weights-positive") == "route":
        return _merge(ctx, run_weighted_bootstrap(a, opts, p, w))
    _check_rarer_outcome(ctx, s)
    _warn_missing_class(ctx, w, a.cl)
    return ctx.finish(weighted(p, w, a.cl, a.method))


def run_turn_on(a, opts, method="binomial"):
    op = "turn-on" if method == "binomial" else "turn-on-chi2"
    ctx = _context(op, opts)
    given = [getattr(a, name, None) for name in TURN_ON_OPTIONS]
    if method == "binomial" and any(v is not None and v is not False for v in given):
        try:
            return run_turn_on_extended(a, ctx)
        except MemoryError:
            return ctx.finish({"label": LABEL, "fit_converged": False, "parameters": None, "failures": {
                "fits": 1, "interval_roots": 0, "reasons": ["not enough memory: use fewer points, e.g. bins of x"]}}, base="failed")
    xs, ks, ns = _points(_read_json(a.input))
    if method == "chi2":
        mpf = min(min(k, n - k) for k, n in zip(ks, ns))
        ctx.check("chi2-large-counts", mpf)
        if ctx.fired.get("chi2-large-counts") == "route":
            return _merge(ctx, run_turn_on(a, opts, "binomial"))
    out = turn_on(xs, ks, ns, a.cl, a.plateau, a.free_plateau, method)
    ctx.check("scan-crosses-midpoint", out["scan_crosses_midpoint"])
    ctx.check("fit-converged", out["fit_converged"])
    if method == "binomial":
        ctx.check("deviance-gof-asymptotic", out["min_expected_count"])
        if "deviance-gof-asymptotic" in ctx.fired:
            out["goodness_of_fit"]["p_value_asymptotic"] = None
            out["goodness_of_fit"]["note"] = "withheld: an expected count is below the threshold of the chi2 approximation"
    if not out["fit_converged"]:
        out["status"] = "failed"
    return ctx.finish(out)


def run_turn_on_extended(a, ctx):
    """turn-on with any opt-in option: one fit, or one per secondary bin (--secondary-bins)."""
    doc = _read_json(a.input)
    if a.threshold_fraction is not None and a.range is None:
        raise EfficiencyError("--threshold-fraction needs --range: the plateau value is the maximum over the declared range")
    if a.secondary_bins:
        rows = doc.get("bins") if isinstance(doc, dict) else None
        if not isinstance(rows, list) or not rows or any(not isinstance(r, dict) for r in rows):
            raise EfficiencyError("with --secondary-bins the input is a JSON object with a list bins of {bin, points}")
        names = [r.get("bin") for r in rows]
        if any(not isinstance(q, str) or not q.strip() for q in names) or len(set(names)) < len(names):
            raise EfficiencyError("every secondary bin needs its own text label bin")
    else:
        rows, names = [doc], [None]

    def failed(reason):
        return {"fit_converged": False, "parameters": None, "failures": {"fits": 1, "interval_roots": 0, "reasons": [reason]}}
    points: list = []  # per bin (x, k, n, weights positive, equality of the weights), or the reason why it has no fit
    for name, row in zip(names, rows):
        try:
            points.append(_weighted_points(row) if a.weighted_events else (*_points(row), True, 1.0))
        except _ShortScan as exc:
            points.append(exc)
        except EfficiencyError as exc:
            raise EfficiencyError(str(exc) if name is None else f"bin {name!r}: {exc}") from None
    usable = [q for q in points if not isinstance(q, _ShortScan)]
    if not usable:
        raise points[0]
    if a.weighted_events:
        ctx.check("event-weights-positive", all(q[3] for q in usable))
        if not any(q[3] for q in usable):
            return ctx.finish({"label": LABEL, "error": "signed or zero weights have no effective binomial counts"}, base="refused")
        ctx.check("turn-on-effective-trials", min(min(q[2]) for q in usable if q[3]))
        ctx.check("turn-on-weights-comparable", min(q[4] for q in usable if q[3]))
    fits = []
    for q in points:
        if isinstance(q, _ShortScan):
            fits.append(failed(str(q)))
        elif not q[3]:
            fits.append(failed("signed or zero weights have no effective binomial counts"))
        else:
            try:
                fits.append(turn_on_extended(*q[:3], a.cl, a.plateau, a.free_plateau, a.shape or "erf", a.with_falling_edge,
                                             a.range, 0.99 if a.threshold_fraction is None else a.threshold_fraction,
                                             a.shape_spread))
            except _ShortScan as exc:
                if not a.secondary_bins:
                    raise
                fits.append(failed(str(exc)))
    crosses = [f["scan_crosses_midpoint"] for f in fits if "scan_crosses_midpoint" in f]
    apart = {name: bool(f.get("scan_crosses_midpoint")) for name, f in zip(names, fits)} if a.secondary_bins else None
    if any(crosses) and not all(crosses):  # only some bins: these fail, the others keep their results
        ctx.check("scan-crosses-midpoint", None, evidence=apart)
        for f in fits:
            if not f.get("scan_crosses_midpoint", True):
                f.update(failed("the points do not reach below and above half the plateau"))
    elif crosses:
        ctx.check("scan-crosses-midpoint", all(crosses))

    def every(key):
        return all(f[key] for f in fits if f.get(key) is not None)
    without = [name for name, f in zip(names, fits) if f["failures"]["fits"]]
    ctx.check("fit-converged", not without, message=(None if not a.secondary_bins else "no result, or no result of one "
              f"of the shapes, in the bins {', '.join(without)}; the reasons are in their failures"))
    good = [f for f in fits if f["fit_converged"]]
    if good:
        ctx.check("deviance-gof-asymptotic", min(f["min_expected_count"] for f in good))
        for f in good:
            if f["min_expected_count"] < ctx.threshold("deviance-gof-asymptotic"):
                f["goodness_of_fit"].update(p_value_asymptotic=None, note="withheld: an expected count is below the "
                                                                          "threshold of the chi2 approximation")
        with_dof = [f["goodness_of_fit"] for f in good if f["goodness_of_fit"]["dof"] > 0]
        if with_dof:
            ctx.check("deviance-per-degree-of-freedom", max(g["value"] / g["dof"] for g in with_dof))
        ctx.warnings += list(dict.fromkeys(f["amplitude_error_note"] for f in good if "amplitude_error_note" in f))
        if not a.free_plateau and a.range is not None:
            costs = []
            for f, q in zip(fits, points):
                if f["fit_converged"]:
                    costs.append(_fixed_amplitude_cost(*q[:3], a.shape or "erf", a.with_falling_edge,
                                                       f["goodness_of_fit"]["value"]))
                    f["fixed_amplitude_deviance_cost"] = costs[-1]
                    if costs[-1] is None:
                        f["fixed_amplitude_note"] = "not checked: the fit with a free A found no determined minimum"
            found = [c for c in costs if c is not None]
            above = bool(found) and max(found) > ctx.threshold("fixed-amplitude-supported")
            ctx.check("fixed-amplitude-supported", max(found) if above or len(found) == len(costs) else None)
            if len(found) < len(costs):
                ctx.warnings.append("fixed-amplitude-supported: not checked in every fit: a fit with a free A found no "
                                    "determined minimum, so the points do not tell whether the fixed A is right")
        if a.with_falling_edge:
            ctx.check("falling-edge-in-data", every("scan_reaches_falling_midpoint"))
        if a.range is not None:
            ctx.check("threshold-interval-found", all(f["failures"]["interval_roots"] == 0 for f in good))
            ctx.check("range-covered-by-points", every("range_covered_by_points"))
            ctx.check("plateau-reached", min(f["plateau_to_amplitude"] for f in good))
    if a.weighted_events:
        for f, q in zip(fits, points):
            if isinstance(q, _ShortScan):
                continue
            f["effective_counts"] = [{"x": u, "k_eff": v, "n_eff": w} for u, v, w in zip(*q[:3])]
            f["binomial_likelihood"] = "approximate: effective counts (eps n_eff, n_eff) of the weighted events"
    if a.secondary_bins:
        out = {"label": LABEL, "cl": a.cl, "bins": [{"bin": name, **f} for name, f in zip(names, fits)],
               "failures": {key: sum(f["failures"][key] for f in fits) for key in ("fits", "interval_roots")}}
    else:
        out = fits[0]
    return ctx.finish(out)


def run_corrected_yield(a, opts):
    ctx = _context("corrected-yield", opts)
    out = corrected_yield(_read_json(a.input), a.count_model)
    ctx.check("efficiency-positive", out["efficiency_positive"])
    ctx.check("efficiency-relative-precision", out["max_relative_efficiency_sigma"])
    ctx.check("efficiency-variance-positive", out["efficiency_variance_positive"])
    ctx.check("efficiency-sample-independent")
    return ctx.finish(out)


def run_ratio(a, opts):
    ctx = _context("ratio", opts)
    stated = not (a.overlap in ("shared", "subset") and a.rho == 0)
    ctx.check("correlation-stated", stated, evidence={"overlap": a.overlap, "rho": a.rho})
    if "correlation-stated" in ctx.fired:
        return ctx.finish({"label": LABEL, "overlap": a.overlap, "rho": a.rho,
                           "error": "numerator and denominator share events: give their correlation --rho (or use "
                                    "interval for k of n, or weighted)"}, base="refused")
    out = ratio(a.x, a.sx, a.y, a.sy, a.rho, a.cl, a.overlap)
    ctx.check("fieller-bounded", out["fieller"]["kind"] == "bounded", evidence={"kind": out["fieller"]["kind"]})
    ctx.flip_flopping()
    return ctx.finish(out)


def run_poisson_ratio(a, opts):
    ctx = _context("poisson-ratio", opts)
    out = poisson_ratio(a.n1, a.n2, a.exposure1, a.exposure2, a.cl)
    ctx.check("independent-poisson-counts")
    ctx.check("counts-present", a.n1 + a.n2)
    return ctx.finish(out)


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True, parser_class=_Parser)

    def common(p, cl=True):
        if cl:
            p.add_argument("--cl", type=float, default=DEFAULT_CL)
        _applicability().add_argument(p)

    p = sub.add_parser("interval")
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--method", choices=METHODS, default="wilson")
    p.add_argument("--no-boundary-modification", action="store_true")
    common(p)
    p = sub.add_parser("coverage")
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--method", choices=METHODS, default="wilson")
    p.add_argument("--no-boundary-modification", action="store_true")
    p.add_argument("--efficiencies", default=None)
    common(p)
    for name in ("weighted", "weighted-bootstrap"):
        p = sub.add_parser(name)
        p.add_argument("--input", required=True)
        if name == "weighted":
            p.add_argument("--method", choices=WEIGHTED_METHODS, default=None,
                           help=f"default {WEIGHTED_METHODS[0]}; not together with --max-weight")
            p.add_argument("--max-weight", type=float, default=None,
                           help="largest weight any event of the population can have (not the largest in the sample); "
                                "studied at --cl 0.6827 to 0.9973, refused above 0.9973")
        p.add_argument("--n-boot", type=int, default=2000)
        p.add_argument("--seed", type=int, default=1)
        common(p)
    for name in ("turn-on", "turn-on-chi2"):
        p = sub.add_parser(name)
        p.add_argument("--input", required=True)
        p.add_argument("--plateau", type=float, default=1.0)
        p.add_argument("--free-plateau", action="store_true")
        if name == "turn-on":  # no new flag may start with a letter that abbreviates an old one (i, p, f, c, a, h)
            p.add_argument("--shape", choices=TURN_ON_SHAPES, default=None)
            p.add_argument("--range", type=float, nargs=2, metavar=("LOW", "HIGH"), default=None)
            p.add_argument("--threshold-fraction", type=float, default=None)
            for flag in ("--with-falling-edge", "--shape-spread", "--secondary-bins", "--weighted-events"):
                p.add_argument(flag, action="store_true")
        common(p)
    p = sub.add_parser("corrected-yield")
    p.add_argument("--input", required=True)
    p.add_argument("--count-model", choices=("poisson", "binomial"), default="poisson")
    common(p, cl=False)
    p = sub.add_parser("ratio")
    for name in ("x", "sx", "y", "sy"):
        p.add_argument(f"--{name}", type=float, required=True)
    p.add_argument("--overlap", choices=("disjoint", "shared", "subset"), required=True)
    p.add_argument("--rho", type=float, default=0.0)
    common(p)
    p = sub.add_parser("poisson-ratio")
    p.add_argument("--n1", type=int, required=True)
    p.add_argument("--n2", type=int, required=True)
    p.add_argument("--exposure1", type=float, default=1.0)
    p.add_argument("--exposure2", type=float, default=1.0)
    common(p)
    return ap


RUNNERS = {"interval": run_interval, "coverage": run_coverage, "weighted": run_weighted,
           "weighted-bootstrap": run_weighted_bootstrap, "turn-on": run_turn_on,
           "turn-on-chi2": lambda a, o: run_turn_on(a, o, "chi2"), "corrected-yield": run_corrected_yield,
           "ratio": run_ratio, "poisson-ratio": run_poisson_ratio}
EXIT = {"ok": 0, "refused": 1, "failed": 1, "incomplete": 3}


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if np is None:
        print(json.dumps({"status": "rejected", "error": "NumPy and SciPy are required"}))
        return 2
    if hasattr(a, "cl") and not (0 < a.cl < 1):  # also refuses NaN
        print(json.dumps({"status": "rejected", "error": f"--cl must lie in (0, 1), got {a.cl}"}))
        return 2
    try:
        ap = _applicability()
        opts = ap.read_options(a.applicability, EfficiencyError)
        out = RUNNERS[a.command](a, opts)
    except ImportError as exc:  # pragma: no cover
        print(json.dumps({"status": "rejected", "error": f"cannot import a plugin module: {exc}"}))
        return 2
    except (EfficiencyError, ValueError, KeyError, ZeroDivisionError, OverflowError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    except RuntimeError as exc:  # DeclarationMissing is a RuntimeError
        print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                          "error": str(exc)}))
        return 3
    out.setdefault("status", "ok")
    print(json.dumps(out, indent=1))  # unbounded Fieller sets and rate ratios carry Infinity, as pcl_efficiency_ratio.py
    return EXIT.get(out["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
