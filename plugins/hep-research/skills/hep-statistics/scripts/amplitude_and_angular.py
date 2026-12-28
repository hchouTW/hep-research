#!/usr/bin/env python3
"""Flavour and angular analyses: amplitude fits with Monte Carlo normalization integrals, angular moments with
folding, flavour-tagging dilution, and tagged decay-time fits with resolution and acceptance (hep-statistics DOM-9).
Needs NumPy and SciPy.

Subcommands (python3 amplitude_and_angular.py <subcommand> --input FILE [--applicability FILE]; JSON on stdout,
labelled [General method]):

  amplitude-fit  coherent amplitude fit, P(x) = |sum_k c_k A_k(x)|^2 / I(c) (the efficiency and phase-space density
                 of the data events cancel in -ln L: they are theta-free). Input {"components": [names], "data":
                 {"re": [[...] events x K], "im": [...]}, "mc": {"re", "im", "weights"?}, "weights"?, "start"?,
                 "multistart"?, "start_box"?, "seed"?, "bias_correction"?}. The amplitudes A_k(x_i) are supplied per event (computed by
                 the user, for example from a Dalitz or angular model); the MC events must follow the selected
                 phase-space density (generated flat in phase space and passed through the detector simulation and
                 the selection), "weights" of the MC events (positive) correct a generation density g that is not
                 phase space (w = phase space / g). Normalization I(c) = c^H M c with the MC integral matrix
                 M_jk = sum_i w_i conj(A_j) A_k / sum_i w_i. Phase convention: the first component has c_0 = 1;
                 the others are fitted in Cartesian form (re_k, im_k). Covariance: statistical (inverse Hessian, or
                 the weighted forms below) plus the MC-integration covariance V_MC = sum_i d_i d_i^T over the MC
                 events, d_i = -H^-1 W phi_i with phi_i = (w_i / S1) (grad t_i - R t_i), t_i = |a_i|^2, S1 = sum w t,
                 R = sum w grad t / S1, W = sum of the data weights (N unweighted): the linearized effect of each MC
                 event on the estimate through the normalization (the ratio-estimator variance of grad ln I, mapped
                 through H^-1). Total = statistical + MC. Fit fractions FF_k = |c_k|^2 M_kk / I with statistical, MC
                 (the per-MC-event influence on c and on M together) and total errors; magnitudes and phases (rad).
                 Bias correction (default; "bias_correction": false reports the MLE): the maximum-likelihood
                 estimate of these ratio coefficients has an O(1/N) bias (curvature of the likelihood) and an
                 O(1/N_MC) bias (the MC normalization enters through a ratio of sums); in the DOM-9 recovery
                 configuration (N = 2000) up to 0.05 of the error, and sqrt(N) b / sigma between -5 and +4 for
                 other true values. "parameters" is theta^ - b(theta^), b the first-order bias of the second-order
                 expansion of the score equation with the data and the MC events as two independent samples and
                 plug-in moments at theta^ (data part: in expectation Cox and Snell's 1968 formula; with known
                 weights the sandwich form); the covariances, magnitudes, phases, fit fractions and normalization
                 are those of the corrected estimate (covariance J V J^T, J = 1 - db/dtheta by central
                 differences). "parameters_mle", "uncertainty_mle" and "nll" are the MLE's; "bias_correction"
                 gives b, its data and MC parts, max |b| / sigma and J. Not applied with weights kind sweights (the
                 sWeights' own estimation is not in the expansion). A max |b| / sigma above about 0.3 means the
                 sample is too small for a 1/N expansion: check the bias with toys. The correction does not centre
                 the Wald pull (theta - truth) / sigma: its O(N^-1/2) part from the correlation of sigma with the
                 estimate remains (about +0.03 for re_NR in the recovery configuration).
  moments        method of moments: weighted means of products of orthogonal basis functions (Legendre P_l of
                 cosine variables on [-1, 1]; cos(m phi) and sin(m phi) of angles on [-pi, pi]), the coefficients
                 of the density f = sum_j c_j g_j (c_j = <g_j> / int g_j^2, the constant term 1 / volume) and their
                 covariance. Input {"variables": {name: {"kind": "cos" | "angle", "values": [...]}}, "basis":
                 [{name: {"legendre": l} | {"cos": m} | {"sin": m}}, ...] or {"auto": {name: max}}, "fold"?,
                 "weights"?}. Folding (applied to the events in order): {"if_negative": v, "negate": [v, ...]}
                 (v in the list: the events with v < 0 get every listed variable negated) or {"if_negative": v,
                 "shift": v} (an angle: v < 0 is shifted by +pi). A term that is odd under a fold cannot be
                 measured from the folded events and is rejected (fold-preserves-term); even terms keep their
                 moments. Acceptance weights (w = 1 / efficiency) go in "weights" kind known.
  tagging        flavour-tagging dilution: tag decisions q in {-1, 0, +1} (+1: initial B, i.e. b-bar quark; 0:
                 untagged), predicted mistag eta, calibration omega = p0 + p1 (eta - eta_ref) with the covariance of
                 (p0, p1) (or only p0 with a 1 x 1 covariance when no eta is given); dilution D = 1 - 2 omega.
                 Reports the tagging efficiency (binomial error), the effective tagging power eps_eff = sum D_i^2 / N
                 (statistical and calibration errors), the effective dilution and mistag; with "asymmetry": true the
                 dilution-corrected asymmetry of P(q | D) = (1 + q D A) / 2 (maximum likelihood) with statistical and
                 calibration errors.
  time-fit       tagged decay-time fit: P(t, q) = acc(t) [E(t) + q D O(t)] / (2 N_E) (tagged) and acc(t) E(t) / N_E
                 (untagged), E = e^(-t/tau) [cosh(dgamma t / 2) + A_dg sinh(dgamma t / 2)], O = e^(-t/tau) [C
                 cos(dm t) - S sin(dm t)], both convolved with a Gaussian resolution (sigma_t, bias) in closed form
                 (Faddeeva function), N_E = int acc E dt over the range (the q-odd part integrates to zero over the
                 two tags: no production or tagging asymmetry, a declared assumption). Convention: q = +1 for an
                 initial B (b-bar), A_CP(t) = [Gamma(Bbar -> f) - Gamma(B -> f)] / sum = S sin(dm t) - C cos(dm t)
                 at dgamma = 0. Acceptance of the measured time as in core/stats/shapes.py's decay family (none,
                 power (a, b), histogram (edges, values); MOD-4): histogram and none integrate in closed form, power
                 by Gauss-Legendre quadrature; every normalization is checked (relative 1e-8) against a composite
                 20-point Gauss-Legendre quadrature: an independent method for the closed forms, a refinement of the
                 same rule (800 against 400 panels) for a power acceptance. Input {"t": [...], "tag": [...],
                 "eta"?: [...], "calibration": {...}, "range": [lo, hi], "physics": {"tau", "dgamma", "dm", "S",
                 "C", "A_dg"}, "free": [names], "resolution": {"sigma_t", "bias"?}, "acceptance"?,
                 "weights"?}. The mistag calibration is fixed at its central
                 values in the fit and propagated: V_cal = J C_p J^T, J = -H_theta^-1 H_theta,p (total = statistical
                 + calibration). With dm and S or C free, dm is scanned over the start +- 3 / tau, the lowest minimum
                 is given, and dm_search lists the others.

Event weights ("weights", every subcommand except tagging): {"kind": "none"} (default), {"kind": "known", "values":
[...]} (acceptance or efficiency weights treated as known: covariance H^-1 (sum w^2 s s^T) H^-1, Langenbruch 2022) or
{"kind": "sweights", "discriminant": [[f_1(m_i), ..., f_K(m_i)], ...], "component": c} (the sWeights of component c
are computed from the per-event densities of the discriminating variable with fixed shapes (sPlot) and the
covariance is the asymptotically correct one of the stacked yield, W and parameter estimating equations (Langenbruch
2022, arXiv:1911.01303), shared with adapters/unbinned-fit/assets/unbinned_fit.py). The naive inverse weighted
Hessian is never reported as the covariance.

Applicability (tool contract contracts/tool_contracts/amplitude_and_angular.json, read through
core/stats/applicability_table.json): weights-declared, sweights-factorization (declared, warn: the control
variables independent of the discriminating variable within each component), sweights-shapes-fixed (declared, warn:
the discriminating shapes fixed, their uncertainty not propagated); amplitude-fit: amplitudes-valid,
components-independent (reject: the MC integral matrix must be positive definite), mc-weights-positive,
fit-converged (fail), mc-integration-share (warn when the MC covariance exceeds a [Proposal] 0.25 of the statistical
variance of a parameter; it is included in the total either way); moments: variables-in-range, fold-preserves-term
(reject), effective-sample-size (warn below a [Proposal] 100 effective events); tagging: tags-valid,
mistag-in-unit-interval, calibration-covariance-valid, dilution-nonzero (reject, with asymmetry), fit-converged (fail,
asymmetry), physical-boundary (warn: |A| > 1); time-fit: tags-valid, mistag-in-unit-interval,
calibration-covariance-valid, events-inside-range, parameters-in-domain, acceptance-measured-time, dilution-nonzero
(reject when a flavour-odd parameter S or C is free), normalization-verified, fit-converged (fail),
no-tagging-asymmetry (declared, warn), physical-boundary (warn: S^2 + C^2 > 1 at the estimate).
Boundaries: no physical boundary is imposed on the estimates (S^2 + C^2 <= 1, |A| <= 1 for a CP asymmetry): an
estimate beyond one is reported with the physical-boundary warning, and its symmetric error is then only a local
approximation. The asymmetry fit is defined for |A| < 1 / max |D| (positive probabilities); beyond, it fails. Phases of
components whose magnitude is near zero have an ill-defined Jacobian: their phase errors are not meaningful.
Model specification: importing this module registers the model-spec/1 adapters "amplitude-mc" and
"tagged-decay-time"; the fits minimize ModelSpec.nll of the document model_spec_document() writes (data blocks of
flat float lists; no generator).

Exit codes: 0 ok; 1 failed (a fail condition fired, or a numerical failure such as a singular matrix, reported with
its reason); 2 rejected input; 3 incomplete (the applicability declaration or NumPy/SciPy missing).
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

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/amplitude_and_angular.py"
AMPLITUDE_ID = "amplitude-mc"
DECAY_ID = "tagged-decay-time"
NORM_TOL = 1e-8
WEIGHT_KINDS = ("none", "known", "sweights")
MAX_EVENTS = 2_000_000
UNBINNED = ROOT / "adapters" / "unbinned-fit" / "assets" / "unbinned_fit.py"


class FlavourError(ValueError):
    """Unusable input: exit 2. cond names the applicability condition, when one applies."""

    def __init__(self, message: str, cond: str | None = None):
        super().__init__(message)
        self.cond = cond


def _np():
    import numpy as np
    return np


def _unbinned():
    """adapters/unbinned-fit/assets/unbinned_fit.py (hep-statistics; MOD-1's sPlot and stacked covariance)."""
    import importlib.util
    name = "hep_statistics_unbinned_fit"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, UNBINNED)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {UNBINNED}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _array(v, what: str, ndim: int = 1, cond: str | None = None):
    np = _np()
    try:
        a = np.asarray(v, dtype=float)
    except (TypeError, ValueError):
        raise FlavourError(f"{what} must be an array of numbers", cond) from None
    if a.ndim != ndim or a.size == 0 or not np.all(np.isfinite(a)):
        raise FlavourError(f"{what} must be a non-empty {ndim}-dimensional array of finite numbers", cond)
    if a.size > MAX_EVENTS * (64 if ndim == 2 else 1):
        raise FlavourError(f"{what} has more than {MAX_EVENTS} events")
    return a


