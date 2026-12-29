#!/usr/bin/env python3
"""Profile-likelihood limits and significance for counting experiments (approximations).

Purpose: give the "treat the background as a nuisance, do not assume Wilks near a boundary"
rule an executable form for small counting problems. This is not a statistics framework:
it covers a single-bin or multi-bin counting model with one signal strength mu >= 0, a
Gaussian-constrained background, the one-sided boundary statistic q-tilde, an asymptotic
result and a seeded toy calibration. Output is labeled [General method]; nothing here is
the performance of any experiment. Seed, toy count and configuration are echoed.

Subcommands:
  profile-limit         single bin: n events, background b +- sigma_b (Gaussian constraint).
                        Asymptotic upper limit (q-tilde = z^2) and a toy-calibrated limit
                        (seeded, common random numbers across the scan); for sigma_b = 0 the toy
                        limit is compared with the exact classical limit.
  profile-significance  single bin: q0 with the nuisance profiled; asymptotic half-chi2 p-value,
                        seeded-toy p-value, naive Wilks (chi2, 1 dof) and, for sigma_b = 0, the
                        exact Poisson tail.
  multibin-limit        several bins sharing one mu, from a JSON file: asymptotic observed
                        limit, Asimov median expected limit, and a seeded-toy p-value at the
                        asymptotic limit (the calibration check). Background nuisance: none,
                        independent per bin (Gaussian), or one common multiplicative scale.

  profile-fc            Feldman-Cousins-style interval with the nuisance profiled: for each s the
                        critical value of the two-sided profile-likelihood ratio comes from seeded
                        toys generated at the profiled background (a profile construction).
  profile-cls           CLs limit from seeded toys of the one-sided profile statistic, with the
                        background nuisance profiled; observed limit plus expected median and
                        1/2-sigma limits from seeded background-only pseudo-experiments.
  shape-limit           multi-bin limit with several nuisances (background and signal normalization,
                        background and signal shape by vertical interpolation), all Gaussian with
                        unit constraint; asymptotic observed and Asimov expected limits, optional
                        seeded-toy calibration at the asymptotic limit.
                        With --cls-toys N, also a toy-based CLs limit and expected 1/2-sigma limits on a grid of
                        mu (N toys per hypothesis and grid point; common random numbers across the grid).
  multibin-limit and shape-limit also give the asymptotic CLs limit and the expected median and 1/2-sigma limits
  (CLs and CLs+b) from the background-only Asimov data set (Cowan, Cranmer, Gross, Vitells 2011, sec. 4.3).

  shape-significance    multi-bin discovery q0 of a shape-limit model: asymptotic p-value and, with --toys, a toy
                        p-value (bound at zero exceedances) from background-only toys with redrawn auxiliaries.
  shape-gof             saturated-model goodness of fit of a shape-limit model (Poisson bins and constraint
                        terms; mu fitted or fixed with --mu), calibrated by seeded toys from the fitted model, with
                        the chi-square reference (bins - 1 or bins degrees of freedom) labeled approximate.
  contour               two signal strengths (bins with s1 and s2, the shape-limit nuisances except signal shapes,
                        optional mc_stat): best fit, Hessian covariance and profile-likelihood contours at the
                        chi-square 2-dof levels (default 68.27% and 95%), traced along rays from the best fit.

  neyman-limit          upper limit from the Berger-Boos construction over the background nuisance
                        (supremum over a confidence set of the nuisance, with a seeded-toy p-value at each
                        point), compared with the plug-in profile limit. The construction guarantees coverage
                        in theory; this implementation (finite nuisance grid, finite toys) approximates it,
                        and its coverage is validated only by seeded scans in BB_VALIDATED_RANGE.
  neyman-coverage       seeded coverage check at a true signal and background: the plug-in profile
                        construction versus the Berger-Boos supremum, per pseudo-experiment, with the outer
                        binomial and inner toy errors (neyman_coverage_scan runs it over several true points).

shape-limit input: {"bins": [{"n": 5, "b": 3.2, "s": 1.0}, ...], "cl": 0.95, "nuisances": [
  {"name": "bkg_norm", "kind": "background_norm", "sigma": 0.2},
  {"name": "sig_norm", "kind": "signal_norm", "sigma": 0.1},
  {"name": "bkg_shape", "kind": "background_shape", "up": [per-bin b at +1 sigma], "down": [...]},
  {"name": "sig_shape", "kind": "signal_shape", "up": [per-bin s at +1 sigma], "down": [...]}]}.
Interpolation (HistFactory codes, as in pyhf): a shape nuisance may carry "interpolation": "code0" (default,
piecewise linear, with a kink at theta = 0) or "code4p" (a sixth-order polynomial for |theta| < 1 that matches the
linear extrapolation in value, slope and curvature at |theta| = 1, smooth at 0). A normalization nuisance may give
asymmetric factors {"hi": 1.12, "lo": 0.92} (at theta = +1 and -1) instead of "sigma", with "interpolation": "code4"
(default: polynomial inside |theta| < 1, exponential hi^theta / lo^-theta outside, smooth everywhere), "code1"
(piecewise exponential, kinked at 0) or "code0" (piecewise linear); such a nuisance has the Gaussian constraint.
A normalization nuisance may carry "constraint" (legacy alias "prior"; in this frequentist model it names the constraint
term and its auxiliary measurement, not a Bayesian prior): "gaussian" (default, factor 1 + sigma theta), "lognormal"
(factor exp(sigma theta), theta unit normal) or "gamma" (factor f = 1 + sigma theta with a Poisson
auxiliary measurement of tau = 1/sigma^2, a gamma prior of mean 1 and relative width sigma). An optional
"correlation": [[1, rho, ...], ...] (K x K, unit diagonal, positive definite) correlates the Gaussian and
lognormal nuisances' unit-normal constraints; gamma nuisances cannot be correlated.
MC statistics (Barlow-Beeston-lite, as HistFactory staterror): a bin of shape-limit or multibin-limit may give
"mc_stat", the absolute uncertainty of its background from MC statistics (sqrt of the sum of squared weights). The
bin's background is multiplied by a factor gamma_i with a Gaussian constraint of relative width mc_stat / b, observed
at 1, profiled in closed form bin by bin; toys redraw its auxiliary measurement. In multibin-limit it adds in
quadrature to an independent per-bin sigma (or becomes one when the kind is none) and multiplies a common scale.
multibin-limit input: {"bins": [{"n": 5, "b": 3.2, "s": 1.0}, ...], "cl": 0.95,
  "background_uncertainty": {"kind": "none" | "independent" | "common_scale", "sigma": [per-bin
  absolute sigma_b] (independent) | fractional scalar (common_scale)}}; "s" is the signal
  expected in the bin per unit mu.

Usage (from the skill directory):
  python3 core/stats/likelihood_limits.py profile-limit --n 5 --b 3 --sigma-b 1 --cl 0.95 --toys 4000 --seed 1
  python3 core/stats/likelihood_limits.py profile-significance --n 15 --b 8 --sigma-b 2 --toys 20000 --seed 1
  python3 core/stats/likelihood_limits.py multibin-limit --input bins.json --toys 500 --seed 1
  python3 core/stats/likelihood_limits.py profile-fc --n 3 --b 3 --sigma-b 1 --cl 0.90 --toys 1000 --seed 1
  python3 core/stats/likelihood_limits.py profile-cls --n 3 --b 3 --sigma-b 1 --toys 1000 --expected-toys 60 --seed 1
  python3 core/stats/likelihood_limits.py shape-limit --input shapes.json --toys 100 --seed 1
  python3 core/stats/likelihood_limits.py shape-limit --input shapes.json --cls-toys 500 --seed 1
  python3 core/stats/likelihood_limits.py contour --input two_poi.json --cl 0.6827,0.95
  python3 core/stats/likelihood_limits.py shape-gof --input shapes.json --toys 500 --seed 1
  python3 core/stats/likelihood_limits.py neyman-limit --n 3 --b 3 --sigma-b 2 --cl 0.95 --beta 0.01 --toys 1000 --seed 1
  python3 core/stats/likelihood_limits.py neyman-coverage --s 2 --b 3 --sigma-b 2 --cl 0.95 --outer 300 --inner 200 --seed 1
Exit codes: 0 ok; 1 failed (a fit on the observed or Asimov data did not converge: status "failed", fit_diagnostics
gives the reasons; its numbers are not results); 2 rejected input; 3 incomplete (only toy fits failed: status
"incomplete", the toy quantities carry the failed count and a range). Standard library only.
Importable: profile_limit, profile_significance, multibin_limit, profile_fc, profile_cls, shape_limit, profile_contour,
shape_gof, neyman_limit, neyman_coverage,
neyman_coverage_scan.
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
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist
from typing import Any, cast

from core import trace
from core.stats import _caps, _validate, applicability
from core.stats._linalg import bisect, cholesky, solve
from core.stats._poisson import MAX_MEAN, ppf
from core.stats.fit_diagnostics import (DNLL_TOL, INVALID, FitLog, FitResult, boundary_ledger_item, boundary_minimum, newton_fit,
                                        resolved_fit)
from core.stats.shapes import erfcx
from core.stats.tail_estimation import toy_tail

LABEL = "[General method]"
NEG = -1e300


class LikelihoodError(ValueError):
    """Raised for invalid counts, backgrounds, seeds, toy numbers or model files."""


def _num(x, name, low=None, high=None, strict_low=False) -> float:
    return _validate.number(x, name, low, high, strict_low, error=LikelihoodError)


def _solve(a, b):
    return solve(a, b, error=LikelihoodError, what="matrix in the profile fit")


def _seed_toys(toys, seed, allow_zero=False) -> tuple[int, int]:
    seed = _validate.seed(seed, error=LikelihoodError)
    return _validate.toy_count(toys, 100, 100000, error=LikelihoodError, allow_zero=allow_zero), seed


def _ppf(u: float, mu: float) -> int:
    """Poisson quantile (inversion of one uniform; exact up to MAX_MEAN)."""
    return ppf(u, mu)


def _lnl(n: float, mu: float) -> float:
    """Poisson log-likelihood without the n! term. A mean of 0 is allowed only with n = 0; a negative or non-finite
    mean is outside the model (NEG), never read as an empty bin."""
    if not math.isfinite(mu) or mu < 0.0:
        return NEG
    if mu == 0.0:
        return 0.0 if n == 0 else NEG
    return (n * math.log(mu) if n > 0 else 0.0) - mu


# ------------------------------------------------------------------- single bin
NO_ERROR = 1e-9             # relative error of the background below which it counts as exact
SMALL_ERROR = 1e-6          # error of the background, in units of s + b0, below which the shift of the profiled background is solved for directly
SQUARES = 1e-140, 1e140     # sizes whose squares are far inside the range of a double (_ll1, constraint)
WIDE = 1e4                  # error of the background from which the other form of the profiled background is used (_far_b_hat)


def _b_hat(n: float, s: float, b0: float, sig: float) -> float:
    """Profiled background for Poisson(n | s + b) x Normal(b0 | b, sig), over b >= 0 and s + b >= 0 (a negative s,
    possible in a two-POI fit, cannot make the Poisson mean negative)."""
    if sig == 0.0:
        return b0
    if not SQUARES[0] < sig < WIDE or not max(abs(s), abs(b0)) < SQUARES[1]:
        return _far_b_hat(n, s, b0, sig)
    mean, var = s + b0, sig * sig
    if sig < SMALL_ERROR * mean:        # the shift from b0 itself: in the formula below its rounding is that of the mean, not of sig
        shift = 2.0 * var * (n - mean) / (mean + var + math.sqrt(max((mean + var) ** 2 + 4.0 * var * (n - mean), 0.0)))
        return max(b0 + shift, 0.0, -s)
    a = sig * sig + s - b0
    c = s * (sig * sig - b0) - n * sig * sig
    return max((-a + math.sqrt(max(a * a - 4.0 * c, 0.0))) / 2.0, 0.0, -s)


def _far_b_hat(n: float, s: float, b0: float, sig: float) -> float:
    """_b_hat for sizes whose squares leave the range of a double, and for a wide error, both of which a fit step far out in an
    exponential factor proposes. Everything is in units of the largest size, without ** (it raises on overflow), and a small root is not
    the difference of two large numbers. A size that is not finite gives inf, outside the domain."""
    unit = max(abs(s), abs(b0), sig)
    if not unit < math.inf:
        return math.inf
    q, u, v = sig / unit, s / unit, b0 / unit

    def root(p, rest):                       # sqrt(p^2 + rest)
        return abs(p) * math.sqrt(max(1.0 + rest / p / p, 0.0)) if abs(p) > 1.0 else math.sqrt(max(p * p + rest, 0.0))
    if sig < SMALL_ERROR * (s + b0) and unit * q * q < u + v:                 # the shift from b0, as in _b_hat
        p, rest = u + v + unit * q * q, 4.0 * q * q * (n - (s + b0))
        return max(b0 + unit * (0.5 * rest / (p + root(p, rest))), 0.0, -s)
    a, rest = unit * q * q + u - v, 4.0 * (q * q * (n - s) + u * v)              # b^2 + a b - rest / 4 = 0
    if a <= 0.0:
        return max(0.5 * unit * (root(a, rest) - a), 0.0, -s)
    a += root(a, rest)
    return max(2.0 * (unit * q * q / a * (n - s) + s / a * v), 0.0, -s)


def _ll1(n: float, s: float, b: float, b0: float, sig: float) -> float:
    if sig > 0 and not SQUARES[0] < sig < SQUARES[1] or not abs(b - b0) < SQUARES[1]:
        value = _lnl(n, s + b)
        pull = (b - b0) / sig if sig > 0 else 0.0
        return max(value - 0.5 * pull * pull, NEG) if value > NEG else NEG
    return _lnl(n, s + b) - ((b - b0) ** 2 / (2.0 * sig * sig) if sig > 0 else 0.0)


def _q1(n: float, b0: float, sig: float, s: float) -> float:
    """One-sided boundary statistic q-tilde_s (0 when the best-fit signal exceeds s). The maximum is over s >= 0 and
    b >= 0, so an auxiliary observation b0 < 0 (possible under its Gaussian model) gives s_hat = n, b_hat = 0."""
    b_pos = max(b0, 0.0)
    s_hat = n - b_pos if n >= b_pos else 0.0
    if s_hat > s:
        return 0.0
    ll_max = _ll1(n, s_hat, _b_hat(n, s_hat, b0, sig), b0, sig)
    return max(0.0, 2.0 * (ll_max - _ll1(n, s, _b_hat(n, s, b0, sig), b0, sig)))


def _q0(n: float, b0: float, sig: float) -> float:
    """Discovery statistic q0 (0 when the best-fit signal is not positive)."""
    s_hat = n - b0
    if s_hat <= 0.0:
        return 0.0
    ll_max = _ll1(n, s_hat, b0, b0, sig)
    return max(0.0, 2.0 * (ll_max - _ll1(n, 0.0, _b_hat(n, 0.0, b0, sig), b0, sig)))


def _background_error(sig: float, b: float) -> float:
    """The error of the background b, or 0 when it is below NO_ERROR b: the profiled background then lies within n (sig / b)^2 b of b, so -2 ln L
    is that of an exact background to (n sig / b)^2, while the rounding of the profiled background, divided by sig, is not small."""
    return 0.0 if sig * sig == 0.0 or sig < NO_ERROR * b else sig


def _inputs1(n, b, sigma_b):
    if isinstance(n, bool) or not isinstance(n, int) or n < 0:
        raise LikelihoodError(f"n must be a non-negative integer, got {n!r}")
    b = _num(b, "b", 0.0, 200.0)
    return n, b, _background_error(_num(sigma_b, "sigma_b", 0.0, 100.0), b)


def _bisect(f, lo: float, hi: float, iters: int = 80) -> float:
    """Root of an increasing f on [lo, hi]; a root beyond hi is refused, not reported as hi."""
    return bisect(f, lo, hi, iters, increasing=True, error=LikelihoodError, what="the limit")


def _aux1(bh: float, sig: float, z: float) -> float:
    """The auxiliary background measurement of one single-bin toy: redrawn around the profiled background bh with the
    Gaussian constraint (truncated at 0), or bh itself when there is no constraint (sigma_b = 0)."""
    return max(bh + sig * z, 0.0) if sig > 0 else bh


class ToyRecord:
    """Generation points and auxiliary observables of the first `cap` toys generated at one point, appended by the toy
    loops themselves as they generate (profile_significance, _cls_at, the shape_limit and _toy_cls loops), for the
    ensemble-consistency check of core/stats/applicability.py (R6b). The first point a loop opens is the one recorded;
    toys at other points are not. aux of a toy is None when the model has no auxiliary measurement."""

    def __init__(self, cap: int):
        self.cap = cap
        self.aux: list[list[float] | None] = []
        self.generation: list[list[float]] = []
        self.point: list[float] | None = None

    def wants(self, point) -> bool:
        if self.point is None:
            self.point = [float(x) for x in point]
        return [float(x) for x in point] == self.point and len(self.generation) < self.cap

    def add(self, generation, aux) -> None:
        if len(self.generation) < self.cap:
            self.generation.append([float(x) for x in generation])
            self.aux.append(None if aux is None else [float(x) for x in aux])

    def sample(self) -> dict:
        """ensemble_kinds arguments (aux None when no toy had an auxiliary measurement; both None without toys)."""
        if not self.generation:
            return {"aux": None, "generation": None}
        has_aux = all(a is not None for a in self.aux)
        return {"aux": self.aux if has_aux and self.aux[0] else None, "generation": list(self.generation)}


def _toy_p1(n_obs, b0, sig, s, uniforms, gauss) -> float:
    q_obs = _q1(n_obs, b0, sig, s)
    bh = _b_hat(n_obs, s, b0, sig)
    hits = 0
    for u, z in zip(uniforms, gauss):
        nn = _ppf(u, s + bh)
        bb = _aux1(bh, sig, z)
        hits += _q1(nn, bb, sig, s) >= q_obs - 1e-12
    return hits / len(uniforms)


def profile_limit(n: int, b: float, sigma_b: float, cl: float, toys: int, seed: int) -> dict:
    n, b, sig = _inputs1(n, b, sigma_b)
    cl = _num(cl, "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise LikelihoodError("cl must lie strictly between 0 and 1")
    toys, seed = _seed_toys(toys, seed)
    z = NormalDist().inv_cdf(cl)
    s_hat = max(n - b, 0.0)
    hi = s_hat + 20.0 * (math.sqrt(n + 1.0) + sig) + 20.0
    if hi + b + 6.0 * sig > MAX_MEAN:
        _caps.refuse("Poisson mean", hi + b + 6.0 * sig, MAX_MEAN, LikelihoodError,
                     f"inputs reach a mean above the script's range ({MAX_MEAN:g})", "numerical-accuracy")
    s_asym = _bisect(lambda s: _q1(n, b, sig, s) - z * z, s_hat, hi)
    rng = random.Random(seed)
    uniforms = [rng.random() for _ in range(toys)]
    gauss = [rng.gauss(0.0, 1.0) for _ in range(toys)]
    alpha = 1.0 - cl
    s_toy = _bisect(lambda s: alpha - _toy_p1(n, b, sig, s, uniforms, gauss), s_hat, hi, 30)
    p_end = lambda s, k: _mc_bounds(_toy_p1(n, b, sig, s, uniforms, gauss), toys)[k]
    mc_range = [_decreasing_crossing(lambda s: p_end(s, 0), s_hat, hi, alpha), _decreasing_crossing(lambda s: p_end(s, 1), s_hat, hi, alpha)]
    out = {"label": LABEL, "method": "profile-likelihood upper limit on s, single bin, Gaussian-constrained background",
           "n_obs": n, "b": b, "sigma_b": sig, "cl": cl, "toys": toys, "seed": seed,
           "asymptotic_upper_limit": s_asym, "toy_calibrated_upper_limit": s_toy,
           "toy_limit_mc_range": mc_range, "toy_limit_mc_range_cl": LIMIT_MC_CL,
           "asymptotic_over_toy": s_asym / s_toy if s_toy > 0 else None}
    if sig == 0.0:
        from core.stats.poisson_diagnostics import upper_limit
        exact = upper_limit(n, b, cl)["upper_limit_on_signal"]
        out["exact_classical_upper_limit"] = exact
    out["note"] = ("the asymptotic limit uses q-tilde = z^2 (z = Phi^-1(cl)) and is poor at small counts; the toy limit "
                   "calibrates q-tilde with seeded toys generated at the conditional (profiled) background and a "
                   "Gaussian auxiliary measurement, uses common random numbers across the scan (a step-wise, "
                   "toy-noise-limited estimate), and is a profile construction without CLs protection: a downward "
                   "fluctuation can give a limit that excludes signals the experiment cannot test, so also "
                   "report the expected sensitivity (cls-limit in poisson_diagnostics.py for a counting experiment)")
    return out


def profile_significance(n: int, b: float, sigma_b: float, toys: int, seed: int,
                         record: ToyRecord | None = None) -> dict:
    n, b, sig = _inputs1(n, b, sigma_b)
    if b <= 0.0:
        raise LikelihoodError("b must be > 0 for the discovery statistic")
    toys, seed = _seed_toys(toys, seed)
    q_obs = _q0(n, b, sig)
    bh = _b_hat(n, 0.0, b, sig)
    rng = random.Random(seed)
    hits = zero = 0
    for _ in _caps.timed_range(toys, "profile-significance toys"):
        nn = _ppf(rng.random(), bh)
        bb = _aux1(bh, sig, rng.gauss(0.0, 1.0)) if sig > 0 else bh
        if record is not None and record.wants([0.0, bh]):
            record.add([0.0, bh], [bb] if sig > 0 else None)
        q = _q0(nn, bb, sig)
        hits += q >= q_obs - 1e-12
        zero += q == 0.0
    z = math.sqrt(q_obs)
    tail = toy_tail(hits, toys)
    out = {"label": LABEL, "method": "profile-likelihood q0 with a Gaussian-constrained background, seeded toys",
           "n_obs": n, "b": b, "sigma_b": sig, "toys": toys, "seed": seed, "q0_observed": q_obs,
           "p_value_toys": tail["estimate"], "binomial_error_on_p_toys": tail["binomial_error"], "toy_tail": tail,
           "p_value_half_chi2_asymptotic": 0.5 * math.erfc(z / math.sqrt(2.0)) if q_obs > 0 else 0.5,
           "p_value_naive_wilks_chi2_1dof": math.erfc(z / math.sqrt(2.0)) if q_obs > 0 else 1.0,
           "fraction_toys_with_q0_zero": zero / toys}
    out["asymptotic_calibration"] = _asymptotic_gate(hits, toys, out["p_value_half_chi2_asymptotic"], "half-chi2 p-value of q0",
                                                     q_obs=q_obs)
    if sig == 0.0:
        from core.stats.poisson_diagnostics import log_poisson_sf, z_from_log_p
        log_p = log_poisson_sf(n, b)  # summed in the tail: 1 - P(N <= n - 1) cancels to 0 below about 1e-16
        out["p_value_exact_poisson"] = math.exp(log_p)
        out["log_p_value_exact_poisson"] = log_p
        out["significance_exact_poisson_z"] = z_from_log_p(log_p)
    out["note"] = ("toys are generated at s = 0 with the profiled background and a Gaussian auxiliary measurement; the "
                   "p-value is local, with no trial factor; a significance quoted from naive Wilks is wrong near the "
                   "boundary; the Gaussian constraint treats the background uncertainty as symmetric and unbounded, "
                   "which is a poor model for a large sigma_b/b (use a gamma or log-normal constraint then)")
    return out


# ------------------------------------------------------------- asymptotic CLs and expected bands
BANDS = (("-2sigma", -2), ("-1sigma", -1), ("median", 0), ("+1sigma", 1), ("+2sigma", 2))
CLS_TAIL_SIGMA = 4.0        # below it 1 - Phi keeps CLs to 1e-11


def _cls_asymptotic(q: float, qa: float) -> float:
    """Asymptotic CLs = p_mu / (1 - p_b) for the one-sided q-tilde (Cowan, Cranmer, Gross, Vitells 2011; the
    distribution of q-tilde under mu and under mu' = 0 is arXiv:1007.1727v3 eqs. (69)-(70)):
    q is q-tilde on the data, qa on the background-only Asimov data set. For data more than CLS_TAIL_SIGMA below the
    background both probabilities are upper tails that 1 - Phi loses to rounding; there the ratio is taken in closed
    form, Q(x) = exp(-x^2 / 2) erfcx(x / sqrt 2) / 2, the difference of the two exponents being q / 2."""
    nd = NormalDist()
    if qa <= 0.0:
        return 1.0
    ra = math.sqrt(qa)
    if q <= qa:
        r = math.sqrt(max(q, 0.0))
        p_mu, one_minus_pb = 1.0 - nd.cdf(r), nd.cdf(ra - r)
    elif (low := (q - qa) / (2.0 * ra)) > CLS_TAIL_SIGMA:
        return math.exp(-0.5 * q) * erfcx((low + ra) / math.sqrt(2.0)) / erfcx(low / math.sqrt(2.0))
    else:
        p_mu, one_minus_pb = 1.0 - nd.cdf((q + qa) / (2.0 * ra)), 1.0 - nd.cdf((q - qa) / (2.0 * ra))
    return p_mu / one_minus_pb if one_minus_pb > 0.0 else 1.0


def _root_increasing(f, lo: float, hi: float, tol: float = 1e-7, max_iter: int = 200) -> float:
    """Root of an increasing f with f(lo) < 0 by the Illinois method; hi is doubled until f(hi) > 0 (at most 20 times).
    The bracket shrinks to tol times the root's distance from the first lo, whatever the unit; after 60 steps by bisection."""
    start = lo
    flo, fhi = f(lo), f(hi)
    for _ in range(20):
        if fhi > 0.0:
            break
        lo, flo, hi = hi, fhi, 2.0 * hi
        fhi = f(hi)
    else:
        raise LikelihoodError("the expected limit lies beyond the scan range")
    side = 0
    for step in range(max_iter):
        x = hi - fhi * (hi - lo) / (fhi - flo) if step < 60 else 0.5 * (lo + hi)
        fx = f(x)
        if abs(fx) < 1e-12 or (hi - lo) < tol * (x - start):
            return x
        if fx > 0.0:
            hi, fhi = x, fx
            if side == 1:
                flo *= 0.5
            side = 1
        else:
            lo, flo = x, fx
            if side == -1:
                fhi *= 0.5
            side = -1
    return 0.5 * (lo + hi)


def cls_band_target(cl: float, k: int) -> float:
    """sqrt(q_asimov) at the expected CLs limit of the band of k standard deviations (_asymptotic_cls_results)."""
    nd = NormalDist()
    return nd.inv_cdf(1.0 - (1.0 - cl) * nd.cdf(k)) + k


def cls_band_targets(cl: float, k: int) -> tuple:
    """cls_band_target, and sqrt(q_asimov) at the CLs+b limit of the same band (_asymptotic_cls_results)."""
    z = NormalDist().inv_cdf(cl)
    return cls_band_target(cl, k), z + k if k >= 0 else k + math.sqrt(k * k + z * z)


def _asymptotic_cls_results(q_obs, q_asimov, cl: float, hi: float) -> dict:
    """Observed asymptotic CLs limit and the expected limits under background only from the Asimov data set.
    q_obs(mu) and q_asimov(mu) give q-tilde at mu on the data and on the Asimov data. The expected limit of band N
    solves sqrt(q_asimov(mu)) = Phi^-1(1 - alpha Phi(N)) + N for CLs (Cowan et al. 2011, sec. 4.3, with
    sigma = mu / sqrt(q_asimov(mu)) taken at the band's own mu). For CLs+b with q-tilde it is z + N for N >= 0 and, below
    the median, where the band's mu-hat = N sigma is negative and q-tilde = (mu^2 - 2 mu mu-hat) / sigma^2 (arXiv:1007.1727v3 eq. (64)),
    N + sqrt(N^2 + z^2) with z = Phi^-1(cl); the plain z + N would reach 0, which a q-tilde limit never does. For CLs
    the q-tilde and q forms agree for every N."""
    alpha = 1.0 - cl
    obs = _root_increasing(lambda m: alpha - _cls_asymptotic(q_obs(m), q_asimov(m)), 0.0, hi)
    bands: dict[str, dict[str, float]] = {"cls": {}, "clsb": {}}
    for name, k in BANDS:
        for kind, target in zip(("cls", "clsb"), cls_band_targets(cl, k)):
            bands[kind][name] = _root_increasing(lambda m: math.sqrt(q_asimov(m)) - target, 0.0, hi)
    return {"asymptotic_observed_cls_upper_limit": obs, "asymptotic_expected_limits": bands}


# --------------------------------------------------------------------- multibin
class _Model:
    def __init__(self, bins, kind, sigma, mc=None):
        self.n_bins = len(bins)
        self.s = [x["s"] for x in bins]
        self.b = [x["b"] for x in bins]
        self.mc_rel = None
        if mc is not None and kind == "none":  # Barlow-Beeston-lite alone: a Gaussian nuisance per bin
            kind, sigma = "independent", list(mc)
        elif mc is not None and kind == "independent":  # two additive Gaussian errors on b_i profile as one
            sigma = [math.sqrt(a * a + c * c) for a, c in zip(sigma, mc)]
        elif mc is not None:  # common scale t times a per-bin MC-statistics factor gamma_i
            self.mc_rel = [c / b if b > 0 else 0.0 for c, b in zip(mc, self.b)]
        self.kind, self.sigma = kind, sigma

    def aux_obs(self):
        if self.kind == "common_scale":
            return [1.0] + ([1.0] * self.n_bins if self.mc_rel else [])
        return list(self.b) if self.kind == "independent" else []

    def _common_mc(self, ns, aux, mu, t):
        """Profiled lnL over the per-bin MC factors gamma_i at a fixed common scale t, and the gamma_i values."""
        tot, gam = 0.0, []
        for n, s, b, g0, d in zip(ns, self.s, self.b, aux[1:], self.mc_rel):
            if d <= 0.0 or b <= 0.0:
                tot += _lnl(n, mu * s + t * b)
                gam.append(1.0)
                continue
            b0, sg = t * g0 * b, t * d * b
            bh = _b_hat(n, mu * s, b0, sg) if sg > 0 else b0
            tot += _ll1(n, mu * s, bh, b0, sg) if sg > 0 else _lnl(n, mu * s + b0)
            gam.append(bh / (t * b) if t > 0 else g0)
        return tot, gam

    def _prof_nu(self, ns, aux, mu):
        """Profiled lnL at fixed mu, and the profiled nuisance values."""
        if self.kind == "none":
            return sum(_lnl(n, mu * s + b) for n, s, b in zip(ns, self.s, self.b)), []
        if self.kind == "independent":
            tot, hats = 0.0, []
            for n, s, b0, sg in zip(ns, self.s, aux, self.sigma):
                bh = _b_hat(n, mu * s, b0, sg)
                hats.append(bh)
                tot += _ll1(n, mu * s, bh, b0, sg)
            return tot, hats
        sg, th0 = self.sigma, aux[0]
        if self.mc_rel:
            g = (math.sqrt(5) - 1) / 2
            f = lambda t: self._common_mc(ns, aux, mu, t)[0] - (t - th0) ** 2 / (2 * sg * sg)
            lo, hi = 1e-9, max(th0, 0.0) + 12.0 * sg + 5.0
            while hi < 1e15 and f(hi) > f(hi * (1.0 - 1e-6)):       # f still rises at hi: the maximum lies above it
                hi *= 2.0
            x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
            f1, f2 = f(x1), f(x2)
            for _ in range(80):
                if f1 < f2:
                    lo, x1, f1 = x1, x2, f2
                    x2 = lo + g * (hi - lo)
                    f2 = f(x2)
                else:
                    hi, x2, f2 = x2, x1, f1
                    x1 = hi - g * (hi - lo)
                    f1 = f(x1)
            t = 0.5 * (lo + hi)
            return f(t), [t] + self._common_mc(ns, aux, mu, t)[1]

        def deriv(t):
            return sum((n * b / (mu * s + t * b) - b) if (mu * s + t * b) > 0 else (-b if n == 0 else 1e12)
                       for n, s, b in zip(ns, self.s, self.b)) - (t - th0) / (sg * sg)

        lo, hi = 0.0, th0 + 12.0 * sg + 5.0
        while hi < 1e15 and deriv(hi) > 0:
            hi *= 2.0
        if deriv(lo) <= 0:
            t = 0.0
        else:
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                lo, hi = (mid, hi) if deriv(mid) > 0 else (lo, mid)
            t = 0.5 * (lo + hi)
        tot = sum(_lnl(n, mu * s + t * b) for n, s, b in zip(ns, self.s, self.b)) - (t - th0) ** 2 / (2 * sg * sg)
        return tot, [t]

    def fit(self, ns, aux):
        """Global maximum over mu >= 0 (golden section of the profiled lnL)."""
        mu_max = (sum(ns) + 10.0 * math.sqrt(sum(ns) + 1.0) + 20.0) / max(sum(self.s), 1e-300) * 5.0
        lo, hi, g = 0.0, mu_max, (math.sqrt(5) - 1) / 2
        x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
        f1, f2 = self._prof_nu(ns, aux, x1)[0], self._prof_nu(ns, aux, x2)[0]
        for _ in range(70):
            if f1 < f2:
                lo, x1, f1 = x1, x2, f2
                x2 = lo + g * (hi - lo)
                f2 = self._prof_nu(ns, aux, x2)[0]
            else:
                hi, x2, f2 = x2, x1, f1
                x1 = hi - g * (hi - lo)
                f1 = self._prof_nu(ns, aux, x1)[0]
        mu_hat = 0.5 * (lo + hi)
        f0 = self._prof_nu(ns, aux, 0.0)[0]
        fm = self._prof_nu(ns, aux, mu_hat)[0]
        return (0.0, f0) if f0 >= fm else (mu_hat, fm)

    def q(self, ns, aux, mu, fit=None):
        mu_hat, ll_max = fit if fit else self.fit(ns, aux)
        if mu_hat > mu:
            return 0.0
        return max(0.0, 2.0 * (ll_max - self._prof_nu(ns, aux, mu)[0]))


def _load_model(doc):
    if not isinstance(doc, dict):
        raise LikelihoodError("input must be a JSON object")
    raw = doc.get("bins")
    if not isinstance(raw, list) or not raw:
        raise LikelihoodError("bins must be a list of 1 to 50 bins")
    if not 1 <= len(raw) <= 50:
        _caps.exceed("multibin-limit bins", len(raw), 50, LikelihoodError, "bins must be a list of 1 to 50 bins")
    bins = []
    for i, x in enumerate(raw):
        if not isinstance(x, dict):
            raise LikelihoodError(f"bin {i} must be an object with n, b, s")
        n = x.get("n")
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or n < 0 or n != int(n):
            raise LikelihoodError(f"bin {i}: n must be a non-negative integer")
        bins.append({"n": int(n), "b": _num(x.get("b"), f"bin {i} b", 0.0, 200.0), "s": _num(x.get("s"), f"bin {i} s", 0.0, 1e6)})
    if sum(x["s"] for x in bins) <= 0:
        raise LikelihoodError("at least one bin needs a positive signal expectation s")
    if sum(x["n"] for x in bins) > 400:
        _caps.exceed("multibin-limit total n", sum(x["n"] for x in bins), 400, LikelihoodError,
                     "total counts above 400 are outside this script's range")
    mc = None
    if any("mc_stat" in x for x in raw):
        mc = [_background_error(_num(x.get("mc_stat", 0.0), f"bin {i} mc_stat", 0.0, 100.0), bins[i]["b"]) for i, x in enumerate(raw)]
    unc = doc.get("background_uncertainty", {"kind": "none"})
    kind = unc.get("kind") if isinstance(unc, dict) else None
    if kind not in ("none", "independent", "common_scale"):
        raise LikelihoodError("background_uncertainty.kind must be none, independent or common_scale")
    sigma = None
    if kind == "independent":
        sg = unc.get("sigma")
        if not isinstance(sg, list) or len(sg) != len(bins):
            raise LikelihoodError("independent needs one sigma per bin")
        sigma = [_background_error(_num(v, "sigma", 0.0, 100.0), x["b"]) for v, x in zip(sg, bins)]
    elif kind == "common_scale":
        sigma = _num(unc.get("sigma"), "sigma", 0.0, 2.0, strict_low=True)
        if sigma < NO_ERROR:
            kind, sigma = "none", None
    return bins, kind, sigma, mc


def _limit_model(model, ns, aux, z):
    mu_hat, _ = fit = model.fit(ns, aux)
    hi = mu_hat + 30.0 * (math.sqrt(sum(ns) + 1.0) + 1.0) / max(sum(model.s), 1e-300) + 20.0 / max(sum(model.s), 1e-300)
    return _bisect(lambda m: model.q(ns, aux, m, fit) - z * z, mu_hat, hi, 70)


def multibin_limit(doc: dict, cl: float, toys: int, seed: int) -> dict:
    bins, kind, sigma, mc = _load_model(doc)
    cl = _num(doc.get("cl", cl), "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise LikelihoodError("cl must lie strictly between 0 and 1")
    toys, seed = _seed_toys(toys, seed, allow_zero=True)
    model = _Model(bins, kind, sigma, mc)
    kind, sigma = model.kind, model.sigma
    ns = [x["n"] for x in bins]
    aux = model.aux_obs()
    z = NormalDist().inv_cdf(cl)
    obs = _limit_model(model, ns, aux, z)
    asimov = _limit_model(model, [x["b"] for x in bins], aux, z)
    mu_hat, _ = fit_obs = model.fit(ns, aux)
    asimov_ns = [x["b"] for x in bins]
    fit_a = model.fit(asimov_ns, aux)
    out = {"label": LABEL, "method": "multi-bin profile-likelihood upper limit on mu, shared signal strength",
           "bins": len(bins), "background_uncertainty": doc.get("background_uncertainty", {"kind": "none"}).get("kind"),
           "mc_statistics": "barlow-beeston-lite" if mc is not None else "none", "cl": cl, "seed": seed, "toys": toys,
           "best_fit_mu": mu_hat, "asymptotic_observed_upper_limit": obs,
           "asymptotic_asimov_median_expected_limit": asimov}
    out.update(_asymptotic_cls_results(lambda m: model.q(ns, aux, m, fit_obs), lambda m: model.q(asimov_ns, aux, m, fit_a),
                                       cl, max(obs, asimov, 1e-6) * 2.0))
    if toys:
        q_obs = model.q(ns, aux, obs)
        _, cond = model._prof_nu(ns, aux, obs)
        rng = random.Random(seed)
        hits = 0
        for _ in _caps.timed_range(toys, "multibin-limit toys"):
            if kind == "none":
                means = [obs * s + b for s, b in zip(model.s, model.b)]
                a = []
            elif kind == "independent":
                means = [obs * s + c for s, c in zip(model.s, cond)]
                a = [max(c + sg * rng.gauss(0, 1), 0.0) for c, sg in zip(cond, sigma)]
            elif model.mc_rel:
                means = [obs * s + cond[0] * g * b for s, g, b in zip(model.s, cond[1:], model.b)]
                a = [max(cond[0] + sigma * rng.gauss(0, 1), 0.0)] + [g + d * rng.gauss(0, 1) for g, d in zip(cond[1:], model.mc_rel)]
            else:
                means = [obs * s + cond[0] * b for s, b in zip(model.s, model.b)]
                a = [max(cond[0] + sigma * rng.gauss(0, 1), 0.0)]
            nn = [_ppf(rng.random(), m) for m in means]
            hits += model.q(nn, a, obs) >= q_obs - 1e-12
        tail = toy_tail(hits, toys)
        out["toy_p_value_at_asymptotic_limit"] = tail["estimate"]
        out["binomial_error_on_p"] = tail["binomial_error"]
        out["toy_tail"] = tail
        out["target_p_value"] = 1.0 - cl
        out["asymptotic_calibration"] = _asymptotic_gate(hits, toys, 1.0 - cl, "toy p-value at the asymptotic limit vs 1 - cl")
    out["note"] = ("asymptotic results rely on q-tilde ~ half-chi2; the toy p-value at the asymptotic limit is the "
                   "calibration check (it should be near 1 - cl; a p-value far from it means the asymptotic limit "
                   "is mis-calibrated here); asymptotic_observed_upper_limit is the CLs+b-type limit (q-tilde = z^2) and "
                   "asymptotic_observed_cls_upper_limit the asymptotic CLs limit; asymptotic_expected_limits gives the "
                   "median and 1/2-sigma expected limits under background only for both, from the Asimov data set; the Gaussian nuisances are symmetric, a common-scale nuisance multiplies the "
                   "nominal backgrounds, bins are independent Poisson, and shape uncertainties are not modeled")
    return out


# ---------------------------------------------------------------- profile FC and CLs
def _t1(n: float, b0: float, sig: float, s: float) -> float:
    """Two-sided profile-likelihood-ratio statistic t_s (boundary s >= 0 respected)."""
    s_hat = n - b0 if n >= b0 else 0.0
    ll_max = _ll1(n, s_hat, _b_hat(n, s_hat, b0, sig), b0, sig)
    return max(0.0, 2.0 * (ll_max - _ll1(n, s, _b_hat(n, s, b0, sig), b0, sig)))


def _draws(rng, toys):
    return [rng.random() for _ in range(toys)], [rng.gauss(0.0, 1.0) for _ in range(toys)]


def profile_fc(n: int, b: float, sigma_b: float, cl: float, toys: int, seed: int, step: float | None = None) -> dict:
    n, b, sig = _inputs1(n, b, sigma_b)
    cl = _num(cl, "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise LikelihoodError("cl must lie strictly between 0 and 1")
    toys, seed = _seed_toys(toys, seed)
    s_max = max(n - b, 0.0) + 6.0 * (math.sqrt(n + 1.0) + sig) + 8.0
    step = max(s_max / 150.0, 0.02) if step is None else _num(step, "step", 0.0, 5.0, strict_low=True)
    if s_max + b + 6.0 * sig > MAX_MEAN:
        _caps.refuse("Poisson mean", s_max + b + 6.0 * sig, MAX_MEAN, LikelihoodError,
                     f"inputs reach a mean above the script's range ({MAX_MEAN:g})", "numerical-accuracy")
    rng = random.Random(seed)
    uniforms, gauss = _draws(rng, toys)
    idx = min(toys - 1, int(math.ceil(cl * toys)) - 1)
    accepted, k = [], 0
    while k * step <= s_max:
        s = k * step
        t_obs = _t1(n, b, sig, s)
        bh = _b_hat(n, s, b, sig)
        ts = sorted(_t1(_ppf(u, s + bh), max(bh + sig * z, 0.0) if sig > 0 else bh, sig, s) for u, z in zip(uniforms, gauss))
        if t_obs <= ts[idx] + 1e-12:
            accepted.append(s)
        k += 1
    if not accepted:
        raise LikelihoodError("no signal value was accepted in the scan range; check inputs")
    gaps = sum(1 for a, c in zip(accepted, accepted[1:]) if c - a > 1.5 * step)
    return {"label": LABEL, "method": "Feldman-Cousins-style interval with the nuisance profiled (profile construction), seeded toys",
            "n_obs": n, "b": b, "sigma_b": sig, "cl": cl, "toys": toys, "seed": seed, "grid_step": step,
            "lower": accepted[0], "upper": accepted[-1], "lower_is_zero": accepted[0] == 0.0,
            "disjoint_segments": gaps + 1,
            "note": ("for each s the critical value of the two-sided profile-likelihood ratio is the CL quantile of toys "
                     "generated at the background profiled on the observed data (a profile construction, which does not "
                     "guarantee coverage over all true backgrounds), with the Gaussian auxiliary measurement redrawn; "
                     "common random numbers keep the scan smooth, the interval is toy-noise limited by about "
                     "1/sqrt(toys) in the quantile and one grid step in the edges; for sigma_b = 0 it reduces to the "
                     "Feldman-Cousins construction; a lower edge of 0 is expected behavior; more than one disjoint "
                     "segment signals toy noise, a coarse grid or more toys needed")}


# profile-cls: fewest signal-plus-background toys expected beyond the observation at the CLs limit, (1 - cl) CLb toys,
# for the toys to resolve the limit (T2 review r1 B1); below it the limit is undetermined (cls-undetermined)
CLS_MIN_TOYS_AT_LIMIT = 1.0


def _cls_at(n_obs, b0, sig, s, q_pool_b_uniforms, q_pool_gauss, uniforms, gauss,
            record: ToyRecord | None = None) -> tuple[float, float, float]:
    q_obs = _q1(n_obs, b0, sig, s)
    bh_s, bh_0 = _b_hat(n_obs, s, b0, sig), _b_hat(n_obs, 0.0, b0, sig)
    keep = record is not None and record.wants([s, bh_s])
    hits = 0
    for u, z in zip(uniforms, gauss):
        bb = _aux1(bh_s, sig, z)
        hits += _q1(_ppf(u, s + bh_s), bb, sig, s) >= q_obs - 1e-12
        if keep and record is not None:   # keep implies a record
            record.add([s, bh_s], [bb] if sig > 0 else None)
    sb = hits / len(uniforms)
    bo = sum(_q1(_ppf(u, bh_0), _aux1(bh_0, sig, z), sig, s) >= q_obs - 1e-12
             for u, z in zip(q_pool_b_uniforms, q_pool_gauss)) / len(q_pool_b_uniforms)
    return sb, bo, (sb / max(bo, 1.0 / len(q_pool_b_uniforms)))


def _mc_bounds(frac: float, n: int) -> tuple[float, float]:
    """Exact (Clopper-Pearson, LIMIT_MC_CL) interval of a toy fraction frac = k/n."""
    from core.stats.tail_estimation import clopper_pearson
    return clopper_pearson(int(round(frac * n)), n, LIMIT_MC_CL)


def _decreasing_crossing(f, lo: float, hi: float, level: float, iters: int = 30) -> float | None:
    """s where a decreasing f crosses level, by bisection on [lo, hi]; None when f(hi) is still above level."""
    if f(hi) > level:
        return None
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if f(mid) > level else (lo, mid)
    return 0.5 * (lo + hi)


def _cls_limit(n_obs, b0, sig, cl, u1, g1, u2, g2, hi, iters=18, record: ToyRecord | None = None):
    lo, up = max(n_obs - b0, 0.0), hi
    for _ in range(iters):
        mid = 0.5 * (lo + up)
        lo, up = (mid, up) if _cls_at(n_obs, b0, sig, mid, u2, g2, u1, g1, record)[2] > 1.0 - cl else (lo, mid)
    return 0.5 * (lo + up)


def profile_cls(n: int, b: float, sigma_b: float, cl: float, toys: int, expected_toys: int, seed: int,
                record: ToyRecord | None = None) -> dict:
    n, b, sig = _inputs1(n, b, sigma_b)
    cl = _num(cl, "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise LikelihoodError("cl must lie strictly between 0 and 1")
    toys, seed = _seed_toys(toys, seed)
    if isinstance(expected_toys, bool) or not isinstance(expected_toys, int) or not (expected_toys == 0 or 10 <= expected_toys <= 2000):
        raise LikelihoodError("expected_toys must be 0 or an integer in [10, 2000]")
    hi = max(n - b, 0.0) + 8.0 * (math.sqrt(n + 1.0) + sig) + 10.0
    if hi + b + 6.0 * sig > MAX_MEAN:
        _caps.refuse("Poisson mean", hi + b + 6.0 * sig, MAX_MEAN, LikelihoodError,
                     f"inputs reach a mean above the script's range ({MAX_MEAN:g})", "numerical-accuracy")
    rng = random.Random(seed)
    u1, g1 = _draws(rng, toys)
    u2, g2 = _draws(rng, toys)
    obs = _cls_limit(n, b, sig, cl, u1, g1, u2, g2, hi, record=record)

    def cls_extreme(s, upper):  # CLs from the ends of the exact intervals on CLs+b and CLb (as shape-limit --cls-toys)
        sb, bo, _ = _cls_at(n, b, sig, s, u2, g2, u1, g1)
        (sb_lo, sb_hi), (b_lo, b_hi) = _mc_bounds(sb, toys), _mc_bounds(bo, toys)
        return (sb_hi / b_lo if b_lo > 0 else math.inf) if upper else sb_lo / b_hi
    start = max(n - b, 0.0)
    mc_range = [_decreasing_crossing(lambda s: cls_extreme(s, False), start, hi, 1.0 - cl, 18),
                _decreasing_crossing(lambda s: cls_extreme(s, True), start, hi, 1.0 - cl, 18)]
    expected = {}
    if expected_toys:
        inner = min(toys, 300)
        ui1, gi1, ui2, gi2 = u1[:inner], g1[:inner], u2[:inner], g2[:inner]
        limits = []
        for _ in range(expected_toys):
            nn = _ppf(rng.random(), b)
            bb0 = max(b + sig * rng.gauss(0.0, 1.0), 0.0) if sig > 0 else b
            h = max(nn - bb0, 0.0) + 8.0 * (math.sqrt(nn + 1.0) + sig) + 10.0
            limits.append(_cls_limit(nn, bb0, sig, cl, ui1, gi1, ui2, gi2, h))
        limits.sort()
        q = lambda f: limits[min(len(limits) - 1, max(0, int(round(f * len(limits))) - 1))]
        expected = {**{name: q(NormalDist().cdf(z)) for name, z in BANDS},  # exact Phi(z) quantiles (STH-T3.9)
                    "pseudo_experiments": expected_toys, "inner_toys": inner}
    out = {"label": LABEL, "method": "CLs upper limit with the background nuisance profiled, seeded toys of q-tilde",
           "n_obs": n, "b": b, "sigma_b": sig, "cl": cl, "toys": toys, "seed": seed, "observed_upper_limit": obs,
           "observed_limit_mc_range": mc_range, "observed_limit_mc_range_cl": LIMIT_MC_CL,
           "observed_limit_mc_range_note": ("limits where CLs from the ends of the exact intervals on CLs+b and CLb "
                                            "crosses 1 - cl (the two intervals are independent, so the range covers "
                                            "with probability >= 0.95^2); None: not reached in the scan range")}
    if expected:
        out["expected_under_background_only"] = expected
    # T2 (fault injection, deficits; review r1 B1): CLs = CLs+b / CLb crosses 1 - cl where CLs+b = (1 - cl) CLb. When
    # the toys hold few signal-plus-background toys beyond the observation there, CLs+b is 0 in the toys over much of
    # the scan, CLs reads 0 (or 0/0 when CLb is 0 too) and the bisection can walk to s ~ 0. The limit is then not
    # determined by these toys (incomplete, exit 3), never an ok limit near 0. Two signs, either one suffices: the
    # upper end of the run's own MC range is not reached in the scan (the pessimistic CLs never drops below 1 - cl),
    # or fewer than CLS_MIN_TOYS_AT_LIMIT such toys are expected at the reported limit ((1 - cl) CLb toys).
    _, bo_obs, _ = _cls_at(n, b, sig, obs, u2, g2, u1, g1)
    expected_at_limit = (1.0 - cl) * bo_obs * toys
    out["expected_clsb_toys_at_limit"] = expected_at_limit
    if mc_range[1] is None or expected_at_limit < CLS_MIN_TOYS_AT_LIMIT:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = ["cls-undetermined"]
        out["cls_undetermined"] = (
            "the toys cannot resolve CLs at the limit: "
            + ("the upper end of observed_limit_mc_range is not reached in the scan" if mc_range[1] is None else "")
            + ("; " if mc_range[1] is None and expected_at_limit < CLS_MIN_TOYS_AT_LIMIT else "")
            + (f"(1 - cl) x CLb x toys = {expected_at_limit:.3g} < {CLS_MIN_TOYS_AT_LIMIT:g}"
               if expected_at_limit < CLS_MIN_TOYS_AT_LIMIT else "")
            + f" (CLb at the limit {bo_obs:.3g}, {toys} toys); CLs+b is 0 or a few counts in the toys, so the scan "
            "cannot place the limit; increase --toys or use poisson_diagnostics.py cls-limit for a known background")
    out["note"] = ("both CLs+b and CLb come from toys of the one-sided profile statistic with the nuisance fixed at its "
                   "profiled value for the observed data (a profile construction, not a coverage guarantee); the observed "
                   "limit is a toy-noise-limited estimate from common random numbers and an 18-step scan; the expected "
                   "limits come from background-only pseudo-experiments drawn at the stated b with the auxiliary "
                   "measurement redrawn and use at most 300 inner toys each, so they are coarser than the observed "
                   "limit; CLs over-covers by design; the background is modeled as Gaussian-constrained and bins are "
                   "single (use shape-limit for several nuisances)")
    return out


# ------------------------------------------------------------- shape and multi-nuisance
def _newton_min(f, x0, fixed_first: bool = False, max_iter: int = 60):
    """Minimize f over x (damped Newton, numerical derivatives); returns (x, f(x)) only. Callers that report a result
    use newton_fit, which also returns the convergence verdict (core/stats/fit_diagnostics.py)."""
    r = newton_fit(f, x0, fixed_first, max_iter)
    return r.x, r.fval


def _code4_coefficients(hi: float, lo: float) -> list[float]:
    """a_1..a_6 of f(theta) = 1 + sum a_i theta^i, matching hi^theta and lo^-theta with their first and second
    derivatives at theta = +1 and -1 (HistFactory interpolation code 4)."""
    lh, ll_ = math.log(hi), math.log(lo)
    rows = [[1.0] * 6, [(-1.0) ** i for i in range(1, 7)], [float(i) for i in range(1, 7)],
            [i * (-1.0) ** (i - 1) for i in range(1, 7)], [float(i * (i - 1)) for i in range(1, 7)],
            [i * (i - 1) * (-1.0) ** (i - 2) for i in range(1, 7)]]
    rhs = [hi - 1.0, lo - 1.0, hi * lh, -lo * ll_, hi * lh * lh, lo * ll_ * ll_]
    return [r[0] for r in _solve(rows, [[v] for v in rhs])]


def _interp_norm(theta: float, d: dict) -> float:
    """Normalization factor at theta for asymmetric factors hi (theta = +1) and lo (theta = -1)."""
    hi, lo, code = d["hi"], d["lo"], d["interpolation"]
    if code == "code0":
        return 1.0 + theta * ((hi - 1.0) if theta >= 0 else (1.0 - lo))
    if code == "code1" or abs(theta) >= 1.0:
        return hi ** theta if theta >= 0 else lo ** (-theta)
    return 1.0 + sum(a * theta ** (i + 1) for i, a in enumerate(d["c4"]))


def _interp_shape(theta: float, nom: float, up: float, down: float, code: str) -> float:
    """Additive shift of one bin at theta (code0: piecewise linear; code4p: polynomial inside |theta| < 1)."""
    if code == "code4p" and abs(theta) < 1.0:
        s, a = 0.5 * ((up - nom) + (nom - down)), 0.0625 * ((up - nom) - (nom - down))
        t2 = theta * theta
        return theta * s + t2 * (t2 * (3.0 * t2 - 10.0) + 15.0) * a
    return theta * ((up - nom) if theta >= 0 else (nom - down))


# shape-model sizes (STH-T3.16): toy paths keep the small caps (each toy costs two profile fits); the asymptotic path
# (no toys) accepts ordinary analysis sizes, order question Q10: up to 100 bins x 1e4 expected events per bin
SHAPE_TOY_CAPS = {"bins": 40, "bin_b": 200.0, "total_n": 400}
SHAPE_ASYMPTOTIC_CAPS = {"bins": 100, "bin_b": 1e4, "total_n": 1000000}
SHAPE_MAX_NUISANCES = 8  # shape-limit, shape-significance, shape-gof and contour (each nuisance is profiled per fit)


def _load_shape(doc, asymptotic: bool = False):
    if not isinstance(doc, dict):
        raise LikelihoodError("input must be a JSON object")
    caps = SHAPE_ASYMPTOTIC_CAPS if asymptotic else SHAPE_TOY_CAPS
    raw = doc.get("bins")
    path = "shape-limit asymptotic" if asymptotic else "shape-limit toys"
    if not isinstance(raw, list) or not raw:
        raise LikelihoodError(f"bins must be a list of 1 to {caps['bins']} bins")
    if not 1 <= len(raw) <= caps["bins"]:
        more = "" if asymptotic else (f"; up to {SHAPE_ASYMPTOTIC_CAPS['bins']} bins without toys (asymptotic path), "
                                      "beyond that use the pyhf adapter")
        _caps.exceed(f"{path} bins", len(raw), caps["bins"], LikelihoodError,
                     f"bins must be a list of 1 to {caps['bins']} bins{more}")
    bins = []
    for i, x in enumerate(raw):
        if not isinstance(x, dict):
            raise LikelihoodError(f"bin {i} must be an object with n, b, s")
        n = x.get("n")
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not math.isfinite(n) or n < 0 or n != int(n):
            raise LikelihoodError(f"bin {i}: n must be a non-negative integer")
        bins.append({"n": int(n), "b": _num(x.get("b"), f"bin {i} b", 0.0, caps["bin_b"]), "s": _num(x.get("s"), f"bin {i} s", 0.0, 1e6)})
    if sum(x["s"] for x in bins) <= 0:
        raise LikelihoodError("at least one bin needs a positive signal expectation s")
    if sum(x["n"] for x in bins) > caps["total_n"]:
        hint = "" if asymptotic else "; larger samples run on the asymptotic path (no toys) or with the pyhf adapter"
        _caps.exceed(f"{path} total n", sum(x["n"] for x in bins), caps["total_n"], LikelihoodError,
                     f"total counts above {caps['total_n']} are outside this path's range{hint}")
    nuis = doc.get("nuisances", [])
    if not isinstance(nuis, list):
        raise LikelihoodError("nuisances must be a list of at most 8 entries")
    if len(nuis) > SHAPE_MAX_NUISANCES:
        _caps.exceed("shape-limit nuisances", len(nuis), SHAPE_MAX_NUISANCES, LikelihoodError,
                     f"nuisances must be a list of at most {SHAPE_MAX_NUISANCES} entries")
    parsed = []
    for k, d in enumerate(nuis):
        if not isinstance(d, dict) or d.get("kind") not in ("background_norm", "signal_norm", "background_shape", "signal_shape"):
            raise LikelihoodError(f"nuisance {k}: kind must be background_norm, signal_norm, background_shape or signal_shape")
        if d["kind"].endswith("_norm") and ("hi" in d or "lo" in d):
            code = d.get("interpolation", "code4")
            if code not in ("code0", "code1", "code4"):
                raise LikelihoodError(f"nuisance {k}: interpolation of hi/lo factors must be code0, code1 or code4")
            if _constraint(d, k) != "gaussian" or "sigma" in d:
                raise LikelihoodError(f"nuisance {k}: hi/lo factors take the Gaussian constraint and no sigma")
            hi, lo = _num(d.get("hi"), "hi", 0.0, 10.0, strict_low=True), _num(d.get("lo"), "lo", 0.0, 10.0, strict_low=True)
            parsed.append({"kind": d["kind"], "prior": "gaussian", "hi": hi, "lo": lo, "interpolation": code,
                           "c4": _code4_coefficients(hi, lo)})
        elif d["kind"].endswith("_norm"):
            prior = _constraint(d, k)
            if prior not in ("gaussian", "lognormal", "gamma"):
                raise LikelihoodError(f"nuisance {k}: constraint (or prior) must be gaussian, lognormal or gamma")
            if "interpolation" in d:
                raise LikelihoodError(f"nuisance {k}: interpolation applies to hi/lo factors, not to sigma")
            parsed.append({"kind": d["kind"], "prior": prior, "sigma": _num(d.get("sigma"), "sigma", 0.0, 0.9, strict_low=True)})
        else:
            up, dn = d.get("up"), d.get("down")
            if not isinstance(up, list) or not isinstance(dn, list) or len(up) != len(bins) or len(dn) != len(bins):
                raise LikelihoodError(f"nuisance {k}: up and down must list {len(bins)} per-bin values")
            code = d.get("interpolation", "code0")
            if code not in ("code0", "code4p"):
                raise LikelihoodError(f"nuisance {k}: shape interpolation must be code0 or code4p")
            parsed.append({"kind": d["kind"], "up": [_num(v, "up", 0.0, 1e6) for v in up], "down": [_num(v, "down", 0.0, 1e6) for v in dn],
                           "interpolation": code})
        parsed[-1]["name"] = str(d.get("name", f"nuisance{k}"))
    corr = doc.get("correlation")
    corr_chol = None
    if corr is not None:
        kk = len(parsed)
        if not isinstance(corr, list) or len(corr) != kk or any(not isinstance(r, list) or len(r) != kk for r in corr):
            raise LikelihoodError(f"correlation must be a {kk} x {kk} matrix")
        corr = [[_num(v, "correlation", -1.0, 1.0) for v in r] for r in corr]
        for i in range(kk):
            if abs(corr[i][i] - 1.0) > 1e-9:
                raise LikelihoodError("correlation must have a unit diagonal")
            for j in range(i):
                if abs(corr[i][j] - corr[j][i]) > 1e-9:
                    raise LikelihoodError("correlation must be symmetric")
        if any(d.get("prior") == "gamma" for d in parsed):
            raise LikelihoodError("gamma nuisances cannot be correlated; remove the correlation or the gamma prior")
        corr_chol = _chol_pd(corr)
    if any("mc_stat" in x for x in raw):
        for i, (x, bn) in enumerate(zip(raw, bins)):
            bn["mc_stat"] = _num(x.get("mc_stat", 0.0), f"bin {i} mc_stat", 0.0, 100.0)
            if bn["mc_stat"] > 0 and bn["b"] <= 0:
                raise LikelihoodError(f"bin {i}: mc_stat needs a positive background b")
    return bins, parsed, corr_chol


def _constraint(d: dict, k: int) -> str:
    """The constraint term of a normalization nuisance: "constraint", or its legacy alias "prior" (same meaning here: the
    auxiliary-measurement term of the likelihood, not a Bayesian prior); both given and different is an error."""
    c, p = d.get("constraint"), d.get("prior")
    if c is not None and p is not None and c != p:
        raise LikelihoodError(f"nuisance {k}: constraint {c!r} and its legacy alias prior {p!r} disagree")
    return c if c is not None else (p if p is not None else "gaussian")


def _chol_pd(c):
    return cholesky(c, "correlation matrix of the nuisances", error=LikelihoodError)[0]


EDGE_FACTOR_TOL = 1e-3  # a failed fit whose linear normalization factor ends below this is retried on the factor's bound
EDGE_GUARD_TOL = 1e-2   # an accepted bound refit may leave no other linear factor below this (an unexamined edge)
EDGE_MAX_LINEAR = 4     # linear factors up to which every subset of bounds is tried; above, such a fit stays failed
EDGE_MU_SIZE = 100.0    # a global bound refit with mu sum(s) above this times (sum(n) + 1) has a runaway mu-hat


def _factor_edge(d: dict):
    """Lower end of the domain of a linear normalization factor 1 + sigma theta (a sigma normalization with a Gaussian
    or gamma constraint): the smallest float theta whose factor _ShapeModel._factor still computes as positive, so
    the likelihood is defined there. None for every other nuisance (shapes, log-normal and hi/lo factors)."""
    if not d["kind"].endswith("_norm") or "hi" in d or d.get("prior") == "lognormal":
        return None
    t = -1.0 / d["sigma"]
    while not 1.0 + d["sigma"] * t > 0.0:
        t = math.nextafter(t, math.inf)
    return t


SAME_MINIMUM = 1e-9         # a fit from another start replaces the first only when it ends lower than this
SAME_LIMIT = 1e-3           # relative difference of the two median expected CLs+b limits of shape-limit above which one of them is wrong
CONTOUR_TOL = 1e-3          # change of q at a contour point, by the search for other minima, above which the contour is traced again
KNOWN_STARTS = 3            # known minima from which a conditional fit of the data starts, those nearest in mu
FOLLOWED = 3                # root searches along the known minima before every fit looks for others (_ShapeModel.searched)
FAR_FIT = 32.0              # rise (8 sigma) of a conditional fit above which the result warns, as intervals.FAR_FIT


class _ShapeModel:
    def __init__(self, bins, nuis, corr_chol=None):
        self.n = [x["n"] for x in bins]
        self.b = [x["b"] for x in bins]
        self.s = [x["s"] for x in bins]
        self.nuis = nuis
        self.k = len(nuis)
        self.chol = corr_chol
        self.gamma = [d["kind"].endswith("_norm") and d.get("prior") == "gamma" for d in nuis]
        self.tau = [1.0 / d["sigma"] ** 2 if g else 0.0 for d, g in zip(nuis, self.gamma)]
        # Barlow-Beeston-lite: per-bin factor gamma_i on the background, Gaussian constraint of relative width
        # mc_stat_i / b_i, observed at 1 (aux[k + i]); profiled in closed form inside nll
        self.mc_rel = [x.get("mc_stat", 0.0) / x["b"] if x.get("mc_stat", 0.0) > 0 else 0.0 for x in bins] \
            if any(x.get("mc_stat", 0.0) > 0 for x in bins) else None
        self.log = FitLog()  # every fit and its verdict, by context (observed data or toys)
        self.known: dict = {}          # counts of the data or their Asimov set -> [(mu, theta)] of the lowest minima seen
        self.follow = False            # True inside a root search: the fits start at the known minima and look for no others
        self.several = False           # several minima of the data or the Asimov set were seen
        self.lowest_end = math.inf   # the lowest -ln L that the last search saw (_others, _check_end)
        self.kinks = [j for j, d in enumerate(nuis) if d.get("interpolation", "code0" if d["kind"].endswith("_shape") else "") in
                      ("code0", "code1")]
        self.unsearched = False      # the search for other minima could not start at some fit
        self.heights: dict = {}        # counts -> the lowest global -ln L seen
        self.far = False               # a fit lies more than intervals.FAR_FIT above it
        self.better_global: dict = {}  # counts -> a global fit better than the one a caller passed to q
        # nuisance bounds (FIX-SHAPE-LIMIT-INNERFIT): the lower end of each linear normalization factor's domain, and
        # the valid minima found there, by context: counts by regime and the nuisances that were on the bound
        self.edge = [_factor_edge(d) for d in nuis]
        self.bound_minima: dict = {}

    @property
    def same_side(self) -> tuple:
        """The nuisances whose up and down variations lie on one side in some bin (model_spec.same_side)."""
        from core.stats.model_spec import same_side

        def one_side(d) -> bool:
            if d["kind"].endswith("_shape"):
                base = self.b if d["kind"] == "background_shape" else self.s
                return any(same_side(u - v, w - v) for u, w, v in zip(d["up"], d["down"], base))
            return "hi" in d and same_side(d["hi"] - 1.0, d["lo"] - 1.0)
        return tuple(d["name"] for d in self.nuis if one_side(d))

    def aux_obs(self):
        return [t if g else 0.0 for g, t in zip(self.gamma, self.tau)] + ([1.0] * len(self.b) if self.mc_rel else [])

    def _factor(self, d, t):
        """Normalization factor at the nuisance value t. A factor too large for a float (a log-normal exp(sigma t) or a
        code1 hi**t at a huge t that a fit step proposed) is +inf, which nll treats as outside the domain (INVALID),
        so the fit backs off or is judged failed instead of raising OverflowError (FIX-SHAPE-FACTOR-OVERFLOW)."""
        try:
            if "hi" in d:
                return _interp_norm(t, d)
            if d["kind"].endswith("_norm") and d.get("prior") == "lognormal":
                return math.exp(d["sigma"] * t)
        except OverflowError:
            return math.inf
        return 1.0 + d["sigma"] * t

    def constraint(self, th, aux):
        if self.k == 0:
            return 0.0
        if any(abs(t) > SQUARES[1] for t in th):        # its square leaves the range of a double
            return INVALID
        total = 0.0
        gauss_idx = [i for i in range(self.k) if not self.gamma[i]]
        if self.chol is not None:
            r = [th[i] - aux[i] for i in range(self.k)]
            # solve L y = r, then 0.5 |y|^2 = 0.5 r^T C^-1 r
            y = []
            for i in range(self.k):
                y.append((r[i] - sum(self.chol[i][j] * y[j] for j in range(i))) / self.chol[i][i])
            total += 0.5 * sum(v * v for v in y)
        else:
            total += 0.5 * sum((th[i] - aux[i]) ** 2 for i in gauss_idx)
        for i in range(self.k):
            if self.gamma[i]:
                f = self._factor(self.nuis[i], th[i])
                if not f > 0.0:
                    return INVALID
                total -= aux[i] * math.log(f) - self.tau[i] * f
        return total

    def parts(self, mu, th):
        """Signal (times mu) and background per bin at the nuisance values th, before the MC-statistics factors."""
        ss, bs = self._parts(th)
        return [mu * a for a in ss], bs

    def expected(self, mu, th):
        ss, bs = self.parts(mu, th)
        return [a + c for a, c in zip(ss, bs)]

    def mc_gammas(self, mu, th, ns, aux):
        """Profiled MC-statistics factors gamma_i at (mu, th) (all 1 without mc_stat)."""
        if not self.mc_rel:
            return [1.0] * len(self.b)
        ss, bs = self.parts(mu, th)
        out = []
        for i, (n, sv, bv, d) in enumerate(zip(ns, ss, bs, self.mc_rel)):
            g0 = aux[self.k + i]
            out.append(_b_hat(n, sv, g0 * bv, d * bv) / bv if d > 0 and bv > 0 else 1.0)
        return out

    def _parts(self, th):
        bs, ss = list(self.b), list(self.s)
        for t, d in zip(th, self.nuis):
            if d["kind"].endswith("_shape"):
                base = self.b if d["kind"] == "background_shape" else self.s
                tgt = bs if d["kind"] == "background_shape" else ss
                for i in range(len(base)):
                    tgt[i] += _interp_shape(t, base[i], d["up"][i], d["down"][i], d["interpolation"])
        for t, d in zip(th, self.nuis):
            if d["kind"] == "background_norm":
                f = self._factor(d, t)
                bs = [v * f for v in bs]
            elif d["kind"] == "signal_norm":
                f = self._factor(d, t)
                ss = [v * f for v in ss]
        return ss, bs

    def nll(self, mu, th, ns, aux):
        """Negative log-likelihood; INVALID (+inf) outside the model's domain: a non-finite parameter, a normalization
        factor <= 0 or +inf (overflow), a negative or non-finite Poisson mean, or a zero mean with events (audit F01)."""
        total = 0.0
        if not math.isfinite(mu) or not all(math.isfinite(t) for t in th):
            return INVALID
        if any(d["kind"].endswith("_norm") and not 0.0 < self._factor(d, t) < math.inf for t, d in zip(th, self.nuis)):
            return INVALID
        if self.mc_rel:
            ss, bs = self.parts(mu, th)
            for i, (n, sv, bv, d) in enumerate(zip(ns, ss, bs, self.mc_rel)):
                if d > 0 and bv > 0:
                    b0, sg = aux[self.k + i] * bv, d * bv
                    v = _ll1(n, sv, _b_hat(n, sv, b0, sg), b0, sg)
                else:
                    v = _lnl(n, sv + bv)
                if v <= NEG / 2:
                    return INVALID
                total -= v
            return total + self.constraint(th, aux)
        for n, nu in zip(ns, self.expected(mu, th)):
            if not math.isfinite(nu) or nu < 0.0 or (nu == 0.0 and n > 0):
                return INVALID
            if nu == 0.0:
                continue
            total -= (n * math.log(nu) if n > 0 else 0.0) - nu
        return total + self.constraint(th, aux)

    def cond(self, mu, ns, aux, start=None):
        th0 = list(start) if start else [0.0] * self.k
        if self.k == 0:
            val = self.nll(mu, [], ns, aux)
            self.log.record(_verdict_no_free(val))
            return [], val
        def f(x):
            return self.nll(mu, x, ns, aux)

        def fit(x0):
            r = newton_fit(f, x0)
            return r if r.ok else self._kink_fit(f, self._edge_fit(f, r, 0), 0)
        r = fit(th0)
        if self.log.context != "toy":
            near = sorted(self.known.get(tuple(ns), ()), key=lambda q: abs(q[0] - mu))[:KNOWN_STARTS]
            for th in dict.fromkeys(tuple(q[1]) for q in near):
                again = fit(list(th))
                if again.ok and (not r.ok or again.fval < r.fval - SAME_MINIMUM):
                    r = again
            if not self.follow or not r.ok:
                for x in self._others(f, r, ns, mu):
                    again = fit(x)
                    if again.ok and (not r.ok or again.fval < r.fval - SAME_MINIMUM):
                        r = again
                self._check_end(r.fval)
                self.known.setdefault(tuple(ns), []).append((mu, list(r.x)))
                self.far = self.far or r.fval - self.heights.get(tuple(ns), math.inf) > FAR_FIT
        r = self.log.record(r)
        return r.x, r.fval

    def _others(self, f, r, ns, mu=None, lower=None) -> list:
        """Starts for another fit of the data: the lowest point that the search of intervals.py (other_minima) finds below the fit r of
        f, or its certified fit when r failed."""
        from core.stats import intervals as iv
        x = list(r.x)
        found = iv._Lowest(f, list(range(len(x))), lower or [None] * len(x), [None] * len(x), [len(x) - self.k + j for j in self.kinks])
        if not found.attempt(x):
            if not r.ok:                    # the fit is reported as failed
                return []
            found.best = iv.Fit(x, r.fval, True)        # accepted by other rules, for example on a bound: the search starts from it
        best, low = found.best, self.heights.get(tuple(ns), math.inf)
        ends = iv.other_minima(found, {len(x) - self.k + j: (0.0, 1.0) for j in range(self.k)}, lambda v: math.sqrt(2.0 * max(v - low, 0.0)))
        self.unsearched = self.unsearched or found.unsearched
        lowest = cast(Any, found.best)
        own = [e for e in iv.minima.distinct(ends, found.free) if e[0] <= lowest.nll + iv.FAR_END]
        self.several = self.several or len(own) > 1
        self.lowest_end = min(e[0] for e in ends) if ends else math.inf
        if lowest is not best or not r.ok:
            return [lowest.x]
        return [e[1] for e in ends if e[0] < r.fval - DNLL_TOL][:iv.MAX_ATTEMPTS]   # not certified there: the fits of this model try

    def _check_end(self, val) -> None:
        """A fit of the data that stays above a point the search has seen is not the minimum: it is refused."""
        from core.stats import intervals as iv
        if self.lowest_end < val - iv.LOWER_TOL:
            self.log.fail("refused_start_is_lower")
        self.lowest_end = math.inf

    def _edge_fit(self, f, r, off, mu_max=None):
        """r failed against the lower end of a linear normalization factor's domain (1 + sigma theta -> 0, for example
        a background normalization that the data pull to zero further than its Gaussian constraint allows for a
        positive factor): the minimum over the closed domain may then lie on that bound, where the interior verdict
        cannot hold (its central differences leave the domain). Tried only when some linear factor ended below
        EDGE_FACTOR_TOL. With one linear factor that nuisance is placed on its bound (self.edge); with two to
        EDGE_MAX_LINEAR every nonempty subset of the linear factors is placed in turn (the stopped fit's nearest edge
        need not be the minimum's), and the accepted candidate with the lowest -ln L is kept; with more, r stays
        failed. A candidate refits the other coordinates on its bounds (newton_fit verdict) and is accepted only when
        that refit converged, its value is not above r's by more than DNLL_TOL, mu (off = 1) is neither negative nor
        above mu_max (a mu-hat that runs away, as when a linear signal factor goes to 0 with mu -> inf: no minimum),
        no other linear factor ends below EDGE_GUARD_TOL (an edge it left unexamined), and the first- and second-order
        KKT conditions hold on its bounds (boundary_minimum). Otherwise r is returned unchanged and its failure is
        recorded. off: the index of the first nuisance in r.x (0 for a conditional fit, 1 for a global fit whose x[0]
        is mu)."""
        if not math.isfinite(r.fval):
            return r
        lin = [i for i, e in enumerate(self.edge) if e is not None]
        if not any(self._factor(self.nuis[i], r.x[off + i]) < EDGE_FACTOR_TOL for i in lin):
            return r
        if len(lin) == 1:
            subsets = [lin]
        elif len(lin) <= EDGE_MAX_LINEAR:
            subsets = [[i for b, i in enumerate(lin) if mask >> b & 1] for mask in range(1, 2 ** len(lin))]
        else:
            return r
        best = None
        for sub_set in subsets:
            c = self._edge_candidate(f, r, [off + i for i in sub_set], off, lin, mu_max)
            if c is not None and (best is None or c[0].fval < best[0].fval):
                best = c
        if best is None:
            return r
        self._note_bound(best[1], best[2])
        return best[0]

    def _kink_fit(self, f, r, off):
        """r, or for a refused r the certified fit with nuisances on the kink of their piecewise interpolation (intervals.at_kinks)."""
        from core.stats import intervals as iv
        kinks = [off + j for j in self.kinks]
        if r.ok or not kinks or not math.isfinite(r.fval):
            return r
        n = len(r.x)
        got = iv.at_kinks(f, r.x, kinks, list(range(n)), [None] * n, [None] * n)
        if got is None or got.nll > r.fval + DNLL_TOL:
            return r
        self.log.events["minimum_on_a_kink"] += 1
        return FitResult(list(got.x), got.nll, "converged", [], r.iterations, 0.0, "kink")

    def _edge_candidate(self, f, r, on, off, lin, mu_max):
        """One placement of _edge_fit: the coordinates `on` on their bounds; (FitResult, regime, nuisance indices) or
        None when a condition of _edge_fit fails."""
        x = list(r.x)
        for j in on:
            x[j] = self.edge[j - off]
        for i in lin:   # a free linear factor that the stopped fit left near its own edge restarts at nominal
            if off + i not in on and self._factor(self.nuis[i], x[off + i]) < EDGE_GUARD_TOL:
                x[off + i] = 0.0
        free = [j for j in range(len(x)) if j not in on]
        sub = None
        if free:
            def g(z):
                w = list(x)
                for a, j in enumerate(free):
                    w[j] = z[a]
                return f(w)
            sub = newton_fit(g, [x[j] for j in free])
            if not sub.ok:
                return None
            for a, j in enumerate(free):
                x[j] = sub.x[a]
            val = sub.fval
        else:
            val = f(x)
        if not math.isfinite(val) or val > r.fval + DNLL_TOL or (off and x[0] < 0.0):
            return None
        if off and mu_max is not None and not x[0] <= mu_max:
            return None
        if any(off + i not in on and self._factor(self.nuis[i], x[off + i]) < EDGE_GUARD_TOL for i in lin):
            return None
        bounds = [self.edge[j - off] for j in on]
        bm = boundary_minimum(f, x, on if len(on) > 1 else on[0], bounds if len(on) > 1 else bounds[0],
                              free_verified=True)
        if not bm.ok:
            return None
        return (FitResult(x, val, "converged", [], r.iterations + (sub.iterations if sub else 0),
                          sub.edm if sub else 0.0, "nuisance_bound", list(sub.warnings) if sub else [],
                          sub.hessian if sub else None), bm.regime, [j - off for j in on])

    def _note_bound(self, regime, idx):
        """Count a valid minimum on a nuisance bound in the current context (fit_diagnostics nuisance_bound_minima)."""
        rec = self.bound_minima.setdefault(self.log.context, {"parameters": []})
        rec[regime] = rec.get(regime, 0) + 1
        for i in idx:
            if self.nuis[i]["name"] not in rec["parameters"]:
                rec["parameters"].append(self.nuis[i]["name"])

    def _glob_from(self, ns, aux, x0):
        """Global fit over mu >= 0 from x0 = [mu] + theta. An unconstrained optimum below 0 is replaced by the
        conditional fit at the boundary mu = 0, which is checked by the KKT condition, not by an interior Hessian.
        The search runs in mu / _mu_unit, so it does not depend on the unit of the signal yields."""
        u = self._mu_unit(ns)

        def scaled(v):
            return self.nll(v[0] * u, v[1:], ns, aux)
        r = resolved_fit(scaled, [x0[0] / u, *x0[1:]])
        # a search that stalls against the domain edge at mu ~ 0 (for example b = 0 and n = 0: mu < 0 gives a negative
        # mean) has its optimum on the boundary: judge it there by KKT, not as a failed interior fit (STH-T3.11)
        at_edge = not r.ok and r.x[0] * u <= 1e-6 / max(sum(self.s), 1e-300) and math.isfinite(r.fval)
        if r.x[0] < 0.0 or not math.isfinite(r.fval) or at_edge:
            th, val = self.cond(0.0, ns, aux, r.x[1:] if math.isfinite(r.fval) else None)
            # first- and second-order conditions (R7a): the conditional fit at mu = 0 has judged the free nuisances
            # (free_verified); a weakly active bound needs the full Hessian, mu included, positive definite
            on = [1 + i for i, (t, e) in enumerate(zip(th, self.edge)) if e is not None and t == e]
            if on:   # that fit ended on nuisance bounds (_edge_fit): judge mu = 0 together with them
                bm = boundary_minimum(scaled, [0.0] + list(th), [0] + on,
                                      [0.0] + [self.edge[j - 1] for j in on],
                                      scale=[max(sum(self.s), 1e-300) * u] + [1.0] * len(on), free_verified=True)
            else:
                bm = boundary_minimum(scaled, [0.0] + list(th), 0, 0.0,
                                      scale=max(sum(self.s), 1e-300) * u, free_verified=True)
            if bm.ok:
                self.log.events["boundary_kkt_ok"] += 1
                self.log.boundary_minimum(bm.regime)   # by context: the boundary-minimum ledger item (R7b)
                if bm.regime == "weakly-active":
                    self.log.events["boundary_weakly_active"] += 1
                if bm.needs_profile_scan:
                    self.log.events["boundary_hessian_singular"] += 1
            else:
                # -ln L falls from mu = 0 inwards: the minimum with mu > 0 that the first search ran past
                again = self._kink_fit(scaled, resolved_fit(scaled, [1.0, *th], [0.0] + [None] * self.k, [None] * (1 + self.k)), 1)
                if again.ok and again.x[0] > 0.0 and again.fval < val:
                    self.log.events["restarted_from_the_bound"] += 1
                    self.log.record(again)
                    return again.x[0] * u, again.x[1:], again.fval
                self.log.fail(bm.reasons[0])
            return 0.0, th, val
        if not r.ok:
            r = self._edge_fit(scaled, r, 1, EDGE_MU_SIZE * (sum(ns) + 1.0) / max(sum(self.s), 1e-300) / u)
            r = self._kink_fit(scaled, r, 1)
        self.log.record(r)
        return r.x[0] * u, r.x[1:], r.fval

    def _mu_unit(self, ns):
        """The statistical error of mu, roughly: 1 / sqrt(sum s^2 / (max(n, b) + 1)); 1 without a signal."""
        info = sum(s * s / (max(n, b) + 1.0) for s, b, n in zip(self.s, self.b, ns))
        return 1.0 / math.sqrt(info) if info > 0.0 else 1.0

    def glob(self, ns, aux, start=None):
        mu0 = max((sum(ns) - sum(self.b)) / max(sum(self.s), 1e-300), 0.1 * self._mu_unit(ns))
        before = self.log.refused()
        g = self._glob_from(ns, aux, list(start) if start else [mu0] + [0.0] * self.k)
        refused = self.log.failures() > before[0]           # this fit; one that ends lower and is accepted takes its place
        if self.log.context == "toy" or not self.k:
            return g
        u = self._mu_unit(ns)                       # the data, or their Asimov set: is there a lower minimum?
        here = FitResult([g[0] / u, *g[1]], g[2], "converged")
        for x in self._others(lambda v: self.nll(v[0] * u, v[1:], ns, aux), here, ns, None, [0.0] + [None] * self.k):
            failures = self.log.failures()
            again = self._glob_from(ns, aux, [x[0] * u, *x[1:]])
            if again[2] < g[2] - SAME_MINIMUM:
                g = again
                if refused and self.log.failures() == failures:
                    self.log.superseded(before)
                    refused = False
        self._check_end(g[2])
        self.heights[tuple(ns)] = min(g[2], self.heights.get(tuple(ns), math.inf))
        self.known.setdefault(tuple(ns), []).append((g[0], list(g[1])))
        return g

    def searched(self, limits, sets, equations) -> list:
        """limits(), a list of roots in mu of q on the data sets sets[i] (counts), each checked by the search for other minima: the root
        searches follow the known minima (follow), and are repeated while the search at a root finds a lower fit there, or while the root
        does not solve equations[i](mu) = 0 with these fits (a followed fit in a higher minimum makes a false step in q)."""
        aux = self.aux_obs()

        def solved(values) -> bool:
            return not self.k or all(iv.solves(f, m, 0.0, max(values)) for m, f in zip(values, equations))
        from core.stats import intervals as iv
        for _ in range(FOLLOWED):
            self.follow = True
            try:
                values = limits()
                at = [(m, ns, self.cond(m, ns, aux)[1]) for m, used in zip(values, sets) for ns in used if self.k]
            finally:
                self.follow = False
            if self.better_global:          # the best fit was not the lowest: the caller begins again with the lower one
                return values
            if not [m for m, ns, before in at if self.cond(m, ns, aux)[1] < before - DNLL_TOL] and solved(values):
                return values
        values = limits()
        if not self.better_global and not solved(values):
            self.log.fail("limit_does_not_solve_its_equation")
        return values

    def minima_warnings(self) -> list:
        """The warnings of a result on the data about other minima (intervals.minima_messages)."""
        from core.stats import intervals as iv
        return iv.minima_messages(self.several, self.same_side, (), self.far, iv.TEMPLATE_RATE.format(1), self.unsearched)

    def q(self, mu, ns, aux, g=None):
        """q-tilde_mu = 2 (conditional NLL at mu - global NLL), 0 when mu-hat > mu. A conditional minimum below the
        global one by more than DNLL_TOL means the global fit missed its minimum (audit T05): the global fit is redone
        from the conditional point and, if the violation remains, the failure is recorded instead of clipping q."""
        mu_hat, _, val = g if g else self.glob(ns, aux)
        if mu_hat > mu:
            return 0.0
        th_c, cval = self.cond(mu, ns, aux)
        if cval < val - DNLL_TOL:
            self.log.events["global_refit"] += 1
            g2 = self._glob_from(ns, aux, [mu] + list(th_c))
            if g2[2] < val - DNLL_TOL:          # a better global minimum: use it here and keep it for the caller
                mu_hat, val = g2[0], g2[2]
                key = tuple(ns)
                if g is not None and (key not in self.better_global or g2[2] < self.better_global[key][2]):
                    self.better_global[key] = g2
            if cval < val - DNLL_TOL:
                self.log.fail("global_above_conditional")
            if mu_hat > mu:
                return 0.0
        return max(0.0, 2.0 * (cval - val))


def _warn_minima(out: dict, model: _ShapeModel) -> None:
    if model.minima_warnings():
        out.setdefault("warnings", []).extend(model.minima_warnings())


def _verdict_no_free(val):
    from core.stats.fit_diagnostics import FitResult
    return FitResult([], val, "converged" if math.isfinite(val) else "failed", [] if math.isfinite(val) else ["invalid_domain"])


def _fit_summary(log: FitLog, toys_run: int = 0, toys_failed: int = 0, bound_minima: dict | None = None) -> dict:
    """fit_diagnostics block of a result, and the status it implies: failed when any fit on the observed data (or
    its Asimov data) failed; incomplete when only toy fits failed (the toy quantities are then bounded, not
    estimated); ok otherwise. bound_minima (a _ShapeModel's): the valid minima on the lower bound of a linear
    normalization factor, by context, listed as nuisance_bound_minima only when there is one."""
    s = log.summary()
    status = "failed" if s["observed"]["failed"] else ("incomplete" if toys_failed else "ok")
    out = {"status": status, "observed": s["observed"], "toy": s["toy"], "events": s["events"],
           "criterion": "EDM <= 1e-5 with a positive-definite Hessian (interior), KKT at mu = 0 (boundary; first and "
                        "second order), global NLL <= conditional NLL + 1e-4 (core/stats/fit_diagnostics.py)"}
    if toys_run:
        out["toys_with_a_failed_fit"] = toys_failed
        out["toys_run"] = toys_run
    if bound_minima:
        out["nuisance_bound_minima"] = {
            **{c: dict(v) for c, v in bound_minima.items()},
            "criterion": "a fit stopped where a linear normalization factor 1 + sigma theta reaches 0 (the lower end "
                         "of its domain) is a minimum there when the other parameters, refitted on that bound, "
                         "converge, its -ln L is not above the stopped fit's by more than 1e-4, and the first- and "
                         "second-order KKT conditions hold (core/stats/fit_diagnostics.py boundary_minimum)"}
    return out


CALIBRATION_CL = 0.99  # the asymptotic gate's toy interval (T10): fixed before any comparison was made
LIMIT_MC_CL = 0.95     # exact intervals on CLs+b and CLb propagated to the toy CLs limit (T11); the CLs range takes
                       # the extremes of the two independent intervals, so it covers with probability >= 0.95^2 = 0.90


def _asymptotic_gate(hits: int, toys: int, p_asymptotic: float, what: str, q_obs: float | None = None,
                     failed: int = 0) -> dict:
    """Calibration gate of an asymptotic p-value against seeded toys (audit T10). consistent: p_asymptotic lies in the
    toys' central Clopper-Pearson interval at CALIBRATION_CL; inapplicable: it lies outside, so the asymptotic
    approximation fails here and the toy value is the result; unresolved: no toy reached the observed value and
    p_asymptotic is below the toys' upper bound (more toys needed). The gate says nothing about where it was not run."""
    from core.stats.tail_estimation import clopper_pearson, one_sided_upper
    lo, hi = clopper_pearson(hits, toys, CALIBRATION_CL)
    if q_obs is not None and q_obs <= 0.0:
        # no excess: the statistic sits on its point mass at 0 and every toy reaches it, while the half-chi2 form is
        # quoted as 0.5 by convention; nothing about the approximation is tested here
        verdict = "not-applicable"
    elif failed:
        verdict = "unresolved"      # failed toys could fall on either side: the comparison is not decided
    elif hits == 0 and p_asymptotic <= one_sided_upper(0, toys, CALIBRATION_CL):
        verdict = "unresolved"
    else:
        verdict = "consistent" if lo <= p_asymptotic <= hi else "inapplicable"
    return {"verdict": verdict, "compared": what, "asymptotic_p": p_asymptotic, "toy_interval": [lo, hi],
            "interval_cl": CALIBRATION_CL, "toys": toys, "failed_toys": failed,
            "rule": "asymptotic p inside the toys' central Clopper-Pearson interval; otherwise use the toy result"}


def _toy_p(hits: int, fails: int, toys: int) -> dict:
    """Toy p-value fields: the tail record over all toys, and with failed toys the range [k/N, (k+F)/N] that
    counts every failed toy as below, then as beyond the observed value (no failed toy is discarded)."""
    out: dict[str, Any] = {"toy_tail": toy_tail(hits, toys)}
    if fails:
        out["toy_p_value_range_with_failures"] = [hits / toys, (hits + fails) / toys]
    return out


def _draw_aux(model, th_c, rng, gam_c=None):
    """Auxiliary measurements at the conditional nuisance values: correlated normals, Poisson counts for gamma priors,
    and normals of width mc_stat / b around the conditional MC-statistics factors gam_c."""
    z = [rng.gauss(0.0, 1.0) for _ in range(model.k)]
    if model.chol is not None:
        z = [sum(model.chol[i][j] * z[j] for j in range(i + 1)) for i in range(model.k)]
    aux = []
    for i in range(model.k):
        if model.gamma[i]:
            aux.append(float(_ppf(rng.random(), model.tau[i] * model._factor(model.nuis[i], th_c[i]))))
        else:
            aux.append(th_c[i] + z[i])
    if model.mc_rel:
        aux += [g + d * rng.gauss(0.0, 1.0) for g, d in zip(gam_c, model.mc_rel)]
    return aux


def shape_toy_generator(model, aux_obs, mu: float, kind: str, theta=None, record: list | None = None):
    """generate(rng, index) -> (counts, auxiliary measurements) for a toy_ensemble study of a _ShapeModel at signal
    strength mu, for each ensemble kind of core/stats/toy_ensemble.py (the choice is explicit, there is no default):
    conditional-* use the nuisances profiled on the model's observed counts at mu, with the auxiliary measurements
    redrawn (fluctuated-aux) or fixed at aux_obs; unconditional-prior draws the nuisances from their constraints each
    toy (Gaussian and log-normal: unit normal around aux_obs, correlated if declared; gamma: Gamma(tau, 1/tau);
    MC-statistics factors: normal of width mc_stat / b, truncated at 0) with aux_obs fixed; plug-in fixes the
    nuisances at theta (default nominal 0) with aux_obs fixed. record (optional list): each toy appends its generation
    point [mu, *nuisances], for the ensemble-consistency check of core/stats/applicability.py (R6b)."""
    from core.stats.toy_ensemble import ENSEMBLES, EnsembleError
    if kind not in ENSEMBLES:
        raise EnsembleError(f"ensemble kind must be one of {ENSEMBLES}")
    if kind.startswith("conditional"):
        th_c, _ = model.cond(mu, model.n, aux_obs)
        gam_c = model.mc_gammas(mu, th_c, model.n, aux_obs)
    elif kind == "plug-in":
        th_c = list(theta) if theta is not None else [0.0] * model.k
        gam_c = [1.0] * len(model.b)
    else:
        th_c, gam_c = None, None

    def generate(rng, index):
        if kind == "unconditional-prior":
            z = [rng.gauss(0.0, 1.0) for _ in range(model.k)]
            if model.chol is not None:
                z = [sum(model.chol[i][j] * z[j] for j in range(i + 1)) for i in range(model.k)]
            th = []
            for i in range(model.k):
                if model.gamma[i]:
                    f = rng.gammavariate(model.tau[i], 1.0 / model.tau[i])
                    th.append((f - 1.0) / model.nuis[i]["sigma"])
                else:
                    th.append(aux_obs[i] + z[i])
            gam = [max(1.0 + d * rng.gauss(0.0, 1.0), 0.0) for d in model.mc_rel] if model.mc_rel else [1.0] * len(model.b)
        else:
            th, gam = th_c, gam_c
        if record is not None:
            record.append([mu, *th])
        ss, bs = model.parts(mu, th)
        ns = [_ppf(rng.random(), max(a + g * c, 0.0)) for a, g, c in zip(ss, gam, bs)]
        aux = _draw_aux(model, th, rng, gam) if kind == "conditional-fluctuated-aux" else list(aux_obs)
        return ns, aux
    return generate


def shape_q_evaluator(model, mu: float):
    """evaluate((counts, aux), index) -> q-tilde_mu with a full global and conditional refit of the toy; a toy whose
    fits fail raises ToyFailure("fit_failed") instead of returning a number."""
    from core.stats.toy_ensemble import ToyFailure

    def evaluate(data, index):
        ns, aux = data
        model.log.context = "toy"
        before = model.log.failures("toy")
        try:
            q = model.q(mu, ns, aux)
        finally:
            model.log.context = "observed"
        if model.log.failures("toy") > before:
            raise ToyFailure("fit_failed")
        return q
    return evaluate


def _log_cls_crossing(grid, values, alpha: float):
    """First crossing of CLs = alpha on a grid of mu (CLs = 1 at mu = 0), interpolated linearly in log CLs between the
    grid points that bracket it; None when the curve never falls below alpha."""
    prev_mu, prev = 0.0, 1.0
    for mu, v in zip(grid, values):
        if v < alpha:
            lp, lv = math.log(max(prev, 1e-300)), math.log(max(v, 1e-300))
            return prev_mu + (mu - prev_mu) * (lp - math.log(alpha)) / (lp - lv) if lp != lv else mu
        prev_mu, prev = mu, v
    return None


def _toy_cls(model, aux0, g_obs, cl: float, toys: int, seed: int, hi: float, points: int,
             record: ToyRecord | None = None) -> dict:
    """Toy-based CLs on a grid of mu in (0, hi]: at each mu, q-tilde_mu of the data against seeded toys generated at
    (mu, nuisances profiled on the data at mu) for CLs+b and at (0, nuisances profiled at mu = 0) for CLb, with the
    auxiliary measurements redrawn. The same toy seeds are used at every mu (common random numbers). Expected limits
    come from the same toys: for band N the b-only quantile q_N with P(q >= q_N | b) = Phi(N) replaces the observed q.
    Each limit is the first crossing of CLs = 1 - cl, interpolated linearly in log CLs between grid points."""
    nd, alpha = NormalDist(), 1.0 - cl
    grid = [hi * (i + 1) / points for i in range(points)]
    base = random.Random(seed)
    seeds_sb = [base.getrandbits(63) for _ in range(toys)]
    seeds_b = [base.getrandbits(63) for _ in range(toys)]
    th0, _ = model.cond(0.0, model.n, aux0)
    gam0 = model.mc_gammas(0.0, th0, model.n, aux0)
    curves: dict[str, list[float]] = {"observed": [], **{name: [] for name, _ in BANDS}}
    failed_toys = 0
    counts_rows, cls_lo, cls_hi = [], [], []
    from core.stats.tail_estimation import clopper_pearson
    for mu in grid:
        q_obs = model.q(mu, model.n, aux0, g_obs)
        th_mu, _ = model.cond(mu, model.n, aux0)
        gam_mu = model.mc_gammas(mu, th_mu, model.n, aux0)
        dist = {}
        for key, m_gen, th_c, gam_c, seeds in (("sb", mu, th_mu, gam_mu, seeds_sb), ("b", 0.0, th0, gam0, seeds_b)):
            ss, bs = model.parts(m_gen, th_c)
            mean = [a + g * c for a, g, c in zip(ss, gam_c, bs)]
            qs = []
            model.log.context = "toy"
            keep = record is not None and key == "sb" and record.wants([m_gen, *th_c])
            for sd in seeds:
                rng = random.Random(sd)
                ns = [_ppf(rng.random(), m) for m in mean]
                before = model.log.failures("toy")
                aux = _draw_aux(model, th_c, rng, gam_c)
                if keep and record is not None:   # keep implies a record
                    record.add([m_gen, *th_c], aux or None)
                qs.append(model.q(mu, ns, aux))
                failed_toys += model.log.failures("toy") > before
            model.log.context = "observed"
            dist[key] = sorted(qs)

        def frac_ge(values, q):
            return sum(v >= q - 1e-12 for v in values) / len(values)

        def cls_at(q):
            return frac_ge(dist["sb"], q) / max(frac_ge(dist["b"], q), 1.0 / toys)
        curves["observed"].append(cls_at(q_obs))
        k_sb = sum(v >= q_obs - 1e-12 for v in dist["sb"])
        k_b = sum(v >= q_obs - 1e-12 for v in dist["b"])
        lo_sb, hi_sb = clopper_pearson(k_sb, toys, LIMIT_MC_CL)
        lo_b, hi_b = clopper_pearson(k_b, toys, LIMIT_MC_CL)
        cls_lo.append(lo_sb / hi_b)
        cls_hi.append(hi_sb / lo_b if lo_b > 0 else math.inf)
        counts_rows.append({"mu": mu, "k_sb": k_sb, "k_b": k_b, "n": toys, "cls": k_sb / k_b if k_b else None,
                            "denominator_floored": k_b == 0})
        for name, k in BANDS:
            idx = min(toys - 1, max(0, int(math.floor((1.0 - nd.cdf(k)) * toys))))
            curves[name].append(cls_at(dist["b"][idx]))

    def crossing(values):
        return _log_cls_crossing(grid, values, alpha)
    limits = {name: crossing(vals) for name, vals in curves.items()}
    obs = limits["observed"]
    range_lo, range_hi = crossing(cls_lo), crossing([min(v, 1e300) for v in cls_hi])
    floored = [r["mu"] for r in counts_rows if r["denominator_floored"] and (obs is None or r["mu"] <= obs + hi / points)]
    out = {"observed_upper_limit": obs, "expected": {name: limits[name] for name, _ in BANDS},
           "observed_limit_mc_range": [range_lo, range_hi], "observed_limit_mc_range_cl": LIMIT_MC_CL,
           "grid_step": hi / points, "exceedance_counts": counts_rows,
           "cls_denominator_unresolved_at": floored,
           "observed_limit_resolved": obs is not None and range_hi is not None and not floored,
           "toys_per_hypothesis": toys, "seed": seed, "grid": grid, "cls_observed_on_grid": curves["observed"],
           "binomial_error_on_cls_plus_b_at_alpha": math.sqrt(alpha * (1 - alpha) / toys),
           "toys_with_a_failed_fit": failed_toys, "toys_run": 2 * toys * len(grid)}
    missing = [name for name, v in limits.items() if v is None]
    if missing:
        out["not_reached"] = f"CLs stays above {alpha:g} up to mu = {hi:g} for: {', '.join(missing)} (raise the scan range)"
    return out


CLS_MAX_RUNTIME_S = 600.0  # toy CLs refuses to start when its estimated runtime exceeds this (order question Q10)


def shape_limit(doc: dict, cl: float, toys: int, seed: int, cls_toys: int = 0, cls_points: int = 16,
                cls_max_runtime: float = CLS_MAX_RUNTIME_S, record: ToyRecord | None = None) -> dict:
    asymptotic_only = not toys and not cls_toys
    bins, nuis, corr_chol = _load_shape(doc, asymptotic=asymptotic_only)
    cl = _num(doc.get("cl", cl), "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise LikelihoodError("cl must lie strictly between 0 and 1")
    toys, seed = _seed_toys(toys, seed, allow_zero=True)
    cls_toys = _seed_toys(cls_toys, seed, allow_zero=True)[0]
    if isinstance(cls_points, bool) or not isinstance(cls_points, int) or not 8 <= cls_points <= 60:
        raise LikelihoodError("cls_points must be an integer in [8, 60]")
    model = _ShapeModel(bins, nuis, corr_chol)
    z = NormalDist().inv_cdf(cl)
    aux0 = model.aux_obs()

    def limit(ns):
        g = model.glob(ns, aux0)
        for _attempt in range(3):   # a refit that finds a better global minimum restarts the limit from it
            hi = g[0] + 30.0 * (math.sqrt(sum(ns) + 1.0) + 1.0) / max(sum(model.s), 1e-300) + 20.0 / max(sum(model.s), 1e-300)
            lim = model.searched(lambda g=g, hi=hi: [_bisect(lambda m: model.q(m, ns, aux0, g) - z * z, g[0], hi, 45)], [[ns]],
                                 [lambda m, g=g: math.sqrt(model.q(m, ns, aux0, g)) - z])[0]
            better = model.better_global.pop(tuple(ns), None)
            if better is None:
                return lim, g
            g = better
        model.log.fail("global_minimum_unstable")
        return lim, g
    obs, g_obs = limit(model.n)
    asimov_ns = [float(v) for v in model.b]
    asimov, g_a = limit(asimov_ns)
    out = {"label": LABEL, "method": "multi-bin profile-likelihood upper limit with normalization and shape nuisances",
           "path": "asymptotic (no toys): ordinary sizes, caps SHAPE_ASYMPTOTIC_CAPS" if asymptotic_only else "with toys: caps SHAPE_TOY_CAPS",
           "bins": len(bins), "nuisances": [d["name"] for d in nuis], "cl": cl, "seed": seed, "toys": toys,
           "best_fit_mu": g_obs[0], "best_fit_nuisances": dict(zip([d["name"] for d in nuis], g_obs[1])),
           "asymptotic_observed_upper_limit": obs, "asymptotic_asimov_median_expected_limit": asimov}

    def cls_limits() -> list:
        found.update(_asymptotic_cls_results(lambda m: model.q(m, model.n, aux0, g_obs), lambda m: model.q(m, asimov_ns, aux0, g_a),
                                             cl, max(obs, asimov, 1e-6) * 2.0))
        return [found["asymptotic_observed_cls_upper_limit"], *(v for b in found["asymptotic_expected_limits"].values() for v in b.values())]
    found: dict = {}

    def root_q(m):
        return math.sqrt(model.q(m, asimov_ns, aux0, g_a))

    def observed_cls(m):
        p = _cls_asymptotic(model.q(m, model.n, aux0, g_obs), model.q(m, asimov_ns, aux0, g_a))
        return math.log(p / (1.0 - cl)) if p > 0.0 else -math.inf
    targets = [cls_band_targets(cl, k)[kind] for kind in (0, 1) for _, k in BANDS]
    def medians_agree() -> bool:            # one quantity from two root searches; a minimum that only one of them met sets them apart
        return abs(found["asymptotic_expected_limits"]["clsb"]["median"] - asimov) <= SAME_LIMIT * asimov
    for again in (True, False):
        model.searched(cls_limits, [[model.n, asimov_ns], *[[asimov_ns]] * (2 * len(BANDS))],
                       [observed_cls, *(lambda m, t=t: root_q(m) - t for t in targets)])
        if medians_agree():
            break
        if again:                           # both once more, from the minima that are known now
            obs, g_obs = limit(model.n)
            asimov, g_a = limit(asimov_ns)
            out.update(asymptotic_observed_upper_limit=obs, asymptotic_asimov_median_expected_limit=asimov, best_fit_mu=g_obs[0],
                       best_fit_nuisances=dict(zip([d["name"] for d in nuis], g_obs[1])))
        else:
            model.log.fail("median_expected_limits_disagree")
    out.update(found)
    toy_fails = 0
    if toys:
        q_obs = model.q(obs, model.n, aux0, g_obs)
        th_c, _ = model.cond(obs, model.n, aux0)
        gam_c = model.mc_gammas(obs, th_c, model.n, aux0)
        ss_c, bs_c = model.parts(obs, th_c)
        mean = [a + g * c for a, g, c in zip(ss_c, gam_c, bs_c)]
        rng = random.Random(seed)
        hits = 0
        model.log.context = "toy"
        for _ in _caps.timed_range(toys, "shape-limit toys"):
            ns = [_ppf(rng.random(), m) for m in mean]
            aux = _draw_aux(model, th_c, rng, gam_c)
            if record is not None and record.wants([obs, *th_c]):
                record.add([obs, *th_c], aux or None)
            before = model.log.failures("toy")
            hit = model.q(obs, ns, aux) >= q_obs - 1e-12
            if model.log.failures("toy") > before:
                toy_fails += 1
            else:
                hits += hit
        model.log.context = "observed"
        p = hits / toys
        out.update({"toy_p_value_at_asymptotic_limit": p if hits else None,
                    "binomial_error_on_p": math.sqrt(max(p * (1 - p), 0.0) / toys) if 0 < hits < toys else None,
                    "target_p_value": 1.0 - cl, **_toy_p(hits, toy_fails, toys),
                    "asymptotic_calibration": _asymptotic_gate(hits, toys, 1.0 - cl, "toy p-value at the asymptotic limit vs 1 - cl",
                                                               failed=toy_fails)})
    if cls_toys:
        hi = 1.3 * max(out["asymptotic_observed_cls_upper_limit"], out["asymptotic_expected_limits"]["cls"]["+2sigma"])
        # runtime estimate (STH-T3.11): every toy costs about one q evaluation (a global and a conditional fit) per
        # hypothesis and grid point; time three on the data and extrapolate before starting
        import time
        t0 = time.perf_counter()
        model.follow = True                 # a toy looks for no other minima
        for f in (0.3, 0.6, 0.9):
            model.q(f * hi, model.n, aux0, g_obs)
        model.follow = False
        per_q = (time.perf_counter() - t0) / 3.0
        estimate = per_q * 2 * cls_toys * cls_points
        out["toy_cls_runtime_estimate_s"] = estimate
        if estimate > cls_max_runtime:
            raise LikelihoodError(f"toy CLs with {cls_toys} toys x {cls_points} points x 2 hypotheses is estimated at "
                                  f"{estimate:.0f} s (> {cls_max_runtime:.0f} s): reduce --cls-toys or --cls-points, "
                                  "partition the toys (hep-computing), raise --cls-max-runtime, or use the pyhf adapter")
        out["toy_cls"] = _toy_cls(model, aux0, g_obs, cl, cls_toys, seed, hi, cls_points,
                                  record if not toys else None)
        toy_fails += out["toy_cls"]["toys_with_a_failed_fit"]
    for key in (tuple(model.n), tuple(asimov_ns)):
        if key in model.better_global:   # a better global minimum appeared after the results that used the old one
            model.log.fail("global_minimum_moved_after_use")
    out["fit_diagnostics"] = _fit_summary(model.log, toys + (out["toy_cls"]["toys_run"] if cls_toys else 0), toy_fails,
                                        model.bound_minima)
    out["status"] = out["fit_diagnostics"]["status"]
    _warn_minima(out, model)
    out["constraints"] = {d["name"]: d.get("prior", "gaussian") for d in nuis}
    out["priors"] = out["constraints"]  # legacy key: the frequentist constraint terms, kept for older readers
    out["interpolation"] = {d["name"]: d["interpolation"] for d in nuis if "interpolation" in d}
    out["mc_statistics"] = "barlow-beeston-lite" if model.mc_rel else "none"
    out["correlated_nuisances"] = corr_chol is not None
    out["note"] = ("every nuisance has a unit-width constraint on its parameter theta observed at 0 (Gaussian by default; a "
                   "normalization may be log-normal or gamma with a Poisson auxiliary measurement, and Gaussian-type "
                   "nuisances may carry a correlation matrix; toys redraw the auxiliary measurements, correlated for the "
                   "Gaussian ones and Poisson for gamma), "
                   "shapes use vertical interpolation between the down, nominal and up templates (piecewise linear by default, "
                   "smooth code4p on request; no bin-to-bin correlation beyond what the templates carry), normalizations "
                   "are linear (1 + sigma theta) unless log-normal, gamma or given as hi/lo factors (code4 by default), "
                   "and shape and normalization effects are applied additively then multiplicatively; the asymptotic result "
                   "relies on q-tilde ~ half-chi2, so check the toy p-value at the limit (it should be near 1 - cl); "
                   "asymptotic_observed_upper_limit is the CLs+b-type limit and asymptotic_observed_cls_upper_limit the "
                   "asymptotic CLs limit, with median and 1/2-sigma expected limits for both from the Asimov data set "
                   "(asymptotic_expected_limits); the profile is a "
                   "damped Newton search with numerical derivatives and is slow for many nuisances (toys cost a global "
                   "and a conditional fit each)")
    return out


# ---------------------------------------------------------------------- saturated-model goodness of fit
def _nll_saturated(model, ns, aux) -> float:
    """nll of the saturated model in the same conventions as _ShapeModel.nll: every bin mean equal to its count and
    every constraint at its own maximum (Gaussian terms 0; a gamma term at f = aux / tau; MC factors absorbed)."""
    total = -sum(n * math.log(n) - n for n in ns if n > 0)
    for i in range(model.k):
        if model.gamma[i] and aux[i] > 0:
            total -= aux[i] * math.log(aux[i] / model.tau[i]) - aux[i]
    return total


def _gof_stat(model, ns, aux, mu_fixed):
    """Saturated-model statistic t = 2 (nll at the best fit - nll saturated), and the fit (mu, theta)."""
    if mu_fixed is None:
        mu, th, val = model.glob(ns, aux)
    else:
        mu = mu_fixed
        th, val = model.cond(mu_fixed, ns, aux)
    return max(0.0, 2.0 * (val - _nll_saturated(model, ns, aux))), mu, th


def _q0_shape(model, ns, aux):
    """Discovery statistic of a shape model: q0 = 2 (NLL(mu = 0, theta profiled) - NLL(mu_hat, theta_hat)) for
    mu_hat > 0, else 0 (one-sided)."""
    g = model.glob(ns, aux)
    if g[0] <= 0.0:
        return 0.0, g
    _, c0 = model.cond(0.0, ns, aux)
    return max(0.0, 2.0 * (c0 - g[2])), g


def shape_significance(doc: dict, toys: int, seed: int, record: ToyRecord | None = None) -> dict:
    """Multi-bin discovery significance of the shape model (STH-T3.17): q0 on the data with its asymptotic p-value
    (half chi2, 1 dof: p = 1 - Phi(sqrt(q0))) and, with toys, a toy p-value from background-only toys generated at the
    nuisances profiled at mu = 0 with the auxiliary measurements redrawn (core/stats/tail_estimation.py: a bound when
    no toy exceeds). Toys keep the shape-limit toy caps; without toys the asymptotic caps apply."""
    bins, nuis, corr_chol = _load_shape(doc, asymptotic=not toys)
    toys, seed = _seed_toys(toys, seed, allow_zero=True)
    model = _ShapeModel(bins, nuis, corr_chol)
    aux0 = model.aux_obs()
    q_obs, g = _q0_shape(model, model.n, aux0)
    z = math.sqrt(q_obs)
    out = {"label": LABEL, "method": "multi-bin discovery statistic q0 of the shape model (profile likelihood, mu >= 0)",
           "bins": len(bins), "nuisances": [d["name"] for d in nuis], "toys": toys, "seed": seed,
           "best_fit_mu": g[0], "q0_observed": q_obs,
           "asymptotic_p_value": 0.5 * math.erfc(z / math.sqrt(2.0)), "asymptotic_z": z}
    if toys:
        points: list = []  # generation points of the toys (T2: the ensemble-consistency check reads the first ones)
        gen = shape_toy_generator(model, aux0, 0.0, "conditional-fluctuated-aux", record=points)
        hits, failed = 0, 0
        for i in _caps.timed_range(toys, "shape-significance toys"):
            ns, aux = gen(random.Random(seed * 1000003 + i), i)
            if record is not None and points and record.wants(points[-1]):
                record.add(points[-1], aux or None)
            model.log.context = "toy"
            before = model.log.failures("toy")
            try:
                q, _ = _q0_shape(model, ns, aux)
            finally:
                model.log.context = "observed"
            if model.log.failures("toy") > before:
                failed += 1
                continue
            hits += q >= q_obs - 1e-12
        out.update({"toy_tail": toy_tail(hits, toys - failed) if toys > failed else None, "toys_failed": failed,
                    "toy_ensemble": "conditional-fluctuated-aux at mu = 0"})
    fd = _fit_summary(model.log, toys, out.get("toys_failed", 0), model.bound_minima)
    out["fit_diagnostics"], out["status"] = fd, fd["status"]
    _warn_minima(out, model)
    out["note"] = ("q0 is one-sided (0 when mu_hat <= 0); the asymptotic p-value assumes the half-chi2 distribution "
                   "(Cowan et al. 2011), which needs enough events, so check it with toys at small counts; a scan over "
                   "signal positions needs a look-elsewhere correction (look_elsewhere.py, global_significance.py)")
    return out


def shape_gof(doc: dict, toys: int, seed: int, mu: float | None = None) -> dict:
    """Saturated-model goodness of fit of the shape-limit model, with mu fitted (mu >= 0) or fixed, calibrated by
    seeded toys drawn from the fitted model with the auxiliary measurements redrawn and every toy refitted."""
    from core.stats.statistical_toys import chi2_sf
    bins, nuis, corr_chol = _load_shape(doc)
    toys, seed = _seed_toys(toys, seed, allow_zero=True)
    if mu is not None:
        mu = _num(mu, "mu", 0.0, 1e6)
    model = _ShapeModel(bins, nuis, corr_chol)
    aux0 = model.aux_obs()
    t_obs, mu_hat, th_hat = _gof_stat(model, model.n, aux0, mu)
    ndf = len(bins) - (1 if mu is None else 0)
    out = {"label": LABEL, "method": "saturated-model goodness of fit (Poisson bins and constraint terms), toy-calibrated",
           "bins": len(bins), "nuisances": [d["name"] for d in nuis], "mu": "fitted" if mu is None else mu,
           "best_fit_mu": mu_hat, "best_fit_nuisances": dict(zip([d["name"] for d in nuis], th_hat)),
           "statistic": t_obs, "seed": seed, "toys": toys}
    toy_fails = 0
    if ndf >= 1:
        out["asymptotic_chi2_reference"] = {"ndf": ndf, "p_value": chi2_sf(t_obs, ndf),
                                            "note": "approximate: needs several events in every bin"}
    if toys:
        gam = model.mc_gammas(mu_hat, th_hat, model.n, aux0)
        ss, bs = model.parts(mu_hat, th_hat)
        mean = [a + g * c for a, g, c in zip(ss, gam, bs)]
        rng = random.Random(seed)
        hits = 0
        values = []
        model.log.context = "toy"
        for _ in _caps.timed_range(toys, "shape-gof toys"):
            ns = [_ppf(rng.random(), m) for m in mean]
            before = model.log.failures("toy")
            tv = _gof_stat(model, ns, _draw_aux(model, th_hat, rng, gam), mu)[0]
            if model.log.failures("toy") > before:
                toy_fails += 1
                continue
            values.append(tv)
            hits += tv >= t_obs - 1e-12
        model.log.context = "observed"
        p = hits / toys
        out["toy_p_value"] = p if hits else None
        out["binomial_error_on_p"] = math.sqrt(max(p * (1 - p), 0.0) / toys) if 0 < hits < toys else None
        if hits == 0:
            out["p_value_95_upper_bound"] = 1.0 - 0.05 ** (1.0 / toys)
        out.update(_toy_p(hits, toy_fails, toys))
        values.sort()
        out["toy_statistic_median"] = values[len(values) // 2] if values else None
    out["note"] = ("t = 2 (nll at the best fit - nll of the saturated model), where the saturated model sets every bin "
                   "mean to its count and every constraint term to its maximum, so pulled nuisances add to t; toys are "
                   "drawn from the fitted model with the auxiliary measurements redrawn and refitted one by one; the "
                   "chi-square reference with bins - 1 (mu fitted) or bins (mu fixed) degrees of freedom is an "
                   "approximation that fails at low counts; a good p-value does not show the absence of bias")
    out["fit_diagnostics"] = _fit_summary(model.log, toys, toy_fails, model.bound_minima)
    out["status"] = out["fit_diagnostics"]["status"]
    _warn_minima(out, model)
    return out


# ------------------------------------------------------------------ two parameters of interest
class _TwoPoiModel:
    """nu_i = mu1 S1_i(theta) + mu2 S2_i(theta) + B_i(theta), with the shape-limit nuisances (a signal_norm scales both
    signals; signal shapes are not supported) and optional per-bin MC-statistics factors on B."""

    def __init__(self, bins1, bins2, nuis, chol):
        self.m1, self.m2 = _ShapeModel(bins1, nuis, chol), _ShapeModel(bins2, nuis, chol)
        self.better = None
        self.known: list = []          # (mu1, mu2, theta) of the lowest minima of the fits so far
        self.n, self.k = self.m1.n, self.m1.k

    def means(self, mu1, mu2, th):
        s1, b = self.m1._parts(th)
        s2, _ = self.m2._parts(th)
        return [mu1 * a + mu2 * c for a, c in zip(s1, s2)], b

    def nll(self, mu1, mu2, th, ns, aux):
        m = self.m1
        if not (math.isfinite(mu1) and math.isfinite(mu2) and all(math.isfinite(x) for x in th)):
            return INVALID
        if any(d["kind"].endswith("_norm") and not 0.0 < m._factor(d, x) < math.inf for x, d in zip(th, m.nuis)):
            return INVALID
        sig, bkg = self.means(mu1, mu2, th)
        total = 0.0
        for i, (n, sv, bv) in enumerate(zip(ns, sig, bkg)):
            d = m.mc_rel[i] if m.mc_rel else 0.0
            if d > 0 and bv > 0:
                b0, sg = aux[self.k + i] * bv, d * bv
                v = _ll1(n, sv, _b_hat(n, sv, b0, sg), b0, sg) if sv + b0 > -10 * sg else NEG
            else:
                v = _lnl(n, sv + bv)
            if v <= NEG / 2:
                return INVALID
            total -= v
        return total + m.constraint(th, aux)

    @property
    def log(self) -> FitLog:
        return self.m1.log

    def cond(self, mu1, mu2, ns, aux, start=None, probe=False):
        """Conditional fit at (mu1, mu2). With probe (a contour or Hessian probe, STH-T1.6), a point where no nuisance
        value gives a valid likelihood (some bin mean <= 0) is outside the domain: q = +inf for the root finder,
        counted as an event, not recorded as a failed fit on the observed data."""
        if self.k == 0:
            val = self.nll(mu1, mu2, [], ns, aux)
            if probe and not math.isfinite(val):
                self.log.events["out_of_domain_probes"] += 1
                return [], math.inf
            self.log.record(_verdict_no_free(val))
            return [], val
        def f(x):
            return self.nll(mu1, mu2, x, ns, aux)
        r = newton_fit(f, list(start) if start else [0.0] * self.k)
        if probe and not math.isfinite(r.fval) and start:   # the start may be what is outside: retry from nominal
            r = newton_fit(f, [0.0] * self.k)
        if probe and not math.isfinite(r.fval):
            self.log.events["out_of_domain_probes"] += 1
            return list(start) if start else [0.0] * self.k, math.inf
        # other minima, as _ShapeModel.cond: from the known ones nearest to this point, and outside a root search by the shared search
        u1, u2 = self.m1._mu_unit(ns), self.m2._mu_unit(ns)
        near = sorted(self.known, key=lambda q: math.hypot((q[0] - mu1) / u1, (q[1] - mu2) / u2))[:KNOWN_STARTS]
        starts = [list(x) for x in dict.fromkeys(tuple(q[2]) for q in near)]
        if not self.m1.follow or not r.ok:
            starts += self.m1._others(f, r, ns, mu1)
        for x in starts:
            again = newton_fit(f, x)
            if again.ok and (not r.ok or again.fval < r.fval - SAME_MINIMUM):
                r = again
        r = self.m1._kink_fit(f, r, 0)
        self.known.append((mu1, mu2, list(r.x)))
        self.log.record(r)
        return r.x, r.fval

    def glob(self, ns, aux, start=None):
        u1, u2 = self.m1._mu_unit(ns), self.m2._mu_unit(ns)     # independent of the units of the two signals
        x0 = [start[0] / u1, start[1] / u2, *start[2:]] if start else [1.0, 1.0] + [0.0] * self.k

        def f(v):
            return self.nll(v[0] * u1, v[1] * u2, v[2:], ns, aux)
        r = resolved_fit(f, x0)
        for x in self.m1._others(f, r, ns) if self.k else ():
            again = resolved_fit(f, x)
            r = again if again.ok and (not r.ok or again.fval < r.fval - SAME_MINIMUM) else r
        r = self.m1._kink_fit(f, r, 2)
        self.log.record(r)
        self.m1.heights[tuple(ns)] = min(r.fval, self.m1.heights.get(tuple(ns), math.inf))
        self.known.append((r.x[0] * u1, r.x[1] * u2, list(r.x[2:])))
        return r.x[0] * u1, r.x[1] * u2, r.x[2:], r.fval

    def q(self, mu1, mu2, ns, aux, g=None, probe=False):
        """2 (conditional - global NLL); a conditional minimum below the global one beyond DNLL_TOL triggers a global
        refit from the conditional point and, if it remains, a recorded failure (audit T05). With probe, +inf outside
        the domain (see cond)."""
        g = g if g else self.glob(ns, aux)
        th_c, cval = self.cond(mu1, mu2, ns, aux, g[2], probe)
        if not math.isfinite(cval):
            return math.inf
        if cval < g[3] - DNLL_TOL:
            self.log.events["global_refit"] += 1
            g2 = self.glob(ns, aux, [mu1, mu2] + list(th_c))
            if g2[3] < g[3] - DNLL_TOL and (self.better is None or g2[3] < self.better[3]):
                self.better = g2   # the caller's best fit is stale: profile_contour restarts from this one
            if cval < min(g[3], g2[3]) - DNLL_TOL:
                self.log.fail("global_above_conditional")
            return max(0.0, 2.0 * (cval - min(g[3], g2[3])))
        return max(0.0, 2.0 * (cval - g[3]))


def _load_two_poi(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get("bins"), list):
        raise LikelihoodError("input must be a JSON object with bins")
    for i, x in enumerate(doc["bins"]):
        if not isinstance(x, dict) or "s1" not in x or "s2" not in x:
            raise LikelihoodError(f"bin {i} must give n, b, s1 and s2")
    if any(isinstance(d, dict) and d.get("kind") == "signal_shape" for d in doc.get("nuisances", []) or []):
        raise LikelihoodError("signal_shape nuisances are not supported with two parameters of interest")
    parts = []
    for key in ("s1", "s2"):
        sub = dict(doc, bins=[{**{k: v for k, v in x.items() if k not in ("s1", "s2")}, "s": x[key]} for x in doc["bins"]])
        parts.append(_load_shape(sub))
    (bins1, nuis, chol), (bins2, _, _) = parts
    if len(bins1) < 2:
        raise LikelihoodError("two parameters of interest need at least two bins")
    return bins1, bins2, nuis, chol


def _root_increasing_in_domain(f, lo: float, hi: float, tol: float = 1e-7) -> float:
    """_root_increasing for an f that is +inf outside the likelihood's domain (STH-T1.6): hi is doubled until f(hi) > 0,
    then an infinite f(hi) is bisected back into the domain before the Illinois steps. A ray that meets the domain
    edge (some bin mean <= 0) before f crosses zero is refused, not closed at the edge."""
    fhi = f(hi)
    for _ in range(20):
        if fhi > 0.0:
            break
        lo, hi = hi, 2.0 * hi
        fhi = f(hi)
    else:
        raise LikelihoodError("the contour level lies beyond the scan range")
    for _ in range(200):
        if math.isfinite(fhi):
            return _root_increasing(f, lo, hi, tol)
        if hi - lo < tol * max(1.0, abs(hi)):
            break
        mid = 0.5 * (lo + hi)
        fm = f(mid)
        if fm > 0.0:
            hi, fhi = mid, fm
        else:
            lo = mid
    raise LikelihoodError("the ray reaches the edge of the domain (a bin mean <= 0) before the contour level")


def _trace_contours(model, aux0, g, cls, rays):
    """Hessian covariance at the best fit g and contour points along rays (one pass of profile_contour)."""
    m1h, m2h = g[0], g[1]
    s1, s2 = (max(sum(model.m1.s), 1e-300), max(sum(model.m2.s), 1e-300))
    h1, h2 = 0.05 * math.sqrt(sum(model.n) + 1.0) / s1, 0.05 * math.sqrt(sum(model.n) + 1.0) / s2
    f = lambda a, b: 0.5 * model.q(a, b, model.n, aux0, g, probe=True)
    f11 = (f(m1h + h1, m2h) + f(m1h - h1, m2h)) / h1 ** 2
    f22 = (f(m1h, m2h + h2) + f(m1h, m2h - h2)) / h2 ** 2
    f12 = (f(m1h + h1, m2h + h2) - f(m1h + h1, m2h - h2) - f(m1h - h1, m2h + h2) + f(m1h - h1, m2h - h2)) / (4 * h1 * h2)
    det = f11 * f22 - f12 * f12
    cov = [[f22 / det, -f12 / det], [-f12 / det, f11 / det]] if math.isfinite(det) and det > 0 else None
    sd = (math.sqrt(cov[0][0]), math.sqrt(cov[1][1])) if cov and cov[0][0] > 0 and cov[1][1] > 0 else (1.0 / s1, 1.0 / s2)
    contours, failures = {}, []
    for c in cls:
        level = -2.0 * math.log(1.0 - c)
        pts = []
        for j in range(rays):
            phi = 2.0 * math.pi * j / rays
            u1, u2 = math.cos(phi) * sd[0], math.sin(phi) * sd[1]
            try:
                r = _root_increasing_in_domain(lambda r_: model.q(m1h + r_ * u1, m2h + r_ * u2, model.n, aux0, g, probe=True) - level,
                                               0.0, 2.0 * math.sqrt(level), tol=1e-6)
                pts.append([m1h + r * u1, m2h + r * u2])
            except LikelihoodError as exc:
                failures.append({"cl": c, "angle_deg": 360.0 * j / rays, "reason": str(exc)})
        contours[f"{c:g}"] = {"q_level": level, "points": pts}
    return m1h, m2h, cov, contours, failures


def profile_contour(doc: dict, cls=(0.6827, 0.95), rays: int = 36) -> dict:
    """Best fit of (mu1, mu2) and the profile-likelihood contours q(mu1, mu2) = 2 (min_theta nll - min nll) = level,
    with level the chi-square quantile for 2 degrees of freedom (Wilks), traced along rays from the best fit."""
    bins1, bins2, nuis, chol = _load_two_poi(doc)
    cls = [_num(c, "cl", 0.0, 1.0, strict_low=True) for c in cls]
    if any(c >= 1.0 for c in cls) or not cls:
        raise LikelihoodError("each contour cl must lie strictly between 0 and 1")
    if isinstance(rays, bool) or not isinstance(rays, int) or not 8 <= rays <= 360:
        raise LikelihoodError("rays must be an integer in [8, 360]")
    model = _TwoPoiModel(bins1, bins2, nuis, chol)
    aux0 = model.m1.aux_obs()
    g = model.glob(model.n, aux0)
    if not math.isfinite(g[3]):
        raise LikelihoodError("the global fit failed (no finite likelihood)")
    for attempt in range(FOLLOWED + 1):   # a refit that finds a better global minimum restarts from it (best fit, Hessian, rays)
        model.better = None
        model.m1.follow = attempt < FOLLOWED        # the root searches follow the known minima, the last time every fit looks for others
        try:
            m1h, m2h, cov, contours, failures = _trace_contours(model, aux0, g, cls, rays)
        finally:
            model.m1.follow = False
        # each point with the search for other minima: a lower one moves the contour, which is traced again with it
        moved = [1 for c in contours.values() for a, b in c["points"] if model.better is None and model.k and attempt < FOLLOWED
                 and abs(model.q(a, b, model.n, aux0, g) - c["q_level"]) > CONTOUR_TOL]
        if model.better is None and not moved:
            break
        g = model.better or g
    else:
        model.log.fail("global_minimum_unstable")
    out = {"label": LABEL, "method": "profile-likelihood contours of two signal strengths (Wilks, 2 degrees of freedom)",
           "bins": len(bins1), "nuisances": [d["name"] for d in nuis], "best_fit": {"mu1": m1h, "mu2": m2h},
           "best_fit_nuisances": dict(zip([d["name"] for d in nuis], g[2])), "covariance_from_hessian": cov,
           "contours": contours, "rays": rays}
    fd = _fit_summary(model.log)
    out["fit_diagnostics"], out["status"] = fd, fd["status"]
    warnings = model.m1.minima_warnings()
    if warnings:
        out["warnings"] = warnings
    if failures:
        out["rays_not_closed"] = failures
        if out["status"] == "ok":
            out["status"] = "incomplete"   # an open contour is not a region: exit 3, not ok
    out["note"] = ("each contour point is where the profile statistic q(mu1, mu2), minimized over every nuisance, reaches "
                   "the chi-square 2-dof quantile of the stated cl, found along a ray from the best fit (scaled by the "
                   "Hessian errors), so a non-star-shaped region is not traced; Wilks coverage needs enough events per "
                   "bin and the parameters away from a boundary (the POIs are not bounded here, but every bin's mean "
                   "must stay positive): check it with toys at the true point when counts are low; a ray that does not "
                   "reach the level is listed in rays_not_closed")
    return out


# ------------------------------------------------------------ Berger-Boos construction (approximate implementation)
# Seeded coverage scans that passed (tests/core/test_stats_likelihood_limits.py, HEP_SLOW_TESTS=1; VALIDATION.md):
# every combination of these true values, with the outer/inner toy counts and grid points given here.
BB_VALIDATED_RANGE: dict[str, Any] = {"s": [0.0, 2.0, 5.0], "b": [1.0, 3.0, 8.0], "sigma_b": [0.5, 2.0], "cl": [0.9, 0.95], "beta": 0.01,
                      "outer": 600, "inner": 300, "points": 9}


def _in_validated_range(b, sig, cl, s=None) -> bool:
    r = BB_VALIDATED_RANGE
    ok = min(r["b"]) <= b <= max(r["b"]) and min(r["sigma_b"]) <= sig <= max(r["sigma_b"]) and cl in r["cl"]
    return ok and (s is None or min(r["s"]) <= s <= max(r["s"]))


def _coverage_claim(within: bool) -> dict:
    return {"construction": "Berger-Boos: coverage >= cl for every true background if the supremum is exact",
            "implementation": "approximate",
            "reason": "the supremum is taken over a finite grid of the nuisance and each p-value is estimated with finite toys",
            "validated": ("seeded coverage scan passed in BB_VALIDATED_RANGE" if within else
                          "outside BB_VALIDATED_RANGE: coverage of this implementation is not validated here; run neyman-coverage")}


def _aux_draw(b: float, sig: float, z: float) -> float:
    """Auxiliary measurement drawn from the constraint term of the likelihood, Normal(b0 | b, sig) on the real line
    (no truncation at zero: the likelihood and _q1 accept b0 < 0)."""
    return b + sig * z if sig > 0 else b


def _p_at(n_obs, b0_obs, sig, s, b_true, uniforms, gauss) -> float:
    q_obs = _q1(n_obs, b0_obs, sig, s)
    hits = 0
    for u, z in zip(uniforms, gauss):
        nn = _ppf(u, s + b_true)
        hits += _q1(nn, _aux_draw(b_true, sig, z), sig, s) >= q_obs - 1e-12
    return hits / len(uniforms)


def _bb_grid(b0, sig, beta, points):
    if sig == 0.0:
        return [b0], 0.0
    zb = NormalDist().inv_cdf(1.0 - beta / 2.0)
    lo, hi = max(b0 - zb * sig, 0.0), max(b0 + zb * sig, 0.0)
    if hi <= lo:  # the confidence set lies below b = 0 (b0 far below zero): only the boundary is allowed
        return [lo], beta
    return [lo + (hi - lo) * k / (points - 1) for k in range(points)], beta


def _p_sup(n_obs, b0_obs, sig, s, grid, uniforms, gauss) -> float:
    return max(_p_at(n_obs, b0_obs, sig, s, b, uniforms, gauss) for b in grid)


def _neyman_checks(n, b, sigma_b, cl, beta, toys, seed, points):
    n, b, sig = _inputs1(n, b, sigma_b)
    cl = _num(cl, "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise LikelihoodError("cl must lie strictly between 0 and 1")
    beta = _num(beta, "beta", 0.0, 0.5, strict_low=True)
    if sig > 0 and beta >= 1.0 - cl:
        raise LikelihoodError("beta must be smaller than 1 - cl")
    if isinstance(points, bool) or not isinstance(points, int) or not 3 <= points <= 41:
        raise LikelihoodError("grid points must be an integer in [3, 41]")
    return n, b, sig, cl, beta


def neyman_limit(n: int, b: float, sigma_b: float, cl: float, beta: float, toys: int, seed: int, points: int = 15) -> dict:
    n, b, sig, cl, beta = _neyman_checks(n, b, sigma_b, cl, beta, toys, seed, points)
    toys, seed = _seed_toys(toys, seed)
    grid, used_beta = _bb_grid(b, sig, beta, points)
    rng = random.Random(seed)
    uniforms, gauss = _draws(rng, toys)
    alpha = 1.0 - cl
    lo, hi = max(n - b, 0.0), max(n - b, 0.0) + 8.0 * (math.sqrt(n + 1.0) + sig) + 10.0
    if hi + max(grid) + 6.0 * sig > MAX_MEAN:
        _caps.refuse("Poisson mean", hi + max(grid) + 6.0 * sig, MAX_MEAN, LikelihoodError,
                     f"inputs reach a mean above the script's range ({MAX_MEAN:g})", "numerical-accuracy")
    target = alpha - used_beta
    for _ in range(16):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if _p_sup(n, b, sig, mid, grid, uniforms, gauss) > target else (lo, mid)
    s_bb = 0.5 * (lo + hi)
    s_plug = profile_limit(n, b, sig, cl, toys, seed)["toy_calibrated_upper_limit"]
    within = _in_validated_range(b, sig, cl)
    out = {"label": LABEL, "method": ("upper limit from the Berger-Boos construction over the background nuisance, approximated "
                                      "with a finite nuisance grid and seeded toys"),
           "n_obs": n, "b": b, "sigma_b": sig, "cl": cl, "beta": used_beta, "toys": toys, "seed": seed,
           "nuisance_grid_points": len(grid), "nuisance_range": [min(grid), max(grid)],
           "berger_boos_upper_limit": s_bb, "plug_in_profile_upper_limit": s_plug,
           "ratio_berger_boos_over_plug_in": s_bb / s_plug if s_plug > 0 else None,
           "toy_p_value_error_at_threshold": math.sqrt(max(target * (1.0 - target), 0.0) / toys),
           "bisection_width": hi - lo,
           "coverage_claim": _coverage_claim(within), "within_validated_range": within, "validated_range": BB_VALIDATED_RANGE,
           "note": ("a signal s is excluded when sup over b in the (1 - beta) confidence set of the background of the "
                    "toy p-value of the one-sided profile statistic, plus beta, is at most 1 - cl; with an exact "
                    "supremum and exact p-values the construction covers at least cl for every true background (Berger "
                    "and Boos 1994); this implementation approximates both (a grid over the nuisance, toy p-values with "
                    "the binomial error toy_p_value_error_at_threshold, common random numbers, 16 bisection steps), so "
                    "its coverage is an approximation, checked by seeded scans only within validated_range; it "
                    "over-covers in those scans (a longer limit than the plug-in profile); the auxiliary measurement "
                    "in the toys is drawn from the same Gaussian constraint as the likelihood (not truncated at zero); "
                    "the construction has no CLs protection against a downward fluctuation (report the expected sensitivity)")}
    return out


def neyman_coverage(s_true: float, b_true: float, sigma_b: float, cl: float, beta: float, outer: int, inner: int,
                    seed: int, points: int = 9) -> dict:
    s_true = _num(s_true, "s", 0.0, 100.0)
    b_true = _num(b_true, "b", 0.0, 200.0)
    sig = _background_error(_num(sigma_b, "sigma_b", 0.0, 100.0), b_true)
    cl = _num(cl, "cl", 0.0, 1.0, strict_low=True)
    if cl >= 1.0:
        raise LikelihoodError("cl must lie strictly between 0 and 1")
    beta = _num(beta, "beta", 0.0, 0.5, strict_low=True)
    if sig > 0 and beta >= 1.0 - cl:
        raise LikelihoodError("beta must be smaller than 1 - cl")
    if isinstance(points, bool) or not isinstance(points, int) or not 3 <= points <= 41:
        raise LikelihoodError("grid points must be an integer in [3, 41]")
    for name, v, lo_, hi_ in (("outer", outer, 50, 5000), ("inner", inner, 50, 5000)):
        if isinstance(v, bool) or not isinstance(v, int) or not lo_ <= v <= hi_:
            raise LikelihoodError(f"{name} must be an integer in [{lo_}, {hi_}]")
    _, seed = _seed_toys(100, seed)
    if s_true + b_true + 6.0 * sig > MAX_MEAN:
        _caps.refuse("Poisson mean", s_true + b_true + 6.0 * sig, MAX_MEAN, LikelihoodError,
                     f"inputs reach a mean above the script's range ({MAX_MEAN:g})", "numerical-accuracy")
    rng = random.Random(seed)
    uniforms, gauss = _draws(rng, inner)
    alpha = 1.0 - cl
    rej_plug = rej_bb = 0
    for _ in range(outer):
        n = _ppf(rng.random(), s_true + b_true)
        b0 = _aux_draw(b_true, sig, rng.gauss(0.0, 1.0))
        bh = _b_hat(n, s_true, b0, sig)
        rej_plug += _p_at(n, b0, sig, s_true, bh, uniforms, gauss) <= alpha
        grid, ub = _bb_grid(b0, sig, beta, points)
        rej_bb += _p_sup(n, b0, sig, s_true, grid, uniforms, gauss) + ub <= alpha
    cov = lambda r: 1.0 - r / outer
    err = lambda r: math.sqrt(max((r / outer) * (1 - r / outer), 0.0) / outer)
    within = _in_validated_range(b_true, sig, cl, s_true)
    return {"label": LABEL, "method": ("coverage of an upper limit at a true (s, b): plug-in profile versus the approximate "
                                       "Berger-Boos supremum (finite grid, seeded toys)"),
            "true_signal": s_true, "true_background": b_true, "sigma_b": sig, "cl": cl, "beta": beta if sig > 0 else 0.0,
            "outer_pseudo_experiments": outer, "inner_toys": inner, "seed": seed,
            "coverage_plug_in_profile": cov(rej_plug), "binomial_error_plug_in": err(rej_plug),
            "coverage_berger_boos": cov(rej_bb), "binomial_error_berger_boos": err(rej_bb),
            "inner_toy_p_value_error_at_threshold": math.sqrt(alpha * (1.0 - alpha) / inner),
            "grid_points": points, "coverage_claim": _coverage_claim(within), "within_validated_range": within,
            "validated_range": BB_VALIDATED_RANGE,
            "note": ("coverage here is the probability that the true signal is not excluded, that is that the upper limit is "
                     "at least the true signal; a plug-in profile construction may fall below the nominal cl for some "
                     "(s, b, sigma_b) and above it for others, so scan the true values you care about; the approximate "
                     "Berger-Boos supremum is expected at or above cl within the Monte Carlo errors shown (binomial error "
                     "of the outer count; inner_toy_p_value_error_at_threshold is the toy error of each p-value near the "
                     "exclusion threshold); this is a check at one point, not a proof over the parameter space")}


def neyman_coverage_scan(true_points, cl: float, beta: float, outer: int, inner: int, seed: int, points: int = 9) -> dict:
    """neyman_coverage at each (s, b, sigma_b) in true_points (seed + index per point); rows keep the MC errors."""
    if not isinstance(true_points, (list, tuple)) or not 1 <= len(true_points) <= 200:
        raise LikelihoodError("true_points must list 1 to 200 (s, b, sigma_b) triples")
    rows = []
    for i, pt in enumerate(true_points):
        if not isinstance(pt, (list, tuple)) or len(pt) != 3:
            raise LikelihoodError("each true point is (s, b, sigma_b)")
        r = neyman_coverage(pt[0], pt[1], pt[2], cl, beta, outer, inner, None if seed is None else seed + i, points)
        rows.append({k: r[k] for k in ("true_signal", "true_background", "sigma_b", "coverage_plug_in_profile", "binomial_error_plug_in",
                                       "coverage_berger_boos", "binomial_error_berger_boos", "inner_toy_p_value_error_at_threshold",
                                       "within_validated_range", "seed")})
    return {"label": LABEL, "method": "coverage scan over true (s, b, sigma_b): plug-in profile versus approximate Berger-Boos",
            "cl": cl, "beta": beta, "outer_pseudo_experiments": outer, "inner_toys": inner, "grid_points": points, "points": rows,
            "note": "each row is a seeded check at one true point with its Monte Carlo errors; the scan validates only the points listed"}


# -------------------------------------------------------------------------- CLI
SHAPE_INPUT_HELP = ('JSON file (shape-limit input, module --help): {"bins": [{"n", "b", "s", "mc_stat"?}], "cl"?, '
                    '"nuisances": [{"kind", "sigma" | "hi"/"lo" | "up"/"down", ...}], "correlation"?}')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, toys):
        p.add_argument("--toys", type=int, default=toys)
        p.add_argument("--seed", type=int, required=True, help="required: every toy study records its seed")

    a = sub.add_parser("profile-limit", help="single-bin profile-likelihood upper limit")
    a.add_argument("--n", type=int, required=True)
    a.add_argument("--b", type=float, required=True)
    a.add_argument("--sigma-b", type=float, default=0.0)
    a.add_argument("--cl", type=float, default=0.95)
    common(a, 4000)
    c = sub.add_parser("profile-significance", help="single-bin profile-likelihood q0")
    c.add_argument("--n", type=int, required=True)
    c.add_argument("--b", type=float, required=True)
    c.add_argument("--sigma-b", type=float, default=0.0)
    common(c, 20000)
    m = sub.add_parser("multibin-limit", help="multi-bin profile-likelihood upper limit")
    m.add_argument("--input", required=True, help='JSON file: {"bins": [{"n", "b", "s", "mc_stat"?}], "cl"?, '
                   '"background_uncertainty": {"kind": "none" | "independent" | "common_scale", "sigma"}} (module --help)')
    m.add_argument("--cl", type=float, default=0.95, help="used when the file has no cl")
    common(m, 500)
    f = sub.add_parser("profile-fc", help="Feldman-Cousins-style interval with a profiled nuisance")
    f.add_argument("--n", type=int, required=True)
    f.add_argument("--b", type=float, required=True)
    f.add_argument("--sigma-b", type=float, default=0.0)
    f.add_argument("--cl", type=float, default=0.90)
    f.add_argument("--step", type=float, default=None, help="signal grid step (default: scan range / 150)")
    common(f, 1000)
    k = sub.add_parser("profile-cls", help="CLs limit with a profiled nuisance and an expected band")
    k.add_argument("--n", type=int, required=True)
    k.add_argument("--b", type=float, required=True)
    k.add_argument("--sigma-b", type=float, default=0.0)
    k.add_argument("--cl", type=float, default=0.95)
    k.add_argument("--expected-toys", type=int, default=60, help="background-only pseudo-experiments for the expected band (0 to skip)")
    common(k, 1000)
    ny = sub.add_parser("neyman-limit", help="Berger-Boos upper limit (finite-grid, seeded-toy approximation)")
    ny.add_argument("--n", type=int, required=True)
    ny.add_argument("--b", type=float, required=True)
    ny.add_argument("--sigma-b", type=float, default=0.0)
    ny.add_argument("--cl", type=float, default=0.95)
    ny.add_argument("--beta", type=float, default=0.01, help="confidence-set error for the nuisance (< 1 - cl)")
    ny.add_argument("--points", type=int, default=15, help="grid points over the nuisance set")
    common(ny, 1000)
    nc = sub.add_parser("neyman-coverage", help="coverage check: plug-in profile versus Berger-Boos")
    nc.add_argument("--s", type=float, required=True, help="true signal")
    nc.add_argument("--b", type=float, required=True, help="true background")
    nc.add_argument("--sigma-b", type=float, default=0.0)
    nc.add_argument("--cl", type=float, default=0.95)
    nc.add_argument("--beta", type=float, default=0.01)
    nc.add_argument("--outer", type=int, default=300, help="pseudo-experiments")
    nc.add_argument("--inner", type=int, default=200, help="toys per p-value")
    nc.add_argument("--points", type=int, default=9)
    nc.add_argument("--seed", type=int, required=True, help="required: every toy study records its seed")
    sx = sub.add_parser("shape-significance", help="multi-bin discovery q0 of a shape-limit model (asymptotic and toys)")
    sx.add_argument("--input", required=True, help=SHAPE_INPUT_HELP)
    common(sx, 0)
    gf = sub.add_parser("shape-gof", help="saturated-model goodness of fit of a shape-limit model")
    gf.add_argument("--input", required=True, help=SHAPE_INPUT_HELP)
    gf.add_argument("--mu", type=float, default=None, help="fix mu (default: fitted, mu >= 0)")
    common(gf, 500)
    ct = sub.add_parser("contour", help="profile-likelihood contours of two signal strengths")
    ct.add_argument("--input", required=True, help='JSON file: {"bins": [{"n", "b", "s1", "s2", "mc_stat"?}], '
                    '"nuisances": [shape-limit nuisances except signal shapes]} (module --help)')
    ct.add_argument("--cl", default="0.6827,0.95", help="comma-separated confidence levels of the contours")
    ct.add_argument("--rays", type=int, default=36)
    h = sub.add_parser("shape-limit", help="multi-bin limit with shape and normalization nuisances")
    h.add_argument("--input", required=True, help=SHAPE_INPUT_HELP)
    h.add_argument("--cl", type=float, default=0.95, help="used when the file has no cl")
    h.add_argument("--cls-toys", type=int, default=0,
                   help="toys per hypothesis and grid point for toy-based CLs (0: none); cost about 2 x toys x points "
                        "profile fits (seconds to minutes; the run prints toy_cls_runtime_estimate_s and refuses above "
                        "--cls-max-runtime)")
    h.add_argument("--cls-max-runtime", type=float, default=CLS_MAX_RUNTIME_S,
                   help=f"refuse toy CLs whose estimated runtime exceeds this many seconds (default {CLS_MAX_RUNTIME_S:g})")
    h.add_argument("--cls-points", type=int, default=16, help="grid points in mu for toy-based CLs")
    common(h, 0)
    for sp in sub.choices.values():
        _caps.add_argument(sp)
    for name in MIGRATED:
        applicability.add_argument(sub.choices[name])
    return parser


ENTRY = "core/stats/likelihood_limits.py"  # the key of this module's declarations in the applicability table
MIGRATED = ("profile-cls", "profile-significance", "shape-limit",  # operations with applicability declarations (R6b)
            "contour", "shape-significance")                          # (hep-statistics T2)
ENSEMBLE_SAMPLE_TOYS = 50  # toys whose auxiliary observables and generation points the ensemble check inspects


def _calibration(gate: dict | None, toy_result: str | None = None) -> dict | None:
    """The calibration record of an asymptotic-counts condition from an _asymptotic_gate verdict: consistent (the
    approximation holds), inapplicable (the toy value replaces it, if there is one), unresolved (undecided);
    not-applicable (no excess: nothing to calibrate) counts as holding."""
    if gate is None:
        return None
    verdict = gate["verdict"]
    outcome = {"consistent": "holds", "not-applicable": "holds", "inapplicable": "fails"}.get(verdict, "undecided")
    cal = {"method": "seeded toys (asymptotic calibration gate, Clopper-Pearson at "
                     f"{gate.get('interval_cl')})", "n_toys": gate.get("toys"), "verdict": verdict, "outcome": outcome,
           "quantile": gate.get("compared")}
    if outcome == "fails" and toy_result:
        cal["method_switched_to"] = toy_result
    return {k: v for k, v in cal.items() if v is not None}


def _shape_calibration(result: dict) -> dict | None:
    """shape-limit asymptotic-counts: --toys (asymptotic_calibration at the limit) is the calibration; --cls-toys
    (toy_cls) replaces the asymptotic limit whenever the calibration does not show that it holds (method-switched);
    neither is None (not calibrated: incomplete)."""
    gate, toy_cls = result.get("asymptotic_calibration"), result.get("toy_cls")
    cal = _calibration(gate, "toy_cls" if toy_cls else None)
    if toy_cls and (cal is None or cal["outcome"] != "holds"):
        cal = {**(cal or {}), "outcome": "fails", "method_switched_to": "toy_cls"}
        cal.setdefault("method", "toy CLs limit (seeded toys on a grid of mu)")
        cal.setdefault("n_toys", toy_cls.get("toys_per_hypothesis"))
        cal = {k: v for k, v in cal.items() if v is not None}
    return cal


def _pre_applicability(args) -> applicability.Context:
    """The declared conditions of profile-cls, profile-significance and shape-limit checked before the run (R6b)."""
    ctx = applicability.Context(applicability.load(ENTRY, args.command),
                                applicability.read_options(args.applicability, LikelihoodError), error=LikelihoodError)
    if args.command in ("profile-cls", "profile-significance"):
        n, b, sig = args.n, args.b, args.sigma_b
        if all(isinstance(x, (int, float)) and math.isfinite(x) for x in (b, sig)) and b > 0 and sig >= 0:
            ctx.check("gaussian-constraint-width", sig / b,
                      message=f"sigma_b / b = {sig / b:.3g}: the Gaussian background constraint is symmetric and "
                              "unbounded, a poor model for a large relative uncertainty (use a gamma or log-normal "
                              "constraint, for example shape-limit)")
        if args.command == "profile-cls" and isinstance(n, int) and n >= 0 and \
                all(isinstance(x, (int, float)) and math.isfinite(x) and x >= 0 for x in (b, sig)):
            hi = max(n - b, 0.0) + 8.0 * (math.sqrt(n + 1.0) + sig) + 10.0
            ctx.check("poisson-mean-accuracy", hi + b + 6.0 * sig)
    return ctx


def _post_applicability(args, ctx: applicability.Context, result: dict, doc: dict | None, rec: ToyRecord) -> None:
    """The declared conditions that need the run's result (R6b). The ensemble check reads the toys the run's own loops
    recorded (rec) against the conditional point refitted here."""
    if args.command == "profile-significance":
        ctx.check("asymptotic-counts", result["b"],
                  calibration=_calibration(result.get("asymptotic_calibration"), "p_value_toys"))
        n, b, sig = result["n_obs"], result["b"], result["sigma_b"]
        ctx.ensemble("conditional-fluctuated-aux", **rec.sample(),
                     conditional=[0.0, _b_hat(n, 0.0, b, sig)] if rec.point else None)
    elif args.command == "profile-cls":
        n, b, sig = result["n_obs"], result["b"], result["sigma_b"]
        ctx.ensemble("conditional-fluctuated-aux", **rec.sample(),
                     conditional=[rec.point[0], _b_hat(n, rec.point[0], b, sig)] if rec.point else None)
        ctx.flip_flopping()
    elif args.command == "shape-significance":
        doc = cast(dict, doc)   # the shape commands always read an input document
        _shape_significance_counts(ctx, min(x["b"] for x in doc["bins"]), result)
        _bb_lite_counts(ctx, doc)
        ctx.check("fit-converged", result["fit_diagnostics"]["status"] != "failed")
        if rec.generation:
            ctx.ensemble("conditional-fluctuated-aux", **rec.sample(), conditional=_shape_conditional(doc, 0.0))
    elif args.command == "contour":
        doc = cast(dict, doc)
        ctx.check("asymptotic-counts", min(x["b"] for x in doc["bins"]),
                  message="a bin has an expected background below the asymptotic-counts threshold: the Wilks "
                          "2-degree-of-freedom contour levels are outside their domain (check the coverage with toys "
                          "at the true point)")
        _bb_lite_counts(ctx, doc)
        ctx.check("fit-converged", result["fit_diagnostics"]["status"] != "failed")
    else:  # shape-limit
        doc = cast(dict, doc)
        ctx.check("asymptotic-counts", min(x["b"] for x in doc["bins"]), calibration=_shape_calibration(result),
                  message="a bin has an expected background below the asymptotic-counts threshold: the asymptotic "
                          "limit (q-tilde ~ half-chi2) is outside its domain")
        _bb_lite_counts(ctx, doc)
        ctx.check("fit-converged", result["fit_diagnostics"]["status"] != "failed")
        # a valid boundary minimum of the observed fit at mu = 0 (KKT first and second order): ledger item, listed in
        # the summary (hep-statistics R7b; plan section 3.7)
        mu_minima = result["fit_diagnostics"].get("observed", {}).get("boundary_minima")
        nb = result["fit_diagnostics"].get("nuisance_bound_minima", {}).get("observed")
        if not nb:
            ctx.guard_item(boundary_ledger_item(["mu"], mu_minima,
                                                note="the observed global fit stopped on mu = 0 where the first- and "
                                                     "second-order Karush-Kuhn-Tucker conditions hold (a valid boundary "
                                                     "minimum); the limit is from the profile likelihood ratio, not from a "
                                                     "Hessian error"))
        else:   # also (or only) observed fits on the lower bound of a linear normalization factor: one item for both
            minima = {k: v for k, v in nb.items() if k != "parameters"}
            for k, v in (mu_minima or {}).items():
                minima[k] = minima.get(k, 0) + v
            ctx.guard_item(boundary_ledger_item((["mu"] if mu_minima else []) + nb["parameters"], minima,
                                                note="observed fits stopped on a parameter bound (mu = 0, or the lower "
                                                     "end 1 + sigma theta = 0 of a linear normalization factor) where "
                                                     "the first- and second-order Karush-Kuhn-Tucker conditions hold "
                                                     "(valid boundary minima); the limit is from the profile likelihood "
                                                     "ratio, and no Hessian error applies to a parameter on its bound"))
        if rec.generation:
            ctx.ensemble("conditional-fluctuated-aux", **rec.sample(),   # recorded toys imply a recorded point
                         conditional=_shape_conditional(doc, cast(list, rec.point)[0]))
        ctx.flip_flopping()


def _bb_lite_counts(ctx: applicability.Context, doc: dict | None) -> None:
    """bb-lite-mc-statistics (hep-statistics MOD-1): the Gaussian MC-statistics term (Barlow-Beeston-lite) of the bins
    that give mc_stat; the equivalent MC events of a bin are (b / mc_stat)^2. Checked only when some bin gives mc_stat
    (otherwise the condition does not apply and no ledger item is written)."""
    bins = (doc or {}).get("bins") or []
    neq = [(x["b"] / x["mc_stat"]) ** 2 for x in bins if isinstance(x, dict)
           and isinstance(x.get("mc_stat"), (int, float)) and x["mc_stat"] > 0 and isinstance(x.get("b"), (int, float))
           and x["b"] > 0]
    if not neq:
        return
    few = min(neq)
    ctx.check("bb-lite-mc-statistics", few,
              message=(f"a bin has {few:.3g} equivalent MC events (b / mc_stat)^2, below the threshold: the Gaussian "
                       "MC-statistics term (Barlow-Beeston-lite) underestimates the uncertainty there; fit those "
                       "templates with the full Barlow-Beeston likelihood (template_fit.py bb-fit, wbb-fit) or the "
                       "effective likelihood (template_fit.py eff-fit)"))


def _shape_significance_counts(ctx: applicability.Context, smallest: float, result: dict) -> None:
    """shape-significance asymptotic-counts (T2): below the threshold the half-chi2 p-value is outside its domain and
    warned; when the seeded toys gave a toy p-value (toy_tail), it replaces the asymptotic one (action method-switched,
    no warning)."""
    item = ctx.check("asymptotic-counts", smallest,
                     message="a bin has an expected background below the asymptotic-counts threshold: the half-chi2 "
                             "p-value of q0 is outside its domain; give --toys for the toy p-value")
    if item["result"] == "fail" and item["action"] == "warned" and result.get("toy_tail"):
        ctx.warnings = [w for w in ctx.warnings if not w.startswith("asymptotic-counts:")]
        ctx.fired.pop("asymptotic-counts", None)
        item.update(action="method-switched", method_switched_to="toy_tail",
                    note="low counts: the toy p-value (toy_tail) replaces the half-chi2 asymptotic p-value")


def _shape_conditional(doc: dict, mu: float) -> list[float] | None:
    """The conditional fit point [mu, nuisances profiled on the observed data at mu] of a shape-limit model, refitted
    independently of the toy loop; None when the refit fails (the check then cannot tell plug-in from conditional)."""
    bins, nuis, corr = _load_shape(doc, asymptotic=False)
    model = _ShapeModel(bins, nuis, corr)
    th_c, _ = model.cond(mu, model.n, model.aux_obs())
    return None if model.log.failures("observed") else [mu, *th_c]


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    _caps.allow_outside(args.allow_outside_validated_range)
    ctx, doc, rec = None, None, None
    try:
        if args.command in MIGRATED:
            try:
                ctx = _pre_applicability(args)
            except applicability.DeclarationMissing as exc:
                print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
                return 3
            rec = ToyRecord(ENSEMBLE_SAMPLE_TOYS)
        if args.command == "neyman-limit":
            result = neyman_limit(args.n, args.b, args.sigma_b, args.cl, args.beta, args.toys, args.seed, args.points)
        elif args.command == "neyman-coverage":
            result = neyman_coverage(args.s, args.b, args.sigma_b, args.cl, args.beta, args.outer, args.inner, args.seed, args.points)
        elif args.command == "profile-fc":
            result = profile_fc(args.n, args.b, args.sigma_b, args.cl, args.toys, args.seed, args.step)
        elif args.command == "profile-cls":
            result = profile_cls(args.n, args.b, args.sigma_b, args.cl, args.toys, args.expected_toys, args.seed, rec)
        elif args.command == "shape-limit":
            try:
                doc = json.loads(Path(args.input).read_text())
            except (OSError, json.JSONDecodeError) as exc:
                raise LikelihoodError(f"cannot read {args.input}: {exc}") from None
            result = shape_limit(doc, args.cl, args.toys, args.seed, args.cls_toys, args.cls_points, args.cls_max_runtime,
                                 rec)
        elif args.command == "shape-significance":
            try:
                doc = json.loads(Path(args.input).read_text())
            except (OSError, json.JSONDecodeError) as exc:
                raise LikelihoodError(f"cannot read {args.input}: {exc}") from None
            result = shape_significance(doc, args.toys, args.seed, rec)
        elif args.command == "shape-gof":
            try:
                doc = json.loads(Path(args.input).read_text())
            except (OSError, json.JSONDecodeError) as exc:
                raise LikelihoodError(f"cannot read {args.input}: {exc}") from None
            result = shape_gof(doc, args.toys, args.seed, args.mu)
        elif args.command == "contour":
            try:
                doc = json.loads(Path(args.input).read_text())
                cls = [float(c) for c in args.cl.split(",") if c.strip()]
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                raise LikelihoodError(f"cannot read {args.input} or --cl: {exc}") from None
            result = profile_contour(doc, cls, args.rays)
        elif args.command == "profile-limit":
            result = profile_limit(args.n, args.b, args.sigma_b, args.cl, args.toys, args.seed)
        elif args.command == "profile-significance":
            result = profile_significance(args.n, args.b, args.sigma_b, args.toys, args.seed, rec)
        else:
            try:
                doc = json.loads(Path(args.input).read_text())
            except (OSError, json.JSONDecodeError) as exc:
                raise LikelihoodError(f"cannot read {args.input}: {exc}") from None
            result = multibin_limit(doc, args.cl, args.toys, args.seed)
        if ctx is not None and rec is not None:   # rec is set together with ctx
            _post_applicability(args, ctx, result, doc, rec)
    except LikelihoodError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=2))
        return 2
    result.setdefault("status", "ok")
    if ctx is not None:
        result = ctx.finish(result)
    result.update(_caps.report())
    print(json.dumps({**result, "trace": trace.provenance()}, indent=2))
    return {"ok": 0, "failed": 1, "incomplete": 3}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
