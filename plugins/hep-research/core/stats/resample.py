#!/usr/bin/env python3
"""Resampling: bootstrap (percentile, BCa), block bootstrap (moving block, stationary), m-out-of-n bootstrap,
parametric bootstrap, jackknife and permutation tests, with declared applicability conditions (hep-statistics INF-2).

Every operation resamples a sample of numbers (one sample, or two for permutation) and evaluates a built-in statistic
(mean, median, std, var, quantile, max, min). The randomness is a seeded random.Random, so a run is reproducible from
its seed; every output echoes the seed, the resample count and the configuration. Output is labeled
[General method]; nothing here is the performance of any experiment. Standard library only.

Subcommands:
  bootstrap             i.i.d. bootstrap: estimate, bootstrap standard error and bias, and the percentile or BCa
                        interval (BCa as Efron and Tibshirani 14.3 and 15.4; the quantile rule is linear interpolation,
                        type 7; z0 with the tie convention mean(fraction <, fraction <=); the acceleration from the
                        jackknife). Routes (applicability conditions): a serially correlated ordered sample to
                        block-bootstrap; an extreme-value statistic (max, min) to parametric-bootstrap; the mean of
                        fewer than 10 values to jackknife (its t interval is the Student-t interval of the mean). An
                        estimate near a declared parameter bound warns (interior-parameter): no resampling interval is
                        uniformly valid there; use a Neyman or Feldman-Cousins construction.
  block-bootstrap       moving-block (Kuensch) or stationary (Politis-Romano, circular, geometric block lengths)
                        bootstrap of an ordered series; percentile interval; the block length and its rule are recorded
                        (auto: ceil(1.5 n^(1/3))).
  m-out-of-n            resamples of size m < n (auto m = ceil(n^(2/3))); the interval from the distribution of
                        sqrt(m) (theta*_m - theta_hat), scaled by 1/sqrt(n), intersected with the declared bounds;
                        on explicit request only; near a declared bound it is not uniformly valid and undercovers
                        (boundary-coverage warns; resampling.md gives the measured coverage).
  parametric-bootstrap  resamples drawn from a declared family fitted to the sample (gaussian, exponential,
                        uniform); basic interval (2 theta_hat - quantiles), the percentile interval beside it.
  jackknife             leave-one-out values, jackknife bias and standard error, and the t interval
                        theta_hat +- t_(n-1) SE (for the mean exactly the Student-t interval).
  permutation           two-sample (sign flips of paired differences, or reassignments of the pooled values) test of
                        the difference of a statistic: exact enumeration up to 200000 arrangements (p = k/N), else B
                        random permutations with p = (1 + #{T_b >= T_obs}) / (B + 1), never k/B.

Input (--input JSON): {"sample": [x_1..x_n], "order": "sequential" | "exchangeable", "parameter_bounds"?: {"lower"?,
"upper"?}}; permutation: {"a": [...], "b": [...], "paired": true | false, "order": "sequential" | "exchangeable"}.
"order" has no default: "sequential" means the values are in recording order, so their serial correlation is tested
(lag-1 autocorrelation, z = r1 sqrt(n)); "exchangeable" means the order carries no information. A non-significant
autocorrelation does not establish independence: the data-generating assumption is declared (--applicability
declarations "independent-draws", "stationary-series", "root-n-rate", "exchangeable-under-null").
"parameter_bounds" declares that the estimand is restricted (the estimate is clipped to the bounds).

Usage:
  python3 core/stats/resample.py bootstrap --input sample.json --statistic mean --method bca --cl 0.68 \\
      --resamples 2000 --seed 1
  python3 core/stats/resample.py block-bootstrap --input series.json --statistic mean --scheme moving \\
      --block-length auto --resamples 2000 --seed 1
  python3 core/stats/resample.py jackknife --input sample.json --statistic std --cl 0.95
  python3 core/stats/resample.py permutation --input two.json --statistic mean --alternative two-sided \\
      --resamples 9999 --seed 1
Applicability (hep-statistics R6b pattern): every operation checks the conditions declared in
contracts/tool_contracts/resample.json (through core/stats/applicability_table.json), prints them as
"assumption_ledger" and takes --applicability FILE (hep-statistics reference applicability.md); a route runs the
operation switched to in-process and its output carries "method_switched_from".
Exit codes: 0 ok; 1 refused or failed (an applicability condition: for example a jackknife of a non-smooth statistic,
an undefined BCa correction); 2 rejected input; 3 incomplete (the applicability declaration is missing, a
programming error). Standard library only.
Importable: statistic, bootstrap_replicates, block_replicates, percentile_interval, bca_interval, bca_z0,
bca_acceleration, jackknife_values, lag1, t_quantile, permutation_test, quantile7.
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
import itertools
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist

from core import trace
from core.stats import _caps, _validate, applicability

LABEL = "[General method]"
ENTRY = "core/stats/resample.py"  # the key of this module's declarations in the applicability table
OPERATIONS = ("bootstrap", "block-bootstrap", "m-out-of-n", "parametric-bootstrap", "jackknife", "permutation")
STATISTICS = ("mean", "median", "std", "var", "quantile", "max", "min")
SMOOTH = ("mean", "std", "var")              # smooth functionals: the jackknife is consistent for these only
EXTREME = ("max", "min")                     # extreme-value statistics: the n-out-of-n bootstrap is inconsistent
FAMILIES = ("gaussian", "exponential", "uniform")
MAX_RESAMPLES = 100_000                      # resample counts are partitioned, never lifted
MAX_DRAWS = 50_000_000                       # resamples x sample size: the validated runtime (overridable)
MAX_SAMPLE = 1_000_000
EPS = 2.220446049250313e-16
EXACT_MAX = 200_000                          # exact permutation enumeration up to this many arrangements
MIN_RESAMPLES = 100
_N = NormalDist()


class ResampleError(ValueError):
    """Raised for malformed input, an unknown statistic or a count out of range (rejected, exit 2)."""


# ----------------------------------------------------------------------------- statistics
def _mean(x) -> float:
    return math.fsum(x) / len(x)


def _var(x) -> float:
    n = len(x)
    if n < 2:
        return float("nan")
    m = _mean(x)
    return math.fsum((v - m) ** 2 for v in x) / (n - 1)


def quantile7(sorted_values, p: float) -> float:
    """Quantile of sorted values by linear interpolation (Hyndman-Fan type 7, the default of R, NumPy and SciPy):
    h = (B - 1) p, x[floor h] + (h - floor h) (x[floor h + 1] - x[floor h])."""
    b = len(sorted_values)
    if b == 1:
        return float(sorted_values[0])
    h = (b - 1) * min(max(p, 0.0), 1.0)
    lo = math.floor(h)
    if lo >= b - 1:
        return float(sorted_values[-1])
    return sorted_values[lo] + (h - lo) * (sorted_values[lo + 1] - sorted_values[lo])


def statistic(name: str, q: float | None = None):
    """The built-in statistic `name` as a function of a list of numbers."""
    if name == "mean":
        return _mean
    if name == "median":
        return lambda x: quantile7(sorted(x), 0.5)
    if name == "std":
        return lambda x: math.sqrt(_var(x))
    if name == "var":
        return _var
    if name == "quantile":
        if q is None or not 0.0 < q < 1.0:
            raise ResampleError("--quantile must be in (0, 1) with --statistic quantile")
        return lambda x: quantile7(sorted(x), q)
    if name == "max":
        return max
    if name == "min":
        return min
    raise ResampleError(f"unknown statistic {name!r}; one of {', '.join(STATISTICS)}")


# ----------------------------------------------------------------------------- resampling engines
def bootstrap_replicates(x, stat, resamples: int, rng: random.Random, size: int | None = None) -> list[float]:
    """resamples values of stat on i.i.d. resamples (with replacement) of x, of size `size` (default len(x))."""
    k = len(x) if size is None else size
    return [stat(rng.choices(x, k=k)) for _ in _caps.timed_range(resamples, "bootstrap resamples")]


def default_block_length(n: int) -> int:
    """The declared rule l = ceil(1.5 n^(1/3)) (Hall, Horowitz and Jing 1995 order n^(1/3) for variances and
    distribution functions); at most n."""
    return max(1, min(n, math.ceil(1.5 * n ** (1.0 / 3.0))))


def moving_block_resample(x, length: int, rng: random.Random) -> list:
    """ceil(n / l) overlapping blocks of length l with uniform starts in [0, n - l], joined and cut to n."""
    n = len(x)
    out: list = []
    while len(out) < n:
        s = rng.randrange(n - length + 1)
        out.extend(x[s:s + length])
    return out[:n]


def stationary_resample(x, mean_length: float, rng: random.Random) -> list:
    """Politis-Romano stationary bootstrap: blocks with uniform starts on the circle and geometric lengths of mean l."""
    n = len(x)
    xx = list(x) + list(x)
    p = 1.0 / mean_length
    out: list = []
    while len(out) < n:
        s = rng.randrange(n)
        if p >= 1.0:
            length = 1
        else:
            u = 1.0 - rng.random()  # in (0, 1]
            length = 1 + int(math.log(u) / math.log1p(-p))
        out.extend(xx[s:s + min(length, n)])
    return out[:n]


def block_replicates(x, stat, resamples: int, length: int, scheme: str, rng: random.Random) -> list[float]:
    draw = moving_block_resample if scheme == "moving" else stationary_resample
    return [stat(draw(x, length, rng)) for _ in _caps.timed_range(resamples, "block bootstrap resamples")]


def percentile_interval(replicates, cl: float) -> tuple[float, float]:
    s = sorted(replicates)
    a = (1.0 - cl) / 2.0
    return quantile7(s, a), quantile7(s, 1.0 - a)


def jackknife_values(x, stat) -> list[float]:
    """stat of each leave-one-out sample."""
    return [stat(x[:i] + x[i + 1:]) for i in range(len(x))]


def bca_z0(replicates, theta_hat: float) -> float:
    """Bias correction z0 = Phi^-1 of the mean of the fractions theta* < theta_hat and theta* <= theta_hat (the tie
    convention of SciPy); +-inf when every replicate lies on one side."""
    b = len(replicates)
    frac = (sum(1 for t in replicates if t < theta_hat) + sum(1 for t in replicates if t <= theta_hat)) / (2.0 * b)
    if frac <= 0.0:
        return -math.inf
    if frac >= 1.0:
        return math.inf
    return _N.inv_cdf(frac)


def bca_acceleration(jack) -> float:
    """a = sum d^3 / (6 (sum d^2)^(3/2)), d_i = mean(jack) - jack_i; NaN when every jackknife value is equal."""
    m = math.fsum(jack) / len(jack)
    d = [m - v for v in jack]
    s2 = math.fsum(v * v for v in d)
    if s2 <= 0.0:
        return float("nan")
    return math.fsum(v ** 3 for v in d) / (6.0 * s2 ** 1.5)


def bca_interval(replicates, theta_hat: float, jack, cl: float) -> dict:
    """BCa endpoints (NaN when z0 or a is not finite) with the adjusted levels, z0 and a."""
    z0, a = bca_z0(replicates, theta_hat), bca_acceleration(jack)
    out = {"z0": z0, "acceleration": a}
    if not (math.isfinite(z0) and math.isfinite(a)):
        return dict(out, low=float("nan"), high=float("nan"), alpha_low=None, alpha_high=None)
    za = _N.inv_cdf((1.0 - cl) / 2.0)
    levels = []
    for z in (za, -za):
        num = z0 + z
        levels.append(_N.cdf(z0 + num / (1.0 - a * num)))
    s = sorted(replicates)
    return dict(out, low=quantile7(s, levels[0]), high=quantile7(s, levels[1]), alpha_low=levels[0],
                alpha_high=levels[1])


def lag1(x) -> dict:
    """Lag-1 autocorrelation r1 of a series, z = r1 sqrt(n) and its two-sided normal p-value (independence null)."""
    n = len(x)
    m = _mean(x)
    den = math.fsum((v - m) ** 2 for v in x)
    if den <= 0.0:
        return {"r1": 0.0, "z": 0.0, "p": 1.0}
    r1 = math.fsum((x[t] - m) * (x[t + 1] - m) for t in range(n - 1)) / den
    z = r1 * math.sqrt(n)
    return {"r1": r1, "z": z, "p": math.erfc(abs(z) / math.sqrt(2.0))}


def _skewness(x) -> float:
    n, m = len(x), _mean(x)
    m2 = math.fsum((v - m) ** 2 for v in x) / n
    if m2 <= 0.0:
        return 0.0
    return math.fsum((v - m) ** 3 for v in x) / n / m2 ** 1.5


# ----------------------------------------------------------------------------- Student t (standard library)
def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction of the regularized incomplete beta function (modified Lentz)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-16:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    if x < (a + 1.0) / (a + b + 2.0):
        return math.exp(lbt) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbt) * _betacf(b, a, 1.0 - x) / b


def t_cdf(t: float, df: float) -> float:
    tail = 0.5 * _betainc(df / 2.0, 0.5, df / (df + t * t))
    return 1.0 - tail if t > 0 else tail


def t_quantile(p: float, df: float) -> float:
    """Quantile of Student's t with df degrees of freedom (bracketing and bisection on the CDF, to 1e-13)."""
    if not 0.0 < p < 1.0:
        raise ResampleError("t quantile level must be in (0, 1)")
    if p == 0.5:
        return 0.0
    if p < 0.5:
        return -t_quantile(1.0 - p, df)
    hi = 1.0
    while t_cdf(hi, df) < p:
        hi *= 2.0
    lo = 0.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo <= 1e-13 * max(1.0, hi):
            break
    return 0.5 * (lo + hi)


