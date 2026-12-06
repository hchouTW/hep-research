"""The toy detector of Part B section 15.1 and the small chains the tests declare: a pure-Python (NumPy, SciPy) chain
simulator over a stage graph, with the evaluator interface of section 7.1.

Every node kernel draws from its own stored uniform streams (inverse-CDF sampling), so a re-evaluation with the same
seed uses common random numbers (section 6.6) and a resample with a new seed is independent. Density kernels give the
log density used by reweighting (section 3.6, 6.1); deterministic kernels are rerun from stored inputs; black-box
kernels are only resimulated. Everything here is `synthetic`: values from this module serve tests and design studies
only, never validation data (section 10.2)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import special, stats

from core.simcal import evaluator, reweight

STATUS = ["synthetic"]


# ------------------------------------------------------------------ kernels
class Kernel:
    """A node kernel. kind: density | deterministic | black-box. `params` are the parameter names it reads;
    `density_params` those that act entirely through its density (section 6.1 item 3); `n_u` its uniform streams per
    event; `filtered` marks generation-time filtering (zero suppression: missing support, section 6.1)."""
    kind = "density"
    outputs: tuple = ()
    params: tuple = ()
    density_params: tuple = ()
    n_u = 1
    filtered = False

    def sample(self, par: dict, p: dict, u: np.ndarray, run: Run) -> dict:
        raise NotImplementedError

    def logpdf(self, out: dict, par: dict, p: dict, run: Run) -> np.ndarray:
        raise NotImplementedError(f"{type(self).__name__} has no density")

    def support(self, par: dict, p: dict, run: Run) -> dict | None:
        """{output: (lo, hi)} per event, or None when unbounded / not restricted by the parameters."""
        return None


def _norm(u):
    return special.ndtri(np.clip(u, 1e-300, 1 - 1e-16))


# ------------------------------------------------------------------ guarded exact inverse CDFs
# The two discrete inverse CDFs of the toy chain, poisson.ppf (`_poisson_ppf`, with its 1e-300 floor of mu) and
# binom.ppf (`Binomial.sample`), dominate the bootstrap V_data. Every ChainEvaluator reaches them (MC predictions,
# generated data, the bootstrap, validation and closure runs, the registered toy evaluators). The fast path below gives
# the same value as scipy's ppf, element by element, on a tested (scipy version, machine) pair, or scipy is called.
#
# Version gate. The fast path runs only when (scipy.__version__, platform.machine()) is in PPF_FAST_PAIRS, a pair the
# adversarial test (test_simcal_toy_ppf of the development test suite, source repository only) passed on and whose
# run is recorded in the development record simcal-performance.md. The list started empty; for any pair not in it, every
# call is the plain scipy call. The in-process test hook (PPF_TEST_HOOK, a PpfTestHook; never an environment variable
# or a plan field) force-enables the path whatever the version, injects a wrong candidate and counts the accepted and
# recomputed elements.
#
# Candidate. A Cornish-Fisher quantile k0 = ceil(m + s z + g (z^2 - 1)/6 - 1/2), z = ndtri(u) (m, s, g the mean,
# standard deviation and skewness term), then moved by one step while the CDF values at k - 1 and k say it is wrong
# (u <= F(k - 1): down; u > F(k): up), at most PPF_MAX_STEPS rounds, reusing each CDF value it has computed.
#
# Guard (spec WP4 item 3). F is the CDF that the pinned ppf uses, called through its public scipy function:
# scipy.stats.poisson.cdf (special.pdtr) and scipy.stats.binom.cdf (scipy.special._ufuncs._binom_cdf, Boost
# boost::math::cdf(binomial_distribution<double, StatsPolicy>), not special.bdtr). The element is recomputed with
# scipy's ppf when
#   - not F(k - 1) < u <= F(k)                                   (the candidate is wrong),
#   - |u - F(k - 1)| <= 1e-6 F(k - 1) or |u - F(k)| <= 1e-6 F(k) (u within a relative 1e-6 of a CDF value),
#   - F(k - 1) < 1e-12 or 1 - F(k) < 1e-12                       (tails; every k = 0, since F(-1) = 0),
#   - u <= 0 or u not finite,
#   - an argument is invalid or not finite (binom: n not integral, p outside [0, 1]; NaN anywhere: binom._argcheck),
#   - mu outside [1e-300, 1e4] or n outside [0, 1e6] (the tested range).
# Recomputed elements are passed to scipy's ppf as a sub-array; both ppfs are element-wise, so an element's value does
# not depend on the others.
#
# Argument (spec WP4 item 5; the scipy 1.16.1 source, the capture environment's pin). Outside the band, scipy's ppf
# equals the smallest k with F(k) >= u. Identity is demonstrated by the adversarial test, not proven by this argument.
#   rv_discrete.ppf passes 0 < u < 1 with valid arguments to _ppf (u = 0 gives a - 1, u = 1 gives b, invalid
#   arguments NaN: all recomputed here) and returns its value as float.
#   poisson._ppf(q, mu): vals = ceil(pdtrik(q, mu)); vals1 = max(vals - 1, 0); return vals1 if pdtr(vals1, mu) >= q
#   else vals. It returns the smallest k with pdtr(k) >= q exactly when ceil(pdtrik) is k or k + 1. pdtrik is
#   cdflib's cdfpoi (which = 2): a dinvr/dzror search for the real x with cumpoi(x, mu) = q (the complementary form,
#   with q' = 1 - q exact, when q > 1/2), relative tolerance 1e-10 in x, and 0 for mu < 0.01 with q < 0.975. cumpoi is
#   continuous and increasing in x and agrees with pdtr at integers far inside the 1e-6 band, so for
#   F(k - 1)(1 + 1e-6) < u < F(k)(1 - 1e-6) the root lies inside (k - 1, k), farther from k - 1 than the search
#   tolerance: ceil gives k (or k + 1 at worst), and the pdtr check returns k. The tails below 1e-12, where the
#   relative agreement of cdflib's cumpoi and cephes' pdtr is not established, are recomputed.
#   binom._ppf is scu._binom_ppf, boost::math::quantile(binomial_distribution<double, StatsPolicy>, q) with the
#   integer_round_up discrete-quantile policy: q <= pdf(0) or q <= (1 - p)^n give 0, p = 1 gives n (k = 0 and
#   1 - F(n) = 0 are recomputed here); otherwise inverse_discrete_quantile brackets the root of cdf(x) - q in real x
#   (a unit-step linear search from integers below 10, else additive then multiplicative steps) and TOMS748 runs with
#   the equal_ceil tolerance, so the bracket ends with ceil(a) = ceil(b) and computed signs f(a) < 0 < f(b); the
#   continuous cdf is increasing, and outside the band its values at k - 1 and k are below and above q, so the bracket
#   lies in (k - 1, k] and its ceiling is k. round_to_ceil then takes floor(x) only if cdf(floor(x)) == q exactly
#   (F(k - 1) != q outside the band), else ceil(x) = k, and steps up only while cdf(k + 1) <= q (F(k + 1) >= F(k) > q).
#   The CDF the quantile evaluates is the same Boost cdf as binom.cdf (scu._binom_cdf, the same distribution type and
#   policy), so its smallest k with F(k) >= q is the guard's.
#
# Parallelism (spec WP4 item 6). HEP_SIMCAL_PPF_WORKERS (default 1) > 1 splits an array of at least PPF_WORKER_MIN
# elements into contiguous slices computed in worker processes and reassembled in order; smaller arrays stay in the
# process. One pool per process (spawn start method: no reliance on fork), at most len(os.sched_getaffinity(0))
# workers. The parent decides once per call whether the fast path applies and sends that decision (and the hook's
# injected shift) with each slice; workers never read the gate or the hook, and return their counts with their slices.
# (scipy.__version__, platform.machine()) pairs whose adversarial run (full tier) is recorded in simcal-performance.md
PPF_FAST_PAIRS: frozenset = frozenset({("1.16.1", "x86_64"), ("1.17.1", "x86_64")})
PPF_TEST_HOOK = None                         # test-only: a PpfTestHook (in-process module attribute)
PPF_WORKERS_ENV = "HEP_SIMCAL_PPF_WORKERS"
PPF_WORKER_MIN = 100_000                     # arrays below this many elements are never split
PPF_MAX_STEPS = 64                           # candidate refinement rounds; unconverged elements are recomputed
PPF_REL_BAND = 1e-6
PPF_TAIL = 1e-12
PPF_MU_RANGE = (1e-300, 1e4)
PPF_N_RANGE = (0.0, 1e6)
_PPF_POOL: dict = {}                         # {"pool", "workers", "pid"}: the process's worker pool


@dataclass
class PpfTestHook:
    """Test-only switch of the guarded inverse CDFs (set toy.PPF_TEST_HOOK). force: run the fast path whatever the
    version gate says (False: the gate decides); shift: added to every candidate before the guard (a deliberately wrong
    candidate); accepted / recomputed: element counts per kind ("poisson", "binom"); slices: one record per computed
    slice {kind, n, fast, accepted, recomputed, pid}, workers' slices included."""
    force: bool = True
    shift: int = 0
    accepted: dict = field(default_factory=lambda: {"poisson": 0, "binom": 0})
    recomputed: dict = field(default_factory=lambda: {"poisson": 0, "binom": 0})
    slices: list = field(default_factory=list)


def ppf_fast_listed() -> bool:
    """Whether this interpreter's (scipy version, machine) pair is in PPF_FAST_PAIRS."""
    import platform
    import scipy
    return (scipy.__version__, platform.machine()) in PPF_FAST_PAIRS


def ppf_workers() -> int:
    """HEP_SIMCAL_PPF_WORKERS (default 1), capped by the CPUs this process may run on."""
    import os
    raw = os.environ.get(PPF_WORKERS_ENV, "1").strip() or "1"
    try:
        want = int(raw)
    except ValueError:
        raise ValueError(f"{PPF_WORKERS_ENV} must be a positive integer, got {raw!r}") from None
    if want < 1:
        raise ValueError(f"{PPF_WORKERS_ENV} must be a positive integer, got {raw!r}")
    try:
        cap = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):         # macOS, Windows: no affinity call
        cap = os.cpu_count() or 1
    return max(1, min(want, cap))


