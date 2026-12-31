#!/usr/bin/env python3
"""Compare two model configurations: is the difference larger than the noise of the seeds and of the test sample?

Purpose: decide whether a reported improvement is real. Two floors limit it: the spread
across seeds of an unchanged configuration, and the finite test sample on which all
seeds are scored, which favours one model by chance. Reporting a single run, or the
best of several, is not evidence.

Per-event scores (--baseline-events, --variant-events) cover both floors, and only they
can give "Supported ... better". Each file is .npz or CSV with a header, one row per
test event: "id" (unique, compared as text), "label" (0 or 1 for --metric auc, the
numeric target for rmse), at least two columns "score_<seed>", and optionally "weight"
(signed, default 1) and "group" (the run or event whose rows are correlated, default
each row). Both files hold the same ids in any order, with equal labels, weights
(relative 1e-6) and groups. The variance is the sum of a test-sample part, from a paired
bootstrap over the test groups with the seeds fixed, and a seed part, from the spread of
the seed differences (paired when both files name the same seeds). The interval is
Student-t with Welch-Satterthwaite degrees of freedom; the test part has the effective
number of groups (of the smaller class for auc) minus one. Chance variation of single
scores between seeds enters both parts, which widens the interval. With very few seeds
whose spread dominates it is too narrow: in toys with equal models a 95% interval
excluded zero in up to 13% of the cases with 2 seeds and 8% with 3; use 5 or more.
With 5 seeds and one arm whose scores are skewed from seed to seed (hardly trained, or some
trainings fail) a 95% interval covered the true difference in 90 to 93% of the toys, and
nearly all misses favour that arm: a stable baseline and an unstable variant of equal mean
AUC gave a false "better" in 8% of the toys instead of 2.5%. Look at the score of each seed.
Train further or use 20 seeds (about 94%); 10 did not repair it. The detectable effect is the true difference that the interval of --level
shows with 80% probability (seed scores: up to 91% from 10 to 30 seeds, where the value is a little too large).
Without a verdict (too few groups, no spread) the status is "incomplete", exit 3.

Seed scores alone (a runs file, or --baseline and --variant): the interval covers the
seeds only, so an interval that excludes zero gives "seed-difference-only", a statement
about this test sample. What it does: takes per-seed scores for a baseline and a variant, pairs them by seed
where possible, and reports the mean difference with a bootstrap confidence interval (with fewer than 10 seeds a
Student-t interval on the seed means, with the exact permutation p-value beside it, because the bootstrap
undercovers there),
the seed spread of each arm, whether the interval excludes zero, and the minimum
effect this many seeds could reliably detect. Also flags a best-of-N comparison, which
is a biased estimator whose expectation rises with N.

Usage notes / assumptions: standard library only for seed scores, NumPy for per-event
scores; PyTorch is not required. Per-event metrics have a fixed direction. Seed scores are
assumed to be "higher is better" unless --lower-is-better is given or the runs file sets
"lower_is_better": true; a flag given on the command line (--lower-is-better or
--no-lower-is-better) always wins over the file, and the report records which source
decided ("lower_is_better_source"). Paired mode
of seed scores requires equal-length arrays whose entries correspond to the same seed and split;
unpaired mode is used automatically otherwise and is substantially less sensitive.
The bootstrap is seeded, so results are reproducible.
Run: python3 <plugin root>/skills/hep-ml/scripts/compare_model_runs.py <plugin root>/skills/hep-ml/assets/eval-runs.example.json
"""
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
import functools
import json
import math
import random
import statistics
import sys

DEFAULT_RESAMPLES = 20000
DEFAULT_EVENT_RESAMPLES = 2000  # scatter of the bootstrap standard error: about 1.6%
MAX_UNDEFINED_RESAMPLES = 0.01  # share of resamples without a defined metric (a class or its weight missing)
# Scores that agree to this part of their size are equal: the last digit of a sum depends on its order and on the processor.
ROUNDING = 1e-12
# z(0.975) + z(0.80): the two-sided 5% / 80% power constant for a mean difference.
# Valid for large n; with few seeds the t distribution needs a larger factor.
POWER_CONSTANT = 2.80
# Exact noncentral-t factors (two-sided 5%, 80% power) keyed by n, computed with
# scipy.stats.nct; detectable effect = factor * stdev / sqrt(n). Beyond n=30 the
# normal constant is within ~4%.
T_POWER_FACTOR = {
    2: 16.33, 3: 5.65, 4: 4.26, 5: 3.76, 6: 3.51, 7: 3.37, 8: 3.27, 9: 3.20, 10: 3.15,
    11: 3.11, 12: 3.08, 13: 3.05, 14: 3.03, 15: 3.01, 16: 3.00, 17: 2.98, 18: 2.97,
    19: 2.96, 20: 2.95, 21: 2.95, 22: 2.94, 23: 2.93, 24: 2.93, 25: 2.92, 26: 2.92,
    27: 2.91, 28: 2.91, 29: 2.90, 30: 2.90,
}