# ----------------------------------------------------------------------------- permutation
def common_grid(values):
    """(m, step) with values = min + m step within the rounding of the values, m whole numbers from 0; None without such a
    step. Values read or computed on a grid (0.1 near 1000, milliseconds near 1.7e9) are off it by a rounding that hides
    ties between their differences; whole numbers have none. The step is the greatest common divisor of the gaps, with
    the error of each estimate carried along; it is accepted only when it is well above that error, so replacing a value
    by its grid point changes nothing beyond its rounding."""
    def rounding(v, w):
        return 2.0 * EPS * max(abs(v), abs(w))
    u = sorted(set(values))
    gaps = [(w - v, rounding(v, w)) for v, w in zip(u, u[1:])]
    real = [(d, e) for d, e in gaps if d > e]
    if not real:
        return [0] * len(values), 1.0
    step, err = min(real)
    for _ in range(200):
        for d, e in real:
            q = round(d / step)
            rest, noise = abs(d - q * step), e + q * err
            if rest > noise:
                step, err = rest, noise
                break
            if e < q * err:
                step, err = d / q, e / q
        else:
            break
        if step <= 8.0 * err:
            return None
    else:
        return None
    if step <= 8.0 * max(e for _, e in gaps):
        return None
    place, at = {u[0]: 0}, 0
    for v, (d, e) in zip(u[1:], gaps):
        at += round(d / step) if d > e else 0
        place[v] = at
    step, slack = (u[-1] - u[0]) / at, rounding(u[-1], u[0])
    if any(abs(v - u[0] - m * step) > 2.0 * (rounding(v, u[0]) + slack) for v, m in place.items()):
        return None
    # the shortest decimal within the error, so that the coordinates of an event keep a common step
    step = next(w for w in (float(f"{step:.{k}g}") for k in range(1, 18)) if abs(w - step) * at <= slack)
    return [place[v] for v in values], step