def _ppf_cdf(kind, k, args):
    return stats.poisson.cdf(k, *args) if kind == "poisson" else stats.binom.cdf(k, *args)


def _ppf_scipy(kind, u, args):
    return (stats.poisson.ppf(u, *args) if kind == "poisson" else stats.binom.ppf(u, *args)).astype(float)


def _ppf_eligible(kind, u, args):
    """Elements the candidate may serve: 0 < u < 1 finite, valid finite arguments within the tested range."""
    ok = np.isfinite(u) & (u > 0) & (u < 1)
    if kind == "poisson":
        mu = args[0]
        return ok & np.isfinite(mu) & (mu >= PPF_MU_RANGE[0]) & (mu <= PPF_MU_RANGE[1])
    n, p = args
    return (ok & np.isfinite(n) & (n >= PPF_N_RANGE[0]) & (n <= PPF_N_RANGE[1]) & (n == np.floor(n))
            & np.isfinite(p) & (p >= 0) & (p <= 1))


def _ppf_candidate(kind, u, args):
    """The Cornish-Fisher candidate, refined by unit steps: (k, F(k - 1), F(k)); an unconverged element keeps a k that
    the guard rejects."""
    z = special.ndtri(u)
    if kind == "poisson":
        mu = args[0]
        x, hi = mu + np.sqrt(mu) * z + (z * z - 1.0) / 6.0, np.inf
    else:
        n, p = args
        x, hi = n * p + np.sqrt(n * p * (1.0 - p)) * z + (1.0 - 2.0 * p) * (z * z - 1.0) / 6.0, n
    k = np.clip(np.ceil(x - 0.5), 0.0, hi)
    k = np.where(np.isfinite(k), k, 0.0)
    f_lo, f_hi = _ppf_cdf(kind, k - 1.0, args), _ppf_cdf(kind, k, args)
    todo = np.flatnonzero(~((f_lo < u) & (u <= f_hi)))
    for _ in range(PPF_MAX_STEPS):
        if todo.size == 0:
            break
        uu, lo, hi = u[todo], f_lo[todo], f_hi[todo]
        up = uu > hi
        move = up | (uu <= lo)
        todo, up, uu, lo, hi = todo[move], up[move], uu[move], lo[move], hi[move]
        if todo.size == 0:
            break
        k_new = k[todo] + np.where(up, 1.0, -1.0)
        f_new = _ppf_cdf(kind, np.where(up, k_new, k_new - 1.0), tuple(a[todo] for a in args))  # the one unknown value
        lo, hi = np.where(up, hi, f_new), np.where(up, f_new, lo)
        k[todo], f_lo[todo], f_hi[todo] = k_new, lo, hi
        todo = todo[~((lo < uu) & (uu <= hi))]
    return k, f_lo, f_hi


def ppf_guard(u, f_lo, f_hi):
    """The guard of the candidate k, element-wise, given F(k - 1) and F(k): True where k is accepted."""
    inside = (f_lo < u) & (u <= f_hi)
    band = (np.abs(u - f_lo) <= PPF_REL_BAND * f_lo) | (np.abs(u - f_hi) <= PPF_REL_BAND * f_hi)
    tail = (f_lo < PPF_TAIL) | (1.0 - f_hi < PPF_TAIL)
    return inside & ~band & ~tail


def _ppf_slice(kind, fast, shift, u, args):
    """One flat slice: (values, accepted, recomputed, pid). fast and shift are the parent's decision."""
    import os
    if not fast:
        return _ppf_scipy(kind, u, args), 0, 0, os.getpid()
    out = np.empty(u.shape, float)
    accepted = np.zeros(u.shape, bool)
    idx = np.flatnonzero(_ppf_eligible(kind, u, args))
    if idx.size:
        ue, ae = u[idx], tuple(a[idx] for a in args)
        k, f_lo, f_hi = _ppf_candidate(kind, ue, ae)
        if shift:                                             # test hook: a deliberately wrong candidate
            k = k + float(shift)
            f_lo, f_hi = _ppf_cdf(kind, k - 1.0, ae), _ppf_cdf(kind, k, ae)
        good = ppf_guard(ue, f_lo, f_hi)
        out[idx[good]] = k[good]
        accepted[idx[good]] = True
    rec = np.flatnonzero(~accepted)
    if rec.size:
        out[rec] = _ppf_scipy(kind, u[rec], tuple(a[rec] for a in args))
    return out, int(accepted.sum()), int(rec.size), os.getpid()


def _ppf_pool(workers: int):
    """The process's worker pool (spawn), recreated only for a new worker count or in a forked child."""
    import multiprocessing
    import os
    from concurrent.futures import ProcessPoolExecutor
    st = _PPF_POOL
    if st.get("pid") != os.getpid() or st.get("workers") != workers:
        if st.get("pid") == os.getpid() and st.get("pool") is not None:
            st["pool"].shutdown(wait=True)
        st.clear()
        st.update(pool=ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")), workers=workers,
                  pid=os.getpid())
    return st["pool"]


def _discrete_ppf(kind, u, args, plain):
    """scipy's ppf of `kind` ("poisson": args (mu,), "binom": (n, p)), element-wise: plain() (the scipy call) unless
    the fast path is on or the array is split across workers."""
    import os
    hook = PPF_TEST_HOOK
    fast = bool(hook is not None and hook.force) or ppf_fast_listed()
    size = np.broadcast(u, *args).size
    workers = ppf_workers() if size >= PPF_WORKER_MIN else 1
    if not fast and workers == 1:
        return plain()
    arrays = np.broadcast_arrays(np.asarray(u, float), *(np.asarray(a, float) for a in args))
    shape = arrays[0].shape
    flat = [np.ascontiguousarray(a).ravel() for a in arrays]
    shift = int(hook.shift) if hook is not None else 0
    if workers == 1:
        parts = [_ppf_slice(kind, fast, shift, flat[0], tuple(flat[1:]))]
    else:
        edges = np.linspace(0, flat[0].size, workers + 1).astype(int)
        try:
            pool = _ppf_pool(workers)
            futures = [pool.submit(_ppf_slice, kind, fast, shift, flat[0][a:b], tuple(x[a:b] for x in flat[1:]))
                       for a, b in zip(edges[:-1], edges[1:])]
            parts = [f.result() for f in futures]
        except Exception:
            _PPF_POOL.clear()                                 # a broken pool is not reused; the error propagates
            raise
    out = np.concatenate([q[0] for q in parts]).reshape(shape)
    if hook is not None:
        for q in parts:
            hook.accepted[kind] += q[1]
            hook.recomputed[kind] += q[2]
            hook.slices.append({"kind": kind, "n": len(q[0]), "fast": fast, "accepted": q[1], "recomputed": q[2],
                                "pid": q[3], "parent": os.getpid()})
    return out


def _poisson_ppf(u, mu):
    return _discrete_ppf("poisson", u, (np.maximum(mu, 1e-300),),
                         lambda: stats.poisson.ppf(u, np.maximum(mu, 1e-300)).astype(float))


def _binom_ppf(u, n, p):
    return _discrete_ppf("binom", u, (n, p), lambda: stats.binom.ppf(u, n, p).astype(float))


class Normal(Kernel):
    """x ~ N(loc, scale^2), loc = p[loc] (+ parent value), scale = p[scale] (x |loc| when relative)."""

    def __init__(self, out="x", loc=None, scale="sigma", parent=None, relative=False, const_loc=0.0):
        self.out, self.loc, self.scale, self.parent, self.relative, self.const_loc = out, loc, scale, parent, \
            relative, const_loc
        self.outputs = (out,)
        self.params = tuple(x for x in (loc, scale) if x)
        self.density_params = self.params

    def _loc_scale(self, par, p, n):
        loc = np.full(n, self.const_loc) + (p[self.loc] if self.loc else 0.0)
        if self.parent:
            loc = loc + par[self.parent]
        scale = p[self.scale] * (np.abs(loc) if self.relative else 1.0)
        return loc, scale

    def sample(self, par, p, u, run):
        loc, scale = self._loc_scale(par, p, u.shape[1])
        return {self.out: loc + scale * _norm(u[0])}

    def logpdf(self, out, par, p, run):
        loc, scale = self._loc_scale(par, p, len(out[self.out]))
        return stats.norm.logpdf(out[self.out], loc, scale)


class Uniform(Kernel):
    """x ~ U(p[lo], p[lo] + width): the U(theta, theta + 1) of the section 15.3.1 support test."""

    def __init__(self, out="x", lo="theta", width=1.0):
        self.out, self.lo, self.width = out, lo, width
        self.outputs, self.params, self.density_params = (out,), (lo,), (lo,)

    def sample(self, par, p, u, run):
        return {self.out: p[self.lo] + self.width * u[0]}

    def logpdf(self, out, par, p, run):
        x = out[self.out]
        inside = (x >= p[self.lo]) & (x <= p[self.lo] + self.width)
        return np.where(inside, -math.log(self.width), -np.inf)

    def support(self, par, p, run):
        n = run.n
        return {self.out: (np.full(n, p[self.lo]), np.full(n, p[self.lo] + self.width))}


class Poisson(Kernel):
    """n ~ Poisson(rate x parent) sampled, optionally with excess variance (Fano factor > 1: a negative binomial with
    the same mean, the "implementation includes ENF" of section 15.3.1). The density used for reweighting is the
    registered one (plan kernels[node].registration.density: poisson | negative-binomial | normal)."""

    def __init__(self, out="n", rate="rate", parent=None, fano=1.0, registered="poisson"):
        self.out, self.rate, self.parent, self.fano, self.registered = out, rate, parent, fano, registered
        self.outputs, self.params, self.density_params = (out,), (rate,), (rate,)

    def _mu(self, par, p, n):
        base = par[self.parent] if self.parent else np.ones(n)
        return p[self.rate] * base

    def sample(self, par, p, u, run):
        mu = self._mu(par, p, u.shape[1])
        if self.fano > 1.0:                                   # negative binomial, mean mu, variance fano * mu
            prob = 1.0 / self.fano
            r = mu * prob / (1.0 - prob)
            return {self.out: stats.nbinom.ppf(u[0], np.maximum(r, 1e-300), prob).astype(float)}
        return {self.out: _poisson_ppf(u[0], mu)}

    def logpdf(self, out, par, p, run):
        mu = self._mu(par, p, len(out[self.out]))
        if self.registered == "negative-binomial" and self.fano > 1.0:
            prob = 1.0 / self.fano
            return stats.nbinom.logpmf(out[self.out], mu * prob / (1.0 - prob), prob)
        if self.registered == "normal":                       # section 15.3.19 (A23): the normal density for Poisson
            return stats.norm.logpdf(out[self.out], mu, np.sqrt(np.maximum(mu, 1e-300)))
        return stats.poisson.logpmf(out[self.out], mu)