STATUSES = ("synthetic", "asimov", "observed", "preliminary", "failed", "unvalidated", "user-supplied",
            "validated-in-scope", "projection", "outside-validated-range",
            "optimization-biased", "component-unclosed", "illustrative", "provisional")  # contracts/vocab/core.json artifact_statuses

def _scores(values, name):
    if not isinstance(values, (list, tuple)) or len(values) < 2:
        raise ValueError(f"{name} must be a list of at least two per-seed scores")
    cleaned = []
    for index, value in enumerate(values):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name}[{index}] must be a number")
        if not math.isfinite(value):
            raise ValueError(f"{name}[{index}] must be finite")
        cleaned.append(float(value))
    return cleaned


def summarize_arm(scores):
    return {
        "n": len(scores),
        "mean": statistics.fmean(scores),
        "stdev": statistics.stdev(scores),
        "min": min(scores),
        "max": max(scores),
        "spread": max(scores) - min(scores),
    }


def bootstrap_interval(samples, level=0.95, resamples=DEFAULT_RESAMPLES, seed=0):
    """Percentile bootstrap interval for the mean of `samples`."""
    if not 0.0 < level < 1.0:
        raise ValueError("level must be strictly between zero and one")
    rng = random.Random(seed)
    size = len(samples)
    means = []
    for _ in range(resamples):
        means.append(statistics.fmean(rng.choices(samples, k=size)))
    means.sort()
    tail = (1.0 - level) / 2.0
    low = means[max(0, int(math.floor(tail * resamples)) - 1)]
    high = means[min(resamples - 1, int(math.ceil((1.0 - tail) * resamples)) - 1)]
    return low, high


SMALL_SAMPLE = 10  # below this many seeds the percentile bootstrap undercovers; an exact test decides instead


def _betacf(a, b, x):
    """Continued fraction of the regularized incomplete beta function (modified Lentz)."""
    tiny, qab, qap, qam = 1e-300, a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 3e-15:
            break
    return h


def _student_t_cdf(t, df):
    """CDF of Student's t through the regularized incomplete beta function."""
    if t == 0:
        return 0.5
    x = df / (df + t * t)
    lbeta = math.lgamma(df / 2) + math.lgamma(0.5) - math.lgamma(df / 2 + 0.5)
    front = math.exp(math.log(x) * df / 2 + math.log1p(-x) * 0.5 - lbeta)
    if x < (df / 2 + 1) / (df / 2 + 2.5):
        ib = front * _betacf(df / 2, 0.5, x) / (df / 2)
    else:
        ib = 1.0 - math.exp(math.log1p(-x) * 0.5 + math.log(x) * df / 2 - lbeta) * _betacf(0.5, df / 2, 1 - x) / 0.5
    return 1.0 - 0.5 * ib if t > 0 else 0.5 * ib


SMALLEST_TAIL = 1e-12  # 1 - p has fewer than four digits left below this


def _student_t_tail(t, df):
    """P(T > t) for t > 0, for the far tail: not one minus a number near one."""
    x = df / (df + t * t)
    lbeta = math.lgamma(df / 2) + math.lgamma(0.5) - math.lgamma(df / 2 + 0.5)
    if x < (df / 2 + 1) / (df / 2 + 2.5):
        return 0.5 * math.exp(math.log(x) * df / 2 + math.log1p(-x) * 0.5 - lbeta) * _betacf(df / 2, 0.5, x) / (df / 2)
    return 1.0 - _student_t_cdf(t, df)


def student_t_quantile(p, df):
    """Quantile of Student's t (bisection on the CDF, in the far tail on the tail probability); standard library only."""
    tail = min(p, 1.0 - p)
    if not tail >= SMALLEST_TAIL:
        raise ValueError(f"the level is too close to one: a tail of {tail:.3g} is below {SMALLEST_TAIL:g}")
    lo, hi = -1e3, 1e3
    if tail < 1e-7 or not _student_t_cdf(lo, df) <= p <= _student_t_cdf(hi, df):
        lo, hi = 0.0, 1.0
        while _student_t_tail(hi, df) > tail:
            lo, hi = hi, 2.0 * hi
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if _student_t_tail(mid, df) > tail else (lo, mid)
        return math.copysign(0.5 * (lo + hi), p - 0.5)
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if _student_t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _chance_to_exclude_zero(effect, critical, df):
    """P(|Z + effect| > critical * s), Z normal and s^2 = chi^2 / df; df None: s = 1. The mean over Z of the chi-square distribution function."""
    normal = statistics.NormalDist()
    if df is None:
        return normal.cdf(effect - critical) + normal.cdf(-effect - critical)
    if critical == 0:
        return 1.0
    total = 0.0
    for step in range(-160, 161):
        z = step / 20
        x = 0.5 * df * ((effect + z) / critical) ** 2
        if x > 40 + 2 * df:
            inside = 1.0
        elif x == 0:
            inside = 0.0
        else:  # the series of the lower incomplete gamma function
            shape = 0.5 * df
            term = series = math.exp(shape * math.log(x) - x - math.lgamma(shape + 1))
            while term > 1e-13 * series:
                shape += 1
                term *= x / shape
                series += term
            inside = min(series, 1.0)
        total += normal.pdf(z) / 20 * inside
    return total


