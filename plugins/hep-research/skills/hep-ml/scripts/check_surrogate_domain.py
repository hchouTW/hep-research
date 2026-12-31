#!/usr/bin/env python3
"""Flag surrogate-model queries that leave the training domain (extrapolation).

Purpose: a surrogate (an ML model standing in for a simulation or a calculation) is only validated where it was
trained. Its output looks equally confident everywhere, so extrapolation has to be detected from the inputs. A
per-feature box is not enough: in many dimensions, or with correlated features, a point can sit inside every
feature's range and still be far from all training data, while a typical training-like point can leave the box in
one coordinate.

What it does: splits the training points (seeded) into a fit part and a held-out calibration part. On the fit part it
whitens the features (mean and covariance of the features divided by their standard deviations, eigen-decomposition;
directions with near-zero variance, which are linear relations that the training points obey, are dropped and named in
"warnings"; constant features are set aside and reported without dividing by zero). The units of the features do not matter:
every verdict is the same in MeV and in TeV. For every point it computes
  (a) the Mahalanobis distance (norm in whitened space): far from the bulk of the training cloud;
  (b) the distance to the k-th nearest fit point in whitened space (scipy.spatial.cKDTree): in a hole of the cloud;
  (c) the residual along the dropped near-zero-variance directions, in standard deviations of the features: off a linear
      constraint the training obeys.
Thresholds are empirical quantiles of these statistics on the held-out training points (split-conformal ranks), each
at 1 - (1 - q)/2 so that the combined in-distribution false-positive rate is about 1 - q; the report gives a
two-fold cross-fitted estimate of that rate on the held-out part. A statistic is above its threshold only when it exceeds it by
more than the rounding of the numbers of this query can cause, so a query gets the same verdict alone and among others, and
features with few values, whose distances lie exactly on a threshold, are not flagged by chance. A number in single precision may be off
by 2^-24 of its size, so c = a + b may be broken by the rounding of a float32 file. A caller that knows the types of the columns gives them
(DomainModel.classify, inference.py). Otherwise, as here, a number counts as single precision in a relation only when all numbers of this
query that take part in the relation look like it: single precision holds them, exactly or as their shortest text (0.1). In double precision a
relation may be broken by 1e-6 of the common spread plus 1e-14 of the sizes of the numbers. (a) and (b) move by at most 0.01
through rounding. Status per query:
  outside  Mahalanobis or subspace residual above threshold, or a constant training feature has another value;
  sparse   within the Mahalanobis envelope but the k-NN distance is above threshold (a hole or thin region);
  inside   otherwise.
The per-feature box is reported as a diagnostic ("outside_features"); a coordinate outside the box makes the query
'outside' only with --box-strict. With "training_domain" instead of points, only the box can be checked: the report
says method "box-only" and a query outside the box is 'outside'.

Input JSON: {"features": ["a", "b"], "training": [[...], ...], "queries": [[...], ...]}
  or "training_domain": {"a": [lo, hi], ...} instead of "training". Every row must have len(features) finite numbers;
  a dimension mismatch is an input error, never truncated. Optional: "groups" (one label per training point: design
  point, run, seed; the held-out part and the two cross-fit halves are split by group, so replicas never sit on both
  sides and the false-positive estimate is not optimistic; at least two groups must be held out, which with groups of equal size
  needs more than 1 / --holdout-fraction of them) and "categorical" (feature names whose query value must be
  one seen in training; they are not whitened).
The fitted method is the importable class DomainModel (fit, classify, to_dict, from_dict), which
assets/train_classifier.py stores in its checkpoint and assets/inference.py applies: one domain method for training,
inference and surrogates. A model stored by an earlier version keeps its verdicts, apart from the rule on rounding above: it dropped directions in the units of the
table and has only one common limit for features of small spread. DomainModel.warnings names them with this limit; fit it again. The false-positive estimate comes with a Clopper-Pearson 68.27% interval.
A constant feature may differ by 2.5e-7 of its size, a few roundings in single precision; one that is 0 in all training points has
no size, so every other value is outside.
One extreme training value (an undeclared marker, a failed fit) widens the standard deviation of its feature and hides what is unusual
in it: a query 50 usual spreads away can be inside. "warnings" names a feature in which one training point makes more than 99% of the
variance; it does not see several such points. Remove or mark them before the fit.
Limits of the rounding rule: without the types of the columns, a relation between columns in single and in double precision is flagged in
usual queries; and where all numbers of a relation in double precision have few digits (start, stop and length of runs on whole 10 minutes, in
seconds since 1970), a break below 2^-24 of their sizes (200 s there) passes in most queries.
Whole numbers below 2^24 look like single precision also in columns of doubles: a sum of counts that is wrong by one passes when the counts
and their sum add up to more than 2^24 (about 1.7e7), without a warning. Store counts in an integer type, then it is found. Half precision, longer numbers rounded to a
few digits in a text, and features calculated from single precision are not recognized, so their usual queries can still be flagged when the
features obey a relation or have few values. The same holds for few values that are no short decimals (1/3) when the training is in single
and the query in double precision, and for a relation that is not exact but holds within less than the rounding: with a spread of 1e-4 around
it at 10,000 spreads from zero, half of the usual events in single precision are flagged. Give such data in double precision.
Output: JSON report (strict JSON, no NaN or Infinity) on stdout, with "status" (passed, failed, rejected, incomplete,
  missing-dependency; core/status.py) and "status_label" (--status, the inputs' artifact label).
Exit codes: 0 every query inside, 1 any query outside or sparse, 2 bad input (malformed JSON, wrong dimensions,
  too few training points or groups to calibrate), 3 numerical failure (for example a covariance that cannot be decomposed) or
  NumPy/SciPy missing.
Usage notes / assumptions: requires numpy and scipy (core dependencies of the plugin); PyTorch is not required.
  Needs at least 50 training points at the default --holdout-fraction 0.2 (10 held out). Calibration assumes the
  held-out points are exchangeable with in-distribution queries (an i.i.d. training design); for a grid or Latin
  hypercube design, read the thresholds as a guide. Inside the domain is necessary, not sufficient: validate the
  surrogate on held-out points there.
Run: python3 <plugin root>/skills/hep-ml/scripts/check_surrogate_domain.py domain.json [--quantile 0.99] [--k 5]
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
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # plugin root: core.stats for the interval

STATUSES = ("synthetic", "asimov", "observed", "preliminary", "failed", "unvalidated", "user-supplied",
            "validated-in-scope", "projection", "outside-validated-range",
            "optimization-biased", "component-unclosed", "illustrative", "provisional")  # contracts/vocab/core.json artifact_statuses
MIN_HELD_OUT = 10
EIGEN_RTOL = 1e-10  # eigenvalues of the correlation matrix below this fraction of the largest are treated as zero variance
CONSTANT_RTOL = 1e-12  # a feature whose spread is below this (relative to its largest value) is constant
CONSTANT_TOLERANCE = 2.5e-7  # a query may differ from a constant by this fraction of its size: about four roundings in single precision
LISTED = 20  # names of features in a warning
SMALL_CONSTANT = 1e-6  # earlier versions allowed a difference of 1e-9 whatever the size; below this size that is not small
IN_A_RELATION = 1e-4  # a feature belongs to the dropped directions when its unit vector has this component along them
LINKED = 1e-6  # two features share a relation when the projection on the dropped directions has this entry between them
DESCRIBED = 1.5  # the kept axes describe a feature when they see its change within this multiple of the usual limit, threshold times spread
NOTICEABLE = 0.25  # an earlier record is reported when it misses changes of a feature up to this fraction of its spread along the kept axes
SINGLE = 2.0 ** -24  # largest relative error of a number stored in single precision
DOUBLE = 1e-14  # the same for the sums behind a distance in double precision: about 90 roundings
LARGEST_SHIFT = 0.01  # rounding raises the limit of a whitened distance by at most this
ONE_POINT = 0.01  # a training point stands alone when the variance of its feature without it is below this fraction


class NumericalFailure(RuntimeError):
    """The calculation broke down on valid input (exit 3, not 1)."""


def _matrix(rows, width, name):
    import numpy as np

    if not isinstance(rows, list) or not rows:
        raise ValueError(f"'{name}' must be a non-empty list of rows")
    for i, row in enumerate(rows):
        if not isinstance(row, list):
            raise ValueError(f"{name}[{i}] must be a list of numbers")
        if len(row) != width:
            raise ValueError(f"{name}[{i}] has {len(row)} values but there are {width} features")
        for j, value in enumerate(row):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name}[{i}][{j}] must be a finite number")
    return np.asarray(rows, dtype=float)


def _box_from_domain(feats, domain):
    if not isinstance(domain, dict):
        raise ValueError("'training_domain' must map each feature to [lo, hi]")
    box = {}
    for f in feats:
        bounds = domain.get(f)
        if (not isinstance(bounds, list) or len(bounds) != 2
                or any(isinstance(b, bool) or not isinstance(b, (int, float)) or not math.isfinite(b) for b in bounds)
                or bounds[0] > bounds[1]):
            raise ValueError(f"training_domain[{f!r}] must be [lo, hi] with finite lo <= hi")
        box[f] = [float(bounds[0]), float(bounds[1])]
    return box


def _rank_threshold(values, level):
    """Split-conformal threshold: the ceil((n+1)*level)-th smallest value (the maximum if that rank exceeds n)."""
    import numpy as np

    ordered = np.sort(values)
    n = len(ordered)
    rank = math.ceil((n + 1) * level)
    return float(ordered[min(rank, n) - 1]), rank > n


def _is_single(kind):
    """Whether a NumPy type is a float type of single or half precision."""
    return kind.kind == "f" and kind.itemsize <= 4


def _in_single(x, texts=True):
    """True where a number is one that single precision holds, or in the columns `texts` the double nearest to its shortest text (0.1 from a CSV file)."""
    import numpy as np

    with np.errstate(over="ignore"):
        single = x.astype(np.float32)
    held = single == x
    rest = ~held & np.isfinite(single) & texts
    held[rest] = single[rest].astype("U32").astype(float) == x[rest]
    return held


class _Whitener:
    """Mean/covariance whitening fitted on one sample, robust to constant features and rank deficiency.

    The axes are those of the features divided by their standard deviations; basis and null hold these factors, so they apply to
    centred values in the units of the table. spread: the standard deviations of the active features, None in a record that does not
    name them (earlier versions, whose axes are those of the units of the table; and train_bdt.py, which has units of its own).
    alone: the active features whose variance comes from one training point, None in a record without it."""

    def __init__(self, x=None):
        import numpy as np

        self._members = None
        if x is None:  # filled by from_dict
            return
        self.mean = x.mean(axis=0)
        magnitude = np.abs(x).max(axis=0)
        self.constant = x.max(axis=0) - x.min(axis=0) <= CONSTANT_RTOL * magnitude
        self.active = ~self.constant
        self.constant_tol = CONSTANT_TOLERANCE * magnitude
        self.spread, self.alone = np.zeros(0), np.zeros(0, dtype=bool)
        self.dropped = 0
        self.dim = 0
        self.scale = 1.0
        if not self.active.any():
            return
        xa = x[:, self.active] - self.mean[self.active]
        if not np.all(np.isfinite(xa.var(axis=0))):
            raise NumericalFailure("training covariance is not finite")
        largest = np.abs(xa).max(axis=0)  # divided out first: the squares of very small values would vanish
        self.spread = largest * (xa / largest).std(axis=0, ddof=1)
        n = len(x)
        self.alone = 1 - (largest / self.spread / (n - 1)) ** 2 * n < ONE_POINT  # variance without the farthest point over variance
        cov = np.atleast_2d(np.cov(xa / self.spread, rowvar=False))
        if not np.all(np.isfinite(cov)):
            raise NumericalFailure("training covariance is not finite")
        try:
            evals, evecs = np.linalg.eigh(cov)
        except np.linalg.LinAlgError as exc:
            raise NumericalFailure(f"covariance eigen-decomposition failed: {exc}") from exc
        keep = evals > EIGEN_RTOL * max(float(evals.max()), 0.0)
        if not keep.any():
            raise NumericalFailure("covariance has no direction with positive variance")
        self.basis = evecs[:, keep] / np.sqrt(evals[keep]) / self.spread[:, None]
        self.null = evecs[:, ~keep] / self.spread[:, None]
        self.dim = int(keep.sum())
        self.dropped = int((~keep).sum())
        self.scale = math.sqrt(float(evals[keep].sum()))  # overall spread in these units, for the residual floor

    def transform(self, x):
        """Whitened coordinates, residual along dropped directions, and constant-feature mismatch per row."""
        import numpy as np

        mismatch = np.abs(x[:, self.constant] - self.mean[self.constant]) > self.constant_tol[self.constant]
        if not self.active.any():
            return np.zeros((len(x), 0)), np.zeros(len(x)), mismatch
        xa = x[:, self.active] - self.mean[self.active]
        z = xa @ self.basis
        resid = np.linalg.norm(xa @ self.null, axis=1) if self.dropped else np.zeros(len(x))
        return z, resid, mismatch

    def rounding(self, x, axes, single):
        """(per row and feature the largest shift of a distance along these axes when the numbers marked in `single` are rounded to single precision, per row
        that of the sums in double precision). Bounds by the triangle inequality, so they do not depend on the choice of the axes."""
        import numpy as np

        size, largest = np.abs(x[:, self.active]), np.abs(axes).max(axis=1, keepdims=True)
        length = largest[:, 0] * np.linalg.norm(axes / np.where(largest > 0, largest, 1.0), axis=1)  # the squares can overflow for a feature in large units
        return SINGLE * size * single[:, self.active] * length, DOUBLE * (size + np.abs(self.mean[self.active])) @ length

    def beyond_single(self, x, known, seems):
        """The residual per row that is left when each relation is given the rounding of its own numbers to single precision. A relation is a set of features
        that the projection on the dropped directions links. known: the columns in single precision. seems (per row and feature): a number that looks like
        single precision; it counts only where all other numbers of its relation in this row are in or look like single precision, too."""
        import numpy as np

        parts = self.null if self.spread is None else self.null * self.spread[:, None]
        if self._members is None:
            from scipy.sparse.csgraph import connected_components
            relation = connected_components(np.abs(parts @ parts.T) > LINKED)[1]
            self._members = np.eye(relation.max() + 1)[relation]  # feature x relation
        doubles = (~(known | seems)[:, self.active]).astype(float) @ self._members  # their number per row and relation
        single = known[self.active] | (doubles @ self._members.T == 0)
        marked = np.zeros(x.shape, dtype=bool)
        marked[:, self.active] = single
        shift = self.rounding(x, self.null, marked)[0] @ self._members
        along = (x[:, self.active] - self.mean[self.active]) @ self.null @ parts.T
        return np.linalg.norm(np.maximum(np.sqrt(along ** 2 @ self._members) - shift, 0), axis=1)

    def in_dropped_directions(self):
        """Indices of the features that have a part in the dropped directions, among all features of this whitener."""
        import numpy as np

        if not self.dropped:
            return []
        parts = self.null if self.spread is None else self.null * self.spread[:, None]
        return np.flatnonzero(self.active)[np.linalg.norm(parts, axis=1) > IN_A_RELATION].tolist()

    def unseen_changes(self, thresholds):
        """For a record in the units of the table: per feature the change, away from the training mean, up to which neither the Mahalanobis
        distance nor the residual passes its threshold; 0 for a feature that the kept axes describe. One threshold covers all dropped directions, so the record
        does not tell how far the training points spread along each of them."""
        import numpy as np

        change = np.zeros(len(self.mean))
        if self.dropped and self.active.any():
            with np.errstate(divide="ignore"):
                along_kept = thresholds["mahalanobis"] / np.linalg.norm(self.basis, axis=1)
                along_dropped = thresholds["residual"] / np.linalg.norm(self.null, axis=1)
            variance = 1 / (self.basis ** 2).sum(axis=0)  # the axes are orthonormal, divided by the standard deviations along them
            kept = np.sqrt((self.basis ** 2) @ variance ** 2)
            described = along_kept <= DESCRIBED * thresholds["mahalanobis"] * kept
            change[self.active] = np.where(~described & (along_dropped > NOTICEABLE * kept), np.minimum(along_kept, along_dropped), 0)
        return change

    def to_dict(self) -> dict:
        out = {"mean": self.mean.tolist(), "constant": self.constant.tolist(), "constant_tol": self.constant_tol.tolist(),
               "dim": self.dim, "dropped": self.dropped, "scale": self.scale}
        if self.active.any():
            out.update(basis=self.basis.tolist(), null=self.null.tolist())
        if self.spread is not None:
            out["spread"] = self.spread.tolist()
        if self.alone is not None:
            out["alone"] = self.alone.tolist()
        return out

    @classmethod
    def from_dict(cls, d: dict) -> "_Whitener":
        import numpy as np

        w = cls()
        w.mean, w.constant = np.asarray(d["mean"], float), np.asarray(d["constant"], bool)
        w.active, w.constant_tol = ~w.constant, np.asarray(d["constant_tol"], float)
        w.dim, w.dropped, w.scale = int(d["dim"]), int(d["dropped"]), float(d["scale"])
        w.spread = None if d.get("spread") is None else np.asarray(d["spread"], float).reshape(int(w.active.sum()))
        w.alone = None if d.get("alone") is None else np.asarray(d["alone"], bool).reshape(int(w.active.sum()))
        if w.active.any():
            n_active = int(w.active.sum())
            w.basis = np.asarray(d["basis"], float).reshape(n_active, w.dim)
            w.null = np.asarray(d["null"], float).reshape(n_active, w.dropped)
        return w


class DomainModel:
    """The training-domain method shared by this script, assets/train_classifier.py and assets/inference.py.

    fit() splits the training points into a fit part and a held-out calibration part (at random, or by group so that
    replicas of one design point, or events of one run, never sit on both sides), whitens the continuous features on
    the fit part and calibrates the Mahalanobis, k-NN and subspace-residual thresholds on the held-out part.
    Categorical features (column indices) are set aside: a query value never seen in training is outside.
    classify() returns a status (inside, sparse, outside) and reasons per query; a non-finite query is outside. stored: the NumPy type of
    each column in its file, None for a column of a text; without it the type of the queries counts if that is single precision, else the numbers
    themselves are looked at (see the module docstring).
    to_dict()/from_dict() store the fitted model as plain lists (a checkpoint's metadata)."""

    METHOD = "whitened Mahalanobis + k-NN (cKDTree) + subspace residual, thresholds calibrated on held-out training points"

    @classmethod
    def fit(cls, x, quantile: float = 0.99, k: int = 5, holdout_fraction: float = 0.2, seed: int = 0, groups=None,
            categorical=()):
        import numpy as np

        if not 0.5 <= quantile < 1.0:
            raise ValueError("quantile must be in [0.5, 1)")
        if not isinstance(k, int) or k < 1:
            raise ValueError("k must be a positive integer")
        if not 0.0 < holdout_fraction < 1.0:
            raise ValueError("holdout_fraction must be strictly between 0 and 1")
        x = np.asarray(x, dtype=float)
        n, d = x.shape
        if not np.all(np.isfinite(x)):
            raise ValueError("training points must be finite")
        cat = sorted({int(j) for j in categorical})
        if any(not 0 <= j < d for j in cat):
            raise ValueError("categorical feature index out of range")
        self = cls()
        self.d, self.quantile, self.k, self.seed = d, quantile, k, seed
        self.categorical = {j: sorted({float(v) for v in x[:, j]}) for j in cat}
        self.continuous = [j for j in range(d) if j not in cat]
        n_held = int(round(holdout_fraction * n))
        if groups is None:
            perm = np.random.default_rng(seed).permutation(n)
            held_idx, fit_idx = perm[:n_held], perm[n_held:]
            self.holdout = "random"
        else:
            labels = np.asarray([str(g) for g in groups])
            if len(labels) != n:
                raise ValueError(f"groups has {len(labels)} entries for {n} training points")
            unique, sizes = np.unique(labels, return_counts=True)
            held, n_groups = [], 0
            for gi in np.random.default_rng(seed).permutation(len(unique)):
                if len(held) >= n_held:
                    break
                held += np.flatnonzero(labels == unique[gi]).tolist()
                n_groups += 1
            held_idx = np.array(sorted(held), dtype=int)
            fit_idx = np.setdiff1d(np.arange(n), held_idx)
            n_held = len(held_idx)
            if n_groups < 2 or n_groups == len(unique):
                raise ValueError(f"too few groups to calibrate: holding out {holdout_fraction:g} of the points took {n_groups} of {len(unique)} group(s) (the "
                                 f"largest has {sizes.max()} of {n} points), but at least 2 must be held out, one for each half of the false-positive "
                                 f"estimate, and 1 left for the fit. Give more groups: {max(math.floor(1 / holdout_fraction) + 1, math.ceil(1 / (1 - holdout_fraction) - 1e-9))} are enough when their sizes are equal")
            self.holdout = f"grouped ({n_groups} of {len(unique)} groups held out)"
        self.n_training, self.n_fit, self.n_held = n, len(fit_idx), n_held
        if n_held < MIN_HELD_OUT or len(fit_idx) < k + 1:
            raise ValueError(f"{n} training points are too few to calibrate: need at least {MIN_HELD_OUT} held out "
                             f"(holdout_fraction {holdout_fraction}) and more than k={k} in the fit part")
        xc = x[:, self.continuous]
        self.white = _Whitener(xc[fit_idx])
        self.z_fit, _, _ = self.white.transform(xc[fit_idx])
        self._tree = None
        stats_held = self._stats(xc[held_idx])
        self.level = 1.0 - (1.0 - quantile) / 2.0
        self.residual_floor = 1e-6 * self.white.scale
        self.thresholds, self.capped = self._thresholds(stats_held)
        # Two-fold cross-fitted false-positive estimate on the held-out part: calibrate on one half, test on the other.
        # With groups the halves are split by group too: replicas of one group in both halves would make each half
        # predict the other perfectly and the estimate would be far below the rate on new queries.
        half = n_held // 2
        order = np.random.default_rng(seed + 1).permutation(n_held)
        if groups is not None:
            held_groups = labels[held_idx]
            ug = np.unique(held_groups)
            gorder = np.random.default_rng(seed + 1).permutation(len(ug))
            first = set(ug[gorder[: len(ug) // 2]].tolist())
            in_first = np.array([g in first for g in held_groups])
            order = np.r_[np.flatnonzero(in_first), np.flatnonzero(~in_first)]
            half = int(in_first.sum())
        fp, tested = 0, 0
        for cal, test in ((order[:half], order[half:]), (order[half:], order[:half])):
            t_cal, _ = self._thresholds({key: stats_held[key][cal] for key in ("mahalanobis", "knn", "residual")})
            o, sp = self._flagged(stats_held, t_cal, test)
            fp += int((o | sp).sum())
            tested += len(test)
        self.fp_count, self.fp_tested = fp, tested
        self.estimated_false_positive_rate = fp / tested if tested else None
        return self

    def _knn(self, z):
        import numpy as np

        if not self.white.dim:
            return np.zeros(len(z))
        if self._tree is None:
            from scipy.spatial import cKDTree
            self._tree = cKDTree(self.z_fit)
        dist, _ = self._tree.query(z, k=[self.k])
        return dist[:, 0]

    def _stats(self, xc, stored=None):
        import numpy as np

        z, resid, mismatch = self.white.transform(xc)
        stats = {"mahalanobis": np.linalg.norm(z, axis=1), "knn": self._knn(z), "residual": resid}
        for name, values in stats.items():
            if not np.all(np.isfinite(values)):
                raise NumericalFailure(f"non-finite {name} distance")
        stats["mismatch"], stats["rows"], stats["stored"] = mismatch, xc, stored or [None] * xc.shape[1]
        return stats

    def _thresholds(self, sample):
        t, capped = {}, False
        for name in ("mahalanobis", "knn"):
            t[name], c = _rank_threshold(sample[name], self.level)
            capped = capped or c
        t["residual"] = (max(_rank_threshold(sample["residual"], self.level)[0], self.residual_floor)
                         if self.white.dropped else None)
        return t, capped

    def _above(self, stats, t, name, idx=slice(None)):
        """Which rows exceed the threshold of one statistic by more than the rounding of their own numbers can cause."""
        import numpy as np

        values = stats[name][idx]
        above = np.zeros(len(values), dtype=bool) if t[name] is None else values > t[name]
        if above.any() and self.white.active.any():  # the rounding is looked at only where it can matter
            x = stats["rows"][idx][above]
            columns = stats["stored"]
            known = np.array([kind is not None and _is_single(kind) for kind in columns])
            single, double = self.white.rounding(x, self.white.null if name == "residual" else self.white.basis, known | _in_single(x))
            if not self.residual_floor:  # train_bdt.py raised its thresholds by the rounding to single precision
                above[above] = values[above] > t[name] + (double if name == "residual" else np.minimum(double, LARGEST_SHIFT))
            elif name == "residual":  # a number of single precision in a column of doubles was copied there, so it is held exactly; whole-number types are exact
                whole = np.array([kind is not None and kind.kind in "iub" for kind in columns])
                left = self.white.beyond_single(x, known, _in_single(x, np.array([kind is None for kind in columns])) & ~whole)
                above[above] = left > t[name] + double
            else:
                above[above] = values[above] > t[name] + np.minimum(single.sum(axis=1) + double, LARGEST_SHIFT)
        return above

    def _flagged(self, stats, t, idx=slice(None)):
        out = self._above(stats, t, "mahalanobis", idx) | self._above(stats, t, "residual", idx)
        return out, ~out & self._above(stats, t, "knn", idx)

    def details(self, queries, stored=None):
        """Per-query (status, reasons, stats); non-finite rows are outside with reason 'non-finite'. stored: see the class."""
        import numpy as np

        given = np.asarray(queries).dtype
        q = np.asarray(queries, dtype=float)
        if q.ndim != 2 or q.shape[1] != self.d:
            raise ValueError(f"queries must have {self.d} columns")
        finite = np.all(np.isfinite(q), axis=1)
        safe = np.where(np.isfinite(q), q, 0.0)
        if stored is None:
            stored = [given if _is_single(given) else None] * self.d
        elif len(stored) != self.d:
            raise ValueError(f"stored must have {self.d} types, one per column")
        stats = self._stats(safe[:, self.continuous], [None if stored[j] is None else np.dtype(stored[j]) for j in self.continuous])
        far, off = (self._above(stats, self.thresholds, name) for name in ("mahalanobis", "residual"))
        outside, sparse = self._flagged(stats, self.thresholds)
        rows = []
        for i in range(len(q)):
            reasons = []
            if not finite[i]:
                rows.append(("outside", ["non-finite"], stats))
                continue
            const_bad = bool(stats["mismatch"][i].any()) if stats["mismatch"].size else False
            cat_bad = [j for j, allowed in self.categorical.items() if float(q[i, j]) not in allowed]
            if far[i]:
                reasons.append("Mahalanobis distance above threshold (far from the training cloud)")
            if off[i]:
                reasons.append("off a near-zero-variance direction of the training data (a constraint it obeys)")
            if const_bad:
                reasons.append("a feature constant in training has another value")
            if cat_bad:
                reasons.append(f"categorical value not seen in training (feature index {cat_bad})")
            if sparse[i] and not const_bad:
                reasons.append("k-NN distance above threshold (in a hole or thin region of the training data)")
            if outside[i] or const_bad or cat_bad:
                status = "outside"
            elif sparse[i]:
                status = "sparse"
            else:
                status = "inside"
            rows.append((status, reasons, stats))
        return rows

    def white_constant_indices(self):
        return [self.continuous[j] for j, c in enumerate(self.white.constant) if c]

    def warnings(self, names) -> list[str]:
        """What a reader of the verdicts must know, with the names of the features (one per column of the training points)."""
        import numpy as np

        def listed(places, note=lambda j: ""):
            texts = [repr(names[self.continuous[j]]) + note(j) for j in places]
            return ", ".join(texts[:LISTED]) + (f" and {len(texts) - LISTED} more" if len(texts) > LISTED else "")
        white, out = self.white, []
        if white.spread is not None:
            if related := white.in_dropped_directions():
                out.append(f"the training points obey {white.dropped} linear relation(s) among the features {listed(related)}: a query is compared with "
                           "the relation(s), not with a spread along them")
            if white.alone is not None and white.alone.any():
                out.append(f"one training point makes more than 99% of the variance of {listed(np.flatnonzero(white.active)[white.alone])}: queries far "
                           "outside the other points can be called inside. Remove or mark the point if it is a marker or a failed value, and fit again")
            return out
        if not self.residual_floor:  # train_bdt.py: axes in units of the rounding of each feature, no limit on the variance
            return []
        change = white.unseen_changes(self.thresholds)
        small = white.constant & (np.abs(white.mean) < SMALL_CONSTANT) & (white.mean != 0)
        change[small] = white.constant_tol[small]
        places = np.flatnonzero(change)
        return [f"the domain model was stored by an earlier version, which dropped directions by their variance in the units of the table. For some features "
                f"it has only one limit on the distance from the training mean, in the units of the table: {listed(places, lambda j: f' {change[j]:.2g}')}. "
                "Below it a value counts as inside, also in a gap between the training points, against a relation of the features, or far outside when the "
                "training spreads by much less than the limit; the record does not tell whether there is such a case. The verdicts are those of that "
                "version; train or fit again to repair them"] if len(places) else []

    def classify(self, queries, stored=None):
        """(statuses, reasons) per query. stored: see the class."""
        rows = self.details(queries, stored)
        return [r[0] for r in rows], [r[1] for r in rows]

    def to_dict(self) -> dict:
        return {"method": self.METHOD, "d": self.d, "quantile": self.quantile, "k": self.k, "seed": self.seed,
                "level": self.level, "holdout": self.holdout, "n_training": self.n_training, "n_fit": self.n_fit,
                "n_held_out": self.n_held, "continuous": self.continuous,
                "categorical": {str(j): v for j, v in self.categorical.items()},
                "whitener": self.white.to_dict(), "z_fit": self.z_fit.tolist(),
                "thresholds": dict(self.thresholds), "residual_floor": self.residual_floor,
                "threshold_capped_at_held_out_max": self.capped,
                "estimated_false_positive_rate": self.estimated_false_positive_rate,
                "false_positive_count": self.fp_count, "false_positive_tested": self.fp_tested}

    @classmethod
    def from_dict(cls, d: dict) -> "DomainModel":
        import numpy as np

        self = cls()
        self.d, self.quantile, self.k, self.seed = int(d["d"]), float(d["quantile"]), int(d["k"]), int(d["seed"])
        self.level, self.holdout = float(d["level"]), d["holdout"]
        self.n_training, self.n_fit, self.n_held = int(d["n_training"]), int(d["n_fit"]), int(d["n_held_out"])
        self.continuous = [int(j) for j in d["continuous"]]
        self.categorical = {int(j): [float(v) for v in vals] for j, vals in d["categorical"].items()}
        self.white = _Whitener.from_dict(d["whitener"])
        self.z_fit = np.asarray(d["z_fit"], dtype=float).reshape(self.n_fit, self.white.dim)
        self._tree = None
        self.thresholds, self.residual_floor = dict(d["thresholds"]), float(d["residual_floor"])
        self.capped = bool(d["threshold_capped_at_held_out_max"])
        self.estimated_false_positive_rate = d["estimated_false_positive_rate"]
        self.fp_count, self.fp_tested = int(d["false_positive_count"]), int(d["false_positive_tested"])
        return self


def check(payload: dict, quantile: float = 0.99, k: int = 5, holdout_fraction: float = 0.2, seed: int = 0,
          box_strict: bool = False) -> dict:
    """Classify each query as inside / sparse / outside the training domain; see the module docstring."""
    import numpy as np

    if not isinstance(payload, dict):
        raise ValueError("input must be a JSON object")
    if not 0.5 <= quantile < 1.0:
        raise ValueError("quantile must be in [0.5, 1)")
    if not isinstance(k, int) or k < 1:
        raise ValueError("k must be a positive integer")
    if not 0.0 < holdout_fraction < 1.0:
        raise ValueError("holdout_fraction must be strictly between 0 and 1")
    feats = payload.get("features")
    if not isinstance(feats, list) or not feats or not all(isinstance(f, str) for f in feats):
        raise ValueError("'features' must be a non-empty list of names")
    if len(set(feats)) != len(feats):
        raise ValueError("'features' contains duplicate names")
    d = len(feats)
    queries = _matrix(payload.get("queries"), d, "queries")
    training = payload.get("training")
    note = "inside the domain is necessary, not sufficient: validate the surrogate on held-out points there"

    if training is None:
        if payload.get("training_domain") is None:
            raise ValueError("need 'training' points or a 'training_domain'")
        box = _box_from_domain(feats, payload["training_domain"])
        rows = []
        for i, q in enumerate(queries):
            out = [f for j, f in enumerate(feats) if not box[f][0] <= q[j] <= box[f][1]]
            rows.append({"query": i, "status": "outside" if out else "inside", "outside_features": out,
                         "reasons": ["outside the training box"] if out else []})
        return {"method": "box-only", "features": feats, "training_box": box, "box_strict": True,
                "queries": rows, "counts": _counts(rows), "passed": all(r["status"] == "inside" for r in rows),
                "note": "box-only: only per-feature ranges were given, so correlations, holes and distance from the "
                        "training cloud are not checked. " + note}

    x = _matrix(training, d, "training")
    groups = payload.get("groups")
    if groups is not None and (not isinstance(groups, list) or len(groups) != len(x)):
        raise ValueError(f"'groups' must list one group per training point ({len(x)})")
    categorical = payload.get("categorical") or []
    if not isinstance(categorical, list) or any(c not in feats for c in categorical):
        raise ValueError("'categorical' must list feature names")
    model = DomainModel.fit(x, quantile, k, holdout_fraction, seed, groups=groups,
                            categorical=[feats.index(c) for c in categorical])
    box = {f: [float(x[:, j].min()), float(x[:, j].max())] for j, f in enumerate(feats)}
    details = model.details(queries)
    stats_q = details[0][2] if details else {}
    const_names = [feats[j] for j in model.white_constant_indices()]
    rows = []
    for i, q in enumerate(queries):
        status, reasons, _ = details[i]
        out_feats = [f for j, f in enumerate(feats) if not box[f][0] <= q[j] <= box[f][1]]
        if out_feats:
            reasons = reasons + ["outside the per-feature training box" + ("" if box_strict else " (diagnostic only)")]
        if box_strict and out_feats:
            status = "outside"
        row = {"query": i, "status": status, "reasons": reasons,
               "mahalanobis": round(float(stats_q["mahalanobis"][i]), 6),
               "knn_distance": round(float(stats_q["knn"][i]), 6),
               "outside_features": out_feats}
        if model.white.dropped:
            row["subspace_residual"] = float(stats_q["residual"][i])
        bad = [f for f, m in zip(const_names, stats_q["mismatch"][i]) if m] if stats_q["mismatch"].size else []
        if bad:
            row["constant_feature_mismatch"] = bad
        rows.append(row)

    from core.stats.tail_estimation import clopper_pearson
    interval = (list(clopper_pearson(model.fp_count, model.fp_tested, 0.6827)) if model.fp_tested else None)
    return {
        "method": DomainModel.METHOD,
        "features": feats,
        "n_training": model.n_training, "n_fit": model.n_fit, "n_held_out": model.n_held, "seed": seed,
        "holdout": model.holdout,
        "quantile": quantile, "per_statistic_level": model.level, "k": k,
        "thresholds": {"mahalanobis": model.thresholds["mahalanobis"], "knn_distance": model.thresholds["knn"],
                       "subspace_residual": model.thresholds["residual"]},
        "threshold_capped_at_held_out_max": model.capped,
        "estimated_false_positive_rate": model.estimated_false_positive_rate,
        "false_positive_rate_interval_68": interval,
        "false_positive_estimate": f"two-fold cross-fit on {model.fp_tested} held-out training points "
                                   "(Clopper-Pearson 68.27% interval)",
        "effective_dimension": model.white.dim,
        "dropped_directions": model.white.dropped,
        "constant_features": const_names,
        "categorical_features": categorical,
        "training_box": box, "box_strict": box_strict,
        "queries": rows, "counts": _counts(rows),
        "passed": all(r["status"] == "inside" for r in rows),
        "warnings": model.warnings(feats),
        "note": note,
    }


def _counts(rows):
    return {s: sum(r["status"] == s for r in rows) for s in ("inside", "sparse", "outside")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", help="input JSON (see above)")
    ap.add_argument("--quantile", type=float, default=0.99,
                    help="target in-distribution acceptance; about 1 - quantile of typical queries are flagged")
    ap.add_argument("--k", type=int, default=5, help="neighbour rank for the k-NN distance (default 5)")
    ap.add_argument("--holdout-fraction", type=float, default=0.2,
                    help="fraction of training points held out to calibrate the thresholds (default 0.2)")
    ap.add_argument("--seed", type=int, default=0, help="seed for the fit/held-out split (default 0)")
    ap.add_argument("--status", default="unvalidated", choices=STATUSES,
                    help="status label of the input data, echoed as status_label in the output (default unvalidated)")
    ap.add_argument("--box-strict", action="store_true",
                    help="also mark a query 'outside' when any single coordinate leaves the training box")
    args = ap.parse_args(argv)
    try:
        with open(args.path, encoding="utf-8") as fh:
            payload = json.load(fh)
        import numpy as np

        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):  # overflow is caught as exit 3
            rep = check(payload, args.quantile, args.k, args.holdout_fraction, args.seed, args.box_strict)
            rep["status_label"] = args.status
            rep["status"] = "passed" if rep["passed"] else "failed"
        try:
            text = json.dumps(rep, indent=1, allow_nan=False)
        except ValueError as exc:  # a non-finite number reached the report
            raise NumericalFailure(str(exc)) from exc
    except ImportError as exc:
        print(json.dumps({"status": "missing-dependency", "error": f"this check needs numpy and scipy: {exc}"}))
        return 3
    except NumericalFailure as exc:
        print(json.dumps({"status": "incomplete", "error": f"numerical failure: {exc}"}))
        return 3
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:  # malformed input is a JSON error
        print(json.dumps({"status": "rejected", "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    print(text)
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
