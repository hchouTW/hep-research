#!/usr/bin/env python3
"""Linear Gaussian state-space models of a binned time series: Kalman filter, smoother and maximum-likelihood
hyperparameters, with a toy-calibrated test of a zero state-noise variance (hep-statistics DOM-3). A thin domain tool
(Part B G4): the hyperparameter fits and their convergence verdicts are core/stats/fit_diagnostics.py's (newton_fit,
boundary_minimum), the zero-noise limit is core/stats/change_point.py's weighted fit, the toy seeds are
core/stats/toy_ensemble.py's, the toys come from the model's plug-in generator bound as a model-spec/1 opaque model
(core/stats/model_spec.py from_callable), and the conditions are the tool contract's (core/stats/applicability.py).
The topic text is state-space-models.md (references of hep-statistics).

Model. Observation y_i = Z x_i + e_i at times t_i (strictly increasing; default 0, 1, ...), e_i ~ N(0, sigma_i^2 + w)
independent, sigma_i the given errors and w the optional irregular variance. The state x holds the declared components:
  level      random walk: level(t + dt) = level(t) + slope dt + N(0, q_level dt)  (diffuse start);
  slope      local linear trend (implies level), the continuous-time integrated random walk: the slope is a random
             walk with variance q_slope dt and Q = [[q_level dt + q_slope dt^3 / 3, q_slope dt^2 / 2],
             [q_slope dt^2 / 2, q_slope dt]]  (diffuse start of level and slope);
  ar1        stationary AR(1) on the sample index: c_(i+1) = phi c_i + N(0, s2 (1 - phi^2)), stationary start N(0, s2);
  ou         Ornstein-Uhlenbeck in time (uneven sampling): a = exp(-dt / tau), c(t + dt) = a c(t) + N(0, s2 (1 - a^2)).
ar1 and ou are the red-noise models of periodicity_scan.py (the same recursions and stationary variance); the OU
correlation exp(-|dt| / tau) is the exp-time kernel of build_covariance.py; with tau -> infinity at fixed 2 s2 / tau
the OU component becomes the random-walk level of rate q_level = 2 s2 / tau (the local-level limit). Z sums level and
the stationary component. Every variance (q_level, q_slope, s2, w) and the dynamics (phi, tau) is fixed (a number) or
"free" (maximum likelihood).
Initialization of the level and slope: "diffuse" (default; the exact diffuse likelihood of the augmented Kalman filter,
de Jong 1991, equal to the restricted likelihood of y = X delta + u) or "fixed" (the initial level and slope are fixed
unknown parameters estimated by maximum likelihood: the profile likelihood, without the ln|S| term). The two differ in
how often a zero state variance is estimated: for a local-level model with T = 100 the ML estimate of q_level is 0 with
probability about 0.65 (diffuse) and about 0.93 (fixed) when q_level = 0 (task spec Part B section 6.8 DOM-3).
Smoother: the Durbin-Koopman backward recursion on the augmented filter; the smoothed covariance includes the
uncertainty of the initial level and slope (P - P N P + G S^-1 G^T). The smoothed intervals are conditional on the
fitted hyperparameters (plug-in); with free hyperparameters this is a warned approximation (hyperparameters-known).
Residuals: the standardized one-step innovations after the diffuse start (n - d of them, d = number of diffuse states),
N(0, 1) and independent under the model; the Ljung-Box test is the one of modulation_series_fit.py (the mean-subtracted
autocorrelation up to min(10, max(1, n // 4)) lags, Q = n (n + 2) sum rho_k^2 / (n - k), chi2 with as many degrees of
freedom as lags, no reduction for fitted hyperparameters).

Operations:
  smooth   fit the free hyperparameters (every subset of free variances at 0 is a candidate, so a variance on its
           bound is found exactly; a bound is accepted only through fit_diagnostics.boundary_minimum), then filter
           and smooth: per time the filtered and smoothed state (each component, and the signal Z x) with standard
           deviations and intervals at each --cl, the standardized innovations, the Ljung-Box test, and the zero-noise
           reference (change_point.weighted_fit: the weighted constant, or linear with a slope, which the model
           reproduces exactly when every state variance is 0).
  test     H0: the variance of --component (level, slope, ar1, ou, irregular) is 0, against it free.
           Statistic LR = 2 (NLL_0 - NLL_1) >= 0 (both maximized over the other free hyperparameters). The zero
           variance is a boundary value: its null distribution is calibrated with --toys plug-in toys from the null
           fit (the other hyperparameters and the initial state at their H0 estimates; the LR does not depend on the
           initial level and slope under either initialization), p = (1 + #{LR* >= LR}) / (1 + N), failed toy fits
           counted as exceeding. The chi-bar-square reference 1/2 chi2_0 + 1/2 chi2_1 is reported (never used) only
           for a stationary component (ar1, ou, irregular) whose dynamics are fixed; for a random-walk component it
           does not hold even asymptotically (the pile-up at 0 is well above 1/2), and for free phi or tau those are
           not identified at zero variance (the Davies problem). The fraction of toys with LR* = 0 is the estimated
           pile-up probability.

Applicability (tool contract contracts/tool_contracts/state_space.json; thresholds [Proposal], overridable with a
justification through --applicability): times-ordered (reject), measurement-errors-independent (refuse when a given
covariance has an off-diagonal correlation above 0.05; not checked without a covariance), gaussian-measurement-errors
(refuse when given counts fall below 20: low Poisson counts need a non-Gaussian state-space method, which the plugin
does not ship; not checked without counts), fit-converged (fail), boundary-minimum (fail; a valid one is listed in the
summary), variance-on-boundary (warn: a state variance estimated at 0, whose ML estimate piles up there; test it with
test), hyperparameters-known (warn: plug-in smoothed intervals), residual-whiteness (warn below p = 0.01; the p-value is
in the ledger; a level-alpha test fails a fraction alpha of correct models), residual-whiteness-strict (fail below its
threshold, 0 by default: fires only under a strict threshold declared in advance through --applicability);
test also: boundary-null-calibrated (calibrate: the asymptotic reference is never valid at the boundary; with --toys
the toy p-value replaces it, method-switched; without, incomplete), toy-fits-converged (fail above 1% failed toy fits),
and the shared ensemble-consistency check (plug-in); the shared davies condition does not apply (no asymptotic reference
is ever used).

Input JSON (--input): {"values": [...], "errors": [...] (> 0) or "covariance": [[...]] (its diagonal gives the errors;
  used only for the independence check), "times": [...] (optional), "counts": [...] (optional, the event counts behind
  each value), "model": {"level": {"variance": X | "free"}, "slope": {"variance": X | "free"},
  "ar1": {"phi": X | "free", "variance": X | "free"} | "ou": {"tau": X | "free", "variance": X | "free"},
  "irregular": {"variance": X | "free"}}, "initial": "diffuse" | "fixed"}
Usage: state_space.py smooth --input SERIES.json [--cl 0.6827 [--cl 0.95]] [--applicability FILE] [--status LABEL]
       state_space.py test --input SERIES.json --component level --toys 999 --seed 1 [--applicability FILE]
Caps: points <= 20000 (validated range; --allow-outside-validated-range, outputs labeled outside-validated-range);
toys <= 10000 (partition larger runs; not overridable).
Output JSON: status, status_label, operation, model (components, initial, n, d), hyperparameters {name: {estimate,
fixed, at_bound}}, nll, loglik, fit_diagnostics, filtered, smoothed {component: {mean, sd, intervals}}, innovations,
whiteness {ljung_box_q, lags, p_value}, zero_noise_reference (smooth); statistic, p_value, toys, failed_toys,
pile_up_fraction, chibar_reference (test); assumption_ledger, warnings, label.
Exit codes: 0 ok; 1 refused or failed (non-Gaussian counts, correlated errors, a fit that did not converge or stops on
a bound that is not a valid minimum, strict whiteness failure, too many failed toy fits); 2 bad input (also a reject
condition or a cap); 3 incomplete (test without --toys; a missing applicability declaration). Output labelled
[General method]. Standard library only.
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
import importlib
import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/state_space.py"  # key of the declarations in the applicability table
DEFAULT_CL = 0.682689492137086   # 1 sigma, two-sided
COMPONENTS = ("level", "slope", "ar1", "ou", "irregular")
INITIAL = ("diffuse", "fixed")
INPUT_KEYS = {"values", "errors", "covariance", "times", "counts", "model", "initial"}
COMPONENT_KEYS = {"level": {"variance"}, "slope": {"variance"}, "ar1": {"phi", "variance"},
                  "ou": {"tau", "variance"}, "irregular": {"variance"}}
MAX_POINTS = 20_000
MAX_TOYS = 10_000
ACF_MAX_LAG = 10                 # as modulation_series_fit.py
ZERO_TIE = 1e-8                  # an interior fit within this NLL of the zero-variance fit is the zero-variance fit
TINY_REL = 1e-10                 # an interior variance below this times the scale counts as on the bound
LOG2PI = math.log(2.0 * math.pi)


class StateSpaceError(ValueError):
    """Malformed or inconsistent input (exit 2)."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def _plugin_root() -> str:
    return str(Path(__file__).resolve().parents[3])


