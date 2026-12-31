#!/usr/bin/env python3
"""Domain-shift report between a reference sample (for example simulation) and a target sample (data or a control
sample): per-feature distances, a classifier two-sample test, a per-period breakdown and the features that drive the
difference (ML4). Its --domain-shift-out file is the `domain_shift` input of write_ml_artifact.py.

Method (see <plugin root>/skills/hep-ml/references/robustness-and-distribution-shift.md):
  per feature  the weighted Kolmogorov-Smirnov distance D and its asymptotic p-value with the effective sizes
               n_eff = (sum w)^2 / sum w^2; the Wasserstein-1 distance (integral of |F_ref - F_tgt|); a binned chi2 on
               --bins quantile bins of the pooled sample, chi2 = sum (w_r/W_r - w_t/W_t)^2 / (s_r/W_r^2 + s_t/W_t^2)
               (s = sum of w^2 in the bin), ndf = bins - 1.
  grouped      with a group column for either sample the p-values of KS, chi2 and the per-period KS come from a bootstrap
               of whole groups within each sample. A group enters a draw with the change of the distribution when it is
               left out, times sqrt(f / chi2(f)) per draw as in Student's t (f below). The observed distance is compared
               with these centred draws, p = (1 + number not smaller) / (resamples + 1), on a fixed grid of at most
               1,024 cells per feature. Rows without a group column count as one group each; they are drawn as
               multinomial cell counts, or with weights as normal cell sums of variance sum w^2. More than 1,024 groups are
               merged at random into 1,024 blocks of whole groups. The p-value is the larger one of this bootstrap and of
               the row-level test: groups only add to the spread of independent rows, but the spread between few groups
               can miss a rare value.
  one sample   with groups in one sample only, single rows in the other, a rejection of either test also needs
  in groups    hidden_groups_test. Whole groups can share a value (a run with a dead module), the groups taken may all miss it, and
               single rows cannot show that it comes in groups. So the mean of the group fractions is compared with the fraction of the
               single rows by a likelihood ratio over all laws on [0, 1], also laws with fractions that no group shows. A value of the fraction h
               that no group has gives (1 - h)^groups, however many rows there are. Looked at are all cuts for at most 20 distinct
               values, otherwise the deciles and both sides of values that hold more than 1% of a sample (Bonferroni). When only this
               test does not reject, the test counts as not run (too-few-groups, with the reason in the detail). ks.p_hidden_groups is its
               p-value (null when it was not needed), and ks.p, binned_chi2.p below the level and the p of split_test are not below
               it. critical_d and critical_auc do not contain it. It takes the content of a group as independent of its size: if the
               groups with a shared value are 3, 5, 10 times larger than the others, false shifts come back. A column
               in which every row is its own group counts as no groups.
  many beside  with groups in both samples the same condition holds when one sample has at least 1.5 times the effective groups
  few groups   of the other (events beside runs). A value shown by many groups is significant although the few groups of the other sample can all
               miss it. Both samples then have a free law of their group fractions, with groups counted by weight. From
               this ratio on, missed groups alone would give false shifts more often than the level of the test. The detail names
               both numbers of groups. A period is compared with the reference by its own number of groups. For similar numbers nothing is
               added when the group column has one name in both samples: the groups are then of one kind, and each sample shows the
               spread of the other.
  different    two different names of the group columns say that the groups are of different kinds (files beside runs). Then the
  kinds        condition holds at every ratio of the numbers of groups, because only the mean is common to both samples.
  row level    the distance of two samples of independent rows with one common distribution, drawn from the pooled cell
               fractions (each sample counts with its effective rows; at most 256 merged cells, a feature with fewer distinct
               values keeps all). Equal weights: multinomial counts, exact in the ties. Other weights: Poisson counts
               times a weight per cell, so weights may depend on the feature; where a sample has no rows its weights
               are taken from the other sample, but not below its average (cell_spread). Not covered: a sample with
               unequal weights has no row of a value that would carry large weights there, beside an unweighted sample that
               shows it. That is called a shift; `remark` names the values when the distance rests on them (absent_values).
  ties         without a group column a feature with a value held by more than 1/256 of the rows (flags, counts, zeros)
               also gets ks.p_ties from the row-level test, which decides: the asymptotic ks.p is far too large there.
               ks.decided_by names the p-value that decided.
               few_values, for at most 20 distinct values, says what could be found: the change of the fraction of rows
               at or below a value that counts as a shift (critical_d, met in about half of the cases when it is
               the true change), and the values whose complete loss, the others keeping their proportions, would stay below it;
               both are null when the distances did not run.
  classifier   split_test: a classifier is trained on half of the groups of each sample (without a group column each
               row is a group) and scored on the other half. AUC = P(score of target > score of reference), ties count
               half. Its variance is V_r + V_t with V = (n - 1) / n sum (u - mean u)^2 over the n test groups of a
               sample, u the change of the AUC when the group is left out. (AUC - 0.5) / sqrt(V_r + V_t) is compared
               with Student's t, one-sided, with (V_r + V_t)^2 / (V_r^2 / f_r + V_t^2 / f_t) degrees of freedom
               (Welch-Satterthwaite), f = (sum s^2)^2 / sum s^4 - 1 for the weight shares s of the groups: n - 1 for equal
               groups, less for unequal ones, at least 1. A group label found in both samples stays on one side.
               logistic: standardized features, their squares and the products of feature pairs (all, or --pairs), ridge
               1e-3, Newton steps; bdt: xgboost trees (extra `bdt`).
               A rejection also needs the rank-sum test of independent rows, with the variance of the pooled scores (ties
               and weights that depend on the score included). It needs 10 training rows per column counted over both
               samples together, and one effective row per column in each sample alone. Above 50 features the products need --pairs.
               The output field blind_to says what the test cannot see, and limits holds these numbers.
  enough units every sample of every test needs 8 effective units, 1 / sum of the squared weight shares of its groups, or of
               its rows without a group column. Below that there is no p-value, also for a period.
  able to find each test reports its critical value (critical_d per feature, critical_auc): the smallest distance or AUC
               that it calls a shift. A test counts as not run when that value is 1 or more, or when its degrees of
               freedom (the smaller f of the two samples for the distances, the Welch-Satterthwaite number for the
               classifier) are too few to find a shift of 1 sigma in 20 equal runs per sample with a power of 95%
               (limits.dof_feature_distances and dof_classifier; 3 and 2 at alpha 0.05 with 2 features).
  drivers      features whose KS p-value (p_ties where it is given) passes the threshold alpha / 2 / n_features, ordered by D.
  pair_drivers the pairs with the largest difference of the weighted linear correlation, with its standard error
               (descriptive; not part of the verdict).
  periods      with --period-column (in the target): the KS distance of every feature per target period against the
               whole reference; null for a period whose rows all have weight zero.
  verdict      the feature distances (KS) and the classifier test get half of --alpha each. shift_detected is true when
               a test that ran rejects, false when both ran and neither rejects, and null otherwise (status incomplete,
               domain_shift.status not-checked; not_run names the test and the reason).
The block records how the check ran (status "checked") and what it found; what was done about a shift ("outcome":
no-shift, corrected, bounded-by-nuisance, uncorrected) is the analyst's declaration through --outcome, and
bounded-by-nuisance or uncorrected need --nuisance (ml-artifact 2.8.0).
Assumptions: rows are independent apart from the declared groups, and groups are independent; a large sample makes tiny
shifts significant, so read the distances and the driver ranking, not only the p-values.
Without a group column nothing tells the report that rows belong together. If they do (runs, events with several rows), it
calls equal samples shifted: a flag shared by whole runs, 2% of 40 runs, 5% of 40 or 1% of 100, beside 5,000 single rows gave a
shift in 83, 93 and 80 of 120 comparisons. Give the group column of every sample that has groups, and as group the smallest
independent unit (events, not files that only divide a simulation). Files beside runs under one column name are not recognised.
Input: CSV with a header (or .npz, loaded without pickle) for --reference and --target; numeric feature columns.
Usage:
  domain_shift_report.py --reference SIM.csv --target DATA.csv --features a,b,c --control-sample TEXT
      [--weight-column W] [--group-column G | --reference-group-column G --target-group-column H]
      [--period-column P] [--resamples N] [--bins 20] [--alpha 0.05] [--seed 0]
      [--classifier logistic|bdt] [--pairs all|a:b,a:c]
      [--domain-shift-out DS.json] [--outcome ... [--nuisance NAME]] [--status LABEL]
--folds is still accepted and checked, but the split test does not use it.
Output JSON: status (ok, failed, incomplete, rejected, missing-dependency), status_label, inputs, defaults_used,
features, classifier_test, drivers, pair_drivers, periods, resamples, row_draws, shift_detected, verdict (shift, no-shift, inconclusive),
not_run (with the detail), groups (number, effective number, degrees of freedom and blocks per sample), limits, remark,
domain_shift.
Exit codes: 0 no shift found; 1 a shift was found; 2 bad input; 3 no decision, or a package is missing.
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
import csv
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "assets"))
from core.stats.statistical_toys import chi2_sf  # noqa: E402
from core.status import add_status_argument, exit_code  # noqa: E402
from table_reader import varying  # noqa: E402

OUTCOMES = ("no-shift", "corrected", "bounded-by-nuisance", "uncorrected")
INSTALL = "pip install 'numpy>=2.4,<3' 'scipy>=1.17,<2'"
INSTALL_BDT = "pip install 'xgboost>=3.4,<4'"
CLASSIFIERS = ("logistic", "bdt")
MIN_GROUPS = 8  # smallest effective number of groups (single rows without groups) of a sample, 1 / sum of the squared shares
# signal / standard error of a shift of 1 sigma of one feature in 20 equal runs of 100 rows per sample, offsets 0.3 sigma
SIGNAL_DISTANCE, SIGNAL_AUC = 10.36, 8.16
POWER = 0.95  # a test with too few degrees of freedom to find that shift with this power does not run
MORE_ROWS = "More rows, or weights of more equal size, help"
MORE_GROUPS = ("More groups, or groups of more equal size, help; more rows in the same groups do not. A finer unit helps only "
               "when its units are independent")
MIN_ROWS_PER_COLUMN = 10  # training rows of both samples together per column of the classifier
MAX_FEATURES_ALL_PAIRS = 50
RIDGE = 1e-3
MAX_NEWTON_STEPS = 100
ROWS_PER_CHUNK = 20000  # the design matrix is built in pieces of this many rows
MAX_PAIR_DRIVERS = 10
MAX_CELLS = 1024  # grid of the group bootstrap
MAX_ROW_CELLS = 256  # grid of the row-level draws; a feature with at most this many distinct values keeps them all
FEW_VALUES = 20  # a feature with at most this many distinct values gets the field few_values
MAX_BLOCKS = 1024
HEAVY_VALUE = 0.01  # hidden_groups_test looks beside every value that more than this fraction of a sample holds
MAX_GROUP_FRACTIONS = 512  # distinct group fractions per cut in hidden_groups_test
# Effective groups of one sample per effective group of the other from which hidden_groups_test is needed. A value shared by a fraction h of
# the groups is significant from h M = z^2 on (M groups), and G groups all miss it with exp(-h G). That is the level a of the test
# at M / G = z^2 / ln(1 / a), 1.4 to 1.6 for a from 0.025 to 0.001.
RATIO_OF_GROUPS = 1.5
MIN_RESAMPLES = 2000
MAX_DEALT_GROUPS = 2000  # held-out groups of both samples up to which dealt_groups_test runs: its time and memory grow with the square
MAX_DEALS = 200_000
NAMED_SIZE_RATIO = 2  # from this ratio of the mean group sizes on, a result of dealt_groups_test names it
RESAMPLES_PER_CHUNK = 2000
BDT_ROUNDS = 200
BDT_PARAMETERS = {"objective": "binary:logistic", "max_depth": 4, "eta": 0.1, "min_child_weight": 10.0,
                  "tree_method": "hist", "nthread": 1}
LIMITS = {"effective_groups_per_sample": MIN_GROUPS, "training_rows_of_both_samples_per_column": MIN_ROWS_PER_COLUMN,
          "training_rows_of_each_sample_per_column": 1, "features_with_all_pairs": MAX_FEATURES_ALL_PAIRS,
          "blocks_of_groups": MAX_BLOCKS, "cells_per_feature": MAX_CELLS, "cells_of_the_row_level_test": MAX_ROW_CELLS}
BLIND_TO = {
    "logistic": "differences that keep the means, the variances and the correlations of the listed pairs: higher moments "
                "(the feature distances see those of a single feature), non-linear dependence between two features, and "
                "dependence that shows only among three or more features. --classifier bdt sees some of these. Heavy tails "
                "(log-normal, Cauchy) hide a change of correlation from the products: transform such features first",
    "bdt": "differences too weak or too fine for trees of depth 4 at this sample size"}


class InputError(ValueError):
    """Bad input: exit 2."""


def kolmogorov_sf(t: float) -> float:
    """P(K > t) for the Kolmogorov distribution (asymptotic)."""
    if t < 0.2:
        return 1.0
    s = sum((-1) ** (k - 1) * math.exp(-2 * k * k * t * t) for k in range(1, 101))
    return min(1.0, max(0.0, 2 * s))


def n_eff(w):
    return float(w.sum() ** 2 / (w ** 2).sum())


def _ecdf_on(x, w, grid):
    import numpy as np
    order = np.argsort(x, kind="mergesort")
    xs, cw = x[order], np.cumsum(w[order]) / w.sum()
    idx = np.searchsorted(xs, grid, side="right")
    return np.where(idx > 0, cw[np.maximum(idx - 1, 0)], 0.0)


def _joint_rows(wr, wt) -> float:
    return n_eff(wr) * n_eff(wt) / (n_eff(wr) + n_eff(wt))


def _asymptotic_p(distance: float, wr, wt) -> float:
    root = math.sqrt(_joint_rows(wr, wt))
    return kolmogorov_sf((root + 0.12 + 0.11 / root) * distance)


def ks_test(xr, wr, xt, wt) -> dict:
    import numpy as np
    grid = np.unique(np.concatenate([xr, xt]))
    d = float(np.max(np.abs(_ecdf_on(xr, wr, grid) - _ecdf_on(xt, wt, grid))))
    return {"d": d, "p": _asymptotic_p(d, wr, wt), "n_eff": _joint_rows(wr, wt)}


def _critical_distance(level: float, rows: float) -> float:
    """The distance at which kolmogorov_sf reaches the level for this effective number of rows."""
    from scipy.special import kolmogi
    root = math.sqrt(rows)
    return float(kolmogi(level)) / (root + 0.12 + 0.11 / root)


def wasserstein(xr, wr, xt, wt) -> float:
    import numpy as np
    grid = np.unique(np.concatenate([xr, xt]))
    diff = np.abs(_ecdf_on(xr, wr, grid) - _ecdf_on(xt, wt, grid))
    return float(np.sum(diff[:-1] * np.diff(grid)))


def _bin_edges(xr, xt, bins: int):
    """Quantile edges of the pooled sample; the last one lies just above the largest value."""
    import numpy as np
    edges = np.unique(np.quantile(np.concatenate([xr, xt]), np.linspace(0, 1, bins + 1)))
    edges[-1] = np.nextafter(edges[-1], np.inf)
    return edges


def _bin_variances(edges, xr, wr, xt, wt):
    """Variance of the difference of the bin fractions for independent rows."""
    import numpy as np
    return sum(np.histogram(x, edges, weights=w ** 2)[0] / w.sum() ** 2 for x, w in ((xr, wr), (xt, wt)))


def binned_chi2(xr, wr, xt, wt, bins: int) -> dict:
    import numpy as np
    edges = _bin_edges(xr, xt, bins)
    if edges.size < 3:
        return {"chi2": 0.0, "ndf": 0, "p": 1.0, "bins": int(edges.size - 1)}
    hr, _ = np.histogram(xr, edges, weights=wr)
    ht, _ = np.histogram(xt, edges, weights=wt)
    var = _bin_variances(edges, xr, wr, xt, wt)
    keep = var > 0
    chi2 = float(np.sum((hr[keep] / wr.sum() - ht[keep] / wt.sum()) ** 2 / var[keep]))
    ndf = int(keep.sum() - 1)
    return {"chi2": chi2, "ndf": ndf, "p": chi2_sf(chi2, ndf) if ndf > 0 else 1.0, "bins": int(edges.size - 1)}


class _Resampler:
    """Centred bootstrap of the cumulative weighted distribution of one sample over numbered cells. A group enters each
    draw with the change of the distribution when it is left out, so the draws have the delete-one-group variance. The factor
    sqrt(f / chi2(f)) per draw carries the error of a variance estimated from few groups, as in Student's t."""

    def __init__(self, cells, w, codes, n_cells: int, rng):
        import numpy as np
        self.rng, self.total, self.table, self.fractions = rng, w.sum(), None, None
        content = np.bincount(cells, w, minlength=n_cells)
        self.observed = np.cumsum(content) / content.sum()
        if codes is not None:
            n = int(codes.max()) + 1
            if n > MAX_BLOCKS:
                codes, n = (rng.permutation(n) % MAX_BLOCKS)[codes], MAX_BLOCKS
            table = np.bincount(codes * n_cells + cells, w, minlength=n * n_cells).reshape(n, n_cells) / w.sum()
            share = table.sum(axis=1, keepdims=True)
            # change of the distribution when a group is left out: whole groups, also those that hold much of the weight
            left_out = (np.cumsum(table, axis=1) - share * self.observed) / (1 - share)
            self.table = math.sqrt((n - 1) / n) * (left_out - left_out.mean(axis=0))
            self.freedom = _variance_dof(share[:, 0])
        elif (w == w[0]).all():
            self.rows, self.fractions = len(w), content / content.sum()
        else:
            self.spread = np.sqrt(np.bincount(cells, w ** 2, minlength=n_cells))

    def deviations(self, m: int):
        """m draws of (resampled minus observed) cumulative distribution, one per row."""
        import numpy as np
        if self.table is not None:
            n = len(self.table)
            draws = self.rng.multinomial(n, np.full(n, 1 / n), size=m) @ self.table
            return draws * np.sqrt(self.freedom / self.rng.chisquare(self.freedom, size=(m, 1)))
        if self.fractions is not None:
            return np.cumsum(self.rng.multinomial(self.rows, self.fractions, size=m), axis=1) / self.rows - self.observed
        sums = np.cumsum(self.rng.normal(size=(m, len(self.spread))) * self.spread, axis=1)
        return (sums - self.observed * sums[:, -1:]) / self.total


