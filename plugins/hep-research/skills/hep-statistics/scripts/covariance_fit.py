#!/usr/bin/env python3
"""Fits to correlated measurements with a stated covariance model (hep-statistics audit T18, T19). Needs NumPy, SciPy.

What it enforces:
- known linear constraints (for example a normalized spectrum, sum = 1) are declared, verified to be null directions
  of the covariance, and the fit is done in the complementary subspace: chi2 and its degrees of freedom are counted
  there (n - constraints - free parameters seen by the data). A covariance singular beyond the declared constraints is
  refused; nothing is regularized silently. A near-singular one (condition number above 1e10 in the subspace) is fitted
  and reported with its condition number;
- a covariance that depends on the parameters, C(theta), uses the Gaussian likelihood
  -2 ln L = r^T C^-1 r + ln det C; leaving out ln det C (logdet=False) is available only as a negative baseline;
- multiplicative uncertainties (a normalization known to a fraction) are declared as such. cov_mode "data" scales them
  with the measured values (D'Agostini's warning: biased low, Peelle's pertinent puzzle), "model" with the fitted
  prediction (C(theta), with ln det), "nuisance" fits the normalization as an explicit parameter with its Gaussian
  constraint. "data" is never chosen by default. Measured on the Peelle setup (two measurements, 15% and 10% errors,
  20% common normalization, 1000 toys; tests/skills/hep_statistics/test_covariance_fit.py): "data" is biased by
  -0.043 +- 0.007, "model" by -0.039 +- 0.007 (a common normalization is not an additive Gaussian error, so the
  Gaussian likelihood with C(theta) is misspecified), "nuisance" by -0.002 +- 0.007: use "nuisance" for a common
  normalization; "model" is the right likelihood only when the covariance truly is Gaussian with a theta dependence.
  "t0" (Ball et al., arXiv:0912.2276v2, Sec. 6; read 2026-10-23) scales the multiplicative part with a FIXED prior
  prediction t0 ("t0_prediction", one value per point), so the covariance does not move with the fit (unlike "model",
  which uses the fitted prediction and its ln det); "t0_iterations" k refits k times with t0 set to the previous fit's
  prediction (their Sec. 6.3). Ball et al. show that the nuisance ("penalty trick") form is unbiased for one experiment
  but biased when several experiments with different normalizations are combined, and that the iterated t0 form is
  unbiased in both cases (their Secs. 4 and 6). With one common normalization and a constant model the t0 central
  value does not depend on t0 (only its error does; their Eqs. 81-82); with separate normalizations it does and the
  iteration converges to a self-consistent t0 (tests/skills/hep_statistics/test_covariance_fit.py).

Units: rescaling y by a and C by a^2 leaves the parameters of a scale-covariant model (rescaled), chi2 and dof unchanged.

Input (fit): {"y": [...], "cov": [[...]] (additive part), "x": [...] (abscissa, for the models),
  "model": "constant" | "line" | "exponential-normalized" (p_i = exp(-b x_i) / sum_k exp(-b x_k), parameter b),
  "constraints": [[a_1, ..., a_n], ...] (optional rows: a . y = const), "start": [...],
  "multiplicative": {"relative_cov": [[...]], "mode": "data" | "model" | "nuisance" | "t0", "t0_prediction": [...]
  and "t0_iterations": k for t0} (optional)}

  "model_options": {"smoothness": s} for smoothly-broken-power-law, {"plugin": {"path", "function", "n_params"}} for
  plugin (a Python file defining function(theta, x) -> n predictions; it runs with your permissions, so only with
  --allow-plugin; a relative path is read from the input file's folder; an exception in it is "status": "failed",
  exit 1)}
Models with x > 0: broken-power-law (sharp) and smoothly-broken-power-law, theta = [ln A, gamma1, gamma2, ln x_b],
  ln F = ln A - gamma1 (u - h) - gamma2 h, u = ln(x / x_b), h = max(u, 0) or s ln((1 + e^(u/s)) / 2); give start.
Input (fit, joint datasets with optional scale nuisances; S4): {"model", "model_options", "start",
  "datasets": [{"name", "y", "cov", "x", "scale_nuisance": {"sigma", "kind": energy|rigidity|momentum|generic}}]}:
  one model fitted to all datasets (block-diagonal covariance); a dataset with scale_nuisance is predicted as
  Phi(x / (1 + s)) / (1 + s) with a fitted s constrained by N(0, sigma^2); output "scale_nuisances" [{dataset, kind,
  sigma, s, error, pull}]. A top-level scale_nuisance with y, cov, x is one dataset. Without a declaration nothing
  changes: the plain fit path is not used for these inputs and is unchanged.
  Binned plugin models and parameter control (same mode): a dataset may give "bins": [[low, high], ...] instead of x;
  the plugin then receives the (n, 2) edges and returns bin averages (a fit on bin integrals, never on a
  representative abscissa). Its scale_nuisance may add "shape": {"x": [...], "factor": [...]} (s(e) = s w(e), w linear
  in ln e between knots, constant outside; needs bins) and "center" (the constraint is N(center, sigma^2), e.g. a toy's
  auxiliary value); with bins the scale moves the edges: true edges e / (1 + s w(e)), prediction = average over the
  true bin x (t_high - t_low) / (high - low). Top level, over the parameter vector (model parameters, then the scale
  nuisances in dataset order): "fixed": [{"index", "value"}] (not fitted; a profile scan), "bounds": [[low, high] |
  null, ...] (null side = open; L-BFGS-B, then a BFGS polish with parameters at a bound held there, accepted only if
  the likelihood rises into the bound; output "at_bound"), "scales": [positive | null, ...] (the minimizer works in
  p / scale; EDM is invariant). Output adds "fixed", "at_bound" and "parameter_covariance" (null for fixed and
  at-bound parameters); theta_errors are null for them. dof = points - model parameters not fixed. In this mode each
  dataset's covariance is judged (singular, near-singular, condition number) on its correlation matrix, so a table
  whose values span many decades is not called singular for its units. Fit results (chi2, parameters, errors) are
  unchanged for inputs without the new keys; the reported condition number, near-singular flag and singular refusal
  of this mode are computed on the correlation matrix for every input.
  Multistart by default (FIX-MULTISTART): a nonlinear model (exponential-normalized, broken power laws, plugin) whose
  free parameters ALL have finite bounds is fitted from max(2d, 16) starts (d free parameters): the user start, then
  deterministic Halton points in the bounds box (core/stats/fit_diagnostics.py start_points, seed MULTISTART_SEED);
  the lowest converged minimum is reported, the user start's when it is within 0.005 in NLL of it. Output
  "multistart": {ran, n_starts, n_converged, seed, user_start_included, distinct_minima, flags, basins [{x,
  delta_chi2, starts}], user_start {converged, delta_chi2, reported}, failed_reasons}; minima tied within the
  tolerance add a warning, and so does a fit with p < 1e-3 after the starts (a missed basin or a wrong model).
  "multistart": false (input key) opts out. Otherwise (a bound open or missing, the plain form, or opted out) a
  nonlinear model is fitted from the user start only, with "multistart": {"ran": false, "reason": "open-bounds" |
  "opted-out"} and a "single start, ..." warning; in the plain form, which takes no bounds and is always one start,
  "multistart": false only makes the reason "opted-out". Linear models are unchanged.
Input (break-scan): {"y", "cov", "x", "smoothness": 0 (sharp), "break_range": [lo, hi], "grid_points": 40}: the profile
  chi2 over ln x_b, a toy-calibrated interval for the break (not Wilks: the break is not a regular parameter) and the
  toy-calibrated no-break test.

Input (fit, "model": "tabulated-grid"): a fit of parameters tabulated on a grid of predictions (for example propagation
  parameters D0 and L), multilinear interpolation between nodes, no extrapolation, no user code. Grid representation:
  ONE prediction artifact PER GRID NODE (contracts/schemas/ext_prediction.json admits this without a schema change:
  "representation": "grid", the node in "parameter_point", the observable's bins in "values"); a single artifact cannot
  carry the parameter axes, since its "values" are binned in the observable's variables only.
  {"model": "tabulated-grid",
   "measurement": "data.json" | {dataset-record},        data, bins and uncertainty components (paths: relative to the
   "predictions": ["node-1.json", ...] | [{...}, ...],    input file); every node of the full grid, once
   "grid": {"parameters": [{"name": "D0", "scale": "log"}, {"name": "L", "scale": "log"}]},   names: parameter_point
          keys; scale "log" interpolates and fits in ln p (p > 0), "linear" in p; >= 2 nodes per axis
   "gate_plan": {"transformations", "mappings", "measurement_conditions"} (optional; contracts/comparison/gate.py),
   "multiplicative": {"relative_cov": [[...]], "mode": "nuisance"} (optional: a common cross-section normalization of
          the prediction, rank one, fitted as a constrained nuisance as in "fit"; only "nuisance" for a grid),
   "model_set": {"alternative_key": "xs_set", "prescription": {"kind": "min-max", "owner": "hep-theory",
          "justification": "..."}} (optional: the parameter_point key that names a cross-section set; each set is a full
          grid, fitted separately; contracts/comparison/model_set.py model_set() and envelope() give the spread),
   "theory_spec": "spec.json" | {theory-spec} (optional; its degenerate_directions are compared with the fit; an
          object entry contributes its "combination", contracts 3.14.0),
   "combinations": ["D0/L"] (optional monomials of grid parameters to report, e.g. "D0/L", "D0*L^2"),
   "start": {"D0": 3.0, "L": 4.0} (optional, inside the grid),
   "degeneracy_scan": {"parameter": "L"} | {"direction": "fisher" | {"D0": 1, "L": 1}} | {"plane": ["D0", "L"]}, with
          optional "values", "points", "threshold" (default 1), "broken_by" (optional: profile-likelihood scans by
          degeneracy.py, which also does the Fisher screen; adds "degeneracies" (object form, evidence fisher-screen
          without valid_range, then profile-scan with valid_range) and "profile_scans" to each fit)}
  Every prediction is gated (contracts/comparison/gate.py check()) against the measurement first; one that is not
  comparable, or a fit without a measurement to gate against, is refused (exit 1). The grid parameters (and the
  alternative key) are what is fitted, so the gate is given them as measurement conditions equal to the node's own
  values; every other parameter_point key must be stated in gate_plan.measurement_conditions and match.
  Data covariance: assembled from the measurement's uncertainty components (uncorrelated: diagonal; fully-correlated:
  outer product; covariance: the matrix in covariance_ref, a JSON {"matrix"} or bare matrix, each file added once); with
  no components, the dataset's covariance ref (status "present"). A component with correlation "unknown" or an
  unreadable ref, or no covariance at all, is recorded under "missing" with status "incomplete" (exit 3): a diagonal
  matrix is never assumed.
  Degenerate directions (degeneracy.py, Fisher screen): eigen-decomposition of the Fisher matrix J^T C^-1 J in the fit
  coordinates (nuisance profiled), J by central differences; a direction is degenerate when its 1-sigma half-width
  exceeds half the grid chord along it or its eigenvalue is below 1e-10 of the largest. Each is reported with its eigenvector and the
  condition number and compared with the theory spec's degenerate_directions (a monomial such as "D0/L" predicts a flat
  direction along which it is constant); a mismatch is a warning. Parameters along a degenerate direction get no error;
  combinations orthogonal to it get one (pseudo-inverse over the constrained directions).
  Output: "fits" (one per cross-section set: parameters, chi2, dof, fisher, degenerate_directions, combinations),
  "cross_section_uncertainty" {"mode": "none" | "nuisance" | "model-set" | "nuisance+model-set"}, "envelope" (model
  set), "gate" (with "notes" when the gate has some: read them, for example on a correction that may be applied twice),
  "warnings", "carried_statuses".
  A best fit on the grid edge with chi2 still falling outward (more than 1e-3 per cell) is refused: the minimum is not
  inside the grid and nothing is extrapolated.

Input (fit --covariance-from-samples N, and fit-sellentin-heavens; UNC-1): the plain fit (y, cov or cov_samples, x,
  model, constraints, start, model_options; no multiplicative, datasets or grid) where the covariance was estimated
  from N replicas (simulations or a parametric bootstrap from the model) independent of y: "cov" is that sample
  covariance, or "cov_samples" holds the N x n replicas (the tool computes S; "cov_samples_mean" is the known mean with
  --sample-mean known). fit applies the Hartlap factor (N - p - 2) / (N - 1) ((N - p - 1) / N about a known mean) to
  chi2 and the parameter-error factor of --parameter-errors (exact linear-Gaussian, dodelson-schneider or percival,
  each stating which covariance it multiplies; an approximation outside its tolerance is replaced by the exact factor,
  with a warning). With few replicas per dimension (N / p) chi2 is routed to fit-sellentin-heavens,
  -2 ln L = (nu + 1) ln(1 + chi2 / nu), and the parameter errors stay the exact frequentist ones; where Hartlap is
  undefined (nu <= p + 1), and in fit-sellentin-heavens, theta_errors are the Bayesian curvature of the
  Sellentin-Heavens posterior (they undercover at small N / p) and "theta_errors_frequentist" the exact frequentist
  errors (null when nu - 1 <= p - n_theta). --shrinkage ledoit-wolf uses the Ledoit-Wolf estimate of cov_samples,
  uncorrected. Output adds "sample_covariance" (factors, what they multiply, the checks), "chi2_uncorrected",
  "theta_errors_uncorrected"; p_value is the Hotelling T^2 value. The data vector should be declared independent of
  the replicas (--applicability declarations: data-independent-of-samples; otherwise a warning); a y equal to a
  replica or to their mean is refused. For a bootstrap of the observed events, leave it undeclared: the corrections
  cover only the finite number of replicas, not the error of the bootstrap covariance itself (core/stats/sample_covariance.py has the formulas).

Usage: covariance_fit.py fit --input FILE [--allow-plugin] [--applicability FILE] [--covariance-from-samples N
         [--sample-mean estimated|known] [--parameter-errors exact|dodelson-schneider|percival] [--shrinkage ledoit-wolf]]
       covariance_fit.py fit-sellentin-heavens --input FILE --covariance-from-samples N [--sample-mean estimated|known]
         [--allow-plugin] [--applicability FILE]
       covariance_fit.py break-scan --input FILE [--toys 200 --seed 1 --cl 0.6827]
Exit codes: 0 fitted; 1 refused (covariance singular beyond the declared constraints, a declared constraint that is not a
null direction, no convergence (a grid fit whose optimizer stopped and whose restart neither succeeds nor passes the EDM
check: "status": "failed" with "reason"); for a grid: a prediction not gated, not comparable or refused by the gate, a minimum outside the grid);
2 bad input; 3 incomplete (a data covariance or uncertainty correlation is missing: "status": "incomplete" with
"missing"). Output JSON labelled [General method].
Applicability (hep-statistics R6b): fit checks the conditions declared in contracts/tool_contracts/covariance_fit.json
(through core/stats/applicability_table.json) and prints them as "assumption_ledger", on refusals too; --applicability
FILE gives overrides and declarations (skills/hep-statistics/references/applicability.md). With
--covariance-from-samples, fit and fit-sellentin-heavens also refuse (exit 1) too few replicas for an invertible
covariance (nu < p) and a y equal to a replica or their mean; they warn on an undeclared independence of y from the
replicas, non-Gaussian replicas and a model not linear in its parameters.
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
import itertools
import json
import math
import sys
from pathlib import Path

try:  # --help works without them; main() refuses to run without them (STH-T3.1)
    import numpy as np
    from scipy import optimize
except ImportError:  # pragma: no cover
    np = optimize = None  # type: ignore[assignment]

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.stats import broken_power_law as _bpl  # noqa: E402
from core.stats import applicability  # noqa: E402
from core.stats.fit_diagnostics import boundary_ledger_item  # noqa: E402  (R7b ledger item; standard library only)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import degeneracy as _deg  # noqa: E402  (same skill: Fisher screen and profile scans, cr-propagation A3)

LABEL = "[General method]"
COND_WARN = 1e10
NULL_TOL = 1e-9


class CovFitError(ValueError):
    """Refused input or a fit that cannot be done without an undeclared assumption. condition: the declared
    applicability condition (tool contract) the refusal is, if any; it becomes the ledger item (R6b)."""

    def __init__(self, message: str, condition: str | None = None):
        super().__init__(message)
        self.condition = condition


class CovFitInputError(CovFitError):
    """A malformed input (exit 2), as opposed to a refused fit (exit 1)."""


class CovFitPluginError(CovFitError):
    """The user's plugin model raised or misbehaved: status 'failed', exit 1 (F-09)."""


def subspace(cov: np.ndarray, constraints) -> tuple[np.ndarray, dict]:
    """Orthonormal basis Q of the complement of the declared constraint rows, after checking each row is a null direction
    of cov; returns Q and a record (rank, condition number in the subspace)."""
    n = cov.shape[0]
    scale = float(np.max(np.abs(cov))) or 1.0
    rows = np.atleast_2d(np.asarray(constraints, dtype=float)) if constraints else np.zeros((0, n))
    for k, a in enumerate(rows):
        resid = np.linalg.norm(cov @ a) / (np.linalg.norm(a) * scale)
        if resid > NULL_TOL:
            raise CovFitError(f"declared constraint {k} is not a null direction of the covariance (|C a| / (|a| max|C|) = {resid:.2e})")
    if rows.shape[0]:
        u, s, vt = np.linalg.svd(rows)
        q = vt[rows.shape[0]:].T
    else:
        q = np.eye(n)
    cr = q.T @ cov @ q
    ev = np.linalg.eigvalsh(0.5 * (cr + cr.T))
    if ev[0] <= 1e-14 * max(ev[-1], 1e-300):
        raise CovFitError(f"the covariance is singular beyond the {rows.shape[0]} declared constraint(s) (smallest/largest "
                          f"eigenvalue in the subspace {ev[0] / ev[-1]:.2e}); declare the constraint or fix the covariance; "
                          "it is not regularized", condition="covariance-nonsingular")
    cond = float(ev[-1] / ev[0])
    return q, {"n": n, "constraints": int(rows.shape[0]), "rank_in_subspace": int(q.shape[1]), "condition_number": cond,
               "near_singular": cond > COND_WARN}


def break_shape(u, smoothness=0.0):
    """h(u) of the broken power law, u = ln(x / x_b): max(u, 0) for a sharp break, s ln((1 + e^(u/s)) / 2) for a
    smooth one with smoothness s > 0 (which tends to the sharp form as s -> 0); core/stats/broken_power_law.py."""
    return _bpl.break_shape(np.asarray(u, dtype=float), smoothness)


def bpl_log(theta, x, smoothness=0.0):
    """ln F of the broken power law, theta = [ln A, gamma1, gamma2, ln x_b]:
    ln F = ln A - gamma1 (u - h(u)) - gamma2 h(u), u = ln(x / x_b) (STH-T3.13). F(x_b) = A for the sharp and the
    smooth form; the index is gamma1 below and gamma2 above the break. The plugin's one parametrization (STH Q8),
    shared with hep-measurement cr_spectrum_powerlaw_fit.py through core/stats/broken_power_law.py."""
    return _bpl.log_flux(np.asarray(x, dtype=float), theta[0], theta[1], theta[2], theta[3], smoothness)