def _import(name: str):
    """A plugin module (core.*), with the plugin root added only if the import needs it."""
    try:
        return importlib.import_module(name)
    except ImportError:
        if _plugin_root() not in sys.path:
            sys.path.insert(0, _plugin_root())
        return importlib.import_module(name)


# --------------------------------------------------------------------------------------------- model
class Model:
    """The declared components: state layout, which hyperparameters are free, the transition for a step."""

    def __init__(self, spec: dict, initial: str = "diffuse"):
        if not isinstance(spec, dict) or not spec:
            raise StateSpaceError("model must be an object with at least one component")
        unknown = set(spec) - set(COMPONENTS)
        if unknown:
            raise StateSpaceError(f"unknown model components {sorted(unknown)}; allowed {list(COMPONENTS)}")
        if "ar1" in spec and "ou" in spec:
            raise StateSpaceError("give at most one stationary component (ar1 or ou)")
        if initial not in INITIAL:
            raise StateSpaceError(f"initial must be one of {list(INITIAL)}")
        self.initial = initial
        self.spec = {}
        for name, comp in spec.items():
            if not isinstance(comp, dict) or set(comp) - COMPONENT_KEYS[name] or "variance" not in comp:
                raise StateSpaceError(f"model.{name} must be an object with keys {sorted(COMPONENT_KEYS[name])} "
                                      "(variance required)")
            if name in ("ar1", "ou"):
                key = "phi" if name == "ar1" else "tau"
                if key not in comp:
                    raise StateSpaceError(f"model.{name} needs {key}")
            self.spec[name] = dict(comp)
        self.has_level = "level" in spec or "slope" in spec
        self.has_slope = "slope" in spec
        self.cycle = "ar1" if "ar1" in spec else ("ou" if "ou" in spec else None)
        if not (self.has_level or self.cycle):
            raise StateSpaceError("the model needs a state component (level, slope, ar1 or ou)")
        self.states = (["level"] if self.has_level else []) + (["slope"] if self.has_slope else []) + \
                      ([self.cycle] if self.cycle else [])
        self.m = len(self.states)
        self.d = int(self.has_level) + int(self.has_slope)
        self.z = [0.0 if s == "slope" else 1.0 for s in self.states]
        # hyperparameters in a fixed order: name, kind (variance or dynamics), component
        self.hyper = []
        if self.has_level:
            self.hyper.append(("level_variance", "variance", "level"))
        if self.has_slope:
            self.hyper.append(("slope_variance", "variance", "slope"))
        if self.cycle:
            self.hyper.append((f"{self.cycle}_variance", "variance", self.cycle))
            self.hyper.append(("ar1_phi" if self.cycle == "ar1" else "ou_tau", "dynamics", self.cycle))
        if "irregular" in spec:
            self.hyper.append(("irregular_variance", "variance", "irregular"))
        self.fixed: dict = {}
        self.free: list = []
        for name, kind, comp in self.hyper:
            key = "variance" if kind == "variance" else ("phi" if comp == "ar1" else "tau")
            val = self.spec.get(comp, {}).get(key, 0.0)   # slope without a level entry: no extra level noise
            if val == "free":
                self.free.append(name)
                continue
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
                raise StateSpaceError(f"model.{comp}.{key} must be a number or \"free\"")
            if kind == "variance" and val < 0:
                raise StateSpaceError(f"model.{comp}.variance must be >= 0")
            if name == "ar1_phi" and not -1.0 < val < 1.0:
                raise StateSpaceError("model.ar1.phi must lie in (-1, 1)")
            if name == "ou_tau" and val <= 0:
                raise StateSpaceError("model.ou.tau must be > 0")
            self.fixed[name] = float(val)

    def components(self) -> list:
        return [c for c in COMPONENTS if c in self.spec or (c == "level" and self.has_slope)]

    def transition(self, hp: dict, dt: float):
        """(T, Q) for a step dt from one observation to the next."""
        m = self.m
        t = [[0.0] * m for _ in range(m)]
        q = [[0.0] * m for _ in range(m)]
        k = 0
        if self.has_level:
            t[0][0] = 1.0
            ql = hp.get("level_variance", 0.0)
            q[0][0] = ql * dt
            k = 1
            if self.has_slope:
                qs = hp["slope_variance"]
                t[0][1] = dt
                t[1][1] = 1.0
                q[0][0] += qs * dt ** 3 / 3.0
                q[0][1] = q[1][0] = qs * dt * dt / 2.0
                q[1][1] = qs * dt
                k = 2
        if self.cycle:
            s2 = hp[f"{self.cycle}_variance"]
            a = hp["ar1_phi"] if self.cycle == "ar1" else math.exp(-dt / hp["ou_tau"])
            t[k][k] = a
            q[k][k] = s2 * (1.0 - a * a)
        return t, q


def _matvec(a, x):
    return [sum(r[j] * x[j] for j in range(len(x))) for r in a]