def tie_tolerance(t_obs: float, *sizes: float) -> float:
    """The difference below which a permuted statistic counts as equal to the observed one: the rounding of the arithmetic,
    1e-12 of the observed one and 1e-14 of `sizes`, the statistic of the two samples and of all data. It scales with the
    unit of the data; a fixed tolerance would make every arrangement of data in a small unit a tie. The common offset of
    the values is taken out before: a tolerance that grew with it would make small differences ties."""
    return 1e-12 * abs(t_obs) + 1e-14 * max(map(abs, sizes))


def permutation_test(a, b, stat, paired: bool, alternative: str, resamples: int, rng: random.Random) -> dict:
    """Permutation test of the difference stat(b) - stat(a) (paired: stat of the differences b - a under sign flips).
    Exact enumeration up to EXACT_MAX arrangements (p = k / N, the identity included, as compare_model_runs.py of
    hep-ml); otherwise resamples random arrangements and p = (1 + k) / (B + 1)."""
    pooled, na = [*a, *b], len(a)
    grid = common_grid(pooled)
    printed = stat([bv - av for av, bv in zip(a, b)]) if paired else stat(b) - stat(a)
    if grid is not None:        # exact differences, so that ties are ties
        pooled = [float(m) for m in grid[0]]
    elif not paired:
        low = min(pooled)
        pooled = [v - low for v in pooled]
    if paired:
        d = [bv - av for av, bv in zip(pooled[:na], pooled[na:])]
        t_obs = stat(d)
        eps = tie_tolerance(t_obs, stat([abs(v) for v in d]))
        total = 2 ** len(d)
        exact = total <= EXACT_MAX

        def paired_arrangements():
            if exact:
                for signs in itertools.product((1.0, -1.0), repeat=len(d)):
                    yield stat([s * v for s, v in zip(signs, d)])
            else:
                for _ in _caps.timed_range(resamples, "permutation resamples"):
                    yield stat([v if rng.random() < 0.5 else -v for v in d])
        values = paired_arrangements()
    else:
        t_obs = stat(pooled[na:]) - stat(pooled[:na])
        eps = tie_tolerance(t_obs, stat(pooled[na:]), stat(pooled[:na]), stat(pooled))
        total = math.comb(len(pooled), na)
        exact = total <= EXACT_MAX

        def pooled_arrangements():
            if exact:
                for idx in itertools.combinations(range(len(pooled)), na):
                    chosen = set(idx)
                    xa = [pooled[i] for i in idx]
                    xb = [pooled[i] for i in range(len(pooled)) if i not in chosen]
                    yield stat(xb) - stat(xa)
            else:
                work = list(pooled)
                for _ in _caps.timed_range(resamples, "permutation resamples"):
                    rng.shuffle(work)
                    yield stat(work[na:]) - stat(work[:na])
        values = pooled_arrangements()
    if alternative == "two-sided":
        hit = lambda t: abs(t) >= abs(t_obs) - eps  # noqa: E731
    elif alternative == "greater":
        hit = lambda t: t >= t_obs - eps  # noqa: E731
    else:
        hit = lambda t: t <= t_obs + eps  # noqa: E731
    k = count = 0
    for t in values:
        count += 1
        k += hit(t)
    if exact:
        return {"statistic_observed": printed, "p_value": k / count, "method": "exact", "arrangements": count,
                "exceedances": k, "smallest_reportable_p": 1.0 / count}
    return {"statistic_observed": printed, "p_value": (1 + k) / (count + 1), "method": "monte-carlo",
            "arrangements": count, "arrangements_total": total, "exceedances": k,
            "smallest_reportable_p": 1.0 / (count + 1),
            "p_value_rule": "(1 + #{T_b >= T_obs}) / (B + 1)"}


