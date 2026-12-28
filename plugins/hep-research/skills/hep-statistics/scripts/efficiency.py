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
                   at least 5 [Proposal]).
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
def _points(doc) -> tuple[list[float], list[int], list[int]]:
    if not isinstance(doc, dict) or not isinstance(doc.get("points"), list) or len(doc["points"]) < 3:
        raise EfficiencyError("the input is a JSON object with a list points of at least 3 {x, k, n}")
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
        raise EfficiencyError("at least 3 distinct x are needed")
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