def _matmul(a, b):
    n, p = len(b), len(b[0]) if b else 0
    return [[sum(r[k] * b[k][j] for k in range(n)) for j in range(p)] for r in a]


def _transpose(a):
    return [list(c) for c in zip(*a)] if a and a[0] else [[] for _ in range(len(a[0]) if a else 0)]


def _inv_small(s):
    """Inverse and log-determinant of a symmetric 1x1 or 2x2 matrix; None if not positive definite."""
    d = len(s)
    if d == 0:
        return [], 0.0
    if d == 1:
        if not s[0][0] > 0:
            return None
        return [[1.0 / s[0][0]]], math.log(s[0][0])
    det = s[0][0] * s[1][1] - s[0][1] * s[1][0]
    if not (s[0][0] > 0 and det > 1e-14 * max(1e-300, s[0][0] * s[1][1])):
        return None
    return [[s[1][1] / det, -s[0][1] / det], [-s[1][0] / det, s[0][0] / det]], math.log(det)


# --------------------------------------------------------------------------------------------- filter and smoother
def kalman(model: Model, hp: dict, t, y, h, keep: bool = False):
    """Augmented Kalman filter (de Jong 1991): the data part (a, P) with the diffuse level and slope as unknown
    columns A. Returns None when an innovation variance is not positive or the diffuse part is not identified.
    A one-state model without keep takes the scalar path (_kalman_scalar), the same recursion written out."""
    if model.m == 1 and not keep:
        return _kalman_scalar(model, hp, t, y, h)
    m, d = model.m, model.d
    z = model.z
    w = hp.get("irregular_variance", 0.0)
    a = [0.0] * m
    amat = [[1.0 if (i == j) else 0.0 for j in range(d)] for i in range(m)]
    p = [[0.0] * m for _ in range(m)]
    if model.cycle:
        p[m - 1][m - 1] = hp[f"{model.cycle}_variance"]
    sum_logf = sum_v2f = 0.0
    smat = [[0.0] * d for _ in range(d)]
    svec = [0.0] * d
    steps = [] if keep else None
    innov = []
    n = len(y)
    for i in range(n):
        pz = [sum(p[k][j] * z[j] for j in range(m)) for k in range(m)]
        f = sum(z[k] * pz[k] for k in range(m)) + h[i] + w
        if not (f > 0 and math.isfinite(f)):
            return None
        v = y[i] - sum(z[k] * a[k] for k in range(m))
        e = [sum(z[k] * amat[k][j] for k in range(m)) for j in range(d)]
        # the proper (collapsed) innovation once the diffuse part is identified by the earlier points
        inv_prev = _inv_small(smat) if i >= d else None
        if inv_prev is not None:
            sinv = inv_prev[0]
            dhat = _matvec(sinv, svec)
            ev = v - sum(e[j] * dhat[j] for j in range(d))
            fe = f + sum(e[j] * sum(sinv[j][k] * e[k] for k in range(d)) for j in range(d))
            innov.append(ev / math.sqrt(fe))
        sum_logf += math.log(f)
        sum_v2f += v * v / f
        for j in range(d):
            svec[j] += e[j] * v / f
            for k in range(d):
                smat[j][k] += e[j] * e[k] / f
        kg = [x / f for x in pz]
        if keep:
            steps.append({"a": list(a), "A": [list(r) for r in amat], "P": [list(r) for r in p], "v": v, "E": e,
                          "F": f, "K": kg})
        a = [a[k] + kg[k] * v for k in range(m)]
        amat = [[amat[k][j] - kg[k] * e[j] for j in range(d)] for k in range(m)]
        p = [[p[k][j] - pz[k] * pz[j] / f for j in range(m)] for k in range(m)]
        if keep:
            steps[-1].update(af=list(a), Af=[list(r) for r in amat], Pf=[list(r) for r in p],
                             S=[list(r) for r in smat], s=list(svec))
        if i + 1 < n:
            tm, qm = model.transition(hp, t[i + 1] - t[i])
            a = _matvec(tm, a)
            amat = _matmul(tm, amat) if d else [[] for _ in range(m)]
            p = _matmul(_matmul(tm, p), _transpose(tm))
            p = [[p[k][j] + qm[k][j] for j in range(m)] for k in range(m)]
            if keep:
                steps[-1]["T"] = tm
    inv = _inv_small(smat)
    if inv is None:
        return None
    sinv, logdet = inv
    dhat = _matvec(sinv, svec) if d else []
    quad = sum(svec[j] * dhat[j] for j in range(d))
    nll_fixed = 0.5 * (n * LOG2PI + sum_logf + sum_v2f - quad)
    nll_diffuse = 0.5 * ((n - d) * LOG2PI + sum_logf + sum_v2f - quad + logdet)
    return {"nll": nll_diffuse if model.initial == "diffuse" else nll_fixed, "nll_diffuse": nll_diffuse,
            "nll_fixed": nll_fixed, "delta": dhat, "S_inv": sinv, "steps": steps, "innovations": innov}


def _kalman_scalar(model: Model, hp: dict, t, y, h):
    """kalman() for one state (a level, or an AR(1) or OU component), likelihood and innovations only."""
    d = model.d
    w = hp.get("irregular_variance", 0.0)
    if d:
        q = hp.get("level_variance", 0.0)
        p, a_c, phi = 0.0, 1.0, None
    else:
        s2 = hp[f"{model.cycle}_variance"]
        p, a_c = s2, 0.0
        phi = hp.get("ar1_phi")
        tau = hp.get("ou_tau")
    a = 0.0
    sum_logf = sum_v2f = smat = svec = 0.0
    innov = []
    n = len(y)
    log = math.log
    for i in range(n):
        f = p + h[i] + w
        if not f > 0:
            return None
        v = y[i] - a
        e = a_c
        if i >= d and (not d or smat > 0):
            dh = svec / smat if d else 0.0
            fe = f + (e * e / smat if d else 0.0)
            innov.append((v - e * dh) / math.sqrt(fe))
        sum_logf += log(f)
        sum_v2f += v * v / f
        if d:
            svec += e * v / f
            smat += e * e / f
        k = p / f
        a += k * v
        a_c -= k * e
        p -= p * k
        if i + 1 < n:
            dt = t[i + 1] - t[i]
            if d:
                p += q * dt
            else:
                c = phi if phi is not None else math.exp(-dt / tau)
                a *= c
                p = c * c * p + s2 * (1.0 - c * c)
    if d and not smat > 0:
        return None
    dhat = [svec / smat] if d else []
    quad = svec * svec / smat if d else 0.0
    logdet = log(smat) if d else 0.0
    nll_fixed = 0.5 * (n * LOG2PI + sum_logf + sum_v2f - quad)
    nll_diffuse = 0.5 * ((n - d) * LOG2PI + sum_logf + sum_v2f - quad + logdet)
    return {"nll": nll_diffuse if model.initial == "diffuse" else nll_fixed, "nll_diffuse": nll_diffuse,
            "nll_fixed": nll_fixed, "delta": dhat, "S_inv": [[1.0 / smat]] if d else [], "steps": None,
            "innovations": innov}