# ----------------------------------------------------------------------------- input
def _numbers(v, name: str, low: int = 2) -> list[float]:
    if not (isinstance(v, list) and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
                                        for x in v)):
        raise ResampleError(f"{name} must be a list of finite numbers")
    if not low <= len(v) <= MAX_SAMPLE:
        raise ResampleError(f"{name} must hold {low} to {MAX_SAMPLE} values")
    return [float(x) for x in v]


def load_input(path: str, two_sample: bool) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ResampleError(f"cannot read {path}: {exc}") from None
    if not isinstance(doc, dict):
        raise ResampleError("the input is a JSON object")
    keys = {"a", "b", "paired", "order"} if two_sample else {"sample", "order", "parameter_bounds"}
    extra = sorted(set(doc) - keys)
    if extra:
        raise ResampleError(f"unknown input fields {extra}; allowed: {sorted(keys)}")
    if doc.get("order") not in ("sequential", "exchangeable"):
        raise ResampleError('order is required: "sequential" (recording order, serial correlation tested) or '
                            '"exchangeable" (the order carries no information); there is no default')
    out = {"order": doc["order"]}
    if two_sample:
        if not isinstance(doc.get("paired"), bool):
            raise ResampleError("paired is required: true (paired values, sign flips) or false (two samples)")
        out.update(a=_numbers(doc.get("a"), "a"), b=_numbers(doc.get("b"), "b"), paired=doc["paired"])
        if out["paired"] and len(out["a"]) != len(out["b"]):
            raise ResampleError("paired samples a and b must have the same length")
        return out
    out["sample"] = _numbers(doc.get("sample"), "sample")
    bounds = doc.get("parameter_bounds")
    if bounds is not None:
        if not (isinstance(bounds, dict) and bounds and set(bounds) <= {"lower", "upper"}):
            raise ResampleError("parameter_bounds is an object with lower and/or upper")
        lo = _validate.number(bounds["lower"], "parameter_bounds.lower", error=ResampleError) if "lower" in bounds else None
        hi = _validate.number(bounds["upper"], "parameter_bounds.upper", error=ResampleError) if "upper" in bounds else None
        if lo is not None and hi is not None and not lo < hi:
            raise ResampleError("parameter_bounds.lower must be below upper")
        out["bounds"] = (lo, hi)
    return out


def _clip(v: float, bounds) -> float:
    if bounds is None:
        return v
    lo, hi = bounds
    if lo is not None and v < lo:
        return lo
    if hi is not None and v > hi:
        return hi
    return v


def _sd(values) -> float:
    return math.sqrt(_var(values)) if len(values) > 1 else 0.0


# ----------------------------------------------------------------------------- operations
class Run:
    """One CLI run: the options, the input and one applicability context per operation it executes."""

    def __init__(self, args, options: dict):
        self.args, self.options = args, options
        self.contexts: list[applicability.Context] = []
        self.used_conditions: set[str] = set()

    def context(self, op: str) -> applicability.Context:
        decl = applicability.load(ENTRY, op)
        own = {c["id"] for c in decl.get("conditions", [])}
        opts = dict(self.options, overrides=[o for o in self.options["overrides"] if o["condition"] in own])
        self.used_conditions |= own
        ctx = applicability.Context(decl, opts, error=ResampleError)
        if self.contexts:  # evidence items are recorded once, by the first operation
            ctx.items = [i for i in ctx.items if i["source"] != "user-declaration"]
        self.contexts.append(ctx)
        return ctx

    def check_overrides(self) -> None:
        unknown = sorted({o["condition"] for o in self.options["overrides"]} - self.used_conditions)
        if unknown:
            raise ResampleError(f"override of {unknown}: no such applicability condition of the operations run")


def _stat_of(args):
    return statistic(args.statistic, getattr(args, "quantile", None))


def _common_checks(ctx, x) -> None:
    ctx.check("sample-varies", len(set(x)) > 1, evidence={"distinct_values": min(len(set(x)), 2)},
              message="every value is the same: no resampling distribution exists")


def _serial(ctx, x, order: str, cond: str = "serial-correlation"):
    if order != "sequential":
        return None
    t = lag1(x)
    return ctx.check(cond, t["p"], evidence={"r1": t["r1"], "z": t["z"], "p": t["p"]},
                     message=f"lag-1 autocorrelation r1 = {t['r1']:.4g} (z = {t['z']:.3g}, p = {t['p']:.3g}): the "
                             "values are serially correlated")


