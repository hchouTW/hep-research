#!/usr/bin/env python3
"""Analysis metrics for physics classifiers, with signed event weights (NumPy only).

Functions:
  weighted_roc                  signal/background efficiency at every threshold, signed weights allowed
  weighted_auc                  area under the weighted ROC (trapezoid)
  efficiency_with_uncertainty   weighted efficiency and its MC-statistics uncertainty
  rejection_at_signal_efficiency  1/eps_B at a target eps_S (the tagger figure of merit)
  asimov_significance           expected discovery significance, optionally with a background uncertainty
  effective_entries             (sum w)^2 / sum w^2
  distance_correlation_sq       weighted dCor^2 (the DisCo penalty, NumPy reference implementation)
  mass_sculpting_jsd            Jensen-Shannon divergence of background mass passing vs failing a score cut
  undo_prior_shift              convert a classifier probability trained under one class prior to another (r > 0)
  signed_weight_out_of_range    flag efficiencies, ROC points or an AUC outside [0, 1] (signed weights; never clipped)
  signed_quantiles              quantiles of a sample with signed weights, None where they are not defined
  cell_resample                 remove negative weights locally (cell resampling, arXiv:2109.07851)

CLI: python3 hep_metrics.py events.csv --eff-s 0.3 0.5 0.7 [--mass-col m]
The CSV needs columns score,label (1 = signal) and optionally weight and a mass column. Output is JSON.
A successful run is a software check, not evidence that the classifier is valid for an analysis.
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
import heapq
import json
import math
import sys
import time
from pathlib import Path

import numpy as np


def _arrays(scores, labels, weights):
    s = np.asarray(scores, dtype=float).ravel()
    lab = np.asarray(labels).ravel()
    if lab.size and not np.all(np.isin(lab, (0, 1))):
        raise ValueError("labels must be 0 (background) or 1 (signal)")
    y = lab == 1
    w = np.ones_like(s) if weights is None else np.asarray(weights, dtype=float).ravel()
    if not (s.shape == y.shape == w.shape):
        raise ValueError(f"shape mismatch: scores {s.shape}, labels {y.shape}, weights {w.shape}")
    if not np.all(np.isfinite(s)) or not np.all(np.isfinite(w)):
        raise ValueError("non-finite scores or weights")
    return s, y, w


def weighted_roc(scores, labels, weights=None):
    """Return (thresholds, eff_s, eff_b) for cuts 'score >= threshold', from the highest threshold down.

    Signed weights are kept: the curve can be locally non-monotonic, which reflects MC statistics and is not
    clipped. Raises if the total signal or background weight is not positive.
    """
    s, y, w = _arrays(scores, labels, weights)
    order = np.argsort(-s, kind="mergesort")
    s, y, w = s[order], y[order], w[order]
    ws_tot, wb_tot = w[y].sum(), w[~y].sum()
    if ws_tot <= 0 or wb_tot <= 0:
        raise ValueError(f"total signal weight {ws_tot} and background weight {wb_tot} must be positive")
    cs = np.cumsum(np.where(y, w, 0.0))
    cb = np.cumsum(np.where(~y, w, 0.0))
    last = np.r_[s[1:] != s[:-1], True]          # keep one point per distinct score (ties cut together)
    thr = s[last]
    return thr, cs[last] / ws_tot, cb[last] / wb_tot


def weighted_auc(scores, labels, weights=None):
    """Area under (eff_b, eff_s); 0.5 = no separation. Ties are handled by the trapezoid rule."""
    _, es, eb = weighted_roc(scores, labels, weights)
    es, eb = np.r_[0.0, es], np.r_[0.0, eb]
    return float(np.sum(np.diff(eb) * (es[1:] + es[:-1]) / 2.0))


def efficiency_with_uncertainty(passed, weights=None):
    """Weighted efficiency W_pass/W_tot and its MC-statistics uncertainty.

    Var = [(1-eps)^2 sum_pass w^2 + eps^2 sum_fail w^2] / W_tot^2 (independent events). For unit weights this
    reduces to the binomial eps(1-eps)/N. It is a normal approximation: near 0 or 1 or with few effective
    entries, use an exact or bootstrap interval instead.
    """
    p = np.asarray(passed).astype(bool).ravel()
    w = np.ones(p.shape) if weights is None else np.asarray(weights, dtype=float).ravel()
    tot = w.sum()
    if tot <= 0:
        raise ValueError("total weight must be positive")
    eps = w[p].sum() / tot
    var = ((1 - eps) ** 2 * np.sum(w[p] ** 2) + eps ** 2 * np.sum(w[~p] ** 2)) / tot ** 2
    return float(eps), float(math.sqrt(max(var, 0.0)))


def rejection_at_signal_efficiency(scores, labels, weights=None, eff_s=0.5):
    """Background rejection 1/eps_B at the first (highest) threshold where eps_S >= eff_s.

    Returns a dict with threshold, achieved eps_S, eps_B with uncertainty, and rejection (inf if eps_B <= 0).
    The threshold is chosen on the sample given: choose it on a validation split and evaluate on a test split.
    """
    if not 0.0 < eff_s <= 1.0:
        raise ValueError(f"eff_s must be in (0, 1], got {eff_s}")
    s, y, w = _arrays(scores, labels, weights)
    thr, es, _ = weighted_roc(s, y, w)
    idx = np.flatnonzero(es >= eff_s - 1e-12)          # tolerance: the cumulative sum rounds below 1.0
    if idx.size == 0:
        raise ValueError(f"signal efficiency {eff_s} is never reached")
    t = thr[idx[0]]
    sel = s >= t
    es_val, es_unc = efficiency_with_uncertainty(sel[y], w[y])
    eb_val, eb_unc = efficiency_with_uncertainty(sel[~y], w[~y])
    out = {"target_eff_s": eff_s, "threshold": float(t), "eff_s": es_val, "eff_s_unc": es_unc,
           "eff_b": eb_val, "eff_b_unc": eb_unc, "rejection": None}
    if eb_val > 0:
        out["rejection"] = 1.0 / eb_val
        if eb_unc >= eb_val:
            out["warning"] = "eff_b uncertainty >= eff_b: the rejection is not measured at this working point"
    else:
        # No (or net negative) background weight passes. Report a lower bound, never infinity:
        # zero observed with ~N_eff effective events gives eff_b < 3/N_eff at about 95 % CL.
        n_eff = effective_entries(w[~y])
        out["warning"] = ("no net background weight passes the cut" if eb_val == 0
                          else "net negative background weight passes the cut (MC statistics)")
        out["rejection_lower_bound_95"] = n_eff / 3.0 if n_eff > 0 else None
    return out


def _asimov_g(x):
    """(1 + x) ln(1 + x) - x without cancellation: the series x^2/2 - x^3/6 + x^4/12 below 1e-6."""
    if x < 1e-6:
        return x * x / 2 - x ** 3 / 6 + x ** 4 / 12
    return (1 + x) * math.log1p(x) - x


def asimov_significance(s, b, sigma_b=None):
    """Median expected discovery significance in the Asimov approximation.

    Without sigma_b: Z = sqrt(2[(s+b) ln(1+s/b) - s]) (Cowan, Cranmer, Gross, Vitells, EPJC 71 (2011) 1554).
    With an absolute background uncertainty sigma_b (G. Cowan, "Discovery sensitivity for a counting experiment with
    background uncertainty", note, 2012, Eq. 20), which assumes sigma_b comes from an auxiliary Poisson control
    measurement (b_hat = m/tau, sigma_b^2 = b/tau):
    Z = sqrt(2[(s+b) ln((s+b)(b+sb2)/(b^2+(s+b)sb2)) - (b^2/sb2) ln(1 + sb2 s/(b(b+sb2)))]).
    """
    for name, v in (("s", s), ("b", b)):
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            raise ValueError(f"{name} must be a finite number, got {v!r}")
    if b <= 0 or s < 0:
        raise ValueError("need b > 0 and s >= 0")
    if sigma_b is not None and (not isinstance(sigma_b, (int, float)) or isinstance(sigma_b, bool)
                                or not math.isfinite(sigma_b) or sigma_b < 0):
        raise ValueError(f"sigma_b must be a finite non-negative number, got {sigma_b!r}")
    if not sigma_b:
        # Z^2 = 2[(s+b) ln(1+s/b) - s] = 2 b g(s/b); written through g so that s/b < 1e-6 keeps its precision
        return math.sqrt(2 * b * _asimov_g(s / b))
    v = sigma_b ** 2
    t1 = (s + b) * math.log((s + b) * (b + v) / (b * b + (s + b) * v))
    t2 = (b * b / v) * math.log1p(v * s / (b * (b + v)))
    return math.sqrt(max(2 * (t1 - t2), 0.0))


def effective_entries(weights):
    w = np.asarray(weights, dtype=float)
    q = np.sum(w ** 2)
    return float(w.sum() ** 2 / q) if q > 0 else 0.0


def distance_correlation_sq(x, y, weights=None):
    """Weighted squared distance correlation dCor^2(x, y) in [0, 1] (0 iff independent, for large samples).

    Same estimator as the DisCo penalty (Kasieczka & Shih, arXiv:2001.05310): weights are normalized to mean one
    and enter like event multiplicities, so integer weights equal duplicated events. Use non-negative weights;
    distance correlation is not defined for signed weights. O(N^2) memory: subsample large inputs.
    """
    x = np.asarray(x, dtype=float).ravel()
    y = np.asarray(y, dtype=float).ravel()
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float).ravel()
    if np.any(w < 0):
        raise ValueError("distance correlation needs non-negative weights; pass |w|")
    if not w.sum() > 0:
        raise ValueError("weights sum to zero")
    w = w / w.mean()

    def centered(v):
        a = np.abs(v[:, None] - v[None, :])
        row = np.mean(a * w[None, :], axis=1)
        return a - row[None, :] - row[:, None] + np.mean(row * w)

    A, B = centered(x), centered(y)

    def dcov(P, Q):
        return np.mean(np.mean(P * Q * w[None, :], axis=1) * w)

    vx, vy = dcov(A, A), dcov(B, B)
    if vx <= 0 or vy <= 0:
        return 0.0
    return float(max(dcov(A, B), 0.0) / math.sqrt(vx * vy))


def _jsd(p, q):
    p = p / p.sum()
    q = q / q.sum()
    m = 0.5 * (p + q)

    def kl(a, b):
        nz = a > 0
        return np.sum(a[nz] * np.log2(a[nz] / b[nz]))

    return float(0.5 * kl(p, m) + 0.5 * kl(q, m))


def mass_sculpting_jsd(mass, scores, threshold, weights=None, bins=40, mass_range=None, baseline=False, seed=0,
                       n_baseline=20):
    """JSD (base 2, in [0, 1]) between the background mass distributions passing and failing score >= threshold.

    Pass background events only. Report 1/JSD against background rejection at fixed signal efficiency; larger
    1/JSD = less sculpting. Histograms with negative bin contents are clipped to zero for the JSD only, and the
    number of clipped bins is returned so that the clipping is visible.

    The binned JSD is biased upward by statistical fluctuations (more bins, fewer passing events = larger bias).
    baseline=True adds the noise level: the JSD between a random subset of the failing events, of the same size as
    the passing set, and the remaining failing events, repeated n_baseline times (at least 20; one draw is too
    noisy): "jsd_baseline" is the median, "jsd_baseline_q95" the 95% quantile, so the sculpting value is compared
    with a quantile of pure noise, not with one draw.
    """
    m = np.asarray(mass, dtype=float).ravel()
    sc = np.asarray(scores, dtype=float).ravel()
    w = np.ones_like(m) if weights is None else np.asarray(weights, dtype=float).ravel()
    rng = mass_range or (float(m.min()), float(m.max()))
    sel = sc >= threshold
    hp, _ = np.histogram(m[sel], bins=bins, range=rng, weights=w[sel])
    hf, _ = np.histogram(m[~sel], bins=bins, range=rng, weights=w[~sel])
    clipped = int(np.sum(hp < 0) + np.sum(hf < 0))
    hp, hf = np.clip(hp, 0, None), np.clip(hf, 0, None)
    if hp.sum() <= 0 or hf.sum() <= 0:
        raise ValueError("passing or failing histogram is empty")
    d = _jsd(hp, hf)
    out = {"jsd": d, "inverse_jsd": (1.0 / d) if d > 0 else math.inf, "clipped_bins": clipped,
           "n_pass": int(sel.sum()), "n_fail": int((~sel).sum())}
    if baseline:
        if n_baseline < 20:
            raise ValueError("n_baseline must be at least 20: a single resampling is too noisy to compare with")
        fail_idx = np.flatnonzero(~sel)
        k = min(int(sel.sum()), fail_idx.size // 2)
        draws = []
        gen = np.random.default_rng(seed)
        for _ in range(n_baseline if k > 0 else 0):
            pick = np.zeros(fail_idx.size, bool)
            pick[gen.choice(fail_idx.size, k, replace=False)] = True
            a, b = fail_idx[pick], fail_idx[~pick]
            ha, _ = np.histogram(m[a], bins=bins, range=rng, weights=w[a])
            hb, _ = np.histogram(m[b], bins=bins, range=rng, weights=w[b])
            ha, hb = np.clip(ha, 0, None), np.clip(hb, 0, None)
            if ha.sum() > 0 and hb.sum() > 0:
                draws.append(_jsd(ha, hb))
        if draws:
            out["jsd_baseline"] = float(np.median(draws))
            out["jsd_baseline_q95"] = float(np.quantile(draws, 0.95))
            out["n_baseline"] = len(draws)
    return out


def undo_prior_shift(prob, prior_ratio_change):
    """Map p(s|x) learned with class-odds pi_s/pi_b = O_train to odds O_phys: r = O_phys / O_train."""
    p = np.asarray(prob, dtype=float)
    r = float(prior_ratio_change)
    if not math.isfinite(r) or r <= 0:
        raise ValueError(f"prior_ratio_change must be a finite positive odds ratio, got {prior_ratio_change!r}")
    return r * p / (r * p + 1.0 - p)


def signed_weight_out_of_range(*values):
    """True when any efficiency, ROC point or AUC lies outside [0, 1]: signed weights (net negative weight in part of
    the sample) can do that, and the value is then reported as it is, with this flag, never clipped."""
    for v in values:
        a = np.asarray(v, dtype=float)
        if a.size and (np.any(a < 0.0) or np.any(a > 1.0)):
            return True
    return False


def read_label(value, where=""):
    """A 0/1 class label from a CSV cell; a fractional or other value is refused, never truncated."""
    x = float(value)
    if x not in (0.0, 1.0):
        raise ValueError(f"label {value!r}{where} is not 0 or 1 (a fractional label is not truncated)")
    return int(x)


def signed_quantiles(values, w, probabilities) -> list[float | None]:
    """Quantiles of a sample with signed weights. C(v) = sum of w over values <= v, divided by the sum of w. Negative weights
    can make C cross q more than once: the quantile is the middle between the first value with C >= q and the value from
    which C stays >= q. Without negative weights both are the usual quantile. None when the net weight is not positive, or
    when n_eff min(q, 1 - q) < 1, with n_eff = (sum w)^2 / sum w^2: a sample of n_eff events has no event in that tail."""
    total, n_eff = float(w.sum()), effective_entries(w)
    if not total > 0:
        return [None] * len(probabilities)
    points, place = np.unique(values, return_inverse=True)
    reached = np.cumsum(np.bincount(place, weights=w)) / total
    reached[-1] = 1.0
    out = []
    for q in probabilities:
        above = reached >= q
        last = len(above) - int(np.argmin(above[::-1])) if not above.all() else 0
        out.append(float(0.5 * (points[np.argmax(above)] + points[last])) if n_eff * min(q, 1 - q) >= 1 else None)
    return out


@np.errstate(over="ignore", invalid="ignore")  # a distance that overflows proves nothing, and the tree decides
def _neighbour_rows(z):
    """Function of a set of seeds that returns, for each, (events, squared distances, bound): the nearest events in order,
    and a bound below which none is missing. None if the square of a norm overflows: then no bound can be trusted."""
    n, d = z.shape
    eps = np.finfo(float).eps
    y = z - z.mean(axis=0)
    # |a|^2 + |b|^2 - 2ab with the squared norms scaled down by more than its rounding error is a lower bound of |a-b|^2
    half_norm = 0.5 * (1 - 8 * (d + 8) * eps) * np.einsum("ij,ij->i", y, y)
    if not np.all(np.isfinite(half_norm)):
        return None
    step = max(1, n // 4096)  # the threshold comes from about 4,096 events
    rank = 4 + 64 // step

    @np.errstate(over="ignore", invalid="ignore")
    def rows(seeds):
        found = []
        for seed, product in zip(seeds, y[seeds] @ y.T):
            low = half_norm - product
            sample = low[::step]
            threshold = np.partition(sample, rank)[rank] if rank < len(sample) else np.inf
            near = np.flatnonzero(low < threshold)
            apart = z[near] - z[seed]
            square = np.einsum("ij,ij->i", apart, apart)
            order = np.argsort(square)
            found.append((near[order], square[order], 2 * (threshold + half_norm[seed])))
        return found
    return rows


def _cell_from_row(row, w, cap):
    """(cell, resolved) from one result of _neighbour_rows, or None if it does not prove the cell: too few events, or
    distances equal within rounding, where the order is a matter of the tree."""
    events, square, bound = row
    enough = np.flatnonzero(np.cumsum(w[events]) >= 0)
    size = enough[0] + 1 if enough.size else len(w) + 1
    resolved = bool(enough.size and size <= cap)
    size = min(size, cap, len(w))
    reach = min(size + 1, len(w))  # the first event outside the cell must be farther as well
    if reach > len(events):
        return None
    square = square[:reach]
    # 1e-12 is more than the rounding of a squared distance (up to 4,000 features); 1e-290 covers underflow
    with np.errstate(over="ignore", invalid="ignore"):
        proven = (square[-1] * (1 + 1e-12) + 1e-290 < bound
                  and np.all(np.diff(square) > 1e-12 * square[1:] + 1e-290))
    return (events[:size], resolved) if proven else None


def _cell_from_tree(tree, z, seed, w, cap):
    """(cell, resolved) with as many tree queries as the cell needs. The seed comes first, also among events at its own point."""
    n, k = len(w), 2
    while True:
        k = min(k, n)
        _, idx = tree.query(z[seed], k=k)
        idx = np.atleast_1d(idx)
        idx = np.concatenate(([seed], idx[idx != seed]))  # with many events at one point the list may not hold the seed
        ok = np.flatnonzero(np.cumsum(w[idx]) >= 0)
        if ok.size and ok[0] + 1 <= cap:
            return idx[: ok[0] + 1], True
        if k >= min(n, cap):
            return idx[:min(k, cap)], False
        k *= 2


def _equal_events(z):
    """(points, number of the point of each event) when events of the finite sample z lie at one point, else None."""
    n = len(z)
    if not z.size or not np.isfinite(z).all() or any(len(np.unique(column)) == n for column in z.T):
        return None
    order = np.lexsort(z.T)
    first = np.append(True, np.any(z[order[1:]] != z[order[:-1]], axis=1))
    if first.all():
        return None
    number = np.empty(n, dtype=int)
    number[order] = np.cumsum(first) - 1
    return z[order[first]], number


def _points_in_order(tree, points, point, row):
    """The numbers of the points, the nearest first: from a result of _neighbour_rows as far as it proves the order, then from the tree."""
    yield point
    seen = {point}
    if row is not None:
        near, square, bound = row
        with np.errstate(over="ignore", invalid="ignore"):
            apart = np.append(True, np.diff(square) > 1e-12 * square[1:] + 1e-290)  # as in _cell_from_row
            proven = apart[:-1] & apart[1:] & (square[1:] * (1 + 1e-12) + 1e-290 < bound)
        for other in near[:len(proven) if proven.all() else np.argmin(proven)].tolist():
            if other not in seen:
                seen.add(other)
                yield other
    k = 4
    while len(seen) < len(points):
        k = min(2 * k, len(points))
        for other in np.atleast_1d(tree.query(points[point], k=k)[1]).tolist():
            if other not in seen:
                seen.add(other)
                yield other


class _SharedPoints:
    """Cells of a sample in which events lie at one point. All events of a point are equally near, so their order is free: the largest weight
    comes first, which closes a cell with the fewest events. An event of weight 0 at a shared point changes no cell and takes no place."""

    def __init__(self, w, number):
        self.w, self.number, self.queues = w, number, {}
        self.order, self.start = np.argsort(number, kind="stable"), np.append(0, np.cumsum(np.bincount(number)))

    def queue(self, point):
        if point not in self.queues:
            events = self.order[self.start[point]:self.start[point + 1]]
            queue = [(-v, i) for v, i in zip(self.w[events].tolist(), events.tolist()) if v or len(events) == 1]
            heapq.heapify(queue)
            self.queues[point] = queue
        return self.queues[point]

    def cell(self, seed, points, cap):
        """(cell, resolved). An entry of a queue is out of date when the event has another weight by now."""
        if cap < 1:
            return [], False
        cell, taken, total = [seed], {seed}, float(self.w[seed])
        for point in points:
            queue = self.queue(point)
            while queue:
                if len(cell) >= cap:
                    return cell, False
                weight, event = heapq.heappop(queue)
                if event in taken or -weight != self.w[event]:
                    continue
                cell.append(event)
                taken.add(event)
                total -= weight
                if total >= 0:
                    return cell, True
        return cell, False

    def give_back(self, cell):
        """The events of a cell with their new weights."""
        for event, weight in zip(cell, self.w[cell].tolist()):
            point = self.number[event]
            if weight or self.start[point + 1] - self.start[point] == 1:
                heapq.heappush(self.queues[point], (-weight, event))


def _blocks_are_faster(tree, z, seeds, rows):
    """Time a few seeds both ways. The answer changes the time of cell_resample, never its result."""
    probe = seeds[:: max(1, len(seeds) // 8)][:8]
    start = time.perf_counter()
    rows(probe)
    middle = time.perf_counter()
    for seed in probe:
        tree.query(z[seed], k=2)
    return middle - start < time.perf_counter() - middle


def cell_resample(x, w, metric_scale=None, max_cell=None):
    """Cell resampling of signed event weights (Andersen & Maier, EPJC 82 (2022) 433, arXiv:2109.07851, Sec. 2,
    eq. (2.2), p. 3): for each event with negative weight (the seed), add the nearest events (Euclidean distance in x,
    scaled by metric_scale) until the cell's summed weight is non-negative, then replace every weight in the cell by
    |w_i| * sum_C w / sum_C |w|. The sum of weights in each cell, and so every observable coarser than the cells, is
    preserved. With max_cell a cell stops at that many events even if its sum is still negative (the seed's weight
    is then only partly absorbed). Returns (new weights, report).

    The distance here is in the model's (standardized) input features; the paper defines a phase-space distance on
    physics objects. Choose features in which nearby events are experimentally indistinguishable.

    Seeds are taken in row order. A cell starts with its seed. When events lie at one point (integer features, flags,
    repeated events) those of the same point follow, the largest weight first, then those of the next point; an event that has
    weight 0 already takes no place in max_cell there. Different points at equal distance have the order of SciPy's k-d tree.
    In the report, cells_still_negative counts the cells
    whose sum stayed negative (max_cell, or a sample with a negative sum), n_negative_after the events below zero at the
    end, also those that only rounding puts there.

    Cost: up to 8 features, or when the data has few effective dimensions, one tree query or more per seed. Otherwise the
    distances of a seed to all events are computed in blocks, so time grows as events x seeds. 20 independent normal
    features, 15% negative, 2 cores, time and added memory: 100,000 events 4 s, 0.2 GB; 300,000 events 32 s, 0.25 GB;
    1,000,000 events 6 min, 0.5 GB. Many equal distances, or cells of hundreds of events, are slower."""
    from scipy.spatial import cKDTree

    x = np.asarray(x, dtype=float)
    w = np.asarray(w, dtype=float).copy()
    if x.ndim != 2 or len(x) != len(w):
        raise ValueError("x must be (n, d) and w length n")
    z = x / (np.asarray(metric_scale, dtype=float) if metric_scale is not None else 1.0)
    n, shared, number = len(w), None, None
    if (w < 0).any() and (equal := _equal_events(z)) is not None:
        z, number = equal
        shared = _SharedPoints(w, number)
    tree = cKDTree(z)
    cap = n if max_cell is None else int(max_cell)
    sizes, unresolved = [], 0
    seeds = np.flatnonzero(w < 0)
    rows = None
    if z.shape[1] > 8 and len(seeds) and cap >= 1:  # up to 8 features the tree is faster
        rows = _neighbour_rows(z)
        if rows and not _blocks_are_faster(tree, z, seeds if shared is None else number[seeds], rows):
            rows = None
    block = min(256, max(1, 2 ** 24 // max(len(z), 1)))  # at most 128 MB of products at once
    for start in range(0, len(seeds), block):
        chunk = seeds[start:start + block]
        pending = chunk[w[chunk] < 0]
        if shared and rows:  # a cell needs other points only when the sum of its own is negative
            pending = np.unique(number[pending])
            pending = pending[np.bincount(number, weights=w)[pending] < 0]
        known = dict(zip(pending, rows(pending))) if rows and len(pending) else {}
        for seed in chunk:
            if w[seed] >= 0:
                continue  # absorbed by an earlier cell
            if shared:
                point = int(number[seed])
                cell, resolved = shared.cell(int(seed), _points_in_order(tree, z, point, known.get(point)), cap)
            else:
                found = _cell_from_row(known[seed], w, cap) if seed in known else None
                cell, resolved = found or _cell_from_tree(tree, z, seed, w, cap)
            unresolved += not resolved
            total, absolute = w[cell].sum(), np.abs(w[cell]).sum()
            if absolute > 0:
                w[cell] = np.abs(w[cell]) * total / absolute
            if shared:
                shared.give_back(cell)
            sizes.append(len(cell))
    return w, {"method": "cell resampling (Andersen & Maier, arXiv:2109.07851, eq. 2.2)",
               "cells": len(sizes), "median_cell_size": float(np.median(sizes)) if sizes else 0.0,
               "max_cell_size": int(max(sizes)) if sizes else 0, "cells_still_negative": unresolved,
               "n_negative_after": int(np.sum(w < 0))}


def _read_csv(path, mass_col):
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or "score" not in rows[0] or "label" not in rows[0]:
        raise ValueError("CSV needs columns 'score' and 'label'")
    s = np.array([float(r["score"]) for r in rows])
    y = np.array([read_label(r["label"], f" in row {i}") for i, r in enumerate(rows)])
    w = np.array([float(r["weight"]) for r in rows]) if "weight" in rows[0] else None
    m = np.array([float(r[mass_col]) for r in rows]) if mass_col else None
    return s, y, w, m


def _sanitize(o):
    """Replace non-finite floats by None so the output is strict JSON."""
    if isinstance(o, dict):
        return {k: _sanitize(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_sanitize(v) for v in o]
    if isinstance(o, float) and not math.isfinite(o):
        return None
    return o


def main(argv=None):
    sys.dont_write_bytecode = True  # the import below leaves no __pycache__ (F-10)
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
    from core.status import add_status_argument
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    add_status_argument(ap)
    ap.add_argument("csv", help="CSV with columns score,label[,weight][,mass]")
    ap.add_argument("--eff-s", type=float, nargs="+", default=[0.3, 0.5, 0.7], help="signal efficiencies")
    ap.add_argument("--mass-col", help="column for the mass-sculpting check (background only)")
    a = ap.parse_args(argv)
    try:
        s, y, w, m = _read_csv(a.csv, a.mass_col)
        out = {"n_events": int(s.size), "auc_weighted": weighted_auc(s, y, w),
               "n_eff_signal": effective_entries(w[y == 1]) if w is not None else int(np.sum(y == 1)),
               "n_eff_background": effective_entries(w[y == 0]) if w is not None else int(np.sum(y == 0)),
               "working_points": []}
        for e in a.eff_s:
            wp = rejection_at_signal_efficiency(s, y, w, e)
            if m is not None:
                b = y == 0
                try:
                    wp["sculpting"] = mass_sculpting_jsd(m[b], s[b], wp["threshold"], None if w is None else w[b],
                                                         baseline=True)
                except ValueError as exc:   # e.g. no background passes: report, keep the other numbers
                    wp["sculpting"] = {"error": str(exc)}
            out["working_points"].append(wp)
        if w is not None and np.any(w < 0):
            out["note"] = "signed weights present: curves may be locally non-monotonic; not clipped"
            _, es, eb = weighted_roc(s, y, w)
            out["signed_weight_out_of_range"] = signed_weight_out_of_range(
                es, eb, out["auc_weighted"], *[[p["eff_s"], p["eff_b"]] for p in out["working_points"]])
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"status": "rejected", "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    print(json.dumps(_sanitize({"status": "ok", "status_label": a.status, **out}), indent=2, allow_nan=False, default=float))
    return 0


if __name__ == "__main__":
    sys.exit(main())