_PLUGIN_USED: dict = {}     # (resolved path, function) of each plugin model used in this run (main() clears it):
# extension_components
_PLUGIN_RESOLVED: dict = {}  # absolute path as given -> resolved path, so the record needs no file-system call
_PLUGIN_MODULES: dict = {}  # plugin path (resolved, and absolute as given) -> loaded module, so a likelihood
# evaluation never re-imports it and never touches the file system


def _plugin(spec, allow=False, base_dir=None):
    """A user model: {"path": "model.py", "function": "predict", "n_params": k}; predict(theta, x) -> one value per row
    of x (x is the abscissae, or the (n, 2) bin edges of a dataset that gives "bins"). It runs user code, so only with
    allow (--allow-plugin); a relative path is resolved against base_dir (the input file's folder); the module is
    loaded once per path, through the extension registry's loader (core/provider/extensions.py, R8); its exceptions
    become CovFitPluginError (F-09). Returns (call, k) with call(theta, x)."""
    if not isinstance(spec, dict) or not all(k in spec for k in ("path", "function", "n_params")):
        raise CovFitInputError('a plugin model needs {"path", "function", "n_params"}')
    if not allow:
        raise CovFitError("a plugin model runs your Python file with your permissions; pass --allow-plugin "
                          "(allow_plugin=True) to run it")
    path = Path(spec["path"])
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    # an absolute path is looked up as given first, so a likelihood evaluation makes no file-system call: is_file
    # and resolve stat each component of the path, about 10 calls per evaluation and 25 000 per toy, which on a
    # shared file system with many jobs per node cost more kernel time than the fit (cr-flux-fits E1, Slurm 7916744)
    given = str(path) if path.is_absolute() else None
    mod = _PLUGIN_MODULES.get(given) if given else None
    key = _PLUGIN_RESOLVED.get(given) if given else None
    if mod is None:
        if not path.is_file():
            raise CovFitInputError(f"plugin file {path} not found")
        key = str(path.resolve())
        mod = _PLUGIN_MODULES.get(key)
    if mod is None:
        from core.provider.extensions import UserCodeError, exec_user_module  # the registry's loader (R8)
        try:
            mod = exec_user_module(path, "covariance_fit_plugin")  # no __pycache__ next to the plugin
        except UserCodeError as exc:  # any failure of user code is reported, never a traceback
            raise CovFitPluginError(f"the plugin {path} failed to load: {exc}") from exc
        _PLUGIN_MODULES[key] = mod
        _PLUGIN_RESOLVED[key] = key  # a later absolute path equal to the resolved one hits the cache with its key
    if key is None:  # a module cached under this absolute path without its resolved path: resolve once
        key = _PLUGIN_RESOLVED[given] = str(path.resolve())
    if given:
        _PLUGIN_MODULES[given] = mod
        _PLUGIN_RESOLVED[given] = key
    fn = getattr(mod, spec["function"], None)
    k = spec["n_params"]
    if not callable(fn) or not (isinstance(k, int) and not isinstance(k, bool) and k >= 1):
        raise CovFitInputError("the plugin function must exist and n_params must be a positive integer")
    _PLUGIN_USED.setdefault((key, str(spec["function"])), None)  # each (file, function) used, recorded at use

    def call(th, x):
        n = len(x)
        try:
            out = np.asarray(fn(np.asarray(th, dtype=float), x), dtype=float)
        except Exception as exc:  # noqa: BLE001
            raise CovFitPluginError(f"the plugin function {spec['function']} raised {type(exc).__name__}: {exc}") from exc
        if out.shape != (n,) or not np.all(np.isfinite(out)):
            raise CovFitError(f"the plugin returned {out.shape} or non-finite values; expected {n} finite values")
        return out
    return call, k


def model_fn(name, x, options=None, allow_plugin=False, base_dir=None):
    """Prediction function and parameter count. Models: constant, line, exponential-normalized, broken-power-law
    (sharp), smoothly-broken-power-law (options.smoothness), plugin (options.plugin, see _plugin). Only a plugin takes
    bin edges (x of shape (n, 2)); every other model takes one abscissa per point."""
    x = np.asarray(x, dtype=float)
    options = options or {}
    if name == "plugin":
        call, k = _plugin(options.get("plugin"), allow_plugin, base_dir)
        return (lambda th: call(th, x)), k
    if x.ndim != 1:
        raise CovFitInputError(f"model {name!r} takes one abscissa per point; bin edges are for a plugin model only")
    if name in ("broken-power-law", "smoothly-broken-power-law"):
        if np.any(x <= 0):
            raise CovFitInputError("a power law needs positive abscissae")
        sm = 0.0 if name == "broken-power-law" else options.get("smoothness")
        if name == "smoothly-broken-power-law" and not (isinstance(sm, (int, float)) and sm > 0):
            raise CovFitInputError("smoothly-broken-power-law needs model_options.smoothness > 0")
        return (lambda th: np.exp(bpl_log(th, x, float(sm)))), 4
    if name == "tabulated-grid":
        raise CovFitInputError("tabulated-grid takes predictions and a measurement, not y and cov: use grid_fit(doc) or "
                               "the fit command with the tabulated-grid input")
    if name == "constant":
        return (lambda th: np.full(len(x), th[0])), 1
    if name == "line":
        return (lambda th: th[0] + th[1] * x), 2
    if name == "exponential-normalized":
        def f(th):
            w = np.exp(-th[0] * (x - x[0]))
            return w / w.sum()
        return f, 1
    raise CovFitError(f"unknown model {name!r}")



def _conditional_error(fun, x, i, lo=None, hi=None, concave=False):
    """Error of coordinate i of -2 ln L = fun near x with the others held, within a factor 3: the distance over which the
    second difference is about 2, searched outwards from 1e-6 |x|; one-sided next to a bound. None when there is none
    (flat, concave or undefined). With concave=True the second difference counts by its size: the distance over which a
    function that curves downwards at x changes, not the distance to some valley far away."""
    def value(d):
        z = np.array(x, dtype=float)
        z[i] += d
        try:
            v = float(fun(z))
        except (np.linalg.LinAlgError, OverflowError, CovFitError):
            return math.inf
        return v if math.isfinite(v) else math.inf
    f0 = value(0.0)
    if not math.isfinite(f0):
        return None

    def second(s):
        up, down = hi is None or x[i] + s <= hi, lo is None or x[i] - s >= lo
        if up and down:
            v = value(s) + value(-s) - 2 * f0
        elif up and (hi is None or x[i] + 2 * s <= hi):
            v = value(2 * s) - 2 * value(s) + f0
        elif down and (lo is None or x[i] - 2 * s >= lo):
            v = value(-2 * s) - 2 * value(-s) + f0
        else:
            return math.inf      # wider than the box
        return v if math.isfinite(v) else math.inf
    least = max(0.2, 1e-10 * abs(f0))       # above the rounding of a start far from the minimum
    s = 1e-6 * (abs(float(x[i])) or (hi - lo if lo is not None and hi is not None else 1.0))
    inside, outside = 0.0, math.inf         # distances with a second difference below and above the range
    for _ in range(700):
        d = abs(second(s)) if concave else second(s)
        if least <= d <= 100 * least:
            return s
        if d < least:                      # rounding, a flat or a concave part: further out
            inside = s
            s = 10.0 * s if outside == math.inf else math.sqrt(s * outside)
        else:                               # too far, or undefined there
            outside = s
            s = 0.1 * s if inside == 0.0 else math.sqrt(s * inside)
        if s > 1e290 or inside and outside <= inside * (1 + 1e-9):
            return None
    return None


def _parameter_units(fun, x, bounds=None):
    """The size of every parameter at x: its error, else (none found: a box narrower than the error, a flat direction) the
    width of its box, else |x|, else 1. Steps, stop conditions and the distance that counts as "on the bound" are
    fractions of it: a parameter has no size of its own, whether it is 1e-8 or 1e8."""
    units = np.ones(len(x))
    for i in range(len(x)):
        lo, hi = (bounds[i] if bounds is not None and bounds[i] is not None else (None, None))
        e = _conditional_error(fun, x, i, lo, hi, concave=True)
        if e is None:
            e = hi - lo if lo is not None and hi is not None else abs(float(x[i])) or 1.0
        units[i] = e
    return units


def _hessian(fun, x, h):
    """Central finite-difference Hessian of a scalar function with the steps h (the BFGS inverse-Hessian estimate is not
    an error)."""
    x = np.asarray(x, dtype=float)
    k = len(x)
    out = np.zeros((k, k))
    for i in range(k):
        for j in range(i, k):
            def at(si, sj):
                z = x.copy()
                z[i] += si * h[i]
                z[j] += sj * h[j]
                return fun(z)
            v = (at(1, 1) - at(1, -1) - at(-1, 1) + at(-1, -1)) / (4 * h[i] * h[j])
            out[i, j] = out[j, i] = v
    return out


EDM_MAX = 2e-5  # in -2 ln L units: 1e-5 in NLL, as core/stats/fit_diagnostics.py


FLAT = 1e-6     # curvature along an axis of _verdict's second Hessian, about 2 where it is measured: below, flat


def _verdict(fun, x):
    """(Hessian, EDM, covariance) at x; refuses a non-positive-definite Hessian or EDM above EDM_MAX. Difference steps are
    fractions of the size of each parameter there (_parameter_units), and then of the errors along the axes of that first
    Hessian: with a strong correlation (a line far from the origin) the parameters one by one do not resolve them."""
    x = np.asarray(x, dtype=float)
    zero, one = np.zeros(len(x)), np.eye(len(x))
    axes = np.diag(_parameter_units(fun, x))
    first = _hessian(lambda u: fun(x + axes @ u), zero, np.full(len(x), 1e-2))
    hess = first
    for _ in range(4):           # until a step along each axis is a step in errors: the second time in all but extreme cases
        if np.all(np.isfinite(hess)):
            size, vectors = np.linalg.eigh(hess)
            axes = axes @ vectors / np.sqrt(np.maximum(size, 1e-9 * max(float(size[-1]), 1e-300)) / 2.0)

        def along(u, axes=axes):
            return fun(x + axes @ u)
        # extrapolated to step 0 from two steps: a normalization times a flux is not parabolic over 0.03 errors
        hess = (4.0 * _hessian(along, zero, np.full(len(x), 1.5e-2)) - _hessian(along, zero, np.full(len(x), 3e-2))) / 3.0
        if not (np.all(np.isfinite(hess)) and float(np.linalg.eigvalsh(hess)[0]) > FLAT):
            raise CovFitError("the Hessian at the fitted point is not positive definite (a flat or unconstrained direction)",
                              condition="fit-converged")
        size = np.linalg.eigvalsh(hess) / 2.0
        if 0.25 < size[0] and size[-1] < 4.0:
            break
    else:
        raise CovFitError("the errors cannot be resolved in double precision: the data are too precise for parameters with "
                          "such a correlation; write the model in other parameters (a line in x - mean(x))",
                          condition="fit-converged")
    g = np.array([(along(e) - along(-e)) / 6e-2 for e in 3e-2 * one])
    edm = 0.5 * float(g @ np.linalg.solve(hess, g))
    if not edm <= EDM_MAX:
        raise CovFitError(f"the fit did not converge (EDM {edm:.2e} > {EDM_MAX:g})", condition="fit-converged")
    back = np.linalg.inv(axes)
    return back.T @ hess @ back, edm, 2.0 * axes @ np.linalg.inv(hess) @ axes.T


def _bfgs(fun, x0):
    """BFGS from x0 in the size of the parameters there (_parameter_units), and again from its end in theirs."""
    x = np.asarray(x0, dtype=float)
    for _ in range(2):
        units, start = _parameter_units(fun, x), x
        res = optimize.minimize(lambda u: fun(start + units * u), np.zeros(len(x)), method="BFGS", jac="3-point",
                                options={"gtol": 1e-8})
        x = start + units * res.x
    return x


def _minimum(fun, x0):
    """BFGS from x0, then _verdict: (x, minimum, Hessian, EDM, covariance)."""
    x = _bfgs(fun, x0)
    hess, edm, cov = _verdict(fun, x)
    return x, float(fun(x)), hess, edm, cov


RANK_STEP = 1e-3   # difference step of _parameters_seen, in conditional errors
RANK_TOL = 1e-9    # smallest singular value that counts, for a Jacobian whose columns are about one


def _parameters_seen(pred, theta, cov, curvature, errors=None) -> int:
    """How many combinations of the parameters the prediction depends on, for the number of degrees of freedom: the rank
    of its Jacobian per error of the data (cov) and per conditional error of each parameter, sqrt(2 / curvature) with the
    diagonal of the Hessian of -2 ln L. Step, matrix and threshold have no unit, so the count is the same for a mass in
    GeV and in eV; the threshold is not below the rounding of the difference quotient. errors: the covariance of the
    parameters, whose axes are taken instead (the columns of a line far from the origin are parallel to 1e-7)."""
    low = np.linalg.cholesky(cov)
    steps = np.diag(np.sqrt(2.0 / np.asarray(curvature, dtype=float)))
    if errors is not None:
        size = np.sqrt(np.diag(errors))
        value, vectors = np.linalg.eigh(errors / size[:, None] / size)
        steps = (size[:, None] * vectors * np.sqrt(np.maximum(value, 0.0))).T
    jac = np.array([np.linalg.solve(low, pred(theta + e) - pred(theta - e)) for e in RANK_STEP * steps]).T / (2 * RANK_STEP)
    rounding = 10 * np.finfo(float).eps * float(np.abs(np.linalg.solve(low, pred(theta))).max()) / RANK_STEP
    return int(np.linalg.matrix_rank(jac, tol=max(RANK_TOL, rounding)))


def _cov_at(cov_add, rel, mode, y, pred, f_scale=None, t0=None):
    if rel is None:
        return cov_add
    base = y if mode == "data" else (t0 if mode == "t0" else pred)
    return cov_add + rel * np.outer(base, base)


def _relative_cov(relative_cov, n):
    """STH-T3.6: n x n, finite, symmetric and positive semidefinite on its correlation scale (the validate_covariance.py
    rule); a 1 x 1 matrix is never broadcast to every pair of points."""
    rel = np.asarray(relative_cov, dtype=float)
    if rel.shape != (n, n) or not np.all(np.isfinite(rel)):
        raise CovFitInputError(f"multiplicative.relative_cov must be a finite {n} x {n} matrix, got shape {list(rel.shape)}")
    if not np.allclose(rel, rel.T, rtol=1e-10, atol=1e-15 * max(float(np.max(np.abs(rel))), 1e-300)):
        raise CovFitInputError("multiplicative.relative_cov must be symmetric")
    d = np.sqrt(np.clip(np.diag(rel), 0.0, None))
    if np.any(np.diag(rel) < 0):
        raise CovFitInputError("multiplicative.relative_cov has a negative variance")
    nz = d > 0
    if nz.any():
        corr = rel[np.ix_(nz, nz)] / np.outer(d[nz], d[nz])
        if np.linalg.eigvalsh(corr)[0] < -1e-8 * max(1.0, float(np.linalg.eigvalsh(corr)[-1])):
            raise CovFitInputError("multiplicative.relative_cov is not positive semidefinite")
    return rel


def _rank_one(rel):
    """The relative shift per unit of a common normalization nuisance: rel must be rank one."""
    ev, evec = np.linalg.eigh(rel)
    if ev[-1] <= 0 or np.sum(ev > 1e-12 * ev[-1]) != 1:
        raise CovFitError("nuisance mode needs a rank-one relative covariance (one common normalization)")
    return evec[:, -1] * math.sqrt(ev[-1])


NONLINEAR_MODELS = ("exponential-normalized", "broken-power-law", "smoothly-broken-power-law", "plugin")
POOR_FIT_P = 1e-3   # [Proposal] p-value below which a single-start nonlinear fit is warned as possibly trapped (R7b)


def _single_start_warning(model, p_value):
    """A warning for a nonlinear model fitted from one start whose fit is very poor (p < POOR_FIT_P): the minimizer
    may have stopped in a local minimum (hep-statistics R7b, escape E3, option b); None otherwise. It cannot tell a
    trapped fit from a model that does not describe the data, and a local minimum with an acceptable p is not
    detected."""
    if model in NONLINEAR_MODELS and p_value is not None and p_value < POOR_FIT_P:
        return (f"the {model} model was fitted from one start and fits poorly (p = {p_value:.3g} < {POOR_FIT_P}): the "
                "minimizer may have stopped in a local minimum; refit from other starts before reading theta, or the "
                "model does not describe the data")
    return None


# Multistart by default (hep-statistics FIX-MULTISTART, R7b escape E3b, user decision 2026-12-10, option (a)): a
# nonlinear model whose free parameters all have finite bounds is fitted from n_starts(d) = max(2d, 16) starts, the
# user start first and then fit_diagnostics.start_points(box, n - 1, MULTISTART_SEED) (Halton points with a fixed
# Cranley-Patterson shift: deterministic); the lowest converged minimum is reported (fit_diagnostics.multistart groups
# the endpoints into basins). The user start's minimum is kept when it is within MULTISTART_TIE (NLL) of the lowest,
# so a fit that was already at the global minimum keeps its numbers. "multistart": false in the input opts out.
MULTISTART_SEED = 20261210


def _single_start_note(model, reason):
    """The warning for a nonlinear model fitted from one start without multistart (FIX-MULTISTART): reason is
    "open-bounds" (not every free parameter has finite bounds, or the input form takes no bounds) or "opted-out"
    ("multistart": false). A local minimum whose fit is still acceptable is then not detected. None for a linear
    model (one minimum)."""
    if model not in NONLINEAR_MODELS:
        return None
    if reason == "opted-out":
        return (f"single start, multistart off: the {model} model is nonlinear and was fitted from the user start "
                "only (\"multistart\": false); a lower minimum elsewhere is not detected while the fit is acceptable")
    return (f"single start, open bounds: the {model} model is nonlinear and was fitted from the user start only, "
            "because not every free parameter has finite bounds; a lower minimum elsewhere is not detected "
            "while the fit is acceptable. Give finite \"bounds\" [low, high] for every free parameter (fit, datasets "
            "form) to fit from max(2d, 16) starts")


def _multistart_flag(doc) -> bool:
    """The "multistart" key of a fit input: true (default) or false; anything else is bad input."""
    v = doc.get("multistart", True)
    if not isinstance(v, bool):
        raise CovFitInputError(f"multistart must be true or false, got {v!r}")
    return v