class Binomial(Kernel):
    def __init__(self, out="k", n_parent="n", prob="eff"):
        self.out, self.n_parent, self.prob = out, n_parent, prob
        self.outputs, self.params, self.density_params = (out,), (prob,), (prob,)

    def sample(self, par, p, u, run):
        return {self.out: _binom_ppf(u[0], par[self.n_parent], p[self.prob])}

    def logpdf(self, out, par, p, run):
        return stats.binom.logpmf(out[self.out], par[self.n_parent], p[self.prob])


class GammaSum(Kernel):
    """Charge of N photoelectrons with gain G and excess noise factor F: Q | N ~ Gamma(N/(F-1), G(F-1)) (each
    photoelectron's gain has mean G and variance G^2 (F-1)); Q = 0 when N = 0."""

    def __init__(self, out="q", n_parent="n_pe", gain="gain", enf="enf"):
        self.out, self.n_parent, self.gain, self.enf = out, n_parent, gain, enf
        self.outputs, self.params, self.density_params = (out,), (gain, enf), (gain, enf)

    def _shape_scale(self, par, p):
        f = p[self.enf] - 1.0
        return par[self.n_parent] / f, p[self.gain] * f

    def sample(self, par, p, u, run):
        a, s = self._shape_scale(par, p)
        q = np.zeros_like(a)
        pos = a > 0
        q[pos] = stats.gamma.ppf(u[0][pos], a[pos]) * s
        return {self.out: q}

    def logpdf(self, out, par, p, run):
        a, s = self._shape_scale(par, p)
        q = out[self.out]
        lp = np.zeros_like(q)
        pos = a > 0
        lp[pos] = stats.gamma.logpdf(q[pos], a[pos], scale=s)
        lp[~pos] = np.where(q[~pos] == 0.0, 0.0, -np.inf)
        return lp


class Electronics(Kernel):
    """Two readout channels of the same charge, adc = q + N(0, noise^2), zero-suppressed below `threshold` (recorded
    as NaN: missing support for reweighting, section 6.1). The threshold changes the support and is not a density
    parameter; the noise width is, where no event is suppressed."""
    filtered = True
    n_u = 2

    def __init__(self, q_parent="q", noise="noise_width", threshold="threshold"):
        self.q_parent, self.noise, self.threshold = q_parent, noise, threshold
        self.outputs = ("adc_a", "adc_b")
        self.params, self.density_params = (noise, threshold), (noise,)

    def sample(self, par, p, u, run):
        q = par[self.q_parent]
        out = {}
        for k, name in enumerate(self.outputs):
            adc = q + p[self.noise] * _norm(u[k])
            out[name] = np.where(adc >= p[self.threshold], adc, np.nan)
        return out

    def logpdf(self, out, par, p, run):
        q = par[self.q_parent]
        lp = np.zeros(len(q))
        for name in self.outputs:
            lp = lp + stats.norm.logpdf(out[name], q, p[self.noise])   # NaN for a suppressed event
        return lp

    def support(self, par, p, run):
        n = len(par[self.q_parent])
        return {name: (np.full(n, p[self.threshold]), np.full(n, np.inf)) for name in self.outputs}


class Deposition(Kernel):
    """Black box (resimulation only): deposited energy E s_f exp(-t/lambda) (1 + sigma_d z), t the material thickness."""
    kind = "black-box"

    def __init__(self, e_parent="e", thickness="material_thickness", s_f=0.9, lam=10.0, sigma_d=0.02):
        self.e_parent, self.thickness, self.s_f, self.lam, self.sigma_d = e_parent, thickness, s_f, lam, sigma_d
        self.outputs, self.params = ("d",), (thickness,)

    def sample(self, par, p, u, run):
        e = par[self.e_parent]
        return {"d": np.maximum(e * self.s_f * math.exp(-p[self.thickness] / self.lam)
                                * (1.0 + self.sigma_d * _norm(u[0])), 0.0)}


class Steps(Kernel):
    """A multi-step process (step-level reweighting, section 3.6): n_steps steps, each keeping a fraction
    f ~ Beta(kappa x, kappa (1 - x)), x = p[keep]; per-step data stored. Output the remaining energy."""
    n_u = 0

    def __init__(self, keep="keep", n_steps=8, kappa=200.0, e0=1.0):
        self.keep, self.n_steps, self.kappa, self.e0 = keep, n_steps, kappa, e0
        self.n_u = n_steps
        self.outputs = ("remaining",) + tuple(f"step{i}" for i in range(n_steps))
        self.params, self.density_params = (keep,), (keep,)

    def sample(self, par, p, u, run):
        a, b = self.kappa * p[self.keep], self.kappa * (1 - p[self.keep])
        fr = stats.beta.ppf(u, a, b)
        out = {f"step{i}": fr[i] for i in range(self.n_steps)}
        out["remaining"] = self.e0 * np.prod(fr, axis=0)
        return out

    def step_logpdf(self, out, p):
        a, b = self.kappa * p[self.keep], self.kappa * (1 - p[self.keep])
        return np.stack([stats.beta.logpdf(out[f"step{i}"], a, b) for i in range(self.n_steps)])

    def logpdf(self, out, par, p, run):
        return self.step_logpdf(out, p).sum(axis=0)


class Fixed(Kernel):
    """A reference injection or a known input: fixed outputs, no parameter (section 3.4)."""
    kind = "deterministic"
    n_u = 0

    def __init__(self, **values):
        self.values = values
        self.outputs = tuple(values)

    def sample(self, par, p, u, run):
        return {k: np.full(run.n, float(v)) for k, v in self.values.items()}


class Function(Kernel):
    """A deterministic kernel y = fn(parents, p)."""
    kind = "deterministic"
    n_u = 0

    def __init__(self, outputs, fn, params=()):
        self.outputs, self.fn, self.params = tuple(outputs), fn, tuple(params)

    def sample(self, par, p, u, run):
        return self.fn(par, p)


class Scale(Kernel):
    """A deterministic kernel y = p[gain] x parent (a rerun-tier parameter in the declared chains)."""
    kind = "deterministic"
    n_u = 0

    def __init__(self, out="y", parent="x", gain="gain"):
        self.out, self.parent, self.gain = out, parent, gain
        self.outputs, self.params = (out,), (gain,)

    def sample(self, par, p, u, run):
        return {self.out: p[self.gain] * par[self.parent]}


class PostHocCorrection(Kernel):
    """A post-hoc correction applied to a stored node output (the phase-5 fixture, section 6.2): y = x + c x^2 +
    noise eps, eps ~ N(0, 1), c = p[strength]. The engine sees a samplable black box with no registered density, so
    the learned density ratio is its candidate (section 3.6); `true_log_ratio` is the oracle the tests compare with."""
    kind = "black-box"
    n_u = 1

    def __init__(self, out="y", parent="x", strength="strength", noise=0.5):
        self.out, self.parent, self.strength, self.noise = out, parent, strength, float(noise)
        self.outputs, self.params = (out,), (strength,)

    def sample(self, par, p, u, run):
        x = par[self.parent]
        return {self.out: x + p[self.strength] * x * x + self.noise * _norm(u[0])}

    def true_log_ratio(self, x, y, c, c0):
        """log p(y | x; c) / p(y | x; c0) (tests only)."""
        r1, r0 = y - x - c * x * x, y - x - c0 * x * x
        return (r0 * r0 - r1 * r1) / (2.0 * self.noise ** 2)


# ------------------------------------------------------------------ model
@dataclass
class Run:
    id: str
    n: int
    kernels: dict                    # node -> Kernel (nodes absent from the run are not listed)
    parents: dict                    # node -> list of parent nodes within the run


@dataclass
class Observable:
    name: str
    run: str
    var: object                      # fn(events) -> values, events = {node: {output: array}}
    functional: str = "mean"         # mean | std | fraction
    mask: object = None              # fn(events) -> bool array: the events entering the observable (D41)
    tail: bool = False               # a tail-type functional (A7: P5/G4 decisions refused)


@dataclass
class Model:
    order: list                      # node ids, topological
    runs: dict                       # run id -> Run
    observables: list
    nominal: dict                    # parameter and constant values
    param_nodes: dict = field(default_factory=dict)   # parameter -> nodes it acts on
    status: list = field(default_factory=lambda: list(STATUS))


def descendants(run: Run, node: str) -> set:
    out, frontier = {node}, [node]
    while frontier:
        n = frontier.pop()
        for c, ps in run.parents.items():
            if n in ps and c not in out:
                out.add(c)
                frontier.append(c)
    return out


def _streams(seed, run_index: int, node_index: int, n_u: int, n: int) -> np.ndarray:
    """The uniform streams of one node in one run; seed an int or a tuple of ints (e.g. (seed, point index))."""
    key = [int(x) for x in seed] if isinstance(seed, (tuple, list)) else [int(seed)]
    rng = np.random.default_rng(np.random.SeedSequence([*key, run_index, node_index]))
    return rng.random((n_u, n)) if n_u else np.zeros((0, n))


def _parent_values(run: Run, events: dict, node: str) -> dict:
    out = {}
    for pn in run.parents.get(node, []):
        out.update(events[pn])
    return out


# ------------------------------------------------------------------ functionals
def c4(n: float) -> float:
    """E[s] / sigma for a Gaussian sample of (effective) size n with the unbiased variance; 1 for n <= 1."""
    if not n > 1.0:
        return 1.0
    return math.exp(0.5 * math.log(2.0 / (n - 1.0)) + math.lgamma(n / 2.0) - math.lgamma((n - 1.0) / 2.0))