def _summary(reps, theta_hat: float) -> dict:
    return {"standard_error": _sd(reps), "bias": math.fsum(reps) / len(reps) - theta_hat}


def _draws_cap(op: str, resamples: int, n: int) -> None:
    if resamples * n > MAX_DRAWS:
        _caps.exceed(f"{op} draws", resamples * n, MAX_DRAWS, ResampleError,
                     f"resamples x sample size must be at most {MAX_DRAWS:g}")


def _resamples(v) -> int:
    if isinstance(v, int) and not isinstance(v, bool) and v > MAX_RESAMPLES:
        _caps.refuse("resamples", v, MAX_RESAMPLES, ResampleError, f"at most {MAX_RESAMPLES} resamples per run",
                     "partitioning")
    return _validate.toy_count(v, MIN_RESAMPLES, MAX_RESAMPLES, error=ResampleError)


def _cl(v) -> float:
    if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0.0 < v < 1.0):
        raise ResampleError("--cl must be in (0, 1)")
    return float(v)


def op_bootstrap(run: Run, doc: dict) -> dict:
    args = run.args
    ctx = run.context("bootstrap")
    x, stat, cl = doc["sample"], _stat_of(args), _cl(args.cl)
    seed, b = _validate.seed(args.seed, error=ResampleError), _resamples(args.resamples)
    n = len(x)
    _common_checks(ctx, x)
    item = ctx.check("smooth-statistic", args.statistic not in EXTREME, evidence={"statistic": args.statistic},
                     message=f"{args.statistic} is an extreme-value statistic: the nonparametric bootstrap is "
                             "inconsistent for it")
    if item["action"] == "method-switched":
        return _switch(run, "parametric-bootstrap", doc, "bootstrap")
    if args.statistic == "mean":
        item = ctx.check("small-sample-mean", n, message=f"{n} values: the percentile bootstrap of a mean undercovers "
                                                          "below 10 values (compare_model_runs.py of hep-ml)")
        if item["action"] == "method-switched":
            return _switch(run, "jackknife", doc, "bootstrap")
    else:
        ctx.check("small-sample", n, message=f"{n} values: the bootstrap undercovers at so few values")
    item = _serial(ctx, x, doc["order"])
    if item is not None and item["action"] == "method-switched":
        return _switch(run, "block-bootstrap", doc, "bootstrap")
    ctx.check("independent-draws", message="the values are assumed to be independent draws from one distribution; "
                                           "nothing here establishes it (declare independent-draws)")
    _draws_cap("bootstrap", b, n)
    rng = random.Random(seed)
    theta_raw = stat(x)
    reps_raw = bootstrap_replicates(x, stat, b, rng)
    bounds = doc.get("bounds")
    if bounds is not None:
        se = _sd(reps_raw)
        dist = min([abs(theta_raw - v) for v in bounds if v is not None] or [math.inf])
        dist_se = dist / se if se > 0 else (1e300 if dist > 0 else 0.0)
        if theta_raw < (bounds[0] if bounds[0] is not None else -math.inf) or \
                theta_raw > (bounds[1] if bounds[1] is not None else math.inf):
            dist_se = 0.0
        ctx.check("interior-parameter", dist_se,
                  message=f"the estimate is {dist_se:.3g} bootstrap standard errors from a declared bound: the "
                          "bootstrap is inconsistent at a parameter boundary (Andrews 2000) and no resampling interval "
                          "is uniformly valid there; use a Neyman or Feldman-Cousins construction with toys at the "
                          "hypothesized value (poisson_diagnostics.py fc-interval, likelihood_limits.py)")
    theta_hat = _clip(theta_raw, bounds)
    reps = [_clip(v, bounds) for v in reps_raw]
    ctx.check("enough-resamples", b, message=f"{b} resamples: interval endpoints need at least 1000")
    ctx.check("validated-sample-size", n, message=f"{n} values: the coverage was measured at n >= 100 (BCa undercovers "
                                                  "by order 1/n below; resampling.md records the measured coverage)")
    ctx.check("moderate-skewness", abs(_skewness(x)), evidence={"abs_skewness": abs(_skewness(x))},
              message="strongly skewed sample: the bootstrap interval undercovers at moderate n (measured coverage in "
                      "resampling.md)")
    out = {"operation": "bootstrap", "statistic": args.statistic, "n": n, "estimate": theta_hat, "cl": cl,
           "resamples": b, "seed": seed, "interval_method": args.method, **_summary(reps, theta_hat)}
    if args.statistic == "quantile":
        out["quantile"] = args.quantile
    if args.method == "percentile":
        lo, hi = percentile_interval(reps, cl)
        ctx.check("nondegenerate-distribution", len(set(reps)) > 1, evidence={"distinct_replicates": len(set(reps))},
                  message="every bootstrap replicate is equal: the interval is a point, not a confidence interval")
        out["interval"] = {"low": lo, "high": hi}
    else:
        jack = [_clip(v, bounds) for v in jackknife_values(x, stat)]
        res = bca_interval(reps, theta_hat, jack, cl)
        ok = math.isfinite(res["low"]) and math.isfinite(res["high"])
        ctx.check("bca-defined", ok, evidence={"z0": _num_or_text(res["z0"]),
                                               "acceleration": _num_or_text(res["acceleration"])},
                  message="the BCa correction is undefined (every replicate on one side of the estimate, or equal "
                          "jackknife values)")
        out.update(interval={"low": res["low"] if ok else None, "high": res["high"] if ok else None},
                   z0=_num_or_text(res["z0"]), acceleration=_num_or_text(res["acceleration"]),
                   adjusted_levels=[res["alpha_low"], res["alpha_high"]],
                   quantile_rule="linear interpolation (type 7)", z0_ties="mean of fractions < and <=")
    return out


def _num_or_text(v):
    return v if isinstance(v, (int, float)) and math.isfinite(v) else str(v)