def fit(y, cov, model="constant", x=None, constraints=None, start=None, multiplicative=None, logdet=True,
        model_options=None, allow_plugin=False, base_dir=None, multistart=True) -> dict:
    """The plain fit: one start always (it takes no bounds). multistart=False ("multistart": false in the input) only
    changes the recorded reason and warning to opted-out (FIX-MULTISTART review r1 N5)."""
    y = np.asarray(y, dtype=float)
    cov = np.asarray(cov, dtype=float)
    n = len(y)
    if cov.shape != (n, n) or not np.allclose(cov, cov.T, rtol=1e-12, atol=0):
        raise CovFitError("cov must be a symmetric n x n matrix")
    x = np.arange(n, dtype=float) if x is None else np.asarray(x, dtype=float)
    f, npar = model_fn(model, x, model_options, allow_plugin, base_dir)
    rel, mode = None, None
    if multiplicative:
        rel = _relative_cov(multiplicative["relative_cov"], n)
        mode = multiplicative.get("mode")
        if mode not in ("data", "model", "nuisance", "t0"):
            raise CovFitError("multiplicative.mode must be data, model, nuisance or t0 (no default)")
        if mode == "t0" and any(k.startswith("_") for k in multiplicative) and not getattr(fit, "_inner", False):
            raise CovFitError("multiplicative keys starting with '_' are internal")
        if mode == "t0" and not getattr(fit, "_inner", False):
            t0 = multiplicative.get("t0_prediction")
            iters = multiplicative.get("t0_iterations")
            if t0 is None or iters is None:
                raise CovFitError("t0 mode needs t0_prediction (a fixed prior prediction per point) and t0_iterations")
            t0 = np.asarray(t0, dtype=float)
            if t0.shape != (n,) or not np.all(np.isfinite(t0)) or isinstance(iters, bool) or not isinstance(iters, int) \
                    or iters < 0:
                raise CovFitError("t0_prediction must hold n finite values and t0_iterations an integer >= 0")
            sub = dict(multiplicative, t0_iterations=0)
            res = None
            fit._inner = True
            try:
                for _ in range(iters + 1):
                    res = fit(y, cov, model, x, constraints, start, dict(sub, t0_prediction=t0.tolist()), logdet,
                              model_options, allow_plugin, base_dir, multistart)
                    t0 = np.asarray(model_fn(model, x, model_options, allow_plugin, base_dir)[0](np.asarray(res["theta"])))
            finally:
                fit._inner = False
            res["t0_iterations"] = iters
            return res
    t0v = np.asarray(multiplicative["t0_prediction"], dtype=float) if mode == "t0" else None
    q, info = subspace(cov if rel is None or mode == "nuisance" else cov + rel * np.outer(y if t0v is None else t0v,
                                                                                         y if t0v is None else t0v),
                       constraints)
    if start is None and model in ("broken-power-law", "smoothly-broken-power-law"):
        raise CovFitInputError("a broken power law needs start [ln A, gamma1, gamma2, ln x_b] (or use break-scan)")
    th0 = np.asarray(start if start is not None else ([float(np.mean(y))] + [0.0] * (npar - 1)), dtype=float)

    if mode == "nuisance":
        # one multiplicative factor f per independent component of rel (here: rel must be rank one, a common scale)
        u = _rank_one(rel)                         # relative shift per unit of the nuisance

        def m2ll(p):
            th, z = p[:npar], p[npar]
            pred = f(th) * (1.0 + z * u)
            r = q.T @ (y - pred)
            cr = q.T @ cov @ q
            return float(r @ np.linalg.solve(cr, r)) + z * z
        p, chi2, hess, edm, cov_p = _minimum(m2ll, np.append(th0, 0.0))
        theta, cov_theta = p[:npar], cov_p[:npar, :npar]
        extra = {"normalization_nuisance": float(p[npar])}
        dof = info["rank_in_subspace"] - npar
    else:
        def m2ll(th):
            pred = f(th)
            c = _cov_at(cov, rel, mode, y, pred, t0=t0v)
            r = q.T @ (y - pred)
            cr = q.T @ c @ q
            val = float(r @ np.linalg.solve(cr, r))
            if logdet and rel is not None and mode == "model":
                val += float(np.linalg.slogdet(cr)[1])
            return val
        theta, _, hess, edm, cov_theta = _minimum(m2ll, th0)
        pred = f(theta)
        c = _cov_at(cov, rel, mode, y, pred, t0=t0v)
        r = q.T @ (y - pred)
        cr = q.T @ c @ q
        chi2 = float(r @ np.linalg.solve(cr, r))
        extra = {}
        dof = info["rank_in_subspace"] - _parameters_seen(lambda th: q.T @ f(th), theta, cr, np.diag(hess), cov_theta)
    extra["edm"] = edm
    from scipy.stats import chi2 as chi2_dist
    pv = float(chi2_dist.sf(chi2, dof)) if dof > 0 else None
    if model in NONLINEAR_MODELS:   # the plain fit takes no bounds: one start (FIX-MULTISTART)
        why = "open-bounds" if multistart else "opted-out"
        extra["warnings"] = [w for w in (_single_start_warning(model, pv), _single_start_note(model, why)) if w]
        extra["multistart"] = {"ran": False, "n_starts": 1, "reason": why}
    return {"label": LABEL, "model": model, "theta": theta.tolist(), "theta_errors": np.sqrt(np.diag(cov_theta)).tolist(),
            "chi2": chi2, "dof": int(dof), "p_value": pv,
            "covariance": info, "multiplicative_mode": mode, "logdet": bool(logdet and mode == "model"), **extra,
            "note": ("chi2 and dof are counted in the subspace orthogonal to the declared constraints; a near-singular "
                     "covariance is fitted as given and flagged, never regularized; with multiplicative uncertainties the "
                     "'data' mode is biased (Peelle's pertinent puzzle) and is reported, not recommended")}


# ------------------------------------------------------------------------------------- per-dataset scale nuisance (S4)
SCALE_KINDS = ("energy", "rigidity", "momentum", "generic")


def _scale_decl(d, name):
    sn = d.get("scale_nuisance")
    if sn is None:
        return None
    if not isinstance(sn, dict) or not {"sigma", "kind"} <= set(sn) or set(sn) - {"sigma", "kind", "shape", "center"}:
        raise CovFitInputError(f"dataset {name!r}: scale_nuisance must be {{sigma, kind}} with optional shape and center")
    sig, kind = sn["sigma"], sn["kind"]
    if isinstance(sig, bool) or not isinstance(sig, (int, float)) or not math.isfinite(sig) or sig <= 0:
        raise CovFitInputError(f"dataset {name!r}: scale_nuisance.sigma must be a finite number > 0")
    if kind not in SCALE_KINDS:
        raise CovFitInputError(f"dataset {name!r}: scale_nuisance.kind must be one of {list(SCALE_KINDS)}")
    center = sn.get("center", 0.0)
    if isinstance(center, bool) or not isinstance(center, (int, float)) or not math.isfinite(center):
        raise CovFitInputError(f"dataset {name!r}: scale_nuisance.center must be a finite number")
    shape = sn.get("shape")
    if shape is not None:
        ok = isinstance(shape, dict) and set(shape) == {"x", "factor"} and isinstance(shape["x"], list) \
            and isinstance(shape["factor"], list) and len(shape["x"]) == len(shape["factor"]) >= 1
        if ok:
            try:
                sx = np.asarray(shape["x"], dtype=float)
                sf = np.asarray(shape["factor"], dtype=float)
            except (TypeError, ValueError):
                ok = False
            else:
                ok = bool(np.all(np.isfinite(sx)) and np.all(sx > 0) and np.all(np.diff(sx) > 0)
                          and np.all(np.isfinite(sf)) and np.all(sf > 0))
        if not ok:
            raise CovFitInputError(f"dataset {name!r}: scale_nuisance.shape must be {{x, factor}}: equal-length lists, "
                                   "x positive and increasing, factor positive")
        if d.get("bins") is None:
            raise CovFitInputError(f"dataset {name!r}: scale_nuisance.shape needs the dataset's bins (an energy-"
                                   "dependent scale moves each bin edge by its own amount)")
        shape = {"x": sx, "factor": sf}
    return {"sigma": float(sig), "kind": kind, "center": float(center), "shape": shape}


def _shape_factor(shape, e):
    """w(e) of an energy-dependent scale: linear in ln e between the knots, constant beyond the end knots."""
    if shape is None:
        return np.ones_like(e)
    return np.interp(np.log(e), np.log(shape["x"]), shape["factor"])


def _bins(d, name, n):
    b = d.get("bins")
    if b is None:
        return None
    try:
        b = np.asarray(b, dtype=float)
    except (TypeError, ValueError):
        raise CovFitInputError(f"dataset {name!r}: bins must be [[low, high], ...]") from None
    if b.shape != (n, 2) or not np.all(np.isfinite(b)) or np.any(b[:, 1] <= b[:, 0]) or np.any(b <= 0):
        raise CovFitInputError(f"dataset {name!r}: bins must be {n} pairs [low, high] with 0 < low < high")
    return b


def _param_list(doc, key, ntot, npar, check):
    """A per-parameter list (model parameters first, then the scale nuisances in dataset order) of length npar or
    ntot; missing trailing entries are None."""
    v = doc.get(key)
    if v is None:
        return [None] * ntot
    if not isinstance(v, list) or len(v) not in (npar, ntot):
        raise CovFitInputError(f"{key} must be a list with one entry per model parameter ({npar}) or per parameter "
                               f"including the scale nuisances ({ntot})")
    out = list(v) + [None] * (ntot - len(v))
    for i, e in enumerate(out):
        if e is not None and not check(e):
            raise CovFitInputError(f"{key}[{i}] is not valid: {e!r}")
    return out


def _num(x):
    return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x)


def fit_datasets(doc: dict, allow_plugin=False, base_dir=None) -> dict:
    """Joint fit of one model to several datasets (block-diagonal covariance); a dataset may declare
    scale_nuisance {sigma, kind}: its prediction is Phi(x / (1 + s)) / (1 + s) with s a fitted nuisance constrained by
    N(0, sigma^2), for an abscissa (energy, rigidity, momentum) known to a relative scale. A top-level scale_nuisance
    with y, cov, x is a single dataset.

    Options of this mode (E1, cr-flux-fits): a dataset may give "bins" [[low, high], ...] instead of x, for a plugin
    model that returns bin averages (the plugin receives the (n, 2) edges); its scale nuisance then moves the bin edges
    (true edges e / (1 + s w(e)), the measured bin keeps its width, so the prediction is the model's average over the
    true bin times (t_high - t_low) / (high - low)); "shape" {x, factor} gives w(e), linear in ln e between knots,
    and "center" the Gaussian constraint's centre (a toy's auxiliary measurement). Top-level "fixed"
    [{"index", "value"}], "bounds" [[low, high] | null, ...] and "scales" [positive | null, ...] act on the
    parameter vector (model parameters, then the scale nuisances in dataset order): fixed parameters are not fitted,
    bounds use L-BFGS-B and then a BFGS polish with the parameters at a bound held there (Karush-Kuhn-Tucker check:
    the likelihood must rise into the bound), and the minimizer works in p / scale."""
    if doc.get("multiplicative") or doc.get("constraints"):
        raise CovFitInputError("the datasets mode takes no multiplicative or constraints (fit each dataset alone)")
    if "datasets" in doc:
        sets = doc["datasets"]
        if not isinstance(sets, list) or not sets:
            raise CovFitInputError("datasets must be a non-empty list of {name, y, cov, x}")
    else:
        sets = [{"name": "dataset", "y": doc["y"], "cov": doc["cov"], "x": doc.get("x"), "bins": doc.get("bins"),
                 "scale_nuisance": doc.get("scale_nuisance")}]
    model, opts = doc.get("model", "constant"), doc.get("model_options")
    data, names = [], []
    for i, d in enumerate(sets):
        if not isinstance(d, dict):
            raise CovFitInputError("every dataset must be an object with y, cov and x")
        name = str(d.get("name", f"dataset-{i}"))
        if name in names:
            raise CovFitInputError(f"duplicate dataset name {name!r}")
        names.append(name)
        y = np.asarray(d["y"], dtype=float)
        cov = np.asarray(d["cov"], dtype=float)
        n = len(y)
        if cov.shape != (n, n) or not np.allclose(cov, cov.T, rtol=1e-12, atol=0) or not np.all(np.isfinite(cov)):
            raise CovFitInputError(f"dataset {name!r}: cov must be a symmetric {n} x {n} matrix")
        bins = _bins(d, name, n)
        if bins is not None:
            if d.get("x") is not None:
                raise CovFitInputError(f"dataset {name!r}: give x or bins, not both")
            if model != "plugin":
                raise CovFitInputError(f"dataset {name!r}: bins need a plugin model that returns bin averages")
            x = bins
        else:
            x = np.arange(n, dtype=float) if d.get("x") is None else np.asarray(d["x"], dtype=float)
            if x.shape != (n,):
                raise CovFitInputError(f"dataset {name!r}: x must have {n} entries")
        dg = np.diag(cov)
        if np.any(dg <= 0):
            raise CovFitError(f"dataset {name!r}: the covariance has a non-positive variance")
        # judged on the correlation matrix: a table whose values span many decades (a falling flux) has variances
        # spanning many more, so an absolute eigenvalue ratio would call a well-conditioned covariance singular
        q, info = subspace(cov / np.sqrt(np.outer(dg, dg)), None)
        info["judged_on"] = "correlation matrix (scale-free)"
        f, npar = model_fn(model, x, opts, allow_plugin, base_dir)
        data.append({"name": name, "y": y, "cov": cov, "x": x, "binned": bins is not None, "f": f,
                     "scale": _scale_decl(d, name), "info": info})
    nuis = [k for k, d in enumerate(data) if d["scale"]]
    ntot = npar + len(nuis)
    start = doc.get("start")
    if start is None and model in ("broken-power-law", "smoothly-broken-power-law"):
        raise CovFitInputError("a broken power law needs start [ln A, gamma1, gamma2, ln x_b] (or use break-scan)")
    y_all = np.concatenate([d["y"] for d in data])
    th0 = np.asarray(start if start is not None else ([float(np.mean(y_all))] + [0.0] * (npar - 1)), dtype=float)
    if th0.shape != (npar,):
        raise CovFitInputError(f"start must hold the {npar} model parameters")
    p0 = np.append(th0, [data[k]["scale"]["center"] for k in nuis])

    fixed = {}
    for e in doc.get("fixed") or []:
        if not isinstance(e, dict) or set(e) != {"index", "value"} or isinstance(e["index"], bool) \
                or not isinstance(e["index"], int) or not 0 <= e["index"] < ntot or not _num(e["value"]):
            raise CovFitInputError(f"fixed entries are {{index (0..{ntot - 1}), value}}: {e!r}")
        fixed[e["index"]] = float(e["value"])
    bounds = _param_list(doc, "bounds", ntot, npar, lambda b: isinstance(b, list) and len(b) == 2 and all(
        v is None or _num(v) for v in b) and (b[0] is None or b[1] is None or b[0] < b[1]))
    scales = _param_list(doc, "scales", ntot, npar, lambda v: _num(v) and v > 0)
    for i, v in fixed.items():
        p0[i] = v
        b = bounds[i]
        if b is not None and ((b[0] is not None and v < b[0]) or (b[1] is not None and v > b[1])):
            raise CovFitInputError(f"fixed parameter {i} = {v} lies outside its bounds {b}")
    for i, b in enumerate(bounds):
        if b is not None and i not in fixed:
            lo, hi = (-np.inf if b[0] is None else b[0]), (np.inf if b[1] is None else b[1])
            if not lo <= p0[i] <= hi:
                raise CovFitInputError(f"the start of parameter {i} ({p0[i]}) lies outside its bounds {b}")
    sc = np.array([1.0 if v is None else float(v) for v in scales])
    free = [i for i in range(ntot) if i not in fixed]
    if not free:
        raise CovFitInputError("every parameter is fixed; nothing to fit")

    def pred(d, th, s):
        if s == 0.0:
            return d["f"](th)
        if d["binned"]:
            e = d["x"]
            den = 1.0 + s * _shape_factor(d["scale"]["shape"], e)
            if np.any(den <= 0):
                return None
            t = e / den
            if np.any(t[:, 1] <= t[:, 0]):
                return None
            f_s, _ = model_fn(model, t, opts, allow_plugin, base_dir)
            return f_s(th) * (t[:, 1] - t[:, 0]) / (e[:, 1] - e[:, 0])
        f_s, _ = model_fn(model, d["x"] / (1.0 + s), opts, allow_plugin, base_dir)
        return f_s(th) / (1.0 + s)

    def parts(p):
        th, svals = p[:npar], dict(zip(nuis, p[npar:]))
        out = []
        for k, d in enumerate(data):
            s = float(svals.get(k, 0.0))
            if s <= -1.0:
                return None
            mu = pred(d, th, s)
            if mu is None:
                return None
            r = d["y"] - mu
            out.append(float(r @ np.linalg.solve(d["cov"], r)))
        pen = sum(((float(svals[k]) - data[k]["scale"]["center"]) / data[k]["scale"]["sigma"]) ** 2 for k in nuis)
        return out, pen

    def m2ll(p):
        v = parts(p)
        return float("inf") if v is None else sum(v[0]) + v[1]

    def full(v, idx, base):
        p = base.copy()
        p[idx] = v
        return p

    def minimize_bfgs(idx, base):
        return full(_bfgs(lambda v: m2ll(full(v, idx, base)), base[idx]), idx, base)

    def sizes_at(p):
        """The size of every parameter at p; a declared scale is kept."""
        return np.where([v is None for v in scales], _parameter_units(m2ll, p, bounds), sc)

    plain = not fixed and all(b is None for b in bounds) and np.all(sc == 1.0)   # the form of the input and output
    at_bound: list[int] = []
    boundary_regime = None   # regime of a valid boundary minimum (R7b: the boundary-minimum ledger item)
    idx = np.array(free)
    bounded = [i for i in free if bounds[i] is not None]
    use_ms = _multistart_flag(doc)
    full_box = all(bounds[i] is not None and bounds[i][0] is not None and bounds[i][1] is not None for i in free)
    ms_record = None          # the "multistart" output block of a nonlinear model (FIX-MULTISTART)

    def solve_bounded(p_init):
        """L-BFGS-B from p_init, then the active-set BFGS polish with the first- and second-order KKT checks;
        returns (p, at_bound, boundary regime or None); raises CovFitError when they fail."""
        regime = None
        box = np.array([(-np.inf, np.inf) if bounds[i] is None else (-np.inf if bounds[i][0] is None else bounds[i][0],
                                                                     np.inf if bounds[i][1] is None else bounds[i][1])
                        for i in free]).T
        p = p_init
        for _ in range(2):      # from the start in the sizes of the parameters there, and again from the end in theirs
            sc, start = sizes_at(p), p

            def inside(u, sc=sc, start=start):   # u counts from the start, in sizes; never outside by a rounding
                return full(np.clip(start[idx] + np.asarray(u) * sc[idx], *box), idx, start)
            lb = [(None if a == -np.inf else a, None if b == np.inf else b) for a, b in ((box - start[idx]) / sc[idx]).T]
            res = optimize.minimize(lambda u: m2ll(inside(u)), np.zeros(len(free)), method="L-BFGS-B",
                                    bounds=lb, options={"ftol": 1e-15, "gtol": 1e-10, "maxiter": 20000})
            p = inside(res.x)
        sc = sizes_at(p)

        def outside_of(i, v):
            lo, hi = bounds[i]
            return (lo is not None and v < lo) or (hi is not None and v > hi)

        def side(i, v):  # the bound of parameter i that v is at or beyond (None: inside)
            lo, hi = bounds[i]
            tol = 1e-6 * sc[i]  # within a millionth of the parameter's scale: on the bound
            if lo is not None and v <= lo + tol:
                return lo
            if hi is not None and v >= hi - tol:
                return hi
            return None
        active: dict = {}
        released: set = set()
        for _ in range(6):
            for i in bounded:  # pin a parameter on (or beyond) a bound to it exactly, unless released inside
                b = side(i, p[i])
                if b is not None and (i not in released or outside_of(i, p[i])):
                    active[i] = b
                    p[i] = b
            inner = np.array([i for i in free if i not in active], dtype=int)
            if inner.size:
                p = minimize_bfgs(inner, p)
            outside = [i for i in inner if bounds[i] is not None and outside_of(i, p[i])]
            kkt = []
            for i, b in active.items():  # the likelihood must rise into the bound
                z = p.copy()
                z[i] += 1e-5 * sc[i] * (1.0 if b == bounds[i][0] else -1.0)
                if m2ll(z) < m2ll(p) - 1e-9:
                    kkt.append(i)
            if not outside and not kkt:
                break
            for i in kkt:  # the minimum lies inside: release it (polished freely in the next pass)
                del active[i]
                released.add(i)
                p[i] += 1e-3 * sc[i] * (1.0 if side(i, p[i]) == bounds[i][0] else -1.0)
        else:
            raise CovFitError("the active set of the bounds did not settle (Karush-Kuhn-Tucker check failed)",
                              condition="fit-converged")
        # second-order conditions at the active bounds (hep-statistics R7a, core/stats/fit_diagnostics.py
        # boundary_minimum, in distances from p per scale and NLL = chi2 / 2), all bounds jointly: the
        # parameters off their bounds are judged by _verdict below (free_verified); weakly active bounds
        # (derivative within the EDM tolerance of zero) need the Hessian over them and the free parameters
        # positive on every feasible direction (one bound at a time is not enough)
        from core.stats.fit_diagnostics import boundary_minimum
        if active:
            inner_set = [i for i in free if i not in active]
            on = sorted(active)
            bset = on + inner_set

            def nll_u(u, bset=bset):
                z = p.copy()
                z[bset] = p[bset] + np.asarray(u) * sc[bset]
                return 0.5 * m2ll(z)
            bm = boundary_minimum(nll_u, [0.0] * len(bset), list(range(len(on))), [0.0] * len(on), free=list(range(len(on), len(bset))),
                                  upper=[active[i] != bounds[i][0] for i in on], scale=[1.0] * len(on),
                                  free_verified=True)
            if not bm.ok:
                names = ", ".join(f"{i} at {active[i]:g}" for i in on)
                raise CovFitError(f"parameters on their bounds ({names}) are not a valid boundary minimum "
                                  f"({', '.join(bm.reasons)}; second-order Karush-Kuhn-Tucker conditions)",
                                  condition="fit-converged")
            regime = bm.regime
        return p, sorted(active), regime

    def verdict_at(p, at_b):
        """_verdict on the parameters off their bounds: (covariance, edm, judged); covariance None if none."""
        judged = np.array([i for i in free if i not in at_b], dtype=int)
        if not judged.size:
            return None, 0.0, judged
        _, edm, cov = _verdict(lambda v: m2ll(full(v, judged, p)), p[judged])
        return cov, edm, judged

    if bounded and full_box and use_ms and model in NONLINEAR_MODELS:
        p, at_bound, boundary_regime, ms_record = _multistart_bounded(
            solve_bounded, verdict_at, m2ll, p0, free, [tuple(bounds[i]) for i in free])
    elif bounded:
        p, at_bound, boundary_regime = solve_bounded(p0)
    else:
        p = minimize_bfgs(idx, p0)
    if model in NONLINEAR_MODELS and ms_record is None:
        ms_record = {"ran": False, "n_starts": 1, "reason": "opted-out" if not use_ms else "open-bounds"}
    cov_judged, edm, judged = verdict_at(p, at_bound)
    cov_full = np.full((ntot, ntot), np.nan)
    if judged.size:
        cov_full[np.ix_(judged, judged)] = cov_judged
    err = np.sqrt(np.diag(cov_full))
    chi2_sets, pen = parts(p)
    chi2 = float(sum(chi2_sets) + pen)
    dof = int(len(y_all) - sum(1 for i in range(npar) if i not in fixed))
    from scipy.stats import chi2 as chi2_dist

    def num(v):
        return None if not math.isfinite(v) else float(v)
    scale_out = [{"dataset": data[k]["name"], "kind": data[k]["scale"]["kind"], "sigma": data[k]["scale"]["sigma"],
                  "s": float(p[npar + j]), "error": num(err[npar + j]),
                  "pull": float((p[npar + j] - data[k]["scale"]["center"]) / data[k]["scale"]["sigma"]),
                  **({"center": data[k]["scale"]["center"]} if data[k]["scale"]["center"] else {}),
                  **({"shape": {"x": data[k]["scale"]["shape"]["x"].tolist(),
                                "factor": data[k]["scale"]["shape"]["factor"].tolist()}}
                     if data[k]["scale"]["shape"] is not None else {})} for j, k in enumerate(nuis)]
    out = {"label": LABEL, "model": model, "mode": "datasets", "theta": p[:npar].tolist(),
           "theta_errors": [num(v) for v in err[:npar]] if not plain else err[:npar].tolist(), "chi2": chi2,
           "dof": dof, "p_value": float(chi2_dist.sf(chi2, dof)) if dof > 0 else None, "edm": edm,
           "datasets": [{"name": d["name"], "n": len(d["y"]), "chi2": c, "covariance": d["info"],
                         **({"bins": True} if d["binned"] else {})} for d, c in zip(data, chi2_sets)],
           "scale_nuisances": scale_out, "constraint_chi2": float(pen),
           "note": ("Phi_obs(x) = Phi_model(x / (1 + s)) / (1 + s) for a dataset that declares scale_nuisance, with a "
                    "Gaussian constraint (s / sigma)^2 counted in chi2; dof = total points - model parameters (each "
                    "constrained nuisance adds one parameter and one constraint)")}
    if not plain:
        out.update({"fixed": [{"index": i, "value": v} for i, v in sorted(fixed.items())], "at_bound": at_bound,
                    "parameter_covariance": [[num(v) for v in row] for row in cov_full],
                    "dof_note": "dof counts the model parameters that are not fixed; one at a bound still counts"})
        if boundary_regime is not None:   # a valid boundary minimum (first- and second-order KKT; R7b)
            out["boundary_minimum"] = {"regime": boundary_regime, "parameters": list(at_bound)}
    if ms_record is not None:   # nonlinear models only (FIX-MULTISTART); linear models keep their output
        out["multistart"] = ms_record
        if ms_record["ran"]:   # review r1 N1: a very poor fit after the starts is still warned (section 7.4)
            warns = [w for w in (_MULTISTART_TIE_WARNING.format(model=model) if "tie" in ms_record["flags"] else None,
                                 _multistart_poor_fit_warning(model, out["p_value"], ms_record["n_starts"])) if w]
        else:
            warns = [w for w in (_single_start_warning(model, out["p_value"]),
                                 _single_start_note(model, ms_record["reason"])) if w]
        if warns:
            out["warnings"] = warns
    return out