@functools.lru_cache(maxsize=256)
def _power_factor(n, level):
    """Effect in standard errors that an interval of this level from n seeds shows with 80% probability. Below SMALL_SAMPLE seeds the
    interval is Student's; the bootstrap interval is a normal one with the spread of n values around their own mean."""
    tail = (1.0 - level) / 2.0
    if n < SMALL_SAMPLE:
        critical, df = -student_t_quantile(tail, n - 1), n - 1
    else:
        critical, df = -statistics.NormalDist().inv_cdf(tail) * math.sqrt((n - 1) / n), n - 1 if n in T_POWER_FACTOR else None
    low, high = 0.0, 1.0
    while _chance_to_exclude_zero(high, critical, df) < 0.8:
        low, high = high, 2.0 * high
    for _ in range(40):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if _chance_to_exclude_zero(middle, critical, df) < 0.8 else (low, middle)
    return 0.5 * (low + high)


def minimum_detectable_effect(stdev, n, level=0.95):
    """Smallest mean difference that the interval of this level shows with 80% probability (seed scores). The factor of the table,
    which is that of 95%, times the ratio of the factors of the two levels."""
    if n < 2:
        raise ValueError("need at least two observations")
    effect = T_POWER_FACTOR.get(n, POWER_CONSTANT) * stdev / math.sqrt(n)
    if level == 0.95 or effect == 0:
        return effect
    return effect * _power_factor(n, level) / _power_factor(n, 0.95)


def permutation_p_value(baseline, variant, paired, sign):
    """Exact two-sided permutation p-value of the mean difference: all sign flips of the paired differences, or all
    reassignments of the pooled scores to the two arms."""
    import itertools
    if paired:
        diffs = [sign * (v - b) for b, v in zip(baseline, variant)]
        observed = abs(sum(diffs))
        flips = list(itertools.product((1, -1), repeat=len(diffs)))
        hits = sum(1 for f in flips if abs(sum(x * y for x, y in zip(f, diffs))) >= observed - 1e-12)
        return hits / len(flips)
    pooled = list(baseline) + list(variant)
    n_b = len(baseline)
    observed = abs(statistics.fmean(variant) - statistics.fmean(baseline))
    total = hits = 0
    for idx in itertools.combinations(range(len(pooled)), n_b):
        chosen = set(idx)
        a = [pooled[i] for i in idx]
        b = [pooled[i] for i in range(len(pooled)) if i not in chosen]
        total += 1
        hits += abs(statistics.fmean(b) - statistics.fmean(a)) >= observed - 1e-12
    return hits / total


def compare(baseline, variant, level=0.95, lower_is_better=False,
            resamples=DEFAULT_RESAMPLES, seed=0):
    """Paired (or unpaired) comparison of two arms, with the noise floor made explicit."""
    baseline = _scores(baseline, "baseline")
    variant = _scores(variant, "variant")
    sign = -1.0 if lower_is_better else 1.0

    paired = len(baseline) == len(variant)
    if paired:
        differences = [sign * (v - b) for b, v in zip(baseline, variant)]
    else:
        # Unpaired: bootstrap the difference of means by resampling each arm.
        rng = random.Random(seed)
        differences = None
        means = []
        for _ in range(resamples):
            a = statistics.fmean(rng.choices(baseline, k=len(baseline)))
            b = statistics.fmean(rng.choices(variant, k=len(variant)))
            means.append(sign * (b - a))
        means.sort()
        tail = (1.0 - level) / 2.0
        low = means[max(0, int(math.floor(tail * resamples)) - 1)]
        high = means[min(resamples - 1, int(math.ceil((1.0 - tail) * resamples)) - 1)]

    baseline_summary = summarize_arm(baseline)
    variant_summary = summarize_arm(variant)

    if paired:
        mean_difference = statistics.fmean(differences)
        difference_stdev = statistics.stdev(differences)
        low, high = bootstrap_interval(differences, level, resamples, seed)
        detectable = minimum_detectable_effect(difference_stdev, len(differences), level)
    else:
        mean_difference = sign * (variant_summary["mean"] - baseline_summary["mean"])
        difference_stdev = math.hypot(baseline_summary["stdev"], variant_summary["stdev"])
        detectable = minimum_detectable_effect(
            difference_stdev, min(len(baseline), len(variant)), level)

    best = "min" if lower_is_better else "max"
    noise_floor = max(baseline_summary["spread"], variant_summary["spread"])
    method = "bootstrap"
    p_value = None
    if min(len(baseline), len(variant)) < SMALL_SAMPLE:
        # With few seeds the percentile bootstrap undercovers (false "improvements" at 26%, 15%, 11% for 3, 5, 10
        # seeds against a nominal 5% in the hep-ml audit's first pass): a Student-t interval on the seed means
        # decides, and the exact permutation p-value is reported beside it.
        method = "Student-t test on the seed means, with the exact permutation p-value (fewer than 10 seeds)"
        p_value = permutation_p_value(baseline, variant, paired, sign)
        if paired:
            df, se = len(differences) - 1, difference_stdev / math.sqrt(len(differences))
        else:
            vb, vv = baseline_summary["stdev"] ** 2 / len(baseline), variant_summary["stdev"] ** 2 / len(variant)
            se = math.sqrt(vb + vv)
            df = (vb + vv) ** 2 / ((vb ** 2 / (len(baseline) - 1) if vb else 0) + (vv ** 2 / (len(variant) - 1) if vv else 0)
                                   or 1.0)
        t_crit = student_t_quantile(1.0 - (1.0 - level) / 2.0, df) if se > 0 else 0.0
        low, high = mean_difference - t_crit * se, mean_difference + t_crit * se  # decides; the p-value is reported beside it
    best_difference = sign * (variant_summary[best] - baseline_summary[best])
    if max(abs(low), abs(high)) <= ROUNDING * max(map(abs, baseline + variant)):  # the arms are equal
        mean_difference = low = high = best_difference = 0.0
    significant = (low > 0.0) or (high < 0.0)

    return {
        "comparison_kind": "seed-scores",
        "paired": paired,
        "method": method,
        "permutation_p_value": p_value,
        "level": level,
        "lower_is_better": lower_is_better,
        "baseline": baseline_summary,
        "variant": variant_summary,
        "mean_difference": mean_difference,
        "difference_stdev": difference_stdev,
        "interval": [low, high],
        "interval_excludes_zero": significant,
        "seed_noise_floor": noise_floor,
        "exceeds_noise_floor": abs(mean_difference) > noise_floor,
        "minimum_detectable_effect": detectable,
        "best_of_n_difference": best_difference,
        "uncertainty": {
            "test_sample_variance": None,  # unknown: seed scores do not carry it
            "seed_variance": (difference_stdev ** 2 / len(differences) if paired else
                              baseline_summary["stdev"] ** 2 / len(baseline)
                              + variant_summary["stdev"] ** 2 / len(variant)),
            "dof": None if method == "bootstrap" or se == 0 else df,
            "n_groups": None,
            "n_seeds": min(len(baseline), len(variant)),
            "resamples": resamples if method == "bootstrap" else None,
        },
    }


