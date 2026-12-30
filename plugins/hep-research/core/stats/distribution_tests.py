"""Distribution tests: k-sample statistics (energy, MMD, kNN, Anderson-Darling, Kolmogorov-Smirnov) for weighted,
unbinned, multivariate events, their permutation and centered-bootstrap null distributions, and one-sample
goodness-of-fit statistics against a declared family (hep-statistics TST-1). Helper module, no CLI: the command line
is skills/hep-statistics/scripts/two_sample.py, which also checks the applicability conditions.

Statistics of k >= 2 samples with per-event weights w >= 0 (unweighted: w = 1). Each sample i is a normalized mass
vector m_i on the pooled events (m_i = w 1[event in i] / W_i), and every statistic is a function of these vectors:
  energy  sum over pairs i < j of (n_i n_j / N) (m_i - m_j)^T (-D) (m_i - m_j), D the Euclidean distance matrix of the
          pooled events; for k = 2, (m_a - m_b)^T (-D) (m_a - m_b) is the (weighted) energy distance
          2 E|X - Y| - E|X - X'| - E|Y - Y'| (Szekely and Rizzo; scipy.stats.energy_distance squared in 1D).
  mmd     the same sum with the Gaussian kernel matrix K = exp(-D^2 / (2 h^2)) in place of -D (the biased, V-statistic
          MMD^2 of Gretton et al. 2012); h is fixed before any resampling, from the pooled events without labels
          (median heuristic: the median pooled pairwise distance) or given, so it is permutation invariant.
  knn     Schilling (1986): the fraction of the k nearest pooled neighbours of each event that carry its own label,
          sum_e v_e (1/k) sum_r 1[l(nn_r(e)) = l(e)] with v_e = (n_i / N) w_e / W_i for e in sample i (1/N unweighted;
          neighbours from the pooled events; where the k-th neighbour distance is tied, the places left after the
          closer events are shared equally by every event at that distance, so the neighbour weights depend on the
          pooled distances only, never on the event order or the labels (the distances come from the coordinate
          differences of each pair, so coincident events are exactly 0 apart); without such ties this is the plain
          statistic); depends on the labels, so permutation only.
  ad      one dimension: sum_i n_i sum_t (F_i(t) - H(t))^2 h_t / (H(t) (1 - H(t))) over the distinct pooled values t
          with H(t) < 1, F_i the weighted ECDF of sample i, H = sum_i (n_i / N) F_i and h_t its jump; unweighted and
          without ties this is the k-sample Anderson-Darling statistic A2_kN of Scholz and Stephens (1987), for k = 2
          Pettitt's (1976).
  ks      one dimension: the largest over pairs of sup_t |F_i(t) - F_j(t)| (evaluated at the ends of tie groups).
Null distributions (p = (1 + #{T_b >= T_obs}) / (B + 1), never k/B; T_b >= T_obs up to a relative 1e-12, so ties
count as exceedances; for the permutation null of exchangeable pairs and for the parametric bootstrap of a pivotal
statistic this makes P(p <= alpha) <= alpha; the centered bootstrap is asymptotic, valid only in its validated range):
  permutation  the event labels are permuted with the (x, w) pairs; exact for exchangeable (x, w) pairs under H0.
  bootstrap    centered bootstrap of the null of equal weighted distributions: each sample's (x, w) pairs are
               resampled with replacement within the sample, and the statistic is evaluated on the centered masses
               m_i* - m_i (for ad the centered deviations, with H and its jumps fixed at the observed ones). It keeps
               each sample's own weight distribution and its correlation with x (data versus weighted simulation);
               it is asymptotic (bootstrap of the empirical process). Not for knn.
One-sample goodness of fit against a family (gaussian, exponential, uniform): the Kolmogorov-Smirnov D_n and the
Anderson-Darling A2_n, their parametric-bootstrap distribution (parameters refitted in every replicate when they were
fitted to the sample: the Lilliefors construction), and the maximum-likelihood fit. The exact Kolmogorov distribution
(scipy.stats.kstwo) holds only for parameters fixed independently of the sample; two_sample.py routes otherwise.

Requires NumPy (and SciPy for the family CDFs of the goodness-of-fit functions); imported inside the functions.
"""
from __future__ import annotations

import math

from core.stats.resample import common_grid