def _multistart_poor_fit_warning(model, p_value, n_starts):
    """After a multistart, a fit with p < POOR_FIT_P is still warned (FIX-MULTISTART review r1 N1): the starts may
    have missed a narrow basin, or the model does not describe the data. None otherwise."""
    if model in NONLINEAR_MODELS and p_value is not None and p_value < POOR_FIT_P:
        return (f"the {model} model fits poorly after {n_starts} starts (p = {p_value:.3g} < {POOR_FIT_P}): the starts "
                "may have missed the basin of the global minimum (a narrow basin or one outside the bounds), or the "
                "model does not describe the data")
    return None


_MULTISTART_TIE_WARNING = ("multistart found separate minima of the {model} model within the tie tolerance of the "
                           "lowest (multistart.flags \"tie\"): the reported theta is one of them (the lexicographically "
                           "first, or the user start's); the data do not single out one minimum")


def _multistart_bounded(solve, verdict_at, m2ll, p0, free, box):
    """Multistart of a bounded datasets fit (FIX-MULTISTART): solve(p_init) -> (p, at_bound, regime) is the bounded
    single-start fit, verdict_at(p, at_bound) its convergence verdict (both raise CovFitError on failure). The user
    start p0 first, then fit_diagnostics.start_points(box, n - 1, MULTISTART_SEED) with n = n_starts(d) over the free
    parameters; the endpoints are grouped into basins by fit_diagnostics.multistart (NLL = chi2 / 2). Reports the
    lowest converged minimum, or the user start's when it lies within MULTISTART_TIE of it. With no converged start the
    user start's error is raised (the single-start behaviour). Returns (p, at_bound, regime, record)."""
    from core.stats import fit_diagnostics as fd
    free = list(free)
    d = len(free)
    n = fd.n_starts(d)
    starts = [[float(p0[i]) for i in free]] + fd.start_points(box, n - 1, MULTISTART_SEED)
    solved: list = []          # per start: (p, at_bound, regime) or None
    errors: list = []

    def at(z):
        q = np.array(p0, dtype=float)
        q[free] = z
        return q

    def nll(z):   # NLL = chi2 / 2; a point where the model fails (plugin error, non-finite) counts as infinite
        try:
            v = m2ll(at(np.asarray(z, dtype=float)))
        except CovFitInputError:
            raise
        except CovFitError:
            return float("inf")
        return 0.5 * v if math.isfinite(v) else float("inf")

    def one(_f, s):
        try:
            p, at_b, regime = solve(at(np.asarray(s, dtype=float)))
            verdict_at(p, at_b)
        except CovFitInputError:
            raise
        except CovFitError as exc:
            solved.append(None)
            errors.append(exc)
            results.append(fd.FitResult(list(s), float("inf"), "failed", [exc.condition or type(exc).__name__]))
            return results[-1]
        solved.append((p, at_b, regime))
        errors.append(None)
        results.append(fd.FitResult([float(p[i]) for i in free], nll([p[i] for i in free]), "converged"))
        return results[-1]

    results: list = []
    ms = fd.multistart(nll, starts, fit=one)
    if not ms.n_converged:
        raise errors[0]
    k_best = next(k for k, r in enumerate(results) if r is ms.best)
    user = solved[0]
    user_nll = nll([user[0][i] for i in free]) if user is not None else None
    low = ms.basins[0]["fval"]   # the true lowest minimum (ms.best may be a tied basin up to MULTISTART_TIE above)
    keep_user = user is not None and user_nll <= low + fd.MULTISTART_TIE
    p, at_b, regime = user if keep_user else solved[k_best]
    rec = {"ran": True, "n_starts": ms.n_starts, "n_converged": ms.n_converged, "seed": MULTISTART_SEED,
           "design": "user start, then fit_diagnostics.start_points (Halton, Cranley-Patterson shift) in the bounds "
                     "box of the free parameters",
           "user_start_included": True, "distinct_minima": len(ms.basins), "flags": list(ms.flags),
           "basins": [{"x": list(b["x"]), "delta_chi2": 2.0 * b["delta_nll"], "starts": b["starts"]}
                      for b in ms.basins],
           "user_start": {"converged": user is not None,
                          "delta_chi2": None if user is None else max(0.0, 2.0 * (user_nll - low)),
                          "reported": bool(keep_user)},
           "failed_reasons": dict(ms.failed_reasons)}
    return p, at_b, regime, rec


# ------------------------------------------------------------------------------------- break position (STH-T3.13)
def _profile_bpl(Y, W, x, grid, smoothness, iters=30):
    """For every row of Y [T, n] and every ln x_b in grid: chi2 minimized over (ln A, gamma1, gamma2) by Gauss-Newton
    (ln F is linear in them at fixed x_b). Returns chi2 [T, G] and the fitted parameters [T, G, 3]."""
    Y = np.atleast_2d(Y)
    T, n = Y.shape
    lx = np.log(x)
    chi2 = np.full((T, len(grid)), np.inf)
    pars = np.zeros((T, len(grid), 3))
    w_diag = np.clip(np.diag(W), 1e-300, None)
    for g, lxb in enumerate(grid):
        u = lx - lxb
        h = break_shape(u, smoothness)
        B = np.stack([np.ones(n), -(u - h), -h], axis=1)              # [n, 3]
        ly = np.log(np.clip(Y, 1e-300, None))
        # start: weighted linear least squares in log space (weights y^2 / var)
        wl = (Y ** 2) * w_diag
        A = np.einsum("tn,ni,nj->tij", wl, B, B) + 1e-12 * np.eye(3)
        p = np.linalg.solve(A, np.einsum("tn,ni,tn->ti", wl, B, ly)[..., None])[..., 0]
        for _ in range(iters):
            F = np.exp(p @ B.T)                                       # [T, n]
            J = F[:, :, None] * B[None]                               # [T, n, 3]
            r = Y - F
            JW = np.einsum("tni,nm->tim", J, W)
            H = np.einsum("tim,tmj->tij", JW, J) + 1e-12 * np.eye(3)
            step = np.linalg.solve(H, np.einsum("tim,tm->ti", JW, r)[..., None])[..., 0]
            p = p + step
            if np.all(np.abs(step) < 1e-10 * (1 + np.abs(p))):
                break
        F = np.exp(p @ B.T)
        r = Y - F
        chi2[:, g] = np.einsum("tn,nm,tm->t", r, W, r)
        pars[:, g] = p
    return chi2, pars


def _single_pl_chi2(Y, W, x, iters=30):
    """chi2 of a single power law (the no-break null) for every row of Y."""
    Y = np.atleast_2d(Y)
    n = Y.shape[1]
    B = np.stack([np.ones(n), -np.log(x)], axis=1)
    wl = (Y ** 2) * np.clip(np.diag(W), 1e-300, None)
    p = np.linalg.solve(np.einsum("tn,ni,nj->tij", wl, B, B), np.einsum("tn,ni,tn->ti", wl, B, np.log(np.clip(Y, 1e-300, None)))[..., None])[..., 0]
    for _ in range(iters):
        F = np.exp(p @ B.T)
        J = F[:, :, None] * B[None]
        JW = np.einsum("tni,nm->tim", J, W)
        H = np.einsum("tim,tmj->tij", JW, J) + 1e-12 * np.eye(2)
        step = np.linalg.solve(H, np.einsum("tim,tm->ti", JW, Y - F)[..., None])[..., 0]
        p = p + step
        if np.all(np.abs(step) < 1e-10 * (1 + np.abs(p))):
            break
    F = np.exp(p @ B.T)
    r = Y - F
    return np.einsum("tn,nm,tm->t", r, W, r), p


def _runs(grid, d, level):
    """Intervals of {ln x_b: d <= level} in x_b, each end interpolated linearly in d between the last grid point
    inside and the first outside (a run that reaches the grid edge ends there)."""
    mask = d <= level
    out, start = [], None

    def cross(i, j):  # ln x_b between grid points i (inside) and j (outside) where d = level
        t = (level - d[i]) / (d[j] - d[i]) if d[j] != d[i] else 0.0
        return grid[i] + t * (grid[j] - grid[i])
    for k, m in enumerate(mask):
        if m and start is None:
            start = k
        if start is not None and (not m or k == len(mask) - 1):
            end = k if m else k - 1
            lo = cross(start, start - 1) if start > 0 else grid[start]
            hi = cross(end, end + 1) if end < len(mask) - 1 else grid[end]
            out.append([float(math.exp(lo)), float(math.exp(hi))])
            start = None
    return out


def break_scan(doc: dict, toys: int = 200, seed: int = 1, cl: float = 0.6827) -> dict:
    """Break position of a (smoothly) broken power law fitted to points with a full covariance: the profile chi2 over a
    grid of ln x_b, an interval calibrated with toys (the break is not a regular parameter: no Wilks), and the
    no-break test calibrated with toys under the single-power-law fit (STH-T3.13)."""
    if not isinstance(doc, dict):
        raise CovFitInputError("the input must be a JSON object")
    y = np.asarray(doc["y"], dtype=float)
    cov = np.asarray(doc["cov"], dtype=float)
    x = np.asarray(doc["x"], dtype=float)
    n = len(y)
    if y.ndim != 1 or n < 5 or x.shape != (n,) or cov.shape != (n, n) or np.any(x <= 0) or np.any(np.diff(x) <= 0):
        raise CovFitInputError("need at least 5 points, increasing positive x and an n x n covariance")
    if not np.all(np.isfinite(y)) or np.any(y <= 0):
        raise CovFitInputError("break-scan fits positive values (a power law)")
    if not np.allclose(cov, cov.T, rtol=1e-12, atol=0) or np.linalg.eigvalsh(cov)[0] <= 0:
        raise CovFitInputError("cov must be symmetric positive definite")
    if not (isinstance(toys, int) and 50 <= toys <= 100000) or not 0 < cl < 1:
        raise CovFitInputError("toys must be in [50, 100000] and cl in (0, 1)")
    sm = float(doc.get("smoothness", 0.0))
    if sm < 0:
        raise CovFitInputError("smoothness must be >= 0 (0: sharp break)")
    lo, hi = doc.get("break_range", [float(x[1]), float(x[-2])])
    if not (x[0] < lo < hi < x[-1]):
        raise CovFitInputError("break_range must lie strictly inside the x range")
    points = int(doc.get("grid_points", 40))
    if not 5 <= points <= 400:
        raise CovFitInputError("grid_points must be in [5, 400]")
    grid = np.linspace(math.log(lo), math.log(hi), points)
    W = np.linalg.inv(cov)
    chi2_obs, pars = _profile_bpl(y, W, x, grid, sm)
    j = int(np.argmin(chi2_obs[0]))
    best = np.append(pars[0, j], grid[j])
    d_obs = chi2_obs[0] - chi2_obs[0, j]
    rng = np.random.default_rng(seed)
    f_best = np.exp(bpl_log(best, x, sm))
    Yt = rng.multivariate_normal(f_best, cov, size=toys)
    Yt = np.clip(Yt, 1e-12 * np.max(f_best), None)
    chi2_t, _ = _profile_bpl(Yt, W, x, grid, sm)
    d_t = chi2_t[:, j] - chi2_t.min(axis=1)              # the toys' Delta chi2 at their true break (the best fit)
    crit = float(np.quantile(d_t, cl))
    chi2_single, p_single = _single_pl_chi2(y, W, x)
    q_break = float(chi2_single[0] - chi2_obs[0, j])
    f_null = np.exp(np.stack([np.ones(n), -np.log(x)], axis=1) @ p_single[0])
    Yn = np.clip(rng.multivariate_normal(f_null, cov, size=toys), 1e-12 * np.max(f_null), None)
    c_null, _ = _profile_bpl(Yn, W, x, grid, sm)
    q_null = _single_pl_chi2(Yn, W, x)[0] - c_null.min(axis=1)
    from core.stats.tail_estimation import toy_tail
    from scipy.stats import chi2 as chi2_dist
    k = int(np.sum(q_null >= q_break - 1e-12))
    return {"label": LABEL, "model": "broken-power-law" if sm == 0 else "smoothly-broken-power-law", "smoothness": sm,
            "parametrization": "ln F = ln A - gamma1 (u - h(u)) - gamma2 h(u), u = ln(x / x_b)",
            "best_fit": {"ln_A": float(best[0]), "gamma1": float(best[1]), "gamma2": float(best[2]), "x_b": float(math.exp(best[3]))},
            "chi2_min": float(chi2_obs[0, j]), "dof": n - 4,
            "grid": {"ln_x_b": grid.tolist(), "resolution_ln": float(grid[1] - grid[0])},
            "profile_delta_chi2": d_obs.tolist(),
            "break_interval": {"cl": cl, "critical_value_toys": crit, "intervals": _runs(grid, d_obs, crit),
                               "calibration": f"{toys} toys from the best fit with the full covariance (plug-in), seed {seed}"},
            "break_interval_wilks_for_comparison": {"critical_value": float(chi2_dist.ppf(cl, 1)),
                                                    "intervals": _runs(grid, d_obs, chi2_dist.ppf(cl, 1))},
            "break_test": {"q_obs": q_break, "p_toys": toy_tail(k, toys),
                           "p_wilks_chi2_1dof_if_x_b_known": float(chi2_dist.sf(q_break, 1)),
                           "p_wilks_chi2_2dof": float(chi2_dist.sf(q_break, 2)),
                           "note": "under no break, x_b is undefined and q is maximized over it (Davies, a look-elsewhere "
                                   "scan): neither chi2 reference is valid (chi2(1) rejects too often); use the toy p-value"},
            "toys": toys, "seed": seed,
            "note": "the break position is not a regular parameter (its profile is not quadratic and the no-break null is "
                    "on the boundary): its interval is calibrated with toys, never by Wilks; ends are known to one grid step"}