# ------------------------------------------------------------------------------------------- weights and covariances
class Weights:
    """Event weights: kind none, known (values) or sweights (from the discriminant densities F, component comp)."""

    def __init__(self, spec, n: int, ctx):
        np = _np()
        if spec is None:
            spec = {"kind": "none"}
        if not isinstance(spec, dict) or spec.get("kind") not in WEIGHT_KINDS:
            ctx.check("weights-declared", False, message="weights must be {kind: none | known | sweights, ...}")
        self.kind = spec["kind"]
        self.F = None
        self.comp = 0
        if self.kind == "none":
            self.w = np.ones(n)
        elif self.kind == "known":
            w = spec.get("values")
            if not isinstance(w, list) or len(w) != n:
                ctx.check("weights-declared", False, message=f"weights kind known needs values, one per event ({n})")
            self.w = _array(w, "weights.values", cond="weights-declared")
            if np.any(self.w < 0):
                ctx.check("weights-declared", False,
                          message="weights kind known must be >= 0 (efficiency or acceptance weights)")
        else:
            F = _array(spec.get("discriminant"), "weights.discriminant", 2, cond="weights-declared")
            comp = spec.get("component", 0)
            if F.shape[0] != n or F.shape[1] < 2 or np.any(F < 0):
                ctx.check("weights-declared", False, message="weights kind sweights needs discriminant: per event "
                          "the non-negative densities of at least 2 components")
            if not (isinstance(comp, int) and not isinstance(comp, bool) and 0 <= comp < F.shape[1]):
                ctx.check("weights-declared", False, message="weights.component must index a discriminant component")
            try:
                _, _, allw = _unbinned().sweights(F)
            except Exception as exc:  # noqa: BLE001  (the yield fit of the discriminating variable)
                raise FlavourError(f"the sPlot yield fit failed: {exc}", "weights-declared") from None
            self.F, self.comp, self.w = F, comp, allw[:, comp]
        ctx.check("weights-declared", True, evidence={"kind": self.kind})
        if self.kind == "sweights":
            ctx.check("sweights-factorization")
            ctx.check("sweights-shapes-fixed")

    @property
    def total(self) -> float:
        return float(self.w.sum())

    def kish(self) -> float:
        np = _np()
        return float(self.w.sum() ** 2 / np.sum(self.w ** 2)) if np.sum(self.w ** 2) > 0 else 0.0

    def covariance(self, theta, scores, hessian):
        """Statistical covariance of a (weighted) M-estimator: H^-1 (none), H^-1 (sum w^2 s s^T) H^-1 (known), the
        stacked Langenbruch form (sweights). scores: events x p per-event gradients of the log density; hessian:
        p x p Hessian of the weighted -ln L. Returns (covariance, method)."""
        np = _np()
        hinv = np.linalg.inv(hessian)
        if self.kind == "none":
            return hinv, "inverse Hessian"
        if self.kind == "known":
            meat = (scores * (self.w ** 2)[:, None]).T @ scores
            return hinv @ meat @ hinv, "sandwich H^-1 (sum w^2 s s^T) H^-1 (weights known; Langenbruch 2022)"
        cov = _unbinned().sweights_covariance(self.F, self.comp, theta, scores, hessian,
                                              np.zeros(len(theta)))
        return cov, "asymptotic (Langenbruch 2022: stacked yield, W and parameter equations; carries the sWeights' uncertainty)"


def _hessian(f, x, h):
    """Central-difference Hessian of the scalar f at x with steps h."""
    np = _np()
    x = np.asarray(x, float)
    p = x.size
    H = np.zeros((p, p))
    f0 = f(x)
    for i in range(p):
        ei = np.zeros(p)
        ei[i] = h[i]
        H[i, i] = (f(x + ei) - 2 * f0 + f(x - ei)) / h[i] ** 2
        for j in range(i + 1, p):
            ej = np.zeros(p)
            ej[j] = h[j]
            H[i, j] = H[j, i] = (f(x + ei + ej) - f(x + ei - ej) - f(x - ei + ej) + f(x - ei - ej)) / (4 * h[i] * h[j])
    return H


def _scores(logp, x, h):
    """events x p central-difference gradients of the per-event log density vector logp(x)."""
    np = _np()
    x = np.asarray(x, float)
    cols = []
    for i in range(x.size):
        e = np.zeros(x.size)
        e[i] = h[i]
        cols.append((logp(x + e) - logp(x - e)) / (2 * h[i]))
    return np.column_stack(cols)


def _steps(f, x):
    """Finite-difference steps of a twentieth of each parameter's error (from a first Hessian at 1e-4 max(1, |x|))."""
    np = _np()
    h0 = np.array([1e-4 * max(1.0, abs(v)) for v in x])
    H0 = _hessian(f, x, h0)
    try:
        sig = np.sqrt(np.clip(np.diag(np.linalg.inv(H0)), 0, None))
    except np.linalg.LinAlgError:
        return h0
    curvature = np.diag(H0)        # without a variance (degenerate parameters): the error with the others held
    held = np.where(curvature > 0, 0.05 / np.sqrt(np.where(curvature > 0, curvature, 1.0)), h0)
    return np.where((sig > 0) & np.isfinite(sig), 0.05 * sig, held)


def _polished(f, r):
    """A converged FitResult refined in coordinates scaled by the estimated errors (newton_fit's steps are absolute)."""
    from core.stats import fit_diagnostics as fd
    np = _np()
    if not r.ok:
        return r
    x = np.asarray(r.x)
    s = _steps(f, x) * 20.0
    g = fd.newton_fit(lambda u: f(x + s * np.asarray(u)), [0.0] * x.size)
    if g.ok and g.fval <= r.fval:
        r = fd.FitResult(list(x + s * np.asarray(g.x)), g.fval, g.status, g.reasons, r.iterations + g.iterations,
                         g.edm, g.stop, g.warnings, g.hessian)
    return r


def _refined(f, x0, units=None):
    """newton_fit from x0 in x / units (the size of each parameter; None: 1), then _polished: a FitResult in x."""
    from core.stats import fit_diagnostics as fd
    np = _np()
    units = np.ones(len(x0)) if units is None else units

    def scaled(z):
        return f(np.asarray(z) * units)
    r = _polished(scaled, fd.newton_fit(scaled, list(np.asarray(x0) / units)))
    r.x = [float(v) for v in np.asarray(r.x) * units]
    return r


def _check_fit(ctx, r) -> None:
    ctx.check("fit-converged", bool(r.ok), evidence={"status": r.status, "reasons": list(r.reasons)},
              message=f"the fit did not converge ({', '.join(r.reasons)})")


def _fit(f, x0, ctx, starts=None):
    """newton_fit (the single convergence judge) from x0, or multistart over starts; refined in units of the
    estimated errors. Returns (FitResult, multistart dict or None)."""
    from core.stats import fit_diagnostics as fd
    np = _np()
    ms = None
    if starts:
        res = fd.multistart(lambda z: f(np.asarray(z)), [list(s) for s in starts])
        ms = {k: v for k, v in res.as_dict().items() if k != "best"}
        r = _polished(lambda z: f(np.asarray(z)), res.best)
    else:
        r = _refined(f, x0)
    _check_fit(ctx, r)
    return r, ms


def _errors(cov):
    """Square roots of the variances; None for a negative one (the covariance is then no covariance)."""
    d = [float(v) for v in _np().diag(cov)]
    rounding = 1e-12 * max(map(abs, d), default=0.0)
    return [math.sqrt(max(v, 0.0)) if v >= -rounding else None for v in d]


def _check_covariance(ctx, cov) -> bool:
    """The statistical covariance must be positive definite in units of its own errors: with degenerate parameters its
    numerical inverse has a variance of either sign, which is no uncertainty. Recorded as fit-converged."""
    np = _np()
    d = np.diag(cov)
    ok = bool(np.all(np.isfinite(cov)) and np.all(d > 0))
    low = None
    if ok:
        low = float(np.linalg.eigvalsh(cov / np.sqrt(np.outer(d, d))).min())
        ok = low > 1e-12
    if not ok:
        ctx.check("fit-converged", False, evidence={"covariance_positive_definite": False, "min_eigenvalue": low},
                  message="the covariance at the estimate is not positive definite: some parameters are degenerate and "
                          "have no error")
    return ok


def _matrix(m):
    return [[float(v) for v in row] for row in m]


# ------------------------------------------------------------------------------------------- amplitude fit
def _complex(block, what: str, k: int | None = None):
    np = _np()
    if not isinstance(block, dict):
        raise FlavourError(f"{what} is {{re: [[...]], im: [[...]]}} (events x components)", "amplitudes-valid")
    re = _array(block.get("re"), f"{what}.re", 2, "amplitudes-valid")
    im = _array(block.get("im"), f"{what}.im", 2, "amplitudes-valid")
    if re.shape != im.shape or (k is not None and re.shape[1] != k):
        raise FlavourError(f"{what}: re and im must both be events x {k} components", "amplitudes-valid")
    return re + 1j * im, np


class AmplitudeModel:
    """|sum_k c_k A_k|^2 / (c^H M c), c_0 = 1, theta = (re_1, im_1, ..., re_{K-1}, im_{K-1})."""

    def __init__(self, amp_data, mc, mc_w, w):
        self.A, self.B, self.mw, self.w = amp_data, mc, mc_w, w
        self.K = amp_data.shape[1]
        self.M = (self.B.conj().T * mc_w) @ self.B / mc_w.sum()
        self.W = float(w.sum())

    def coeffs(self, th):
        np = _np()
        th = np.asarray(th, float)
        return np.concatenate([[1.0 + 0j], th[0::2] + 1j * th[1::2]])

    def norm(self, th):
        c = self.coeffs(th)
        return float((c.conj() @ self.M @ c).real)

    def logp(self, th):
        np = _np()
        c = self.coeffs(th)
        a2 = np.abs((self.A * c).sum(axis=1)) ** 2
        n = self.norm(th)
        with np.errstate(divide="ignore"):
            return np.log(a2) - math.log(n) if n > 0 else np.full(a2.shape, -np.inf)

    def nll(self, th):
        np = _np()
        lp = self.logp(th)
        if not np.all(np.isfinite(lp)):
            return math.inf
        return float(-np.sum(self.w * lp))

    def mc_terms(self, th):
        """Per-MC-event t_i = |a_i|^2 and its gradient (events x p)."""
        np = _np()
        c = self.coeffs(th)
        a = (self.B * c).sum(axis=1)
        t = np.abs(a) ** 2
        cols = []
        for k in range(1, self.K):
            d = self.B[:, k]
            cols.append(2 * (a.conj() * d).real)        # d/d re_k
            cols.append(2 * (a.conj() * 1j * d).real)   # d/d im_k
        return t, np.column_stack(cols)


