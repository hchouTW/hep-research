#!/usr/bin/env python3
"""Post-hoc calibration of classifier scores, for two or more classes, with event weights (NumPy; SciPy optional).

Functions:
  fit_temperature        T minimizing the weighted NLL of sigmoid(logit / T) (1-D bounded minimization)
  fit_platt              a, b minimizing the weighted NLL of sigmoid(a * logit + b) (Newton, damped)
  fit_isotonic           weighted pool-adjacent-violators; returns a monotone map with linear interpolation
  reliability_curve      per-bin weighted mean predicted vs observed, with a weighted binomial uncertainty
  expected_calibration_error / max_calibration_error   weighted ECE and MCE from a reliability table
  ece_noise_floor        expected ECE of a perfectly calibrated model with the same bins (finite-sample floor)
  log_odds_table         bias of the log-odds per bin and over all events, with uncertainties and a verdict
  fit_class_temperature / fit_vector_scaling   maps for more than two classes, softmax(z / T) and
                         softmax(scale * z + offset) with z = ln p
  ratio_working_point    cut on p_i / (p_i + p_j) for a target efficiency of class i
  sample_provenance      checks and records that calibration is fit and evaluated on disjoint samples

CLI: python3 calibration.py --fit fit.csv --eval eval.csv --method temperature [--bins 15 --binning equal-mass]
     python3 calibration.py --fit val_scores.csv --eval test_scores.csv --id-col id --method vector
                            --working-point bottom/charm=0.7                       (columns score_<class>)
Inputs are CSV (columns score,label[,weight][,id]) or JSON ({"score": [...], "label": [...], "weight": [...]} or a
list of such records). Output is strict JSON with a top-level "calibration" block (copy it into the ml-artifact)
plus the reliability tables before and after, "status" (ok, incomplete, not-converged or rejected; core/status.py), "status_label" (--status) and
"model_hash": the model the scores came from (--model-hash, or --run-summary of train_classifier.py; null when not
given). With --run-summary "input_status_labels" has the status labels of the training run; a --status that is not among
them gives a warning. inference.py --calibration refuses a calibration whose model_hash names another model (F-08).
A successful run is a software check: it says the map was fit and evaluated on the samples given, not that the
calibration holds on data or under a domain shift.

Verdict and exit codes. Two fields have this name. The top-level "verdict" says what the map did: improved, worse, biased,
no-op-within-floor or inconclusive. no-op-within-floor means that the map changed nothing that the test can see, not that the
scores are calibrated. "log_odds"."after"."verdict" (for each class with more than two) says whether they are after the map: biased,
compatible or inconclusive. A biased one gives a warning with its size in "warnings", in the calibration block and on stderr, whatever the
top-level verdict is. Read the size. 1 % (p < 0.01) is the rate for scores that are exactly calibrated. A fitted map is not: it has the
error of its fit sample, which the test can find. With fit and evaluation samples of equal size, good maps got the warning in up to 11 %
of toy samples (temperature, Platt, vector) and 12 % to 32 % (isotonic), with a rare signal in 8 % (temperature) and 24 % (Platt). Compare the size
with the accuracy that you need. A larger fit sample removes this error: 1 of 100 Platt maps with ten times the events, 10 of 300 without.
The top-level verdict is inconclusive when the test that "outcome" rests on is, and, in a call with more
than two classes or with one of --classes, --class-prior-change, --working-point, --output-semantics, --outcome-basis,
--group-col, also when any class or pair ("inconclusive_tests") is undecided after the map; otherwise it repeats the outcome.
0: written, also when the outcome is worse or biased (read it). 3: such a new call with the verdict inconclusive, status
incomplete; the full output with the map is still on stdout: written, not shown to be right. An old call (two classes, none
of these options) gives 0 and a warning on stderr instead. 1: the vector fit did not converge, no map is given. 2: bad input.

Rare signals and density ratios. ECE is an absolute difference of probabilities and vanishes with the prior: odds wrong
by a factor of 3 give 0.16 at prior 0.5 and 2e-5 at prior 1e-5. The block "log_odds" therefore gives, before and after:
  * per bin the bias ln(sum w p / sum w (1 - p)) - ln(sum_signal w / sum_background w), positive when the odds are too
    high, its uncertainty, and "detectable", the average bias of the bin that would be found with 90 % probability. The
    edges come from the fit sample; neighbours are merged until 120 effective entries per class are expected;
  * "offset", one shift of all log-odds fitted to the evaluation sample, with its uncertainty and "detectable_offset";
  * "verdict": biased (offset, largest bin or all bins together deviate, p < 0.01 in total); compatible (no deviation, at
    least two bins, all judged, and a common factor of 1.25 and a factor of 2 in any bin would have been found); or
    inconclusive. "compatible" covers average errors of a bin down to "largest_bias_that_could_be_missed", not smaller ones
    and not errors that cancel inside a bin.
A bin or an offset is judged only when enough events carry it. With a well separating classifier and a rare signal, a few
background events of large weight times p do, however many events the sample has; events that should be there and are
missing are inferred from the other class. 25 effective terms are needed, the comment names what is lacking.
"change" is a paired test of the map on the same evaluation events: the log-loss before minus after, over its spread.
"outcome" follows it instead of the ECE when the weighted fraction of a class in the evaluation sample is below 1 % or
with --output-semantics density-ratio (--outcome-basis chooses), and validation.metric is then log-loss: worse, improved
(p < 0.005 each); else biased, no-op-within-floor or inconclusive, by the verdict after the map. Power: with 1,000
signal events, a common error of the odds by 1.25 is called improved in about half of the cases, one by 1.5 nearly always.
The limits are proposals, not a published standard.

Rare signal and good separation: do not trust a fitted offset because the fit converged. From a separation of about 2 standard
deviations on, a few heavy background events determine it. With 10,000 events per class of positive weight, 10 % to 20 % of
the Platt maps fitted to calibrated scores were found to be biased at a signal fraction of 1 % and separations of 2 to 4,
and 30 % to 85 % at 0.1 % or below. Beyond 4 it is worse, and the evaluation sample can no longer show it: at separation 5
and a fraction of 0.1 %, half of the maps had the odds of a typical signal event wrong by more than 3.9, a tenth by more than 27.
"fit_sample_terms" counts the terms in the fit sample that carry an offset and a slope, as above. Below 25 (offset for isotonic,
the smaller of the two for platt and vector) "map_warnings" and stderr say that the fit sample does not determine the map.
They also say when the log-odds are biased after the map and were not found to be before it. In both cases keep the scores
before the map: the uncorrected scores or, when a prior change was given (--prior-ratio-change, --class-prior-change), the
scores with the known prior change applied, without the fitted map. Two classes: hep_metrics.undo_prior_shift(p, r), or add
ln r to a logit. More classes: multiply every score_<class> by the ratio of its class (1 if none was given) and divide by the
sum over the classes, or add the logarithm of the ratio to a logit. The message adds when the evaluation sample does not
decide on those scores either. If they are biased themselves, enrich the background in the signal-like range (more events of
smaller weight), or give known class fractions with --prior-ratio-change (two classes) or --class-prior-change (more) and
--method temperature, which always fits a temperature on top. An offset alone is less wrong there than a Platt map, but not determined either: at a fraction of 0.1 %
the odds of a mean signal event were wrong by 1.09 against 1.14 (median) at separation 3 and by 1.4 against 3.9 at 5.
No warning does not mean that the map is right far from the overlap of the classes, also with balanced classes: at separation 5
these odds were wrong by about 1.4 to 1.6 (median) with Platt or a temperature, and only 10 % of the maps were warned about.
For a temperature the count (slope) does not tell good from bad maps: below 25 the odds were right
within 5 % at separations 3 and 4 and a fraction of 0.1 %, but wrong by 3 at separation 6 and 1 %; the message says "may not".
Assumptions of these uncertainties. Events are independent, or the groups of --group-col are; rows that repeat an id are
taken as one group, with a warning. The number of events per class fluctuates. In a sample normalized to fixed class
totals it does not, and the uncertainty of the offset is then too large: about 2 times at a
separation of 1.2 standard deviations (1.3 to 3), 1.4 at 2, 1.2 at 3, and little above that.
That makes the verdict inconclusive more often, not wrong.

More than two classes. The files have one column score_<class> per class (as train_classifier.py writes them) and no
column "score"; "label" is the class index in column order (in the order of --classes if given), or the class name.
Methods: temperature and vector. The validation "ece" is the mean over the classes of the ECE of each class against
the rest; "per_class" has the single ones. The log-odds of each class are tested as above, at 0.01 / number of classes. A
class that gets worse makes the outcome worse, whatever the others gain ("worse_in" names it). With --output-semantics
density-ratio, ln(p_i / p_j) is tested for every pair on the events of these two classes, and the outcome rests on the
pairs: calibrated classes do not imply calibrated ratios. A cut of --working-point is chosen on the fit sample, its
efficiencies are measured on the evaluation sample. --class-prior-change CLASS=R multiplies the odds of a class before the fit. The
change becomes part of the written map, which then has the method vector: inference.py must not be given the prior a
second time.

Separate samples. The map is fit on --fit and judged on --eval. The CLI refuses identical files (same path or same
content hash) and overlapping event ids (--id-col, required unless --no-id-check) unless --allow-same-sample is
given; the override is recorded in the output. The record of that check ("sample_check": names, both sha256 values,
the id check, "disjoint") sits inside the "calibration" block, so the ml-artifact carries it and the validator refuses
a calibration evaluated on its fit sample. An ECE measured on the fit sample is optimistic, most of all for isotonic regression.

Negative weights (NLO generators, sWeights, subtraction):
  * temperature and Platt: signed weights are kept. A one- or two-parameter fit cannot isolate single events, so
    the weighted NLL stays a sensible ratio estimator. Each class needs positive net weight; otherwise ValueError.
  * isotonic: refused by default. PAV pools adjacent blocks and averages them with their weights; a block with net
    weight <= 0 has no defined mean and breaks the monotone pooling. negative_weights="merge" (CLI
    --isotonic-negative-weights merge) first merges events adjacent in score into cells whose net weight is at
    least half of their sum |w| (a one-dimensional cell resampling that keeps the local net weight), then runs PAV
    on the cells. Fitted values outside [0, 1] are clipped and counted. Clipping negative weights to zero is not
    offered: it is the same as dropping those events, which biases the result (ml-analysis-weights.md, "Negative weights").
  * reliability/ECE: signed weights are kept per bin. Equal-mass edges use |w|. A bin with net weight <= 0 is
    reported with null values and left out of ECE and MCE; the count of such bins is in the table.

Prior shift. A classifier trained on class-balanced samples estimates p(s|x) under the training prior. Calibrate
against the prior that the probability will be used with: either undo the class balancing first
(hep_metrics.undo_prior_shift; the CLI option --prior-ratio-change r applies it to the fit and eval scores before
calibration) and calibrate on a sample weighted to the physics prior, or calibrate directly on a sample with
physics weights. Do not apply undo_prior_shift after a map that was already fit on physics-weighted data: the prior
would be corrected twice.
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
import hashlib
import itertools
import json
import math
import os
import re
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

_EPS = 1e-12
RARE_PRIOR = 0.01            # below this fraction of a class the outcome is based on log-odds [Proposal]
ALPHA = 0.01                 # p-value below which the log-odds count as biased [Proposal]
TOLERATED_ODDS = 1.25        # "compatible" needs a sample that would have found this common factor [Proposal]
TOLERATED_BIN_ODDS = 2.0     # and this factor in every single bin [Proposal]
MIN_ENTRIES = 25             # entries below which a sum is too skewed for a normal approximation at p = 0.01 [Proposal]
PLANNED_ENTRIES = 120        # entries per class and bin planned from the fit sample, to find a factor of 2 in it [Proposal]
PLANNED_TERMS = 50           # and entries of the terms of the bias there, twice what is needed [Proposal]
FEW_FIT_ENTRIES = 25         # effective entries of a class in the fit sample below which a remark is made [Proposal]
OFFSET_MARGIN = 2.5          # times 1 / sqrt(entries), added to the size an offset can find; empirical (log_odds_table) [Proposal]
FLAT = 1e-13                 # curvature of the loss, relative to the largest one, that rounding cannot tell from zero
SAME_SCORE = 1e-9            # log-odds closer than this are one score
_LOG_ODDS_END = 700.0        # exp() of it is still a number; probabilities do not change beyond
_POWER = NormalDist().inv_cdf(0.9)


# --------------------------------------------------------------------------- helpers

def _arrays(scores, labels, weights=None):
    s = np.asarray(scores, dtype=float).ravel()
    lab = np.asarray(labels).ravel()
    if lab.size and not np.all(np.isin(lab, (0, 1))):
        raise ValueError("labels must be 0 or 1")
    y = (lab == 1).astype(float)
    w = np.ones_like(s) if weights is None else np.asarray(weights, dtype=float).ravel()
    if not (s.shape == y.shape == w.shape):
        raise ValueError(f"shape mismatch: scores {s.shape}, labels {y.shape}, weights {w.shape}")
    if s.size == 0:
        raise ValueError("empty input")
    if not np.all(np.isfinite(s)) or not np.all(np.isfinite(w)):
        raise ValueError("non-finite scores or weights")
    return s, y, w


def _check_class_weights(y, w):
    ws, wb = w[y == 1].sum(), w[y == 0].sum()
    if ws <= 0 or wb <= 0:
        raise ValueError(f"net signal weight {ws} and background weight {wb} must both be positive")


def sigmoid(z):
    z = np.asarray(z, dtype=float)
    return np.where(z >= 0, 1.0 / (1.0 + np.exp(-np.abs(z))), np.exp(-np.abs(z)) / (1.0 + np.exp(-np.abs(z))))


def logit(p, eps=_EPS):
    p = np.clip(np.asarray(p, dtype=float), eps, 1.0 - eps)
    return np.log(p) - np.log1p(-p)


def _nll_from_logits(z, y, w):
    """Weighted mean binary NLL on logits, normalized by sum(w); log(1+exp(-|z|)) form for stability."""
    per = np.maximum(z, 0) - z * y + np.log1p(np.exp(-np.abs(z)))
    return float(np.sum(w * per) / np.sum(w))


def weighted_nll(prob, labels, weights=None):
    p, y, w = _arrays(prob, labels, weights)
    return _nll_from_logits(logit(p), y, w)


def _golden_min(f, lo, hi, tol=1e-8, maxiter=200):
    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = f(c), f(d)
    for _ in range(maxiter):
        if abs(b - a) < tol:
            break
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = f(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = f(d)
    return (a + b) / 2


# --------------------------------------------------------------------------- calibration maps

def fit_temperature(logits, labels, weights=None, bounds=(0.05, 20.0)):
    """Temperature T > 0 minimizing the weighted NLL of sigmoid(logits / T).

    One-dimensional bounded minimization in log T (scipy.optimize.minimize_scalar if available, else golden
    section). T > 1 softens an over-confident model; T = 1 is the identity. A result at a bound is reported as
    such (at_bound=True) and should not be trusted. Ranking, ROC and AUC are unchanged.
    """
    z, y, w = _arrays(logits, labels, weights)
    _check_class_weights(y, w)
    lo, hi = math.log(bounds[0]), math.log(bounds[1])

    def f(log_t):
        return _nll_from_logits(z / math.exp(log_t), y, w)

    try:
        from scipy.optimize import minimize_scalar
        res = minimize_scalar(f, bounds=(lo, hi), method="bounded", options={"xatol": 1e-9})
        log_t, backend = float(res.x), "scipy.minimize_scalar(bounded)"
    except ImportError:
        log_t, backend = _golden_min(f, lo, hi), "golden-section"
    t = math.exp(log_t)
    at_bound = abs(log_t - lo) < 1e-4 or abs(log_t - hi) < 1e-4
    return {"temperature": t, "nll": f(log_t), "at_bound": bool(at_bound), "backend": backend}


def apply_temperature(logits, temperature):
    return sigmoid(np.asarray(logits, dtype=float) / float(temperature))


def fit_platt(logits, labels, weights=None, max_iter=100, tol=1e-10):
    """Platt scaling: a, b minimizing the weighted NLL of sigmoid(a * logit + b). Damped Newton iterations.

    Without the target smoothing of Platt's original paper (the targets are 0 and 1). With signed weights the
    Hessian need not be positive definite; a Levenberg damping term is added until it is.
    """
    z, y, w = _arrays(logits, labels, weights)
    _check_class_weights(y, w)
    X = np.c_[z, np.ones_like(z)]
    theta = np.array([1.0, 0.0])
    W = w.sum()

    def loss(th):
        return _nll_from_logits(X @ th, y, w)

    cur = loss(theta)
    n_iter = 0
    for _ in range(max_iter):
        n_iter += 1
        p = sigmoid(X @ theta)
        grad = X.T @ (w * (p - y)) / W
        H = (X * (w * p * (1 - p))[:, None]).T @ X / W
        lam = 0.0
        while True:
            try:
                Hd = H + lam * np.eye(2)
                np.linalg.cholesky(Hd)
                break
            except np.linalg.LinAlgError:
                lam = max(1e-8, 10 * lam)
        try:
            step = np.linalg.solve(Hd, grad)
        except np.linalg.LinAlgError:
            raise ValueError("the Platt fit does not converge: the loss has no minimum (classes that the scores separate "
                             "completely, or negative weights)") from None
        alpha = 1.0
        while alpha > 1e-10:
            new = theta - alpha * step
            nl = loss(new)
            if nl <= cur:
                break
            alpha /= 2
        else:
            break
        theta, prev, cur = new, cur, nl
        if abs(prev - cur) < tol and np.max(np.abs(alpha * step)) < 1e-8:
            break
    return {"a": float(theta[0]), "b": float(theta[1]), "nll": cur, "iterations": n_iter}


def apply_platt(logits, a, b):
    return sigmoid(float(a) * np.asarray(logits, dtype=float) + float(b))


def _merge_to_positive_cells(x, w, wy, w_abs, min_net_fraction=0.5):
    """Merge score-adjacent points (sorted by x) into cells with sum(w) >= min_net_fraction * sum|w| > 0.

    Inputs are per-point net weight w, weighted label sum wy and sum |w|. Returns per-cell (lo, hi, value, weight)
    with value = sum(w y) / sum(w). A trailing remainder with too little net weight is merged into the last cell.
    """
    lo_l, hi_l, w_l, wy_l = [], [], [], []
    acc_w = acc_abs = acc_wy = 0.0
    lo = None
    for xi, wi, wyi, ai in zip(x, w, wy, w_abs):
        lo = xi if lo is None else lo
        acc_w += wi
        acc_abs += ai
        acc_wy += wyi
        if acc_w > 0 and acc_w >= min_net_fraction * acc_abs:
            lo_l.append(lo)
            hi_l.append(xi)
            w_l.append(acc_w)
            wy_l.append(acc_wy)
            acc_w = acc_abs = acc_wy = 0.0
            lo = None
    if lo is not None:
        if not w_l or w_l[-1] + acc_w <= 0:
            raise ValueError("negative weight at the high-score end cannot be merged into a positive cell")
        w_l[-1] += acc_w
        wy_l[-1] += acc_wy
        hi_l[-1] = x[-1]
    w_a = np.array(w_l)
    return np.array(lo_l), np.array(hi_l), np.array(wy_l) / w_a, w_a


def pav(values, weights):
    """Weighted pool-adjacent-violators for a non-decreasing fit. Weights must be positive.

    Returns (fitted values per input point, list of blocks as (start, stop) index ranges).
    """
    v = np.asarray(values, dtype=float)
    w = np.asarray(weights, dtype=float)
    if np.any(w <= 0):
        raise ValueError("PAV needs positive weights")
    means, wsum, starts = [], [], []
    for i in range(v.size):
        means.append(v[i])
        wsum.append(w[i])
        starts.append(i)
        while len(means) > 1 and means[-2] > means[-1]:
            m2, w2 = means.pop(), wsum.pop()
            starts.pop()
            m1, w1 = means[-1], wsum[-1]
            wsum[-1] = w1 + w2
            means[-1] = (m1 * w1 + m2 * w2) / (w1 + w2)
    fitted = np.empty_like(v)
    bounds = starts[1:] + [v.size]
    blocks = []
    for m, a, b in zip(means, starts, bounds):
        fitted[a:b] = m
        blocks.append((a, b))
    return fitted, blocks


class IsotonicMap:
    """Monotone non-decreasing map score -> probability: knots (x, y) with linear interpolation between them,
    constant outside the fitted range (the same convention as scikit-learn's IsotonicRegression)."""

    def __init__(self, x, y):
        self.x = np.asarray(x, dtype=float)
        self.y = np.asarray(y, dtype=float)

    def __call__(self, scores):
        return np.interp(np.asarray(scores, dtype=float), self.x, self.y)

    def params(self):
        return {"x": [float(a) for a in self.x], "y": [float(b) for b in self.y], "interpolation": "linear"}


def fit_isotonic(scores, labels, weights=None, negative_weights="refuse"):
    """Weighted isotonic regression of the label on the score (pool-adjacent-violators).

    Tied scores are pooled first. negative_weights: "refuse" (default) raises on any negative weight; "merge"
    merges score-adjacent events into positive-net-weight cells before PAV (see the module docstring). Returns
    (IsotonicMap, info dict).
    """
    s, y, w = _arrays(scores, labels, weights)
    _check_class_weights(y, w)
    if negative_weights not in ("refuse", "merge"):
        raise ValueError("negative_weights must be 'refuse' or 'merge'")
    n_neg = int(np.sum(w < 0))
    if n_neg and negative_weights == "refuse":
        raise ValueError(f"{n_neg} negative weights: isotonic regression refuses them by default; "
                         "use negative_weights='merge' (documented) or calibrate with temperature/Platt")
    keep = w != 0
    s, y, w = s[keep], y[keep], w[keep]
    order = np.argsort(s, kind="mergesort")
    s, y, w = s[order], y[order], w[order]
    # pool ties: one point per distinct score with its net weight
    ux, inv = np.unique(s, return_inverse=True)
    sw = np.bincount(inv, weights=w)
    swy = np.bincount(inv, weights=w * y)
    info = {"negative_weights": negative_weights, "n_negative": n_neg, "n_clipped": 0}
    if n_neg:
        lo, hi, vals, cw = _merge_to_positive_cells(ux, sw, swy, np.bincount(inv, weights=np.abs(w)))
        info["n_cells"] = int(cw.size)
    else:
        lo, hi, vals, cw = ux, ux, swy / sw, sw
    fitted, blocks = pav(vals, cw)
    xs, ys = [], []
    for a, b in blocks:
        xs += [lo[a], hi[b - 1]]
        ys += [fitted[a], fitted[a]]
    xs, ys = np.array(xs, dtype=float), np.array(ys, dtype=float)
    info["n_clipped"] = int(sum(1 for a, _ in blocks if not 0.0 <= fitted[a] <= 1.0))   # blocks out of [0, 1]
    ys = np.clip(ys, 0.0, 1.0)
    keep = np.r_[True, np.diff(xs) > 0]      # a block with one distinct score has lo == hi: keep one knot
    xs, ys = xs[keep], ys[keep]
    info["n_blocks"] = len(blocks)
    return IsotonicMap(xs, ys), info


# --------------------------------------------------------------------------- reliability and ECE

def _weighted_quantile_edges(p, w_abs, n_bins):
    order = np.argsort(p, kind="mergesort")
    ps, ws = p[order], w_abs[order]
    c = np.cumsum(ws)
    tot = c[-1]
    edges = []
    for k in range(1, n_bins):
        i = int(np.searchsorted(c, k / n_bins * tot - 1e-12 * tot, side="left"))
        edges.append(ps[min(i, ps.size - 1)])
    return np.unique(np.array(edges))


def reliability_curve(prob, labels, weights=None, n_bins=15, binning="equal-width"):
    """Weighted reliability table on predicted probabilities in [0, 1].

    Per bin: net weight W = sum w, mean predicted sum(w p)/W, observed fraction f = sum(w y)/W and its uncertainty
    sqrt([(1-f)^2 sum_{y=1} w^2 + f^2 sum_{y=0} w^2]) / W, which is the binomial sqrt(f(1-f)/N) for unit weights
    (the same formula as hep_metrics.efficiency_with_uncertainty). Equal-width bins split [0, 1]; equal-mass bins
    put the same sum |w| in each bin (tied probabilities can merge bins: n_bins_effective says how many remain).
    """
    p, y, w = _arrays(prob, labels, weights)
    if np.any(p < 0) or np.any(p > 1):
        raise ValueError("predicted probabilities must lie in [0, 1]")
    if n_bins < 1:
        raise ValueError("n_bins must be >= 1")
    if binning == "equal-width":
        idx = np.minimum((p * n_bins).astype(int), n_bins - 1)
        edges = np.linspace(0.0, 1.0, n_bins + 1)
        nb = n_bins
    elif binning == "equal-mass":
        inner = _weighted_quantile_edges(p, np.abs(w), n_bins)
        idx = np.searchsorted(inner, p, side="left")
        edges = np.r_[0.0, inner, 1.0]
        nb = inner.size + 1
    else:
        raise ValueError("binning must be 'equal-width' or 'equal-mass'")
    rows = []
    for b in range(nb):
        sel = idx == b
        wb = w[sel]
        W = float(wb.sum())
        row = {"bin": b, "lo": float(edges[b]), "hi": float(edges[b + 1]), "n": int(sel.sum()), "sum_w": W,
               "sum_w2": float(np.sum(wb ** 2)), "mean_pred": None, "observed": None, "observed_unc": None}
        if sel.any() and W > 0:
            f = float(np.sum(wb * y[sel]) / W)
            var = ((1 - f) ** 2 * np.sum(wb[y[sel] == 1] ** 2) + f ** 2 * np.sum(wb[y[sel] == 0] ** 2)) / W ** 2
            row.update(mean_pred=float(np.sum(wb * p[sel]) / W), observed=f, observed_unc=float(math.sqrt(var)))
        rows.append(row)
    n_bad = sum(1 for r in rows if r["n"] > 0 and r["sum_w"] <= 0)
    return {"binning": binning, "n_bins": n_bins, "n_bins_effective": nb, "n_nonpositive_weight_bins": n_bad,
            "bins": rows}


def _valid_rows(table):
    return [r for r in table["bins"] if r["observed"] is not None]


def expected_calibration_error(table):
    """Weighted ECE = sum_b (W_b / W) |observed_b - mean_pred_b| over bins with positive net weight."""
    rows = _valid_rows(table)
    tot = sum(r["sum_w"] for r in rows)
    if tot <= 0:
        raise ValueError("no bin with positive net weight")
    return float(sum(r["sum_w"] / tot * abs(r["observed"] - r["mean_pred"]) for r in rows))


def max_calibration_error(table):
    rows = _valid_rows(table)
    if not rows:
        raise ValueError("no bin with positive net weight")
    return float(max(abs(r["observed"] - r["mean_pred"]) for r in rows))


def ece_noise_floor(table):
    """Expected ECE of a perfectly calibrated model with these bins: sum_b (W_b/W) sqrt(2/pi) sigma_b, with
    sigma_b the binomial spread at the bin's mean prediction and its effective entries (sum w)^2/sum w^2."""
    rows = _valid_rows(table)
    tot = sum(r["sum_w"] for r in rows)
    out = 0.0
    for r in rows:
        n_eff = r["sum_w"] ** 2 / r["sum_w2"] if r["sum_w2"] > 0 else 0.0
        if n_eff > 0:
            p = r["mean_pred"]
            out += r["sum_w"] / tot * math.sqrt(2 / math.pi) * math.sqrt(max(p * (1 - p), 0.0) / n_eff)
    return float(out)


def calibration_report(prob, labels, weights=None, n_bins=15, binning="equal-width"):
    t = reliability_curve(prob, labels, weights, n_bins, binning)
    return {"ece": expected_calibration_error(t), "mce": max_calibration_error(t), "ece_floor": ece_noise_floor(t),
            "table": t}


# --------------------------------------------------------------------------- bias of the log-odds

def effective_entries(w):
    """(sum w)^2 / sum w^2, 0 when the net weight is not positive."""
    total, squares = float(np.sum(w)), float(np.sum(np.square(w)))
    return total ** 2 / squares if total > 0 and squares > 0 else 0.0


def chi_square_tail(x, k):
    """P(chi-square with k >= 1 degrees of freedom > x), by the finite sums for whole k."""
    if x <= 0:
        return 1.0
    h = x / 2
    first = 0.0 if k % 2 == 0 else 0.5
    total = 0.0 if k % 2 == 0 else math.erfc(math.sqrt(h))
    for i in range(k // 2):
        total += math.exp((i + first) * math.log(h) - h - math.lgamma(i + first + 1))
    return min(1.0, total)


def two_sided(pull):
    """P(|normal variable| > |pull|)."""
    return math.erfc(abs(pull) / math.sqrt(2))


def two_sided_limit(p):
    return NormalDist().inv_cdf(1 - p / 2)


def _odds(d):
    """exp(d) as text, also where it exceeds the range of a float."""
    return f"{math.exp(d):.3g}" if abs(d) < 700 else f"exp({d:.3g})"


def _group_sums(u, groups):
    """The sums of u over each group; u itself for independent events."""
    return u if groups is None else np.bincount(np.unique(groups, return_inverse=True)[1].ravel(), u) if u.size else u


def _log_odds_arrays(z, labels, weights):
    z, y = np.clip(np.asarray(z, dtype=float).ravel(), -_LOG_ODDS_END, _LOG_ODDS_END), np.asarray(labels).ravel() == 1
    return z, y, np.ones_like(z) if weights is None else np.asarray(weights, dtype=float).ravel()


def term_entries(z, y, w, size, groups=None, share=None):
    """The number of equal terms whose sum is as skewed as a sum of independent terms: (sum u^2)^3 / (sum |u|^3)^2.

    size = (g1, g0): the term is u = w g1 for a signal and w g0 for a background event, both given at every event. Where a
    class is the more thinly sampled one, the sample may lack just the few events that dominate the sum. There the other
    class says what to expect, because calibrated log-odds z mean W0 f0(z) = W1 f1(z) exp(-z); the larger of the observed
    and the expected sums counts. share: this is the fit sample, which plans one of that relative size, per class (signal,
    background); the expected sums then count alone, because the few events there are too noisy a guide. 0 when a class
    has no positive net weight.
    """
    y = np.asarray(y) == 1                              # as numbers, y and ~y would pick wrong events
    heaviest = float(np.abs(w).max(initial=0.0))
    if not heaviest > 0:
        return 0.0
    w = w / heaviest
    parts = []
    for c in (y, ~y):
        summed = _group_sums(w[c], None if groups is None else groups[c])
        net = float(summed.sum())
        if not net > 0:
            return 0.0
        parts.append((c, float(np.sum(summed ** 2)) / net, float(np.sum(np.abs(summed) ** 3)) / net))
    split = math.log(parts[0][1] / parts[1][1])         # above it the background has fewer effective events per unit of z
    # scaled by the largest term that enters, so that no power below leaves the range of a float
    largest = max(float(np.abs(g[own | thin]).max(initial=0.0)) for g, own, thin in zip(size, (y, ~y), (z <= split, z > split)))
    if not largest > 0:
        return 0.0
    size = [g / largest for g in size]
    totals = [0.0, 0.0]
    for (own, *moment), (other, *_), sign, thin, g, r in zip(parts, parts[::-1], (1.0, -1.0), (z <= split, z > split), size,
                                                              share or (1.0, 1.0)):
        u = np.abs(_group_sums(w[own] * g[own], None if groups is None else groups[own]))
        few, there = own & thin, other & thin
        near = np.abs(_group_sums(w[few] * g[few], None if groups is None else groups[few]))
        carried = w[there] * np.exp(sign * z[there])
        for n, (power, m) in enumerate(zip((2, 3), moment)):
            missing = m * float(np.sum(carried * np.abs(g[there]) ** power)) - float(np.sum(near ** power))
            totals[n] += (float(np.sum(u ** power)) + (missing if share or missing > 0 else 0.0)) / r ** (power - 1)
    return _skew_entries(*totals)


def _skew_entries(squares, cubes):
    """squares^3 / cubes^2; 0 without terms, or where the cubes are lost to the end of the range of a float."""
    return squares * (squares / cubes) ** 2 if squares > 0 and cubes > 1e-100 * squares else 0.0


def _class_entries(w, groups=None):
    """Entries of one class in a bin: enough for its net weight to be positive and for its spread to be known."""
    summed = _group_sums(w, groups)
    summed = summed / max(float(np.abs(summed).max(initial=0.0)), 1e-300)
    u = np.abs(summed)
    return min(effective_entries(summed), _skew_entries(float(np.sum(u ** 2)), float(np.sum(u ** 3))))


def _bin_terms(z, y, w):
    """Bias of ln(P1 / P0) - ln(W1 / W0) in one bin, and the influence per unit weight (signal, background); None if undefined."""
    y = np.asarray(y) == 1                              # as numbers, y and ~y would pick wrong events
    p, q = sigmoid(z), sigmoid(-z)
    w1, w0, p1, p0 = (float(v) for v in (w[y].sum(), w[~y].sum(), np.sum(w * p), np.sum(w * q)))
    if min(w1, w0, p1, p0) <= 0:
        return None
    common = p / p1 - q / p0
    predicted, observed = math.log(p1) - math.log(p0), math.log(w1) - math.log(w0)
    return predicted, observed, (common - 1 / w1, common + 1 / w0)


def _bin_entries(z, y, w, groups=None, share=None):
    """The smallest of: entries of the signal, of the background, and of the terms of the bias. All three must suffice."""
    y = np.asarray(y) == 1                              # as numbers, y and ~y would pick wrong events
    entries = [r * _class_entries(w[c], None if groups is None else groups[c]) for c, r in zip((y, ~y), share or (1.0, 1.0))]
    terms = _bin_terms(z, y, w) if min(entries) > 0 else None
    return (*entries, 0.0 if terms is None else term_entries(z, y, w, terms[2], groups, share))


def _detectable_bias(z, y, w, pull_limit, groups=None, share=None):
    """The average bias of a bin that passes pull_limit with 90 % probability; infinite if none does.

    An error of the odds means that a class is less frequent in the bin than the scores say, by a factor f: its sums then scale
    with f and its variance as well, so that a small class gives less power than the uncertainty at f = 1 suggests. The
    larger of the values for the two classes. With such a loss the terms can also become too few to be judged. share: see
    term_entries.
    """
    y = np.asarray(y) == 1                              # as numbers, y and ~y would pick wrong events
    columns = np.stack([sigmoid(z), sigmoid(-z), np.ones(z.size)])
    sums, squares = [], []
    for c, r in zip((y, ~y), share or (1.0, 1.0)):
        u = np.stack([_group_sums(w[c] * v[c], None if groups is None else groups[c]) for v in columns])
        sums.append(u.sum(axis=1))
        squares.append(u @ u.T / r)
    f = np.exp(-np.linspace(0.0, 7.0, 701))
    found = []
    for n in (0, 1):
        p1, p0 = (f * sums[n][k] + sums[1 - n][k] for k in (0, 1))
        net, other = f * sums[n][2], sums[1 - n][2]
        with np.errstate(all="ignore"):
            bias = np.log(p1 / p0) - (np.log(net) - math.log(other)) * (1 if n == 0 else -1)
            sign = 1 if n == 0 else -1
            variance = 0.0
            for matrix, scale, third in ((squares[n], f, -sign / net), (squares[1 - n], 1.0, np.full(f.size, sign / other))):
                a = np.stack([1 / p1, -1 / p0, third])
                variance = variance + scale * np.einsum("ik,ij,jk->k", a, matrix, a)
            enough = np.abs(bias - bias[0]) >= (pull_limit + _POWER) * np.sqrt(np.maximum(variance, 0.0))
        if not enough[1:].any():
            return math.inf
        k = int(np.argmax(enough))
        if share is None:
            fewer = np.where(y == (n == 0), f[k] * w, w)
            if term_entries(z, y, fewer, _bin_terms(z, y, fewer)[2], groups) < MIN_ENTRIES:
                return math.inf
        found.append(float(abs(bias[k] - bias[0])))
    return max(found)


def log_odds_edges(z, labels, weights, eval_entries, n_bins=15, groups=None):
    """Upper edges (all but the last) of bins in the log-odds z, from the fit sample.

    Bins start with equal shares of |w|, each class normalized to one, and neighbours are merged until PLANNED_ENTRIES
    entries of each class and PLANNED_TERMS of the terms of the bias are expected in the evaluation sample, and an average
    error by TOLERATED_BIN_ODDS would be found there. A last range that cannot
    reach this joins as many neighbours as it needs; if two bins would not remain, it stays a bin of its own, mostly not judged.
    eval_entries = (signal, background) effective entries there: only its size enters, so that the edges do not follow the
    labels that are judged. Edges lie halfway between distinct scores; scores that differ by rounding stay together.
    """
    z, y, w = _log_odds_arrays(z, labels, weights)
    share = [n / max(effective_entries(_group_sums(w[c], None if groups is None else groups[c])), 1e-300)
             for n, c in zip(eval_entries, (y, ~y))]
    if n_bins < 2 or not y.any() or y.all() or min(share) <= 0:
        return np.empty(0)
    order = np.argsort(z, kind="stable")
    z, y, w, groups = z[order], y[order], w[order], None if groups is None else groups[order]
    balanced = np.zeros_like(w)
    for chosen in (y, ~y):
        balanced[chosen] = np.abs(w[chosen]) / max(np.abs(w[chosen]).sum(), 1e-300)
    filled = np.cumsum(balanced)
    ends = np.flatnonzero(np.diff(z) > SAME_SCORE) + 1          # an event that starts a new score
    if ends.size == 0:
        return np.empty(0)
    at = np.searchsorted(filled, np.arange(1, n_bins) * filled[-1] / n_bins)
    cuts = np.unique(ends[np.minimum(np.searchsorted(ends, at, side="right"), ends.size - 1)])
    bounds = [0, *(int(c) for c in cuts), z.size]

    def enough(a, b):
        part = z[a:b], y[a:b], w[a:b]
        of = None if groups is None else groups[a:b]
        *classes, terms = _bin_entries(*part, of, share)
        return (min(classes) >= PLANNED_ENTRIES and terms >= PLANNED_TERMS
                and _detectable_bias(*part, two_sided_limit(ALPHA / 3 / n_bins), of, share) <= 0.9 * math.log(TOLERATED_BIN_ODDS))

    kept, start = [], 0
    for end in bounds[1:]:
        if enough(start, end):
            kept.append(end)
            start = end
    for k in range(len(kept) - 1, 0, -1) if start < z.size else ():
        if enough(kept[k - 1], z.size):
            kept[k:] = [z.size]
            break
    return np.array([(z[k - 1] + z[k]) / 2 for k in kept if k < z.size])


def _offset(z, y, w, groups=None):
    """Offset, its uncertainty, the influence of every event, and the entries of its terms; None without a solution."""
    y = np.asarray(y) == 1                              # as numbers, y and ~y would pick wrong events
    target = float(np.sum(w[y]))

    def excess(d):
        return float(np.sum(w * sigmoid(z - d))) - target      # falls with d for positive weights

    lo = hi = 0.0
    step, at_zero = 0.5, excess(0.0)
    while at_zero != 0 and step <= 64:
        if at_zero > 0:
            lo, hi = hi, hi + step
            if excess(hi) <= 0:
                break
        else:
            lo, hi = lo - step, lo
            if excess(lo) >= 0:
                break
        step *= 2
    else:
        if at_zero != 0:
            return None
    d = (lo + hi) / 2
    for _ in range(200):
        value = excess(d)
        if value > 0:
            lo = d
        else:
            hi = d
        q = sigmoid(z - d)
        slope = float(np.sum(w * q * (1 - q)))
        trial = d + value / slope if slope > 0 else math.inf
        trial = trial if lo <= trial <= hi else (lo + hi) / 2
        if abs(trial - d) < 1e-10:
            break
        d = trial
    q, rest = sigmoid(z - d), sigmoid(d - z)
    slope = float(np.sum(w * q * rest))
    if not slope > 0:
        return None
    influence = -w * np.where(y, rest, -q) / slope
    entries = min(term_entries(z - d, y, w, size, groups) for size in ((rest, q), (q * rest, q * rest)))
    return {"offset": float(d), "uncertainty": float(math.sqrt(np.sum(_group_sums(influence, groups) ** 2))),
            "influence": influence, "entries": entries}


def log_odds_offset(z, labels, weights=None, groups=None):
    """The shift d of all log-odds with sum w (y - sigmoid(z - d)) = 0, and its uncertainty; None without a solution.

    d > 0: the odds are too high by the factor exp(d). The uncertainty is that of an M-estimator for independent
    events, sqrt(sum w^2 (y - q)^2) / sum w q (1 - q), also valid when the weights set the prior.
    """
    found = _offset(*_log_odds_arrays(z, labels, weights), groups)
    return None if found is None else (found["offset"], found["uncertainty"])


def log_odds_table(z, labels, weights=None, edges=(), alpha=ALPHA, groups=None):
    """Bias of the log-odds z = ln(p / (1 - p)) against the labels, per bin and over all events, with a verdict.

    Per bin: bias = ln(P1 / P0) - ln(W1 / W0) with P1 = sum w p, P0 = sum w (1 - p), and W1, W0 the net weights of signal
    and background; its expectation is zero for calibrated p, however wide the bin. Variance: the sum over the events of
    w^2 [p / P1 - (1 - p) / P0 - y / W1 + (1 - y) / W0]^2 (first order, independent events or groups). A bin or an offset
    with fewer than MIN_ENTRIES entries (term_entries) has null values and enters no test. "detectable": the size that is
    found with 90 % probability; for the offset it contains an empirical margin (OFFSET_MARGIN). edges: log_odds_edges of
    another sample. The verdict is explained in the module docstring; alpha is its p-value limit.
    """
    z, y, w = _log_odds_arrays(z, labels, weights)
    groups = None if groups is None else np.unique(groups, return_inverse=True)[1].ravel()
    edges = np.asarray(edges, dtype=float)
    idx = np.searchsorted(edges, z, side="left")
    limits = [None, *(float(e) for e in edges), None]
    rows, influences, judged = [], [], []
    for b in range(edges.size + 1):
        sel = idx == b
        zb, yb, wb, gb = z[sel], y[sel], w[sel], None if groups is None else groups[sel]
        signal, background, terms = _bin_entries(zb, yb, wb, gb)
        row = {"bin": b, "lo": limits[b], "hi": limits[b + 1], "n_signal": int(yb.sum()), "n_background": int((~yb).sum()),
               "effective_signal": signal, "effective_background": background, "effective_terms": terms,
               "sum_w_signal": float(wb[yb].sum()), "sum_w_background": float(wb[~yb].sum()), "predicted_log_odds": None,
               "observed_log_odds": None, "bias": None, "uncertainty": None, "detectable": None}
        if min(signal, background, terms) >= MIN_ENTRIES:
            predicted, observed, size = _bin_terms(zb, yb, wb)
            influence = wb * np.where(yb, *size)
            row.update(predicted_log_odds=predicted, observed_log_odds=observed, bias=predicted - observed,
                       uncertainty=float(math.sqrt(np.sum(_group_sums(influence, gb) ** 2))))
            influences.append((sel, influence))
            judged.append((row, (zb, yb, wb), gb))
        rows.append(row)
    used = [r for r in rows if r["bias"] is not None]
    found = _offset(z, y, w, groups) if y.any() and not y.all() else None
    entries = 0.0 if found is None else found["entries"]
    if entries < MIN_ENTRIES:
        found = None
    # three looks at one sample: the offset, the largest bin, all bins together
    p_values = [] if found is None else [two_sided(found["offset"] / found["uncertainty"])]
    chi_square = None
    if used:
        pulls = [r["bias"] / r["uncertainty"] for r in used]
        chi_square = float(np.sum(np.square(pulls))) if groups is None else _correlated_chi_square(used, influences, groups)
        p_values += [len(used) * two_sided(max(pulls, key=abs)), chi_square_tail(chi_square, len(used))]
    for r, events, of in judged:
        r["detectable"] = _detectable_bias(*events, two_sided_limit(alpha / 3 / len(used)), of)
    worst = max(used, key=lambda r: r["detectable"], default=None)
    out = {"verdict": "inconclusive", "offset": None, "offset_uncertainty": None, "detectable_offset": None, "offset_entries": entries,
           "largest_bias_that_could_be_missed": None if worst is None else {k: worst[k] for k in ("lo", "hi", "detectable")},
           "chi_square": chi_square, "n_bins_used": len(used), "n_bins_not_judged": len(rows) - len(used), "entries_needed": MIN_ENTRIES,
           "p_value": min(1.0, 3 * min(p_values)) if p_values else None, "p_value_limit": alpha,
           "effective_signal": effective_entries(w[y]), "effective_background": effective_entries(w[~y]), "bins": rows}
    if found is not None:
        out.update(offset=found["offset"], offset_uncertainty=found["uncertainty"],
                   # empirical margin, not derived: set after a toy run in which two cases found only 78 % and 66 % of such shifts
                   detectable_offset=(two_sided_limit(alpha / 3) + _POWER + OFFSET_MARGIN / math.sqrt(entries)) * found["uncertainty"])
    if p_values and out["p_value"] < alpha:
        out["verdict"] = "biased"
    elif (found is not None and len(rows) > 1 and len(used) == len(rows)
          and out["detectable_offset"] <= math.log(TOLERATED_ODDS) and worst["detectable"] <= math.log(TOLERATED_BIN_ODDS)):
        out["verdict"] = "compatible"
    return out


def _correlated_chi_square(used, influences, groups):
    """Chi-square of the bins when a group can have events in several of them."""
    sums = np.zeros((int(groups.max()) + 1, len(used)))
    for k, (sel, influence) in enumerate(influences):
        sums[:, k] = np.bincount(groups[sel], influence, sums.shape[0])
    bias = np.array([r["bias"] for r in used])
    return float(bias @ np.linalg.pinv(sums.T @ sums, hermitian=True) @ bias)


def log_odds_change(z_before, z_after, labels, weights=None, alpha=ALPHA, groups=None):
    """Did the map help? A paired test on the same events, and the terms of the change per event.

    The sum of w (loss before - loss after), with the log-loss of signal against background, over its own spread: the noise
    that both share cancels. "better" or "worse" at a two-sided alpha / 2. "worse" also when the offset moves away from zero
    significantly (one-sided alpha / 2) and is significant after the map. "none": no significant change. "inconclusive":
    too few entries for the test. A map that moves every log-odds by at most 1e-6 (above 1: 1e-6 of its size) changes nothing: this is rounding,
    also that of log-odds in single precision. Stored probabilities do not have this precision near 1, where their rounding is larger.
    """
    (before, y, w), (after, *_) = (_log_odds_arrays(z, labels, weights) for z in (z_before, z_after))
    if np.all(np.abs(after - before) <= 1e-6 * np.maximum(np.abs(before), 1.0)):
        after = before
    loss = [[np.minimum(np.logaddexp(0.0, s * z), -math.log(_EPS)) for s in (-1.0, 1.0)] for z in (before, after)]
    gain = [b - a for b, a in zip(*loss)]
    terms = w * np.where(y, *gain)
    spread = float(math.sqrt(np.sum(_group_sums(terms, groups) ** 2)))
    # a bad map misjudges how many events are missing, and so can the scores before it
    entries = min(term_entries(v, y, w, gain, groups) for v in (before, after)) if spread > 0 and y.any() and not y.all() else 0.0
    limit = two_sided_limit(alpha / 2)
    out = {"verdict": "none" if spread == 0 else "inconclusive", "loss_pull": None, "loss_entries": entries, "pull_limit": limit,
           "offset_moved_away": None, "offset_moved_away_uncertainty": None}
    if spread > 0 and entries >= MIN_ENTRIES:
        pull = float(terms.sum()) / spread
        out.update(loss_pull=pull, verdict="better" if pull > limit else "worse" if pull < -limit else "none")
    offsets = [_offset(z, y, w, groups) if y.any() and not y.all() else None for z in (before, after)]
    if all(o is not None and o["entries"] >= MIN_ENTRIES for o in offsets):
        earlier, later = offsets
        moved = abs(later["offset"]) - abs(earlier["offset"])
        influence = math.copysign(1, later["offset"]) * later["influence"] - math.copysign(1, earlier["offset"]) * earlier["influence"]
        unc = float(math.sqrt(np.sum(_group_sums(influence, groups) ** 2)))
        out.update(offset_moved_away=moved, offset_moved_away_uncertainty=unc)
        if moved > limit * unc and 3 * two_sided(later["offset"] / later["uncertainty"]) < alpha:
            out["verdict"] = "worse"
    return out, [w * np.where(y, *side) for side in loss]


def log_odds_outcome(changes, before, after):
    """worse, improved, biased, no-op-within-floor or inconclusive, from the changes (log_odds_change) and the tables before and
    after the map, one of each per class or pair. One that got worse decides, whatever the others gain. Where the paired test
    has too few entries (an isotonic map with p = 0 has a few huge losses), biased before and compatible after is better."""
    found, verdicts = {c["verdict"] for c in changes}, {t["verdict"] for t in after}
    if any((c["verdict"], b["verdict"], a["verdict"]) == ("inconclusive", "biased", "compatible") for c, b, a in zip(changes, before, after)):
        found.add("better")
    if "worse" in found:
        return "worse"
    if "better" in found:
        return "improved"
    if "biased" in verdicts:
        return "biased"
    return "no-op-within-floor" if verdicts == {"compatible"} else "inconclusive"


def _range(row):
    lo, hi = ("-inf" if row["lo"] is None else f"{row['lo']:.3g}"), ("inf" if row["hi"] is None else f"{row['hi']:.3g}")
    return f"log-odds {lo} to {hi}"


def log_odds_comment(table, name=""):
    """What the verdict means: what was found, what could have been missed, what is lacking."""
    where = f"{name}: " if name else ""
    used = [r for r in table["bins"] if r["bias"] is not None]
    missed = table["largest_bias_that_could_be_missed"]
    size = "of any size" if missed is None or math.isinf(missed["detectable"]) else f"up to a factor of {_odds(missed['detectable'])}"
    power = "" if missed is None else f"an average error of the odds in a bin {size} could have been missed ({_range(missed)})"
    if table["verdict"] == "biased":
        parts = [] if table["offset"] is None else [f"offset {table['offset']:+.3g} +- {table['offset_uncertainty']:.2g}"]
        if used:
            worst = max(used, key=lambda r: abs(r["bias"] / r["uncertainty"]))
            parts.append(f"most significant bin {worst['bias']:+.3g} +- {worst['uncertainty']:.2g} ({_range(worst)})")
        return (f"{where}the calibrated log-odds are biased (p = {table['p_value']:.2g}): {', '.join(parts)}. Judge the size: a small one can be "
                "the statistical error of the fit sample, which more fit events reduce")
    if table["verdict"] == "compatible":
        return (f"{where}no bias found; a common error of the odds by a factor of {_odds(table['detectable_offset'])} would have been found "
                f"with 90 % probability; {power}")
    lacks = []
    for r in table["bins"]:
        if r["bias"] is None:
            kind = min(("signal", "background", "terms"), key=lambda k: r[f"effective_{k}"])
            lacks.append(f"{_range(r)}: {r[f'effective_{kind}']:.3g} effective " + {
                "terms": "terms of the bias (a few events with large weight times probability carry it)"}.get(kind, f"{kind} entries"))
    if table["offset"] is None:
        lacks.append(f"common offset: {table['offset_entries']:.3g} effective terms")
    text = (f"{where}the evaluation sample does not decide whether the log-odds are calibrated ({table['effective_signal']:.3g} effective "
            f"signal and {table['effective_background']:.3g} background entries)")
    if lacks:
        text += f". Not judged, {table['entries_needed']} are needed: {'; '.join(lacks)}"
    if len(table["bins"]) == 1:
        text += ". One bin only: an error of the shape cannot be seen"
    if table["detectable_offset"] is not None:
        text += f". A common error of the odds is found with 90 % probability above a factor of {_odds(table['detectable_offset'])}"
    if power:
        text += f". Where judged, {power}"
    return text + ". More events of both classes in the ranges named, or weights that spread less, would help"


# --------------------------------------------------------------------------- more than two classes

def _class_arrays(z, labels, weights=None):
    z = np.asarray(z, dtype=float)
    y = np.asarray(labels).ravel()
    if z.ndim != 2 or z.shape[1] < 2:
        raise ValueError(f"need one column of scores per class, got shape {z.shape}")
    w = np.ones(z.shape[0]) if weights is None else np.asarray(weights, dtype=float).ravel()
    if not z.shape[0] == y.size == w.size:
        raise ValueError(f"shape mismatch: scores {z.shape}, labels {y.shape}, weights {w.shape}")
    if y.size == 0:
        raise ValueError("empty input")
    if not np.all(np.isfinite(z)) or not np.all(np.isfinite(w)):
        raise ValueError("non-finite scores or weights")
    if not np.all(np.isin(y, np.arange(z.shape[1]))):
        raise ValueError(f"labels must be class indices 0 to {z.shape[1] - 1}")
    y = y.astype(int)
    net = np.bincount(y, w, z.shape[1])
    if np.any(net <= 0):
        raise ValueError(f"every class needs a positive net weight, got {[float(v) for v in net]}")
    return z, y, w


def class_log_probability(scores, kind="prob"):
    """z = ln p clipped at 1e-12, the input of the class maps, from probabilities [N, C] or logits [N, C]."""
    s = np.asarray(scores, dtype=float)
    if kind == "logit":
        return np.maximum(log_softmax(s), math.log(_EPS))
    return np.log(np.clip(s, _EPS, None))


def log_softmax(u):
    u = np.asarray(u, dtype=float)
    top = u - u.max(axis=1, keepdims=True)
    return top - np.log(np.sum(np.exp(top), axis=1, keepdims=True))


def one_vs_rest_log_odds(log_p, c):
    """ln(p_c / (1 - p_c)), with 1 - p_c summed from the other classes, so that p_c near one keeps its precision."""
    rest = np.delete(log_p, c, axis=1)
    top = rest.max(axis=1, keepdims=True)
    return log_p[:, c] - top[:, 0] - np.log(np.sum(np.exp(rest - top), axis=1))


def _class_nll(u, y, w):
    return float(-np.sum(w * log_softmax(u)[np.arange(y.size), y]) / np.sum(w))


def fit_class_temperature(z, labels, weights=None, bounds=(0.05, 20.0)):
    """T > 0 minimizing the weighted NLL of softmax(z / T); z [N, C] = ln p, labels = class index. As fit_temperature."""
    z, y, w = _class_arrays(z, labels, weights)
    lo, hi = math.log(bounds[0]), math.log(bounds[1])

    def f(log_t):
        return _class_nll(z / math.exp(log_t), y, w)

    try:
        from scipy.optimize import minimize_scalar
        res = minimize_scalar(f, bounds=(lo, hi), method="bounded", options={"xatol": 1e-9})
        log_t, backend = float(res.x), "scipy.minimize_scalar(bounded)"
    except ImportError:
        log_t, backend = _golden_min(f, lo, hi), "golden-section"
    at_bound = abs(log_t - lo) < 1e-4 or abs(log_t - hi) < 1e-4
    return {"temperature": math.exp(log_t), "nll": f(log_t), "at_bound": bool(at_bound), "backend": backend}


def fit_vector_scaling(z, labels, weights=None, max_iter=200):
    """scale and offset [C] minimizing the weighted NLL of softmax(scale * z + offset), z [N, C] = ln p. Damped Newton.

    A constant added to every offset changes nothing, so the first offset is 0. "converged" is False when the loss has
    no minimum that the iteration reaches, for example with classes that the scores separate completely, or when signed
    weights leave a direction in which the loss still falls. "flat" says that a parameter is not determined by the sample.
    """
    z, y, w = _class_arrays(z, labels, weights)
    n, c = z.shape
    total = w.sum()
    hit = np.zeros((n, c))
    hit[np.arange(n), y] = 1.0
    free = np.r_[np.arange(c), np.arange(c + 1, 2 * c)]        # all but the first offset
    theta = np.r_[np.ones(c), np.zeros(c)]

    def loss(th):
        return _class_nll(z * th[:c] + th[c:], y, w)

    def derivatives(th):
        p = np.exp(log_softmax(z * th[:c] + th[c:]))
        rest = w[:, None] * (p - hit)
        grad = np.r_[np.sum(rest * z, axis=0), rest.sum(axis=0)] / total
        joint = np.hstack([p * z, p])
        hess = -(joint * w[:, None]).T @ joint
        wp = w[:, None] * p
        a, b = np.arange(c), np.arange(c, 2 * c)
        hess[a, a] += np.sum(wp * z * z, axis=0)
        hess[b, b] += wp.sum(axis=0)
        cross = np.sum(wp * z, axis=0)
        hess[a, b] += cross
        hess[b, a] += cross
        return grad[free], hess[np.ix_(free, free)] / total

    current, converged, n_iter = loss(theta), False, 0
    for n_iter in range(1, max_iter + 1):
        grad, hess = derivatives(theta)
        values, vectors = np.linalg.eigh(hess)
        curvature = np.abs(values)                  # downhill also where signed weights bend the loss the other way
        steep = curvature > FLAT * curvature.max()
        if not steep.any():
            break
        step = vectors[:, steep] @ ((vectors[:, steep].T @ grad) / curvature[steep])
        size, slope = 1.0, float(grad @ step)
        while True:
            trial = theta.copy()
            trial[free] -= size * step
            value = loss(trial)
            # a fall below the rounding of the loss cannot be seen in it; there the Newton step itself is the measure
            if value <= current or (slope < 1e-14 * max(1.0, abs(current)) and np.max(np.abs(step)) < 1e-3):
                break
            size /= 2
            if size < 1e-10:
                return _vector_result(theta, c, current, n_iter, False, hess)
        theta, current = trial, value
        if np.max(np.abs(size * step)) < 1e-9:
            converged = True
            break
    return _vector_result(theta, c, current, n_iter, converged, derivatives(theta)[1])


def _vector_result(theta, c, nll, n_iter, converged, hess):
    values = np.linalg.eigvalsh(hess)
    limit = FLAT * float(np.abs(values).max())
    return {"scale": [float(v) for v in theta[:c]], "offset": [float(v) for v in theta[c:]], "nll": nll,
            "iterations": n_iter, "converged": bool(converged and values[0] >= -limit), "flat": bool(abs(values[0]) <= limit)}


def class_map_log_probability(z, params):
    """ln of the calibrated probabilities [N, C] for "params" of a temperature or vector map (interface: z = ln p)."""
    z = np.asarray(z, dtype=float)
    if "temperature" in params:
        return log_softmax(z / float(params["temperature"]))
    return log_softmax(z * np.asarray(params["scale"], dtype=float) + np.asarray(params["offset"], dtype=float))


def class_calibration_report(log_p, labels, weights=None, n_bins=15, binning="equal-width"):
    """calibration_report of every class against the rest, and the means over the classes."""
    p = np.minimum(np.exp(log_p), 1.0)
    single = [calibration_report(p[:, c], np.asarray(labels) == c, weights, n_bins, binning) for c in range(p.shape[1])]
    return {"ece": float(np.mean([r["ece"] for r in single])), "mce": max(r["mce"] for r in single),
            "ece_floor": float(np.mean([r["ece_floor"] for r in single])), "per_class": single}


def ratio_score(log_p, i, j):
    """p_i / (p_i + p_j), computed from the probabilities as a reader of the scored sample does; NaN when both are 0."""
    p = np.exp(np.asarray(log_p, dtype=float)[:, [i, j]])
    with np.errstate(invalid="ignore", divide="ignore"):
        return p[:, 0] / (p[:, 0] + p[:, 1])


def _pass_efficiency(passed, w, groups=None):
    """Weighted efficiency and its uncertainty (the formula of hep_metrics.efficiency_with_uncertainty)."""
    total = float(w.sum())
    eff = float(w[passed].sum() / total)
    if groups is not None:
        return eff, float(math.sqrt(np.sum(_group_sums(w * (passed - eff), groups) ** 2)) / total)
    return eff, float(math.sqrt((1 - eff) ** 2 * np.sum(w[passed] ** 2) + eff ** 2 * np.sum(w[~passed] ** 2)) / total)


def ratio_working_point(fit, evaluation, i, j, target, groups=None):
    """Cut on p_i / (p_i + p_j) with an efficiency of at least `target` for class i.

    fit and evaluation are (ln p [N, C], class index, weights). The cut is the highest one that reaches the target on
    the fit sample, placed halfway to the next lower score there, so that rounding cannot move tied scores across it.
    The efficiencies of class i and class j are measured on the evaluation sample; groups: its correlated units.
    """
    if not 0.0 < target <= 1.0:
        raise ValueError(f"the target efficiency must be in (0, 1], got {target}")
    log_p, y, w = fit
    s = ratio_score(log_p, i, j)
    chosen = (y == i) & np.isfinite(s)
    values, inverse = np.unique(s[chosen], return_inverse=True)
    passing = np.cumsum(np.bincount(inverse, w[chosen], values.size)[::-1])[::-1] / w[y == i].sum()
    reached = np.flatnonzero(passing >= target - 1e-12)
    if reached.size == 0:
        raise ValueError(f"an efficiency of {target} is not reached on the fit sample")
    lowest = float(values[reached[-1]])
    below = s[((y == i) | (y == j)) & (s < lowest)]
    cut = (lowest + float(below.max())) / 2 if below.size else lowest * (1 - 1e-12)
    log_p, y, w = evaluation
    s = ratio_score(log_p, i, j)
    out = {"target_efficiency": float(target), "cut": cut}
    for name, c in (("numerator", i), ("denominator", j)):
        own = y == c
        if w[own].sum() <= 0:
            raise ValueError(f"class index {c} has no positive net weight in the evaluation sample")
        passed = s[own] >= cut
        out[f"{name}_efficiency"], out[f"{name}_efficiency_uncertainty"] = _pass_efficiency(passed, w[own], None if groups is None else groups[own])
        out[f"{name}_effective_entries_passing"] = effective_entries(w[own][passed])
    return out


# --------------------------------------------------------------------------- sample provenance

def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sample_provenance(fit_sample, eval_sample, fit_ids=None, eval_ids=None, allow_same_sample=False):
    """Check that the calibration fit and evaluation samples are disjoint, and return a record of the check.

    fit_sample / eval_sample are names or file paths. Files are compared by path and by content hash; event ids,
    when given, are compared for overlap. Raises ValueError when the samples are the same or overlap, unless
    allow_same_sample=True, in which case the record says so ("disjoint": false, "same_sample_allowed": true).
    """
    rec = {"fit_sample": str(fit_sample), "eval_sample": str(eval_sample), "checks": [], "disjoint": None,
           "same_sample_allowed": bool(allow_same_sample)}
    same = str(fit_sample) == str(eval_sample)
    rec["checks"].append("name")
    if os.path.isfile(str(fit_sample)) and os.path.isfile(str(eval_sample)):
        rec["fit_sha256"], rec["eval_sha256"] = _sha256(fit_sample), _sha256(eval_sample)
        same = same or os.path.samefile(fit_sample, eval_sample) or rec["fit_sha256"] == rec["eval_sha256"]
        rec["checks"].append("sha256")
    overlap = 0
    if fit_ids is not None and eval_ids is not None:
        overlap = len(set(map(str, fit_ids)) & set(map(str, eval_ids)))
        rec["checks"].append("event-id")
        rec["id_overlap"] = overlap
    rec["disjoint"] = not same and overlap == 0
    if not rec["disjoint"] and not allow_same_sample:
        why = "the same sample" if same else f"{overlap} shared event ids"
        raise ValueError(f"calibration fit and evaluation samples are not disjoint ({why}); give a separate "
                         "evaluation sample, or pass --allow-same-sample / allow_same_sample=True (recorded)")
    return rec


def calibration_outcome(before, after, floor):
    """improved, no-op-within-floor (both ECEs within the finite-sample floor of each other) or worse."""
    if before is None or after is None:
        return "not-evaluated"
    if after < before - (floor or 0.0):
        return "improved"
    if after <= before + (floor or 0.0):
        return "no-op-within-floor"
    return "worse"


# --------------------------------------------------------------------------- CLI

def _columns(path):
    """The columns of a CSV or JSON file, name to list of cells, and the names that occur more than once."""
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8-sig") as fh:
            d = json.load(fh)
        if isinstance(d, list):
            if not all(isinstance(r, dict) for r in d):
                raise ValueError(f"{path}: a JSON list must hold one object per event")
            missing = next((k for r in d for k in d[0] if k not in r), None)
            if missing is not None:
                raise ValueError(f"{path}: an event has no {missing!r}")
            d = {k: [r[k] for r in d] for k in d[0]} if d else {}
        if not isinstance(d, dict):
            raise ValueError(f"{path}: needs an object of lists or a list of objects")
        return d, []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next((row for row in reader if row), [])
        wanted = {name: i for i, name in enumerate(header)}        # of a repeated name the last column, as before
        cells = {name: [] for name in wanted}
        for row in reader:
            if not row:
                continue
            if len(row) < len(header):
                row = row + [None] * (len(header) - len(row))
            for name, i in wanted.items():
                cells[name].append(row[i])
    return cells, sorted({name for name in header if header.count(name) > 1})


def _numbers(values, path, name):
    if not isinstance(values, list):
        raise ValueError(f"{path}: {name!r} is not a list with one number per event")
    try:
        return np.array(list(map(float, values)), dtype=float)
    except (TypeError, ValueError, OverflowError):
        for n, v in enumerate(values, 1):
            try:
                float(v)
            except (TypeError, ValueError, OverflowError):
                raise ValueError(f"{path}: event {n}: {name} {str(v)[:40]!r} is no number") from None
        raise


def _weights_and_ids(d, path, id_col, n):
    if n == 0:
        raise ValueError(f"{path}: no events")
    w = _numbers(d["weight"], path, "weight") if "weight" in d else None
    if id_col and id_col not in d:
        raise ValueError(f"{path}: id column {id_col!r} missing")
    ids = d[id_col] if id_col else None
    if ids is not None and (not isinstance(ids, list) or len(ids) != n or any(v is None for v in ids)):
        raise ValueError(f"{path}: id column {id_col!r} does not have one id per event")
    blank = [k for k, v in enumerate(ids or [], 1) if not str(v).strip()]
    if blank:
        raise ValueError(f"{path}: id column {id_col!r} is empty for {len(blank)} event(s), first event {blank[0]}: without an id an event "
                         "cannot be looked for in the other sample")
    for name, size in (("label", len(d["label"])), ("weight", n if w is None else w.size)):
        if size != n:
            raise ValueError(f"{path}: {size} values of {name!r} for {n} events")
    return w, ids


def _event_groups(a, samples, remarks):
    """Codes of the correlated units of both samples (None: independent events), and what is taken as independent."""
    codes = []
    if a.group_col:
        names = []
        for path, d, ids in samples:
            values = d.get(a.group_col)
            if not isinstance(values, list) or len(values) != len(d["label"]) or any(v is None or str(v).strip() == "" for v in values):
                raise ValueError(f"{path}: --group-col {a.group_col!r} needs one group name per event")
            names.append([str(v) for v in values])
        shared = len(set(names[0]) & set(names[1]))
        if shared and not a.allow_same_sample:
            raise ValueError(f"{shared} groups of column {a.group_col!r} are in the fit and in the evaluation sample; split by group")
        text = f"the groups of column {a.group_col!r} are independent of each other"
    else:
        names = [None if ids is None or len(set(map(str, ids))) == len(ids) else [str(v) for v in ids] for _, _, ids in samples]
        text = "events are independent; correlated events (objects of one event, oversampled copies) need --group-col"
        for (path, *_), found in zip(samples, names):
            if found:
                remarks.append(f"{path}: {len(found) - len(set(found))} rows repeat the id of another row; rows with one id were "
                               "taken as one correlated group in the uncertainties of the log-odds. Name the unit with --group-col")
        if any(names):
            text = "rows with the same id are one group, the groups are independent of each other"
    for found in names:
        place = {} if found else None
        codes.append(np.array([place.setdefault(v, len(place)) for v in found]) if found else None)
    return codes, text


def _binary_sample(d, path, id_col=None):
    if "score" not in d or "label" not in d:
        raise ValueError(f"{path}: needs 'score' and 'label'")
    s, y = _numbers(d["score"], path, "score"), _numbers(d["label"], path, "label")
    for n in np.flatnonzero((y != 0) & (y != 1))[:1]:
        _label(d["label"][n], path)
    w, ids = _weights_and_ids(d, path, id_col, s.size)
    return s, y.astype(int), w, ids


def _label(value, path):
    """0/1 class label; a fractional label is refused, never truncated (the same rule as hep_metrics.py)."""
    x = float(value)
    if x not in (0.0, 1.0):
        raise ValueError(f"{path}: label {value!r} is not 0 or 1 (a fractional label is not truncated)")
    return int(x)


def class_columns(names, chosen=None):
    """The class names of the columns score_<class>, in column order or as chosen; None for a file of two classes."""
    if chosen is None and "score" in names:
        return None
    found = [str(n)[len("score_"):] for n in names if str(n).startswith("score_") and len(str(n)) > len("score_")]
    if chosen is None and not found:
        return None
    classes = found if chosen is None else chosen
    if len(set(classes)) != len(classes) or not set(classes) <= set(found):
        raise ValueError(f"--classes {','.join(classes)}: need different names out of the columns score_<class>: {found}")
    if len(classes) < 3:
        raise ValueError(f"score_<class> columns for the classes {classes}: for two classes give one column 'score' with "
                         "the probability of the signal, and a label 0 or 1")
    return classes


def _class_labels(values, classes, path):
    """Class indices from indices (a whole number is always one) or class names."""
    if not isinstance(values, list):
        raise ValueError(f"{path}: 'label' is not a list with one label per event")
    place = {name: i for i, name in enumerate(classes)}
    known = {}
    for v in dict.fromkeys(str(v) for v in values):
        whole = re.fullmatch(r"\s*(\d{1,9})(\.0*)?\s*", v)
        known[v] = int(whole[1]) if whole else place.get(v, -1)
        if not 0 <= known[v] < len(classes):
            raise ValueError(f"{path}: label {v[:40]!r} is neither a class index 0 to {len(classes) - 1} nor one of {classes}")
    return np.array([known[str(v)] for v in values], dtype=int)


def _class_sample(d, repeated, path, classes, kind, id_col, group_col=None):
    names = [f"score_{c}" for c in classes]
    absent = [n for n in (*names, "label") if n not in d]
    if absent:
        raise ValueError(f"{path}: the columns {absent} are missing")
    if set(repeated) & {*names, "label", "weight", id_col, group_col}:
        raise ValueError(f"{path}: repeated columns {repeated}")
    columns = [_numbers(d[n], path, n) for n in names]
    if len({c.size for c in columns}) != 1:
        raise ValueError(f"{path}: the score columns differ in length")
    s = np.column_stack(columns)
    w, ids = _weights_and_ids(d, path, id_col, s.shape[0])
    y = _class_labels(d["label"], classes, path)
    if not np.all(np.isfinite(s)) or (w is not None and not np.all(np.isfinite(w))):
        raise ValueError(f"{path}: non-finite scores or weights")
    if kind == "prob":
        off = np.abs(s.sum(axis=1) - 1)
        if s.min() < -1e-6 or s.max() > 1 + 1e-6 or off.max() > 0.01:
            raise ValueError(f"{path}: the scores of an event must be probabilities that add up to 1 (range {s.min():.4g} to "
                             f"{s.max():.4g}, sum off by up to {off.max():.4g}); use --score-kind logit for logits")
    return s, y, np.ones(y.size) if w is None else w, ids


def _sanitize(o):
    if isinstance(o, dict):
        return {k: _sanitize(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_sanitize(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        o = o.item()
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def _summary(path, s, y, w):
    ww = np.ones_like(s) if w is None else w
    return {"path": path, "n_events": int(s.size), "n_signal": int(np.sum(y == 1)), "sum_w": float(ww.sum()),
            "n_negative_weights": int(np.sum(ww < 0)),
            "sha256": _sha256(path) if os.path.isfile(path) else None}


def _outcome_basis(choice, semantics, priors):
    if choice != "auto":
        return choice, "--outcome-basis"
    if semantics == "density-ratio":
        return "log-odds", "--output-semantics density-ratio"
    lowest = min(priors)
    if lowest < RARE_PRIOR:
        return "log-odds", f"weighted class fraction {lowest:.3g} in the evaluation sample is below {RARE_PRIOR}"
    return "ece", f"weighted class fractions in the evaluation sample are at least {RARE_PRIOR}"


def _binary_run(a, fit_columns, eval_columns, model_hash):
    """The output for two classes."""
    fs, fy, fw, fid = _binary_sample(fit_columns, a.fit, a.id_col)
    es, ey, ew, eid = _binary_sample(eval_columns, a.eval, a.id_col)
    prov = _provenance(a, fid, eid)
    remarks = []
    (fg, eg), assumption = _event_groups(a, ((a.fit, fit_columns, fid), (a.eval, eval_columns, eid)), remarks)
    if a.score_kind == "prob":
        for path, s in ((a.fit, fs), (a.eval, es)):
            outside, ends = int(np.sum((s < 0) | (s > 1))), int(np.sum((s == 0) | (s == 1)))
            if outside:
                remarks.append(f"{path}: {outside} scores are outside [0, 1] and were taken as 0 or 1; logits need "
                               "--score-kind logit")
            if ends:
                remarks.append(f"{path}: {ends} scores are exactly 0 or 1 (rounded?); their log-odds are set to -27.6 or +27.6. "
                               "Logits keep the information")

    def to_logit(s):
        return s if a.score_kind == "logit" else logit(s)

    fz, ez = to_logit(fs), to_logit(es)
    prior = None
    if a.prior_ratio_change is not None:
        r = a.prior_ratio_change
        if not math.isfinite(r) or r <= 0:
            raise ValueError("--prior-ratio-change must be a finite positive odds ratio")
        fz, ez = fz + math.log(r), ez + math.log(r)     # r p/(r p + 1 - p) == sigmoid(logit p + ln r)
        prior = {"applied": "hep_metrics.undo_prior_shift", "prior_ratio_change": r,
                 "note": "applied to fit and eval scores before calibration"}
    before_p = sigmoid(ez)
    if a.method == "temperature":
        res = fit_temperature(fz, fy, fw)
        params = {"temperature": res["temperature"]}
        fz_after, ez_after = fz / res["temperature"], ez / res["temperature"]
        after_p = apply_temperature(ez, res["temperature"])
        extra = {k: res[k] for k in ("nll", "at_bound", "backend")}
    elif a.method == "platt":
        res = fit_platt(fz, fy, fw)
        params = {"a": res["a"], "b": res["b"], "input": "logit"}
        fz_after, ez_after = res["a"] * fz + res["b"], res["a"] * ez + res["b"]
        after_p = apply_platt(ez, res["a"], res["b"])
        extra = {k: res[k] for k in ("nll", "iterations")}
        if res["a"] <= 0:
            remarks.append(f"Platt slope a = {res['a']:.3g} is not positive: the calibrated score reverses the ranking")
        if res["iterations"] >= 100:
            remarks.append("the Platt fit did not converge in 100 iterations; do the scores separate the classes completely?")
    else:
        fmap, info = fit_isotonic(sigmoid(fz), fy, fw, a.isotonic_negative_weights)
        params = dict(fmap.params(), input="probability")
        after_p = fmap(sigmoid(ez))
        with np.errstate(divide="ignore"):
            fz_after, ez_after = (np.log(p) - np.log1p(-p) for p in (fmap(sigmoid(fz)), after_p))
        extra = info
    warnings = []
    if a.method == "temperature":
        if extra.get("at_bound"):
            warnings.append(f"the temperature {params['temperature']:.4g} sits at its search bound: the map is "
                            "not a minimum of the loss; check the scores or use Platt")
        if prior is None:
            warnings.append("temperature scaling rescales the logit only: it cannot correct a prior (class-ratio) "
                            "shift; give --prior-ratio-change or use Platt, which also fits an offset")
    rb = calibration_report(before_p, ey, ew, a.bins, a.binning)
    ra = calibration_report(after_p, ey, ew, a.bins, a.binning)
    uw = [np.ones(y.size) if w is None else w for y, w in ((fy, fw), (ey, ew))]
    judged = _log_odds_test((fz, ez), (fz_after, ez_after), (fy, uw[0], fg), (ey, uw[1], eg), a.bins, ALPHA)
    net = float(uw[1].sum())
    prior_fraction = float(uw[1][ey == 1].sum()) / net if net > 0 else 0.0
    basis, reason = _outcome_basis(a.outcome_basis, a.output_semantics, [prior_fraction, 1 - prior_fraction])
    fit_entries = min(effective_entries(uw[0][fy == c]) for c in (1, 0))
    if fit_entries < FEW_FIT_ENTRIES:
        remarks.append(f"the fit sample has only {fit_entries:.3g} effective entries of a class: the map is not well determined")
    validation = {"metric": "ece", "sample": a.eval, "before": rb["ece"], "after": ra["ece"],
                  "bins": a.bins, "binning": a.binning, "floor": ra["ece_floor"]}
    outcome = calibration_outcome(rb["ece"], ra["ece"], ra["ece_floor"])
    if basis == "log-odds":
        outcome = _judge_log_odds({"": judged}, validation, warnings)
    biased = _warn_of_bias({"": judged}, warnings)
    advice = _map_warnings({"": judged}, a.method, "--prior-ratio-change", None if prior is None else
                           f"hep_metrics.undo_prior_shift(p, r) with r = {a.prior_ratio_change}, or add ln r to a logit")
    (warnings if basis == "log-odds" else remarks).extend(advice)
    undecided = ["signal against background"] if judged["after"]["verdict"] == "inconclusive" else []
    return {
        "model_hash": model_hash,
        "calibration": {
            "method": a.method, "params": params, "fit_sample": a.fit, "validation": validation,
            "sample_check": prov, "outcome": outcome, "warnings": warnings,
        },
        "fit_details": extra,
        "sample_check": prov,
        "inputs": {"fit": _summary(a.fit, fs, fy, fw), "eval": _summary(a.eval, es, ey, ew)},
        "prior_shift": prior,
        "metrics": {"ece_before": rb["ece"], "ece_after": ra["ece"], "mce_before": rb["mce"],
                    "mce_after": ra["mce"], "ece_floor_after": ra["ece_floor"],
                    "nll_before": weighted_nll(before_p, ey, ew), "nll_after": weighted_nll(after_p, ey, ew)},
        "reliability": {"before": rb["table"], "after": ra["table"]},
        "outcome_basis": {"basis": basis, "reason": reason, "signal_fraction": prior_fraction},
        **_verdict(a, outcome, undecided),
        "log_odds": {"assumption": assumption, **{k: judged[k] for k in ("before", "after", "change")},
                     "comment": log_odds_comment(judged["after"])},
        "fit_sample_terms": {"signal against background": judged["fit_terms"]},
        "map_warnings": advice,
        "bias_warnings": biased,
        "warnings": [*warnings, *remarks],
    }


def _log_odds_test(before, after, fit, evaluation, bins, alpha):
    """Tables before and after the map and the paired test of the change, for one class or pair.

    before, after: log-odds of the (fit, evaluation) sample; fit, evaluation: (signal or not, weights, groups).
    """
    y, w, groups = evaluation
    entries = [effective_entries(_group_sums(w[c], None if groups is None else groups[c])) for c in (y == 1, y != 1)]
    tables = [log_odds_table(z, y, w, log_odds_edges(z_fit, fit[0], fit[1], entries, bins, fit[2]), alpha, groups)
              for z_fit, z in (before, after)]
    change, losses = log_odds_change(before[1], after[1], y, w, alpha, groups)
    return {"before": tables[0], "after": tables[1], "change": change, "losses": losses, "net": float(w.sum()), "groups": groups,
            "fit_terms": fit_sample_terms((before[0], after[0]), *fit)}


def fit_sample_terms(log_odds, labels, weights=None, groups=None):
    """Entries (term_entries) of the terms that determine an offset and a slope of the log-odds in the fit sample.

    offset: w (y - q) and w q (1 - q). slope: the first times z, the second times z^2, as in the equation of a temperature.
    log_odds: before and after the map; the smaller count holds, because a bad map misjudges how many events are missing.
    """
    counts = {"offset": [], "slope": []}
    for values in log_odds:
        z, y, w = _log_odds_arrays(values, labels, weights)
        found, q, rest = _offset(z, y, w, groups), sigmoid(z), sigmoid(-z)
        counts["offset"].append(0.0 if found is None else found["entries"])
        counts["slope"].append(min(term_entries(z, y, w, size, groups) for size in ((z * rest, z * q), (z * z * q * rest,) * 2)))
    return {name: min(values) for name, values in counts.items()}


def _map_warnings(tests, method, option, how=None):
    """When to keep the scores before the map: the fit sample does not determine the map, or the map brings a bias in.

    tests: name to _log_odds_test. All classes share one temperature, so that the class with the most terms decides there.
    option: the one that takes a known prior change; how: the way to apply it by hand, None if no change was given. The
    scores before the map have it applied, those in the file do not.
    """
    scores = "the uncorrected scores" if how is None else "the scores with the known prior change applied"
    keep = f"keep {scores}" + ("" if how is None else f", without the fitted map ({how})")

    def advice(verdicts):
        if "biased" in verdicts:
            return (f"{scores} are biased as well: enrich the background in the signal-like range, or "
                    + (f"give known class fractions with {option} and --method temperature" if how is None else "check that prior change"))
        return keep + ("; the evaluation sample does not decide whether these scores are calibrated either" if "inconclusive" in verdicts else "")

    texts = []
    most = max(t["fit_terms"]["slope"] for t in tests.values())
    if method == "temperature" and most < MIN_ENTRIES:
        texts.append(f"the fit sample may not determine the temperature: {most:.3g} effective terms carry it, {MIN_ENTRIES} are needed "
                     f"to be sure; {advice({t['before']['verdict'] for t in tests.values()})}")
    for name, t in tests.items():
        where, before = f"{name}: " if name else "", t["before"]["verdict"]
        terms = t["fit_terms"]["offset"] if method == "isotonic" else min(t["fit_terms"].values())
        if method != "temperature" and terms < MIN_ENTRIES:
            texts.append(f"{where}the fit sample does not determine the map: {terms:.3g} effective terms carry it, {MIN_ENTRIES} "
                         f"are needed (a few events with large weight times probability decide it); {advice({before})}")
        if t["after"]["verdict"] == "biased" and before != "biased" and t["change"]["verdict"] != "better":
            texts.append(f"{where}the log-odds are biased after the map and were not found to be before it: {advice({before})}")
    return texts


def _judge_log_odds(tests, validation, warnings):
    """Outcome on the log-odds; enters the loss in the validation record and the reasons in the warnings.

    tests: name to _log_odds_test. The loss is the mean over the tests; floor is the change that would be significant for one test.
    """
    outcome = log_odds_outcome(*([t[when] for t in tests.values()] for when in ("change", "before", "after")))
    if all(t["net"] > 0 for t in tests.values()):
        size = max(t["losses"][0].size for t in tests.values())
        before, after = (sum(t["losses"][k] / t["net"] for t in tests.values()) / len(tests) for k in (0, 1))
        groups = next(iter(tests.values()))["groups"]
        spread = math.sqrt(float(np.sum(_group_sums(before - after, groups) ** 2))) if size else 0.0
        limit = next(iter(tests.values()))["change"]["pull_limit"]
        validation.update(metric="log-loss", before=float(before.sum()), after=float(after.sum()), floor=limit * spread)
        for name in ("bins", "binning"):
            validation.pop(name)                       # they belong to the ECE
    warnings.extend(log_odds_comment(t["after"], name) for name, t in tests.items() if t["after"]["verdict"] != "compatible")
    return outcome


def _warn_of_bias(tests, warnings):
    """The size of every bias that is left after the map, for the warnings of the calibration block, whatever the outcome rests on."""
    found = [log_odds_comment(t["after"], name) for name, t in tests.items() if t["after"]["verdict"] == "biased"]
    warnings.extend(text for text in found if text not in warnings)
    return found


def _verdict(a, outcome, undecided):
    """The deciding field: inconclusive when the outcome is or, in a call of a new kind, when any test after the map is."""
    asked = a.new_mode and undecided or outcome == "inconclusive"
    return {"verdict": "inconclusive" if asked else outcome, "inconclusive_tests": undecided}


def _provenance(a, fit_ids, eval_ids):
    prov = sample_provenance(a.fit, a.eval, fit_ids, eval_ids, a.allow_same_sample)
    prov["id_check"] = f"column {a.id_col}" if a.id_col else "skipped (--no-id-check)"
    return prov


def _named_number(text, option, form):
    name, found, number = text.rpartition("=")
    try:
        value = float(number)
    except ValueError:
        found = ""
    if not found or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{option} {text!r}: need {form}, with a positive number")
    return name, value


def _declared_ratio(text, classes):
    """CLASS_I/CLASS_J=EFFICIENCY; class names may hold a slash as long as only one reading fits."""
    ratio, target = _named_number(text, "--working-point", "CLASS_I/CLASS_J=EFFICIENCY")
    cuts = [n for n, letter in enumerate(ratio) if letter == "/"]
    pairs = [(ratio[:n], ratio[n + 1:]) for n in cuts if {ratio[:n], ratio[n + 1:]} <= set(classes)]
    if len(pairs) != 1 or pairs[0][0] == pairs[0][1]:
        raise ValueError(f"--working-point {text!r}: need two different classes out of {classes}, as CLASS_I/CLASS_J=EFFICIENCY")
    return *pairs[0], target


def _pair_test(scores, i, j, fit, evaluation, bins, alpha):
    """ln(p_i / p_j) against the labels, on the events of these two classes."""
    chosen = [(s[0] == i) | (s[0] == j) for s in (fit, evaluation)]
    odds = [[p[c, i] - p[c, j] for p, c in zip(side, chosen)] for side in scores]
    parts = [(s[0][c] == i, s[1][c], None if s[2] is None else s[2][c]) for s, c in zip((fit, evaluation), chosen)]
    judged = _log_odds_test(*odds, *parts, bins, alpha)
    losses = [np.zeros(chosen[1].size) for _ in range(2)]
    for full, part in zip(losses, judged["losses"]):
        full[chosen[1]] = part
    return {**judged, "losses": losses, "groups": evaluation[2]}


def _by_time(tests):
    return {when: {name: t[when] for name, t in tests.items()} for when in ("before", "after", "change")}


def _class_run(a, fit_columns, eval_columns, classes, model_hash):
    """The output for more than two classes (calibration block: interface for inference.py), or None without a map."""
    (fs, fy, fw, fid), (es, ey, ew, eid) = (_class_sample(*columns, path, classes, a.score_kind, a.id_col, a.group_col)
                                            for columns, path in ((fit_columns, a.fit), (eval_columns, a.eval)))
    prov = _provenance(a, fid, eid)
    remarks = []
    (fg, eg), assumption = _event_groups(a, ((a.fit, fit_columns[0], fid), (a.eval, eval_columns[0], eid)), remarks)
    count = len(classes)
    ratios = [_declared_ratio(text, classes) for text in a.working_point]
    change = dict(_named_number(text, "--class-prior-change", "CLASS=RATIO") for text in a.class_prior_change)
    if len(change) != len(a.class_prior_change) or not set(change) <= set(classes):
        raise ValueError(f"--class-prior-change {a.class_prior_change}: need each class once, out of {classes}")
    shift = np.log([change.get(name, 1.0) for name in classes])
    fz, ez = class_log_probability(fs, a.score_kind), class_log_probability(es, a.score_kind)
    remarks += [f"{path}: {n} probabilities at or below 1e-12 were set to 1e-12"
                for path, z in ((a.fit, fz), (a.eval, ez)) if (n := int(np.sum(z <= math.log(_EPS))))]
    numbered = [n for i, n in enumerate(classes) if re.fullmatch(r"\d+", n) and int(n) != i]
    if numbered:
        remarks.append(f"class names {numbered} are numbers; a whole-number label was read as the class index, not as the name")
    in_columns = [str(n)[len("score_"):] for n in fit_columns[0] if str(n)[len("score_"):] in classes and str(n).startswith("score_")]
    if in_columns != classes and any(re.fullmatch(r"\s*\d+(\.0*)?\s*", str(v)) for v in fit_columns[0]["label"]):
        remarks.append(f"--classes changes the order of the columns: whole-number labels were read in the order {classes}, "
                       f"not in the order of the columns, {in_columns}")
    warnings = []
    if a.method == "temperature":
        res = fit_class_temperature(fz + shift, fy, fw)
        extra = {k: res[k] for k in ("nll", "at_bound", "backend")}
        params = {"temperature": res["temperature"]}
        if res["at_bound"]:
            warnings.append(f"the temperature {res['temperature']:.4g} sits at its search bound: the map is not a minimum of "
                            "the loss; check the scores or use --method vector")
        if change:
            extra["fitted_temperature"] = res["temperature"]
            params = {"scale": [1 / res["temperature"]] * count, "offset": list((shift - shift[0]) / res["temperature"])}
        else:
            warnings.append("temperature scaling has no offsets: it cannot correct class fractions that differ from those in "
                            "training; give --class-prior-change or use --method vector")
    else:
        res = fit_vector_scaling(fz + shift, fy, fw)
        if not res["converged"]:
            return None
        extra = {k: res[k] for k in ("nll", "iterations", "converged", "flat")}
        offset = np.array(res["offset"]) + np.array(res["scale"]) * shift
        params = {"scale": res["scale"], "offset": list(offset - offset[0])}
        if res["flat"]:
            warnings.append("the fit sample does not determine every scale and offset (a flat direction of the loss)")
        turned = [n for n, v in zip(classes, res["scale"]) if v <= 0]
        if turned:
            warnings.append(f"scales of {turned} are not positive: a higher score lowers the calibrated probability")
    small = {n: round(e, 1) for c, n in enumerate(classes) if (e := effective_entries(fw[fy == c])) < FEW_FIT_ENTRIES}
    if small:
        warnings.append(f"the fit sample has few effective entries in {small}: their part of the map is not well determined")
    log_before, log_after = log_softmax(ez + shift), class_map_log_probability(ez, params)
    rb, ra = (class_calibration_report(p, ey, ew, a.bins, a.binning) for p in (log_before, log_after))
    scores = ((log_softmax(fz + shift), log_before), (class_map_log_probability(fz, params), log_after))
    tests = {name: _log_odds_test(*[[one_vs_rest_log_odds(p, c) for p in side] for side in scores], (fy == c, fw, fg), (ey == c, ew, eg),
                                  a.bins, ALPHA / count) for c, name in enumerate(classes)}
    pairs = {}
    if a.output_semantics == "density-ratio":
        for i, j in itertools.combinations(range(count), 2):
            pairs[f"{classes[i]}/{classes[j]}"] = _pair_test(scores, i, j, (fy, fw, fg), (ey, ew, eg), a.bins,
                                                             ALPHA / (count * (count - 1) / 2))
    net = np.bincount(ey, ew, count)
    fractions = [float(v) for v in net / net.sum()]
    absent = [n for n, v in zip(classes, net) if v <= 0]
    if absent:
        warnings.append(f"classes {absent} have no positive net weight in the evaluation sample: nothing is said about them")
    basis, reason = _outcome_basis(a.outcome_basis, a.output_semantics, fractions)
    validation = {"metric": "ece", "sample": a.eval, "before": rb["ece"], "after": ra["ece"], "bins": a.bins,
                  "binning": a.binning, "floor": ra["ece_floor"]}
    outcome = calibration_outcome(rb["ece"], ra["ece"], ra["ece_floor"])
    named = {**{f"class {n}": t for n, t in tests.items()}, **{f"pair {n}": t for n, t in pairs.items()}}
    deciding = {n: t for n, t in named.items() if n.startswith("pair ") or not pairs}
    if basis == "log-odds":
        outcome = _judge_log_odds(deciding, validation, warnings)
    worse = [n for n, t in deciding.items() if t["change"]["verdict"] == "worse"]
    if worse:
        outcome = "worse"                              # also when the mean of the ECE improves
        warnings.append(f"the map makes the log-odds of {', '.join(worse)} worse")
    biased = _warn_of_bias(named, warnings)
    advice = _map_warnings(named, a.method, "--class-prior-change", None if not change else
                           "multiply every score_<class> by the ratio given for its class, 1 if none, and divide by the sum over the classes, "
                           "or add the logarithm of the ratio to a logit")
    warnings.extend(advice)
    points = [{"numerator": i, "denominator": j,
               **ratio_working_point((class_map_log_probability(fz, params), fy, fw), (log_after, ey, ew),
                                     classes.index(i), classes.index(j), target, eg)} for i, j, target in ratios]
    for point in points:
        if min(point["numerator_effective_entries_passing"], point["denominator_effective_entries_passing"]) < MIN_ENTRIES:
            remarks.append(f"working point {point['numerator']}/{point['denominator']} = {point['target_efficiency']}: fewer than "
                           f"{MIN_ENTRIES} effective entries of a class pass; its efficiency and uncertainty are not reliable")
    per_class = [{"class": name, "fraction": fractions[c], "ece_before": rb["per_class"][c]["ece"],
                  "ece_after": ra["per_class"][c]["ece"], "ece_floor_after": ra["per_class"][c]["ece_floor"],
                  "verdict_before": tests[name]["before"]["verdict"], "verdict_after": tests[name]["after"]["verdict"],
                  "change": tests[name]["change"]["verdict"], "comment": log_odds_comment(tests[name]["after"])} for c, name in enumerate(classes)]
    sizes = {side: {"path": path, "n_events": int(y.size), "n_per_class": np.bincount(y, minlength=count).tolist(),
                    "sum_w": float(w.sum()), "n_negative_weights": int(np.sum(w < 0)), "sha256": _sha256(path)}
             for side, path, y, w in (("fit", a.fit, fy, fw), ("eval", a.eval, ey, ew))}
    return {
        "model_hash": model_hash,
        "calibration": {
            "method": "temperature" if "temperature" in params else "vector", "classes": classes,
            "params": {**params, "input": "log-probability"}, "fit_sample": a.fit, "validation": validation,
            "sample_check": prov, "outcome": outcome, "scope": "classwise", "warnings": warnings,
        },
        **({"ratio_working_points": points} if points else {}),
        "fit_details": {"fitted_method": a.method, **extra},
        "sample_check": prov,
        "inputs": sizes,
        "class_prior_change": {"ratios": change, "note": "contained in calibration.params; do not apply it again"} if change else None,
        "metrics": {"ece_before": rb["ece"], "ece_after": ra["ece"], "mce_before": rb["mce"], "mce_after": ra["mce"],
                    "ece_floor_after": ra["ece_floor"], "nll_before": _class_nll(log_before, ey, ew),
                    "nll_after": _class_nll(log_after, ey, ew)},
        "per_class": per_class,
        "reliability": {when: {name: r["per_class"][c]["table"] for c, name in enumerate(classes)}
                        for when, r in (("before", rb), ("after", ra))},
        "outcome_basis": {"basis": basis, "reason": reason},
        **_verdict(a, outcome, [n for n, t in named.items() if t["after"]["verdict"] == "inconclusive"]),
        "worse_in": worse,
        "log_odds": {"assumption": assumption, **_by_time(tests), **({"pairs": _by_time(pairs)} if pairs else {})},
        "fit_sample_terms": {n: t["fit_terms"] for n, t in named.items()},
        "map_warnings": advice,
        "bias_warnings": biased,
        "warnings": [*warnings, *remarks],
    }


def _run(a):
    if a.bins < 1:
        raise ValueError("--bins must be >= 1")
    if not a.id_col and not a.no_id_check:
        raise ValueError("--id-col is required to check that fit and eval share no event (pass --no-id-check "
                         "when the samples have no ids; it is recorded)")
    fit_columns, eval_columns = _columns(a.fit), _columns(a.eval)
    chosen = a.classes.split(",") if a.classes is not None else None
    classes = class_columns(fit_columns[0], chosen)
    model_hash, a.run_labels = a.model_hash, None
    if a.run_summary:
        with open(a.run_summary, encoding="utf-8") as handle:
            summary = json.load(handle)
        model_hash = summary.get("model_hash") if isinstance(summary, dict) else None
        if not isinstance(model_hash, str):
            raise ValueError(f"{a.run_summary} has no model_hash")
        a.run_labels = summary.get("status")
        if classes and summary.get("labels") is not None and summary["labels"] != classes:
            raise ValueError(f"the classes {classes} are not the labels of {a.run_summary}, {summary['labels']}")
    if classes is None:
        if a.method == "vector" or a.working_point or a.class_prior_change:
            raise ValueError("--method vector, --working-point and --class-prior-change need columns score_<class> of three "
                             "or more classes; for two classes use --method platt and --prior-ratio-change")
        return _binary_run(a, fit_columns[0], eval_columns[0], model_hash)
    if a.method not in ("temperature", "vector") or a.prior_ratio_change is not None:
        raise ValueError(f"{len(classes)} classes: use --method temperature or vector, and --class-prior-change in place of "
                         "--prior-ratio-change")
    other = class_columns(eval_columns[0], chosen)
    if other != classes:
        raise ValueError(f"the evaluation sample has the classes {other}, the fit sample {classes}")
    a.new_mode = True
    return _class_run(a, fit_columns, eval_columns, classes, model_hash)


def main(argv=None):
    sys.dont_write_bytecode = True  # the import below leaves no __pycache__ (F-10)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from core.status import add_status_argument, exit_code
    from hand_over import label_list, label_warnings, parse_with_label
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 epilog="Fit and evaluation samples must be disjoint. "
                                 "Exit 3 (status incomplete, verdict inconclusive) still delivers the map on stdout, written, not shown to be right: the "
                                 "evaluation sample does not decide whether it is calibrated. It occurs with more than two classes and with the options "
                                 "from --classes on; other two-class calls give 0 and a warning on stderr. The uncertainties of the log-odds "
                                 "are too large, by up to a factor of 2 to 3, for samples normalized to fixed class totals. The offset that is "
                                 "said to be detectable contains an empirical margin, set on toys and not derived. With a rare signal "
                                 "and classes 2 or more standard deviations apart, worse above 4, a fitted offset (platt, isotonic, vector) is "
                                 "often really wrong, because few heavy background events determine it. map_warnings, also on stderr, tells "
                                 "when the fit sample does not determine the map: keep the uncorrected scores or, with a prior change given, keep the "
                                 "scores with the known prior change applied, without the fitted map (two classes: "
                                 "hep_metrics.undo_prior_shift; more: multiply every score_<class> by the ratio of its class and "
                                 "divide by the sum over the classes). No warning does not mean that the map is right far from the overlap of "
                                 "the classes, also with balanced classes (separation 5: odds wrong by 1.4 to 1.6 in the median, "
                                 "a tenth of the maps warned about). If the scores before the map are biased, add "
                                 "background events in the signal-like range, or give known class fractions with --prior-ratio-change (two "
                                 "classes) or --class-prior-change (more) and --method temperature. Details: the module docstring.")
    add_status_argument(ap)
    ap.add_argument("--fit", required=True, help="sample to fit the calibration map on (CSV or JSON)")
    ap.add_argument("--eval", required=True, help="separate sample to evaluate it on (CSV or JSON)")
    ap.add_argument("--method", choices=("temperature", "isotonic", "platt", "vector"), default="temperature",
                    help="two classes: temperature, isotonic or platt; more classes: temperature or vector")
    ap.add_argument("--score-kind", choices=("prob", "logit"), default="prob",
                    help="whether 'score' is a probability in [0, 1] or a logit")
    ap.add_argument("--bins", type=int, default=15)
    ap.add_argument("--binning", choices=("equal-width", "equal-mass"), default="equal-width")
    ap.add_argument("--id-col", help="event-id column to check that fit and eval do not overlap (required unless "
                    "--no-id-check: a file hash alone misses a copy with one byte changed)")
    ap.add_argument("--no-id-check", action="store_true",
                    help="samples have no event ids; disjointness rests on names and hashes only (recorded)")
    ap.add_argument("--allow-same-sample", action="store_true",
                    help="allow fit == eval (optimistic ECE); recorded in the output")
    ap.add_argument("--isotonic-negative-weights", choices=("refuse", "merge"), default="refuse")
    model = ap.add_mutually_exclusive_group()
    model.add_argument("--model-hash", help="model_hash of the model whose scores are calibrated (train_classifier.py "
                       "run_summary.json); inference.py refuses the calibration for any other model")
    model.add_argument("--run-summary", help="train_classifier.py run_summary.json: its model_hash is recorded")
    ap.add_argument("--prior-ratio-change", type=float,
                    help="apply hep_metrics.undo_prior_shift with this r to the scores before calibration")
    # the names below share no prefix with the options above, so that shortened calls keep their meaning
    ap.add_argument("--classes", help="more than two classes: names A,B,C of the score_<class> columns, in the order of the "
                    "model's labels (default: the order of the columns)")
    ap.add_argument("--class-prior-change", action="append", default=[], metavar="CLASS=RATIO",
                    help="multiply the odds of a class before the fit (repeatable); becomes part of the map")
    ap.add_argument("--working-point", action="append", default=[], metavar="I/J=EFF",
                    help="cut on p_i / (p_i + p_j) for this efficiency of class I (repeatable)")
    ap.add_argument("--output-semantics", choices=("probability", "density-ratio"),
                    help="how the output will be used (default probability); density-ratio bases the outcome on the log-odds, with "
                    "more than two classes on those of every pair")
    ap.add_argument("--outcome-basis", choices=("auto", "ece", "log-odds"),
                    help="auto (default): log-odds for a density ratio or a class fraction below 1 %%, otherwise ece")
    ap.add_argument("--group-col", help="column that names the unit of correlated events (event of an object, original of a copy); "
                    "without it events are taken as independent")
    a = parse_with_label(ap, argv)
    a.new_mode = bool(a.classes is not None or a.class_prior_change or a.working_point or a.output_semantics or a.outcome_basis
                      or a.group_col)
    a.output_semantics, a.outcome_basis = a.output_semantics or "probability", a.outcome_basis or "auto"
    try:
        with np.errstate(over="ignore"):
            out = _run(a)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError, RecursionError, MemoryError,
            csv.Error) as exc:
        print(json.dumps({"status": "rejected", "status_label": a.status, "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    if out is None:
        print(json.dumps({"status": "not-converged", "status_label": a.status, "error": "the vector-scaling fit did not "
                          "converge, so no map is given: the scores may separate the classes completely, or negative weights "
                          "leave the loss without a minimum; use --method temperature or a larger fit sample"}))
        return exit_code("not-converged")
    out["note"] = "software check on the samples given; re-check calibration per slice and under the deployment shift"
    if a.run_summary:
        out["input_status_labels"] = label_list(a.run_labels)
        found = label_warnings(a.named_status, out["input_status_labels"], "the training run")
        out["warnings"] = [*out["warnings"], *found]
        for text in found:
            print(f"warning: {text}", file=sys.stderr)
    status = "incomplete" if a.new_mode and out["verdict"] == "inconclusive" else "ok"
    print(json.dumps(_sanitize({"status": status, "status_label": a.status, **out}), indent=2, allow_nan=False))
    for text in [*out["bias_warnings"], *out["map_warnings"]]:
        print(f"warning: {text}", file=sys.stderr)
    if out["verdict"] == "inconclusive":
        print("warning: the map is written, but the evaluation sample does not decide whether it is calibrated (verdict inconclusive: "
              f"{', '.join(out['inconclusive_tests']) or 'no test'}); see \"warnings\"", file=sys.stderr)
    return exit_code(status)


if __name__ == "__main__":
    sys.exit(main())