def functional(values: np.ndarray, w: np.ndarray, kind: str):
    """(estimate, per-event influence psi) of a weighted functional over the events given. The width is unbiased for
    a Gaussian sample at any size (the variance with the effective-count correction W - sum w^2 / W, then 1 / c4 at
    the effective count): the data (a few hundred events) and the MC prediction (thousands) then estimate the same
    quantity, without an O(1/N) difference that G8 would see as an evaluator bias (found 2026-11-11)."""
    W = w.sum()
    if W <= 0 or len(values) == 0:
        return float("nan"), np.zeros_like(values)
    m = float((w * values).sum() / W)
    if kind in ("mean", "fraction"):
        return m, values - m
    if kind == "std":
        W2 = float((w * w).sum())
        n_eff = W * W / W2 if W2 > 0 else 0.0
        denom = W - W2 / W
        var = float((w * (values - m) ** 2).sum() / (denom if denom > 0 else W))
        s = math.sqrt(max(var, 0.0)) / c4(n_eff)
        return s, ((values - m) ** 2 - var) / (2.0 * s if s > 0 else 1.0)
    raise ValueError(f"unknown functional {kind!r}")


def observe(model: Model, run_events: dict, run_weights: dict, names=None) -> dict:
    """Predictions, V_MC (joint, from per-event influence values with the weights), n_eff per observable over the
    events entering it (D41), and the per-run scaled per-event covariance used for the design-stage data errors."""
    if names is None:
        obs = list(model.observables)
    else:
        by_name = {o.name: o for o in model.observables}
        obs = [by_name[n] for n in names if n in by_name]
    k = len(obs)
    pred = np.zeros(k)
    n_eff = np.zeros(k)
    infl: dict = {}                                            # run -> (N_run, k) influence matrix
    s2 = np.zeros((k, k))
    per_event_var = np.zeros(k)
    weight_sum = {}
    samples = []
    for j, o in enumerate(obs):
        ev = run_events[o.run]
        w_all = run_weights[o.run]
        x = np.asarray(o.var(ev), dtype=float)
        if o.functional == "fraction":
            x = x.astype(float)
        m = np.ones(len(w_all), bool) if o.mask is None else np.asarray(o.mask(ev), bool)
        m &= np.isfinite(x)
        w = np.where(m, w_all, 0.0)
        W = w.sum()
        est, psi = functional(x[m], w[m], o.functional)
        pred[j] = est
        n_eff[j] = W ** 2 / max((w[m] ** 2).sum(), 1e-300)
        col = np.zeros(len(w_all))
        col[m] = w[m] * psi / W
        infl.setdefault(o.run, {})[j] = (col, W)
        weight_sum[o.run] = w_all.sum()
        per_event_var[j] = float((w[m] * psi ** 2).sum() / W)
        samples.append((x[m], w[m], o.functional))
    V = np.zeros((k, k))
    for run, cols in infl.items():
        js = sorted(cols)
        M = np.stack([cols[j][0] for j in js], axis=1)          # c_ik = w_i psi_ik / W_k
        w_all = run_weights[run]
        V[np.ix_(js, js)] = M.T @ M                            # V_MC = sum_i c_ik c_il
        # per-event covariance under the target, scaled so that V_data = s2 / N_data (section 6.7, design stage):
        # Cov(m_k, m_l) at exposure N = W_tot sum_i w_i psi_ik psi_il / (W_k W_l N) = W_tot sum_i c_ik c_il / w_i / N
        pos = w_all > 0
        inv_w = np.zeros_like(w_all)
        inv_w[pos] = 1.0 / w_all[pos]
        s2[np.ix_(js, js)] = weight_sum[run] * (M.T * inv_w) @ M
    return {"names": [o.name for o in obs], "pred": pred, "V_MC": V, "n_eff": n_eff, "s2": s2,
            "per_event_var": per_event_var, "influence": infl, "runs": [o.run for o in obs], "samples": samples}


def _difference_covariance(closures: list, at0: dict, k: int) -> np.ndarray:
    """The MC-noise covariance of the learned-ratio bias estimate (ChainEvaluator.v_learn): b = mean over folds of the
    learned closure at theta - direct at theta - (learned - direct at theta_0), all on the same closure events; from
    the per-event influence values of the four evaluations (observe), summed over runs."""
    V = np.zeros((k, k))
    for run, cols in closures[0]["direct"]["influence"].items():
        js = sorted(cols)

        def m(ev):
            return np.stack([ev["influence"][run][j][0] for j in js], axis=1)
        D = np.mean([m(c["learned"]) for c in closures], axis=0) - m(closures[0]["direct"]) \
            - (m(at0["learned"]) - m(at0["direct"]))
        V[np.ix_(js, js)] += D.T @ D
    return V


class LazyVLearn:
    """The section 7.1 `V_learn` of one evaluation on the learned path (A33, review F8): `ChainEvaluator.v_learn` at the
    evaluation's point and observables (observable space; on the nominal sample whatever the evaluation's seeds: a
    reference quantity, section 2.1), computed on first use and cached on the evaluator. A fit's evaluations never
    read it, so they pay nothing; the design stage reads it at theta_ref (`linear.v_learn_of`). Calling it gives
    v_learn's record, np.asarray the matrix."""

    def __init__(self, ev, theta: dict, names):
        self.ev, self.theta, self.names = ev, dict(theta), None if names is None else list(names)

    def __call__(self) -> dict:
        key = (tuple(sorted((k, round(float(v), 14)) for k, v in self.theta.items()
                            if isinstance(v, (int, float, np.floating, np.integer)))),
               None if self.names is None else tuple(self.names))
        cache = self.ev.__dict__.setdefault("_v_learn_cache", {})
        if key not in cache:
            cache[key] = self.ev.v_learn(self.theta, self.names)
        return cache[key]

    def __array__(self, dtype=None, copy=None):
        return np.asarray(self()["V_learn"], dtype=dtype)


