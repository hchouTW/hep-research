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
plus the reliability tables before and after, "status" (ok or rejected; core/status.py), "status_label" (--status) and
"model_hash": the model the scores came from (--model-hash, or --run-summary of train_classifier.py; null when not
given). inference.py --calibration refuses a calibration whose model_hash names another model (F-08).
A successful run is a software check: it says the map was fit and evaluated on the samples given, not that the
calibration holds on data or under a domain shift. Exit codes: 0 written, whatever "outcome" says (also worse,
biased or inconclusive: read it); 1 the vector fit did not converge, no map is given; 2 bad input.

Rare signals and density ratios. ECE is an absolute difference of probabilities and vanishes with the prior: odds wrong
by a factor of 3 give 0.16 at prior 0.5 and 2e-5 at prior 1e-5. The block "log_odds" therefore gives, before and after:
  * per bin the bias ln(sum w p / sum w (1 - p)) - ln(sum_signal w / sum_background w), positive when the odds are too
    high, with its uncertainty. The bins start with equal shares of the two classes taken together (each normalized to
    one); their edges come from the fit sample, and neighbours are merged until 25 effective entries per class are expected;
  * "offset", one shift of all log-odds fitted to the evaluation sample, with its uncertainty, and "detectable_offset",
    the shift that a sample of this kind finds with about 90 % probability;
  * "verdict": biased (offset or bins deviate, p < 0.01), compatible (no deviation, and a shift by a factor of 1.25 in the
    odds would have been found), or inconclusive (too few events for either, or in some of the bins).
The uncertainties take events as independent; they are too small for events correlated in groups. "outcome" is based
on the mean |bias| of the log-odds (bins weighted with the mean of their signal and background shares) instead of ECE
when the weighted fraction of a class in the evaluation sample is below 1 % or with --output-semantics density-ratio
(--outcome-basis chooses); validation.metric names the quantity. Its further values: biased (the calibrated log-odds
are biased, without a clear change by the map) and inconclusive. The limits 0.01, 1.25, 1 %, 25 and 10 effective
entries are proposals, not a published standard.

More than two classes. The files have one column score_<class> per class (as train_classifier.py writes them) and no
column "score"; "label" is the class index in column order (in the order of --classes if given), or the class name.
Methods: temperature and vector. The validation "ece" is the mean over the classes of the ECE of each class against
the rest; "per_class" has the single ones. A cut of --working-point is chosen on the fit sample, its efficiencies are
measured on the evaluation sample. --class-prior-change CLASS=R multiplies the odds of a class before the fit. The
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
TOLERATED_ODDS = 1.25        # "compatible" needs a sample that would have found this factor [Proposal]
PLANNED_ENTRIES = 25         # effective entries per class and bin, planned from the fit sample [Proposal]
FLAT = 1e-13                 # curvature of the loss, relative to the largest one, that rounding cannot tell from zero
MIN_ENTRIES = 10             # effective entries per class below which a bin is not judged [Proposal]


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


def log_odds_edges(z, labels, weights, eval_entries, n_bins=15):
    """Upper edges (all but the last) of bins in the log-odds z, from the fit sample.

    Bins start with equal shares of |w|, each class normalized to one, and neighbours are merged until
    PLANNED_ENTRIES effective entries per class are expected in the evaluation sample. eval_entries = (signal,
    background) effective entries there: only its size enters, so that the edges do not follow the labels that are judged.
    """
    z, y, w = np.asarray(z, dtype=float), np.asarray(labels) == 1, np.asarray(weights, dtype=float)
    balanced = np.zeros_like(w)
    for chosen in (y, ~y):
        balanced[chosen] = np.abs(w[chosen]) / max(np.abs(w[chosen]).sum(), 1e-300)
    inner = _weighted_quantile_edges(z, balanced, n_bins) if n_bins > 1 else np.empty(0)
    idx = np.searchsorted(inner, z, side="left")
    size = inner.size + 1
    sums = [(np.bincount(idx[c], w[c], size), np.bincount(idx[c], w[c] ** 2, size)) for c in (y, ~y)]
    ratio = [n / max(effective_entries(w[c]), 1e-300) for n, c in zip(eval_entries, (y, ~y))]
    edges, start = [], 0
    for b in range(size):
        planned = []
        for (net, squares), r in zip(sums, ratio):
            total, square = net[start:b + 1].sum(), squares[start:b + 1].sum()
            planned.append(r * total ** 2 / square if total > 0 and square > 0 else 0.0)
        if min(planned) >= PLANNED_ENTRIES and b < size - 1:
            edges.append(inner[b])
            start = b + 1
    # the last bin must hold enough as well: otherwise it joins its neighbour
    while edges:
        last = np.searchsorted(inner, edges[-1], side="left") + 1
        planned = [r * net[last:].sum() ** 2 / max(squares[last:].sum(), 1e-300) if net[last:].sum() > 0 else 0.0
                   for (net, squares), r in zip(sums, ratio)]
        if min(planned) >= PLANNED_ENTRIES:
            break
        edges.pop()
    return np.array(edges)