def smooth(model: Model, kf: dict):
    """Durbin-Koopman state smoother on the augmented filter: smoothed means and covariances of the state, with the
    uncertainty of the diffuse start added (G S^-1 G^T)."""
    m, d = model.m, model.d
    z = model.z
    steps, dhat, sinv = kf["steps"], kf["delta"], kf["S_inv"]
    r = [0.0] * m
    nmat = [[0.0] * m for _ in range(m)]
    rmat = [[0.0] * d for _ in range(m)]
    means: list = [None] * len(steps)
    covs: list = [None] * len(steps)
    for i in range(len(steps) - 1, -1, -1):
        st = steps[i]
        f, v, e, kg, p = st["F"], st["v"], st["E"], st["K"], st["P"]
        if "T" in st:
            tm = st["T"]
            ikz = [[(1.0 if a == b else 0.0) - kg[a] * z[b] for b in range(m)] for a in range(m)]
            lmat = _matmul(tm, ikz)
            lt = _transpose(lmat)
            r = _matvec(lt, r)
            nmat = _matmul(_matmul(lt, nmat), lmat)
            rmat = _matmul(lt, rmat) if d else [[] for _ in range(m)]
        else:
            r = [0.0] * m
            nmat = [[0.0] * m for _ in range(m)]
            rmat = [[0.0] * d for _ in range(m)]
        r = [r[k] + z[k] * v / f for k in range(m)]
        nmat = [[nmat[a][b] + z[a] * z[b] / f for b in range(m)] for a in range(m)]
        rmat = [[rmat[k][j] + z[k] * e[j] / f for j in range(d)] for k in range(m)]
        pr = _matvec(p, r)
        g = [[st["A"][k][j] - sum(p[k][q] * rmat[q][j] for q in range(m)) for j in range(d)] for k in range(m)]
        mean = [st["a"][k] + pr[k] + sum(g[k][j] * dhat[j] for j in range(d)) for k in range(m)]
        pnp = _matmul(_matmul(p, nmat), p)
        gsg = _matmul(_matmul(g, sinv), _transpose(g)) if d else [[0.0] * m for _ in range(m)]
        cov = [[p[a][b] - pnp[a][b] + gsg[a][b] for b in range(m)] for a in range(m)]
        means[i], covs[i] = mean, cov
    return means, covs


def filtered(model: Model, kf: dict):
    """Filtered state (data up to and including each point), from the point where the diffuse start is identified."""
    m, d = model.m, model.d
    out_m, out_c = [], []
    for st in kf["steps"]:
        inv = _inv_small(st["S"])
        if inv is None:
            out_m.append(None)
            out_c.append(None)
            continue
        sinv = inv[0]
        dh = _matvec(sinv, st["s"]) if d else []
        af, amat, pf = st["af"], st["Af"], st["Pf"]
        out_m.append([af[k] + sum(amat[k][j] * dh[j] for j in range(d)) for k in range(m)])
        gsg = _matmul(_matmul(amat, sinv), _transpose(amat)) if d else [[0.0] * m for _ in range(m)]
        out_c.append([[pf[a][b] + gsg[a][b] for b in range(m)] for a in range(m)])
    return out_m, out_c