STATISTICS = ("energy", "mmd", "knn", "ad", "ks")
ONE_DIMENSIONAL = ("ad", "ks")
LABEL_STATISTICS = ("knn",)        # statistics of the labels, not of the mass vectors: permutation only
FAMILIES = ("gaussian", "exponential", "uniform")
FITTABLE = ("gaussian", "exponential")
GOF_STATISTICS = ("ks", "ad")
BATCH = 256                        # resamples evaluated per matrix product
TIE_RTOL = 1e-12
TIED_BLOCK_BYTES = 32e6             # kNN neighbour search and tied rows work in blocks of about this many bytes


class DistributionTestError(ValueError):
    """An input the tests cannot use."""


# ----------------------------------------------------------------------------- pooled data
class Pooled:
    """The pooled events of k samples: coordinates z (N x d), weights w, labels (0..k-1), sizes and weight totals."""

    def __init__(self, samples: list, weights: list | None = None, scale: str = "none"):
        import numpy as np
        if len(samples) < 2:
            raise DistributionTestError("give at least two samples")
        arrays = []
        for i, s in enumerate(samples):
            try:
                a = np.asarray(s, dtype=float)
            except (TypeError, ValueError):
                raise DistributionTestError(f"sample {i}: events must be numbers or equal-length coordinate lists") \
                    from None
            if a.ndim == 1:
                a = a[:, None]
            if a.ndim != 2 or a.shape[0] < 2 or not np.all(np.isfinite(a)):
                raise DistributionTestError(f"sample {i}: events must be a list of at least 2 finite numbers or "
                                            "equal-length coordinate lists")
            arrays.append(a)
        dims = {a.shape[1] for a in arrays}
        if len(dims) != 1:
            raise DistributionTestError(f"every sample needs the same number of coordinates; got {sorted(dims)}")
        ws = []
        for i, a in enumerate(arrays):
            if weights is None or weights[i] is None:
                ws.append(np.ones(a.shape[0]))
                continue
            wi = np.asarray(weights[i], dtype=float)
            if wi.shape != (a.shape[0],) or not np.all(np.isfinite(wi)):
                raise DistributionTestError(f"sample {i}: weights must be {a.shape[0]} finite numbers")
            ws.append(wi)
        self.k = len(arrays)
        self.sizes = [a.shape[0] for a in arrays]
        self.z = np.vstack(arrays)
        self.w = np.concatenate(ws)
        self.labels = np.concatenate([np.full(n, i) for i, n in enumerate(self.sizes)])
        self.n = self.z.shape[0]
        self.d = self.z.shape[1]
        self.weighted = [bool(weights is not None and weights[i] is not None) for i in range(self.k)]
        self.scale = scale
        self.raw, self.spread = self.z, np.ones(self.d)      # the coordinates as given, and their scale
        if scale == "pooled-std":
            sd = (self.z - self.z.min(axis=0)).std(axis=0)
            if np.any(sd <= 0):
                raise DistributionTestError("a coordinate takes one value in the pooled sample: it cannot be scaled")
            self.raw, self.z = self.z, (self.z - self.z.mean(axis=0)) / sd
            self.spread = sd
        elif scale != "none":
            raise DistributionTestError("scale is none or pooled-std")

    def distances(self):
        import numpy as np
        # distances come from place * measure: whole numbers of steps where a coordinate lies on a grid, so that ties
        # between distances survive an offset (resample.common_grid); else the coordinate itself, never shifted or scaled
        # before the differences are taken
        place, measure = self.raw.copy(), np.ones(self.d)
        for c in range(self.d):
            grid = common_grid(self.raw[:, c].tolist())
            if grid is not None:
                place[:, c], measure[c] = grid
                for b in range(c):       # steps that agree within the rounding are one step
                    error = 4.0 * np.finfo(float).eps * np.abs(self.raw[:, [b, c]]).max()
                    if abs(measure[b] - measure[c]) * place[:, c].max() <= error:
                        measure[c] = measure[b]
        return difference_distances(place, measure / self.spread)

    def negative_weights(self) -> int:
        return int((self.w < 0).sum())

    def totals(self):
        import numpy as np
        return np.array([self.w[self.labels == i].sum() for i in range(self.k)])

    def n_eff(self) -> list[float]:
        out = []
        for i in range(self.k):
            wi = self.w[self.labels == i]
            s2 = float((wi ** 2).sum())
            out.append(float(wi.sum()) ** 2 / s2 if s2 > 0 else 0.0)
        return out

    def constant_weights(self) -> bool:
        """Every sample's weights are equal within the sample (then the weighted ECDF is the unweighted one)."""
        import numpy as np
        return all(np.ptp(self.w[self.labels == i]) == 0 for i in range(self.k))

    def masses(self, labels):
        """Mass vectors for a batch of labelings: labels (N x B) -> list of k arrays (N x B), columns summing to 1."""
        import numpy as np
        out = []
        for i in range(self.k):
            wi = np.where(labels == i, self.w[:, None], 0.0)
            tot = wi.sum(axis=0)
            if np.any(tot <= 0):
                raise DistributionTestError(f"sample {i} has zero total weight in a resample")
            out.append(wi / tot)
        return out

    def observed_masses(self):
        return [m[:, 0] for m in self.masses(self.labels[:, None])]