class Inconclusive(Exception):
    """The input is valid, but its uncertainty cannot be estimated, so there is no verdict."""


def _numbers(np, values, name):
    """A finite float column; text (CSV) is parsed, anything that is not a real number is refused."""
    values = np.asarray(values)
    if values.dtype.kind not in "biufU":
        raise ValueError(f"{name} must hold numbers")
    if values.dtype.kind == "U" and any("_" in value for value in values):
        raise ValueError(f"{name} must hold numbers")
    try:
        values = values.astype(float)
    except ValueError as exc:
        raise ValueError(f"{name} must hold numbers: {exc}") from None
    if not np.isfinite(values).all():
        raise ValueError(f"{name} must be finite")
    return values


def _texts(np, values, name):
    """A column of names, compared as text; an empty or NaN name is refused."""
    values = np.asarray(values)
    if values.dtype.kind not in "biufUS" or (values.dtype.kind == "f" and not np.isfinite(values).all()):
        raise ValueError(f"{name} must hold text or finite numbers")
    values = values.astype(str)
    if (values == "").any() or (np.char.lower(values) == "nan").any():  # CSV writers spell a missing value either way
        raise ValueError(f"{name} has an empty or nan value")
    return values


def read_events(path):
    """The columns of a per-event score file, .npz or CSV with a header, as {name: 1-D array}."""
    import csv
    import zipfile
    import zlib
    import numpy as np
    if str(path).endswith(".npz"):
        try:
            with np.load(path, allow_pickle=False) as archive:
                columns = {}
                for name in archive.files:
                    try:
                        columns[name] = archive[name]
                    except ValueError as exc:
                        raise ValueError(f"column {name!r}: {exc}") from None
                return columns
        except (AttributeError, TypeError, EOFError, RuntimeError, zipfile.BadZipFile, zlib.error) as exc:
            raise ValueError(f"{path} is not a readable .npz file: {exc}") from None
    if not str(path).endswith(".csv"):
        raise ValueError(f"{path}: a per-event score file ends in .npz or .csv")
    try:
        with open(path, newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.reader(handle, strict=True))
    except csv.Error as exc:
        raise ValueError(f"{path} is not a readable CSV file: {exc}") from None
    if len(rows) < 2:
        raise ValueError(f"{path} needs a header and at least one row")
    header = rows[0]
    if len(set(header)) != len(header):
        raise ValueError(f"{path} has a repeated column name")
    for number, row in enumerate(rows[1:], start=1):
        if len(row) != len(header):
            raise ValueError(f"{path}: data row {number} has {len(row)} fields, the header has {len(header)}")
    return {name: np.array(values, dtype=str) for name, values in zip(header, zip(*rows[1:]))}