def log_odds_offset(z, labels, weights=None):
    """The shift d of all log-odds with sum w (y - sigmoid(z - d)) = 0, and its uncertainty; None without a solution.

    d > 0: the odds are too high by the factor exp(d). The uncertainty is that of an M-estimator for independent
    events, sqrt(sum w^2 (y - q)^2) / sum w q (1 - q), also valid when the weights set the prior.
    """
    z, y = np.asarray(z, dtype=float), (np.asarray(labels) == 1).astype(float)
    w = np.ones_like(z) if weights is None else np.asarray(weights, dtype=float)
    target = float(np.sum(w * y))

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
    q = sigmoid(z - d)
    slope = float(np.sum(w * q * (1 - q)))
    if not slope > 0:
        return None
    return float(d), float(math.sqrt(np.sum((w * (y - q)) ** 2)) / slope)


def log_odds_table(z, labels, weights=None, edges=(), alpha=ALPHA):
    """Bias of the log-odds z = ln(p / (1 - p)) against the labels, per bin and over all events, with a verdict.

    Per bin: bias = ln(P1 / P0) - ln(W1 / W0) with P1 = sum w p, P0 = sum w (1 - p), and W1, W0 the net weights of signal
    and background; its expectation is zero for calibrated p, however wide the bin. Variance: the sum over the events of
    w^2 [p / P1 - (1 - p) / P0 - y / W1 + (1 - y) / W0]^2 (first order, independent events). A bin with fewer than
    MIN_ENTRIES effective entries of either class has null values and enters no summary. edges: log_odds_edges of
    another sample. The verdict is explained in the module docstring; alpha is its p-value limit.
    """
    z, y = np.asarray(z, dtype=float).ravel(), np.asarray(labels).ravel() == 1
    w = np.ones_like(z) if weights is None else np.asarray(weights, dtype=float).ravel()
    edges = np.asarray(edges, dtype=float)
    p, q = sigmoid(z), sigmoid(-z)
    idx = np.searchsorted(edges, z, side="left")
    limits = [None, *(float(e) for e in edges), None]
    rows = []
    for b in range(edges.size + 1):
        sel = idx == b
        wb, yb = w[sel], y[sel]
        w1, w0 = float(wb[yb].sum()), float(wb[~yb].sum())
        p1, p0 = float(np.sum(wb * p[sel])), float(np.sum(wb * q[sel]))
        row = {"bin": b, "lo": limits[b], "hi": limits[b + 1], "n_signal": int(yb.sum()), "n_background": int((~yb).sum()),
               "effective_signal": effective_entries(wb[yb]), "effective_background": effective_entries(wb[~yb]),
               "sum_w_signal": w1, "sum_w_background": w0, "predicted_log_odds": None, "observed_log_odds": None,
               "bias": None, "uncertainty": None}
        if min(row["effective_signal"], row["effective_background"]) >= MIN_ENTRIES and p1 > 0 and p0 > 0:
            influence = wb * (p[sel] / p1 - q[sel] / p0 - np.where(yb, 1 / w1, -1 / w0))
            predicted, observed = math.log(p1) - math.log(p0), math.log(w1) - math.log(w0)
            row.update(predicted_log_odds=predicted, observed_log_odds=observed, bias=predicted - observed,
                       uncertainty=float(math.sqrt(np.sum(influence ** 2))))
        rows.append(row)
    used = [r for r in rows if r["bias"] is not None and r["uncertainty"] > 0]
    entries = {"effective_signal": effective_entries(w[y]), "effective_background": effective_entries(w[~y])}
    out = {"verdict": "inconclusive", "offset": None, "offset_uncertainty": None, "detectable_offset": None,
           "mean_abs_bias": None, "mean_abs_bias_floor": None, "chi_square": None, "n_bins_used": len(used),
           "n_bins_not_judged": len(rows) - len(used),
           "p_value": None, "p_value_limit": alpha, **entries, "bins": rows}
    offset = log_odds_offset(z, y, w) if used and min(entries.values()) >= MIN_ENTRIES else None
    if offset is None or not offset[1] > 0:
        return out
    share = np.array([r["sum_w_signal"] for r in used]) / sum(r["sum_w_signal"] for r in used) / 2 + \
        np.array([r["sum_w_background"] for r in used]) / sum(r["sum_w_background"] for r in used) / 2
    bias, unc = np.array([r["bias"] for r in used]), np.array([r["uncertainty"] for r in used])
    chi_square = float(np.sum((bias / unc) ** 2))
    p_offset = math.erfc(abs(offset[0] / offset[1]) / math.sqrt(2))
    p_value = min(1.0, 2 * min(p_offset, chi_square_tail(chi_square, len(used))))      # two looks at one sample
    detectable = (NormalDist().inv_cdf(1 - alpha / 4) + NormalDist().inv_cdf(0.9)) * offset[1]
    out.update(offset=offset[0], offset_uncertainty=offset[1], detectable_offset=detectable,
               mean_abs_bias=float(np.sum(share * np.abs(bias))),
               mean_abs_bias_floor=float(np.sum(share * unc) * math.sqrt(2 / math.pi)), chi_square=chi_square,
               p_value=p_value)
    if p_value < alpha:
        out["verdict"] = "biased"
    elif detectable <= math.log(TOLERATED_ODDS) and len(used) == len(rows):
        out["verdict"] = "compatible"
    return out