# --------------------------------------------------------------------------- tabulated-grid fits (ams02 order, WP1)
class CovFitIncomplete(CovFitError):
    """A needed input is missing (a data covariance, an uncertainty correlation): status "incomplete", exit 3."""

    def __init__(self, message, missing):
        super().__init__(message)
        self.missing = missing


GRID_EDGE_SLOPE = 1e-3     # chi2 rise per grid cell, moving inward from an edge, above which the minimum is outside
DEGENERATE_EIG = _deg.DEGENERATE_EIG     # eigenvalue / largest eigenvalue below which a direction is degenerate
MATCH_COS = 0.1            # |g . v| / (|g| |v|) below which a flat direction v keeps the monomial with gradient g constant


def _load_json(ref, base: Path, what: str):
    if isinstance(ref, dict):
        return ref
    if not isinstance(ref, str):
        raise CovFitInputError(f"{what} must be a JSON object or a path, got {type(ref).__name__}")
    path = Path(ref) if Path(ref).is_absolute() else base / ref
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CovFitInputError(f"cannot read {what} {path}: {exc}") from None


def _matrix_from(obj, n):
    m = obj.get("matrix") if isinstance(obj, dict) else obj
    if isinstance(obj, dict) and obj.get("kind", "absolute") != "absolute":
        raise CovFitInputError("a covariance file must hold an absolute matrix (kind 'absolute')")
    m = np.asarray(m, dtype=float)
    if m.shape != (n, n) or not np.all(np.isfinite(m)) or not np.allclose(m, m.T, rtol=1e-10, atol=0):
        raise CovFitInputError(f"a covariance must be a finite symmetric {n} x {n} matrix, got shape {list(m.shape)}")
    return m


def data_covariance(ext: dict, base: Path, n: int) -> tuple[np.ndarray, dict]:
    """The data covariance from a dataset-record extension, assembled from its uncertainty components; never diagonal
    by assumption. Raises CovFitIncomplete listing what is missing."""
    comps = (ext.get("data") or {}).get("uncertainties") or []
    total, missing, used, files = np.zeros((n, n)), [], [], {}
    for i, c in enumerate(comps):
        name = c.get("name", f"component {i}") if isinstance(c, dict) else f"component {i}"
        if not isinstance(c, dict):
            raise CovFitInputError(f"uncertainty component {i} is not an object")
        corr, vals = c.get("correlation"), c.get("values")
        if corr in ("uncorrelated", "fully-correlated"):
            v = np.asarray(vals if vals is not None else [], dtype=float)
            if v.shape != (n,) or not np.all(np.isfinite(v)):
                missing.append({"component": name, "reason": f"'{corr}' needs {n} finite values"})
                continue
            total += np.diag(v ** 2) if corr == "uncorrelated" else np.outer(v, v)
            used.append({"component": name, "correlation": corr})
        elif corr == "covariance":
            ref = c.get("covariance_ref")
            if not ref:
                missing.append({"component": name, "reason": "correlation 'covariance' without covariance_ref"})
                continue
            if ref not in files:
                path = base / ref
                try:
                    files[ref] = _matrix_from(json.loads(path.read_text(encoding="utf-8")), n)
                except (OSError, ValueError) as exc:
                    missing.append({"component": name, "reason": f"covariance_ref {ref} unreadable: {exc}"})
                    continue
                total += files[ref]
            used.append({"component": name, "correlation": "covariance", "ref": ref})
        else:
            missing.append({"component": name, "reason": f"correlation {corr!r}: no covariance can be built"})
    block = ext.get("covariance") or {}
    if not comps:
        if block.get("status") == "present" and block.get("ref"):
            try:
                total = _matrix_from(json.loads((base / block["ref"]).read_text(encoding="utf-8")), n)
                used.append({"component": "dataset covariance", "correlation": "covariance", "ref": block["ref"]})
            except (OSError, ValueError) as exc:
                missing.append({"component": "dataset covariance", "reason": f"ref {block['ref']} unreadable: {exc}"})
        else:
            missing.append({"component": "dataset covariance",
                            "reason": f"no uncertainty components and covariance status {block.get('status')!r}"})
    if missing:
        raise CovFitIncomplete("the data covariance is incomplete; it is recorded as missing, never replaced by a "
                               "diagonal matrix", missing)
    return total, {"source": "uncertainty components" if comps else "dataset covariance ref", "components": used,
                   "dataset_covariance_status": block.get("status")}


def _monomial(text, names):
    """'D0/L', 'D0*L^2', 'D0 / L (note)' -> {name: exponent}; None when it names no grid parameter or cannot be read."""
    import re
    s = re.sub(r"\(.*?\)", "", str(text)).replace(" ", "")
    if not s:
        return None
    out, sign = {}, 1.0
    for tok in re.split(r"([*/])", s):
        if tok in ("*", "/"):
            sign = 1.0 if tok == "*" else -1.0
            continue
        m = re.fullmatch(r"([A-Za-z_][\w.]*)(?:\^(-?\d+(?:\.\d+)?))?", tok)
        if not m or m.group(1) not in names:
            return None
        out[m.group(1)] = out.get(m.group(1), 0.0) + sign * float(m.group(2) or 1.0)
    return {k: v for k, v in out.items() if v != 0} or None


def _cell_edm(residuals, p, nodes):
    """The estimated distance of p to the minimum of -2 ln L = sum of residuals(p) ** 2, interpolated on a grid: the largest
    over the cells that p touches. In a cell the prediction is linear in each parameter, so differences give its exact
    derivatives; a mean over the cell on both sides would not do for strongly correlated parameters. Where p is on a side of
    the cell and -2 ln L falls outwards, the next cell judges, or it is no distance at an edge of the grid."""
    res = residuals(p)
    if not np.all(np.isfinite(res)):
        return float("inf")
    cells = [[None] if a is None else [(a[i], a[i + 1]) for i in _deg.touched(a, v)] for a, v in zip(nodes, p)]
    worst = 0.0
    for cell in itertools.product(*cells):
        jac, side = np.zeros((len(res), len(p))), np.zeros(len(p))
        for j, borders in enumerate(cell):
            step = 1.0
            if borders:
                down, up = p[j] - borders[0], borders[1] - p[j]
                step = up if up > down else -down           # to the farther side of the cell
                near = _deg.NEAR * (nodes[j][-1] - nodes[j][0])
                side[j] = -1.0 if down <= near else (1.0 if up <= near else 0.0)
            q = p.copy()
            q[j] += step
            jac[:, j] = (residuals(q) - res) / step
        g = 2.0 * jac.T @ res
        free = ~((side < 0) & (g > 0) | (side > 0) & (g < 0))
        size = np.sqrt(np.sum(jac ** 2, axis=0))
        free &= size > 0
        jac, g = jac[:, free] / size[free], g[free] / size[free]
        worst = max(worst, float(0.25 * g @ np.linalg.pinv(jac.T @ jac, rcond=1e-12) @ g))
    return worst if np.isfinite(worst) else float("inf")


class _Grid:
    """Values on a rectilinear grid in fit coordinates (ln p for log axes): V[i1, ..., ik, bin]; multilinear
    interpolation; outside the grid it refuses."""

    def __init__(self, axes, values):
        self.axes = [np.asarray(a, dtype=float) for a in axes]
        self.V = np.asarray(values, dtype=float)
        self.lo = np.array([a[0] for a in self.axes])
        self.hi = np.array([a[-1] for a in self.axes])

    def inside(self, t, tol=1e-12):
        span = self.hi - self.lo
        return bool(np.all(t >= self.lo - tol * span) and np.all(t <= self.hi + tol * span))

    def __call__(self, t):
        t = np.asarray(t, dtype=float)
        if not self.inside(t):
            raise CovFitError(f"point {t.tolist()} (fit coordinates) lies outside the grid {self.lo.tolist()} - "
                              f"{self.hi.tolist()}: the grid is not extrapolated")
        idx, w = [], []
        for a, x in zip(self.axes, np.clip(t, self.lo, self.hi)):
            i = int(min(max(np.searchsorted(a, x, side="right") - 1, 0), len(a) - 2))
            idx.append(i)
            w.append((x - a[i]) / (a[i + 1] - a[i]))
        out = np.zeros(self.V.shape[-1])
        for corner in range(2 ** len(idx)):
            weight, sel = 1.0, []
            for k, (i, wk) in enumerate(zip(idx, w)):
                bit = (corner >> k) & 1
                weight *= wk if bit else 1.0 - wk
                sel.append(i + bit)
            if weight:
                out += weight * self.V[tuple(sel)]
        return out

    def cell(self, k, x):
        a = self.axes[k]
        i = int(min(max(np.searchsorted(a, x, side="right") - 1, 0), len(a) - 2))
        return float(a[i + 1] - a[i])


CELL_ITERATIONS = 8        # linearizations of the prediction in a cell when its lowest chi2 is estimated
CELL_STEPS = (1.0, 0.5, 0.2, 0.05, 0.01)     # parts of a step that are tried
CELL_SYSTEMS = 10 ** 6     # small linear systems per iteration at most: above it only the cells with the lowest nodes are looked at, with a warning
NUISANCE_PARTS = 16        # parts of the range of the normalization nuisance in the bound that rules cells out
CELL_STARTS = 8            # points below the fit from which the search goes on


def _cell_starts(k):
    """Where the search in a cell begins, in units of the cell: the centre and each corner."""
    return [(0.5,) * k] + list(itertools.product((0.0, 1.0), repeat=k))