def op_amplitude_fit(doc: dict, options=None) -> dict:
    ctx = _context("amplitude-fit", options)
    np = _np()
    comps = doc.get("components")
    if not (isinstance(comps, list) and len(comps) >= 2 and all(isinstance(c, str) and c for c in comps)
            and len(set(comps)) == len(comps)):
        _guarded(ctx, FlavourError("components must list at least 2 distinct names (the first is the reference, "
                                   "c = 1)", "amplitudes-valid"))
    K = len(comps)
    A, _ = _guarded_call(ctx, lambda: _complex(doc.get("data"), "data", K))
    mc = doc.get("mc")
    B, _ = _guarded_call(ctx, lambda: _complex(mc, "mc", K))
    ctx.check("amplitudes-valid", True, evidence={"data_events": int(A.shape[0]), "mc_events": int(B.shape[0])})
    if mc.get("weights") is not None:
        mw = _array(mc["weights"], "mc.weights", cond="mc-weights-positive")
        if mw.size != B.shape[0]:
            _guarded(ctx, FlavourError("mc.weights: one weight per MC event", "mc-weights-positive"))
    else:
        mw = np.ones(B.shape[0])
    ctx.check("mc-weights-positive", bool(np.all(mw > 0)), message="MC weights must be > 0 (a generation-density "
              "correction w = phase space / g)")
    wts = Weights(doc.get("weights"), A.shape[0], ctx)
    model = AmplitudeModel(A, B, mw, wts.w)
    ev = np.linalg.eigvalsh(model.M)
    cond = float(ev[-1] / ev[0]) if ev[0] > 0 else math.inf
    ctx.check("components-independent", bool(ev[0] > 0 and cond < 1e12),
              evidence={"min_eigenvalue": float(ev[0]), "condition_number": cond},
              message="the MC integral matrix is not positive definite (condition number "
                      f"{cond:.3g}): the component amplitudes are linearly dependent on the MC sample, so the "
                      "coefficients are not identified")
    ms = model_spec_document("amplitude-fit", doc_amplitude_parts(comps, A, B, mw, wts.w))
    spec = _bind(ms)
    p = 2 * (K - 1)
    start = doc.get("start") or {}
    if not isinstance(start, dict):
        raise FlavourError("start is {component: [re, im]}")
    x0 = []
    for c in comps[1:]:
        v = start.get(c, [1.0, 0.0])
        if not (isinstance(v, list) and len(v) == 2 and all(_finite(u) for u in v)):
            raise FlavourError(f"start.{c} must be [re, im]")
        x0 += [float(v[0]), float(v[1])]
    correct = doc.get("bias_correction", True)
    if not isinstance(correct, bool):
        raise FlavourError("bias_correction is true (default: report the first-order bias-corrected estimate) or "
                           "false (report the maximum-likelihood estimate)")
    nst = doc.get("multistart", 0)
    if not (isinstance(nst, int) and not isinstance(nst, bool) and 0 <= nst <= 256):
        raise FlavourError("multistart is an integer from 0 (one start) to 256")
    starts = None
    if nst:
        from core.stats import fit_diagnostics as fd
        box = doc.get("start_box", 2.0)
        if not (_finite(box) and box > 0):
            raise FlavourError("start_box must be a number > 0 (the half width of the start box in re and im)")
        seed = doc.get("seed", 1)
        if not (isinstance(seed, int) and not isinstance(seed, bool)):
            raise FlavourError("seed must be an integer")
        starts = [x0] + fd.start_points([(-box, box)] * p, nst - 1, seed)
    r, msd = _fit(lambda th: spec.nll(list(th)), x0, ctx, starts)
    out = {"label": LABEL, "status": "ok", "operation": "amplitude-fit", "components": comps,
           "fit": r.as_dict(), "weights": {"kind": wts.kind, "sum": wts.total, "kish_effective": wts.kish()}}
    if msd is not None:
        out["multistart"] = msd
    if not r.ok:
        return ctx.finish(out)
    th_mle = np.asarray(r.x)
    names = [f"{part}_{c}" for c in comps[1:] for part in ("re", "im")]
    res = amplitude_uncertainties(model, wts, th_mle)
    if correct and wts.kind != "sweights":
        bias = amplitude_bias(model, th_mle)
        sig = np.sqrt(np.clip(np.diag(res["total"]), 0, None))
        if not (np.all(np.isfinite(bias["total"])) and np.all(sig > 0)):
            raise ArithmeticError("the bias terms or the errors at the estimate are not finite")
        J = bias_jacobian(model, th_mle, 0.05 * sig)
        th = th_mle - bias["total"]
        res = amplitude_uncertainties(model, wts, th_mle, at=th, jacobian=J)
        corr = {"applied": True, "method": BIAS_METHOD,
                "bias": dict(zip(names, map(float, bias["total"]))),
                "bias_data": dict(zip(names, map(float, bias["data"]))),
                "bias_mc_normalization": dict(zip(names, map(float, bias["mc"]))),
                "max_abs_bias_over_error": float(np.max(np.abs(bias["total"]) / sig)),
                "jacobian": _matrix(J)}
    else:
        th = th_mle
        corr = {"applied": False, "reason": ("disabled by the input (bias_correction false)" if not correct else
                                             "weights kind sweights: the sWeights' own estimation is not part of the "
                                             "expansion, so no first-order correction is made")}
    names_err = {"statistical": _errors(res["stat_mle"]), "mc_integration": _errors(res["mc_mle"]),
                 "total": _errors(res["stat_mle"] + res["mc_mle"])}
    _check_covariance(ctx, res["stat_mle"])
    share = float(np.max(np.diag(res["mc_mle"]) / np.diag(res["stat_mle"])))
    ctx.check("mc-integration-share", share, evidence={"max_mc_over_stat_variance": share},
              message=f"the MC-integration variance reaches {share:.3g} of the statistical variance of a parameter "
                      "(threshold above): it is included in the total uncertainty; a larger MC sample reduces it")
    c = model.coeffs(th)
    out.update({
        "parameters": dict(zip(names, map(float, th))),
        "parameters_mle": dict(zip(names, map(float, th_mle))),
        "uncertainty_mle": {k: dict(zip(names, v)) for k, v in names_err.items()},
        "bias_correction": corr,
        "uncertainty": {"statistical": dict(zip(names, _errors(res["stat"]))),
                        "mc_integration": dict(zip(names, _errors(res["mc"]))),
                        "total": dict(zip(names, _errors(res["total"])))},
        "covariance": {"parameters": names, "statistical": _matrix(res["stat"]), "mc_integration": _matrix(res["mc"]),
                       "total": _matrix(res["total"]), "statistical_method": res["method"]},
        "coefficients": {comps[k]: {"re": float(c[k].real), "im": float(c[k].imag), "magnitude": float(abs(c[k])),
                                    "phase": float(np.angle(c[k]))} for k in range(K)},
        "polar": res["polar"],
        "fit_fractions": res["fit_fractions"],
        "mc": {"events": int(B.shape[0]), "kish_effective": float(mw.sum() ** 2 / np.sum(mw ** 2)),
               "normalization": model.norm(th), "normalization_relative_error": res["norm_rel_error"]},
        "nll": float(r.fval)})
    return ctx.finish(out)


BIAS_CHUNK = 4096   # events per block of the bias sums (memory: block x p x p floats)
BIAS_METHOD = ("first-order bias of the maximum-likelihood estimate from the data sample and from the MC "
               "normalization sample (second-order expansion of the score equation, plug-in moments at the estimate), "
               "subtracted; covariance J V J^T with J = 1 - db/dtheta")


def _expand(np, amp, K: int):
    """events x p complex derivative columns of a = A c in theta: A_k (re_k) and i A_k (im_k), k = 1..K-1."""
    return np.repeat(amp[:, 1:], 2, axis=1) * np.tile(np.array([1.0, 1j]), K - 1)


def _sym3(np, X, y):
    """X_rs y_t + X_rt y_s + X_st y_r."""
    T = X[:, :, None] * y[None, None, :]
    return T + T.transpose(0, 2, 1) + T.transpose(2, 0, 1)