def log_odds_outcome(before, after):
    """improved, worse, no-op-within-floor, biased or inconclusive, from the log_odds_table of both (two lists of tables,
    one per class).

    The rule of calibration_outcome on the mean over the classes of the mean |bias|, but improved needs a significant
    bias before, worse one after, and both a difference of two floors: the fit sample's own noise shifts a map, and a
    small sample would otherwise often be called worse. biased: neither of the two, and the calibrated log-odds are biased.
    """
    errors = [[t["mean_abs_bias"] for t in side] for side in (before, after)]
    if any(e is None for side in errors for e in side):
        return "inconclusive"
    floor = float(np.mean([t["mean_abs_bias_floor"] for t in after]))
    outcome = calibration_outcome(float(np.mean(errors[0])), float(np.mean(errors[1])), 2 * floor)
    verdicts = [{t["verdict"] for t in side} for side in (before, after)]
    if outcome == "improved" and "biased" in verdicts[0] or outcome == "worse" and "biased" in verdicts[1]:
        return outcome
    if "biased" in verdicts[1]:
        return "biased"
    return "no-op-within-floor" if verdicts[1] == {"compatible"} else "inconclusive"


def log_odds_comment(table, name=""):
    """What the verdict means, in one sentence; None when it is compatible."""
    where = f"class {name}: " if name else ""
    if table["verdict"] == "biased":
        worst = max((r for r in table["bins"] if r["bias"] is not None), key=lambda r: abs(r["bias"]))
        return (f"{where}the calibrated log-odds are biased (p = {table['p_value']:.2g}): offset {table['offset']:+.3g} +- "
                f"{table['offset_uncertainty']:.2g}, largest bin bias {worst['bias']:+.3g} +- {worst['uncertainty']:.2g}")
    if table["verdict"] == "compatible":
        return None
    seen = f"{table['effective_signal']:.3g} effective signal and {table['effective_background']:.3g} background entries"
    if table["detectable_offset"] is None:
        return f"{where}the evaluation sample is too small to judge the log-odds ({seen}; {MIN_ENTRIES} of each are needed)"
    if table["n_bins_not_judged"]:
        return (f"{where}{table['n_bins_not_judged']} of {len(table['bins'])} bins have fewer than {MIN_ENTRIES} effective entries of a class "
                "in the evaluation sample, so the log-odds there are not judged; do both samples have the same composition?")
    return (f"{where}the evaluation sample is too small to call the log-odds calibrated ({seen}): only a common error of the "
            f"odds above a factor of {math.exp(table['detectable_offset']):.3g} would have been found with about 90 % probability")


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