def difference_distances(z, measure=None):
    """Euclidean distances from the coordinate differences, pair by pair: each entry depends only on the two events
    (unlike the Gram form |x|^2 + |y|^2 - 2 x.y, whose rounding depends on the matrix position and which loses the
    distances of data far from zero), so coincident events are exactly 0 apart and the matrix is exactly
    permutation-equivariant."""
    import numpy as np
    n = z.shape[0]
    unit = np.ones(z.shape[1]) if measure is None else measure
    d2, diff = np.zeros((n, n)), np.empty((n, n))
    for k in range(z.shape[1]):
        np.subtract.outer(z[:, k], z[:, k], out=diff)
        diff *= unit[k]
        np.multiply(diff, diff, out=diff)
        d2 += diff
    del diff
    return np.sqrt(d2, out=d2)


def median_bandwidth(dist) -> float:
    """Median of the pooled pairwise distances (i < j): the label-free median heuristic."""
    import numpy as np
    iu = np.triu_indices(dist.shape[0], 1)
    h = float(np.median(dist[iu]))
    if not h > 0:
        raise DistributionTestError("the median pooled pairwise distance is zero: give --bandwidth")
    return h


# ----------------------------------------------------------------------------- statistics
class Statistic:
    """A k-sample statistic prepared once from the pooled events (distance or kernel matrix, sort order, neighbours);
    value(masses) evaluates a batch of mass vectors (list of k arrays N x B) and returns B values."""

    def __init__(self, name: str, pooled: Pooled, *, bandwidth=None, neighbours: int | None = None):
        import numpy as np
        if name not in STATISTICS:
            raise DistributionTestError(f"statistic must be one of {', '.join(STATISTICS)}")
        if name in ONE_DIMENSIONAL and pooled.d != 1:
            raise DistributionTestError(f"{name} is one-dimensional; for {pooled.d} coordinates use energy, mmd or knn")
        self.name, self.pooled = name, pooled
        n, k = pooled.n, pooled.k
        sizes = np.array(pooled.sizes, dtype=float)
        self.pair_factor = {(i, j): sizes[i] * sizes[j] / n for i in range(k) for j in range(i + 1, k)}
        self.info: dict = {}
        self.unit = 1.0          # the size of the statistic, for the tie tolerance of _hits
        if name in ("energy", "mmd", "knn"):
            dist = pooled.distances()
        if name == "energy":
            self.matrix = -dist
            if pooled.scale == "none":      # the statistic is a distance, in the unit of the data
                self.unit = float(dist.mean())
        elif name == "mmd":
            if bandwidth is None or bandwidth == "median":
                h, rule = median_bandwidth(dist), "median heuristic: median pooled pairwise distance (label-free)"
            else:
                h, rule = float(bandwidth), "given"
                if not (math.isfinite(h) and h > 0):
                    raise DistributionTestError("bandwidth must be a positive number or median")
            self.matrix = np.exp(-dist ** 2 / (2.0 * h * h))
            self.info.update(bandwidth=h, bandwidth_rule=rule)
        elif name == "knn":
            kk = 5 if neighbours is None else neighbours
            if isinstance(kk, bool) or not isinstance(kk, int) or not 1 <= kk < n:
                raise DistributionTestError(f"neighbours must be an integer in [1, {n - 1}]")
            np.fill_diagonal(dist, np.inf)  # an event is not its own neighbour
            self.nn, self.nn_tied = self._neighbours(dist, kk)
            del dist
            self.info.update(neighbours=kk, events_with_tied_kth_neighbour=0 if self.nn_tied is None
                             else int(self.nn_tied[2].size))
        else:
            x = pooled.z[:, 0]
            self.order = np.argsort(x, kind="stable")
            xs = x[self.order]
            ends = np.flatnonzero(np.r_[xs[1:] != xs[:-1], True])
            self.ends = ends
            self.lam = np.array(pooled.sizes, dtype=float) / n
            obs = [np.cumsum(m[self.order])[ends] for m in pooled.observed_masses()]
            self.reference = self._ad_weight(sum(self.lam[i] * obs[i] for i in range(k)))  # for centered masses
            self.info.update(distinct_values=int(ends.size))

    @staticmethod
    def _neighbours(big, kk):
        """Label-free neighbours from the pooled distances big (diagonal infinite), row block by row block (memory
        O(N^2) for the matrix only). For each event, r is its k-th neighbour distance; the candidates are the events
        at distance <= r (equal up to the relative TIE_RTOL, distance 0 included). With exactly k candidates the
        neighbours are unambiguous (index N x k; their order is immaterial). With more (a tie at r, B1 of the TST-1
        review), the events closer than r count 1 each and the k - (their number) remaining places are shared
        equally by all events at distance r: tied = (index R x m, place weights R x m summing to k per row, the R
        rows), None without such rows. Nothing depends on the event order or the labels."""
        import numpy as np
        n = big.shape[0]
        nn = np.empty((n, kk), dtype=np.intp)
        extra = []
        block = max(1, int(TIED_BLOCK_BYTES // (8 * n)))
        for lo in range(0, n, block):
            sub = big[lo:lo + block]
            r = np.partition(sub, kk - 1, axis=1)[:, kk - 1:kk]
            eps = TIE_RTOL * r
            inside = sub < r - eps
            cand = inside | (np.abs(sub - r) <= eps)
            for i in range(sub.shape[0]):
                idx = np.flatnonzero(cand[i])
                nn[lo + i] = idx[:kk]
                if idx.size > kk:
                    closer = inside[i, idx]
                    share = (kk - closer.sum()) / (idx.size - closer.sum())   # places per boundary event
                    extra.append((lo + i, idx, np.where(closer, 1.0, share)))
        if not extra:
            return nn, None
        m = max(e[1].size for e in extra)
        index = np.zeros((len(extra), m), dtype=np.intp)
        weight = np.zeros((len(extra), m))
        for j, (_, idx, w) in enumerate(extra):
            index[j, :idx.size], weight[j, :idx.size] = idx, w
        return nn, (index, weight, np.array([e[0] for e in extra], dtype=np.intp))

    @staticmethod
    def _ad_weight(mix):
        """h_t / (H_t (1 - H_t)) of the pooled CDF H = sum_i (n_i / N) F_i at the tie-group ends (0 where H is 0 or 1)."""
        import numpy as np
        jump = np.diff(np.concatenate([np.zeros((1,) + mix.shape[1:]), mix]), axis=0)
        denom = mix * (1.0 - mix)
        inner = (mix < 1.0 - 1e-12) & (denom > 0)
        return np.where(inner, jump / np.where(inner, denom, 1.0), 0.0)

    def value(self, masses, centered: bool = False):
        """centered: the masses are the centered bootstrap masses m_i* - m_i (ad then uses the observed pooled CDF)."""
        import numpy as np
        k = self.pooled.k
        if self.name in ("energy", "mmd"):
            prod = [self.matrix @ m for m in masses]
            out = 0.0
            for (i, j), c in self.pair_factor.items():
                diff = masses[i] - masses[j]
                out = out + c * (diff * (prod[i] - prod[j])).sum(axis=0)
            return np.atleast_1d(out)
        if self.name == "ks":
            cdf = [np.cumsum(m[self.order], axis=0)[self.ends] for m in masses]
            best = None
            for i in range(k):
                for j in range(i + 1, k):
                    v = np.abs(cdf[i] - cdf[j]).max(axis=0)
                    best = v if best is None else np.maximum(best, v)
            return best
        if self.name == "ad":
            cdf = [np.cumsum(m[self.order], axis=0)[self.ends] for m in masses]
            mix = sum(self.lam[i] * cdf[i] for i in range(k))
            weight = self.reference[:, None] if centered else self._ad_weight(mix)
            out = 0.0
            for i in range(k):
                out = out + self.pooled.sizes[i] * (((cdf[i] - mix) ** 2) * weight).sum(axis=0)
            return np.atleast_1d(out)
        raise DistributionTestError("knn is a statistic of the labels: use label_value")

    def label_value(self, labels):
        """knn: labels (N x B) -> B values. Event e weighs (n_i / N) w_e / W_i (i its sample in that labelling): 1/N
        for unweighted events (Schilling's statistic), and a common weight factor of a sample changes nothing."""
        import numpy as np
        p = self.pooled
        same = (labels[self.nn] == labels[:, None, :]).mean(axis=1)  # N x B
        if self.nn_tied is not None:  # rows with a tied k-th distance: the label-free shared places
            index, weight, rows = self.nn_tied
            step = max(1, int(TIED_BLOCK_BYTES // (9 * index.shape[1] * labels.shape[1])))  # bool + float64 per entry
            for lo in range(0, rows.size, step):
                sl = slice(lo, lo + step)
                eq = labels[index[sl]] == labels[rows[sl]][:, None, :]
                same[rows[sl]] = (weight[sl][:, :, None] * eq).sum(axis=1) / self.nn.shape[1]
        out = np.zeros(labels.shape[1])
        for i in range(p.k):
            wi = np.where(labels == i, p.w[:, None], 0.0)
            out += (p.sizes[i] / p.n) * (wi * same).sum(axis=0) / wi.sum(axis=0)
        return out

    def observed(self) -> float:
        p = self.pooled
        if self.name == "knn":
            return float(self.label_value(p.labels[:, None])[0])
        return float(self.value([m[:, None] for m in p.observed_masses()])[0])


def _hits(values, t_obs: float, unit: float = 1.0) -> int:
    """Values at or above t_obs; equal within TIE_RTOL of the larger of |t_obs| and `unit`, the size of the statistic."""
    import numpy as np
    eps = TIE_RTOL * max(unit, abs(t_obs))
    return int((np.asarray(values) >= t_obs - eps).sum())


def _batches(resamples: int):
    done = 0
    while done < resamples:
        b = min(BATCH, resamples - done)
        yield b
        done += b


def permutation_null(stat: Statistic, resamples: int, rng) -> dict:
    """Permutation p-value: labels permuted with the (x, w) pairs; rng is a numpy Generator."""
    import numpy as np
    p = stat.pooled
    t_obs = stat.observed()
    hits = 0
    for b in _batches(resamples):
        labels = np.stack([rng.permutation(p.labels) for _ in range(b)], axis=1)
        vals = stat.label_value(labels) if stat.name == "knn" else stat.value(p.masses(labels))
        hits += _hits(vals, t_obs, stat.unit)
    return _p_value(t_obs, hits, resamples)


def bootstrap_null(stat: Statistic, resamples: int, rng) -> dict:
    """Centered bootstrap p-value under the null of equal weighted distributions (each sample's (x, w) pairs
    resampled within the sample; the statistic of the centered masses m_i* - m_i)."""
    import numpy as np
    if stat.name in LABEL_STATISTICS:
        raise DistributionTestError("knn is calibrated by permutation only")
    p = stat.pooled
    t_obs = stat.observed()
    observed = p.observed_masses()
    index = [np.flatnonzero(p.labels == i) for i in range(p.k)]
    hits = 0
    for b in _batches(resamples):
        centered = []
        for i in range(p.k):
            idx = index[i]
            counts = rng.multinomial(idx.size, np.full(idx.size, 1.0 / idx.size), size=b).T  # n_i x B
            mass = np.zeros((p.n, b))
            mass[idx] = counts * p.w[idx][:, None]
            tot = mass.sum(axis=0)
            if np.any(tot <= 0):
                raise DistributionTestError(f"a bootstrap resample of sample {i} has zero total weight")
            centered.append(mass / tot - observed[i][:, None])
        hits += _hits(stat.value(centered, centered=True), t_obs, stat.unit)
    return _p_value(t_obs, hits, resamples)


def _p_value(t_obs: float, hits: int, resamples: int) -> dict:
    return {"statistic_observed": t_obs, "p_value": (1 + hits) / (resamples + 1), "resamples": resamples,
            "exceedances": hits, "smallest_reportable_p": 1.0 / (resamples + 1),
            "p_value_rule": "(1 + #{T_b >= T_obs}) / (B + 1)"}


# ----------------------------------------------------------------------------- one-sample goodness of fit
def family_parameters(family: str, params: dict) -> dict:
    """Validate the parameters of a family: gaussian {mu, sigma > 0}, exponential {rate > 0}, uniform {low < high}."""
    need = {"gaussian": ("mu", "sigma"), "exponential": ("rate",), "uniform": ("low", "high")}
    if family not in need:
        raise DistributionTestError(f"family must be one of {', '.join(FAMILIES)}")
    if not isinstance(params, dict) or set(params) != set(need[family]):
        raise DistributionTestError(f"{family} parameters are exactly {', '.join(need[family])}")
    out = {}
    for k in need[family]:
        v = params[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise DistributionTestError(f"parameter {k} must be a finite number")
        out[k] = float(v)
    if family == "gaussian" and not out["sigma"] > 0:
        raise DistributionTestError("sigma must be positive")
    if family == "exponential" and not out["rate"] > 0:
        raise DistributionTestError("rate must be positive")
    if family == "uniform" and not out["low"] < out["high"]:
        raise DistributionTestError("low must be below high")
    return out


def fit_family(family: str, x):
    """Maximum-likelihood parameters for rows of x (array n or B x n): gaussian (mean, sd with divisor n),
    exponential (1 / mean). Returns a dict of arrays (or floats for one sample)."""
    import numpy as np
    a = np.asarray(x, dtype=float)
    if family == "gaussian":
        return {"mu": a.mean(axis=-1), "sigma": a.std(axis=-1)}
    if family == "exponential":
        return {"rate": 1.0 / a.mean(axis=-1)}
    raise DistributionTestError(f"parameters of {family} are not fitted (give them; fitted uniform endpoints sit "
                                "on the sample extremes)")


def family_cdf(family: str, params: dict, x):
    """CDF and survival function (for the AD tail terms) of the family at x (arrays broadcast with the parameters)."""
    import numpy as np
    from scipy import special
    if family == "gaussian":
        mu = np.asarray(params["mu"])[..., None] if np.ndim(params["mu"]) else params["mu"]
        sg = np.asarray(params["sigma"])[..., None] if np.ndim(params["sigma"]) else params["sigma"]
        u = (x - mu) / sg
        return special.ndtr(u), special.ndtr(-u)
    if family == "exponential":
        r = np.asarray(params["rate"])[..., None] if np.ndim(params["rate"]) else params["rate"]
        t = np.maximum(x, 0.0) * r
        return -np.expm1(-t), np.exp(-t)
    lo, hi = params["low"], params["high"]
    c = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    return c, 1.0 - c


def gof_statistic(name: str, family: str, params: dict, x):
    """KS D_n or AD A2_n of each row of x (n, or B x n) against the family with params (scalars or per-row arrays).
    A2_n is infinite when a value lies where the model CDF is 0 or 1."""
    import numpy as np
    xs = np.sort(np.asarray(x, dtype=float), axis=-1)
    n = xs.shape[-1]
    cdf, sf = family_cdf(family, params, xs)
    i = np.arange(1, n + 1)
    if name == "ks":
        return np.maximum((i / n - cdf).max(axis=-1), (cdf - (i - 1) / n).max(axis=-1))
    if name == "ad":
        with np.errstate(divide="ignore"):
            terms = (2 * i - 1) * (np.log(cdf) + np.log(sf[..., ::-1]))
        return -n - terms.sum(axis=-1) / n
    raise DistributionTestError(f"goodness-of-fit statistic must be one of {', '.join(GOF_STATISTICS)}")


def draw_family(family: str, params: dict, shape, rng):
    if family == "gaussian":
        return rng.normal(params["mu"], params["sigma"], size=shape)
    if family == "exponential":
        return rng.exponential(1.0 / params["rate"], size=shape)
    return rng.uniform(params["low"], params["high"], size=shape)


def kolmogorov_p(d: float, n: int) -> float:
    """Exact P(D_n >= d) for a continuous, fully specified model (scipy.stats.kstwo)."""
    from scipy import stats
    return float(stats.kstwo.sf(d, n))


def parametric_bootstrap(name: str, family: str, params: dict, x, refit: bool, resamples: int, rng) -> dict:
    """p-value of the GoF statistic by the parametric bootstrap: B samples of size n from the model with params; with
    refit the parameters are refitted to each replicate (the null distribution with fitted parameters, Lilliefors)."""
    import numpy as np
    x = np.asarray(x, dtype=float)
    n = x.size
    t_obs = float(gof_statistic(name, family, params, x))
    hits = 0
    for b in _batches(resamples):
        rep = draw_family(family, params, (b, n), rng)
        par = fit_family(family, rep) if refit else params
        vals = gof_statistic(name, family, par, rep)
        if math.isinf(t_obs):
            hits += int(np.isinf(vals).sum())
        else:
            hits += _hits(vals, t_obs)
    return _p_value(t_obs, hits, resamples)