def amplitude_bias(model: AmplitudeModel, th) -> dict:
    """First-order (O(1/N) and O(1/N_MC)) bias of the amplitude-fit estimate at theta (module docstring, "Bias
    correction"): the second-order expansion of the estimating equation g(theta) = grad F = 0, F = -sum_i w_i ln t_i
    + W ln S0 (S0 = sum_j mw_j t_j over the MC events), with data events and MC events as two independent samples:
    E[theta^ - theta] = -H^-1 E[g] + H^-1 E[V H^-1 g] - 1/2 H^-1 F'''[H^-1 Cov(g) H^-1], V = grad g - H. Every
    expectation is the plug-in sample moment at theta (per-event contributions, centred), so known event weights are
    covered (sandwich form); without weights and with an exact normalization the data part reduces in expectation to
    Cox and Snell's (1968) b = K^-1 (kappa_rs,t + kappa_rst / 2) K^-1 / N. The MC part is the ratio-estimator mean of
    grad ln S0 (E[g]) and the MC terms of the other two. Returns {"data", "mc", "total"} (p-vectors)."""
    np = _np()
    th = np.asarray(th, float)
    K, p = model.K, th.size
    c = model.coeffs(th)
    eps = np.zeros((K, p), complex)
    for k in range(1, K):
        eps[k, 2 * k - 2], eps[k, 2 * k - 1] = 1.0, 1j
    Mf = model.M * float(model.mw.sum())
    Mc = (Mf * c[None, :]).sum(axis=1)                     # Mf c without BLAS
    S0 = float((c.conj() * Mc).sum().real)
    S1 = 2 * (Mc.conj()[:, None] * eps).sum(axis=0).real   # 2 Re(c^H Mf eps_r)
    S2 = 2 * np.einsum("kr,kl,ls->rs", eps.conj(), Mf, eps).real
    R, G = S1 / S0, S2 / S0
    W = model.W
    sum_psi, sum_dpsi, spp = np.zeros(p), np.zeros((p, p)), np.zeros((p, p))
    t3, l3 = np.zeros((p, p, p)), np.zeros((p, p, p))
    nd = model.A.shape[0]
    for i0 in range(0, nd, BIAS_CHUNK):
        amp, w = model.A[i0:i0 + BIAS_CHUNK], model.w[i0:i0 + BIAS_CHUNK]
        a = (amp * c).sum(axis=1)
        Fd = _expand(np, amp, K)
        t = np.abs(a) ** 2
        q = 2 * (a.conj()[:, None] * Fd).real / t[:, None]
        Tn = 2 * (Fd.conj()[:, :, None] * Fd[:, None, :]).real / t[:, None, None]
        lr = q - R
        lrs = Tn - q[:, :, None] * q[:, None, :] - (G - np.outer(R, R))[None]
        psi, dpsi = w[:, None] * lr, w[:, None, None] * lrs
        sum_psi += psi.sum(axis=0)
        sum_dpsi += dpsi.sum(axis=0)
        spp += np.einsum("ir,is->rs", psi, psi)
        t3 += np.einsum("irs,it->rst", dpsi, psi)
        X = np.einsum("irs,it->rst", w[:, None, None] * Tn, q)
        l3 += -(X + X.transpose(0, 2, 1) + X.transpose(2, 0, 1)) + 2 * np.einsum("i,ir,is,it->rst", w, q, q, q)
    H = -sum_dpsi
    Hi = np.linalg.inv(H)
    Q = -l3 + W * (-_sym3(np, G, R) + 2 * R[:, None, None] * R[None, :, None] * R[None, None, :])
    sd = spp - np.outer(sum_psi, sum_psi) / nd
    cd = np.einsum("rst,st->r", t3 - sum_dpsi[:, :, None] * sum_psi[None, None, :] / nd, Hi)
    nm = model.B.shape[0]
    em, sm, tm = np.zeros(p), np.zeros((p, p)), np.zeros((p, p, p))
    for j0 in range(0, nm, BIAS_CHUNK):
        amp, m = model.B[j0:j0 + BIAS_CHUNK], model.mw[j0:j0 + BIAS_CHUNK]
        a = (amp * c).sum(axis=1)
        Fb = _expand(np, amp, K)
        tb = np.abs(a) ** 2
        trb = 2 * (a.conj()[:, None] * Fb).real
        Tb = 2 * (Fb.conj()[:, :, None] * Fb[:, None, :]).real
        phi = (m / S0)[:, None] * (trb - tb[:, None] * R[None, :])   # influence on R = grad ln S0
        d0 = (m * tb - S0 / nm) / S0                                 # relative influence on S0
        em += -W * (phi * d0[:, None]).sum(axis=0)
        gm = W * phi
        sm += np.einsum("ir,is->rs", gm, gm)
        nu = W * ((m[:, None, None] * Tb - S2[None] / nm) / S0 - G[None] * d0[:, None, None]
                  - phi[:, :, None] * R[None, None, :] - R[None, :, None] * phi[:, None, :])
        tm += np.einsum("irs,it->rst", nu, gm)
    cm = np.einsum("rst,st->r", tm, Hi)

    def quad(S):
        return np.einsum("rst,st->r", Q, Hi @ S @ Hi)
    b_data = Hi @ cd - 0.5 * Hi @ quad(sd)
    b_mc = -Hi @ em + Hi @ cm - 0.5 * Hi @ quad(sm)
    return {"data": b_data, "mc": b_mc, "total": b_data + b_mc}


def bias_jacobian(model: AmplitudeModel, th, steps):
    """J = 1 - d b / d theta by central differences (steps: one per parameter): the covariance of the corrected
    estimate theta^ - b(theta^) is J V J^T."""
    np = _np()
    th = np.asarray(th, float)
    J = np.eye(th.size)
    for k in range(th.size):
        e = np.zeros(th.size)
        e[k] = steps[k]
        J[:, k] -= (amplitude_bias(model, th + e)["total"] - amplitude_bias(model, th - e)["total"]) / (2 * steps[k])
    return J


def amplitude_uncertainties(model: AmplitudeModel, wts: Weights, th, at=None, jacobian=None) -> dict:
    """Statistical, MC-integration and total covariances of theta, polar forms and fit fractions (module docstring).
    The covariances are those of the estimate theta (the MLE); with a jacobian J (bias_jacobian) they are mapped to
    the corrected estimate `at` (J V J^T, MC influence d J^T), where the polar forms and fit fractions are evaluated."""
    np = _np()
    f = model.nll
    h = _steps(f, th)
    H = _hessian(f, th, h)
    S = _scores(model.logp, th, h)
    stat, method = wts.covariance(th, S, H)
    Hinv = np.linalg.inv(H)
    t, gt = model.mc_terms(th)
    mw = model.mw
    S1 = float(np.sum(mw * t))
    R = (mw[:, None] * gt).sum(axis=0) / S1
    phi = (mw / S1)[:, None] * (gt - t[:, None] * R[None, :])
    d = -(model.W * phi) @ Hinv.T                           # per-MC-event influence on theta (events x p)
    stat_mle, mc_mle = stat, d.T @ d
    if jacobian is not None:
        stat, d = jacobian @ stat @ jacobian.T, d @ jacobian.T
        th = np.asarray(at, float)
        t, _ = model.mc_terms(th)
        S1 = float(np.sum(mw * t))
    mc = d.T @ d
    total = stat + mc
    norm_rel = float(np.sqrt(np.sum((mw * t - mw * S1 / mw.sum()) ** 2)) / S1)
    K = model.K

    def ff(z):
        c = model.coeffs(z)
        n = float((c.conj() @ model.M @ c).real)
        return np.array([abs(c[k]) ** 2 * model.M[k, k].real / n for k in range(K)])

    def jac(fun, z, m):
        cols = []
        for i in range(z.size):
            e = np.zeros(z.size)
            e[i] = h[i]
            cols.append((fun(z + e) - fun(z - e)) / (2 * h[i]))
        return np.column_stack(cols) if cols else np.zeros((m, 0))
    J = jac(ff, th, K)
    c = model.coeffs(th)
    fr = ff(th)
    direct = np.column_stack([(mw / S1) * (np.abs(c[k] * model.B[:, k]) ** 2 - fr[k] * t) for k in range(K)])
    psi = d @ J.T + direct                                 # per-MC-event influence on the fit fractions
    ff_stat, ff_mc = J @ stat @ J.T, psi.T @ psi

    def polar(z):
        cc = model.coeffs(z)[1:]
        return np.concatenate([np.abs(cc), np.angle(cc)])
    Jp = jac(polar, th, 2 * (K - 1))
    pol = polar(th)
    comps_out = {}
    for k in range(K - 1):
        sl = [k, K - 1 + k]
        comps_out[str(k + 1)] = {
            "magnitude": float(pol[k]), "phase": float(pol[K - 1 + k]),
            "magnitude_error": {"statistical": float(math.sqrt(max((Jp @ stat @ Jp.T)[sl[0], sl[0]], 0))),
                                "total": float(math.sqrt(max((Jp @ total @ Jp.T)[sl[0], sl[0]], 0)))},
            "phase_error": {"statistical": float(math.sqrt(max((Jp @ stat @ Jp.T)[sl[1], sl[1]], 0))),
                            "total": float(math.sqrt(max((Jp @ total @ Jp.T)[sl[1], sl[1]], 0)))}}
    ffs = [{"value": float(fr[k]), "statistical": float(math.sqrt(max(ff_stat[k, k], 0))),
            "mc_integration": float(math.sqrt(max(ff_mc[k, k], 0))),
            "total": float(math.sqrt(max(ff_stat[k, k] + ff_mc[k, k], 0)))} for k in range(K)]
    return {"stat": stat, "mc": mc, "total": total, "method": method, "polar": comps_out, "fit_fractions": ffs,
            "norm_rel_error": norm_rel, "hessian": H, "influence": d, "stat_mle": stat_mle, "mc_mle": mc_mle}


def doc_amplitude_parts(comps, A, B, mw, w) -> dict:
    return {"components": comps, "blocks": {"data_re": A.real.ravel().tolist(), "data_im": A.imag.ravel().tolist(),
                                            "mc_re": B.real.ravel().tolist(), "mc_im": B.imag.ravel().tolist(),
                                            "mc_w": mw.tolist(), "w": w.tolist()},
            "shapes": {"data_re": list(A.shape), "data_im": list(A.shape), "mc_re": list(B.shape),
                       "mc_im": list(B.shape), "mc_w": [B.shape[0]], "w": [A.shape[0]]}}


# ------------------------------------------------------------------------------------------- angular moments
BASIS_KINDS = {"cos": ("legendre",), "angle": ("cos", "sin")}


def _basis_value(np, kind: str, order: int, x):
    if kind == "legendre":
        from numpy.polynomial import legendre
        coef = np.zeros(order + 1)
        coef[order] = 1.0
        return legendre.legval(x, coef)
    return np.cos(order * x) if kind == "cos" else np.sin(order * x)


def _basis_norm(kind: str, order: int) -> float:
    """int g^2 over the variable's range."""
    if kind == "legendre":
        return 2.0 / (2 * order + 1)
    if kind == "cos":
        return 2 * math.pi if order == 0 else math.pi
    return math.pi


def _term_name(term: dict) -> str:
    return " * ".join(f"{v}({k}:{o})" for v, (k, o) in sorted(term.items()))


def _parse_basis(spec, variables: dict) -> list:
    """[{variable: (kind, order)}] with constant factors left out; the all-constant term is not a moment."""
    import itertools
    terms = []
    if isinstance(spec, dict) and set(spec) == {"auto"} and isinstance(spec["auto"], dict):
        axes = []
        for v, mx in sorted(spec["auto"].items()):
            if v not in variables or not (isinstance(mx, int) and not isinstance(mx, bool) and 0 <= mx <= 20):
                raise FlavourError(f"basis.auto.{v}: a declared variable with a maximum order 0..20")
            if variables[v]["kind"] == "cos":
                axes.append([(v, "legendre", l) for l in range(mx + 1)])
            else:
                axes.append([(v, "cos", m) for m in range(mx + 1)] + [(v, "sin", m) for m in range(1, mx + 1)])
        for combo in itertools.product(*axes):
            t = {v: (k, o) for v, k, o in combo if not (k in ("legendre", "cos") and o == 0)}
            if t:
                terms.append(t)
        return terms
    if not isinstance(spec, list) or not spec or len(spec) > 2000:
        raise FlavourError("basis is a list of terms [{variable: {legendre | cos | sin: order}}] or {auto: {variable: "
                           "max}}")
    for i, term in enumerate(spec):
        if not isinstance(term, dict) or not term:
            raise FlavourError(f"basis[{i}] must map variables to {{legendre | cos | sin: order}}")
        t = {}
        for v, fn in term.items():
            if v not in variables:
                raise FlavourError(f"basis[{i}]: unknown variable {v!r}")
            if not (isinstance(fn, dict) and len(fn) == 1):
                raise FlavourError(f"basis[{i}].{v} is one of {{legendre: l}}, {{cos: m}}, {{sin: m}}")
            (kind, order), = fn.items()
            if kind not in BASIS_KINDS[variables[v]["kind"]] or not (isinstance(order, int) and not
                                                                      isinstance(order, bool) and 0 <= order <= 50):
                raise FlavourError(f"basis[{i}].{v}: a {variables[v]['kind']} variable takes "
                                   f"{' or '.join(BASIS_KINDS[variables[v]['kind']])} with an order 0..50")
            if kind == "sin" and order == 0:
                raise FlavourError(f"basis[{i}].{v}: sin(0) is identically zero")
            if not (kind in ("legendre", "cos") and order == 0):
                t[v] = (kind, order)
        if not t:
            raise FlavourError(f"basis[{i}] is the constant term (its moment is 1 by construction)")
        terms.append(t)
    return terms