def _pass_efficiency(passed, w):
    """Weighted efficiency and its uncertainty (the formula of hep_metrics.efficiency_with_uncertainty)."""
    total = float(w.sum())
    eff = float(w[passed].sum() / total)
    return eff, float(math.sqrt((1 - eff) ** 2 * np.sum(w[passed] ** 2) + eff ** 2 * np.sum(w[~passed] ** 2)) / total)


def ratio_working_point(fit, evaluation, i, j, target):
    """Cut on p_i / (p_i + p_j) with an efficiency of at least `target` for class i.

    fit and evaluation are (ln p [N, C], class index, weights). The cut is the highest one that reaches the target on
    the fit sample, placed halfway to the next lower score there, so that rounding cannot move tied scores across it.
    The efficiencies of class i and class j are measured on the evaluation sample.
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
        out[f"{name}_efficiency"], out[f"{name}_efficiency_uncertainty"] = _pass_efficiency(passed, w[own])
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
    for name, size in (("label", len(d["label"])), ("weight", n if w is None else w.size)):
        if size != n:
            raise ValueError(f"{path}: {size} values of {name!r} for {n} events")
    return w, ids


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


def _class_sample(d, repeated, path, classes, kind, id_col):
    names = [f"score_{c}" for c in classes]
    absent = [n for n in (*names, "label") if n not in d]
    if absent:
        raise ValueError(f"{path}: the columns {absent} are missing")
    if set(repeated) & {*names, "label", "weight", id_col}:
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
    entries = [effective_entries(uw[1][ey == c]) for c in (1, 0)]
    tables = {when: log_odds_table(z_eval, ey, uw[1], log_odds_edges(z_fit, fy, uw[0], entries, a.bins))
              for when, z_fit, z_eval in (("before", fz, ez), ("after", fz_after, ez_after))}
    net = float(uw[1].sum())
    prior_fraction = float(uw[1][ey == 1].sum()) / net if net > 0 else 0.0
    basis, reason = _outcome_basis(a.outcome_basis, a.output_semantics, [prior_fraction, 1 - prior_fraction])
    fit_entries = min(effective_entries(uw[0][fy == c]) for c in (1, 0))
    if fit_entries < PLANNED_ENTRIES:
        remarks.append(f"the fit sample has only {fit_entries:.3g} effective entries of a class: the map is not well determined")
    validation = {"metric": "ece", "sample": a.eval, "before": rb["ece"], "after": ra["ece"],
                  "bins": a.bins, "binning": a.binning, "floor": ra["ece_floor"]}
    outcome = calibration_outcome(rb["ece"], ra["ece"], ra["ece_floor"])
    if basis == "log-odds":
        outcome = _judge_log_odds([tables["before"]], [tables["after"]], [""], validation, warnings)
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
        "log_odds": {**tables, "comment": log_odds_comment(tables["after"])},
        "warnings": [*warnings, *remarks],
    }


def _judge_log_odds(before, after, names, validation, warnings):
    """Outcome on the log-odds; enters the quantity in the validation record and the reasons in the warnings."""
    outcome = log_odds_outcome(before, after)
    if all(t["mean_abs_bias"] is not None for t in (*before, *after)):
        validation.update(metric="mean-abs-log-odds-bias", before=float(np.mean([t["mean_abs_bias"] for t in before])),
                          after=float(np.mean([t["mean_abs_bias"] for t in after])),
                          floor=float(np.mean([t["mean_abs_bias_floor"] for t in after])))
        validation.pop("binning")                      # the bins of --bins and --binning belong to the ECE
        validation["bins"] = max(t["n_bins_used"] for t in after)
    warnings.extend(c for c in map(log_odds_comment, after, names) if c)
    return outcome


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


def _class_run(a, fit_columns, eval_columns, classes, model_hash):
    """The output for more than two classes (calibration block: interface for inference.py), or None without a map."""
    (fs, fy, fw, fid), (es, ey, ew, eid) = (_class_sample(*columns, path, classes, a.score_kind, a.id_col)
                                            for columns, path in ((fit_columns, a.fit), (eval_columns, a.eval)))
    prov = _provenance(a, fid, eid)
    count = len(classes)
    ratios = [_declared_ratio(text, classes) for text in a.working_point]
    change = dict(_named_number(text, "--class-prior-change", "CLASS=RATIO") for text in a.class_prior_change)
    if len(change) != len(a.class_prior_change) or not set(change) <= set(classes):
        raise ValueError(f"--class-prior-change {a.class_prior_change}: need each class once, out of {classes}")
    shift = np.log([change.get(name, 1.0) for name in classes])
    fz, ez = class_log_probability(fs, a.score_kind), class_log_probability(es, a.score_kind)
    remarks = [f"{path}: {n} probabilities at or below 1e-12 were set to 1e-12"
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
    small = {n: round(e, 1) for c, n in enumerate(classes) if (e := effective_entries(fw[fy == c])) < PLANNED_ENTRIES}
    if small:
        warnings.append(f"the fit sample has few effective entries in {small}: their part of the map is not well determined")
    log_before, log_after = log_softmax(ez + shift), class_map_log_probability(ez, params)
    rb, ra = (class_calibration_report(p, ey, ew, a.bins, a.binning) for p in (log_before, log_after))
    tables = {"before": [], "after": []}
    for when, p_fit, p_eval in (("before", log_softmax(fz + shift), log_before),
                                ("after", class_map_log_probability(fz, params), log_after)):
        for c in range(count):
            entries = [effective_entries(ew[chosen]) for chosen in (ey == c, ey != c)]
            edges = log_odds_edges(one_vs_rest_log_odds(p_fit, c), fy == c, fw, entries, a.bins)
            tables[when].append(log_odds_table(one_vs_rest_log_odds(p_eval, c), ey == c, ew, edges, ALPHA / count))
    net = np.bincount(ey, ew, count)
    fractions = [float(v) for v in net / net.sum()]
    absent = [n for n, v in zip(classes, net) if v <= 0]
    if absent:
        warnings.append(f"classes {absent} have no positive net weight in the evaluation sample: nothing is said about them")
    basis, reason = _outcome_basis(a.outcome_basis, a.output_semantics, fractions)
    validation = {"metric": "ece", "sample": a.eval, "before": rb["ece"], "after": ra["ece"], "bins": a.bins,
                  "binning": a.binning, "floor": ra["ece_floor"]}
    outcome = calibration_outcome(rb["ece"], ra["ece"], ra["ece_floor"])
    if basis == "log-odds":
        outcome = _judge_log_odds(tables["before"], tables["after"], classes, validation, warnings)
    points = [{"numerator": i, "denominator": j,
               **ratio_working_point((class_map_log_probability(fz, params), fy, fw), (log_after, ey, ew),
                                     classes.index(i), classes.index(j), target)} for i, j, target in ratios]
    for point in points:
        if min(point["numerator_effective_entries_passing"], point["denominator_effective_entries_passing"]) < MIN_ENTRIES:
            remarks.append(f"working point {point['numerator']}/{point['denominator']} = {point['target_efficiency']}: fewer than "
                           f"{MIN_ENTRIES} effective entries of a class pass; its efficiency and uncertainty are not reliable")
    per_class = [{"class": name, "fraction": fractions[c], "ece_before": rb["per_class"][c]["ece"],
                  "ece_after": ra["per_class"][c]["ece"], "ece_floor_after": ra["per_class"][c]["ece_floor"],
                  "verdict_before": tables["before"][c]["verdict"], "verdict_after": tables["after"][c]["verdict"],
                  "comment": log_odds_comment(tables["after"][c])} for c, name in enumerate(classes)]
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
        "log_odds": {when: dict(zip(classes, tables[when])) for when in tables},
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
    model_hash = a.model_hash
    if a.run_summary:
        with open(a.run_summary, encoding="utf-8") as handle:
            summary = json.load(handle)
        model_hash = summary.get("model_hash") if isinstance(summary, dict) else None
        if not isinstance(model_hash, str):
            raise ValueError(f"{a.run_summary} has no model_hash")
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
    return _class_run(a, fit_columns, eval_columns, classes, model_hash)


def main(argv=None):
    sys.dont_write_bytecode = True  # the import below leaves no __pycache__ (F-10)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
    from core.status import add_status_argument, exit_code
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 epilog="Fit and evaluation samples must be disjoint; see the module docstring.")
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
    ap.add_argument("--output-semantics", choices=("probability", "density-ratio"), default="probability",
                    help="how the output will be used; density-ratio bases the outcome on the log-odds")
    ap.add_argument("--outcome-basis", choices=("auto", "ece", "log-odds"), default="auto",
                    help="auto: log-odds for a density ratio or a class fraction below 1 %%, otherwise ece")
    a = ap.parse_args(argv)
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
    print(json.dumps(_sanitize({"status": "ok", "status_label": a.status, **out}), indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