def _points_below(axes, y, tables, chi2, theta, plane=None, skipped=None):
    """Points with -2 ln L below chi2, the lowest first. A narrow valley can pass between the nodes, so that its lowest nodes
    say little: in every cell the prediction is linearized, the least-squares problem in the box is solved exactly (every
    parameter free or on one side of the cell), and again from there. A cell can have several minima, so this is done from its
    centre and from each corner. Only a point whose own -2 ln L is lower counts. y, tables: the whitened data and
    predictions at the nodes, with a normalization nuisance (theta at the fit) also the predictions times its relative
    uncertainty. plane: (d, c) keeps d . x = c for the grid parameters x. skipped: a list that gets (cells that were not looked
    at, cells that can be lower) when they are more than CELL_SYSTEMS allows."""
    k, nz = len(axes), len(tables) - 1
    shape = [len(a) - 1 for a in axes]
    cells = np.stack(np.unravel_index(np.arange(math.prod(shape)), shape), axis=1)

    def crossing(c):            # the plane is across . w = offset in a cell
        across = np.stack([d * np.diff(x)[c[:, j]] for j, (d, x) in enumerate(zip(plane[0], axes))], axis=1)
        return across, plane[1] - sum(d * x[c[:, j]] for j, (d, x) in enumerate(zip(plane[0], axes))), np.sum(np.abs(across), axis=1)
    if plane is not None:       # only the cells that the plane crosses
        across, offset, scale = crossing(cells)
        ends = np.minimum(across, 0.0).sum(axis=1), np.maximum(across, 0.0).sum(axis=1)
        crossed = (offset >= ends[0] - 1e-12 * scale) & (offset <= ends[1] + 1e-12 * scale) & (scale > 0)
        cells = cells[crossed]
    corners = list(itertools.product((0, 1), repeat=k))

    def corner_values(table, c):
        return np.stack([table[tuple((c + b).T)] for b in corners], axis=1).reshape([len(c)] + [2] * k + [-1])
    # inside a cell every residual is between its values at the corners, also in the nuisance, which is within +- sqrt(chi2):
    # -2 ln L is not below the sum of the smallest squares, so most cells need no search
    reach = np.linspace(-1.0, 1.0, NUISANCE_PARTS + 1) * math.sqrt(max(chi2, 0.0)) if nz else [0.0]
    can, before = np.zeros(len(cells), dtype=bool), None
    for t in reach:
        least, most = np.inf, -np.inf
        for b in corners:
            at = tuple((cells + b).T)
            v = tables[0][at] + (t * tables[1][at] if nz else 0.0) - y
            least, most = np.minimum(least, v), np.maximum(most, v)
        here = (least, most, t)
        if before is not None or not nz:
            other = before or here
            gap = np.maximum(np.maximum(np.minimum(least, other[0]), -np.maximum(most, other[1])), 0.0)
            nearest = 0.0 if other[2] * t <= 0 else min(abs(other[2]), abs(t))
            can |= ~(np.sum(gap * gap, axis=1) + nearest ** 2 > chi2 * (1.0 + 1e-9))
        before = here
    cells = cells[can]
    if not len(cells):
        return []
    top = max(1, CELL_SYSTEMS // 3 ** k)
    if len(cells) > top:
        if skipped is not None:
            skipped.append((len(cells) - top, len(cells)))
        rise = np.sum((y - tables[0]) ** 2, axis=-1)[..., None]
        cells = cells[np.argsort(np.min(corner_values(rise, cells).reshape(len(cells), -1), axis=1))[:top]]
    values = [corner_values(t, cells) for t in tables]
    count = len(cells)
    if plane is not None:
        across, offset, scale = crossing(cells)
        across, offset = across / scale[:, None], offset / scale

    def interpolated(v, w, skip=None):
        for j in range(k):
            x = w[:, j].reshape([-1] + [1] * (v.ndim - 2))
            v = v[:, 1] - v[:, 0] if j == skip else v[:, 0] * (1 - x) + v[:, 1] * x
        return v

    def chi2_at(w, t):
        f = [interpolated(v, w) for v in values]
        res = y - f[0] - (t[:, None] * f[1] if nz else 0.0)
        now = np.sum(res * res, axis=1) + t * t * nz
        return np.where(np.isfinite(now), now, np.inf), res, f[1:]

    def descend(start):
        """(-2 ln L, point, nuisance) per cell from the same place in every cell, moved to the plane."""
        w, t = np.tile(np.array(start, dtype=float), (count, 1)), np.full(count, theta)
        if plane is not None:   # towards the corner where across . w is lowest or highest
            here = np.sum(across * w, axis=1)
            low = np.where(across > 0, 0.0, np.where(across < 0, 1.0, w))
            corner = np.where((here > offset)[:, None], low, np.where(across == 0, w, 1.0 - low))
            there = np.sum(across * corner, axis=1)
            part = np.where(there != here, (offset - here) / np.where(there != here, there - here, 1.0), 0.0)
            w += np.clip(part, 0.0, 1.0)[:, None] * (corner - w)
        best = chi2_at(w, t)[0]
        for _ in range(CELL_ITERATIONS):
            before = best.copy()
            _, res, scale = chi2_at(w, t)
            jac = [interpolated(values[0], w, j) + (t[:, None] * interpolated(values[1], w, j) if nz else 0.0) for j in range(k)] + scale
            jac = np.stack(jac, axis=1)
            a, b = jac @ jac.transpose(0, 2, 1), np.einsum("cjn,cn->cj", jac, res)
            if nz:
                a[:, k, k] += 1.0
                b[:, k] -= t
            move, least = np.zeros((count, k + nz)), np.full(count, np.inf)
            for sides in itertools.product((None, 0.0, 1.0), repeat=k):
                d = np.column_stack([np.zeros(count) if e is None else e - w[:, j] for j, e in enumerate(sides)] + [np.zeros(count)] * nz)
                free = [j for j, e in enumerate(sides) if e is None] + [k] * nz
                if free:
                    sub = a[:, free][:, :, free]
                    size = np.sqrt(np.einsum("cjj->cj", sub)) + 1e-300
                    unit = sub / size[:, :, None] / size[:, None, :]
                    ok = np.all(np.isfinite(unit), axis=(1, 2))
                    unit[~ok] = 0.0
                    rhs = np.where(ok[:, None], (b - np.einsum("cij,cj->ci", a, d))[:, free] / size, np.nan)
                    unit += np.where(ok, 1e-13, 1.0)[:, None, None] * np.eye(len(free))
                    if plane is not None:       # Lagrange multiplier of the plane
                        row = np.column_stack([across, np.zeros((count, nz))])[:, free] / size
                        norm = np.sqrt(np.sum(row * row, axis=1)) + 1e-300
                        row = np.where(ok[:, None], row / norm[:, None], 0.0)
                        left = (offset - np.sum(across * (w + d[:, :k]), axis=1)) / norm
                        unit = np.block([[unit, row[:, :, None]], [row[:, None, :], np.full((count, 1, 1), -1e-13)]])
                        rhs = np.column_stack([rhs, left])
                    d[:, free] = np.linalg.solve(unit, rhs[..., None])[:, :len(free), 0] / size
                at = w + d[:, :k]
                q = np.einsum("ci,cij,cj->c", d, a, d) - 2.0 * np.einsum("ci,ci->c", d, b)
                good = np.all((at >= -1e-12) & (at <= 1 + 1e-12), axis=1) & (q < least)
                if plane is not None:
                    good &= np.abs(np.sum(across * at, axis=1) - offset) <= 1e-9
                move[good], least[good] = d[good], q[good]
            w0, t0 = w.copy(), t.copy()
            for part in CELL_STEPS:         # the full step can miss a curved valley
                w1, t1 = np.clip(w0 + part * move[:, :k], 0.0, 1.0), t0 + (part * move[:, k] if nz else 0.0)
                now = chi2_at(w1, t1)[0]
                lower = now < best
                best[lower], w[lower], t[lower] = now[lower], w1[lower], t1[lower]
            if np.all((best >= before - 1e-9 * (1.0 + before)) | ~np.isfinite(before)):
                break
        return best, w, t
    with np.errstate(all="ignore"):
        ends = [descend(start) for start in _cell_starts(k)]
    pick = np.argmin([e[0] for e in ends], axis=0)
    best, w, t = [np.stack([e[i] for e in ends])[pick, np.arange(count)] for i in range(3)]
    found = [i for i in np.argsort(best)[:CELL_STARTS] if best[i] < chi2 - 1e-9 * (1.0 + abs(chi2))]
    low = np.stack([x[cells[:, j]] for j, x in enumerate(axes)], axis=1)
    width = np.stack([np.diff(x)[cells[:, j]] for j, x in enumerate(axes)], axis=1)
    lo, hi = [a[0] for a in axes], [a[-1] for a in axes]
    return [np.append(np.clip(low[i] + width[i] * w[i], lo, hi), t[i:i + nz]) for i in found]


def _grid_one(grid: _Grid, names, scales, y, cov, u, start, monomials, declared, scan=None):
    """Fit one grid (one cross-section set): best fit, Fisher matrix, degenerate directions, combinations."""
    k, n = len(names), len(y)
    _, info = subspace(cov, None)                 # refuses a singular covariance, reports its condition number
    chol = np.linalg.cholesky(cov)
    from scipy.linalg import solve_triangular
    nz = 1 if u is not None else 0

    def m2ll(p):
        pred = grid(p[:k])
        if nz:
            pred = pred * (1.0 + p[k] * u)
        r = solve_triangular(chol, y - pred, lower=True)
        return float(r @ r) + (float(p[k]) ** 2 if nz else 0.0)

    def residuals(p):
        r = solve_triangular(chol, y - grid(p[:k]) * ((1.0 + p[k] * u) if nz else 1.0), lower=True)
        return np.append(r, p[k:])

    white_y = solve_triangular(chol, y, lower=True)
    tables = [solve_triangular(chol, (grid.V.reshape(-1, n) * f).T, lower=True).T.reshape(grid.V.shape) for f in ([1.0, u] if nz else [1.0])]

    skipped: list = []

    def below(value, p, fixed=(), plane=None):
        """_points_below as whole fit vectors, with the coordinates fixed held at p, or on the plane d . p = c."""
        cut = tables
        for j in sorted(fixed, reverse=True):       # the tables at the fixed value, from the last axis on
            a = grid.axes[j]
            i = min(max(int(np.searchsorted(a, p[j], side="right")) - 1, 0), len(a) - 2)
            x = (p[j] - a[i]) / (a[i + 1] - a[i])
            cut = [np.take(v, i, axis=j) * (1.0 - x) + np.take(v, i + 1, axis=j) * x for v in cut]
        left = [j for j in range(k) if j not in fixed]
        if not left:
            return []
        found = _points_below([grid.axes[j] for j in left], white_y, cut, value, float(p[k]) if nz else 0.0,
                              None if plane is None else (plane[0][:k], plane[1]), skipped)
        out = [np.array(p, dtype=float) for _ in found]
        for q, z in zip(out, found):
            q[left + [k] * nz] = z
        return out

    # chi2 at the nodes, the nuisance at its best value there
    white, wu = solve_triangular(chol, y[:, None] - grid.V.reshape(-1, n).T, lower=True), 0.0
    if nz:
        wu = solve_triangular(chol, (grid.V.reshape(-1, n) * u).T, lower=True)
        wu = np.sum(white * wu, axis=0) ** 2 / (1.0 + np.sum(wu * wu, axis=0))
    vals = (np.sum(white * white, axis=0) - wu).reshape([len(a) for a in grid.axes])

    def node(i):
        return np.array([a[j] for a, j in zip(grid.axes, i)])
    lowest = sorted(np.ndindex(*vals.shape), key=lambda i: vals[i])[:_deg.NODE_STARTS]
    if start is None:
        # start at the best node; among nodes tied with it (a flat valley) the one nearest the grid centre
        tied = np.argwhere(vals <= vals.min() + 1e-9 * (1.0 + abs(vals.min())))
        centre = 0.5 * (grid.lo + grid.hi)
        start = min((node(i) for i in tied), key=lambda t: float(np.sum(((t - centre) / (grid.hi - grid.lo)) ** 2)))
    p0 = np.append(start, [0.0] * nz)
    bounds = [(lo, hi) for lo, hi in zip(grid.lo, grid.hi)] + [(None, None)] * nz
    opts = {"ftol": 1e-14, "gtol": 1e-10, "maxiter": 2000}
    # the optimizer works in distances from the lower edge per axis width (degeneracy.axis_units): its difference step and
    # gradient tolerance are absolute
    units = np.append(_deg.axis_units(grid.lo, grid.hi), [1.0] * nz)
    origin = np.append(grid.lo, [0.0] * nz)
    scaled = [(None if lo is None else 0.0, None if hi is None else (hi - lo) / s) for (lo, hi), s in zip(bounds, units)]

    def back(z):
        q = origin + z * units
        q[:k] = np.clip(q[:k], grid.lo, grid.hi)     # can leave the box by one rounding
        return q

    def objective(z):
        return m2ll(back(z))
    res = optimize.minimize(objective, (p0 - origin) / units, method="L-BFGS-B", bounds=scaled, options=opts)
    convergence = {"optimizer": str(res.message), "restarted": False}
    if not res.success:
        # a line search can stop abnormally at a point that is already the minimum (an Asimov fit starts there): restart
        # once from where it stopped before judging; the EDM check below decides if the restart does not succeed (F-01)
        res = optimize.minimize(objective, np.asarray(res.x, dtype=float), method="L-BFGS-B", bounds=scaled, options=opts)
        convergence.update(restarted=True, optimizer_after_restart=str(res.message))
    p = back(np.asarray(res.x, dtype=float))
    chi2 = m2ll(p)
    nodes = list(grid.axes) + [None] * nz
    if np.isfinite(chi2):
        # the interpolation has kinks at the nodes, where the optimizer can stop too early: from its end and from the
        # lowest nodes on to a point that is lowest in every cell it touches; the end of the search unless one is lower
        seen: dict = {}
        for i in [None] + lowest:
            q = p if i is None else np.append(node(i), [0.0] * nz)
            low, q = _deg.settle_in_cells(m2ll, q, m2ll(q), bounds, nodes, seen)
            if low < chi2 - (0.0 if i is None else 1e-9 * (1.0 + abs(chi2))):
                chi2, p = low, q
        for q in below(chi2, p):
            low, q = _deg.settle_in_cells(m2ll, q, m2ll(q), bounds, nodes, seen)
            if low < chi2 - 1e-9 * (1.0 + abs(chi2)):
                chi2, p = low, q
    if not np.isfinite(chi2):
        raise CovFitError("the grid fit did not converge (non-finite chi2)", condition="fit-converged")
    at_edge = []
    for j in range(k):
        span = grid.hi[j] - grid.lo[j]
        side = -1 if p[j] - grid.lo[j] <= 1e-6 * span else (1 if grid.hi[j] - p[j] <= 1e-6 * span else 0)
        if not side:
            continue
        cellw = grid.cell(j, p[j])
        h = 0.01 * cellw
        z1, z2 = p.copy(), p.copy()
        z1[j] -= side * h
        z2[j] -= 2 * side * h
        # one-sided first derivative inward, second order (the curvature term cancels): chi2 change per cell
        slope = (4 * m2ll(z1) - m2ll(z2) - 3 * chi2) / (2 * h) * cellw
        at_edge.append(names[j])
        if slope > GRID_EDGE_SLOPE:
            raise CovFitError(f"the best fit lies on the {'lower' if side < 0 else 'upper'} grid edge of {names[j]} with "
                              f"chi2 still falling outward ({slope:.3g} per cell): the minimum is outside the grid; extend "
                              "the grid (nothing is extrapolated)", condition="grid-minimum-inside")
    # Fisher matrix J^T C^-1 J in the fit coordinates (+1 for the constrained nuisance). J by central differences over
    # one grid cell (one-sided at an edge): a finer step sees the kinks of the multilinear interpolation at the nodes,
    # which would invent a constraint along a direction the tabulated model does not constrain
    pred0 = grid(p[:k]) * ((1.0 + p[k] * u) if nz else 1.0)
    jac = np.zeros((n, k + nz))
    def at(j, step):
        z = p.copy()
        z[j] += step
        return grid(z[:k]) * ((1.0 + z[k] * u) if nz else 1.0)
    for j in range(k):
        h = min(grid.cell(j, p[j]), 0.5 * (grid.hi[j] - grid.lo[j]))
        # every step is cut at the grid edges: a point inside an edge cell has less than one cell on one side
        hu, hd = min(h, grid.hi[j] - p[j]), min(h, p[j] - grid.lo[j])
        a, i = grid.axes[j], int(np.argmin(np.abs(grid.axes[j] - p[j])))
        if 0 < i < len(a) - 1 and abs(a[i] - p[j]) <= _deg.NEAR * (a[-1] - a[0]):
            hu, hd = a[i + 1] - p[j], p[j] - a[i - 1]   # on a node: to the next node on each side, also for unequal cells
        if min(hu, hd) > 1e-6 * h:
            # three-point central difference with unequal steps (second order; hu = hd gives the symmetric one)
            jac[:, j] = (hd ** 2 * at(j, hu) - hu ** 2 * at(j, -hd) - (hd ** 2 - hu ** 2) * pred0) / (hu * hd * (hu + hd))
        else:   # at an edge: second-order one-sided difference (a first-order one is biased by the curvature)
            sgn = 1.0 if hu >= hd else -1.0
            room = max(hu, hd)
            if len(grid.axes[j]) > 2:
                s = min(h, 0.5 * room)
                jac[:, j] = sgn * (-3 * pred0 + 4 * at(j, sgn * s) - at(j, 2 * sgn * s)) / (2 * s)
            else:
                s = min(h, room)
                jac[:, j] = sgn * (at(j, sgn * s) - pred0) / s
    if nz:
        jac[:, k] = grid(p[:k]) * u
    wj = solve_triangular(chol, jac, lower=True)
    fisher = wj.T @ wj
    if nz:
        fisher[k, k] += 1.0
        fk = fisher[:k, :k] - np.outer(fisher[:k, k], fisher[k, :k]) / fisher[k, k]     # nuisance profiled
    else:
        fk = fisher
    if res.success:
        convergence["converged_by"] = "optimizer"
    else:
        # EDM in -2 ln L units at the final point, where the search in the cells ended (not where the optimizer stopped)
        edm = _cell_edm(residuals, p, nodes)
        convergence.update(edm=edm, edm_max=EDM_MAX)
        convergence["converged_by"] = "edm" if edm <= EDM_MAX else None
    cond, eig, degenerate, keep = _deg.fisher_screen(fk, names, grid.hi - grid.lo, DEGENERATE_EIG)
    warnings = []
    g_of = {}
    for text, mono in monomials.items():
        if mono is None:
            continue
        if any(scales[names.index(nm)] == "linear" and p[names.index(nm)] <= 0 for nm in mono):
            warnings.append(f"combination {text!r} needs positive parameters at the best fit; not reported")
            continue
        # gradient of ln(monomial) in the fit coordinates: e for a log axis, e / p for a linear one
        g_of[text] = np.array([mono.get(nm, 0.0) * (1.0 if sc == "log" else 1.0 / p[i]) for i, (nm, sc) in enumerate(zip(names, scales))])
    for entry, v, _ in degenerate:
        entry["condition_number"] = cond
        entry["matches_theory_spec"] = None
        for text in declared:
            g = g_of.get(text)
            if g is None:
                continue
            mentioned = np.array([1.0 if names[i] in monomials[text] else 0.0 for i in range(k)])
            if abs(g @ v) / (np.linalg.norm(g) * np.linalg.norm(v)) < MATCH_COS and np.linalg.norm(v * mentioned) >= 0.9:
                entry["matches_theory_spec"] = text
                break
    # parameters and combinations: covariance from the constrained directions only
    pinv = sum((np.outer(v, v) / lam for _, v, lam in keep), np.zeros((k, k)))
    params = []
    for i, (nm, sc) in enumerate(zip(names, scales)):
        along = [e for e, v, _ in degenerate if abs(v[i]) > 0.1]
        t = float(p[i])
        params.append({"name": nm, "scale": sc, "fit_coordinate": f"ln {nm}" if sc == "log" else nm,
                       "best_fit": math.exp(t) if sc == "log" else t, "best_fit_coordinate": t,
                       "error_coordinate": None if along else float(math.sqrt(max(pinv[i, i], 0.0))),
                       "constrained": not along, "grid_range": [float(math.exp(grid.lo[i]) if sc == "log" else grid.lo[i]),
                                                                float(math.exp(grid.hi[i]) if sc == "log" else grid.hi[i])],
                       "at_grid_edge": nm in at_edge})
    combos = []
    for text, g in g_of.items():
        mono = monomials[text]
        ln_val = sum(e * (p[names.index(nm)] if scales[names.index(nm)] == "log" else math.log(p[names.index(nm)]))
                     for nm, e in mono.items())
        along = [e for e, v, _ in degenerate if abs(g @ v) / (np.linalg.norm(g) * np.linalg.norm(v)) >= MATCH_COS]
        sig = None if along else float(math.sqrt(max(g @ pinv @ g, 0.0)))
        combos.append({"name": text, "value": float(math.exp(ln_val)), "ln_value": float(ln_val), "sigma_ln": sig,
                       "constrained": not along})
    kinks = [names[j] for j in range(k) if names[j] not in at_edge and np.min(np.abs(grid.axes[j] - p[j]))
             <= _deg.NEAR * (grid.hi[j] - grid.lo[j])]
    if kinks:
        warnings.append(f"the best fit lies on a grid node of {', '.join(kinks)}, where the interpolated model has a kink: "
                        "the errors use the slope there of the parabola through this node and the next on each side; a finer grid there shows how far they "
                        "and the value depend on the interpolation")
    for nm in at_edge:
        warnings.append(f"the best fit lies on the grid edge of {nm} along a flat direction; its position there is not "
                        "a measurement")
    n_constrained = len(keep)
    dof = n - n_constrained
    from scipy.stats import chi2 as chi2_dist
    out = {"parameters": params, "chi2": float(chi2), "dof": int(dof),
           "p_value": float(chi2_dist.sf(chi2, dof)) if dof > 0 else None,
           "covariance": info,
           "fisher": {"coordinates": [pr["fit_coordinate"] for pr in params], "matrix": fk.tolist(),
                      "condition_number": cond, "eigen": eig,
                      "method": "J^T C^-1 J at the best fit, J by central differences over one grid cell"
                                + ("; the normalization nuisance profiled (Schur complement)" if nz else "")},
           "degenerate_directions": [e for e, _, _ in degenerate], "combinations": combos, "warnings": warnings,
           "prediction_at_best_fit": pred0.tolist(), "converged": convergence["converged_by"] is not None,
           "optimizer_message": str(res.message), "convergence": convergence}
    if nz:
        out["normalization_nuisance"] = float(p[k])
    if scan is not None:    # level 2 (degeneracy.py): only on request, so the outputs without a scan are unchanged
        level2, out["profile_scans"], scan_warn = _deg.profile_scan(m2ll, p, bounds, names, scales, scan, chi2, degenerate, nodes, below)
        out["degeneracies"] = _deg.screen_objects(degenerate, names, scales) + level2
        warnings += scan_warn
    if skipped:
        left, cells = max(skipped)
        warnings.append(f"the grid has too many cells to look for a lower chi2 in all of them: {left} of {cells} that can hold one were "
                        "not looked at; a lower minimum there would be missed: compare with a coarser grid or a smaller range")
    return out


def grid_fit(doc: dict, base: Path | str = ".") -> dict:
    """Fit grid parameters to a measurement from one gated prediction artifact per grid node (see the module doc)."""
    from contracts.comparison.gate import check as gate_check
    base = Path(base)
    if doc.get("measurement") is None:
        raise CovFitError("ungated: no measurement artifact to gate the predictions against; a grid prediction is fitted "
                          "only after contracts/comparison/gate.py finds it comparable with the measurement")
    meas = _load_json(doc["measurement"], base, "measurement")
    preds_in = doc.get("predictions")
    if not isinstance(preds_in, list) or not preds_in:
        raise CovFitInputError("predictions must be a non-empty list (one prediction artifact per grid node)")
    preds = [_load_json(r, base, f"prediction {i}") for i, r in enumerate(preds_in)]
    gspec = doc.get("grid")
    if not isinstance(gspec, dict) or not isinstance(gspec.get("parameters"), list) or not gspec["parameters"]:
        raise CovFitInputError('grid.parameters must list the grid axes: [{"name": ..., "scale": "log" | "linear"}]')
    names, scales = [], []
    for a in gspec["parameters"]:
        if not isinstance(a, dict) or not isinstance(a.get("name"), str) or a.get("scale", "linear") not in ("log", "linear"):
            raise CovFitInputError('each grid parameter is {"name": str, "scale": "log" | "linear"}')
        names.append(a["name"])
        scales.append(a.get("scale", "linear"))
    if len(set(names)) != len(names):
        raise CovFitInputError("grid parameter names must be unique")
    ms_spec = doc.get("model_set")
    alt_key = ms_spec.get("alternative_key") if isinstance(ms_spec, dict) else None
    if ms_spec is not None and not (isinstance(alt_key, str) and alt_key and alt_key not in names):
        raise CovFitInputError("model_set.alternative_key must name a parameter_point key that is not a grid axis")
    plan = doc.get("gate_plan") or {}
    if not isinstance(plan, dict):
        raise CovFitInputError("gate_plan must be an object")

    # 1. gate every prediction against the measurement
    failures, statuses, gate_ok = [], set(), 0
    gate_notes: dict[tuple, int] = {}
    for i, pr in enumerate(preds):
        ext = pr.get("extension") if isinstance(pr, dict) else None
        if not isinstance(ext, dict) or ext.get("representation") != "grid":
            raise CovFitInputError(f"prediction {i} must be a prediction artifact with representation 'grid'")
        pp = ext.get("parameter_point") or {}
        cond = dict(plan.get("measurement_conditions") or {})
        for key in names + ([alt_key] if alt_key else []):
            if key in pp:
                cond[key] = pp[key]
        res = gate_check(pr, meas, dict(plan, measurement_conditions=cond))
        statuses.update(res.get("carried_statuses") or [])
        if not res.get("comparable"):
            failures.append({"prediction": pr.get("artifact_id"), "status": res.get("status"),
                             "mismatches": [{k: m.get(k) for k in ("field", "reason")} for m in res.get("mismatches", [])][:5],
                             "findings": res.get("findings", [])[:5]})
        else:
            gate_ok += 1
            for note in {(n.get("field"), n.get("note")) for n in res.get("notes") or []}:
                gate_notes[note] = gate_notes.get(note, 0) + 1
    if failures:
        raise CovFitError(f"{len(failures)} of {len(preds)} prediction(s) did not pass the comparison gate; they are not "
                          "fitted: " + json.dumps(failures[:3]))

    # 2. data and covariance (from the gated measurement only)
    if meas.get("artifact_type") != "dataset-record" or not isinstance((meas.get("extension") or {}).get("data"), dict):
        raise CovFitInputError("the measurement must be a dataset-record with data values to fit")
    mext = meas["extension"]
    y = np.asarray(mext["data"].get("values"), dtype=float)
    n = len(y)
    edges = mext["data"].get("edges")
    cov, cov_info = data_covariance(mext, base, n)

    # 3. nodes -> grids, one per cross-section set
    by_alt: dict = {}
    for i, pr in enumerate(preds):
        ext = pr["extension"]
        pp = ext.get("parameter_point") or {}
        vals = ext.get("values") or {}
        v = np.asarray(vals.get("values"), dtype=float)
        if v.shape != (n,) or not np.all(np.isfinite(v)):
            raise CovFitInputError(f"prediction {i} has {list(v.shape)} values, the measurement {n}")
        if vals.get("edges") is not None and edges is not None and (len(vals["edges"]) != len(edges) or not np.allclose(vals["edges"], edges, rtol=1e-12)):
            raise CovFitInputError(f"prediction {i} values are binned differently from the measurement data")
        node = []
        for nm, sc in zip(names, scales):
            x = pp.get(nm)
            if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or (sc == "log" and x <= 0):
                raise CovFitInputError(f"prediction {i}: parameter_point.{nm} must be a finite number{' > 0' if sc == 'log' else ''}")
            node.append(math.log(x) if sc == "log" else float(x))
        alt = pp.get(alt_key) if alt_key else None
        if alt_key and alt is None:
            raise CovFitInputError(f"prediction {i} has no parameter_point.{alt_key}")
        by_alt.setdefault(json.dumps(alt), []).append((tuple(node), v, pr))
    grids = {}
    for alt, rows in by_alt.items():
        axes = [sorted({r[0][j] for r in rows}) for j in range(len(names))]
        if any(len(a) < 2 for a in axes):
            raise CovFitInputError("every grid axis needs at least two nodes")
        shape = [len(a) for a in axes]
        if len(rows) != int(np.prod(shape)) or len({r[0] for r in rows}) != len(rows):
            raise CovFitInputError(f"cross-section set {json.loads(alt)!r}: {len(rows)} predictions do not form a full "
                                   f"grid of {shape} distinct nodes")
        V = np.zeros(shape + [n])
        for node, v, _ in rows:
            V[tuple(a.index(x) for a, x in zip(axes, node))] = v
        grids[alt] = (_Grid(axes, V), rows[0][2])

    # 4. cross-section uncertainty
    u = None
    mult = doc.get("multiplicative")
    if mult is not None:
        if not isinstance(mult, dict) or mult.get("mode") != "nuisance":
            raise CovFitInputError("for a grid, multiplicative.mode must be 'nuisance' (a common normalization fitted with "
                                   "its Gaussian constraint); the data- and model-scaled forms are biased (Peelle)")
        u = _rank_one(_relative_cov(mult.get("relative_cov"), n))
    mode = "+".join(m for m, on in (("nuisance", u is not None), ("model-set", ms_spec is not None)) if on) or "none"
    warnings = []
    if mode == "none":
        warnings.append("no cross-section uncertainty was declared (multiplicative nuisance or model_set); the fit "
                        "treats the predictions as exact")
    if ms_spec is not None and len(grids) < 2:
        raise CovFitInputError("model_set needs predictions for at least two values of the alternative key")
    if ms_spec is None and len(grids) > 1:
        raise CovFitInputError("predictions repeat grid nodes; declare model_set.alternative_key if they are alternatives")

    # 5. theory spec and combinations
    declared = []
    if doc.get("theory_spec") is not None:
        spec = _load_json(doc["theory_spec"], base, "theory_spec")
        # a string entry is the combination; an object entry (contracts 3.14.0) contributes its 'combination'
        entries = (spec.get("extension") or {}).get("degenerate_directions") or []
        declared = [c for c in (d.get("combination") if isinstance(d, dict) else d for d in entries) if isinstance(c, str)]
    else:
        warnings.append("no theory spec given: degenerate directions are reported but not compared")
    wanted = list(dict.fromkeys(declared + [c for c in (doc.get("combinations") or []) if isinstance(c, str)]))
    monomials = {t: _monomial(t, names) for t in wanted}
    for t in declared:
        if monomials.get(t) is None or len(monomials[t]) < 2:
            warnings.append(f"theory-spec degenerate direction {t!r} does not name two or more grid parameters "
                            f"{names}; not compared")
    for t in wanted:
        if t not in declared and monomials.get(t) is None:
            warnings.append(f"combination {t!r} is not a monomial of the grid parameters; not reported")
    start = doc.get("start")
    t0 = None
    if start is not None:
        if not isinstance(start, dict) or set(start) != set(names):
            raise CovFitInputError(f"start must give every grid parameter: {names}")
        if not all(isinstance(start[nm], (int, float)) and not isinstance(start[nm], bool) and math.isfinite(start[nm])
                   and (sc == "linear" or start[nm] > 0) for nm, sc in zip(names, scales)):
            raise CovFitInputError("start values must be finite numbers (> 0 on a log axis)")
        t0 = np.array([math.log(start[nm]) if sc == "log" else float(start[nm]) for nm, sc in zip(names, scales)])

    scan = _deg.parse_scan(doc["degeneracy_scan"], names) if doc.get("degeneracy_scan") is not None else None

    # 6. fit each cross-section set
    fits = []
    for alt, (grid, _) in grids.items():
        if t0 is not None and not grid.inside(t0):
            raise CovFitError(f"start {start} lies outside the grid: nothing is extrapolated")
        r = _grid_one(grid, names, scales, y, cov, u, t0, monomials, [t for t in declared if monomials.get(t) and len(monomials[t]) >= 2],
                      scan)
        r["alternative"] = json.loads(alt)
        r["covariance"].update(cov_info)
        found = [e for e in r["degenerate_directions"]]
        for e in found:
            if e["matches_theory_spec"] is None and declared:
                r["warnings"].append(f"degenerate direction {e['eigenvector']} is not among the theory spec's "
                                     f"degenerate_directions {declared}")
            elif e["matches_theory_spec"] is None and doc.get("theory_spec") is not None:
                r["warnings"].append(f"degenerate direction {e['eigenvector']} found; the theory spec lists none")
        matched = {e["matches_theory_spec"] for e in found}
        for t in declared:
            if monomials.get(t) and len(monomials[t]) >= 2 and t not in matched:
                r["warnings"].append(f"the theory spec lists {t!r} as degenerate, but the data constrain the direction "
                                     "it predicts in this fit")
        fits.append(r)

    # 7. model alternatives and their spread
    envelope_out = None
    if ms_spec is not None:
        from contracts.comparison.model_set import envelope, model_set
        reps = [rep for _, rep in grids.values()]
        ms = model_set(reps)
        if not ms.get("ok"):
            raise CovFitError("the cross-section alternatives are not a valid model set: " + json.dumps(ms.get("problems")))
        cols = [f"{pr['name']}" for pr in fits[0]["parameters"]] + [c["name"] for c in fits[0]["combinations"]]
        rows = {rep.get("artifact_id"): [pr["best_fit"] for pr in f["parameters"]] + [c["value"] for c in f["combinations"]]
                for rep, f in zip(reps, fits)}
        env = envelope(ms, rows, ms_spec.get("prescription"))
        if not env.get("ok"):
            raise CovFitInputError(f"envelope over the cross-section sets refused: {env.get('reason')}")
        envelope_out = {"columns": cols, **env["uncertainty"],
                        "note": "min-max over the separate fits of each cross-section set; a model-alternative object, "
                                "never Gaussian. Along a degenerate direction a parameter's spread is not meaningful; "
                                "read the constrained combinations"}
    for f in fits:
        warnings += [w for w in f.pop("warnings") if w not in warnings]
    return {"label": LABEL, "model": "tabulated-grid",
            "grid_representation": "one prediction artifact per grid node (representation 'grid', node in parameter_point)",
            "grid": {"parameters": [{"name": nm, "scale": sc} for nm, sc in zip(names, scales)],
                     "nodes_per_set": int(np.prod([len(a) for a in next(iter(grids.values()))[0].axes])),
                     "interpolation": "multilinear in the fit coordinates; no extrapolation"},
            "gate": {"predictions_gated": len(preds), "comparable": gate_ok, **({"notes": [
                {"field": field, "note": text, "predictions": n} for (field, text), n in sorted(gate_notes.items())]} if gate_notes else {})},
            "cross_section_uncertainty": {"mode": mode, "alternative_key": alt_key,
                                          "alternatives": [f["alternative"] for f in fits] if alt_key else None},
            "fits": fits, "envelope": envelope_out, "theory_spec_degenerate_directions": declared,
            "warnings": warnings, "carried_statuses": sorted(statuses),
            "note": ("predictions gated against the measurement before fitting; data covariance assembled from declared "
                     "components only; the best-fit position along a degenerate direction is not a measurement")}


# ------------------------------------------------------------------- covariances estimated from samples (UNC-1)
OP_SH = "fit-sellentin-heavens"
LINEAR_MODELS = ("constant", "line")
PARAMETER_ERRORS = ("exact", "dodelson-schneider", "percival")
_NOT_WITH_SAMPLES = ("datasets", "scale_nuisance", "bins", "fixed", "bounds", "scales", "multiplicative")


def _samples_input(doc: dict, n_samples, mean: str, shrinkage):
    """(y, S, replicas or None) of a --covariance-from-samples fit: S is "cov" (a sample covariance from n_samples
    replicas) or computed from "cov_samples" (the n_samples x n replicas; "cov_samples_mean": the known mean)."""
    from core.stats import sample_covariance as SC
    for k in _NOT_WITH_SAMPLES:
        if k in doc:
            raise CovFitInputError(f"--covariance-from-samples applies to the plain fit of y with one covariance; "
                                   f"{k!r} is not supported with it")
    if doc.get("model") == "tabulated-grid":
        raise CovFitInputError("--covariance-from-samples does not apply to a tabulated-grid fit")
    if isinstance(n_samples, bool) or not isinstance(n_samples, int) or n_samples < 2:
        raise CovFitInputError("--covariance-from-samples needs the number of replicas N >= 2")
    y = np.asarray(doc["y"], dtype=float)
    if y.ndim != 1 or not np.all(np.isfinite(y)):
        raise CovFitInputError("y must be a list of finite numbers")
    if ("cov_samples" in doc) == ("cov" in doc):
        raise CovFitInputError("give exactly one of cov (the covariance estimated from the replicas) and cov_samples "
                               "(the replicas themselves)")
    known = doc.get("cov_samples_mean")
    if "cov" in doc:
        if shrinkage:
            raise CovFitInputError("--shrinkage ledoit-wolf needs the replicas (cov_samples), not their covariance")
        if known is not None:
            raise CovFitInputError("cov_samples_mean goes with cov_samples")
        return y, np.asarray(doc["cov"], dtype=float), None
    xs = np.asarray(doc["cov_samples"], dtype=float)
    if xs.ndim != 2 or xs.shape[1] != len(y) or not np.all(np.isfinite(xs)):
        raise CovFitInputError("cov_samples must be a finite N x n array (one replica of the n measured values per row)")
    if xs.shape[0] != n_samples:
        raise CovFitInputError(f"cov_samples has {xs.shape[0]} replicas, --covariance-from-samples says {n_samples}")
    if (mean == "known") != (known is not None):
        raise CovFitInputError("--sample-mean known needs cov_samples_mean (the known mean of the replicas), and "
                               "cov_samples_mean needs --sample-mean known")
    if shrinkage:
        if mean == "known":
            raise CovFitInputError("--shrinkage ledoit-wolf centres the replicas on their sample mean: drop "
                                   "--sample-mean known")
        return y, None, xs
    try:
        return y, SC.sample_covariance(xs, known), xs
    except SC.SampleCovarianceError as exc:
        raise CovFitInputError(str(exc)) from None


def _fired(ctx: applicability.Context, cond: str, it: dict) -> None:
    """Raise the typed refusal when a refuse condition fired (the main handler finishes the ledger)."""
    if ctx.fired.get(cond) == "refuse":
        raise CovFitError(it.get("note") or cond, condition=cond)


def fit_from_samples(doc: dict, op: str, ctx: applicability.Context, n_samples: int, mean: str | None = None,
                     parameter_errors: str | None = None, shrinkage: str | None = None, allow_plugin: bool = False,
                     base_dir=None) -> dict:
    """The plain fit with a covariance estimated from n_samples replicas (spec Part B section 6.5 UNC-1). op "fit":
    Hartlap-corrected chi2 and parameter errors with the exact linear-Gaussian factor (or Dodelson-Schneider or
    Percival; the exact factor replaces an approximation outside its tolerance); chi2 routed to Sellentin-Heavens when
    N / p is small (the errors stay frequentist) or Hartlap is undefined (the errors are then the SH Bayesian
    curvature, with the exact frequentist errors in theta_errors_frequentist); op OP_SH: the Sellentin-Heavens
    likelihood, the same two kinds of errors; shrinkage "ledoit-wolf" (op fit): the shrinkage estimate, uncorrected."""
    from core.stats import sample_covariance as SC
    mean = mean or "estimated"
    if parameter_errors is not None and parameter_errors not in PARAMETER_ERRORS:
        raise CovFitInputError(f"--parameter-errors must be one of {', '.join(PARAMETER_ERRORS)}")
    if shrinkage is not None and parameter_errors is not None:
        raise CovFitInputError("no parameter-error factor applies to a shrinkage estimate: drop --parameter-errors")
    y, S, xs = _samples_input(doc, n_samples, mean, shrinkage)
    n = len(y)
    cons = doc.get("constraints")
    rows = np.atleast_2d(np.asarray(cons, dtype=float)) if cons else np.zeros((0, n))
    if rows.ndim != 2 or rows.shape[1] != n:
        raise CovFitInputError("each constraint row needs n entries")
    p = n - (int(np.linalg.matrix_rank(rows)) if rows.shape[0] else 0)
    nu = SC.degrees_of_freedom(n_samples, mean)
    model = doc.get("model", "constant")
    rec: dict = {"n_samples": n_samples, "mean": mean, "nu": nu, "dimension": p,
                 "covariance_from": "cov_samples" if xs is not None else "cov"}
    if xs is not None:
        which = SC.data_is_a_replica(y, xs)
        _fired(ctx, "data-not-a-replica", ctx.check("data-not-a-replica", which is None, evidence=which or "no"))
    else:
        ctx.check("data-not-a-replica", None)   # cov input: the replicas are not available to compare
    ctx.check("data-independent-of-samples",
              message="the data vector is not declared independent of the replicas: for a bootstrap of the observed "
                      "events the corrections cover only the finite number of replicas, not the error of the bootstrap "
                      "covariance itself; for the replicas' mean they do not hold")

    def run(cov):
        return fit(y, cov, model, doc.get("x"), cons, doc.get("start"), None, model_options=doc.get("model_options"),
                   allow_plugin=allow_plugin, base_dir=base_dir)
    if shrinkage == "ledoit-wolf":
        S, lam = SC.ledoit_wolf(xs)
        res = run(S)
        ctx.check("shrinkage-not-bias-corrected", False,
                  message="a Ledoit-Wolf shrinkage estimate is biased by construction and is not Wishart: chi2, its "
                          "p-value and the parameter errors carry no Hartlap or Sellentin-Heavens correction")
        rec.update(correction="ledoit-wolf", shrinkage_intensity=lam,
                   shrinkage_target="the sample variances with zero correlations (correlations times 1 - intensity)",
                   p_value_method="chi2 with dof (approximate: the shrinkage estimate is not Wishart)")
        res["sample_covariance"] = rec
        return res
    _fired(ctx, "samples-exceed-dimension",
           ctx.check("samples-exceed-dimension", nu >= p, evidence={"nu": nu, "p": p},
                     message=f"a covariance from {n_samples} replicas (nu = {nu}) is singular in p = {p} dimensions; "
                             "Ledoit-Wolf shrinkage (--shrinkage ledoit-wolf with cov_samples) is the separate option"))
    gauss = SC.gaussianity(xs) if xs is not None else None
    if gauss is not None:
        rec["gaussianity"] = gauss
    if gauss is not None and gauss["bonferroni_p"] is not None:
        ctx.check("samples-gaussian", gauss["bonferroni_p"],
                  message=f"the replicas' marginal skewness or kurtosis is not Gaussian (D'Agostino and "
                          f"Anscombe-Glynn tests, largest |Z| {gauss['max_abs_z']:.2f} over {gauss['tests']} tests): "
                          "the Wishart premise holds only approximately, so the correction is approximate")
    else:
        ctx.check("samples-gaussian", None)
    linear = True if model in LINEAR_MODELS else (None if model == "plugin" else False)
    ctx.check("model-linear-in-parameters", linear,
              message=f"model {model!r} is not linear in its parameters: the exact parameter-error factors and the "
                      "Hotelling p-value are the linear-Gaussian results, approximate here")
    # chi2 report: Hartlap, or Sellentin-Heavens (op OP_SH, or routed); the parameter errors are the exact frequentist
    # factor whenever it exists (or the requested approximation within its tolerance), never the SH curvature, except
    # in OP_SH and when Hartlap is undefined, where the SH curvature is reported as a Bayesian curvature and the exact
    # frequentist errors go beside it.
    report = "sellentin-heavens" if op == OP_SH else "hartlap"
    hartlap_ok = op != OP_SH
    if op != OP_SH:
        ctx.check("hartlap-defined", nu > p + 1, evidence={"nu": nu, "p": p},
                  message=f"the Hartlap factor needs nu > p + 1 (nu = {nu}, p = {p}): chi2 is reported with the "
                          "Sellentin-Heavens likelihood and the errors as its Bayesian curvature, with the exact "
                          "frequentist errors beside them where they exist")
        if ctx.fired.get("hartlap-defined") == "route":
            report, hartlap_ok = "sellentin-heavens", False
        else:
            ctx.check("hartlap-samples-sufficient", n_samples / p,
                      message=f"N / p = {n_samples / p:.3g}: the Hartlap-corrected chi2 is far from chi2-distributed; "
                              "chi2 is reported with the Sellentin-Heavens likelihood (the parameter errors keep the "
                              "exact frequentist factor)")
            if ctx.fired.get("hartlap-samples-sufficient") == "route":
                report = "sellentin-heavens"
    res = run(S)
    info = res["covariance"]
    dof = int(res["dof"])
    n_theta = int(info["rank_in_subspace"]) - dof   # parameters seen by the data
    chi2_u = float(res["chi2"])
    errs_u = np.asarray(res["theta_errors"], dtype=float)
    try:
        exact_u = SC.exact_factor_vs_uncorrected(n_samples, p, n_theta, mean)
    except SC.SampleCovarianceError:
        exact_u = None   # nu - 1 <= p - n_theta: no finite frequentist variance
    pe = parameter_errors or "exact"
    if hartlap_ok and pe != "exact":
        approx_fn = SC.dodelson_schneider_factor if pe == "dodelson-schneider" else SC.percival_m1
        exact_fn = SC.exact_factor_vs_true if pe == "dodelson-schneider" else SC.exact_factor_vs_hartlap
        try:
            dev = abs(approx_fn(n_samples, p, n_theta, mean) / exact_fn(n_samples, p, n_theta, mean) - 1.0)
        except SC.SampleCovarianceError:
            dev = math.inf   # N <= p + 4: the approximation is not defined
        off = "undefined (N <= p + 4)" if math.isinf(dev) else f"{dev:.0%} off the exact factor"
        ctx.check("parameter-error-approximation", dev,
                  message=f"{pe} is {off} at N = {n_samples}, p = {p}, n_theta = {n_theta}: the parameter errors use "
                          "the exact linear-Gaussian factor instead")
        if ctx.fired.get("parameter-error-approximation") == "warn":
            pe = "exact"
    res["theta_errors_uncorrected"] = errs_u.tolist()
    res["chi2_uncorrected"] = chi2_u
    p_value = SC.hotelling_sf(chi2_u, dof, nu) if dof > 0 else None
    rec.update(n_theta=n_theta, p_value_method=(
        "Hotelling T^2 of the uncorrected chi2 in d = dof dimensions: chi2 (nu - d + 1) / (nu d) ~ F(d, nu - d + 1) "
        "(exact for a model linear in its parameters, a data vector independent of the replicas and Gaussian "
        "replicas)"))
    exact_rec = {"method": "exact", "frequentist": True, "variance_factor_on_uncorrected": exact_u,
                 "multiplies": "the parameter covariance of the chi2 fit with the uncorrected S, (X^T S^-1 X)^-1: "
                               "(nu - 1) nu / [(nu - p + n_theta - 1)(nu - p + n_theta)] (linear Gaussian model)"}
    if hartlap_ok:
        h = SC.hartlap_factor(n_samples, p, mean)
        exact_h = SC.exact_factor_vs_hartlap(n_samples, p, n_theta, mean)
        pe_rec = {"method": pe, "frequentist": True,
                  "exact_factor_vs_true_fisher": SC.exact_factor_vs_true(n_samples, p, n_theta, mean),
                  "exact_factor_vs_hartlap": exact_h}
        if parameter_errors not in (None, pe):
            pe_rec["requested"] = parameter_errors
        if pe == "exact":
            total = exact_h
            pe_rec["multiplies"] = "the Hartlap-corrected parameter covariance (X^T h S^-1 X)^-1"
        elif pe == "percival":
            total = SC.percival_m1(n_samples, p, n_theta, mean)
            pe_rec.update(percival_m1=total, multiplies="the Hartlap-corrected parameter covariance (X^T h S^-1 X)^-1")
        else:
            ds = SC.dodelson_schneider_factor(n_samples, p, n_theta, mean)
            unbiased = SC.unbiased_fisher_inverse_factor(n_samples, p, n_theta, mean)
            total = ds * unbiased
            pe_rec.update(dodelson_schneider=ds, multiplies=(
                "F^-1 with the true covariance, estimated without bias by the Hartlap-corrected parameter covariance "
                f"times (nu - p - 1) / (nu - p + n_theta) = {unbiased:.6g}"))
        pe_rec.update(variance_factor_on_hartlap=total, error_factor_on_hartlap=math.sqrt(total),
                      variance_factor_on_uncorrected=total / h)
        res["theta_errors"] = (errs_u * math.sqrt(total / h)).tolist()
        rec["parameter_errors"] = pe_rec
    if report == "hartlap":
        res["chi2"] = h * chi2_u
        rec.update(correction="hartlap", hartlap_factor=h,
                   chi2_note="chi2 is the Hartlap-corrected h chi2_uncorrected: unbiased in mean, not chi2-distributed")
    else:
        res["sellentin_heavens_deviance"] = SC.sellentin_heavens_deviance(chi2_u, nu)
        rec.update(correction="sellentin-heavens",
                   chi2_note="chi2 is r^T S^-1 r with the uncorrected S; -2 ln L = (nu + 1) ln(1 + chi2 / nu) + const")
        if hartlap_ok:
            rec["parameter_errors"]["note"] = ("frequentist parameter errors with the exact factor; the "
                                               "Sellentin-Heavens likelihood is used for chi2 only")
    if not hartlap_ok:
        scale = (nu + chi2_u) / (nu + 1.0)
        res["theta_errors"] = (errs_u * math.sqrt(scale)).tolist()
        res["theta_errors_frequentist"] = None if exact_u is None else (errs_u * math.sqrt(exact_u)).tolist()
        rec["parameter_errors"] = {
            "method": "sellentin-heavens posterior curvature", "frequentist": False,
            "variance_factor_on_uncorrected": scale,
            "multiplies": "the parameter covariance of the chi2 fit with the uncorrected S (curvature of "
                          "(nu + 1) ln(1 + chi2 / nu) at its minimum)",
            "note": ("theta_errors are the Bayesian curvature of the Sellentin-Heavens posterior, not frequentist "
                     "errors: an interval theta +- theta_errors undercovers when N / p is small; "
                     "theta_errors_frequentist are the exact linear-Gaussian frequentist errors"
                     + ("" if exact_u is not None else " (none here: nu - 1 <= p - n_theta)")),
            "frequentist_errors": exact_rec}
    res["p_value"] = p_value
    # the single-start warning judges the reported p-value (the Hotelling value), not fit()'s chi2 p-value with the
    # uncorrected sample covariance (R7b step-8 re-review N2)
    warns = [w for w in res.pop("warnings", []) if not w.startswith(f"the {model} model was fitted from one start")]
    trap = _single_start_warning(model, p_value)
    if trap:
        warns.append(trap)
    if warns:
        res["warnings"] = warns
    res["sample_covariance"] = rec
    return res


ENTRY = "skills/hep-statistics/scripts/covariance_fit.py"  # key of the declarations in the applicability table


def _condition_numbers(out: dict) -> list[float]:
    """Condition numbers of the fitted covariances (plain fit, each dataset, each grid alternative)."""
    infos = [out.get("covariance")] + [d.get("covariance") for d in out.get("datasets") or [] if isinstance(d, dict)] \
        + [f.get("covariance") for f in out.get("fits") or [] if isinstance(f, dict)]
    return [float(i["condition_number"]) for i in infos if isinstance(i, dict)
            and isinstance(i.get("condition_number"), (int, float))]


def _ledger_ok(ctx: applicability.Context, out: dict) -> None:
    conds = _condition_numbers(out)
    ctx.check("covariance-nonsingular", True, evidence={"checked_covariances": len(conds)})
    stalled = [f for f in out.get("fits") or [] if not f.get("converged", True)]
    ctx.check("fit-converged", True)
    if "fits" in out:
        ctx.check("grid-minimum-inside", True)
        ctx.check("grid-optimizer-converged", not stalled, evidence={"stalled": len(stalled)})
    bmin = out.get("boundary_minimum")
    if isinstance(bmin, dict):   # a valid boundary minimum: ledger item, listed in the summary (R7b)
        ctx.guard_item(boundary_ledger_item([f"theta[{i}]" for i in bmin["parameters"]], {bmin["regime"]: 1},
                                            note="parameters on their bounds where the first- and second-order "
                                                 "Karush-Kuhn-Tucker conditions hold (a valid boundary minimum): "
                                                 "their Hessian errors are not reported (null); use a profile or "
                                                 "toy-calibrated interval"))
    if conds:
        ctx.check("covariance-conditioning", max(conds),
                  message=f"the largest covariance condition number is {max(conds):.3g}: chi2 and the parameter "
                          "errors depend on poorly determined directions; check the covariance model")
    modes = [out.get("multiplicative_mode")] + [d.get("multiplicative_mode") for d in out.get("datasets") or []
                                                if isinstance(d, dict)]
    if any(m is not None for m in modes):
        ctx.check("multiplicative-mode-not-data", "data" not in modes,
                  message="multiplicative.mode data scales the normalization uncertainty with the measured values: "
                          "the fit is biased low (the Peelle effect); use nuisance, model or t0")


def main(argv=None) -> int:
    _PLUGIN_USED.clear()  # extension_components names only the plugins of this run, also when main() is called again
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("fit")
    p.add_argument("--input", required=True)
    p.add_argument("--allow-plugin", action="store_true",
                   help="run a plugin model (a Python file named in the input, relative to the input's folder); it "
                        "runs with your permissions")
    applicability.add_argument(p)
    p.add_argument("--covariance-from-samples", type=int, metavar="N", default=None,
                   help="cov (or cov_samples) was estimated from N replicas independent of y (or a bootstrap of the observed "
                        "events: only the finite number of replicas is covered): Hartlap-corrected chi2 "
                        "and frequentist parameter errors; chi2 routed to Sellentin-Heavens where Hartlap does not hold (UNC-1)")
    p.add_argument("--sample-mean", choices=("estimated", "known"), default=None,
                   help="the replicas' covariance is about their sample mean (default, nu = N - 1) or a known mean "
                        "(nu = N)")
    p.add_argument("--parameter-errors", choices=PARAMETER_ERRORS, default=None,
                   help="parameter-error factor with Hartlap: exact (default, linear Gaussian), dodelson-schneider or "
                        "percival")
    p.add_argument("--shrinkage", choices=("ledoit-wolf",), default=None,
                   help="Ledoit-Wolf shrinkage of cov_samples instead of the sample covariance (no Hartlap factor)")
    sh = sub.add_parser(OP_SH, help="fit with the Sellentin-Heavens likelihood for a covariance from N replicas")
    sh.add_argument("--input", required=True)
    sh.add_argument("--covariance-from-samples", type=int, metavar="N", required=True)
    sh.add_argument("--sample-mean", choices=("estimated", "known"), default=None)
    sh.add_argument("--allow-plugin", action="store_true", help="run a plugin model named in the input")
    applicability.add_argument(sh)
    bs = sub.add_parser("break-scan", help="break position of a broken power law with a toy-calibrated interval")
    bs.add_argument("--input", required=True)
    bs.add_argument("--toys", type=int, default=200)
    bs.add_argument("--seed", type=int, default=1)
    bs.add_argument("--cl", type=float, default=0.6827)
    a = ap.parse_args(argv)
    if np is None:
        print(json.dumps({"status": "rejected", "error": "NumPy and SciPy are required"}))
        return 2
    try:
        doc = json.loads(Path(a.input).read_text())
        if not isinstance(doc, dict):
            raise ValueError(f"the input must be a JSON object, got {type(doc).__name__}")
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": f"cannot read {a.input}: {exc}"}))
        return 2
    ctx = None
    samples = getattr(a, "covariance_from_samples", None)
    if a.command == "fit" and samples is None and (a.sample_mean or a.parameter_errors or a.shrinkage):
        print(json.dumps({"status": "rejected", "error": "--sample-mean, --parameter-errors and --shrinkage need "
                                                         "--covariance-from-samples N"}))
        return 2
    if a.command in ("fit", OP_SH):
        try:
            ctx = applicability.Context(applicability.load(ENTRY, a.command),
                                        applicability.read_options(a.applicability, CovFitInputError),
                                        error=CovFitInputError)
        except applicability.DeclarationMissing as exc:
            print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
            return 3
        except CovFitInputError as exc:
            print(json.dumps({"status": "rejected", "error": str(exc)}))
            return 2
    try:
        if a.command == "break-scan":
            out = break_scan(doc, a.toys, a.seed, a.cl)
        elif samples is not None:
            out = fit_from_samples(doc, a.command, ctx, samples, a.sample_mean, getattr(a, "parameter_errors", None),
                                   getattr(a, "shrinkage", None), a.allow_plugin, Path(a.input).resolve().parent)
        elif doc.get("model") == "tabulated-grid":
            out = grid_fit(doc, Path(a.input).resolve().parent)
        elif any(k in doc for k in ("datasets", "scale_nuisance", "bins", "fixed", "bounds", "scales")):
            out = fit_datasets(doc, a.allow_plugin, Path(a.input).resolve().parent)
        else:
            out = fit(doc["y"], doc["cov"], doc.get("model", "constant"), doc.get("x"), doc.get("constraints"),
                      doc.get("start"), doc.get("multiplicative"), model_options=doc.get("model_options"),
                      allow_plugin=a.allow_plugin, base_dir=Path(a.input).resolve().parent,
                      multistart=_multistart_flag(doc))   # the plain form takes no bounds: always one start
    except KeyError as exc:
        print(json.dumps({"status": "rejected", "error": f"missing {exc}"}))
        return 2
    except (CovFitInputError, _deg.ScanInputError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    except CovFitIncomplete as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc), "missing": exc.missing}, indent=1))
        return 3
    except CovFitPluginError as exc:
        print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc)}))
        return 1
    except CovFitError as exc:
        out = {"label": LABEL, "status": "refused", "error": str(exc)}
        if ctx is not None:
            if exc.condition is not None:  # a refusal of a declared condition (typed, CovFitError.condition)
                ctx.check(exc.condition, False, message=str(exc))
            out = ctx.finish(out, "refused")
        print(json.dumps(out))
        return 1
    except (TypeError, ValueError, AttributeError) as exc:     # a field of the wrong JSON type
        print(json.dumps({"status": "rejected", "error": f"bad input: {type(exc).__name__}: {exc}"}))
        return 2
    # a grid fit whose optimizer stopped before converging is a failed fit, not a result (F-01); the other models
    # refuse non-convergence earlier through the EDM check of _verdict
    stalled = [f for f in out.get("fits") or [] if not f.get("converged", True)]
    if ctx is not None:
        _ledger_ok(ctx, out)
    if stalled:
        out["status"] = "failed"
        out["reason"] = ("the grid fit did not converge: " + "; ".join(
            f"cross-section set {f.get('alternative')!r}: {f.get('optimizer_message')}" for f in stalled))
        if ctx is not None:
            out = ctx.finish(out, "failed")
        _plugin_components(out)
        print(json.dumps(out, indent=1))
        return 1
    out["status"] = "ok"
    if ctx is not None:
        out = ctx.finish(out)
    _plugin_components(out)
    print(json.dumps(out, indent=1))
    return 0