def _fold_parity(fold: dict, term: dict) -> int:
    par = 1
    if "negate" in fold:
        for v in fold["negate"]:
            if v in term:
                kind, order = term[v]
                par *= (-1) ** order if kind == "legendre" else (-1 if kind == "sin" else 1)
    else:
        v = fold["shift"]
        if v in term:
            par *= (-1) ** term[v][1]
    return par


def moment_covariance(G, wts: Weights):
    """Weighted means m = sum w g / sum w of the columns of G (events x terms) and their covariance: the estimating
    equations sum w_i (g_i - m) = 0 with the sandwich (none, known: sum w^2 (g - m)(g - m)^T / (sum w)^2) or the
    stacked sWeights form (Langenbruch 2022). Returns (m, covariance, method)."""
    np = _np()
    W = wts.total
    m = (wts.w[:, None] * G).sum(axis=0) / W
    scores = G - m[None, :]
    if wts.kind == "sweights":
        cov, method = wts.covariance(m, scores, W * np.eye(G.shape[1]))
    else:
        cov = (scores * (wts.w ** 2)[:, None]).T @ scores / W ** 2
        method = "sandwich of the weighted means, sum w^2 (g - m)(g - m)^T / (sum w)^2"
    return m, cov, method


def op_moments(doc: dict, options=None) -> dict:
    ctx = _context("moments", options)
    np = _np()
    var_spec = doc.get("variables")
    if not isinstance(var_spec, dict) or not var_spec:
        raise FlavourError("variables is {name: {kind: cos | angle, values: [...]}}")
    variables, n = {}, None
    for v, s in var_spec.items():
        if not isinstance(s, dict) or s.get("kind") not in BASIS_KINDS:
            raise FlavourError(f"variables.{v}: kind is cos (on [-1, 1]) or angle (on [-pi, pi])")
        x = _array(s.get("values"), f"variables.{v}.values")
        if n is not None and x.size != n:
            raise FlavourError("every variable needs one value per event")
        n = x.size
        lim = 1.0 if s["kind"] == "cos" else math.pi
        bad = int(np.sum(np.abs(x) > lim))
        ctx.check("variables-in-range", bad == 0, evidence={"variable": v, "outside": bad},
                  message=f"{v}: {bad} values outside [-{lim:g}, {lim:g}] (a {s['kind']} variable)")
        variables[v] = {"kind": s["kind"], "values": x.copy()}
    assert n is not None
    terms = _guarded_call(ctx, lambda: _parse_basis(doc.get("basis"), variables))
    folds = doc.get("fold", [])
    if not isinstance(folds, list):
        raise FlavourError("fold is a list of {if_negative, negate: [...]} or {if_negative, shift}")
    for i, fo in enumerate(folds):
        cv = fo.get("if_negative") if isinstance(fo, dict) else None
        ok = isinstance(fo, dict) and cv in variables and (
            (set(fo) == {"if_negative", "negate"} and isinstance(fo["negate"], list) and cv in fo["negate"]
             and all(v in variables for v in fo["negate"]) and len(set(fo["negate"])) == len(fo["negate"]))
            or (set(fo) == {"if_negative", "shift"} and fo["shift"] == cv and variables[cv]["kind"] == "angle"))
        if not ok:
            raise FlavourError(f"fold[{i}]: {{if_negative: v, negate: [v, ...]}} (v in the list) or {{if_negative: v, "
                               "shift: v}} (v an angle)")
        odd = [_term_name(t) for t in terms if _fold_parity(fo, t) < 0]
        ctx.check("fold-preserves-term", not odd, evidence={"fold": i, "odd_terms": odd},
                  message=f"fold[{i}] makes the terms {odd} odd: they cannot be measured from folded events")
        neg = variables[cv]["values"] < 0
        if "negate" in fo:
            for v in fo["negate"]:
                variables[v]["values"] = np.where(neg, -variables[v]["values"], variables[v]["values"])
        else:
            variables[cv]["values"] = np.where(neg, variables[cv]["values"] + math.pi, variables[cv]["values"])
    if not folds:
        ctx.check("fold-preserves-term", True, evidence={"folds": 0})
    wts = Weights(doc.get("weights"), n, ctx)
    ess = wts.kish()
    ctx.check("effective-sample-size", ess, evidence={"kish_effective": ess})
    G = np.column_stack([np.prod([_basis_value(np, k, o, variables[v]["values"]) for v, (k, o) in t.items()], axis=0)
                         for t in terms])
    W = wts.total
    if not W > 0:
        raise FlavourError("the sum of the weights must be > 0", "weights-declared")
    m, cov, method = moment_covariance(G, wts)
    vol = 1.0
    for v in variables.values():
        vol *= 2.0 if v["kind"] == "cos" else 2 * math.pi
    norms = np.array([np.prod([_basis_norm(k, o) for v, (k, o) in t.items()])
                      * np.prod([2.0 if variables[u]["kind"] == "cos" else 2 * math.pi
                                 for u in variables if u not in t]) for t in terms])
    coef = m / norms
    ccov = cov / np.outer(norms, norms)
    names = [_term_name(t) for t in terms]
    out = {"label": LABEL, "status": "ok", "operation": "moments", "events": int(n),
           "weights": {"kind": wts.kind, "sum": W, "kish_effective": ess}, "folds": len(folds),
           "terms": names,
           "moments": dict(zip(names, map(float, m))), "moment_errors": dict(zip(names, _errors(cov))),
           "coefficients": dict(zip(names, map(float, coef))), "coefficient_errors": dict(zip(names, _errors(ccov))),
           "constant_coefficient": 1.0 / vol,
           "covariance": {"moments": _matrix(cov), "coefficients": _matrix(ccov), "method": method},
           "density": "f = constant_coefficient + sum_j coefficients[j] g_j, normalized over the variables' ranges"}
    return ctx.finish(out)


# ------------------------------------------------------------------------------------------- tagging
def _calibration(ctx, cal, eta):
    """(p, cov, eta_ref, uses_eta) of the mistag calibration omega = p0 + p1 (eta - eta_ref)."""
    np = _np()
    if not isinstance(cal, dict) or not _finite(cal.get("p0")):
        raise FlavourError("calibration is {p0, p1?, eta_ref?, covariance}", "calibration-covariance-valid")
    use_eta = eta is not None
    p = [float(cal["p0"])]
    if use_eta:
        if not (_finite(cal.get("p1")) and _finite(cal.get("eta_ref", 0.0))):
            raise FlavourError("with eta the calibration needs p1 and eta_ref", "calibration-covariance-valid")
        p.append(float(cal["p1"]))
    elif cal.get("p1", 0.0) != 0.0:
        raise FlavourError("p1 needs the per-event predicted mistag eta", "calibration-covariance-valid")
    try:
        cov = np.asarray(cal.get("covariance"), dtype=float)
    except (TypeError, ValueError):
        cov = np.zeros((0, 0))
    ok = cov.shape == (len(p), len(p)) and bool(np.all(np.isfinite(cov))) and bool(np.allclose(cov, cov.T)) \
        and bool(np.all(np.linalg.eigvalsh(cov) >= -1e-14 * max(1e-300, float(np.max(np.abs(cov))))))
    ctx.check("calibration-covariance-valid", ok, evidence={"parameters": len(p)},
              message=f"calibration.covariance must be a symmetric positive semidefinite {len(p)} x {len(p)} matrix")
    return np.array(p), cov, float(cal.get("eta_ref", 0.0)), use_eta


def _tags(ctx, q, eta, n=None):
    np = _np()
    q = _array(q, "tag", cond="tags-valid")
    ok = bool(np.all(np.isin(q, (-1.0, 0.0, 1.0)))) and (n is None or q.size == n)
    ctx.check("tags-valid", ok, message="tag values are -1, 0 or +1, one per event")
    e = None
    if eta is not None:
        e = _array(eta, "eta", cond="tags-valid")
        ctx.check("tags-valid", e.size == q.size, message="eta: one predicted mistag per event")
    return q, e


def _mistag(p, eta, eta_ref, n):
    np = _np()
    if eta is None:
        return np.full(n, p[0])
    return p[0] + p[1] * (eta - eta_ref)


def _check_mistag(ctx, om, q):
    np = _np()
    tagged = q != 0
    bad = int(np.sum(tagged & ((om < 0) | (om > 1))))
    ctx.check("mistag-in-unit-interval", bad == 0, evidence={"outside": bad},
              message=f"the calibrated mistag of {bad} tagged events is outside [0, 1]")


def op_tagging(doc: dict, options=None) -> dict:
    ctx = _context("tagging", options)
    np = _np()
    q, eta = _tags(ctx, doc.get("tag"), doc.get("eta"))
    p, cov, eref, _ = _calibration(ctx, doc.get("calibration"), eta)
    n = q.size
    om = _mistag(p, eta, eref, n)
    _check_mistag(ctx, om, q)
    tagged = q != 0
    nt = int(tagged.sum())
    if nt == 0:
        raise FlavourError("no tagged event", "tags-valid")
    D = np.where(tagged, 1 - 2 * om, 0.0)
    eff = nt / n
    x = D ** 2
    power = float(x.mean())
    gp = np.array([np.mean(-4 * D)] + ([np.mean(np.where(tagged, -4 * D * (eta - eref), 0.0))] if eta is not None else []))
    out = {"label": LABEL, "status": "ok", "operation": "tagging", "events": n, "tagged": nt,
           "tagging_efficiency": {"value": eff, "error": math.sqrt(eff * (1 - eff) / n)},
           "mean_mistag": float(om[tagged].mean()),
           "tagging_power": {"value": power, "statistical": float(x.std(ddof=1) / math.sqrt(n)) if n > 1 else None,
                             "calibration": float(math.sqrt(max(gp @ cov @ gp, 0.0)))},
           "effective_dilution": math.sqrt(power / eff) if power > 0 else 0.0,
           "effective_mistag": 0.5 * (1 - math.sqrt(power / eff)) if power > 0 else 0.5,
           "calibration": {"parameters": [float(v) for v in p], "eta_ref": eref, "covariance": _matrix(cov)}}
    if doc.get("asymmetry"):
        qt, Dt = q[tagged], D[tagged]
        et = eta[tagged] if eta is not None else None
        ctx.check("dilution-nonzero", bool(np.any(Dt != 0)), evidence={"max_abs_dilution": float(np.max(np.abs(Dt)))},
                  message="every tagged event has dilution 0 (mistag 0.5): the asymmetry is not identified")

        def nll(a, dd=Dt):
            v = 1 + qt * dd * a
            return math.inf if np.any(v <= 0) else float(-np.sum(np.log(v)))
        from core.stats import fit_diagnostics as fd
        a0 = float(np.sum(qt * Dt) / np.sum(Dt ** 2))
        lim = 1.0 / float(np.max(np.abs(Dt))) if np.max(np.abs(Dt)) > 0 else 1.0
        a0 = max(-0.9 * lim, min(0.9 * lim, a0))
        r = fd.newton_fit(lambda z: nll(z[0]), [a0])
        ctx.check("fit-converged", bool(r.ok), evidence={"status": r.status, "reasons": list(r.reasons)},
                  message=f"the asymmetry fit did not converge ({', '.join(r.reasons)})")
        if r.ok:
            a = float(r.x[0])
            den = 1 + qt * Dt * a
            info = float(np.sum((Dt / den) ** 2))
            # implicit function: dA/dp = -(d2 l / dA dp) / (d2 l / dA2), l = sum ln(1 + q D A), d_dil/dp0 = -2
            d_dil = [np.full(Dt.size, -2.0)] + ([-2.0 * (et - eref)] if et is not None else [])
            cross = np.array([float(np.sum(qt * d / den ** 2)) for d in d_dil])
            g = cross / info
            ctx.check("physical-boundary", abs(a) <= 1.0, evidence={"A": a},
                      message=f"the asymmetry estimate {a:.4g} is outside [-1, 1]; its error is a local approximation")
            out["asymmetry"] = {"value": a, "statistical": 1 / math.sqrt(info),
                                "calibration": float(math.sqrt(max(g @ cov @ g, 0.0))),
                                "total": float(math.sqrt(1 / info + max(g @ cov @ g, 0.0))), "fit": r.as_dict()}
    return ctx.finish(out)