def _grid(xr, xt):
    """Upper cell edges: every distinct value, or quantiles of both samples when there are more than MAX_CELLS."""
    import numpy as np
    values = np.unique(np.concatenate([xr, xt]))
    if values.size > MAX_CELLS:
        levels = np.linspace(0, 1, MAX_CELLS // 2)
        values = np.unique(np.concatenate([np.quantile(x, levels, method="inverted_cdf") for x in (xr, xt)]))
    return values


def _tail(draws, observed: float, level: float):
    """(p-value of the observed distance, critical distance) from draws of the null: p = (1 + number not smaller) / (draws + 1),
    and p < level exactly when the observed distance is above the critical one, which lies just above a draw because draws of
    a feature with few values repeat."""
    import numpy as np
    margin = 1e-12 * max(1.0, observed)
    allowed = max(math.ceil(level * (len(draws) + 1)) - 2, 0)  # most draws not below the distance that still give p < level
    return (1 + int(np.sum(draws >= observed - margin))) / (len(draws) + 1), float(np.sort(draws)[-1 - allowed]) + margin


def cell_spread(cells, w, other_cells, other_w, pooled):
    """(content, variance) per cell of a sample of independent rows whose distribution is the pooled one; contents are fractions
    of the weight, n the effective number of rows. Equal weights: pooled and pooled / n. Other weights: a cell in which the mean
    weight is f times that of the sample has the variance pooled x f / n. In a cell without rows of the sample f is unknown: 1, or
    that of the other sample if it is larger, because samples weighted alike have their large weights in the same place. The
    variance that the rows of a cell show, sum w^2, is a lower limit: one row can hold much of the weight. The sum over
    the cells stays 1 / n."""
    import numpy as np
    n = effective_groups(w)
    if (w == w[0]).all():
        return pooled, pooled / n

    def content_and_squares(cells, w):
        return (np.bincount(cells, v, minlength=len(pooled)) / total for v, total in ((w, w.sum()), (w ** 2, w.sum() ** 2)))

    def relative(content, squares, n):
        return np.divide(squares * n, content, out=np.zeros(len(pooled)), where=content > 0)

    content, squares = content_and_squares(cells, w)
    own, other = relative(content, squares, n), relative(*content_and_squares(other_cells, other_w), effective_groups(other_w))
    variance = np.maximum(squares, pooled * np.where(own > 0, own, np.maximum(other, 1.0)) / n)
    return np.maximum(content, pooled), variance / (variance.sum() * n)


def _merged_cells(content):
    """Number of the merged cell of each cell: above MAX_ROW_CELLS neighbours share one of equal content."""
    import numpy as np
    if len(content) <= MAX_ROW_CELLS:
        return np.arange(len(content))
    ends = np.cumsum(content) / np.sum(content)
    return np.unique(np.minimum((ends * MAX_ROW_CELLS).astype(int), MAX_ROW_CELLS - 1), return_inverse=True)[1].ravel()


def row_level_test(observed: float, reference, target, n_cells: int, resamples: int, rng, level: float):
    """(p-value, critical distance) of a KS distance when all rows are independent and both samples have one distribution. It
    is drawn from the pooled cell fractions, each sample counting with its effective number of rows, so it is right for ties:
    cell counts are multinomial for equal weights; for others the content of a cell is a Poisson count times a weight, with the
    mean and the variance of cell_spread, and the total is divided out to first order. reference, target: (cell of each
    row, positive weights)."""
    import numpy as np
    rows = [effective_groups(w) for _, w in (reference, target)]
    pooled = sum(n * np.bincount(c, w, minlength=n_cells) / w.sum() for n, (c, w) in zip(rows, (reference, target)))
    merged = _merged_cells(pooled)
    pooled = np.bincount(merged, pooled)
    pooled /= pooled.sum()
    samples, distances = [(merged[c], w) for c, w in (reference, target)], []

    def drawing(sample, other, n):
        """Function of the number of draws: deviations of the cumulative distribution of the sample, one draw per row."""
        cells, w = sample
        if (w == w[0]).all():
            return lambda m: np.cumsum(rng.multinomial(round(n), pooled, size=m), axis=1) / round(n) - np.cumsum(pooled)
        content, variance = cell_spread(*sample, *other, pooled)
        below = np.cumsum(np.bincount(cells, w, minlength=len(pooled))) / w.sum()

        def draw(m):
            moved = np.cumsum(rng.poisson(content ** 2 / variance, size=(m, len(pooled))) * (variance / content) - content, axis=1)
            return moved - below * moved[:, -1:]
        return draw

    draw_reference, draw_target = drawing(*samples, rows[0]), drawing(*samples[::-1], rows[1])
    for first in range(0, resamples, RESAMPLES_PER_CHUNK):
        m = min(RESAMPLES_PER_CHUNK, resamples - first)
        distances.append(np.max(np.abs(draw_reference(m) - draw_target(m)), axis=1))
    return _tail(np.concatenate(distances), observed, level)


def bootstrap_p_values(reference, target, bins: int, resamples: int, rng, parts=(), level=0.05, row_rng=None,
                       same_kind=True) -> dict:
    """p-values of KS and binned chi2 of one feature from resampled groups. reference, target: (x, positive weights,
    group codes or None). parts: masks of target rows (periods), each compared with the whole reference by KS.
    critical_d: the distance above which the KS p-value is below the level. With row_rng the KS p-values and critical_d are the
    larger ones of the group bootstrap and of row_level_test: both have to reject. same_kind: the groups of both samples are of one kind
    (side_with_few_groups)."""
    import numpy as np
    (xr, wr, kr), (xt, wt, kt) = reference, target

    def codes_of(rows):
        return None if kt is None else np.unique(kt[rows], return_inverse=True)[1].ravel()

    grid = _grid(xr, xt)
    cells_r, cells_t = np.searchsorted(grid, xr), np.searchsorted(grid, xt)
    ref = _Resampler(cells_r, wr, kr, len(grid), rng)
    targets = [_Resampler(cells_t[m], wt[m], codes_of(m), len(grid), rng) for m in (np.ones(len(xt), dtype=bool), *parts)]
    edges = _bin_edges(xr, xt, bins)
    var = _bin_variances(edges, xr, wr, xt, wt) if edges.size > 2 else np.zeros(1)
    inverse = np.divide(1.0, var, out=np.zeros_like(var), where=var > 0)
    binned = [_Resampler(np.maximum(np.searchsorted(edges, x, side="right") - 1, 0), w, k, len(var), rng)
              for x, w, k in ((xr, wr, kr), (xt, wt, kt))]

    def ks(difference):
        return np.max(np.abs(difference), axis=-1)

    def chi2(difference):
        return np.diff(difference, axis=-1, prepend=0.0) ** 2 @ inverse

    observed = [ks(ref.observed - t.observed) for t in targets] + [chi2(binned[0].observed - binned[1].observed)]
    draws = [[] for _ in observed]
    for first in range(0, resamples, RESAMPLES_PER_CHUNK):
        m = min(RESAMPLES_PER_CHUNK, resamples - first)
        moved = ref.deviations(m)
        for drawn, t in zip(draws, targets):
            drawn.append(ks(moved - t.deviations(m)))
        draws[-1].append(chi2(binned[0].deviations(m) - binned[1].deviations(m)))
    *distances, (chi2_p, _) = [_tail(np.concatenate(d), float(o), level) for d, o in zip(draws, observed)]
    if row_rng is not None:
        for i, (rows, d) in enumerate(zip((slice(None), *parts), observed)):
            if (wr == wr[0]).all() and (wt[rows] == wt[rows][0]).all():
                # for equal weights the asymptotic test is an upper limit of the row-level one, also with ties: no draws below it
                limit = _asymptotic_p(float(d), wr, wt[rows]), _critical_distance(level, _joint_rows(wr, wt[rows]))
                if limit[0] <= distances[i][0] and limit[1] <= distances[i][1]:
                    continue
            by_rows = row_level_test(float(d), (cells_r, wr), (cells_t[rows], wt[rows]), len(grid), resamples, row_rng, level)
            distances[i] = tuple(map(max, distances[i], by_rows))
    out = {"ks": distances[0][0], "parts": [p for p, _ in distances[1:]], "chi2": chi2_p, "cells": len(grid),
           "critical_d": distances[0][1]}

    def few(rows):  # the draws know only values that some group shows
        if kt is None or grouped_side(kr, kt):
            return grouped_side(kr, kt)
        return side_with_few_groups(wr, kr, wt[rows], codes_of(rows), same_kind)

    def hidden(rows):
        samples = [(xr, wr, kr), (xt[rows], wt[rows], codes_of(rows))]
        first, other = samples if few(rows) == "reference" else samples[::-1]
        return hidden_groups_test(*first, *other[:2], other_codes=None if grouped_side(kr, kt) else other[2])

    side = few(slice(None))
    if side:
        out.update(side=side, hidden=None)
        if min(out["ks"], chi2_p) < level:
            out["hidden"], out["hidden_share"] = hidden(slice(None))
            out["missed"] = out["ks"] < level <= out["hidden"]
            out["ks"], out["chi2"] = max(out["ks"], out["hidden"]), max(chi2_p, out["hidden"])
    out["parts"] = [max(p, hidden(rows)[0]) if p < level and few(rows) else p for p, rows in zip(out["parts"], parts)]
    return out


def _group_codes(labels, name: str):
    """(distinct labels as text, code of each row). A whole number has one text whether it was stored as an integer or as
    a float. An empty or non-finite label is refused: rows without a group must not form one."""
    import numpy as np
    values, codes = np.unique(np.asarray(labels), return_inverse=True)
    if values.dtype.kind == "f" and not np.isfinite(values).all():
        raise InputError(f"{name}: a group label is not finite")
    text = [str(int(v)) if values.dtype.kind == "f" and v == int(v) else str(v).strip() for v in values]
    if any(v.lower().lstrip("+-") in ("", "nan") for v in text):
        raise InputError(f"{name}: a group label is empty or nan")
    names, merged = np.unique(np.array(text), return_inverse=True)
    return names, merged[codes.ravel()]


def effective_groups(w, codes=None) -> float:
    """1 / sum of the squared weight shares of the groups (of the rows without codes): n for n equal groups, near 1 when
    one group holds almost everything."""
    import numpy as np
    share = (w if codes is None else np.bincount(codes, w)) / w.sum()
    return 1 / float(np.sum(share ** 2))


def _variance_dof(share) -> float:
    """Degrees of freedom of a variance estimated from groups with these weight shares: the estimate is close to a sum of
    share^2 chi2(1) terms, whose mean and variance give (sum share^2)^2 / sum share^4 (Satterthwaite), less one for the
    mean. It is n - 1 for n equal groups, and at least 1: one group that holds almost everything is one term."""
    import numpy as np
    return max(float(np.sum(share ** 2) ** 2 / np.sum(share ** 4)) - 1, 1.0)


def _enough_groups(w, codes=None) -> bool:
    return effective_groups(w, codes) >= MIN_GROUPS * (1 - 1e-9)


def smallest_dof(level: float, signal: float) -> int:
    """Smallest whole number of degrees of freedom at which Student's t at this one-sided level finds a signal of this many
    standard errors with the probability POWER."""
    from scipy.special import nctdtr, stdtrit
    return next((f for f in range(1, 1000) if nctdtr(f, signal, -stdtrit(f, level)) <= 1 - POWER), 1000)


def _shortage(sample: str, w, codes, dof_needed: int):
    """Why the groups of a sample, or its rows without codes, are too few or too unequal for a test, or None. The degrees
    of freedom are a condition on groups only: they are the units whose spread is estimated from few numbers."""
    import numpy as np
    share = (w if codes is None else np.bincount(codes, w)) / w.sum()
    share, unit = share[share > 0], "rows" if codes is None else "groups"
    if not _enough_groups(w, codes):
        return (f"{sample}: {len(share)} {unit} count as {effective_groups(w, codes):.1f} of equal size, {MIN_GROUPS} are "
                "needed")
    if codes is None:
        return None
    dof = _variance_dof(share)
    if dof < dof_needed * (1 - 1e-9):
        return (f"{sample}: {len(share)} {unit}, the largest with {share.max():.0%} of the weight, give {dof:.1f} degrees of "
                f"freedom, {dof_needed} are needed")
    return None


def _shortages(samples, dof_needed: int):
    """The shortages of (name, weights, group codes or None) in one text with what helps, or None."""
    short = [(text, codes is None) for name, w, codes in samples if (text := _shortage(name, w, codes, dof_needed))]
    advice = [words for words, rows in ((MORE_ROWS, True), (MORE_GROUPS, False)) if rows in [r for _, r in short]]
    return f"{'; '.join(text for text, _ in short)}. {'. '.join(advice)}" if short else None


def _rng(seed: int, stream: int):
    """Independent random streams for one seed of either sign."""
    import numpy as np
    return np.random.default_rng([abs(seed), int(seed < 0), stream])


def held_out_rows(gr, gt, n_reference: int, n_target: int, seed: int, same_group_kind: bool):
    """Masks of the test rows of both samples: half of the groups of each. A label found in both samples is on the same
    side in both when the labels name the same kind of group. The order of the rows of a group does not matter."""
    import numpy as np
    rng = _rng(seed, 0)

    def halves(n):
        """A random half of n groups; the odd one goes to either side."""
        side = np.arange(n) + rng.integers(2)
        return rng.permutation(side % 2 == 1)

    if gr is None or gt is None or not same_group_kind:
        masks = []
        for labels, n in ((gr, n_reference), (gt, n_target)):
            if labels is None:
                masks.append(halves(n))
            else:
                names, codes = _group_codes(labels, "groups")
                masks.append(halves(len(names))[codes])
        return masks[0], masks[1]
    (names_r, codes_r), (names_t, codes_t) = _group_codes(gr, "reference groups"), _group_codes(gt, "target groups")
    shared = np.intersect1d(names_r, names_t)
    side = halves(len(shared))
    masks = []
    for names, codes in ((names_r, codes_r), (names_t, codes_t)):
        in_both = np.isin(names, shared)
        held = np.empty(len(names), dtype=bool)
        held[in_both] = side  # both lists of names are sorted
        held[~in_both] = halves(int((~in_both).sum()))
        masks.append(held[codes])
    return masks[0], masks[1]


def _below(at, sample, w):
    """Weighted fraction of the sample below each value; ties count half."""
    import numpy as np
    order = np.argsort(sample, kind="mergesort")
    ordered, cumulative = sample[order], np.concatenate([[0.0], np.cumsum(w[order])])
    low, high = np.searchsorted(ordered, at, side="left"), np.searchsorted(ordered, at, side="right")
    return (cumulative[low] + cumulative[high]) / (2 * cumulative[-1])


def auc_test(sr, wr, kr, st, wt, kt, alpha: float) -> dict:
    """One-sided test of AUC = 0.5 for the scores s, positive weights w and group codes k of the test rows."""
    import numpy as np
    from scipy.special import stdtr, stdtrit
    variances, groups, effective, freedom = [], [], [], []
    auc = float(np.sum(wt * _below(st, sr, wr)) / wt.sum())
    for w, codes, placement in ((wr, kr, 1.0 - _below(sr, st, wt)), (wt, kt, _below(st, sr, wr))):
        g = np.unique(codes, return_inverse=True)[1].ravel()
        share = np.bincount(g, w) / w.sum()
        # change of the AUC when a group is left out; its spread is the delete-one-group variance
        change = np.bincount(g, w * (placement - np.sum(w * placement) / w.sum())) / w.sum() / (1 - share)
        n = len(share)
        spread = float(np.sum((change - change.mean()) ** 2)) * (n - 1) / n
        variances.append(spread if spread > 1e-24 else 0.0)  # below: rounding of equal placements
        groups.append(n)
        effective.append(1 / float(np.sum(share ** 2)))
        freedom.append(_variance_dof(share))
    names = ("reference", "target")
    out = {"auc": auc, "auc_se": math.sqrt(sum(variances)), "n_test_groups": dict(zip(names, groups)),
           "n_eff_test_groups": dict(zip(names, effective))}
    above = auc > 0.5 + 1e-12
    if sum(variances) == 0:
        return {**out, "t": None, "dof": None, "p": 0.0 if above else 1.0, "rejects": above,
                "perfect_separation": auc > 1 - 1e-12, "critical_auc": None}
    dof = sum(variances) ** 2 / sum(v ** 2 / f for v, f in zip(variances, freedom))
    critical = 0.5 - float(stdtrit(dof, alpha)) * out["auc_se"]
    t = (auc - 0.5) / out["auc_se"]
    return {**out, "t": t, "dof": dof, "p": float(stdtr(dof, -t)), "rejects": auc > critical,
            "perfect_separation": False, "critical_auc": critical}


def rank_sum_test(sr, wr, st, wt, alpha: float):
    """One-sided p-value and critical AUC of the rank-sum test for independent rows, with the variance of the pooled scores
    (ties included), the effective numbers of rows and, for weights that depend on the score, cell_spread. Groups
    only add to this variance, and it does not vanish when a rare value is missing in a small sample. Returns (1, None) when all scores are equal."""
    import numpy as np
    from scipy.special import ndtr, ndtri
    rows_r, rows_t = effective_groups(wr), effective_groups(wt)
    both = rows_r + rows_t
    pooled, w = np.concatenate([sr, st]), np.concatenate([wr / wr.sum() * rows_r, wt / wt.sum() * rows_t]) / both
    cells = np.unique(pooled, return_inverse=True)[1].ravel()
    merged = _merged_cells(np.bincount(cells, w))[cells]
    content = np.bincount(merged, w)
    square = np.bincount(merged, w * (_below(pooled, pooled, w) - 0.5) ** 2) / content  # mean per cell
    reference, target = zip(np.split(merged, [len(sr)]), (wr, wt))
    variance = both / (both - 1) * sum(float(cell_spread(*sample, *other, content / content.sum())[1] @ square)
                                       for sample, other in ((reference, target), (target, reference)))
    if variance < 1e-24:
        return 1.0, None
    auc = float(np.sum(wt * _below(st, sr, wr)) / wt.sum())
    return float(ndtr((0.5 - auc) / math.sqrt(variance))), 0.5 - float(ndtri(alpha)) * math.sqrt(variance)


def grouped_side(kr, kt):
    """"reference" or "target" when only that sample has a group of more than one row, else None. kr, kt: group codes, or
    None for single rows."""
    import numpy as np
    several = [k is not None and np.bincount(k).max() > 1 for k in (kr, kt)]
    return None if several[0] == several[1] else "reference" if several[0] else "target"


def side_with_few_groups(wr, kr, wt, kt, same_kind=True):
    """"reference" or "target" when the groups of that sample may miss a value that the other sample shows with more confidence than
    they allow (hidden_groups_test): the only sample in groups, or the one with fewer effective groups when the other has at
    least RATIO_OF_GROUPS times as many. Without same_kind the spread of one sample says nothing about the other, so it is the one with fewer
    effective groups at every ratio. None otherwise. wr, wt: positive weights."""
    import numpy as np
    if kr is None or kt is None or grouped_side(kr, kt):
        return grouped_side(kr, kt)
    ratio = effective_groups(wt, kt) / effective_groups(wr, kr)
    if not same_kind and max(np.bincount(kr).max(), np.bincount(kt).max()) > 1:
        return "reference" if ratio > 1 else "target"
    return "reference" if ratio >= RATIO_OF_GROUPS * (1 - 1e-9) else "target" if 1 / ratio >= RATIO_OF_GROUPS * (1 - 1e-9) else None


def _comparison_cuts(x, v, y, w):
    """Values at which hidden_groups_test compares the fractions of rows at or below: every distinct value but the last for at
    most FEW_VALUES of them, otherwise the deciles of both samples together and both sides of each heavy value."""
    import numpy as np
    values, cells = np.unique(np.concatenate([x, y]), return_inverse=True)
    if len(values) <= FEW_VALUES:
        return values[:-1]
    held = np.stack([np.bincount(c, u, minlength=len(values)) / u.sum()
                     for c, u in zip(np.split(cells.ravel(), [len(x)]), (v, w))])
    deciles = np.searchsorted(np.cumsum(held.mean(axis=0)), np.arange(1, 10) / 10 - 1e-12)
    heavy = np.flatnonzero(held.max(axis=0) > HEAVY_VALUE)
    chosen = np.unique(np.concatenate([deciles, heavy, heavy - 1]))
    return values[chosen[(chosen >= 0) & (chosen < len(values) - 1)]]


def _largest_likelihood(y, count, p):
    """(b, value) of the maximum of sum count log(1 + b (y - p)) over 0 <= b <= 1/p, for each cut (row of y): the log likelihood ratio of
    the group fractions y between their best law on [0, 1] and the best one with the mean p, for a mean of y above p."""
    import numpy as np
    above, b_low, b_high = y - p[:, None], np.zeros(len(p)), 1 / p
    for _ in range(40):
        b = (b_low + b_high) / 2
        rising = (count * above / (1 + b[:, None] * above)).sum(axis=1) > 0
        b_low, b_high = np.where(rising, b, b_low), np.where(rising, b_high, b)
    return b, (count * np.log1p(b[:, None] * above)).sum(axis=1)


def _log_likelihood_ratio(y, count, fraction, rows=None, other=None):
    """For each cut (row of y) the log of the largest likelihood of the group fractions y, each found count times, and of
    fraction * rows of rows single rows, over the largest one when groups and rows have one common mean p. The law of the group fractions
    is free: any law on [0, 1], with probability on fractions that no group shows. For the rows it is the binomial likelihood. With
    other = (z, count of z) the other sample has groups too, with a free law of its own and the mean fraction. Zero where the mean
    of y is not above the fraction of the other sample."""
    import numpy as np
    groups = count.sum(axis=1)
    low, high = fraction.copy(), np.maximum((count * y).sum(axis=1) / groups, fraction)
    open_cuts = high > low + 1e-12
    if not open_cuts.any():
        return np.zeros(len(y))
    y, count, groups, low, high, seen = (a[open_cuts] for a in (y, count, groups, low, high, fraction))
    rows, other = None if rows is None else rows[open_cuts], other and [a[open_cuts] for a in other]
    for _ in range(32):  # the ratio is convex in p, with the slope below
        p = (low + high) / 2
        b, value = _largest_likelihood(y, count, p)
        if other:
            c, other_value = _largest_likelihood(1 - other[0], other[1], 1 - p)
            falling = other[1].sum(axis=1) * c < groups * b
        else:
            falling = rows * (p - seen) / (p * (1 - p)) < groups * b
        low, high = np.where(falling, p, low), np.where(falling, high, p)
    if not other:
        unseen = np.where(seen < 1, (1 - seen) * np.log(np.maximum(1 - seen, 1e-300) / (1 - p)), 0.0)
        other_value = rows * (np.where(seen > 0, seen * np.log(np.maximum(seen, 1e-300) / p), 0.0) + unseen)
    out = np.zeros(len(open_cuts))
    out[open_cuts] = value + other_value
    return out


def _group_fractions(x, w, codes, cuts, weighted: bool):
    """(fractions, counts), a row per cut: the part of each group at or below the cut and how often it counts. That is once, or if
    weighted its weight share times the effective number of groups, and not more than the variance of the weighted mean allows
    when the weights depend on the content. More than MAX_GROUP_FRACTIONS groups are brought to that many fractions."""
    import numpy as np
    n = int(codes.max()) + 1
    size = np.bincount(codes, w, minlength=n)
    held = np.stack([np.bincount(codes, w * (x <= c), minlength=n) / size for c in cuts])
    count = np.ones_like(held)
    if weighted:
        share = size / size.sum()
        square = (held - (held @ share)[:, None]) ** 2
        alike, found = square @ share * np.sum(share ** 2), square @ share ** 2
        count = np.minimum(1.0, np.divide(alike, found, out=np.ones(len(cuts)), where=found > 0))[:, None] * share / np.sum(share ** 2)
    if n > MAX_GROUP_FRACTIONS:  # share each fraction between two neighbours, which keeps the mean and only widens the spread
        coarse = np.linspace(0, 1, MAX_GROUP_FRACTIONS - 2)
        points = np.stack([np.concatenate([[0.0], np.quantile(h, coarse), [1.0]]) for h in held])
        binned = np.empty_like(points)
        for i, h in enumerate(held):
            right = np.clip(np.searchsorted(points[i], h, side="left"), 1, points.shape[1] - 1)
            width = points[i][right] - points[i][right - 1]
            part = np.divide(h - points[i][right - 1], width, out=np.ones(n), where=width > 0)
            binned[i] = (np.bincount(right, count[i] * part, minlength=points.shape[1])
                         + np.bincount(right - 1, count[i] * (1 - part), minlength=points.shape[1]))
        held, count = points, binned
    return held, count


def hidden_groups_test(x, w, codes, y, v, direction=None, other_codes=None):
    """(p-value, share) of the equality of a sample in groups (x, weights w, group codes) and one of single rows, or of more groups with
    other_codes, (y, v) when
    the groups may hold anything: a group is one draw of a fraction in [0, 1] with the mean of the rows, whatever its law, so groups
    that this sample happens to miss are allowed for. A value of the fraction h that no group shows has the likelihood
    (1 - h)^groups, however many rows there are. p = (comparisons) exp(-largest log likelihood ratio over the cuts). For fixed b and fractions 0
    or 1 that is a Chernoff bound with Bonferroni's factor; with the largest b and p taken from the data it is an approximation, tested
    with toys. share: of all groups, the smallest part that the sample must miss to explain the difference at the
    deciding cut. direction: 1 looks only for more of the first sample at or below a cut, -1 for less, None for both.
    Beside single rows each group counts once, so the content of a group must not depend on its size; for two samples in groups see
    _group_fractions."""
    import numpy as np
    cuts = _comparison_cuts(x, w, y, v)
    if not len(cuts):
        return 1.0, 0.0
    held, count = _group_fractions(x, w, codes, cuts, other_codes is not None)
    if other_codes is None:
        below = np.array([np.sum(v * (y <= c)) for c in cuts]) / v.sum()
        # effective rows from the variance of each fraction, so weights may depend on the value; not more than those of the sample
        spread = np.array([np.sum((v * ((y <= c) - b)) ** 2) for c, b in zip(cuts, below)]) / v.sum() ** 2
        rows = np.minimum(effective_groups(v), np.divide(below * (1 - below), spread, out=np.full(len(cuts), np.inf), where=spread > 0))
    else:
        others, other_count = _group_fractions(y, v, other_codes, cuts, True)
        below, rows = np.clip((others * other_count).sum(axis=1) / other_count.sum(axis=1), 0, 1), None
    best, share, sides = 0.0, 0.0, [s for s in (1, -1) if direction in (None, s)]
    for side in sides:
        groups, other = (held, below) if side == 1 else (1 - held, 1 - below)
        ratio = _log_likelihood_ratio(groups, count, other, rows,
                                      None if other_codes is None else (others if side == 1 else 1 - others, other_count))
        k = int(np.argmax(ratio))
        if ratio[k] > best:
            best, share = float(ratio[k]), 1 - float(other[k] / ((count[k] * groups[k]).sum() / count[k].sum()))
    return min(1.0, len(sides) * len(cuts) * math.exp(-best)), share


def dealt_groups_test(sr, wr, kr, st, wt, kt, alpha: float, rng, coarse: bool = False):
    """(p-value, critical AUC, number of draws) of the AUC when the groups of both samples come from one population.

    Whole groups, with their rows, scores and weights (one scale for both samples), are dealt out again to the two
    samples, as many to each as before. Valid for every law of the content, the sizes and the weights of the groups that
    is the same in both samples; not when sizes or weights differ between them by construction. The critical AUC is the
    largest that does not reject. None when there are no more than 1 / alpha ways to deal: the test could not reject.
    max(MIN_RESAMPLES, 50 / alpha) draws. coarse: for a caller that will not reject anyway, MIN_RESAMPLES draws, so p and
    the critical AUC are less exact; p is then never below 1 / (1 + MIN_RESAMPLES). All draws where one or a few deals
    could make the critical AUC 1, which would change the status."""
    import numpy as np
    kr, kt = (np.unique(k, return_inverse=True)[1].ravel() for k in (kr, kt))
    n_r, n_t = int(kr.max()) + 1, int(kt.max()) + 1
    ways = math.comb(n_r + n_t, n_t)
    if ways <= 1 / alpha:
        return None
    groups, w = np.concatenate([kr, kt + n_r]), np.concatenate([wr, wt])  # not scaled by sample: the scale would depend on the deal
    cells = np.unique(np.concatenate([sr, st]), return_inverse=True)[1].ravel()
    order = np.argsort(groups, kind="stable")
    groups, w, cells = groups[order], w[order], cells[order]
    n, last = n_r + n_t, int(cells.max()) + 1
    ends = np.searchsorted(groups, np.arange(n + 1))
    above = np.empty((n, n))  # above[a, b]: weight of the pairs with the row of group a above that of group b, ties half
    for b in range(n):
        rows = slice(ends[b], ends[b + 1])
        held = np.bincount(cells[rows], w[rows], minlength=last)
        above[:, b] = np.add.reduceat(w * (np.cumsum(held) - held / 2)[cells], ends[:-1])
    size = np.add.reduceat(w, ends[:-1])

    def auc_of(target):
        """The AUC for each row of target: 1 for the groups dealt to the target, else 0."""
        content = target @ size
        return ((target @ above) * (1 - target)).sum(axis=1) / (content * (size.sum() - content))

    observed = float(auc_of((np.arange(n) >= n_r)[None].astype(float))[0])
    every = min(MAX_DEALS, max(MIN_RESAMPLES, math.ceil(50 / alpha)))
    drawn = np.empty(0)
    for draws in (MIN_RESAMPLES, every) if coarse and ways > 1000 / alpha else (every,):
        while len(drawn) < draws:
            place = rng.random((min(RESAMPLES_PER_CHUNK, draws - len(drawn)), n))
            target = np.zeros_like(place)
            np.put_along_axis(target, np.argpartition(place, n_t - 1, axis=1)[:, :n_t], 1.0, axis=1)
            drawn = np.concatenate([drawn, auc_of(target)])
        allowed = max(0, math.ceil(alpha * (1 + draws)) - 2)  # so many draws may reach the AUC of a rejection
        critical = float(np.sort(drawn)[draws - 1 - allowed])
        if critical < 1:
            break
    return (1 + int(np.sum(drawn >= observed - 1e-12))) / (1 + draws), critical, draws


def _group_sizes(wr, kr, wt, kt) -> dict:
    """group_size_ratio and group_size_note for dealt_groups_test, empty below NAMED_SIZE_RATIO. Sizes are sums of weights."""
    size_r, size_t = float(wr.sum() / (kr.max() + 1)), float(wt.sum() / (kt.max() + 1))
    ratio = max(size_r, size_t) / min(size_r, size_t)
    if ratio < NAMED_SIZE_RATIO * (1 - 1e-9):
        return {}
    larger, smaller = ("reference", "target") if size_r > size_t else ("target", "reference")
    return {"group_size_ratio": ratio, "group_size_note": (
        f"the groups of the {larger} hold on average {ratio:.1f} times as many rows (by weight) as those of the {smaller}. A value that whole groups share, "
        "such as a flag of a dead module, can then make samples without a difference look different more often than the level says. Before you act on a "
        "rejection, look for such a value in the few largest groups")}


def _hidden_groups_detail(sample: str, w, codes, v, other_codes, p: float, share: float, level: float) -> str:
    """The text for a difference that hidden_groups_test does not confirm. sample: the one with few groups (w, codes)."""
    other, groups = "target" if sample == "reference" else "reference", int(codes.max()) + 1
    chance = (f"if {share:.1%} of all groups held other values, chance could explain the difference (p = {p:.2g}, below {level:.2g} is "
              "needed)")
    if other_codes is None or grouped_side(codes, other_codes):
        return (f"only the {sample} has groups, and its {groups} groups may miss a value that whole groups share: {chance}. "
                f"The single rows of the {other} cannot show whether groups share values. More groups of the {sample} settle it, or a group "
                f"column for the {other} if its rows have groups: its smallest independent unit (events, not files)")
    few, many = effective_groups(w, codes), effective_groups(v, other_codes)
    if many < few * RATIO_OF_GROUPS * (1 - 1e-9):  # only for groups of different kinds
        return (f"the group columns of the two samples have different names, so their groups count as of different kinds. The {sample} has {groups} groups and the {other} "
                f"{int(other_codes.max()) + 1} (effective numbers {few:.0f} and {many:.0f}). Each sample may miss a value that whole groups share, and the groups of the other do "
                f"not show how often: chance could explain the difference (p = {p:.2g}, below {level:.2g} is needed). More groups settle it. Groups of one kind, "
                "such as runs in both samples, take one column name in both. One name for groups of different kinds, such as files beside runs, gives false shifts")
    return (f"the {other} has {int(other_codes.max()) + 1} groups and the {sample} {groups} (effective numbers {many:.0f} and {few:.0f}), {many / few:.1f} times as "
            f"many. From {RATIO_OF_GROUPS} times on a further condition applies: the {groups} groups may miss a value that whole groups share, and "
            f"{chance}. More groups of the {sample} settle it. Merging groups of the {other} does not: it only hides that groups share values")


def _chunks(n: int):
    return [slice(i, min(i + ROWS_PER_CHUNK, n)) for i in range(0, n, ROWS_PER_CHUNK)]


class _Design:
    """Columns of the logistic fit: 1, the features, their squares and the products of the pairs. The features and then
    the columns are standardized with the training rows; a constant column stays zero."""

    def __init__(self, X, pairs):
        import numpy as np
        self.first, self.second = (np.array([p[i] for p in pairs], dtype=int) for i in (0, 1))
        self.centre, self.scale = X.mean(axis=0), np.where(varying(X), self._scale(X.std(axis=0), np.abs(X).max(axis=0)), np.inf)
        n, total, squares = len(X), 0.0, 0.0
        for rows in _chunks(n):
            terms = self._terms(X[rows])
            total, squares = total + terms.sum(axis=0), squares + (terms ** 2).sum(axis=0)
        self.mean = total / n
        self.spread = self._scale(np.sqrt(np.maximum(squares / n - self.mean ** 2, 0.0)), np.sqrt(squares / n) * 1e5)

    @staticmethod
    def _scale(spread, size):
        import numpy as np
        return np.where(spread > 1e-12 * size, spread, np.inf)  # inf: a constant column becomes zero

    def _terms(self, X):
        import numpy as np
        Z = (X - self.centre) / self.scale
        return np.hstack([Z, Z ** 2, Z[:, self.first] * Z[:, self.second]])

    def rows(self, X):
        import numpy as np
        return np.hstack([np.ones((len(X), 1)), (self._terms(X) - self.mean) / self.spread])

    def score(self, X, beta):
        import numpy as np
        return np.concatenate([self.rows(X[rows]) @ beta for rows in _chunks(len(X))])


def _fit_logistic(design, X, y, w):
    """Coefficients of the ridge fit by Newton steps that are halved until the penalized likelihood does not fall, or
    None when the expected gain of a step is still above 1e-6 after MAX_NEWTON_STEPS."""
    import numpy as np

    def objective(b, score):
        return float(np.sum(w * (y * score - np.logaddexp(0.0, score))) - 0.5 * RIDGE * b @ b)

    n = design.mean.size + 1
    beta, score = np.zeros(n), np.zeros(len(X))
    value = objective(beta, score)
    for _ in range(MAX_NEWTON_STEPS):
        p = np.exp(-np.logaddexp(0.0, -score))
        gradient, hessian = -RIDGE * beta, RIDGE * np.eye(n)
        for rows in _chunks(len(X)):
            D = design.rows(X[rows])
            gradient += D.T @ (w[rows] * (y[rows] - p[rows]))
            hessian += (D * (w[rows] * p[rows] * (1 - p[rows]))[:, None]).T @ D
        step = np.linalg.solve(hessian, gradient)
        gain = float(gradient @ step)
        if not math.isfinite(gain):
            return None
        if gain < 1e-6:
            return beta
        move, size = design.score(X, step), 1.0
        while (reached := objective(beta + size * step, score + size * move)) < value:
            size /= 2
            if size < 1e-6:
                return None
        beta, score, value = beta + size * step, score + size * move, reached
    return None


def _checked_sample(X, w, g, name: str):
    import numpy as np
    X, w = np.asarray(X, dtype=float), np.asarray(w, dtype=float)
    if X.ndim != 2 or X.shape[1] == 0 or w.shape != (len(X),) or (g is not None and np.shape(g) != (len(X),)):
        raise InputError(f"{name}: rows by features, one weight and one group label per row are needed")
    if not (np.isfinite(X).all() and np.isfinite(w).all()):
        raise InputError(f"{name}: non-finite values")
    if (w < 0).any() or not w.sum() > 0:
        raise InputError(f"{name}: the weights must be non-negative, with a positive sum")
    keep = w > 0  # a row of weight zero is no information: it must not count as a group or as a training row
    return X[keep], w[keep], None if g is None else np.asarray(g)[keep]


def _checked_pairs(pairs, n_features: int):
    """The sorted list of index pairs, or None for "all" above MAX_FEATURES_ALL_PAIRS."""
    if isinstance(pairs, str):
        if pairs != "all":
            raise InputError(f"pairs: 'all' or a list of index pairs, not {pairs!r}")
        if n_features > MAX_FEATURES_ALL_PAIRS:
            return None
        return [(i, j) for i in range(n_features) for j in range(i + 1, n_features)]
    out = set()
    for pair in pairs:
        i, j = sorted(int(k) for k in pair)
        if i == j or i < 0 or j >= n_features:
            raise InputError(f"pairs: {tuple(pair)} is not a pair of different features")
        out.add((i, j))
    return sorted(out)


def split_test(Xr, wr, gr, Xt, wt, gt, *, alpha, seed, classifier="logistic", pairs="all", same_group_kind=True, one_population=False) -> dict:
    """Two-sample test with a classifier trained on half of the groups and scored on the other half (module docstring).

    X: rows by features; w: non-negative weights; g: one group label per row, or None when each row is a group. alpha is
    the error rate of this test alone. pairs: "all" or a list of pairs of feature indices. same_group_kind: a label in
    both samples goes to the same side; False also asks for hidden_groups_test at every ratio of the numbers of groups.
    one_population: the groups of both samples come from one population for certain, such as two parts of one table;
    not for simulation beside data. Where the numbers of groups differ, dealt_groups_test then takes the place of
    hidden_groups_test and finds smaller differences, up to MAX_DEALT_GROUPS held-out groups and MAX_DEALS draws. The
    result has one more field, condition_for_few_groups: "permutation", "missed-groups", or None (not needed, or no test).
    With "permutation" also permutation_draws: only MIN_RESAMPLES when the other two tests do not reject, so that p and
    critical_auc are coarser then, the verdict being the same; and, when the groups of one sample are on average
    NAMED_SIZE_RATIO times as large or more, group_size_ratio and group_size_note (the condition is then less safe).
    Returns status ok or not-run with its reason; bad input is a ValueError."""
    import numpy as np
    Xr, wr, gr = _checked_sample(Xr, wr, gr, "reference")
    Xt, wt, gt = _checked_sample(Xt, wt, gt, "target")
    if Xr.shape[1] != Xt.shape[1]:
        raise InputError("reference and target have different numbers of features")
    if not 0 < alpha < 1:
        raise InputError("alpha must be in (0, 1)")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
        raise InputError("seed must be an integer")
    if classifier not in CLASSIFIERS:
        raise InputError(f"classifier must be one of {', '.join(CLASSIFIERS)}")
    if one_population and not same_group_kind:
        raise InputError("one_population needs groups of one kind")
    seed, n_features = int(seed), Xr.shape[1]
    products = _checked_pairs(pairs, n_features)
    kr, kt = (np.arange(len(X)) if g is None else _group_codes(g, name)[1]
              for X, g, name in ((Xr, gr, "reference groups"), (Xt, gt, "target groups")))
    held_r, held_t = held_out_rows(gr, gt, len(Xr), len(Xt), seed, same_group_kind)
    n_train = int((~held_r).sum() + (~held_t).sum())
    if classifier == "bdt":
        n_columns = n_features
    else:
        n_columns = 1 + 2 * n_features + (n_features * (n_features - 1) // 2 if products is None else len(products))
    out = {"status": "not-run", "reason": None, "reason_detail": None, "rejects": None, "auc": None, "auc_se": None,
           "t": None, "dof": None, "p": None, "perfect_separation": False,
           "n_test_groups": {"reference": len(np.unique(kr[held_r])), "target": len(np.unique(kt[held_t]))},
           "n_eff_test_groups": {"reference": effective_groups(wr[held_r], kr[held_r]) if held_r.any() else 0.0,
                                 "target": effective_groups(wt[held_t], kt[held_t]) if held_t.any() else 0.0},
           "n_train_rows_per_sample": {"reference": int((~held_r).sum()), "target": int((~held_t).sum())},
           "n_eff_train_rows_per_sample": {name: effective_groups(w[~held]) if (~held).any() else 0.0
                                           for name, w, held in (("reference", wr, held_r), ("target", wt, held_t))},
           "n_train_rows": n_train, "n_columns": n_columns, "critical_auc": None, "classifier": classifier,
           "alpha": alpha, "seed": seed, **({"condition_for_few_groups": None} if one_population else {})}
    short = _shortages((("reference", wr, None if gr is None else kr), ("target", wt, None if gt is None else kt)), 0)
    if short:
        return {**out, "reason": "too-few-groups", "reason_detail": short}
    if classifier == "logistic" and products is None:
        return {**out, "reason": "too-many-pairs"}
    lacking = []
    if n_train < MIN_ROWS_PER_COLUMN * n_columns:
        lacking.append(f"{n_train} training rows of both samples together, {MIN_ROWS_PER_COLUMN * n_columns} are needed "
                       f"({MIN_ROWS_PER_COLUMN} per column)")
    lacking += [f"{name}: {out['n_train_rows_per_sample'][name]} training rows count as {rows:.1f} of equal weight, {n_columns} "
                "are needed (1 per column)"
                for name, rows in out["n_eff_train_rows_per_sample"].items() if rows < n_columns * (1 - 1e-9)]
    if lacking:
        return {**out, "reason": "too-few-rows-per-column",
                "reason_detail": f"{'; '.join(lacking)}; {n_columns} columns. {MORE_ROWS}; so do fewer features or --pairs"}
    X = np.vstack([Xr[~held_r], Xt[~held_t]])
    y = np.concatenate([np.zeros((~held_r).sum()), np.ones((~held_t).sum())])
    w = np.concatenate([wr[~held_r] / wr[~held_r].sum(), wt[~held_t] / wt[~held_t].sum()]) * len(y) / 2
    if classifier == "bdt":
        try:
            import xgboost
        except ImportError:
            return {**out, "reason": "missing-dependency"}
        trees = xgboost.train({**BDT_PARAMETERS, "seed": 0}, xgboost.DMatrix(X, y, weight=w), BDT_ROUNDS)
        scores = [trees.predict(xgboost.DMatrix(x), output_margin=True).astype(float) for x in (Xr[held_r], Xt[held_t])]
    else:
        design = _Design(X, products)
        beta = _fit_logistic(design, X, y, w)
        if beta is None:
            return {**out, "reason": "not-converged"}
        scores = [design.score(x, beta) for x in (Xr[held_r], Xt[held_t])]
    result = auc_test(scores[0], wr[held_r], kr[held_r], scores[1], wt[held_t], kt[held_t], alpha)
    p_rows, critical_rows = rank_sum_test(scores[0], wr[held_r], scores[1], wt[held_t], alpha)
    if critical_rows is not None:  # both tests have to reject
        result["critical_auc"] = max(result["critical_auc"] or 0.0, critical_rows)
        result["p"], result["rejects"] = max(result["p"], p_rows), result["auc"] > result["critical_auc"]
    dof, needed = result["dof"], smallest_dof(alpha, SIGNAL_AUC)
    if dof is None:  # no spread at all: the sample with fewer decides
        dof = min(_variance_dof(np.bincount(k[h], w[h]) / w[h].sum()) for w, k, h in ((wr, kr, held_r), (wt, kt, held_t)))
    labels = None if gr is None else kr, None if gt is None else kt
    detail, missed, side = None, None, side_with_few_groups(wr, labels[0], wt, labels[1], same_group_kind)
    deal = (side and one_population and gr is not None and gt is not None
            and sum(result["n_test_groups"].values()) <= MAX_DEALT_GROUPS and 50 / alpha <= MAX_DEALS)
    if one_population and side:
        out["condition_for_few_groups"] = "permutation" if deal else "missed-groups"
    if deal:
        out.update(_group_sizes(wr, kr, wt, kt))
        dealt = dealt_groups_test(scores[0], wr[held_r], kr[held_r], scores[1], wt[held_t], kt[held_t], alpha, _rng(seed, 10 ** 6),
                                  coarse=not result["rejects"])
        out["permutation_draws"] = None if dealt is None else dealt[2]
        if dealt is None:
            halves = " and ".join(str(n) for n in result["n_test_groups"].values())
            detail = (f"the test halves have {halves} groups: at most {1 / alpha:.3g} ways to deal them out, so chance "
                      "can explain any difference")
        else:
            result["critical_auc"] = max(result["critical_auc"] or 0.0, dealt[1])
            result["p"] = max(result["p"], dealt[0])
            result["rejects"] = result["rejects"] and result["p"] < alpha
    elif side:
        # a higher score is more target-like: a target with few groups has less, such a reference more, at or below a cut
        samples = [(s, w[h], np.unique(k[h], return_inverse=True)[1].ravel())
                   for s, w, k, h in ((scores[0], wr, kr, held_r), (scores[1], wt, kt, held_t))]
        (x, v, codes), (y, u, others) = samples if side == "reference" else samples[::-1]
        others = None if grouped_side(*labels) else others
        p_hidden, share = hidden_groups_test(x, v, codes, y, u, 1 if side == "reference" else -1, others)
        if result["rejects"] and p_hidden >= alpha:
            missed = _hidden_groups_detail(side, v, codes, u, others, p_hidden, share, alpha)
        result["p"] = max(result["p"], p_hidden)  # also when nothing is rejected: a caller may use another level
    if detail is None and dof < needed * (1 - 1e-9):
        detail = f"the test halves give {dof:.1f} degrees of freedom, {needed} are needed"
    elif detail is None and result["critical_auc"] is not None and result["critical_auc"] >= 1:
        detail = f"the critical AUC is {result['critical_auc']:.2f}: even a complete separation would not be found"
    if detail:  # the AUC, its error and the critical value stay in the output, without a verdict
        return {**out, **result, "t": None, "p": None, "rejects": None, "perfect_separation": False,
                "reason": "too-few-groups",
                "reason_detail": f"{detail}. {MORE_ROWS if gr is None and gt is None else MORE_GROUPS}"}
    if missed:
        return {**out, **result, "t": None, "p": None, "rejects": None, "perfect_separation": False, "reason": "too-few-groups",
                "reason_detail": f"test half: {missed}"}
    return {**out, "status": "ok", **result}


def _correlations(X, w):
    """Weighted linear correlation of every pair of columns; NaN for a constant column. Also the standardized rows."""
    import numpy as np
    share = w / w.sum()
    centred = X - share @ X
    spread = np.sqrt(share @ centred ** 2)
    Z = centred / np.where(varying(X) & (spread > 1e-12 * np.abs(X).max(axis=0)), spread, np.nan)
    return (Z * share[:, None]).T @ Z, Z


def pair_drivers(Xr, wr, gr, Xt, wt, gt, names, pairs) -> list[dict]:
    """The pairs with the largest |difference| of the correlation, with a standard error from the group sums of the
    influence terms z_i z_j - rho (z_i^2 + z_j^2) / 2."""
    import numpy as np
    samples = []
    for sample, name in (((Xr, wr, gr), "reference"), ((Xt, wt, gt), "target")):
        X, w, g = _checked_sample(*sample, name)
        samples.append((*_correlations(X, w), w, np.arange(len(X)) if g is None else _group_codes(g, name)[1]))
    change = samples[1][0] - samples[0][0]
    if isinstance(pairs, str):
        pairs = list(zip(*np.triu_indices(len(names), 1)))
    ranked = sorted((p for p in pairs if math.isfinite(change[p])), key=lambda p: (-abs(change[p]), p))
    out = []
    for i, j in ranked[:MAX_PAIR_DRIVERS]:
        variance = 0.0
        for rho, Z, w, codes in samples:
            term = w / w.sum() * (Z[:, i] * Z[:, j] - rho[i, j] * (Z[:, i] ** 2 + Z[:, j] ** 2) / 2)
            sums = np.bincount(codes, term)
            variance += float(np.sum(sums ** 2)) * len(sums) / max(len(sums) - 1, 1)
        out.append({"features": [names[i], names[j]], "reference": float(samples[0][0][i, j]),
                    "target": float(samples[1][0][i, j]), "difference": float(change[i, j]),
                    "difference_se": math.sqrt(variance)})
    return out


def _load(path: Path, columns: list[str]) -> dict:
    import numpy as np
    if not path.is_file():
        raise InputError(f"{path} not found")
    if path.suffix == ".npz":
        with np.load(path, allow_pickle=False) as z:
            data = {k: z[k] for k in z.files}
    else:
        with path.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(line for line in fh if not line.startswith("#")))
        if not rows:
            raise InputError(f"{path}: no rows")
        data = {k: [r[k] for r in rows] for k in rows[0]}
    out = {}
    for c in columns:
        if c not in data:
            raise InputError(f"{path}: column {c!r} not found")
        out[c] = data[c]
    return out


def _weight_names(path: Path, used: set) -> list[str]:
    """Columns that look like event weights and that the call does not use."""
    import numpy as np
    if path.suffix == ".npz":
        with np.load(path, allow_pickle=False) as z:
            names = z.files
    else:
        with path.open(encoding="utf-8", newline="") as fh:
            names = next(csv.reader(line for line in fh if not line.startswith("#")))
    return [c for c in names if "weight" in c.lower() and c not in used]


def _num(values, name):
    import numpy as np
    try:
        a = np.asarray(values, dtype=float)
    except ValueError as exc:
        raise InputError(f"{name}: not numeric ({exc})") from exc
    if not np.all(np.isfinite(a)):
        raise InputError(f"{name}: non-finite values")
    return a


def analyse(args) -> dict:
    import numpy as np
    feats = [f.strip() for f in args.features.split(",") if f.strip()]
    if not feats:
        raise InputError("--features is empty")
    if args.folds < 2:
        raise InputError("--folds must be >= 2")
    if not 0 < args.alpha < 1:
        raise InputError("--alpha must be in (0, 1)")
    pairs = _named_pairs(args.pairs, feats)
    column_r = args.reference_group_column or args.group_column
    column_t = args.target_group_column or args.group_column
    ref = _load(args.reference, feats + [c for c in (args.weight_column, column_r) if c])
    tgt = _load(args.target, feats + [c for c in (args.weight_column, column_t, args.period_column) if c])
    Xr = np.column_stack([_num(ref[f], f"reference {f}") for f in feats])
    Xt = np.column_stack([_num(tgt[f], f"target {f}") for f in feats])
    wr = _num(ref[args.weight_column], "reference weight") if args.weight_column else np.ones(len(Xr))
    wt = _num(tgt[args.weight_column], "target weight") if args.weight_column else np.ones(len(Xt))
    if (wr < 0).any() or (wt < 0).any():
        raise InputError("negative weights: the distances need non-negative weights (hand signed-weight samples to "
                         "hep-statistics)")
    if not (wr.sum() > 0 and wt.sum() > 0):
        raise InputError("the weights of a sample sum to zero")
    gr = np.asarray(ref[column_r]) if column_r else None
    gt = np.asarray(tgt[column_t]) if column_t else None
    period = np.asarray(tgt[args.period_column]) if args.period_column else None
    out = compare_samples(Xr, wr, gr, Xt, wt, gt, feats, alpha=args.alpha, seed=args.seed, bins=args.bins,
                          classifier=args.classifier, pairs=pairs, same_group_kind=column_r == column_t, period=period,
                          resamples=args.resamples)
    clf = out["classifier_test"]
    clf["folds"], clf["folds_used"] = args.folds, False
    result = {"shift_detected": out["shift_detected"], "classifier_auc": clf["auc"], "classifier_z": clf["z"],
              "classifier_critical_auc": clf["critical_auc"],
              "drivers": out["drivers"], "pair_drivers": out["pair_drivers"], "not_run": out["not_run"], "groups": out["groups"],
              "per_feature": {f: {"ks_d": v["ks"]["d"], "ks_p": v["ks"]["p"], "ks_critical_d": v["ks"]["critical_d"],
                                  "ks_p_ties": v["ks"]["p_ties"], "ks_decided_by": v["ks"]["decided_by"], "few_values": v["few_values"],
                                  "wasserstein": v["wasserstein"]}
                              for f, v in out["features"].items()}}
    if "remark" in out:
        result["remark"] = out["remark"]
    if not args.weight_column:
        used = {*feats, column_r, column_t, args.period_column}
        unused = dict.fromkeys(c for path in (args.reference, args.target) for c in _weight_names(path, used))
        if unused:
            out["notes"] = result["notes"] = [f"not used: column {', '.join(unused)}; every row counts once (--weight-column)"]
    if args.outcome == "no-shift" and out["shift_detected"] is None:
        out["remark"] = result["remark"] = ("the outcome no-shift is a declaration of the analyst; this report could not decide "
                                            "(not_run) and does not support it")
    if out["periods"]:
        result["periods"] = out["periods"]
    block = {"control_sample": args.control_sample,
             "method": "domain_shift_report.py: weighted KS, Wasserstein-1, binned chi2 per feature; two-sample test with a "
                       f"{args.classifier} classifier trained on half of the groups and tested on the other half; alpha "
                       f"{args.alpha}, half for each of the two tests, Bonferroni over {len(feats)} features; p-values of the "
                       + (("distances for independent rows" + (f", with {out['row_draws']} draws for features with ties"
                                                               if out["row_draws"] else "")) if out["resamples"] is None else
                          f"distances from {out['resamples']} resamples of whole groups"),
             "result": result, "status": "not-checked" if out["shift_detected"] is None else "checked"}
    if args.outcome:
        block["outcome"] = args.outcome
    if args.nuisance:
        block["nuisance"] = args.nuisance
    return {**out, "domain_shift": block}


def compare_samples(Xr, wr, gr, Xt, wt, gt, feats, *, alpha, seed, bins=20, classifier="logistic", pairs="all",
                    same_group_kind=True, period=None, resamples=None) -> dict:
    """The whole comparison of two samples: distances, both tests and the verdict. Arguments as in split_test, but alpha is
    the error rate of the verdict; period: one label per target row for the per-period distances; resamples: number of
    group resamples (None: the smallest allowed number, at least MIN_RESAMPLES)."""
    import numpy as np
    features = {}
    for i, f in enumerate(feats):
        features[f] = {"ks": ks_test(Xr[:, i], wr, Xt[:, i], wt), "wasserstein": wasserstein(Xr[:, i], wr, Xt[:, i], wt),
                       "binned_chi2": binned_chi2(Xr[:, i], wr, Xt[:, i], wt, bins)}
    share = alpha / 2  # one half for the feature distances, one half for the classifier test
    thr = share / len(feats)
    periods = {}
    if period is not None:
        for per in sorted(set(period.tolist())):
            m = period == per
            if not wt[m].sum() > 0:  # rows of weight zero only: there is no distribution to compare
                periods[str(per)] = {f: {"ks_d": None, "ks_p": None} for f in feats}
                continue
            periods[str(per)] = {f: {"ks_d": (r := ks_test(Xr[:, i], wr, Xt[m, i], wt[m]))["d"], "ks_p": r["p"]}
                                 for i, f in enumerate(feats)}
    grouped, not_run, row_draws = gr is not None or gt is not None, [], None
    fewest = math.ceil(20 * len(feats) / share)  # a bootstrap p-value is at least 1 / (resamples + 1)
    if resamples is not None and resamples < fewest:
        raise InputError(f"at least {fewest} resamples are needed for {len(feats)} features at this alpha")
    draws = resamples or max(MIN_RESAMPLES, fewest)
    resamples = draws if grouped else None
    needed = smallest_dof(thr / 2, SIGNAL_DISTANCE)
    for f in feats:
        features[f]["ks"].update(critical_d=_critical_distance(thr, features[f]["ks"]["n_eff"]), p_ties=None)
    short, missed = _set_p_values(features, periods, (Xr, wr, gr), (Xt, wt, gt), period, bins, resamples, _rng(seed, 1), _rng(seed, 2),
                                  thr, needed, same_group_kind)
    for i, f in enumerate(feats):
        reference, target = (Xr[wr > 0, i], wr[wr > 0]), (Xt[wt > 0, i], wt[wt > 0])
        values, cells, rows = np.unique(np.concatenate([reference[0], target[0]]), return_inverse=True, return_counts=True)
        ks, cells = features[f]["ks"], np.split(cells.ravel(), [len(reference[0])])
        if not (grouped or short) and rows.max() > max(1, rows.sum() / MAX_ROW_CELLS):
            row_draws = draws
            ks["p_ties"], ks["critical_d"] = row_level_test(ks["d"], (cells[0], reference[1]), (cells[1], target[1]), len(values),
                                                            draws, _rng(seed, 3 + i), thr)
        if len(values) == 1:
            ks["critical_d"] = None  # nothing varies, so the draws cannot tell which change would be found
        ks["distinct_values"], features[f]["few_values"] = len(values), None
        ks["decided_by"] = None if ks["p"] is None else "ks.p" if ks["p_ties"] is None else "ks.p_ties"
        if len(values) <= FEW_VALUES:
            held = np.bincount(cells[0], reference[1], minlength=len(values)) / reference[1].sum()
            features[f]["few_values"] = {"values": values.tolist(), "reference_fractions": held.tolist(),
                                         "change_of_fraction_found": None, "loss_not_found": None}
    blind = [f for f in feats if (features[f]["ks"]["critical_d"] or 0) >= 1]
    if blind and not short:
        short = (f"the critical distance is 1 or more for {', '.join(blind[:5])}{' and others' if len(blind) > 5 else ''}: even "
                 f"a complete separation would not be found. {MORE_GROUPS if grouped else MORE_ROWS}")
    if short:
        not_run.append({"test": "feature-distances", "reason": "too-few-groups", "detail": short})  # each single row is a group
    elif missed:
        text = "; ".join(f"{f}: {t}" for f, t in list(missed.items())[:3]) + ("; and other features" if len(missed) > 3 else "")
        not_run.append({"test": "feature-distances", "reason": "too-few-groups", "detail": text})
    codes = [None if g is None else _group_codes(g[w > 0], name)[1] for g, w, name in ((gr, wr, "reference"), (gt, wt, "target"))]
    few = side_with_few_groups(wr[wr > 0], codes[0], wt[wt > 0], codes[1], same_group_kind)
    few_target = few == "target" or (few and not same_group_kind and not grouped_side(*codes))  # of different kinds: whichever has fewer
    in_groups = [None if k is None else effective_groups(w[w > 0], k) for w, k in ((wr, codes[0]), (wt, codes[1]))] if few_target else None
    if few_target and grouped_side(*codes):
        in_groups = [None, int(codes[1].max()) + 1]

    def missed_by_chance(h, n_values):
        """A value of the fraction h that the target has lost, which groups could also miss (hidden_groups_test). In a reference in
        groups h is taken as shared by whole groups."""
        if in_groups is None or h >= 1:
            return False
        many, few = in_groups
        if many is None:
            return 2 * (n_values - 1) * (1 - h) ** few >= thr
        p = h * many / (many + few)
        likelihood = few * math.log(1 - p) + many * (h * math.log(p / h) + (1 - h) * math.log((1 - p) / (1 - h)))
        return 2 * (n_values - 1) * math.exp(likelihood) >= thr

    for v in features.values():
        few, limit = v["few_values"], v["ks"]["critical_d"]
        if few and not short and limit is not None:
            few.update(change_of_fraction_found=limit, loss_not_found=[
                x for x, h, d in zip(few["values"], few["reference_fractions"], distance_of_a_loss(few["reference_fractions"]))
                if h > 0 and (d <= limit or missed_by_chance(h, len(few["values"])))])

    def rejects(ks):
        p = ks["p"] if ks["p_ties"] is None else ks["p_ties"]
        return p is not None and p < thr

    drivers = sorted((f for f in feats if rejects(features[f]["ks"])), key=lambda f: -features[f]["ks"]["d"])
    clf = split_test(Xr, wr, gr, Xt, wt, gt, alpha=share, seed=seed, classifier=classifier, pairs=pairs,
                     same_group_kind=same_group_kind)
    clf["method"] = (f"{classifier} classifier trained on half of the groups; AUC on the other half, Student's t with the "
                     "Welch-Satterthwaite degrees of freedom of the test groups")
    clf["auc_sigma_null"], clf["z"] = clf["auc_se"], clf["t"]  # names of earlier releases
    clf["blind_to"] = BLIND_TO[classifier]
    if clf["status"] == "not-run":
        not_run.append({"test": "classifier", "reason": clf["reason"],
                        **({"detail": clf["reason_detail"]} if clf["reason_detail"] else {})})
    shift = True if drivers or clf["rejects"] else None if not_run else False
    groups = {}
    for sample, w, g in (("reference", wr, gr), ("target", wt, gt)):
        codes = None if g is None else _group_codes(g, sample)[1]
        n = None if g is None else len(np.unique(codes[w > 0]))
        groups[sample] = {"groups": n, "effective": effective_groups(w, codes),
                          "dof": None if n is None else _variance_dof(np.bincount(codes, w) / w.sum()),
                          "blocks": None if n is None else min(n, MAX_BLOCKS)}
    limits = {**LIMITS, "dof_feature_distances": needed, "dof_classifier": smallest_dof(share, SIGNAL_AUC)}
    remarks = [f"{f}: {text}" for f in (*drivers, *missed) if (text := absent_values(
        Xr[:, feats.index(f)], wr, Xt[:, feats.index(f)], wt, features[f]["ks"]["critical_d"], thr))]
    remark = {"remark": "a real loss of values and a missing row of large weight look the same here. " + "; ".join(remarks)
              + ". Check whether that sample can hold these values and with which weights: its rows before the selection, or a "
                "larger sample"} if remarks else {}
    return {**remark, "groups": groups, "limits": limits, "features": features, "classifier_test": clf, "drivers": drivers,
            "pair_drivers": pair_drivers(Xr, wr, gr, Xt, wt, gt, feats, pairs), "feature_threshold": thr,
            "periods": periods, "resamples": resamples, "row_draws": row_draws, "shift_detected": shift,
            "verdict": {True: "shift", False: "no-shift", None: "inconclusive"}[shift], "not_run": not_run}


def distance_of_a_loss(fractions) -> list[float]:
    """The distance that the complete loss of each value makes when the others keep their proportions: h max(below, above) /
    (1 - h) for a fraction h, which is h for the first and last value and about h / 2 for one in the middle."""
    out, below = [], 0.0
    for h in fractions:
        rest = 1 - h
        out.append(h * max(below, rest - below) / rest if rest > 0 else 1.0)
        below += h
    return out


def absent_values(xr, wr, xt, wt, critical_d, level) -> str | None:
    """What a sample with unequal weights lacks, when the distance rests on it: a stretch between neighbouring values of the
    sample counts when the other sample has k rows there that chance does not explain: for rows of equal weight drawn alike,
    (m / (n + m))^k times the number of stretches is below level (n and m rows in this and the other sample). Without the rows in these stretches the distance is not above critical_d. None otherwise."""
    import numpy as np
    samples = {"reference": (xr[wr > 0], wr[wr > 0]), "target": (xt[wt > 0], wt[wt > 0])}
    kept, found = dict(samples), []
    for name, other in (("reference", "target"), ("target", "reference")):
        (x, w), (y, v) = samples[name], samples[other]
        if w.max() <= w.min() * (1 + 1e-9):
            continue
        own = np.unique(x)
        place = np.searchsorted(own, y)
        inside = own[np.minimum(place, len(own) - 1)] != y  # y is no value of this sample
        rows = np.bincount(place[inside], minlength=len(own) + 1)
        empty = inside & (rows * math.log(len(y) / (len(x) + len(y))) < math.log(level / (len(own) + 1)))[place]
        if empty.any():
            kept[other] = (y[~empty], v[~empty])
            spans = [y[empty & (place == k)] for k in np.unique(place[empty])]
            text = ", ".join(f"{s.min():g}" if s.min() == s.max() else f"{s.min():g} to {s.max():g}" for s in spans[:5])
            found.append(f"the {name}, which has unequal weights, has no row at {text}{' and others' if len(spans) > 5 else ''}, "
                         f"where the {other} holds {v[empty].sum() / v.sum():.2g} of its weight")
    if not found or not all(len(x) for x, _ in kept.values()):
        return None
    return " and ".join(found) if ks_test(*kept["reference"], *kept["target"])["d"] <= critical_d else None


def _set_p_values(features, periods, reference, target, period, bins, resamples, rng, row_rng, level, dof_needed, same_kind=True):
    """Set the p-values of the distances to None where a sample or the part of a period has too few effective groups or
    rows, and with groups replace the others by those of the group bootstrap. There the
    p-value is the larger one of the bootstrap and of independent rows (row_level_test): the spread between few groups can
    miss a rare value, and groups only add to the spread of independent rows.
    With groups in one sample only, clearly more in one, or groups of different kinds (side_with_few_groups), a p-value below the level is raised to that of hidden_groups_test.
    resamples: None without groups. Returns the reason when a sample as a whole is short, or None, and the features whose
    distance is significant only if no group with other values was missed, with the text for the user."""
    if period is not None:
        period = period[target[1] > 0]
    Xr, wr, gr = _checked_sample(*reference, "reference")
    Xt, wt, gt = _checked_sample(*target, "target")
    kr = None if gr is None else _group_codes(gr, "reference groups")[1]
    kt = None if gt is None else _group_codes(gt, "target groups")[1]

    short = _shortages((("reference", wr, kr), ("target", wt, kt)), dof_needed)
    masks = {} if period is None else {str(v): period == v for v in sorted(set(period.tolist()))}
    missed = {}
    usable = [v for v, m in masks.items() if not short and not _shortage(v, wt[m], None if kt is None else kt[m], dof_needed)]
    for i, name in enumerate(features):
        ks, chi2 = features[name]["ks"], features[name]["binned_chi2"]
        if short:
            ks["p"] = chi2["p"] = None
            if resamples:  # there the row-level critical distance would be too small
                ks["critical_d"] = None
        elif resamples:
            drawn = bootstrap_p_values((Xr[:, i], wr, kr), (Xt[:, i], wt, kt), bins, resamples, rng,
                                       [masks[v] for v in usable], level, row_rng, same_kind)
            ks.update(p=drawn["ks"], cells=drawn["cells"], critical_d=drawn["critical_d"])
            chi2["p"] = drawn["chi2"]
            if "side" in drawn:
                ks["p_hidden_groups"] = drawn["hidden"]
                if drawn.get("missed"):
                    both = [(wr, kr), (wt, kt)] if drawn["side"] == "reference" else [(wt, kt), (wr, kr)]
                    missed[name] = _hidden_groups_detail(drawn["side"], *both[0], *both[1], drawn["hidden"], drawn["hidden_share"], level)
            for v, p in zip(usable, drawn["parts"]):
                periods[v][name]["ks_p"] = p
        for v in periods:
            if v not in usable:
                periods[v][name]["ks_p"] = None
    return short, missed


def _named_pairs(text: str, feats: list[str]):
    if text == "all":
        return "all"
    pairs = []
    for item in text.split(","):
        named = [f.strip() for f in item.split(":")]
        if len(named) != 2 or named[0] == named[1] or not set(named) <= set(feats):
            raise InputError(f"--pairs: {item!r} is not A:B with two different features of --features")
        pairs.append(tuple(sorted(feats.index(f) for f in named)))
    return sorted(set(pairs))


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--target", type=Path, required=True)
    ap.add_argument("--features", required=True, help="comma-separated numeric columns")
    ap.add_argument("--control-sample", required=True, help="name of the target sample (data or control region)")
    ap.add_argument("--weight-column")
    ap.add_argument("--group-column", help="rows sharing a value form one group (run or event; no files that only divide a simulation). Without it rows count as independent; "
                                           "if whole runs share a value, equal samples were then called shifted in 67%% to 78%% of the comparisons")
    ap.add_argument("--reference-group-column", help="group column of the reference only (overrides --group-column)")
    ap.add_argument("--target-group-column", help="group column of the target only; two different names: the groups of "
                                                  "the two samples are of different kinds (files, runs), and a shift must also be larger than what "
                                                  "missed groups could explain; groups of one kind take one name")
    ap.add_argument("--period-column", help="target column for the per-period breakdown")
    ap.add_argument("--folds", type=int, default=5, help="accepted for older calls; the split test does not use it")
    ap.add_argument("--bins", type=int, default=20)
    ap.add_argument("--resamples", type=int, help="group resamples (default max(2000, 40 n_features / alpha))")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=0, help="seed of the split into halves and of the resampling")
    ap.add_argument("--classifier", choices=CLASSIFIERS, default="logistic",
                    help="bdt: xgboost trees, for differences beyond pairs of features (extra `bdt`)")
    ap.add_argument("--pairs", default="all", help="products in the logistic fit: all, or a list A:B,A:C of feature "
                                                   "pairs (needed above 50 features)")
    ap.add_argument("--domain-shift-out", type=Path)
    ap.add_argument("--outcome", choices=OUTCOMES)
    ap.add_argument("--nuisance")
    add_status_argument(ap)
    args = ap.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    defaults = [k for k in ("folds", "bins", "alpha", "seed", "classifier", "pairs", "status") if f"--{k}" not in given]
    if not (args.group_column or args.reference_group_column or args.target_group_column):
        defaults.append("group_column (each row its own group)")
    elif args.resamples is None:
        defaults.append("resamples")
    if not args.weight_column:
        defaults.append("weight_column (each row counts once)")
    inputs = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items() if k != "status"}
    head = {"status_label": args.status, "inputs": inputs, "defaults_used": defaults}
    try:
        import numpy  # noqa: F401
        import scipy.special  # noqa: F401
    except ImportError:
        print(json.dumps({"status": "missing-dependency", **head, "error": "numpy and scipy are required",
                          "install": INSTALL}))
        return exit_code("missing-dependency")
    if args.classifier == "bdt":
        try:
            import xgboost  # noqa: F401
        except ImportError:
            print(json.dumps({"status": "missing-dependency", **head, "error": "--classifier bdt needs xgboost",
                              "install": INSTALL_BDT}))
            return exit_code("missing-dependency")
    try:
        if args.outcome in ("bounded-by-nuisance", "uncorrected") and not args.nuisance:
            raise InputError(f"--outcome {args.outcome} needs --nuisance (the parameter that carries the shift)")
        out = analyse(args)
    except InputError as exc:
        print(json.dumps({"status": "rejected", **head, "error": str(exc)}, indent=1))
        return exit_code("rejected")
    if args.domain_shift_out:
        args.domain_shift_out.write_text(json.dumps({"domain_shift": out["domain_shift"]}, indent=1) + "\n",
                                         encoding="utf-8")
    status = {True: "failed", False: "ok", None: "incomplete"}[out["shift_detected"]]
    print(json.dumps({"status": status, **head, **out}, indent=1))
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