def _plugin_components(out: dict) -> None:
    """The additive extension_components record of the --allow-plugin models this run used (R8): a user model
    component of the registry, unlabeled in phase 2 (the existing --allow-plugin behaviour is unchanged)."""
    if _PLUGIN_USED:
        from core.provider.extensions import legacy_plugin_record
        out["extension_components"] = [legacy_plugin_record("model", path, fn) for path, fn in _PLUGIN_USED]



# ------------------------------------------------------------------------------- model-spec/1 adapter (R1b)
MODEL_SPEC_ID = "covariance-fit"
MODEL_SPEC_MODELS = ("constant", "line", "exponential-normalized", "broken-power-law", "smoothly-broken-power-law",
                     "plugin")
# parameter names as in the builtin gaussian-chi2 families; a table with these names may list them in any order, one
# with other names is read in this order (a plugin's own order for a plugin)
MODEL_SPEC_NAMES = {"constant": ("c",), "line": ("a", "b"),
                    "broken-power-law": ("log_a", "gamma1", "gamma2", "log_xb"),
                    "smoothly-broken-power-law": ("log_a", "gamma1", "gamma2", "log_xb")}


def _model_spec_factory(doc, *, blocks, allow_plugin=False, base_dir=None):
    """model-spec adapter of fit()'s plain chi2 (no multiplicative mode): -ln L = m2ll / 2 with fit()'s own pieces
    (model_fn, subspace), so the value is the tool's. The tool's model and options come from
    metadata.provenance.covariance_fit_model and .model_options, the declared constraint rows from
    .constraints; the data blocks are x, y and cov. tabulated-grid (grid_fit) is refused."""
    from core.stats.model_spec import Binding, ModelSpecError, Toy
    prov = ((doc.get("metadata") or {}).get("provenance") or {})
    name = prov.get("covariance_fit_model")
    if name not in MODEL_SPEC_MODELS:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: metadata.provenance.covariance_fit_model must be one of {MODEL_SPEC_MODELS}")
    for k in ("x", "y", "cov"):
        if k not in blocks:
            raise ModelSpecError(f"{MODEL_SPEC_ID}: data block {k} is missing")
    n = len(blocks["y"])
    x = np.asarray(blocks["x"], dtype=float)
    if name == "plugin" and x.size == 2 * n:
        x = x.reshape(n, 2)
    try:
        f, npar = model_fn(name, x, prov.get("model_options"), allow_plugin, base_dir)
        cov = np.asarray(blocks["cov"], dtype=float).reshape(n, n)
        q, _ = subspace(cov, prov.get("constraints"))
    except CovFitError as exc:
        raise ModelSpecError(f"{MODEL_SPEC_ID}: {exc}") from exc
    cr = q.T @ cov @ q

    def nll(th, b):
        y = np.asarray(b["y"], dtype=float)
        r = q.T @ (y - f(np.asarray(th, dtype=float)))
        return 0.5 * float(r @ np.linalg.solve(cr, r))

    def magnitude(th, b):
        y = np.asarray(b["y"], dtype=float)
        r = q.T @ (y - f(np.asarray(th, dtype=float)))
        return 0.5 * float(np.sum(np.abs(r * np.linalg.solve(cr, r))))

    def generator(kind, th, aux_obs):
        chol = np.linalg.cholesky(cov)
        pred = f(np.asarray(th, dtype=float))

        def generate(rng, index):
            return Toy({"y": (pred + chol @ rng.standard_normal(n)).tolist()}, (), tuple(th))
        return generate

    if npar != len(doc.get("parameters") or []):
        raise ModelSpecError(f"{MODEL_SPEC_ID}: model {name} has {npar} parameters, the table lists "
                             f"{len(doc.get('parameters') or [])}")
    flat_shapes = {"x": list(x.shape), "y": [n], "cov": [n, n]}
    return Binding(nll, dict(blocks), flat_shapes, magnitude, generator, None, ("plug-in",), "numpy-pcg64", None,
                   {"tool": "covariance_fit.py fit (plain chi2)", "model": name}, MODEL_SPEC_NAMES.get(name)), None


def register_model_spec_adapter() -> None:
    """Register the covariance-fit adapter (model-spec/1); idempotent."""
    from core.stats.model_spec import register_adapter
    register_adapter(MODEL_SPEC_ID, _model_spec_factory)


register_model_spec_adapter()

if __name__ == "__main__":
    sys.exit(main())