def ljung_box(series) -> dict:
    """The Ljung-Box statistic of modulation_series_fit.py (residual_acf): mean-subtracted autocorrelation up to
    min(10, max(1, n // 4)) lags, Q = n (n + 2) sum rho_k^2 / (n - k), p from chi2 with as many dof as lags."""
    chi2_sf = _import("core.stats.statistical_toys").chi2_sf
    n = len(series)
    mean = sum(series) / n
    c = [x - mean for x in series]
    denom = sum(x * x for x in c)
    lags = min(ACF_MAX_LAG, max(1, n // 4))
    acf = [sum(c[i] * c[i + k] for i in range(n - k)) / denom if denom > 0 else None for k in range(1, lags + 1)]
    q = n * (n + 2) * sum(r * r / (n - k) for k, r in enumerate(acf, start=1) if r is not None)
    return {"statistic": "standardized one-step innovations after the diffuse start", "n": n, "acf": acf,
            "ljung_box_q": q, "lags": lags, "p_value": chi2_sf(q, lags)}


# --------------------------------------------------------------------------------------------- simulation
def simulate(model: Model, hp: dict, t, h, rng, delta=None):
    """One series from the model at hp: the state path (diffuse start at delta, default 0) plus N(0, h_i + w)."""
    m = model.m
    x = [0.0] * m
    for j, val in enumerate(delta or []):
        x[j] = val
    if model.cycle:
        x[m - 1] = rng.gauss(0.0, math.sqrt(hp[f"{model.cycle}_variance"]))
    w = hp.get("irregular_variance", 0.0)
    out = []
    for i in range(len(t)):
        if i > 0:
            tm, qm = model.transition(hp, t[i] - t[i - 1])
            x = _matvec(tm, x)
            x = [x[k] + e for k, e in enumerate(_mvn(qm, rng))]
        out.append(sum(model.z[k] * x[k] for k in range(m)) + rng.gauss(0.0, math.sqrt(h[i] + w)))
    return out


def _mvn(cov, rng):
    """A draw of N(0, cov) for a small positive semi-definite cov (Cholesky with zero pivots skipped)."""
    m = len(cov)
    low = [[0.0] * m for _ in range(m)]
    for i in range(m):
        for j in range(i + 1):
            s = cov[i][j] - sum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                low[i][j] = math.sqrt(s) if s > 0 else 0.0
            else:
                low[i][j] = s / low[j][j] if low[j][j] > 0 else 0.0
    u = [rng.gauss(0.0, 1.0) for _ in range(m)]
    return [sum(low[i][k] * u[k] for k in range(i + 1)) for i in range(m)]


# --------------------------------------------------------------------------------------------- fit
def _scale(y, h) -> float:
    """A variance scale for starts and coordinates: half the mean squared first difference, floored."""
    if len(y) < 2:
        return 1.0
    md = sum((y[i + 1] - y[i]) ** 2 for i in range(len(y) - 1)) / (len(y) - 1) / 2.0
    return max(md, 1e-6 * sum(h) / len(h), 1e-300)


def _lag1(y) -> float:
    """Lag-1 autocorrelation of the mean-subtracted series (the phi estimate of periodicity_scan.py's _null)."""
    mean = sum(y) / len(y)
    r = [v - mean for v in y]
    den = sum(v * v for v in r)
    phi = sum(r[i] * r[i + 1] for i in range(len(r) - 1)) / den if den > 0 else 0.0
    return min(max(phi, -0.9), 0.9)


FIRST_STARTS = (math.log(1e-3), math.log(0.1), 0.0)   # variance starts (log, in units of the data scale)
RESTART_STARTS = (math.log(1e-5), math.log(1e-4), math.log(1e-2), math.log(10.0))


def fit(model: Model, t, y, h, zero=(), fixed_extra=None) -> dict:
    """ML hyperparameters. zero: free variances held at 0 (H0 of test). Every subset of the remaining free variances
    at 0 is a candidate (exact boundary values); the others are fitted by fit_diagnostics.newton_fit in log (variances),
    atanh (phi) and log (tau) coordinates from the starts FIRST_STARTS (one near the bound, 1e-3 of the scale). The
    lowest NLL among converged candidates is taken (a zero-variance candidate within ZERO_TIE wins a tie); a candidate
    with variances at 0 must pass fit_diagnostics.boundary_minimum in scaled natural coordinates. When it does not (a
    descent direction into the interior: an interior minimum the starts missed), every candidate is refitted from
    RESTART_STARTS as well, and the choice and the boundary check are repeated once (DOM-3 step-8 review: a series
    with a local minimum at q = 0.06 and the global one at q = 7e-4 failed with two starts)."""
    fd = _import("core.stats.fit_diagnostics")
    scale = _scale(y, h)
    base = dict(model.fixed)
    base.update(fixed_extra or {})
    for name in zero:
        base[name] = 0.0
    free = [nm for nm in model.free if nm not in zero]
    var_free = [nm for nm in free if nm.endswith("_variance")]
    dyn_free = [nm for nm in free if not nm.endswith("_variance")]
    phi0 = _lag1(y)
    dt_mean = (t[-1] - t[0]) / max(1, len(t) - 1)
    dyn_start = {"ar1_phi": phi0, "ou_tau": -dt_mean / math.log(phi0) if phi0 > 0.05 else 3.0 * dt_mean}
    log = fd.FitLog()
    best: dict = {}   # mask -> best candidate of that zero set

    def run_candidates(starts) -> None:
        for mask in range(1 << len(var_free)):
            zs = [var_free[k] for k in range(len(var_free)) if mask >> k & 1]
            rest_v = [nm for nm in var_free if nm not in zs]
            cyc_zero = model.cycle is not None and (f"{model.cycle}_variance" in zs or
                                                    base.get(f"{model.cycle}_variance") == 0.0)
            rest_d = [nm for nm in dyn_free if not cyc_zero]   # dynamics of a zero-variance component: not identified
            hp0 = dict(base)
            for nm in zs:
                hp0[nm] = 0.0
            for nm in dyn_free:
                hp0.setdefault(nm, dyn_start[nm])
            names = rest_v + rest_d

            def to_hp(u, names=names, hp0=hp0):
                hp = dict(hp0)
                for nm, val in zip(names, u):
                    if nm.endswith("_variance"):
                        hp[nm] = scale * math.exp(min(val, 700.0))
                    elif nm == "ar1_phi":
                        hp[nm] = math.tanh(val)
                    else:
                        hp[nm] = math.exp(min(val, 700.0))
                return hp

            def f(u, to_hp=to_hp):
                hp = to_hp(u)
                if "ar1_phi" in hp and not -1.0 < hp["ar1_phi"] < 1.0:
                    return math.inf
                if hp.get("ou_tau", 1.0) <= 0:
                    return math.inf
                kf = kalman(model, hp, t, y, h)
                return kf["nll"] if kf is not None else math.inf

            if not names:
                if mask not in best:
                    val = f([])
                    if math.isfinite(val):
                        best[mask] = {"hp": to_hp([]), "nll": val, "zeros": zs, "ok": True, "fit": None}
                continue
            for start_v in starts:
                u0 = [start_v] * len(rest_v) + [math.atanh(hp0[nm]) if nm == "ar1_phi" else math.log(hp0[nm])
                                                 for nm in rest_d]
                r = log.record(fd.newton_fit(f, u0))
                if not r.ok:
                    continue
                hp = to_hp(r.x)
                if any(hp[nm] < TINY_REL * scale for nm in rest_v):
                    continue   # drifted onto the bound: the zero-variance candidate covers it
                if mask not in best or r.fval < best[mask]["nll"]:
                    best[mask] = {"hp": hp, "nll": r.fval, "zeros": zs, "ok": True, "fit": r.as_dict()}

    def choose():
        cands = list(best.values())
        low = min(c["nll"] for c in cands)
        tied = [c for c in cands if c["nll"] <= low + ZERO_TIE]
        return max(tied, key=lambda c: (len(c["zeros"]), -c["nll"]))

    run_candidates(FIRST_STARTS)
    if not best:
        return {"ok": False, "reasons": ["no-candidate-converged"], "log": log, "scale": scale}
    chosen = choose()
    boundary = _boundary_check(model, t, y, h, chosen, free, scale, fd) if chosen["zeros"] else None
    restarted = False
    if boundary is not None and not boundary["ok"]:
        restarted = True
        run_candidates(RESTART_STARTS)
        chosen = choose()
        boundary = _boundary_check(model, t, y, h, chosen, free, scale, fd) if chosen["zeros"] else None
    out = {"ok": True, "hp": chosen["hp"], "nll": chosen["nll"], "zeros": chosen["zeros"], "log": log,
           "scale": scale, "candidates": len(best), "fit": chosen["fit"], "boundary": boundary,
           "restarted": restarted}
    if boundary is not None:
        if not boundary["ok"]:
            out["ok"] = False
            out["reasons"] = ["boundary_not_a_minimum"]
        else:
            log.boundary_minimum(boundary["regime"])
    return out


def _boundary_check(model, t, y, h, chosen, free, scale, fd) -> dict:
    """fit_diagnostics.boundary_minimum at the chosen candidate: variances in units of the scale (natural, >= 0),
    dynamics in their unconstrained coordinates; the dynamics of a zero-variance component are left out."""
    hp_c = chosen["hp"]
    cyc_zero = model.cycle is not None and hp_c.get(f"{model.cycle}_variance") == 0.0
    names = [nm for nm in free if nm.endswith("_variance") or not cyc_zero]

    def to_hp(x):
        hp = dict(hp_c)
        for nm, val in zip(names, x):
            if nm.endswith("_variance"):
                if val < 0:
                    return None
                hp[nm] = val * scale
            elif nm == "ar1_phi":
                hp[nm] = math.tanh(val)
            else:
                hp[nm] = math.exp(val)
        return hp

    def f(x):
        hp = to_hp(x)
        if hp is None:
            return math.inf
        kf = kalman(model, hp, t, y, h)
        return kf["nll"] if kf is not None else math.inf

    x = []
    for nm in names:
        if nm.endswith("_variance"):
            x.append(hp_c[nm] / scale)
        elif nm == "ar1_phi":
            x.append(math.atanh(hp_c[nm]))
        else:
            x.append(math.log(hp_c[nm]))
    idx = [k for k, nm in enumerate(names) if nm in chosen["zeros"]]
    others = [k for k in range(len(names)) if k not in idx]
    res = fd.boundary_minimum(f, x, idx if len(idx) > 1 else idx[0], [0.0] * len(idx) if len(idx) > 1 else 0.0,
                              free=others)
    d = res.as_dict()
    d["parameters"] = [names[k] for k in idx]
    return d


# --------------------------------------------------------------------------------------------- input
def _vector(v, n, what, positive=False):
    if not isinstance(v, list) or (n is not None and len(v) != n) or not v:
        raise StateSpaceError(f"{what} must be a list" + (f" of {n} numbers" if n else " of numbers"))
    out = []
    for x in v:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise StateSpaceError(f"{what} must hold finite numbers")
        if positive and not x > 0:
            raise StateSpaceError(f"{what} must be > 0")
        out.append(float(x))
    return out


def read_input(path: Path) -> dict:
    try:
        cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise StateSpaceError(f"input file not found: {path}") from None
    except (OSError, ValueError) as exc:
        raise StateSpaceError(f"cannot read the input JSON: {exc}") from None
    if not isinstance(cfg, dict):
        raise StateSpaceError("the input must be a JSON object")
    unknown = set(cfg) - INPUT_KEYS
    if unknown:
        raise StateSpaceError(f"unknown input keys {sorted(unknown)}")
    if "values" not in cfg or "model" not in cfg:
        raise StateSpaceError("the input needs values and model")
    y = _vector(cfg["values"], None, "values")
    n = len(y)
    _caps = _import("core.stats._caps")
    if n > MAX_POINTS:
        _caps.exceed("state_space.py points", n, MAX_POINTS, StateSpaceError, f"at most {MAX_POINTS} points")
    cov = None
    if "covariance" in cfg:
        cov = cfg["covariance"]
        if not isinstance(cov, list) or len(cov) != n:
            raise StateSpaceError("covariance must be an n x n list of lists")
        cov = [_vector(r, n, "covariance rows") for r in cov]
        if any(abs(cov[i][j] - cov[j][i]) > 1e-12 * max(abs(cov[i][j]), math.sqrt(abs(cov[i][i] * cov[j][j])))
               for i in range(n) for j in range(i)):
            raise StateSpaceError("covariance must be symmetric")
    if "errors" in cfg:
        e = _vector(cfg["errors"], n, "errors", positive=True)
        if cov is not None and any(abs(cov[i][i] - e[i] ** 2) > 1e-9 * e[i] ** 2 for i in range(n)):
            raise StateSpaceError("errors and the covariance diagonal differ")
    elif cov is not None:
        if any(not cov[i][i] > 0 for i in range(n)):
            raise StateSpaceError("the covariance diagonal must be > 0")
        e = [math.sqrt(cov[i][i]) for i in range(n)]
    else:
        raise StateSpaceError("give errors (or a covariance)")
    t = _vector(cfg["times"], n, "times") if "times" in cfg else [float(i) for i in range(n)]
    counts = _vector(cfg["counts"], n, "counts") if "counts" in cfg else None
    if counts is not None and any(c < 0 for c in counts):
        raise StateSpaceError("counts must be >= 0")
    model = Model(cfg["model"], cfg.get("initial", "diffuse"))
    if n < max(5, model.d + 3):
        raise StateSpaceError(f"at least {max(5, model.d + 3)} points are needed for this model")
    return {"t": t, "y": y, "e": e, "h": [x * x for x in e], "cov": cov, "counts": counts, "model": model}


def _max_offdiag_correlation(cov) -> float:
    n = len(cov)
    return max((abs(cov[i][j]) / math.sqrt(cov[i][i] * cov[j][j]) for i in range(n) for j in range(i)), default=0.0)


def _common_checks(ctx, p) -> None:
    t = p["t"]
    ordered = all(t[i + 1] > t[i] for i in range(len(t) - 1))
    ctx.check("times-ordered", ordered, message="times must be strictly increasing (sort the series; merge "
                                                "duplicate times)")
    rho = _max_offdiag_correlation(p["cov"]) if p["cov"] is not None else None
    ctx.check("measurement-errors-independent", rho, evidence={"max_abs_correlation": rho},
              message=f"the measurement errors are correlated (largest |rho| = {rho}): the Kalman filter assumes "
                      "independent errors; put a common systematic into the model (or fit with the full covariance, "
                      "build_covariance.py and covariance_fit.py)" if rho is not None else None)
    nmin = min(p["counts"]) if p["counts"] is not None else None
    ctx.check("gaussian-measurement-errors", nmin, evidence={"min_count": nmin},
              message=f"a point has {nmin} counts: low Poisson counts need a non-Gaussian state-space method (a "
                      "Poisson observation density with a simulation or Laplace filter), which this plugin does not "
                      "ship; the linear-Gaussian Kalman filter is not applied" if nmin is not None else None)


def _context(operation: str, options: dict):
    ap = _import("core.stats.applicability")
    return ap.Context(ap.load(ENTRY, operation), options, error=StateSpaceError)


def _hyper_out(model: Model, hp: dict, zeros) -> dict:
    """Estimates; phi or tau of a stationary component whose variance is 0 is not identified (Davies): reported as
    null with identified false instead of its start value (unless it was fixed by the input)."""
    out = {}
    for nm, kind, comp in model.hyper:
        unidentified = (kind == "dynamics" and nm in model.free and hp.get(f"{comp}_variance") == 0.0)
        out[nm] = {"estimate": None if unidentified else hp.get(nm, 0.0), "fixed": nm not in model.free,
                   "at_bound": nm in zeros}
        if kind == "dynamics":
            out[nm]["identified"] = not unidentified
    return out


def _fit_section(ctx, model, fr) -> None:
    if fr.get("boundary") is not None:
        ctx.check("boundary-minimum", fr["boundary"]["ok"], evidence=fr["boundary"])
    ctx.check("fit-converged", fr["ok"], evidence=None if fr["ok"] else {"reasons": fr.get("reasons")})


def _whiteness(ctx, innov) -> dict | None:
    if len(innov) < 3:
        return None
    lb = ljung_box(innov)
    ev = {"p_value": lb["p_value"], "ljung_box_q": lb["ljung_box_q"], "lags": lb["lags"]}
    ctx.check("residual-whiteness", lb["p_value"], evidence=ev,
              message=f"the standardized innovations are not white (Ljung-Box p = {lb['p_value']:.3g}): the model "
                      "misses structure (a component, a change point, a time-correlated error); a level-alpha test "
                      "also fails a fraction alpha of correct models")
    ctx.check("residual-whiteness-strict", lb["p_value"], evidence=ev,
              message=f"the Ljung-Box p = {lb['p_value']:.3g} is below the strict threshold declared in advance")
    return lb


def _intervals(mean, sd, cls) -> dict:
    out = {}
    for cl in cls:
        z = NormalDist().inv_cdf(0.5 + cl / 2.0)
        out[f"{cl:.6g}"] = {"lower": [m - z * s for m, s in zip(mean, sd)],
                            "upper": [m + z * s for m, s in zip(mean, sd)]}
    return out


# --------------------------------------------------------------------------------------------- operations
def run_smooth(a, options: dict) -> dict:
    p = read_input(Path(a.input))
    cls = list(dict.fromkeys(a.cl))
    for cl in cls:
        if not 0.0 < cl < 1.0:
            raise StateSpaceError(f"--cl must lie in (0, 1), got {cl}")
    ctx = _context("smooth", options)
    _common_checks(ctx, p)
    model, t, y, h = p["model"], p["t"], p["y"], p["h"]
    out: dict = {"label": LABEL, "operation": "smooth", "status_label": a.status,
                 "model": {"components": model.components(), "states": model.states, "initial": model.initial,
                           "n": len(y), "d": model.d, "free": list(model.free)},
                 "method": "linear Gaussian state-space model: augmented Kalman filter (exact diffuse start), "
                           "Durbin-Koopman smoother, maximum-likelihood hyperparameters"}
    if ctx.status() == "refused":
        out["status"] = "refused"
        return ctx.finish(out)
    fr = fit(model, t, y, h)
    out["fit_diagnostics"] = fr["log"].summary()
    _fit_section(ctx, model, fr)
    if not fr["ok"]:
        out["status"] = "failed"
        return ctx.finish(out)
    hp = fr["hp"]
    out["hyperparameters"] = _hyper_out(model, hp, fr["zeros"])
    zero_states = [nm for nm in fr["zeros"] if nm != "irregular_variance"]
    if zero_states:
        ctx.check("variance-on-boundary", False, evidence={"at_zero": zero_states},
                  message=f"{zero_states} estimated at 0: the ML estimate of a state variance piles up at 0 with "
                          "probability well above 1/2 even when it is positive (random-walk components); the smoothed "
                          "intervals then omit that component's noise. Test it with the test operation (toys)")
    else:
        ctx.check("variance-on-boundary", True)
    ctx.check("hyperparameters-known", not model.free, evidence={"free": list(model.free)},
              message="the smoothed intervals are conditional on the ML hyperparameters (plug-in): their uncertainty "
                      "is not propagated, so the intervals can undercover on short series (DOM-3 study, local level, "
                      "T = 100, unit errors, q = 0.1 estimated: 0.927 at nominal 0.95, 0.657 at 0.683)")
    kf = kalman(model, hp, t, y, h, keep=True)
    out["nll"] = kf["nll"]
    out["loglik"] = -kf["nll"]
    out["initial_state"] = dict(zip(model.states, kf["delta"]))
    means, covs = smooth(model, kf)
    fm, fc = filtered(model, kf)
    sm, ft = {}, {}
    for k, name in enumerate(model.states):
        mu = [x[k] for x in means]
        sd = [math.sqrt(max(c[k][k], 0.0)) for c in covs]
        sm[name] = {"mean": mu, "sd": sd, "intervals": _intervals(mu, sd, cls)}
        ft[name] = {"mean": [x[k] if x is not None else None for x in fm],
                    "sd": [math.sqrt(max(c[k][k], 0.0)) if c is not None else None for c in fc]}
    z = model.z
    sig = [sum(z[k] * x[k] for k in range(model.m)) for x in means]
    sig_sd = [math.sqrt(max(sum(z[a] * z[b] * c[a][b] for a in range(model.m) for b in range(model.m)), 0.0))
              for c in covs]
    sm["signal"] = {"mean": sig, "sd": sig_sd, "intervals": _intervals(sig, sig_sd, cls)}
    out["smoothed"] = sm
    out["filtered"] = ft
    out["innovations"] = kf["innovations"]
    out["whiteness"] = _whiteness(ctx, kf["innovations"])
    if model.has_level:
        cp = _import("core.stats.change_point")
        ref = cp.weighted_fit(t, y, p["e"], "linear" if model.has_slope else "constant")
        out["zero_noise_reference"] = {"model": ref["model"], "params": ref["params"], "chi2": ref["chi2"],
                                       "ndf": ref["ndf"], "p_value": ref["p_value"],
                                       "note": "change_point.weighted_fit: the state-space model with every state "
                                               "and irregular variance 0"}
    out["times"] = t
    out["status"] = "ok"
    out.update(_import("core.stats._caps").report())
    return ctx.finish(out)


def lr_statistic(model: Model, t, y, h, component: str) -> dict:
    """Null fit (the component's variance at 0) and alternative fit; LR = 2 (NLL_0 - NLL_1), >= 0 by construction
    (the null optimum is a candidate of the alternative)."""
    name = f"{component}_variance"
    f0 = fit(model, t, y, h, zero=(name,))
    f1 = fit(model, t, y, h)
    if not (f0["ok"] and f1["ok"]):
        return {"ok": False, "f0": f0, "f1": f1}
    lr = 2.0 * (f0["nll"] - f1["nll"])
    if name in f1["zeros"]:
        lr = 0.0
    return {"ok": True, "lr": max(lr, 0.0), "f0": f0, "f1": f1, "at_zero": name in f1["zeros"]}


def run_test(a, options: dict) -> dict:
    p = read_input(Path(a.input))
    model, t, y, h = p["model"], p["t"], p["y"], p["h"]
    comp = a.component
    name = f"{comp}_variance"
    if name not in model.free:
        raise StateSpaceError(f"--component {comp}: its variance must be declared \"free\" in the model")
    if a.toys is not None:
        if a.toys < 1:
            raise StateSpaceError("--toys must be >= 1")
        if a.toys > MAX_TOYS:
            _import("core.stats._caps").refuse("state_space.py toys", a.toys, MAX_TOYS, StateSpaceError,
                                               f"at most {MAX_TOYS} toys", "partitioning")
        if a.seed is None:
            raise StateSpaceError("--toys needs --seed")
    ctx = _context("test", options)
    _common_checks(ctx, p)
    out: dict = {"label": LABEL, "operation": "test", "status_label": a.status, "component": comp,
                 "model": {"components": model.components(), "states": model.states, "initial": model.initial,
                           "n": len(y), "d": model.d, "free": list(model.free)},
                 "hypotheses": {"null": f"{name} = 0", "alternative": f"{name} > 0 (free)"},
                 "method": "likelihood ratio of the zero state-noise variance, null distribution from plug-in toys"}
    if ctx.status() == "refused":
        out["status"] = "refused"
        return ctx.finish(out)
    obs = lr_statistic(model, t, y, h, comp)
    fd = _import("core.stats.fit_diagnostics")
    log = fd.FitLog()
    for fr in (obs["f0"], obs["f1"]):
        log.fits["observed"] += fr["log"].fits["observed"]
        log.failed["observed"] += fr["log"].failed["observed"]
    out["fit_diagnostics"] = log.summary()
    for fr in (obs["f0"], obs["f1"]):
        if fr.get("boundary") is not None:
            ctx.check("boundary-minimum", fr["boundary"]["ok"], evidence=fr["boundary"])
    ctx.check("fit-converged", obs["ok"], evidence=None if obs["ok"] else
              {"null": obs["f0"].get("reasons"), "alternative": obs["f1"].get("reasons")})
    if not obs["ok"]:
        out["status"] = "failed"
        return ctx.finish(out)
    f0, f1 = obs["f0"], obs["f1"]
    out["statistic"] = obs["lr"]
    out["estimate_at_zero"] = obs["at_zero"]
    out["null_fit"] = {"nll": f0["nll"], "hyperparameters": _hyper_out(model, f0["hp"], f0["zeros"])}
    out["alternative_fit"] = {"nll": f1["nll"], "hyperparameters": _hyper_out(model, f1["hp"], f1["zeros"])}
    kf1 = kalman(model, f1["hp"], t, y, h)
    out["whiteness"] = _whiteness(ctx, kf1["innovations"])
    stationary = comp in ("ar1", "ou", "irregular")
    dyn = {"ar1": "ar1_phi", "ou": "ou_tau"}.get(comp)
    dyn_free = dyn is not None and dyn in model.free
    if stationary and not dyn_free:
        chi2_sf = _import("core.stats.statistical_toys").chi2_sf
        ref_p = 0.5 * chi2_sf(obs["lr"], 1) if obs["lr"] > 0 else 1.0
        out["chibar_reference"] = {"p_value": ref_p, "used": False,
                                   "note": "1/2 chi2_0 + 1/2 chi2_1 holds only asymptotically for a stationary "
                                           "component with fixed dynamics and converges slowly; it is not used: "
                                           "the toy p-value is the result"}
    else:
        out["chibar_reference"] = {"p_value": None, "used": False,
                                   "note": ("phi or tau of the tested component is free and not identified at zero "
                                            "variance (the Davies problem): no chi-bar-square reference applies")
                                   if dyn_free else ("a random-walk component: 1/2 chi2_0 + 1/2 chi2_1 does not hold "
                                                     "even asymptotically (the ML estimate piles up at 0 with "
                                                     "probability well above 1/2)")}
    if a.toys is None:
        ctx.check("boundary-null-calibrated", False, evidence={"statistic": obs["lr"]},
                  message="the zero variance is a boundary value with a non-standard null distribution: give --toys N "
                          "--seed S for the toy-calibrated p-value")
        out["p_value"] = None
        out["status"] = "ok"
        return ctx.finish(out)
    res = toy_pvalue(model, t, y, h, f0, comp, obs["lr"], a.toys, a.seed)
    out.update({k: res[k] for k in ("p_value", "toys", "failed_toys", "exceed", "pile_up_fraction", "toy_seed_base",
                                    "ensemble")})
    ctx.check("boundary-null-calibrated", False, evidence={"statistic": obs["lr"], "toys": a.toys},
              calibration={"method": "plug-in toys from the null fit", "n_toys": a.toys, "outcome": "fails",
                           "method_switched_to": "toy-calibrated p-value"})
    frac = res["failed_toys"] / a.toys
    ctx.check("toy-fits-converged", frac, evidence={"failed_toys": res["failed_toys"], "toys": a.toys},
              message=f"{res['failed_toys']} of {a.toys} toy fits failed (counted as exceeding the observed "
                      "statistic): above the declared share the toy p-value is not a result")
    if ctx.status() == "failed":   # a failed run carries no p-value; the computed value is kept, marked, for diagnosis
        out["p_value_not_a_result"] = out["p_value"]
        out["p_value"] = None
    ctx.ensemble("plug-in", generation=res["generation"], undecidable=None if a.toys >= 2 else
                 "fewer than two toys: the generation points cannot show the ensemble signature")
    out["status"] = "ok"
    out.update(_import("core.stats._caps").report())
    return ctx.finish(out)


def null_generator(model: Model, t, y, h, f0: dict):
    """The plug-in generator of the null fit as a model-spec/1 opaque model (model_spec.from_callable): toys at the
    H0 hyperparameters and the H0 estimate of the initial level and slope."""
    ms = _import("core.stats.model_spec")
    hp0 = dict(f0["hp"])
    delta0 = list(kalman(model, hp0, t, y, h)["delta"])
    names = [nm for nm, _k, _c in model.hyper]
    theta = [hp0.get(nm, 0.0) for nm in names]

    def gen(kind, theta_list, aux_obs):
        hp = dict(zip(names, theta_list))

        def generate(rng, index):
            y = simulate(model, hp, t, h, rng, delta=delta0)
            return ms.Toy(main=y, aux=(), theta_gen=tuple(theta_list))
        return generate

    params = [{"name": nm, "role": "fixed" if nm not in model.free else "nuisance", "init": v,
               "lower": 0.0 if nm.endswith("_variance") else None} for nm, v in zip(names, theta)]
    spec = ms.from_callable(lambda th: 0.0, params, generator=gen, kinds=("plug-in",))
    return spec, theta


def toy_pvalue(model: Model, t, y, h, f0: dict, comp: str, lr_obs: float, n_toys: int, seed: int) -> dict:
    te = _import("core.stats.toy_ensemble")
    spec, theta = null_generator(model, t, y, h, f0)
    generate = spec.toy_generator("plug-in", theta)
    exceed = failed = zeros = 0
    generation = []
    caps = _import("core.stats._caps")
    for i in caps.timed_range(n_toys, "state_space.py test toys"):
        rng = random.Random(te.toy_seed(seed, i))
        toy = generate(rng, i)
        generation.append(list(toy.theta_gen))
        r = lr_statistic(model, t, toy.main, h, comp)
        if not r["ok"]:
            failed += 1
            exceed += 1
            continue
        if r["lr"] == 0.0:
            zeros += 1
        if r["lr"] >= lr_obs:
            exceed += 1
    return {"p_value": (1 + exceed) / (1 + n_toys), "toys": n_toys, "failed_toys": failed, "exceed": exceed,
            "pile_up_fraction": zeros / n_toys, "toy_seed_base": seed, "ensemble": "plug-in",
            "generation": generation}


# --------------------------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True, parser_class=_Parser)
    s = sub.add_parser("smooth", help="ML hyperparameters, Kalman filter and smoother, residual whiteness")
    s.add_argument("--input", required=True)
    s.add_argument("--cl", type=float, action="append", default=None,
                   help=f"confidence level of the smoothed intervals (repeatable; default {DEFAULT_CL:.6g})")
    tst = sub.add_parser("test", help="toy-calibrated likelihood-ratio test of a zero state-noise variance")
    tst.add_argument("--input", required=True)
    tst.add_argument("--component", required=True, choices=COMPONENTS)
    tst.add_argument("--toys", type=int, default=None, help=f"plug-in toys under H0 (at most {MAX_TOYS})")
    tst.add_argument("--seed", type=int, default=None, help="seed of the toys (toy_ensemble.toy_seed streams)")
    for p in (s, tst):
        _import("core.stats.applicability").add_argument(p)
        _import("core.status").add_status_argument(p)
        _import("core.stats._caps").add_argument(p)
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    status = _import("core.status")
    ap = _import("core.stats.applicability")
    caps = _import("core.stats._caps")
    caps.allow_outside(a.allow_outside_validated_range)
    try:
        options = ap.read_options(a.applicability, StateSpaceError)
        if a.command == "smooth":
            a.cl = a.cl or [DEFAULT_CL]
            out = run_smooth(a, options)
        else:
            out = run_test(a, options)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete",
                          "incomplete_reasons": ["applicability-declaration-missing"], "error": str(exc)}))
        return 3
    except (StateSpaceError, ValueError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(out, indent=1, default=_jsonable))
    return status.exit_code(out["status"])


def _jsonable(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return str(x)


if __name__ == "__main__":
    sys.exit(main())