def _block_length(arg, n: int) -> tuple[int, str]:
    if arg in (None, "auto"):
        return default_block_length(n), "auto: ceil(1.5 n^(1/3))"
    try:
        length = int(arg)
    except ValueError:
        raise ResampleError("--block-length is a positive integer or auto") from None
    if not 1 <= length <= n:
        raise ResampleError(f"--block-length must be in [1, {n}]")
    return length, "declared by the user"


def op_block(run: Run, doc: dict) -> dict:
    args = run.args
    ctx = run.context("block-bootstrap")
    x, stat, cl = doc["sample"], _stat_of(args), _cl(args.cl)
    seed, b = _validate.seed(args.seed, error=ResampleError), _resamples(args.resamples)
    n = len(x)
    _common_checks(ctx, x)
    scheme = getattr(args, "scheme", None) or "moving"
    length, rule = _block_length(getattr(args, "block_length", None), n)
    ctx.check("smooth-statistic", args.statistic not in EXTREME, evidence={"statistic": args.statistic},
              message=f"{args.statistic} is an extreme-value statistic: the block bootstrap is inconsistent for it, "
                      "and an i.i.d. parametric family ignores the serial dependence")
    if ctx.fired.get("smooth-statistic") == "refuse":
        return {"operation": "block-bootstrap", "statistic": args.statistic, "n": n, "estimate": None, "interval": None,
                "seed": seed, "resamples": b}
    ctx.check("blocks-per-sample", n / length, evidence={"blocks": n / length, "block_length": length},
              message=f"only {n / length:.3g} blocks of length {length}: too few blocks for the resampling distribution")
    ctx.check("stationary-series", message="the block bootstrap assumes a stationary, weakly dependent series; "
                                           "declare stationary-series")
    t = lag1(x)
    ctx.check("validated-dependence", t["r1"], evidence={"r1": t["r1"]},
              message=f"lag-1 autocorrelation {t['r1']:.3g}: coverage of the moving-block percentile interval is "
                      "validated up to 0.3 at 95% CL and only up to 0.2 at 68% CL (it undercovers at stronger "
                      "dependence; resampling.md)")
    ctx.check("validated-sample-size", n, message=f"{n} values: the block-bootstrap coverage was measured at n >= 2000 "
                                                  "(resampling.md)")
    _draws_cap("block-bootstrap", b, n)
    rng = random.Random(seed)
    theta = stat(x)
    reps = block_replicates(x, stat, b, length, scheme, rng)
    ctx.check("enough-resamples", b, message=f"{b} resamples: interval endpoints need at least 1000")
    lo, hi = percentile_interval(reps, cl)
    out = {"operation": "block-bootstrap", "statistic": args.statistic, "n": n, "estimate": theta, "cl": cl,
           "resamples": b, "seed": seed, "interval_method": "percentile", "interval": {"low": lo, "high": hi},
           "block": {"scheme": scheme, "length": length, "rule": rule,
                     "meaning": "fixed block length" if scheme == "moving" else "mean of geometric block lengths"},
           **_summary(reps, theta)}
    if args.statistic == "quantile":
        out["quantile"] = args.quantile
    return out


def op_m_out_of_n(run: Run, doc: dict) -> dict:
    args = run.args
    ctx = run.context("m-out-of-n")
    x, stat, cl = doc["sample"], _stat_of(args), _cl(args.cl)
    seed, b = _validate.seed(args.seed, error=ResampleError), _resamples(args.resamples)
    n = len(x)
    _common_checks(ctx, x)
    marg = getattr(args, "m", None)
    if marg in (None, "auto"):
        m, rule = max(2, math.ceil(n ** (2.0 / 3.0))), "auto: ceil(n^(2/3))"
    else:
        try:
            m = int(marg)
        except ValueError:
            raise ResampleError("--m is an integer in [2, n] or auto") from None
        if not 2 <= m <= n:
            raise ResampleError(f"--m must be in [2, {n}]")
        rule = "declared by the user"
    ctx.check("m-fraction", m / n, evidence={"m": m, "n": n},
              message=f"m/n = {m / n:.3g}: the m-out-of-n bootstrap needs m small against n (m/n -> 0)")
    ctx.check("root-n-rate", message="the interval scales the root sqrt(m)(theta*_m - theta_hat) by 1/sqrt(n): the "
                                     "estimator is assumed to converge at rate sqrt(n); declare root-n-rate")
    ctx.check("independent-draws", message="the values are assumed to be independent draws from one distribution; "
                                           "nothing here establishes it (declare independent-draws)")
    _draws_cap("m-out-of-n", b, m)
    bounds = doc.get("bounds")
    rng = random.Random(seed)
    theta = _clip(stat(x), bounds)
    reps = [_clip(v, bounds) for v in bootstrap_replicates(x, stat, b, rng, size=m)]
    if bounds is not None:
        se = _sd(reps) * math.sqrt(m / n)
        dist = min([abs(theta - v) for v in bounds if v is not None] or [math.inf])
        dist_se = dist / se if se > 0 else (1e300 if dist > 0 else 0.0)
        ctx.check("boundary-coverage", dist_se,
                  message=f"the estimate is {dist_se:.3g} standard errors from a declared bound: the equal-tailed "
                          "m-out-of-n interval is not uniformly valid near a bound and undercovers (measured for the "
                          "mean of 400 Gaussian values at 95% CL: about 0.53 to 0.77 for a true value 0.5 to 3 "
                          "standard errors from the bound; resampling.md); use a Neyman or Feldman-Cousins construction")
    roots = sorted(math.sqrt(m) * (v - theta) for v in reps)
    a = (1.0 - cl) / 2.0
    lo, hi = theta - quantile7(roots, 1.0 - a) / math.sqrt(n), theta - quantile7(roots, a) / math.sqrt(n)
    lo, hi = _clip(lo, bounds), _clip(hi, bounds)
    ctx.check("enough-resamples", b, message=f"{b} resamples: interval endpoints need at least 1000")
    return {"operation": "m-out-of-n", "statistic": args.statistic, "n": n, "m": m, "m_rule": rule, "estimate": theta,
            "cl": cl, "resamples": b, "seed": seed, "interval": {"low": lo, "high": hi},
            "interval_method": "subsampling root sqrt(m)(theta*_m - theta_hat), scaled by 1/sqrt(n)",
            "bounds": list(bounds) if bounds else None, "standard_error_m_scaled": _sd(reps) * math.sqrt(m / n)}