# ------------------------------------------------------------------------------------------- decay-time fit
PHYSICS = ("tau", "dgamma", "dm", "S", "C", "A_dg")


def _kernel(np, z, u, sigma):
    """int_0^inf exp(-z t) N(u - t; 0, sigma) dt for complex z (Re z > 0) at the points u (array)."""
    from scipy.special import wofz
    z = complex(z)
    if sigma == 0.0:
        with np.errstate(over="ignore"):
            return np.where(u >= 0, np.exp(-z * np.maximum(u, 0.0)), 0.0)
    zeta = (z * sigma * sigma - u) / (math.sqrt(2.0) * sigma)
    g = np.exp(-0.5 * (u / sigma) ** 2)
    out = np.empty(u.shape, dtype=complex)
    pos = zeta.real >= 0
    out[pos] = 0.5 * g[pos] * wofz(1j * zeta[pos])
    neg = ~pos
    out[neg] = np.exp(0.5 * z * z * sigma * sigma - z * u[neg]) - 0.5 * g[neg] * wofz(-1j * zeta[neg])
    return out


def _kernel_integral(np, z, x, sigma):
    """int_{-inf}^{x} of _kernel: (Phi(x / sigma) - K(x)) / z (sigma > 0); (1 - exp(-z x)) / z for x > 0 (sigma 0)."""
    from scipy.special import ndtr
    z = complex(z)
    x = np.asarray(x, float)
    res = np.empty(x.shape, dtype=complex)
    inf = np.isposinf(x)
    ninf = np.isneginf(x)
    fin = ~(inf | ninf)
    res[inf] = 1.0 / z
    res[ninf] = 0.0
    if sigma == 0.0:
        xf = x[fin]
        res[fin] = np.where(xf > 0, -np.expm1(-z * np.maximum(xf, 0.0)) / z, 0.0)
    else:
        xf = x[fin]
        res[fin] = (ndtr(xf / sigma) - _kernel(np, z, xf, sigma)) / z
    return res




class DecayModel:
    """Tagged decay-time model (module docstring, time-fit). theta: the free physics parameters in PHYSICS order."""

    def __init__(self, t, q, eta, cal, lo, hi, phys: dict, free: list, sigma, bias, acc_shape, w):
        self.t, self.q, self.eta, self.w = t, q, eta, w
        self.p_cal, self.cov_cal, self.eta_ref = cal
        self.lo, self.hi, self.phys, self.free = lo, hi, dict(phys), list(free)
        self.sigma, self.bias, self.acc = sigma, bias, acc_shape
        self.u = t - bias
        self.tagged = q != 0
        scale = self.phys["tau"]               # sizes of the free parameters: times count in lifetimes
        self.units = _np().array([{"tau": scale, "dm": 1 / scale, "dgamma": 1 / scale}.get(n, 1.0) for n in self.free])
        self._norm_cache: dict = {}
        self._acc_kind = (acc_shape.fam.opts.get("acceptance") or {"kind": "none"})["kind"] if acc_shape else "none"

    def values(self, th):
        v = dict(self.phys)
        for name, x in zip(self.free, th):
            v[name] = float(x)
        return v

    def rates(self, v):
        g = 1.0 / v["tau"]
        return g - 0.5 * v["dgamma"], g + 0.5 * v["dgamma"], complex(g, -v["dm"])

    def terms(self, v, u):
        """(E, O) at the points u = t - bias (arrays)."""
        np = _np()
        z1, z2, zc = self.rates(v)
        k1 = _kernel(np, z1, u, self.sigma).real
        k2 = _kernel(np, z2, u, self.sigma).real
        kc = _kernel(np, zc, u, self.sigma)
        E = 0.5 * (k1 + k2) + v["A_dg"] * 0.5 * (k1 - k2)
        O = v["C"] * kc.real - v["S"] * kc.imag
        return E, O

    def acceptance(self, t):
        np = _np()
        if self.acc is None:
            return np.ones_like(t)
        return np.array([self.acc.fam.acceptance(float(x)) for x in t])

    def _segments(self):
        """(value, a, b) pieces of a piecewise-constant acceptance (none: one piece of 1) inside [lo, hi]."""
        if self._acc_kind == "none":
            return [(1.0, self.lo, self.hi)]
        acc = self.acc.fam.opts["acceptance"]
        e = acc["edges"]
        out = []
        for val, e1, e2 in zip(acc["values"], e, e[1:]):
            a, b = max(e1, self.lo), min(e2, self.hi)
            if val > 0 and b > a:
                out.append((float(val), a, b))
        return out

    def _closed_norm(self, v):
        np = _np()
        z1, z2, _ = self.rates(v)
        tot = 0.0
        for val, a, b in self._segments():
            ends = np.array([a - self.bias, b - self.bias])
            i1 = _kernel_integral(np, z1, ends, self.sigma).real
            i2 = _kernel_integral(np, z2, ends, self.sigma).real
            d1, d2 = i1[1] - i1[0], i2[1] - i2[0]
            tot += val * (0.5 * (d1 + d2) + v["A_dg"] * 0.5 * (d1 - d2))
        return tot

    def _quad_norm(self, v, panels: int):
        """Composite 20-point Gauss-Legendre of acc E over [lo, hi_eff] with breaks at the acceptance edges."""
        np = _np()
        z1, z2, _ = self.rates(v)
        slow = min(z1, z2)
        hi = self.hi if math.isfinite(self.hi) else max(self.lo, self.bias) + 80.0 / slow + 12.0 * self.sigma
        lo = self.lo if math.isfinite(self.lo) else min(self.bias, 0.0) - 12.0 * max(self.sigma, 1e-12)
        brk = {lo, hi}
        for x in (self.bias, self.bias + 1.0 / slow):
            if lo < x < hi:
                brk.add(x)
        if self._acc_kind == "histogram":
            brk |= {e for e in self.acc.fam.opts["acceptance"]["edges"] if lo < e < hi}
        pts = sorted(brk)
        xs, ws = np.polynomial.legendre.leggauss(20)
        nodes, wts = [], []
        for a, b in zip(pts, pts[1:]):
            m = max(1, int(round(panels * (b - a) / (hi - lo))))
            edges = np.linspace(a, b, m + 1)
            for c, d in zip(edges, edges[1:]):
                nodes.append(0.5 * (d - c) * xs + 0.5 * (d + c))
                wts.append(0.5 * (d - c) * ws)
        tq = np.concatenate(nodes)
        wq = np.concatenate(wts)
        E, _ = self.terms(v, tq - self.bias)
        return float(np.sum(wq * self.acceptance(tq) * E))

    def norm(self, v):
        key = (v["tau"], v["dgamma"], v["A_dg"])
        hit = self._norm_cache.get(key)
        if hit is None:
            if self._acc_kind in ("none", "histogram"):
                hit = (self._closed_norm(v), "analytic")
            else:
                hit = (self._quad_norm(v, 400), "quadrature")
            if len(self._norm_cache) > 64:
                self._norm_cache.clear()
            self._norm_cache[key] = hit
        return hit

    def verify_norm(self, v):
        """Relative difference of the normalization in use and a composite Gauss-Legendre quadrature (400 panels: an
        independent method for a closed form; for a quadrature normalization the same rule at 800 panels, i.e. a
        refinement check, not an independent method)."""
        val, method = self.norm(v)
        check = self._quad_norm(v, 800 if method == "quadrature" else 400)
        return abs(check - val) / abs(val), method

    def logp(self, th, p_cal=None):
        np = _np()
        v = self.values(th)
        p = self.p_cal if p_cal is None else p_cal
        om = _mistag(p, self.eta, self.eta_ref, self.t.size)
        D = 1 - 2 * om
        E, O = self.terms(v, self.u)
        dens = np.where(self.tagged, 0.5 * (E + self.q * D * O), E)
        n, _ = self.norm(v)
        with np.errstate(divide="ignore", invalid="ignore"):
            out = np.log(dens) - math.log(n) if n > 0 else np.full(dens.shape, -np.inf)
        return np.where(dens > 0, out, -np.inf)

    def nll(self, th, p_cal=None):
        np = _np()
        v = self.values(th)
        z1, z2, _ = self.rates(v)
        if not (v["tau"] > 0 and min(z1, z2) > 0):
            return math.inf
        lp = self.logp(th, p_cal)
        if not np.all(np.isfinite(lp)):
            return math.inf
        return float(-np.sum(self.w * lp))


DM_WINDOW, DM_POINTS = 3.0, 25      # dm - start in 1 / tau searched for other minima on each side, points in all
DM_RIDGE = 1e-2                     # smallest |dm| of the scan in 1 / tau when S is free
DM_KEPT = 5.0                       # -ln L above the lowest point of the scan up to which a dip is fitted
DM_TIE = 1e-4                       # -ln L by which another minimum must be lower than the start's to replace it