# ------------------------------------------------------------------ evaluator
class ChainEvaluator:
    """The section 7.1 interface on a Model and a plan: nominal events generated at the plan's generation point with its
    proposal (mixture components on S_q), the plan's method per parameter, common random numbers per seed."""

    def __init__(self, model: Model, plan: dict):
        self.model = model
        spec = plan.get("evaluator", {})
        self.n_scale = float(spec.get("events_scale", 1.0))
        self.seeds = dict(plan.get("seeds") or {})
        self.seeds.setdefault("nominal", 20261110)
        self.methods = dict(plan.get("methods") or {})
        self.registration = {n: (k.get("registration") or {}) for n, k in (plan.get("kernels") or {}).items()}
        for node, reg in self.registration.items():
            for run in model.runs.values():
                kern = run.kernels.get(node)
                if isinstance(kern, Poisson) and reg.get("density"):
                    kern.registered = reg["density"]
        self.proposal = plan.get("proposal") or {}
        self.parameters = list(model.param_nodes)
        self.observables = [o.name for o in model.observables]
        self._nominal = None
        self._other: dict = {}
        self.surrogate: Any = None                       # a trained emulator.Surrogate (attach_surrogate)
        self._design_cache: dict = {}
        self._asked: dict = {}                           # ask/tell: run_id -> result
        self._validate()
        self._learned_spec = spec.get("learned")         # phase 5, section 6.2: off unless the plan declares it
        self._learned: dict = {}
        if self._learned_spec is not None or "learned-density-ratio" in self.methods.values():
            self._learned_setup()

    # ---- generation
    def default_method(self, par: str) -> str:
        if par in self.methods:
            return self.methods[par]
        kinds = {self._kernel_kind(n) for n in self.model.param_nodes.get(par, ())}
        if kinds == {"deterministic"}:
            return "rerun"
        if "black-box" in kinds:
            return "resimulation"
        return "analytic-reweighting"

    def _kernel_kind(self, node):
        for r in self.model.runs.values():
            if node in r.kernels:
                return r.kernels[node].kind
        return "deterministic"

    def _components(self):
        comps = self.proposal.get("components") or []
        nodes = list(self.proposal.get("nodes") or [])
        if not comps:
            return nodes, [{"theta": {}, "fraction": 1.0}]
        total = sum(float(c.get("fraction", 1.0)) for c in comps)
        return nodes, [dict(c, fraction=float(c.get("fraction", 1.0)) / total) for c in comps]

    def _validate(self):
        """Refuse a plan the evaluator cannot honour: a proposal on a node that is not a density kernel, or `rerun`
        (deterministic) for a parameter acting on a density kernel (review F15)."""
        for node in self.proposal.get("nodes") or []:
            kinds = {r.kernels[node].kind for r in self.model.runs.values()     # injected references read no
                     if node in r.kernels and r.kernels[node].params}           # parameter and are not proposals
            if kinds and kinds != {"density"}:
                raise ValueError(f"proposal on node {node!r}, which is not a density kernel ({sorted(kinds)})")
        for par, m in self.methods.items():
            if m == "rerun" and any(par in r.kernels[n].params and r.kernels[n].kind != "deterministic"
                                    for n in self.model.param_nodes.get(par, ()) for r in self.model.runs.values()
                                    if n in r.kernels):
                raise ValueError(f"method rerun for {par!r}, which acts on a stochastic kernel: rerun is for "
                                 "deterministic kernels (section 3.6)")

    def generate(self, seed, params: dict | None = None) -> dict:
        """Events of every run at the generation point; nodes of S_q drawn per mixture component, c_j = n_j / N the
        realized fractions of each run."""
        params = {**self.model.nominal, **(params or {})}
        sq, comps = self._components()
        sample = {}
        for ri, (rid, run) in enumerate(self.model.runs.items()):
            n = run.n
            sizes = _sizes(n, [c["fraction"] for c in comps])
            comp_index = np.repeat(np.arange(len(comps)), sizes)
            events: dict = {}
            u: dict = {}
            for ni, node in enumerate(self.model.order):
                kern = run.kernels.get(node)
                if kern is None:
                    continue
                u[node] = _streams(seed, ri, ni, kern.n_u, n)
                events[node] = self._sample_node(run, node, kern, events, params, u[node], comp_index, comps, sq)
            sample[rid] = {"events": events, "u": u, "comp": comp_index, "fractions": (sizes / n).tolist()}
        return {"runs": sample, "params": params, "seed": seed, "sq": sq, "comps": comps}

    def _sample_node(self, run, node, kern, events, params, u, comp_index, comps, sq):
        par = _parent_values(run, events, node)
        if node not in sq or len(comps) == 1 and not comps[0]["theta"]:
            return kern.sample(par, {**params, **(comps[0]["theta"] if node in sq else {})}, u, run)
        out = {k: np.empty(run.n) for k in kern.outputs}
        for j, c in enumerate(comps):
            sel = comp_index == j
            if not sel.any():
                continue
            sub_par = {k: v[sel] for k, v in par.items()}
            sub_run = Run(run.id, int(sel.sum()), run.kernels, run.parents)
            o = kern.sample(sub_par, {**params, **c["theta"]}, u[:, sel], sub_run)
            for k in out:
                out[k][sel] = o[k]
        return out

    @property
    def nominal(self):
        if self._nominal is None:
            self._nominal = self.generate(self.seeds["nominal"])
        return self._nominal

    def _sample_for(self, seeds: dict | None):
        """The nominal sample, or the one generated with seeds['nominal'] when another is asked for (section 7.1
        `seeds`: G7, G8 and validation use new seeds)."""
        s = (seeds or {}).get("nominal")
        if s is None or s == self.seeds["nominal"]:
            return self.nominal
        if s not in self._other:
            self._other[s] = self.generate(s)
        return self._other[s]

    # ---- the weight formula of section 3.6 (reweight.formula_log_weights)
    def weights(self, theta_target: dict, sample: dict | None = None, nodes=None, regenerated=()) -> dict:
        """w_i per run by the section 3.6 formula; `nodes` = S_theta (density nodes whose parameters change), nodes
        regenerated at theta' leave it (`regenerated`: a set, or {run: set}). A NaN log weight (an output not recorded
        at a reweighted node) is missing support: weight 0, the run listed under `_missing_support`."""
        sample = sample or self.nominal
        target = {**self.model.nominal, **theta_target}
        gen = sample["params"]
        comps = sample["comps"]
        base = nodes if nodes is not None else self.reweighted_nodes(target)
        out: dict = {}
        for rid, run in self.model.runs.items():
            reg = regenerated.get(rid, set()) if isinstance(regenerated, dict) else set(regenerated)
            ev = sample["runs"][rid]["events"]
            dens = {n for n, k in run.kernels.items() if k.kind == "density"}
            fr = (sample["runs"][rid].get("fractions") or self.nominal["runs"][rid].get("fractions")
                  or [c["fraction"] for c in comps])

            def logpdf(node, params, run=run, ev=ev):
                return run.kernels[node].logpdf(ev[node], _parent_values(run, ev, node), params, run)
            lw = np.broadcast_to(reweight.formula_log_weights(logpdf, dens, base, sample["sq"], fr,
                                                              [c["theta"] for c in comps], target, gen, reg),
                                 (run.n,)).copy()
            miss = np.isnan(lw)
            if miss.any():
                out.setdefault("_missing_support", []).append(rid)
                lw[miss] = -np.inf
            out[rid] = np.exp(lw)
        return out

    def reweighted_nodes(self, target: dict, sample: dict | None = None) -> list:
        gen = (sample or self.nominal)["params"]
        nodes = set()
        for par, ns in self.model.param_nodes.items():
            if self.default_method(par) in ("analytic-reweighting", "step-level-reweighting") \
                    and not _same(target.get(par), gen.get(par)):
                nodes |= set(ns)
        return sorted(nodes)

    # ---- the plan's method at a target: resimulation (CRN), then rerun; reweighting in the weights
    def _prepared(self, target: dict, nom: dict) -> tuple[dict, dict]:
        """Per run, the events at the target before reweighting (section 6.5, outside to inside): every node downstream
        of a resimulated parameter's kernel regenerated with the nominal streams (common random numbers), every
        deterministic kernel rerun. Returns (events per run, regenerated nodes per run)."""
        changed = [p for p in self.model.param_nodes if not _same(target.get(p), nom["params"].get(p))]
        resim = [p for p in changed if self.default_method(p) in ("resimulation", "surrogate-model")]
        run_events, regen_all = {}, {}
        for rid, run in self.model.runs.items():
            ev = dict(nom["runs"][rid]["events"])
            regen = set()
            for s0 in (n for n in self.model.order if n in run.kernels and set(run.kernels[n].params) & set(resim)):
                regen |= descendants(run, s0)
            for node in self.model.order:
                kern = run.kernels.get(node)
                if kern is not None and (node in regen or kern.kind == "deterministic"):
                    ev[node] = kern.sample(_parent_values(run, ev, node), target, nom["runs"][rid]["u"][node], run)
            run_events[rid], regen_all[rid] = ev, regen
        return run_events, regen_all

    def _observe(self, target, nom, run_events, regen, names, learned_fold=None, learned_ratio=None):
        sample = {"runs": {rid: {"events": run_events[rid], "fractions": nom["runs"][rid].get("fractions")}
                           for rid in run_events}, "params": nom["params"], "sq": nom["sq"], "comps": nom["comps"]}
        rw = self.reweighted_nodes(target, nom)
        w = self.weights(target, sample, nodes=rw, regenerated=regen)
        missing = w.pop("_missing_support", [])
        if self._learned_spec is not None:
            self._apply_learned(target, nom, run_events, regen, w, learned_fold, ratio=learned_ratio)
        out = observe(self.model, run_events, w, names)
        out["missing_support_runs"] = missing
        out["node_diag"] = {n: _node_diag(w) for n in rw}
        return out

    # ---- section 7.1 interface
    def evaluate(self, theta: dict, phi: dict | None = None, psi: dict | None = None, model: str = "nominal",
                 effects_off=(), seeds: dict | None = None, names=None) -> dict:
        """Prediction at theta with the plan's methods, outside to inside (section 6.5): resimulation from the most
        upstream resimulated node (common random numbers with the nominal events of seeds['nominal']), rerun of
        deterministic kernels, reweighting of the remaining density nodes. effects_off ({effect: {parameter: value
        after removal}}, section 10.5) sets those parameters last, evaluated with the same methods."""
        if model != "nominal":
            raise ValueError("alternative models of the toy detector are phase 2")
        removal = evaluator.removal_values(effects_off)           # section 10.5: the declared values after removal
        unknown = sorted(set(removal) - set(self.model.nominal) - set(self.model.param_nodes))
        if unknown:
            raise ValueError(f"effects_off removes parameters {unknown} that this evaluator does not have")
        target = {**self.model.nominal, **(phi or {}), **(psi or {}), **(theta or {}), **removal}
        sur = self.surrogate
        if sur is not None and any(self.default_method(p) == "surrogate-model" for p in sur.parameters):
            return self._evaluate_surrogate(target, seeds, names)
        return self._full(target, seeds, names)

    def _full(self, target: dict, seeds: dict | None, names) -> dict:
        """The evaluation without a surrogate: a surrogate-model parameter is resimulated (its design-point path)."""
        target = {**self.model.nominal, **target}
        nom = self._sample_for(seeds)
        run_events, regen = self._prepared(target, nom)
        out = self._observe(target, nom, run_events, regen, names)
        changed = [p for p in self.model.param_nodes if not _same(target.get(p), nom["params"].get(p))]
        out.update({"V_emu": None, "V_learn": None if self._learned_spec is None else LazyVLearn(self, target, names),
                    "theta": target, "methods": {p: self.default_method(p) for p in changed}})
        return out

    def resample(self, node: str, theta: dict, phi: dict | None, psi: dict | None, model: str, inputs,
                 seeds: dict) -> dict:
        """Direct sampling of `node` at theta from the given parent outputs (inputs: {run: events of the parents};
        None: the stored inputs at theta, that is the nominal events after the plan's resimulation and rerun at theta),
        with new random numbers (seeds['resample'])."""
        target = {**self.model.nominal, **(phi or {}), **(psi or {}), **(theta or {})}
        prepared = self._prepared(target, self.nominal)[0] if inputs is None else inputs
        out = {}
        for ri, (rid, run) in enumerate(self.model.runs.items()):
            kern = run.kernels.get(node)
            if kern is None:
                continue
            u = _streams(seeds["resample"], ri, self.model.order.index(node) + 1000, kern.n_u, run.n)
            out[rid] = kern.sample(_parent_values(run, prepared[rid], node), target, u, run)
        return out

    def evaluate_from(self, node: str, samples: dict, theta: dict, phi: dict | None, psi: dict | None, model: str,
                      seeds: dict, names=None) -> dict:
        """Observables from the given output of `node` (per run), propagating downstream at theta with new random
        numbers (seeds['resample']); upstream events are those of the plan's method at theta, with their weights
        (section 7.1, for P0)."""
        return self._from_nodes([node], theta, seeds["resample"], names, None, given=samples)

    def rerun(self, nodes, theta: dict, seed, names=None, params=None) -> dict:
        """resample + evaluate_from from the stored inputs of `nodes` at theta (one node or several, e.g. one per
        branch): the reference prediction of P0 and of the reweighting-versus-rerun agreement (sections 8.2 note 1,
        15.2). For one node it equals evaluate_from(node, resample(node, ...)) with the same seed. With `params`, each
        run starts at the most upstream of the given nodes whose kernel there reads one of the params (an injected
        reference replaces a node's kernel in some runs). Runs whose regenerated part starts at a generator node have
        new events: `independent_runs` (no pairing with the nominal events). `seed` may be a tuple (seed, k)."""
        nodes = [nodes] if isinstance(nodes, str) else list(nodes)
        return self._from_nodes(nodes, theta, seed, names, params)

    def _from_nodes(self, nodes, theta, seed, names, params, given=None):
        target = {**self.model.nominal, **(theta or {})}
        nom = self.nominal
        prepared, regen_m = self._prepared(target, nom)
        run_events, independent, regen_all = {}, [], {}
        for ri, (rid, run) in enumerate(self.model.runs.items()):
            ev = dict(prepared[rid])
            touched = [n for n in nodes if n in run.kernels
                       and (params is None or set(run.kernels[n].params) & set(params))]
            starts = [n for n in touched if not any(n in descendants(run, m) - {m} for m in touched)]
            fresh = set()
            for n0 in starts:
                fresh |= descendants(run, n0)
            for node in self.model.order:
                kern = run.kernels.get(node)
                if kern is None or node not in fresh:
                    continue
                if given is not None and node in starts:
                    ev[node] = given[rid]
                    continue
                offset = 1000 if node in starts else 2000
                u = _streams(seed, ri, self.model.order.index(node) + offset, kern.n_u, run.n)
                ev[node] = kern.sample(_parent_values(run, ev, node), target, u, run)
            if any(not run.parents.get(n) and run.kernels[n].kind != "deterministic" for n in starts):
                independent.append(rid)
            run_events[rid], regen_all[rid] = ev, regen_m[rid] | fresh
        out = self._observe(target, nom, run_events, regen_all, names)
        out["independent_runs"] = independent
        return out

    # ---- queries for the support check of simcal_design (section 6.1)
    def support_query(self, par: str) -> list[dict]:
        """For each (node, run) where `par` acts: the kernel's kind, whether `par` acts entirely through its density,
        whether the kernel filters at generation, and the supports per event (a function of a parameter point; None
        when unbounded), at the generation point's mixture components and at a target point."""
        nom = self.nominal
        sq, comps = nom["sq"], nom["comps"]
        out = []
        for node in self.model.param_nodes.get(par, []):
            for rid, run in self.model.runs.items():
                kern = run.kernels.get(node)
                if kern is None or par not in kern.params:      # absent, or replaced by an injected reference
                    continue
                ev = nom["runs"][rid]["events"]
                par_vals = _parent_values(run, ev, node)
                thetas = [c["theta"] for c in comps] if node in sq else [{}]
                out.append({"node": node, "run": rid, "kind": kern.kind, "density_parameter":
                            par in kern.density_params, "filtered": bool(kern.filtered),
                            "proposal_supports": [kern.support(par_vals, {**nom["params"], **t}, run) for t in thetas],
                            "target_support": (lambda pt, k=kern, pv=par_vals, r=run:
                                               k.support(pv, {**nom["params"], **pt}, r))})
        return out

    # ---- the learned density ratio (section 6.2, phase 5; core/simcal/learned.py)
    def _learned_setup(self):
        from core.simcal import learned
        spec = self._learned_spec
        if spec is None:
            raise ValueError("method learned-density-ratio needs plan.evaluator.learned (section 6.2)")
        node = spec.get("node") if isinstance(spec, dict) else None
        io_ = self._learned_node_io(node) if isinstance(node, str) else None
        bad = learned.check_spec(spec, self.model.param_nodes, io_, None, self.methods)
        if bad:
            raise learned.LearnedError(bad[0]["code"], "; ".join(f["message"] for f in bad))
        if io_ is None or not io_[1]:
            raise learned.LearnedError("learned.spec", f"node {node!r} is in no run of this chain")
        self._learned_cfg = learned.settings(spec)

    def _learned_node_io(self, node):
        ins, outs = set(), set()
        for run in self.model.runs.values():
            if node in run.kernels:
                outs |= set(run.kernels[node].outputs)
                for pn in run.parents.get(node, []):
                    ins |= set(run.kernels[pn].outputs)
        return ins, outs

    def _learned_features(self, run, ev):
        f = self._learned_spec["features"]
        node = self._learned_spec["node"]
        par = _parent_values(run, ev, node)
        return np.stack([np.asarray(par[v], float) for v in f.get("inputs") or []]
                        + [np.asarray(ev[node][v], float) for v in f["outputs"]], axis=1)

    def _learned_runs(self):
        return [(ri, rid, run) for ri, (rid, run) in enumerate(self.model.runs.items())
                if self._learned_spec["node"] in run.kernels]

    def learned_ratio(self, sample: dict | None = None, repeat: int = 0):
        """The trained ratio for a sample (default the nominal; a sample of other seeds has its own training MC) and
        repeated training `repeat` (independent training MC and initialization seed, section 6.6). Cached."""
        from core.simcal import learned
        sample = sample or self.nominal
        sk = sample["seed"]
        key = (repr(sk), int(repeat))
        if key in self._learned:
            return self._learned[key]
        spec = self._learned_spec
        node = spec["node"]
        runs = self._learned_runs()
        stored = np.concatenate([self._learned_features(run, sample["runs"][rid]["events"]) for _, rid, run in runs])
        offsets = np.cumsum([0] + [run.n for _, _, run in runs])
        gen = sample["params"]

        def sampler(theta, idx, k):
            parts = []
            for j, (ri, rid, run) in enumerate(runs):
                sub = idx[(idx >= offsets[j]) & (idx < offsets[j + 1])] - offsets[j]
                if not len(sub):
                    continue
                ev = sample["runs"][rid]["events"]
                par = {v: np.asarray(a)[sub] for v, a in _parent_values(run, ev, node).items()}
                kern = run.kernels[node]
                u = np.random.default_rng(np.random.SeedSequence([*k, ri])).random((kern.n_u, len(sub)))
                out = kern.sample(par, {**gen, **theta}, u, Run(rid, len(sub), run.kernels, run.parents))
                f = spec["features"]
                parts.append(np.stack([np.asarray(par[v], float) for v in f.get("inputs") or []]
                                      + [np.asarray(out[v], float) for v in f["outputs"]], axis=1))
            return np.concatenate(parts)
        bounds = spec.get("support")
        if not isinstance(bounds, dict) or set(spec["parameters"]) - set(bounds):
            raise learned.LearnedError("learned.spec", "support: {parameter: [lo, hi]}, the training box")
        sk_int = [int(x) for x in (sk if isinstance(sk, (tuple, list)) else [sk])]
        seed = [int(self.seeds.get("learned", 20261501)), *sk_int, int(repeat)]
        tr = learned.train(stored, sampler, spec, {p: float(gen[p]) for p in spec["parameters"]}, bounds, seed)
        tr.offsets = {rid: (int(offsets[j]), int(offsets[j + 1])) for j, (_, rid, _) in enumerate(runs)}
        self._learned[key] = tr
        return tr

    def _apply_learned(self, target, nom, run_events, regen, w, fold=None, repeat=0, ratio=None):
        """Multiply the learned ratio into the weights of every run whose post-hoc node keeps its stored output (a
        node regenerated at the target, by resimulation or by a rerun for P0, leaves the ratio)."""
        spec = self._learned_spec
        pars = spec["parameters"]
        if all(_same(target.get(p), nom["params"].get(p)) for p in pars):
            return
        theta = {p: target[p] for p in pars}
        tr = ratio
        for _, rid, run in self._learned_runs():
            if spec["node"] in regen.get(rid, ()):
                continue
            tr = tr if tr is not None else self.learned_ratio(nom, repeat)
            F = self._learned_features(run, run_events[rid])
            a, b = tr.offsets[rid]
            lr = tr.log_weights(F, theta, fold=fold, fold_of=None if fold is not None else tr.fold_of[a:b])
            w[rid] = w[rid] * np.exp(lr)

    def learned_record(self) -> dict:
        """The structural record of the nominal training (learned.TrainedRatio.record) for G4-L."""
        if self._learned_spec is None:
            raise NotImplementedError("the plan has no learned density ratio (section 6.2)")
        return self.learned_ratio().record()

    def _closure_sample(self):
        s = self.seeds.get("closure", int(self.seeds["nominal"]) + 7919)
        if ("closure", s) not in self._other:
            self._other[("closure", s)] = self.generate(s)
        return self._other[("closure", s)]

    def learned_closure(self, fold, theta: dict | None = None, names=None, seeds: dict | None = None,
                        repeat: int = 0) -> dict:
        """Section 7.1 learned_closure(fold) for G4-L: the classifier of `fold` (trained on the other folds of the
        nominal events) applied to an independent held-out sample (seeds['closure']), against the same sample with the
        post-hoc node resampled at theta from its stored inputs and propagated downstream (new random numbers). Returns
        {fold, point, names, learned, direct} (each an evaluation: pred, V_MC, influence); theta defaults to the
        learned parameters' support centre."""
        if self._learned_spec is None:
            raise NotImplementedError("the plan has no learned density ratio (section 6.2)")
        spec = self._learned_spec
        tr = self.learned_ratio(repeat=repeat)
        if theta is None:
            theta = {p: 0.5 * sum(tr.support[p]) for p in spec["parameters"]}
        target = {**self.model.nominal, **theta}
        tr.check_support(target)
        cs = self._closure_sample()
        run_events, regen = self._prepared(target, cs)
        out_l = self._observe(target, cs, run_events, regen, names, learned_fold=int(fold), learned_ratio=tr)
        key = ("direct", repr(sorted(target.items())), None if names is None else tuple(names))
        if key not in self._design_cache:
            node = spec["node"]
            ev_d, regen_d = {}, {}
            seed = [int(self.seeds.get("closure", int(self.seeds["nominal"]) + 7919)), 31]
            for ri, (rid, run) in enumerate(self.model.runs.items()):
                ev = dict(run_events[rid])
                fresh = descendants(run, node) if node in run.kernels else set()
                for ni, nd in enumerate(self.model.order):
                    kern = run.kernels.get(nd)
                    if kern is None or nd not in fresh:
                        continue
                    u = _streams(seed, ri, ni + (1000 if nd == node else 2000), kern.n_u, run.n)
                    ev[nd] = kern.sample(_parent_values(run, ev, nd), target, u, run)
                ev_d[rid], regen_d[rid] = ev, regen[rid] | fresh
            self._design_cache[key] = self._observe(target, cs, ev_d, regen_d, names)
        return {"fold": int(fold), "point": dict(theta), "names": out_l["names"], "learned": out_l,
                "direct": self._design_cache[key], "sample": "closure", "train_folds":
                sorted(set(range(len(tr.folds))) - {int(fold)}) if len(tr.folds) > 1 else [0]}

    def v_learn(self, theta: dict, names=None) -> dict:
        """V_learn at theta (section 6.2; observable space, like V_emu): the covariance of the nominal prediction over
        the plan's repeated trainings plus b b^T (learned.v_learn). WP-R2 adds it to V_G and to the validation residual
        covariance.

        b (reading L2, A29): the fold-averaged held-out closure difference at theta minus the same difference at the
        generation point theta_0, where the ratio is 1 by construction (the learned side is the closure sample's stored
        outputs, the direct side the same events resampled at theta_0 with the uniforms used at theta). Both terms
        have the closure's MC noise, the theta_0 term has expectation 0 exactly, so the difference keeps the
        expectation and removes the noise (a control variate; common random numbers on both sides). Without it b b^T
        carries the closure comparison's own MC noise (about twice V_MC of the closure sample for event-noise
        dominated observables): V_learn^bias > 0 at theta_0 and V_learn conservative (S4 of phase 5 failed so).
        `bias_raw` keeps the uncorrected difference, `bias_theta0` the subtracted one (diagnostics). The MC noise
        left in b (the closure events' influence values of the four terms, the classifiers held fixed: they never saw
        the closure sample) is subtracted from b b^T, negative eigenvalues set to 0 (learned.v_learn)."""
        from core.simcal import learned
        if self._learned_spec is None:
            raise NotImplementedError("the plan has no learned density ratio (section 6.2)")
        target = {**self.model.nominal, **theta}
        nom = self.nominal
        run_events, regen = self._prepared(target, nom)
        preds = []
        for r in range(int(self._learned_cfg["repeats"])):
            sample = {"runs": {rid: {"events": run_events[rid], "fractions": nom["runs"][rid].get("fractions")}
                               for rid in run_events}, "params": nom["params"], "sq": nom["sq"], "comps": nom["comps"]}
            w = self.weights(target, sample, nodes=self.reweighted_nodes(target, nom), regenerated=regen)
            w.pop("_missing_support", None)
            self._apply_learned(target, nom, run_events, regen, w, None, r)
            preds.append(observe(self.model, run_events, w, names)["pred"])
        lt = {p: target[p] for p in self._learned_spec["parameters"]}
        cl = [self.learned_closure(k, lt, names) for k in range(len(self.learned_ratio().folds))]
        raw = np.mean([c["learned"]["pred"] for c in cl], axis=0) - cl[0]["direct"]["pred"]
        c0 = self.learned_closure(0, {p: float(nom["params"][p]) for p in lt}, names)    # the ratio is 1 there
        at0 = np.asarray(c0["learned"]["pred"], float) - np.asarray(c0["direct"]["pred"], float)
        noise = _difference_covariance(cl, c0, len(raw))
        return {**learned.v_learn(preds, raw - at0, noise), "names": cl[0]["names"], "theta": dict(theta),
                "bias_raw": raw, "bias_theta0": at0}

    # ---- surrogate model (section 6.4) and ask/tell (section 7.1)
    def attach_surrogate(self, surrogate) -> None:
        """Evaluate the surrogate's parameters with it whenever their method is surrogate-model (section 6.5: the
        surrogate outermost, each design point evaluated at the query's other parameters by the inner methods)."""
        self.surrogate = surrogate
        self._design_cache = {}

    def _evaluate_surrogate(self, target: dict, seeds: dict | None, names) -> dict:
        sur = self.surrogate
        ts = {p: target[p] for p in sur.parameters}
        w = sur.weights(ts)                                    # a query outside the domain is rejected here
        nm = list(names) if names is not None else list(self.observables)
        missing = [n for n in nm if n not in sur.names]
        if missing:
            raise ValueError(f"the surrogate was not trained on observables {missing}")
        idx = [sur.names.index(n) for n in nm]
        if len(self._design_cache) > 4096:
            self._design_cache.clear()
        rs = []
        for pt in sur.points:
            t = {**target, **pt}
            key = (repr(sorted(t.items())), repr(sorted((seeds or {}).items())), tuple(nm))
            if key not in self._design_cache:
                self._design_cache[key] = self._full(t, seeds, nm)
            rs.append(self._design_cache[key])
        out = dict(rs[int(np.argmax(w))])                      # runs, names, n_eff, samples of the nearest point
        out["pred"] = sum(wj * r["pred"] for wj, r in zip(w, rs))
        Vm = sum(wj * r["V_MC"] for wj, r in zip(w, rs))
        lam, U = np.linalg.eigh(0.5 * (Vm + Vm.T))
        out["V_MC"] = (U * np.clip(lam, 0.0, None)) @ U.T
        out["s2"] = sum(wj * r["s2"] for wj, r in zip(w, rs))
        out["per_event_var"] = sum(wj * r["per_event_var"] for wj, r in zip(w, rs))
        out["influence"] = {run: {j: (sum(wj * r["influence"][run][j][0] for wj, r in zip(w, rs)), col[1])
                                  for j, col in cols.items()} for run, cols in rs[0]["influence"].items()}
        out["V_emu"] = sur.v_emu(ts)[np.ix_(idx, idx)]
        out["surrogate_weights"] = w
        out["theta"] = target
        out["methods"] = {**out.get("methods", {}), **{p: "surrogate-model" for p in sur.parameters}}
        return out

    def ask(self, requests: list) -> list:
        """Submit evaluations [{run_id, theta, seeds, names}] (full simulation: resimulation for a surrogate-model
        parameter); the toy evaluates at once, a batch adapter would submit and return."""
        for q in requests:
            seeds = {k: v for k, v in (q.get("seeds") or {}).items() if v is not None} or None
            self._asked[q["run_id"]] = self._full(dict(q["theta"]), seeds, q.get("names"))
        return [q["run_id"] for q in requests]

    def tell(self, run_ids=None) -> dict:
        """The results of submitted evaluations that are done, {run_id: result} (each handed over once)."""
        ids = list(self._asked) if run_ids is None else list(run_ids)
        return {r: self._asked.pop(r) for r in ids if r in self._asked}