def _fit_family(family: str, x) -> dict:
    if family == "gaussian":
        return {"mean": _mean(x), "sd": _sd(x)}
    if family == "exponential":
        if min(x) < 0.0:
            raise ResampleError("the exponential family needs non-negative values")
        return {"scale": _mean(x)}
    return {"lower": min(x), "upper": max(x)}


def _draw_family(family: str, par: dict, n: int, rng: random.Random) -> list[float]:
    if family == "gaussian":
        return [rng.gauss(par["mean"], par["sd"]) for _ in range(n)]
    if family == "exponential":
        return [rng.expovariate(1.0 / par["scale"]) for _ in range(n)]
    return [rng.uniform(par["lower"], par["upper"]) for _ in range(n)]


def op_parametric(run: Run, doc: dict) -> dict:
    args = run.args
    ctx = run.context("parametric-bootstrap")
    x, stat, cl = doc["sample"], _stat_of(args), _cl(args.cl)
    seed, b = _validate.seed(args.seed, error=ResampleError), _resamples(args.resamples)
    family = getattr(args, "family", None)
    if family is None:
        raise ResampleError("the parametric bootstrap needs --family (gaussian, exponential or uniform); an "
                            "extreme-value statistic routes here, so give --family with bootstrap too")
    n = len(x)
    _common_checks(ctx, x)
    ctx.check("independent-draws", message="the values are assumed to be independent draws from the declared family; "
                                           "nothing here establishes it (declare independent-draws)")
    par = _fit_family(family, x)
    _draws_cap("parametric-bootstrap", b, n)
    rng = random.Random(seed)
    theta = stat(x)
    reps = [stat(_draw_family(family, par, n, rng)) for _ in _caps.timed_range(b, "parametric bootstrap resamples")]
    ctx.check("enough-resamples", b, message=f"{b} resamples: interval endpoints need at least 1000")
    plo, phi = percentile_interval(reps, cl)
    return {"operation": "parametric-bootstrap", "statistic": args.statistic, "n": n, "estimate": theta, "cl": cl,
            "family": family, "fitted": par, "resamples": b, "seed": seed,
            "interval": {"low": 2 * theta - phi, "high": 2 * theta - plo}, "interval_method": "basic",
            "percentile_interval": {"low": plo, "high": phi}, **_summary(reps, theta)}


def op_jackknife(run: Run, doc: dict) -> dict:
    args = run.args
    ctx = run.context("jackknife")
    x, stat, cl = doc["sample"], _stat_of(args), _cl(args.cl)
    n = len(x)
    _common_checks(ctx, x)
    ctx.check("smooth-statistic", args.statistic in SMOOTH, evidence={"statistic": args.statistic},
              message=f"the jackknife standard error of {args.statistic} is inconsistent (a non-smooth statistic); "
                      "use bootstrap")
    if ctx.fired.get("smooth-statistic") == "refuse":
        return {"operation": "jackknife", "statistic": args.statistic, "n": n, "estimate": None, "interval": None}
    _serial(ctx, x, doc["order"])
    ctx.check("independent-draws", message="the values are assumed to be independent draws from one distribution; "
                                           "nothing here establishes it (declare independent-draws)")
    theta = stat(x)
    jack = jackknife_values(x, stat)
    jbar = math.fsum(jack) / n
    se = math.sqrt((n - 1) / n * math.fsum((v - jbar) ** 2 for v in jack))
    bias = (n - 1) * (jbar - theta)
    tq = t_quantile(1.0 - (1.0 - cl) / 2.0, n - 1)
    return {"operation": "jackknife", "statistic": args.statistic, "n": n, "estimate": theta, "cl": cl,
            "standard_error": se, "bias": bias, "bias_corrected_estimate": theta - bias,
            "interval": {"low": theta - tq * se, "high": theta + tq * se},
            "interval_method": "t interval theta_hat +- t_(n-1) SE_jackknife (for the mean the Student-t interval)",
            "t_quantile": tq, "degrees_of_freedom": n - 1}


def op_permutation(run: Run, doc: dict) -> dict:
    args = run.args
    ctx = run.context("permutation")
    if args.statistic not in ("mean", "median"):
        raise ResampleError("permutation tests the difference of mean or median")
    stat = statistic(args.statistic)
    seed, b = _validate.seed(args.seed, error=ResampleError), _resamples(args.resamples)
    a, bb, paired = doc["a"], doc["b"], doc["paired"]
    pooled = a + bb
    ctx.check("sample-varies", len(set(pooled)) > 1, evidence={"distinct_values": min(len(set(pooled)), 2)},
              message="every value is the same: no permutation distribution exists")
    if doc["order"] == "sequential":
        series = [bv - av for av, bv in zip(a, bb)] if paired else None
        tests = [lag1(series)] if paired else [lag1(a), lag1(bb)]
        p = min(t["p"] for t in tests)
        ctx.check("serial-correlation", p, evidence={"r1": [t["r1"] for t in tests], "p": p},
                  message="the values are serially correlated: permuting them breaks the dependence, so the "
                          "permutation null is wrong; use surrogate series (time_structure.py lag, periodicity_scan.py)")
        if ctx.fired.get("serial-correlation") == "refuse":
            return {"operation": "permutation", "statistic": args.statistic, "p_value": None, "seed": seed}
    ctx.check("exchangeable-under-null", message=("the differences are assumed symmetric about zero under the null"
                                                  if paired else "the two samples are assumed to have the same "
                                                  "distribution under the null (not only the same mean)")
              + "; declare exchangeable-under-null")
    if args.alternative != "two-sided":
        ctx.flip_flopping()  # a one-sided alternative is a sidedness choice: bound to a decision record or held
    rng = random.Random(seed)
    res = permutation_test(a, bb, stat, paired, args.alternative, b, rng)
    if res["method"] == "monte-carlo":
        ctx.check("enough-resamples", b, message=f"{b} random permutations: small p-values need at least 1000")
    return {"operation": "permutation", "statistic": args.statistic, "paired": paired,
            "alternative": args.alternative, "n_a": len(a), "n_b": len(bb), "seed": seed,
            "resamples": b if res["method"] == "monte-carlo" else 0,
            "difference": "statistic of b - a (paired: of the differences b - a)", **res}