def _dm_search(nll, model: DecayModel, x0, first):
    """Other minima in dm. With S or C free, -ln L of a finite sample has several minima in dm, about pi / (the time
    range covered) apart, and a fit from one start ends in the nearest. Scan dm over the start +- DM_WINDOW / tau with S
    and C fitted at each point, fit all parameters from every dip, keep the lowest minimum. dm -> -dm, S -> -S leaves
    the likelihood unchanged: with S free the scan stays on the side of the start and the result is given there.
    If -ln L is lower where no fit converges (dm towards 0 with S beyond all bounds), there is no best fit: the result
    is then not converged.
    Returns (FitResult, record)."""
    from core.stats import fit_diagnostics as fd
    np = _np()
    free, i = model.free, model.free.index("dm")
    tau, start = model.phys["tau"], float(x0[i])
    inner = [j for j, n in enumerate(free) if n in ("S", "C")]
    side = -1.0 if start < 0 else 1.0
    mirror = "S" in free

    def turned(x):
        x = [float(v) for v in x]
        if mirror and x[i] * side < 0:
            x[i], x[free.index("S")] = -x[i], -x[free.index("S")]
        return x
    base = turned(first.x) if first.ok else [float(v) for v in x0]
    grid = start + np.linspace(-DM_WINDOW, DM_WINDOW, DM_POINTS) / tau
    if mirror:
        # near dm = 0 only the product dm S is measured: the first point shows whether -ln L is lowest there
        grid = np.abs(grid)
    record: dict = {"window": sorted(side * float(v) if mirror else float(v) for v in (min(grid), max(grid)))}
    if mirror:
        grid = np.unique(np.append(grid, DM_RIDGE / tau)) * side
        grid.sort()
        record["point_near_zero"] = side * DM_RIDGE / tau
    points = []
    for g in grid:
        x = list(base)
        x[i] = float(g)

        def at(z, x=x):
            y = list(x)
            for j, v in zip(inner, z):
                y[j] = float(v)
            return nll(y)
        if inner:
            # S = C = 0 is allowed at every dm. The S of a first fit at dm near 0 can be far beyond 1: elsewhere the density is
            # negative there, and the scan would see no other minimum
            seed = min([0.0] * len(inner), [base[j] for j in inner], key=at)
            r = fd.newton_fit(at, seed, max_iter=8)
            for j, v in zip(inner, r.x):
                x[j] = float(v)
        points.append((nll(x), x))
    low = min((v for v, _ in points if math.isfinite(v)), default=math.inf)
    dips = [x for k, (v, x) in enumerate(points) if v <= low + DM_KEPT
            and v <= min([points[q][0] for q in (k - 1, k + 1) if 0 <= q < len(points)])]
    found = [first] if first.ok else []
    open_end = None
    for x in dips:
        r = _refined(nll, x, model.units)
        found.append(r)
        if not r.ok and math.isfinite(r.fval) and (open_end is None or r.fval < open_end.fval):
            open_end = r
    minima: list = []
    for r in (r for r in found if r.ok):
        r.x = turned(r.x)
        if all(abs(r.x[i] - m.x[i]) > 1e-3 / tau for m in minima):
            minima.append(r)
    record["points"] = len(points)
    if not minima:
        return first, {**record, "minima": []}
    best = min(minima, key=lambda r: r.fval)
    if open_end is not None and open_end.fval < best.fval - DM_TIE:
        record["lower_without_minimum"] = {"dm": float(open_end.x[i]), "delta_nll": float(open_end.fval - best.fval)}
    if first.ok and minima[0].fval <= best.fval + DM_TIE:
        best = minima[0]
    record["minima"] = [{"dm": float(m.x[i]), "delta_nll": float(m.fval - best.fval)}
                        for m in sorted(minima, key=lambda r: r.fval)]
    if "lower_without_minimum" in record:
        best = fd.FitResult(best.x, best.fval, "failed", [*best.reasons, "lower_nll_without_minimum"], best.iterations, best.edm,
                            best.stop, best.warnings, best.hessian)
    return best, record


def _decay_inputs(doc, ctx):
    """Validate the time-fit input; returns the DecayModel arguments."""
    np = _np()
    from core.stats import shapes
    t = _array(doc.get("t"), "t", cond="events-inside-range")
    q, eta = _tags(ctx, doc.get("tag"), doc.get("eta"), t.size)
    cal = _calibration(ctx, doc.get("calibration"), eta)
    om = _mistag(cal[0], eta, cal[2], t.size)
    _check_mistag(ctx, om, q)
    try:
        lo, hi = shapes.read_range(doc.get("range"))
    except shapes.ShapeError as exc:
        raise FlavourError(f"range: {exc}", "events-inside-range") from None
    outside = int(np.sum((t < lo) | (t > hi)))
    ctx.check("events-inside-range", outside == 0, evidence={"outside": outside},
              message=f"{outside} decay times outside the range [{lo:g}, {hi:g}]")
    phys = doc.get("physics")
    if not isinstance(phys, dict):
        raise FlavourError("physics is {tau, dm, S, C, dgamma?, A_dg?}", "parameters-in-domain")
    phys = {"dgamma": 0.0, "A_dg": 0.0, **phys}
    if sorted(phys) != sorted(PHYSICS) or not all(_finite(phys[k]) for k in PHYSICS):
        raise FlavourError(f"physics needs finite {list(PHYSICS)} (dgamma and A_dg default 0)", "parameters-in-domain")
    phys = {k: float(v) for k, v in phys.items()}
    free = doc.get("free", ["S", "C"])
    if not (isinstance(free, list) and free and all(f in PHYSICS for f in free) and len(set(free)) == len(free)):
        raise FlavourError(f"free is a non-empty list of distinct names from {list(PHYSICS)}")
    res = doc.get("resolution")
    if not isinstance(res, dict) or not _finite(res.get("sigma_t")) or not _finite(res.get("bias", 0.0)):
        raise FlavourError("resolution is {sigma_t, bias?}", "parameters-in-domain")
    sigma, bias = float(res["sigma_t"]), float(res.get("bias", 0.0))
    g = 1 / phys["tau"] if phys["tau"] > 0 else -1.0
    dom = phys["tau"] > 0 and sigma >= 0 and g - 0.5 * abs(phys["dgamma"]) > 0
    ctx.check("parameters-in-domain", dom, evidence={"tau": phys["tau"], "sigma_t": sigma, "dgamma": phys["dgamma"]},
              message="tau > 0, sigma_t >= 0 and |dgamma| / 2 < 1 / tau are needed (a normalizable decay)")
    acc = doc.get("acceptance")
    acc_shape = None
    if acc is not None:
        if not isinstance(acc, dict):
            raise FlavourError("acceptance is {kind: none | power | histogram, ...} (core/stats/shapes.py decay)")
        ctx.check("acceptance-measured-time", acc.get("time", "measured") == "measured",
                  message="time-fit applies the acceptance to the measured decay time; an acceptance of the true time "
                          "(shapes.py decay, time true) is not supported here")
        a = dict(acc)
        a["time"] = "measured"
        try:
            acc_shape = shapes.make("decay", {"tau": 1.0, "sigma_t": 0.0, "bias": 0.0}, 0.0, math.inf,
                                    {"acceptance": a})
        except shapes.ShapeError as exc:
            raise FlavourError(f"acceptance: {exc}", "parameters-in-domain") from None
        if acc.get("kind", "none") == "none":
            acc_shape = None
    else:
        ctx.check("acceptance-measured-time", True)
    return t, q, eta, cal[:3], lo, hi, phys, free, sigma, bias, acc_shape


def op_time_fit(doc: dict, options=None) -> dict:
    ctx = _context("time-fit", options)
    np = _np()
    t, q, eta, cal, lo, hi, phys, free, sigma, bias, acc_shape = _decay_inputs(doc, ctx)
    wts = Weights(doc.get("weights"), t.size, ctx)
    ctx.check("no-tagging-asymmetry")
    if any(f in ("S", "C") for f in free):
        Dv = np.where(q != 0, 1 - 2 * _mistag(cal[0], eta, cal[2], t.size), 0.0)
        ctx.check("dilution-nonzero", bool(np.any(Dv != 0)), evidence={"tagged": int(np.sum(q != 0))},
                  message="no tagged event with a non-zero dilution: S and C are not identified")
    model = DecayModel(t, q, eta, cal, lo, hi, phys, free, sigma, bias, acc_shape, wts.w)
    rel, method = model.verify_norm(phys)
    ctx.check("normalization-verified", rel, evidence={"relative_difference": rel, "method": method},
              message=f"the decay-time normalization differs from its quadrature check by {rel:.3g} (relative)")
    spec = _bind(model_spec_document("time-fit", decay_parts(doc, model)))
    x0 = [phys[f] for f in free]
    def nll(th):
        return spec.nll([float(v) for v in th])
    r = _refined(nll, x0, model.units)
    search = None
    if "dm" in free and ("S" in free or "C" in free):
        r, search = _dm_search(nll, model, x0, r)
    _check_fit(ctx, r)
    out = {"label": LABEL, "status": "ok", "operation": "time-fit", "events": int(t.size),
           "tagged": int(np.sum(q != 0)), "free": free, "fit": r.as_dict(),
           "weights": {"kind": wts.kind, "sum": wts.total, "kish_effective": wts.kish()},
           "normalization": {"method": method, "relative_difference": rel},
           **({"dm_search": search} if search else {})}
    if not r.ok:
        return ctx.finish(out)
    th = np.asarray(r.x)
    v = model.values(th)
    rel2, _ = model.verify_norm(v)
    ctx.check("normalization-verified", rel2, evidence={"relative_difference": rel2, "at": "fitted point"})
    res = decay_uncertainties(model, wts, th)
    known = _check_covariance(ctx, res["stat"])
    if "S" in free or "C" in free:
        s2c2 = v["S"] ** 2 + v["C"] ** 2
        ctx.check("physical-boundary", s2c2 <= 1.0, evidence={"S2_plus_C2": float(s2c2)},
                  message=f"S^2 + C^2 = {s2c2:.4g} > 1 at the estimate; its errors are a local approximation")
    out.update({"parameters": dict(zip(free, map(float, th))), "nll": float(r.fval),
                "fixed": {k: phys[k] for k in PHYSICS if k not in free}})
    if not known:
        out["uncertainty"] = {k: dict.fromkeys(free) for k in ("statistical", "calibration", "total")}
        return ctx.finish(out)
    out.update({
                "uncertainty": {"statistical": dict(zip(free, _errors(res["stat"]))),
                                "calibration": dict(zip(free, _errors(res["cal"]))),
                                "total": dict(zip(free, _errors(res["total"])))},
                "covariance": {"parameters": free, "statistical": _matrix(res["stat"]),
                               "calibration": _matrix(res["cal"]), "total": _matrix(res["total"]),
                               "statistical_method": res["method"]}})
    return ctx.finish(out)


def decay_uncertainties(model: DecayModel, wts: Weights, th) -> dict:
    """Covariances at th, computed in th / model.units and returned in the user's units."""
    np = _np()
    units = model.units
    th = np.asarray(th, float) / units

    def f(x, *args):
        return model.nll(x * units, *args)
    h = _steps(f, th)
    H = _hessian(f, th, h)
    S = _scores(lambda x: model.logp(x * units), th, h)
    stat, method = wts.covariance(th, S, H)
    p = model.p_cal
    hp = np.array([1e-4 * max(1e-2, abs(x)) for x in p])
    cross = np.zeros((th.size, p.size))
    for j in range(p.size):
        e = np.zeros(p.size)
        e[j] = hp[j]

        def grad(pc):
            return np.array([(f(th + ei, pc) - f(th - ei, pc)) / (2 * h[i]) for i, ei in
                             enumerate(np.diag(h))])
        cross[:, j] = (grad(p + e) - grad(p - e)) / (2 * hp[j])
    J = -np.linalg.solve(H, cross)
    cal = J @ model.cov_cal @ J.T
    square = np.outer(units, units)
    return {"stat": stat * square, "cal": cal * square, "total": (stat + cal) * square, "method": method,
            "jacobian": J * units[:, None]}