def _same(a, b):
    return a == b or (a is not None and b is not None and abs(float(a) - float(b)) <= 1e-15 * max(1.0, abs(b)))


def _sizes(n, fractions):
    raw = np.array(fractions) * n
    sizes = np.floor(raw).astype(int)
    sizes[: n - sizes.sum()] += 1
    return sizes


def _node_diag(w: dict) -> dict:
    allw = np.concatenate([v for v in w.values()]) if w else np.zeros(0)
    if allw.size == 0 or allw.sum() <= 0:
        return {"n_eff": 0.0, "pareto_k": None, "max_weight_fraction": None}
    return {"n_eff": float(allw.sum() ** 2 / (allw ** 2).sum()), "pareto_k": None,
            "max_weight_fraction": float(allw.max() / allw.sum())}


# ------------------------------------------------------------------ the toy detector (section 15.1)
TOY_NOMINAL = {
    "light_yield": 100.0, "pde": 0.25, "gain": 10.0, "enf": 1.2, "noise_width": 2.0, "threshold": 5.0,
    "material_thickness": 1.0, "relative_gain_b": 1.0, "momentum_scale": 1.0, "sum_term_a": 1.0, "sum_term_b": 0.5,
    "layer_b_offset": 0.0,
}
TOY_PARAM_NODES = {
    "light_yield": ["photon_generation"], "pde": ["pde"], "gain": ["gain"], "enf": ["gain"],
    "noise_width": ["electronics"], "threshold": ["electronics"], "material_thickness": ["deposition"],
    "relative_gain_b": ["module_b"], "momentum_scale": ["momentum_measurement"],
    "sum_term_a": ["momentum_measurement"], "sum_term_b": ["layer_b"], "layer_b_offset": ["layer_b"],
}
S_F, LAMBDA = 0.9, 10.0
C_CAL = TOY_NOMINAL["gain"] * TOY_NOMINAL["pde"] * TOY_NOMINAL["light_yield"] * S_F \
    * math.exp(-TOY_NOMINAL["material_thickness"] / LAMBDA)