def check_events(columns, name, metric):
    """Validate one arm of per-event scores and sort it by event id."""
    import numpy as np
    for needed in ("id", "label"):
        if needed not in columns:
            raise ValueError(f"{name} events have no column {needed!r}")
    seeds = [c for c in columns if c.startswith("score_")]
    if len(seeds) < 2:
        raise ValueError(f"{name} events need at least two columns score_<seed>")
    ids = _texts(np, columns["id"], f"{name} id")
    if ids.ndim != 1 or ids.size == 0:
        raise ValueError(f"{name} id must be a non-empty one-dimensional column")
    used = [c for c in ("label", "weight", "group") if c in columns] + seeds
    for column in used:
        if np.shape(columns[column]) != ids.shape:
            raise ValueError(f"{name} {column} must have as many rows as id ({ids.size})")
    order = np.argsort(ids, kind="stable")
    ids = ids[order]
    if (ids[1:] == ids[:-1]).any():
        raise ValueError(f"{name} ids must be unique")
    label = _numbers(np, columns["label"], f"{name} label")[order]
    if metric == "auc":
        if not np.isin(label, (0.0, 1.0)).all():
            raise ValueError(f"{name} label must be 0 or 1 for auc")
        if label.min() == label.max():
            raise ValueError(f"{name} label must contain both classes for auc")
    return {
        "id": ids,
        "label": label,
        "weight": _numbers(np, columns["weight"], f"{name} weight")[order] if "weight" in columns else None,
        "group": _texts(np, columns["group"], f"{name} group")[order] if "group" in columns else None,
        "scores": {c[len("score_"):]: _numbers(np, columns[c], f"{name} {c}")[order] for c in seeds},
        "ignored_columns": sorted(set(columns) - set(used) - {"id"}),
    }


def _metric_function(metric, label, score):
    """f(W) -> the metric for each row of event weights W; NaN where it is not defined. The sorting is done once."""
    import numpy as np
    if metric == "rmse":
        squares = (score - label) ** 2

        def rmse(weights):
            total, loss = weights.sum(axis=1), weights @ squares
            defined = (total > 0) & (loss >= 0)
            return np.sqrt(np.divide(loss, total, out=np.full(total.shape, np.nan), where=defined))
        return rmse
    positive, negative = np.flatnonzero(label == 1), np.flatnonzero(label == 0)
    positive = positive[np.argsort(score[positive], kind="stable")]
    negative = negative[np.argsort(score[negative], kind="stable")]
    low = np.searchsorted(score[negative], score[positive], side="left")
    high = np.searchsorted(score[negative], score[positive], side="right")
    ties = bool((low != high).any())

    def auc(weights):
        below = np.zeros((weights.shape[0], negative.size + 1))
        np.cumsum(weights[:, negative], axis=1, out=below[:, 1:])
        w_positive = weights[:, positive]
        rank = 0.5 * (below[:, low] + below[:, high]) if ties else below[:, low]
        total_positive, total_negative = w_positive.sum(axis=1), below[:, -1]
        defined = (total_positive > 0) & (total_negative > 0)
        return np.divide(np.einsum("ij,ij->i", w_positive, rank), total_positive * total_negative,
                         out=np.full(defined.shape, np.nan), where=defined)
    return auc


def weighted_metric(metric, label, score, weights):
    """auc = P(score of 1 > score of 0), ties one half, or rmse, for each row of `weights` (signed event weights)."""
    return _metric_function(metric, label, score)(weights)


def _t_quantile(p, dof):
    value = student_t_quantile(p, dof)
    if abs(value) > 999.0:  # an interval of a thousand standard errors says nothing
        raise ValueError(f"level is too close to one for {dof:.3g} degrees of freedom")
    return value