RUNNERS = {"bootstrap": op_bootstrap, "block-bootstrap": op_block, "m-out-of-n": op_m_out_of_n,
           "parametric-bootstrap": op_parametric, "jackknife": op_jackknife, "permutation": op_permutation}


def _switch(run: Run, target: str, doc: dict, source: str) -> dict:
    out = RUNNERS[target](run, doc)
    out["method_switched_from"] = source
    return out


def _bounds_warning(operation: str, doc: dict) -> str | None:
    """Declared parameter_bounds that the operation run does not use are named, never dropped silently."""
    if doc.get("bounds") is None or operation in ("bootstrap", "m-out-of-n"):
        return None
    return (f"parameter_bounds: declared, but {operation} does not use them (the estimate and the interval are not "
            "clipped); near a bound use a Neyman or Feldman-Cousins construction")


# ----------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, *, seed=True, resamples=2000, cl=True):
        p.add_argument("--input", required=True, help="JSON file (module --help): sample and order")
        p.add_argument("--statistic", required=True, choices=STATISTICS)
        p.add_argument("--quantile", type=float, default=None, help="the level with --statistic quantile, in (0, 1)")
        if cl:
            p.add_argument("--cl", type=float, default=0.95, help="confidence level of the interval (default 0.95)")
        if seed:
            p.add_argument("--resamples", type=int, default=resamples,
                           help=f"number of resamples B (default {resamples}; {MIN_RESAMPLES} to {MAX_RESAMPLES})")
            p.add_argument("--seed", type=int, required=True, help="required: every resampling run records its seed")

    def routing(p):
        p.add_argument("--scheme", choices=("moving", "stationary"), default="moving",
                       help="block scheme if serial correlation routes to block-bootstrap (default moving)")
        p.add_argument("--block-length", default="auto", help="block length if routed (integer, or auto: "
                                                              "ceil(1.5 n^(1/3)))")
        p.add_argument("--family", choices=FAMILIES, default=None,
                       help="family if an extreme-value statistic routes to parametric-bootstrap (no default)")

    bs = sub.add_parser("bootstrap", help="i.i.d. bootstrap: percentile or BCa interval")
    common(bs)
    bs.add_argument("--method", required=True, choices=("percentile", "bca"), help="interval construction")
    routing(bs)
    bk = sub.add_parser("block-bootstrap", help="moving-block or stationary bootstrap of an ordered series")
    common(bk)
    bk.add_argument("--scheme", required=True, choices=("moving", "stationary"))
    bk.add_argument("--block-length", default="auto", help="integer, or auto: ceil(1.5 n^(1/3)) (default auto)")
    mn = sub.add_parser("m-out-of-n", help="m-out-of-n bootstrap (on request; undercovers near a declared bound)")
    common(mn)
    mn.add_argument("--m", default="auto", help="subsample size, integer in [2, n] or auto: ceil(n^(2/3))")
    pb = sub.add_parser("parametric-bootstrap", help="bootstrap from a fitted declared family")
    common(pb)
    pb.add_argument("--family", required=True, choices=FAMILIES)
    jk = sub.add_parser("jackknife", help="jackknife bias, standard error and t interval")
    common(jk, seed=False)
    pm = sub.add_parser("permutation", help="two-sample or paired permutation test")
    common(pm, resamples=9999, cl=False)
    pm.add_argument("--alternative", choices=("two-sided", "greater", "less"), default="two-sided")
    for sp in sub.choices.values():
        _caps.add_argument(sp)
        applicability.add_argument(sp)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _caps.allow_outside(args.allow_outside_validated_range)
    try:
        options = applicability.read_options(args.applicability, ResampleError)
        run = Run(args, options)
        doc = load_input(args.input, args.command == "permutation")
        if args.statistic == "quantile":
            statistic("quantile", args.quantile)
        result = RUNNERS[args.command](run, doc)
        run.check_overrides()
        bounds_note = _bounds_warning(result.get("operation", args.command), doc)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
        return 3
    except ResampleError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=2))
        return 2
    result = finish(run, result)
    if bounds_note:
        result["warnings"] = list(result.get("warnings") or []) + [bounds_note]
    result.update(_caps.report())
    print(json.dumps({"label": LABEL, **result, "trace": trace.provenance()}, indent=2))
    return applicability_exit(result["status"])


def finish(run: Run, result: dict) -> dict:
    """The ledgers of every operation run (the routing one first), the warnings and the worst status."""
    result["status"] = "ok"
    ledger: list = []
    warnings: list = []
    status = "ok"
    for ctx in run.contexts:
        part = ctx.finish({"status": "ok"})
        ledger += part["assumption_ledger"]
        warnings += [w for w in part.get("warnings", []) if w not in warnings]
        status = ctx.status(status)
        for r in part.get("incomplete_reasons", []):
            result.setdefault("incomplete_reasons", [])
            if r not in result["incomplete_reasons"]:
                result["incomplete_reasons"].append(r)
    result["status"] = status
    result["assumption_ledger"] = ledger
    if warnings:
        result["warnings"] = warnings
    return result


def applicability_exit(status: str) -> int:
    from core.status import exit_code
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