BEAM_ENERGIES = (1.0, 2.0, 3.0, 4.0)
LIGHT_SOURCE_PHOTONS = 400
KAPPA_P = 0.01


class Momentum(Kernel):
    """Momentum measurement: p_meas ~ N(s p, (kappa a s p)^2); position at layer b before its intrinsic resolution,
    xb ~ N(x0, (5 a / p)^2) (multiple scattering); z3 ~ N(0, 1), passed to layer b (its intrinsic resolution)."""
    n_u = 3
    outputs = ("p_meas", "xb_true", "z3", "x0")
    params = ("momentum_scale", "sum_term_a")
    density_params = params

    def _parts(self, par, p):
        mom = par["p"]
        s, a = p["momentum_scale"], p["sum_term_a"]
        return s * mom, KAPPA_P * a * s * mom, par["x0"], 5.0 * a / mom

    def sample(self, par, p, u, run):
        mu_p, sd_p, mu_x, sd_x = self._parts(par, p)
        return {"p_meas": mu_p + sd_p * _norm(u[0]), "xb_true": mu_x + sd_x * _norm(u[1]), "z3": _norm(u[2]),
                "x0": par["x0"]}                               # the track position at layer a, passed through

    def logpdf(self, out, par, p, run):
        mu_p, sd_p, mu_x, sd_x = self._parts(par, p)
        return (stats.norm.logpdf(out["p_meas"], mu_p, sd_p) + stats.norm.logpdf(out["xb_true"], mu_x, sd_x)
                + stats.norm.logpdf(out["z3"]))


class TrackInput(Kernel):
    n_u = 2
    outputs = ("p", "x0")

    def __init__(self, p_ref):
        self.p_ref = p_ref

    def sample(self, par, p, u, run):
        return {"p": self.p_ref * (1 + 0.005 * _norm(u[0])), "x0": 10.0 * _norm(u[1])}

    def logpdf(self, out, par, p, run):
        return stats.norm.logpdf(out["p"], self.p_ref, 0.005 * self.p_ref) + stats.norm.logpdf(out["x0"], 0, 10.0)