def decay_parts(doc, model: DecayModel) -> dict:
    return {"model": {"range": [model.lo, model.hi], "physics": model.phys, "free": model.free,
                      "resolution": {"sigma_t": model.sigma, "bias": model.bias},
                      "acceptance": doc.get("acceptance"),
                      "calibration": {"p": [float(x) for x in model.p_cal], "eta_ref": model.eta_ref}},
            "blocks": {"t": model.t.tolist(), "tag": model.q.tolist(),
                       **({"eta": model.eta.tolist()} if model.eta is not None else {}), "w": model.w.tolist()}}


# ------------------------------------------------------------------------------------------- model-spec adapters
def model_spec_document(kind: str, parts: dict) -> dict:
    """A spec-form model-spec/1 document of an amplitude-fit or time-fit model; parts from doc_amplitude_parts or
    decay_parts. Data blocks are flat float lists (amplitudes row-major, events x components)."""
    if kind == "amplitude-fit":
        comps = parts["components"]
        params = [{"name": f"{part}_{c}", "init": 1.0 if part == "re" else 0.0, "role": "poi"}
                  for c in comps[1:] for part in ("re", "im")]
        return {"schema": "model-spec/1", "mode": "spec", "parameters": params,
                "nll": {"family": "unbinned", "implementation": {"kind": "adapter", "ref": AMPLITUDE_ID},
                        "constants": "theta-free-dropped",
                        "dropped_terms": ["sum_i w_i ln(efficiency x phase-space density at x_i)"],
                        "data_blocks": sorted(parts["blocks"])},
                "generator": {"provides": False},
                "properties": {"extended": False, "weighted_events": True},
                "metadata": {"provenance": {"amplitude_model": {"components": comps, "shapes": parts["shapes"],
                                                                "normalization": "monte-carlo (MC integral matrix "
                                                                "from the mc blocks; its error is propagated by the "
                                                                "tool, not part of -ln L)"}}},
                "_blocks": parts["blocks"]}
    m = parts["model"]
    params = [{"name": n, "init": m["physics"][n], "role": "poi"} for n in m["free"]]
    return {"schema": "model-spec/1", "mode": "spec", "parameters": params,
            "nll": {"family": "unbinned", "implementation": {"kind": "adapter", "ref": DECAY_ID},
                    "constants": "theta-free-dropped",
                    "dropped_terms": ["sum_i w_i ln acc(t_i)", "sum_i w_i ln 2 over the untagged events"],
                    "data_blocks": sorted(parts["blocks"]),
                    "normalization": {"method": "analytic" if (m["acceptance"] or {}).get("kind", "none")
                                      in ("none", "histogram") else "quadrature", "rel_error_bound": NORM_TOL}},
            "generator": {"provides": False},
            "properties": {"extended": False, "weighted_events": True},
            "metadata": {"provenance": {"decay_model": m}},
            "_blocks": parts["blocks"]}


def _bind(doc: dict):
    from core.stats import model_spec as ms
    d = {k: v for k, v in doc.items() if k != "_blocks"}
    return ms.from_document(d, dataset=doc["_blocks"])


def _amplitude_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter amplitude-mc: metadata.provenance.amplitude_model {components, shapes}; data blocks data_re,
    data_im (events x K), mc_re, mc_im (MC events x K), mc_w, w. -ln L = -sum w_i ln |a_i|^2 + (sum w) ln (c^H M c)."""
    from core.stats.model_spec import Binding, ModelSpecError, parameters_from
    np = _np()
    am = ((doc.get("metadata") or {}).get("provenance") or {}).get("amplitude_model")
    need = ("data_re", "data_im", "mc_re", "mc_im", "mc_w", "w")
    if not isinstance(am, dict) or any(k not in blocks for k in need):
        raise ModelSpecError(f"{AMPLITUDE_ID}: needs metadata.provenance.amplitude_model and the blocks {list(need)}")
    shp = am["shapes"]
    params = parameters_from(doc["parameters"])

    def arrays(b):
        A = np.asarray(b["data_re"], float).reshape(shp["data_re"]) + 1j * np.asarray(b["data_im"], float).reshape(shp["data_im"])
        B = np.asarray(b["mc_re"], float).reshape(shp["mc_re"]) + 1j * np.asarray(b["mc_im"], float).reshape(shp["mc_im"])
        return AmplitudeModel(A, B, np.asarray(b["mc_w"], float), np.asarray(b["w"], float))
    bound = {"blocks": blocks, "model": arrays(blocks)}

    def value(th, b):
        mdl = bound["model"] if b is None or b is bound["blocks"] else arrays(b)
        return mdl.nll(th)
    shapes = {k: list(shp[k]) for k in need}
    return Binding(value, blocks, shapes, None, None, None, (), "python-random", None,
                   {"tool": f"{ENTRY} amplitude-fit"},
                   tuple(f"{part}_{c}" for c in am["components"][1:] for part in ("re", "im"))), params


def _decay_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter tagged-decay-time: metadata.provenance.decay_model {range, physics, free, resolution,
    acceptance, calibration}; data blocks t, tag, eta (optional), w."""
    from core.stats import shapes
    from core.stats.model_spec import Binding, ModelSpecError, parameters_from
    np = _np()
    m = ((doc.get("metadata") or {}).get("provenance") or {}).get("decay_model")
    if not isinstance(m, dict) or any(k not in blocks for k in ("t", "tag", "w")):
        raise ModelSpecError(f"{DECAY_ID}: needs metadata.provenance.decay_model and the blocks t, tag, w")
    params = parameters_from(doc["parameters"])

    def build(b):
        acc = m.get("acceptance")
        acc_shape = None
        if acc and acc.get("kind", "none") != "none":
            a = dict(acc)
            a["time"] = "measured"
            acc_shape = shapes.make("decay", {"tau": 1.0, "sigma_t": 0.0, "bias": 0.0}, 0.0, math.inf,
                                    {"acceptance": a})
        cal = m["calibration"]
        eta = np.asarray(b["eta"], float) if "eta" in b else None
        lo, hi = shapes.read_range(m["range"])
        return DecayModel(np.asarray(b["t"], float), np.asarray(b["tag"], float), eta,
                          (np.asarray(cal["p"], float), np.zeros((len(cal["p"]),) * 2), float(cal["eta_ref"])),
                          lo, hi, m["physics"], m["free"], float(m["resolution"]["sigma_t"]),
                          float(m["resolution"]["bias"]), acc_shape, np.asarray(b["w"], float))
    bound = {"blocks": blocks, "model": build(blocks)}

    def value(th, b):
        mdl = bound["model"] if b is None or b is bound["blocks"] else build(b)
        return mdl.nll(np.asarray(th, float))
    shapes_ = {k: [len(v)] for k, v in blocks.items()}
    return Binding(value, blocks, shapes_, None, None, None, (), "python-random", None,
                   {"tool": f"{ENTRY} time-fit"}, tuple(m["free"])), params


def register_model_spec_adapters() -> bool:
    from core.stats.model_spec import register_adapter
    register_adapter(AMPLITUDE_ID, _amplitude_factory)
    register_adapter(DECAY_ID, _decay_factory)
    return True


# ------------------------------------------------------------------------------------------- CLI
def _context(operation: str, options):
    from core.stats import applicability
    return applicability.Context(applicability.load(ENTRY, operation), options, error=FlavourError)


def _guarded(ctx, exc: FlavourError):
    """Record a reject condition through the context (it raises) or raise the error itself."""
    if exc.cond in ctx.conditions:
        ctx.check(exc.cond, False, message=str(exc))
    raise exc


def _guarded_call(ctx, fn):
    try:
        return fn()
    except FlavourError as exc:
        _guarded(ctx, exc)


OPERATIONS = {"amplitude-fit": op_amplitude_fit, "moments": op_moments, "tagging": op_tagging,
              "time-fit": op_time_fit}


def build_parser():
    from core.stats import applicability
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    helps = {"amplitude-fit": "coherent amplitude fit with the MC normalization integral and its error",
             "moments": "angular moments (Legendre and Fourier products) with folding and covariance",
             "tagging": "flavour-tagging efficiency, dilution, tagging power and a dilution-corrected asymmetry",
             "time-fit": "tagged decay-time fit (S, C, ...) with resolution, acceptance and mistag propagation"}
    for name, text in helps.items():
        p = sub.add_parser(name, help=text)
        p.add_argument("--input", required=True, help="JSON input (module docstring)")
        applicability.add_argument(p)
    return parser


def json_safe(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None if math.isnan(x) else ("inf" if x > 0 else "-inf")
    if isinstance(x, dict):
        return {k: json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [json_safe(v) for v in x]
    return x


def main(argv=None) -> int:
    from core import trace
    from core.stats import applicability
    from core.status import exit_code
    args = build_parser().parse_args(argv)
    try:
        options = applicability.read_options(args.applicability, FlavourError)
        try:
            doc = json.loads(Path(args.input).read_text(encoding="utf-8"))
        except OSError as exc:
            raise FlavourError(f"cannot read the input file: {exc}") from None
        except ValueError as exc:
            raise FlavourError(f"the input file is not JSON: {exc}") from None
        if not isinstance(doc, dict):
            raise FlavourError("the input is a JSON object")
        import numpy  # noqa: F401  (needs NumPy and SciPy: exit 3 without them)
        import scipy  # noqa: F401
        result = OPERATIONS[args.command](doc, options)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=2))
        return 3
    except ImportError as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": f"missing dependency: {exc}"}, indent=2))
        return 3
    except FlavourError as exc:
        cond = exc.cond
        if cond is None:   # a reject fired through the applicability context: "<condition id>: <reason>"
            head = str(exc).split(": ", 1)[0]
            try:
                ids = {c["id"] for c in applicability.load(ENTRY, args.command).get("conditions", [])}
            except applicability.DeclarationMissing:
                ids = set()
            cond = head if head in ids else None
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc),
                          **({"condition": cond} if cond else {})}, indent=2))
        return 2
    except (ArithmeticError, ValueError) as exc:   # numpy.linalg.LinAlgError is a ValueError
        print(json.dumps({"label": LABEL, "status": "failed", "error": f"numerical failure: {type(exc).__name__}: {exc}"},
                         indent=2))
        return 1
    print(json.dumps(json_safe({**result, "trace": trace.provenance()}), indent=2, allow_nan=False, default=str))
    return exit_code(result["status"])


register_model_spec_adapters()

if __name__ == "__main__":
    sys.exit(main())