def compare_events(baseline, variant, metric="auc", level=0.95, resamples=DEFAULT_EVENT_RESAMPLES, seed=0):
    """Comparison of two arms of per-event scores (from check_events) on one test sample. Variance = test-sample part
    (paired bootstrap over groups, seeds fixed) + seed part; Student-t interval, Welch-Satterthwaite."""
    import numpy as np
    if not 0.0 < level < 1.0:
        raise ValueError("level must be strictly between zero and one")
    if not np.array_equal(baseline["id"], variant["id"]):
        raise ValueError("both event files must hold the same ids")
    for column in ("label", "weight", "group"):
        a, b = baseline[column], variant[column]
        if (a is None) != (b is None):
            raise ValueError(f"the column {column} is in one event file only")
        if a is not None and not (np.array_equal(a, b) if column == "group" or (column, metric) == ("label", "auc")
                                  else np.allclose(a, b, rtol=1e-6, atol=0.0)):
            raise ValueError(f"the column {column} differs between the event files")
    label = baseline["label"]
    weight = np.ones(label.size) if baseline["weight"] is None else baseline["weight"]
    if baseline["group"] is None:
        n_groups, group = label.size, np.arange(label.size)
    else:
        names, group = np.unique(baseline["group"], return_inverse=True)
        n_groups = names.size
    sign = -1.0 if metric == "rmse" else 1.0
    paired = set(baseline["scores"]) == set(variant["scores"])
    seeds_b = list(baseline["scores"])
    seeds_v = seeds_b if paired else list(variant["scores"])

    classes = [label == 0, label == 1] if metric == "auc" else [np.ones(label.size, dtype=bool)]
    if any(weight[c].sum() <= 0 for c in classes):
        raise ValueError("the total weight" + (" of each class" if metric == "auc" else "") + " must be positive")
    # effective number of groups, sum(W_g)^2 / sum(W_g^2) with W_g = sum |w|: a rare class or one heavy group limits
    # what the bootstrap variance knows, whatever the number of events
    effective = []
    for c in classes:
        per_group = np.bincount(group[c], weights=np.abs(weight[c]), minlength=n_groups)
        per_group /= per_group.max()
        effective.append(float(per_group.sum() ** 2 / (per_group ** 2).sum()))
    n_effective = min(effective)
    if n_effective < 2.0 - 1e-9:
        raise Inconclusive(f"the test sample has only {n_effective:.3g} effective groups"
                           + (" in one class" if metric == "auc" else "") + "; its uncertainty cannot be estimated")

    with np.errstate(over="ignore", invalid="ignore"):
        functions_b = [_metric_function(metric, label, baseline["scores"][s]) for s in seeds_b]
        functions_v = [_metric_function(metric, label, variant["scores"][s]) for s in seeds_v]
        scores_b = [float(f(weight[None, :])[0]) for f in functions_b]
        scores_v = [float(f(weight[None, :])[0]) for f in functions_v]
        if not all(map(math.isfinite, scores_b + scores_v)):
            raise ValueError(f"{metric} is not defined or not finite for these weights and scores")
        rng = np.random.default_rng(seed)
        chunk = max(1, min(resamples, 2 ** 21 // label.size))
        replicas = []
        for start in range(0, resamples, chunk):
            rows = min(chunk, resamples - start)
            drawn = rng.integers(0, n_groups, size=(rows, n_groups)) + n_groups * np.arange(rows)[:, None]
            copies = np.bincount(drawn.ravel(), minlength=rows * n_groups).reshape(rows, n_groups)
            weights = copies[:, group] * weight
            replicas.append(sign * (sum(f(weights) for f in functions_v) / len(functions_v)
                                    - sum(f(weights) for f in functions_b) / len(functions_b)))
        replicas = np.concatenate(replicas)
        defined = np.isfinite(replicas)
        undefined = int(resamples - defined.sum())
        if undefined > MAX_UNDEFINED_RESAMPLES * resamples:
            raise Inconclusive(f"{metric} is not defined in {undefined} of {resamples} resamples of the test groups "
                               "(a class or its weight is missing): too few groups")
        test_variance = float(np.var(replicas[defined], ddof=1)) * n_groups / (n_groups - 1)

    summary_b, summary_v = summarize_arm(scores_b), summarize_arm(scores_v)
    if paired:
        difference_stdev = statistics.stdev([v - b for b, v in zip(scores_b, scores_v)])
        parts = [(difference_stdev ** 2 / len(seeds_b), len(seeds_b) - 1)]
    else:
        difference_stdev = math.hypot(summary_b["stdev"], summary_v["stdev"])
        parts = [(s["stdev"] ** 2 / s["n"], s["n"] - 1) for s in (summary_b, summary_v)]
    seed_variance = sum(v for v, _ in parts)
    parts.append((test_variance, n_effective - 1.0))
    mean_difference = sign * (summary_v["mean"] - summary_b["mean"])
    total = seed_variance + test_variance
    if not math.isfinite(total):
        raise ValueError(f"the variance of {metric} is not finite")
    rounding = ROUNDING * max(map(abs, scores_b + scores_v))
    if math.sqrt(total) > rounding:
        shares = [(v / total, d) for v, d in parts]
        dof = 1.0 / sum(share ** 2 / d for share, d in shares)
        error = math.sqrt(total)
        half = _t_quantile(1.0 - (1.0 - level) / 2.0, dof) * error
        detectable = half + _t_quantile(0.80, dof) * error  # seen with 80% probability by the interval of this level
    elif abs(mean_difference) <= rounding:
        dof, half, detectable, mean_difference = None, 0.0, 0.0, 0.0
    else:
        raise Inconclusive("neither the seeds nor the resampled test groups change the difference "
                           f"({mean_difference:.4g}); its uncertainty cannot be estimated")
    low, high = mean_difference - half, mean_difference + half
    noise_floor = max(summary_b["spread"], summary_v["spread"])
    return {
        "comparison_kind": "per-event",
        "metric": metric,
        "paired": paired,
        "method": "Student-t interval with Welch-Satterthwaite degrees of freedom: paired bootstrap over the test "
                  "groups plus the spread over seeds",
        "permutation_p_value": None,  # a permutation of seeds does not see the test sample
        "level": level,
        "lower_is_better": metric == "rmse",
        "baseline": summary_b,
        "variant": summary_v,
        "mean_difference": mean_difference,
        "difference_stdev": difference_stdev,
        "interval": [low, high],
        "interval_excludes_zero": low > 0.0 or high < 0.0,
        "seed_noise_floor": noise_floor,
        "exceeds_noise_floor": abs(mean_difference) > noise_floor,
        "minimum_detectable_effect": detectable,
        "best_of_n_difference": sign * ((min if metric == "rmse" else max)(scores_v)
                                        - (min if metric == "rmse" else max)(scores_b)),
        "uncertainty": {
            "test_sample_variance": test_variance,
            "seed_variance": seed_variance,
            "dof": dof,
            "n_groups": int(n_groups),
            "n_seeds": min(len(seeds_b), len(seeds_v)),
            "resamples": resamples,
        },
        "effective_groups": n_effective,
        "undefined_resamples": undefined,
        "ignored_columns": sorted(set(baseline["ignored_columns"]) | set(variant["ignored_columns"])),
    }


def _event_verdict(result):
    direction = "better" if result["mean_difference"] > 0 else "worse"
    interval = (f"the {result['level'] * 100:g}% interval on the difference, which covers the test sample and the "
                "seeds,")
    if result["interval_excludes_zero"]:
        lines = [f"Supported: {interval} excludes zero, so the variant is {direction}."]
        if not result["exceeds_noise_floor"]:
            lines.append("But the mean difference is smaller than the seed spread of an individual arm - report the "
                         "distribution, not the mean alone.")
    else:
        lines = [f"Not supported: {interval} includes zero. This is consistent with chance.",
                 "With this test sample and these seeds the smallest reliably detectable effect is about "
                 f"{result['minimum_detectable_effect']:.4g}; observed difference is {result['mean_difference']:.4g}."]
        parts = result["uncertainty"]
        larger = "test sample" if parts["test_sample_variance"] >= parts["seed_variance"] else "seeds"
        lines.append(f"The larger part of the variance comes from the {larger}.")
    if not result["paired"]:
        lines.append("The files name different seeds, so the seed part is that of two independent arms.")
    if result["uncertainty"]["n_seeds"] < 3:
        lines.append("An arm has only 2 seeds: where the seeds dominate the variance, the 95% interval is too narrow "
                     "(equal models differ in up to 13% of toys instead of 5%).")
    if result["ignored_columns"]:
        lines.append(f"Columns not used: {', '.join(result['ignored_columns'])}.")
    return lines


def verdict(result):
    if result["comparison_kind"] == "per-event":
        return _event_verdict(result)
    lines = []
    direction = "better" if result["mean_difference"] > 0 else "worse"
    if result["interval_excludes_zero"]:
        lines.append(f"seed-difference-only: the {result['level'] * 100:g}% interval over the seeds excludes zero, "
                     f"so the variant is {direction} on this test sample. The chance of the finite test sample is "
                     "not in this interval; per-event scores (--baseline-events, --variant-events) are needed to "
                     f"say that the model is {direction}.")
    if not result["paired"]:
        lines.append("Arms are unpaired (different lengths); pairing by seed would be "
                     "substantially more sensitive.")
    if result.get("permutation_p_value") is not None:
        lines.append(f"Fewer than {SMALL_SAMPLE} seeds: decided by a Student-t interval on the seed means (the "
                     "bootstrap undercovers here); exact permutation p-value "
                     f"{result['permutation_p_value']:.3g} (with very few seeds it cannot reach small values).")
    if result["interval_excludes_zero"]:
        if not result["exceeds_noise_floor"]:
            lines.append("But the mean difference is smaller than the seed spread of an "
                         "individual arm - report the distribution, not the mean alone.")
    else:
        lines.append(f"Not supported: the {result['level'] * 100:g}% interval on the "
                     "difference includes zero. This is consistent with seed noise.")
        lines.append(f"With this many seeds the smallest effect that a {result['level'] * 100:g}% interval reliably shows is "
                     f"{result['minimum_detectable_effect']:.4g}; observed difference is "
                     f"{result['mean_difference']:.4g}.")
    if abs(result["best_of_n_difference"]) > abs(result["mean_difference"]) * 1.5:
        lines.append("Comparing best-of-N would overstate this difference; best-of-N is "
                     "biased upward with N and is not a valid comparison.")
    return lines


def _format(result, lines):
    per_event = result["comparison_kind"] == "per-event"
    size = f"{100 * (1 - result['level']):g}"
    out = [
        f"{'Arm':<10} {'n':>3} {'mean':>12} {'stdev':>12} {'spread':>12}",
        f"{'baseline':<10} {result['baseline']['n']:>3} "
        f"{result['baseline']['mean']:>12.6g} {result['baseline']['stdev']:>12.6g} "
        f"{result['baseline']['spread']:>12.6g}",
        f"{'variant':<10} {result['variant']['n']:>3} "
        f"{result['variant']['mean']:>12.6g} {result['variant']['stdev']:>12.6g} "
        f"{result['variant']['spread']:>12.6g}",
        "",
        f"Comparison:        {'paired' if result['paired'] else 'unpaired'}",
        f"Mean difference:   {result['mean_difference']:.6g}",
        f"{result['level'] * 100:g}% interval:     "
        f"[{result['interval'][0]:.6g}, {result['interval'][1]:.6g}]",
        f"Seed noise floor:  {result['seed_noise_floor']:.6g}",
        f"Detectable effect: {result['minimum_detectable_effect']:.6g}  "
        f"({size}% two-sided, 80% power)",
    ]
    if per_event:
        parts = result["uncertainty"]
        out.append(f"Standard errors:   {math.sqrt(parts['test_sample_variance']):.6g} from the test sample "
                   f"({parts['n_groups']} groups), {math.sqrt(parts['seed_variance']):.6g} from the seeds")
    out.append("")
    return "\n".join(out + lines)


def _from_events(args):
    """The per-event comparison of the command line, with the defaults it took."""
    if not (args.baseline_events and args.variant_events):
        raise ValueError("give both --baseline-events and --variant-events")
    if args.runs or args.baseline or args.variant:
        raise ValueError("give one kind of input: per-event files, or seed scores")
    options = {"metric": args.metric, "level": args.level, "resamples": args.resamples, "seed": args.seed}
    defaults = {"metric": "auc", "level": 0.95, "resamples": DEFAULT_EVENT_RESAMPLES, "seed": 0}
    used = {name: defaults[name] for name, value in options.items() if value is None}
    options.update(used)
    if options["resamples"] < 100:
        raise ValueError("resamples must be at least 100")
    if args.lower_is_better is not None and args.lower_is_better != (options["metric"] == "rmse"):
        raise ValueError(f"the direction of {options['metric']} is fixed and contradicts the given flag")
    baseline = check_events(read_events(args.baseline_events), "baseline", options["metric"])
    variant = check_events(read_events(args.variant_events), "variant", options["metric"])
    result = compare_events(baseline, variant, **options)
    if baseline["weight"] is None:
        used["weight"] = 1
    if baseline["group"] is None:
        used["group"] = "each row"
    result.update(lower_is_better_source="metric", defaults_used=used)
    return result


def _from_seed_scores(args):
    """The comparison of seed scores of the command line."""
    if args.metric:
        raise ValueError("--metric needs --baseline-events and --variant-events")
    if args.runs:
        with open(args.runs, encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise ValueError("runs file must contain a JSON object")
        baseline = payload["baseline"]
        variant = payload["variant"]
        file_value = payload.get("lower_is_better")
        if file_value is not None and not isinstance(file_value, bool):
            raise ValueError("'lower_is_better' in the runs file must be true or false")
    elif args.baseline and args.variant:
        baseline, variant = args.baseline, args.variant
        file_value = None
    else:
        raise ValueError("supply a runs file, or both --baseline and --variant")
    if args.lower_is_better is not None:  # the command line wins when given
        lower_is_better, source = args.lower_is_better, "command line"
    elif file_value is not None:
        lower_is_better, source = file_value, "runs file"
    else:
        lower_is_better, source = False, "default (higher is better)"
    resamples = DEFAULT_RESAMPLES if args.resamples is None else args.resamples
    if resamples < 100:
        raise ValueError("resamples must be at least 100")
    result = compare(baseline, variant, 0.95 if args.level is None else args.level, lower_is_better,
                     resamples, args.seed or 0)
    result["lower_is_better_source"] = source
    return result


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="?",
                        help='JSON with {"baseline": [...], "variant": [...]}')
    parser.add_argument("--baseline", type=float, nargs="+")
    parser.add_argument("--variant", type=float, nargs="+")
    parser.add_argument("--baseline-events", metavar="FILE", help="per-event scores of the baseline, .npz or .csv")
    parser.add_argument("--variant-events", metavar="FILE", help="per-event scores of the variant, same events")
    parser.add_argument("--metric", choices=("auc", "rmse"), help="metric for per-event scores (default auc)")
    parser.add_argument("--level", type=float, help="confidence level of the interval (default 0.95)")
    parser.add_argument("--lower-is-better", action=argparse.BooleanOptionalAction, default=None,
                        dest="lower_is_better",
                        help="score direction; overrides 'lower_is_better' in the runs file when given")
    parser.add_argument("--resamples", type=int,
                        help=f"bootstrap resamples (default {DEFAULT_RESAMPLES} for seed scores, "
                             f"{DEFAULT_EVENT_RESAMPLES} for per-event scores)")
    parser.add_argument("--seed", type=int, help="seed of the bootstrap (default 0)")
    parser.add_argument("--status", default="unvalidated", choices=STATUSES,
                    help="status label of the input data, echoed as status_label in the output (default unvalidated)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        result = _from_events(args) if args.baseline_events or args.variant_events else _from_seed_scores(args)
        lines = verdict(result)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:  # JSON status, exit 2 (F-04)
        print(json.dumps({"status": "rejected", "error": f"{type(exc).__name__}: {exc}", "status_label": args.status}))
        sys.exit(2)
    except Inconclusive as exc:
        print(json.dumps({"status": "incomplete", "verdict": "inconclusive", "reason": str(exc),
                          "comparison_kind": "per-event", "status_label": args.status}))
        sys.exit(3)
    except ImportError as exc:
        print(json.dumps({"status": "missing-dependency", "error": f"per-event scores need NumPy: {exc}",
                          "status_label": args.status}))
        sys.exit(3)

    if args.json:
        print(json.dumps({"status": "ok", **result, "verdict": lines, "status_label": args.status}, indent=2, allow_nan=False))
    else:
        print(_format(result, lines))


if __name__ == "__main__":
    main()