def _calo(beam=None, light=None, spe=False, fano=1.0):
    k = {}
    if beam is not None:
        k["input"] = Normal("e", None, "beam_spread", relative=True, const_loc=beam)
        k["deposition"] = Deposition("e")
        k["photon_generation"] = Poisson("n_ph", "light_yield", parent="d", fano=fano)
    if light is not None:
        k["photon_generation"] = Fixed(n_ph=light)               # light source: known photon count on photon -> PDE
    if not spe:
        k["pde"] = Binomial("n_pe", "n_ph", "pde")
    else:
        k["pde"] = Fixed(n_pe=1)                                  # single photoelectron on PDE -> gain
    k["gain"] = GammaSum("q", "n_pe", "gain", "enf")
    k["electronics"] = Electronics("q")
    k["module_a"] = Function(("e_a", "hit_a"), lambda par, p: {
        "e_a": np.nan_to_num(par["adc_a"] / C_CAL, nan=0.0), "hit_a": np.isfinite(par["adc_a"])})
    k["module_b"] = Function(("e_b", "hit_b"), lambda par, p: {
        "e_b": np.nan_to_num(p["relative_gain_b"] * par["adc_b"] / C_CAL, nan=0.0), "hit_b": np.isfinite(par["adc_b"])},
        params=("relative_gain_b",))
    k["energy_ratio"] = Function(("ratio",), lambda par, p: {
        "ratio": np.where(par["hit_a"] & par["hit_b"], par["e_b"] / np.where(par["e_a"] > 0, par["e_a"], 1.0),
                          np.nan)})
    return k


def _track(p_ref):
    return {
        "track_input": TrackInput(p_ref),
        "momentum_measurement": Momentum(),
        "momentum": Function(("p_rec",), lambda par, p: {"p_rec": par["p_meas"]}),
        "layer_a": Function(("xa",), lambda par, p: {"xa": par["x0"]}),
        "layer_b": Function(("xb",), lambda par, p: {"xb": par["xb_true"] + p["layer_b_offset"]
                                                      + p["sum_term_b"] * par["z3"]},
                            params=("layer_b_offset", "sum_term_b")),
        "position_difference": Function(("dx",), lambda par, p: {"dx": par["xb"] - par["xa"]}),
    }


TOY_PARENTS = {
    "deposition": ["input"], "photon_generation": ["deposition"], "pde": ["photon_generation"], "gain": ["pde"],
    "electronics": ["gain"], "module_a": ["electronics"], "module_b": ["electronics"],
    "energy_ratio": ["module_a", "module_b"], "momentum_measurement": ["track_input"],
    "momentum": ["momentum_measurement"], "layer_a": ["momentum_measurement"], "layer_b": ["momentum_measurement"],
    "position_difference": ["layer_a", "layer_b"], "e_over_p": ["momentum", "module_a"],
}
TOY_ORDER = ["input", "deposition", "photon_generation", "pde", "gain", "electronics", "module_a", "module_b",
             "energy_ratio", "track_input", "momentum_measurement", "layer_a", "layer_b", "position_difference",
             "momentum", "e_over_p"]


def _run(rid, n, kernels):
    parents = {node: [p for p in TOY_PARENTS.get(node, []) if p in kernels] for node in kernels}
    return Run(rid, n, kernels, parents)


def _obs(name, run, node, var, functional="mean", mask=None):
    return Observable(name, run, lambda ev, node=node, var=var: ev[node][var], functional, mask)


def build_toy(n_events=40_000, variant="full", fano=1.0, runs_subset=None) -> Model:
    """The toy detector (section 15.1). variant full: calorimeter and track branches with the merge node E/p;
    subgraph: the calorimeter branch only, no merge node."""
    runs, obs = {}, []
    hit = (lambda ev: ev["module_a"]["hit_a"])
    for e in BEAM_ENERGIES:
        rid = f"beam{int(e)}"
        runs[rid] = _run(rid, n_events, _calo(beam=e, fano=fano))
        obs += [_obs(f"{rid}_e_mean", rid, "module_a", "e_a", mask=hit),
                _obs(f"{rid}_e_width", rid, "module_a", "e_a", "std", mask=hit),
                _obs(f"{rid}_ratio_mean", rid, "energy_ratio", "ratio")]
    runs["light"] = _run("light", n_events, _calo(light=LIGHT_SOURCE_PHOTONS))
    obs += [_obs("light_e_mean", "light", "module_a", "e_a", mask=hit),
            _obs("light_e_width", "light", "module_a", "e_a", "std", mask=hit)]
    runs["spe"] = _run("spe", n_events, _calo(spe=True))
    obs += [_obs("spe_e_mean", "spe", "module_a", "e_a", mask=hit),
            _obs("spe_e_width", "spe", "module_a", "e_a", "std", mask=hit),
            Observable("spe_efficiency", "spe", lambda ev: ev["module_a"]["hit_a"].astype(float), "fraction")]
    if variant == "full":
        for p_ref in (5.0, 2.0):
            rid = f"track{int(p_ref)}"
            runs[rid] = _run(rid, n_events, _track(p_ref))
            obs += [_obs(f"{rid}_p_mean", rid, "momentum", "p_rec"),
                    _obs(f"{rid}_p_width", rid, "momentum", "p_rec", "std"),
                    _obs(f"{rid}_dx_mean", rid, "position_difference", "dx"),
                    _obs(f"{rid}_dx_width", rid, "position_difference", "dx", "std")]
        k = {**_calo(beam=4.0, fano=fano), **_track(4.0)}
        k["e_over_p"] = Function(("eop",), lambda par, p: {
            "eop": np.where(par["hit_a"], par["e_a"] / par["p_rec"], np.nan)})
        runs["eop"] = _run("eop", n_events, k)
        obs.append(_obs("eop_mean", "eop", "e_over_p", "eop"))
    if runs_subset is not None:
        runs = {r: v for r, v in runs.items() if r in runs_subset}
        obs = [o for o in obs if o.run in runs]
    nominal = dict(TOY_NOMINAL, beam_spread=0.01)
    param_nodes = {p: ns for p, ns in TOY_PARAM_NODES.items()
                   if any(n in r.kernels for r in runs.values() for n in ns)}
    return Model(TOY_ORDER, runs, obs, nominal, param_nodes)


def toy_detector(spec: dict, plan: dict) -> ChainEvaluator:
    model = build_toy(int(spec.get("events", 40_000)), "full", float(spec.get("photon_fano", 1.0)),
                      spec.get("runs"))
    return ChainEvaluator(model, plan)


def toy_detector_subgraph(spec: dict, plan: dict) -> ChainEvaluator:
    return ChainEvaluator(build_toy(int(spec.get("events", 40_000)), "subgraph", float(spec.get("photon_fano", 1.0)),
                                    spec.get("runs")), plan)


def posthoc_fixture() -> tuple[dict, dict]:
    """(contract, plan) of the phase-5 fixture with one post-hoc correction node (data/toy_posthoc.json, section 6.2):
    the learned density ratio is the candidate of its parameter, so P0 and G4-L apply."""
    import json
    from pathlib import Path
    fx = json.loads((Path(__file__).resolve().parent / "data" / "toy_posthoc.json").read_text())
    return fx["contract"], fx["plan"]


# ------------------------------------------------------------------ bimodal variant
def toy_detector_bimodal(spec: dict, plan: dict) -> ChainEvaluator:
    """The overlapping modules read out as a sum, S = a f + b (1 - f) + eps, f ~ Beta(alpha, beta), eps ~ N(0, s^2):
    a symmetric Beta gives two exactly degenerate mirror basins (section 15.1; used by G1 in phase 2)."""
    return ChainEvaluator(build_bimodal(int(spec.get("events", 40_000)), float(spec.get("alpha", 2.0)),
                                        float(spec.get("beta", 2.0)), float(spec.get("s", 0.05))), plan)


def build_bimodal(n: int = 40_000, alpha: float = 2.0, beta: float = 2.0, s: float = 0.05) -> Model:
    """The model of the bimodal variant (`toy_detector_bimodal`), for the toy-detector Problem of the section 7.4
    calibration: alpha = beta is the exact mirror degeneracy, alpha != beta breaks it."""

    class Mix(Kernel):
        kind = "black-box"
        n_u = 2
        outputs = ("S",)
        params = density_params = ("a", "b")

        def sample(self, par, p, u, run):
            f = stats.beta.ppf(u[0], alpha, beta)
            return {"S": p["a"] * f + p["b"] * (1 - f) + s * _norm(u[1])}

    run = Run("sum", n, {"modules": Mix()}, {"modules": []})
    obs = [Observable("sum_mean", "sum", lambda ev: ev["modules"]["S"], "mean"),
           Observable("sum_width", "sum", lambda ev: ev["modules"]["S"], "std"),
           Observable("sum_m3", "sum", lambda ev: (ev["modules"]["S"] - ev["modules"]["S"].mean()) ** 3, "mean")]
    return Model(["modules"], {"sum": run}, obs, {"a": 1.0, "b": 0.6}, {"a": ["modules"], "b": ["modules"]})


# ------------------------------------------------------------------ small declared chains (tests, single gates)
CATALOG = {"normal": Normal, "uniform": Uniform, "poisson": Poisson, "binomial": Binomial, "gamma-sum": GammaSum,
           "steps": Steps, "scale": Scale, "post-hoc-correction": PostHocCorrection}


def chain_from_spec(spec: dict, plan: dict) -> ChainEvaluator:
    """A chain declared in the plan: spec = {nodes: [{id, kernel, args, parents}], runs: [{id, n}], observables:
    [{name, run, node, var, functional}], nominal: {...}, param_nodes: {...}}. Used by the negative tests of the
    single gates (section 15.3, "single-gate isolation mode")."""
    spec = spec.get("spec", spec)
    order = [n["id"] for n in spec["nodes"]]
    runs = {}
    for r in spec.get("runs", [{"id": "run", "n": 20_000}]):
        kernels = {n["id"]: CATALOG[n["kernel"]](**n.get("args", {})) for n in spec["nodes"]}
        parents = {n["id"]: list(n.get("parents", [])) for n in spec["nodes"]}
        runs[r["id"]] = Run(r["id"], int(r["n"]), kernels, parents)
    obs = [Observable(o["name"], o["run"], (lambda ev, o=o: ev[o["node"]][o["var"]]), o.get("functional", "mean"),
                      tail=bool(o.get("tail", False))) for o in spec["observables"]]
    return ChainEvaluator(Model(order, runs, obs, dict(spec["nominal"]), dict(spec["param_nodes"])), plan)
