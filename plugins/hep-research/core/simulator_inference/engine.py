#!/usr/bin/env python3
"""The simulator-inference engine behind its final interface (hep-statistics R3a; moved here from core/simcal in R3b,
Part B section 4 R3; core/simcal/engine.py is a compatibility alias of this module).

The domain-independent components of simulator parameter calibration, reached through this one module: the Sobol
design (`design`), the emulator with its error V_emu (`emulator`), the joint likelihood V_G = V_data + V_MC + V_emu +
V_learn (`likelihood`), the multistart fit with the section 7.3 iteration and the gates G1, G2, G6, G7 (`fit`),
closure G8 (`closure`) and partial pooling (`pooling`). `engine.fit` is the module `core.simcal.fit` itself
(imported on first use, PEP 562), so the simcal scripts and any second client share one implementation.

Response models (moved verbatim from propagation_fit.py, which keeps thin subclasses with its own messages and
records): a response model replaces an expensive simulator `simulate(t) -> {target name: channels x bins array}` on a
box in its coordinates t, for targets that carry `name`, `y`, `sigma` (per bin) and `cov` (bins x bins).
  TensorChebyshevResponse       tensor Chebyshev interpolation on nodes^d Chebyshev points (1 to 3 coordinates)
  TotalDegreeChebyshevResponse  total-degree Chebyshev least squares on a scrambled Sobol design (1 to 6 coordinates,
                                at least twice as many points as terms), or on a given design table (`from_table`)
  DirectResponse                no approximation: the simulator itself (for a simulator that already is a validated
                                emulator, whose error the caller adds to the data covariance)
A component that is positive at every design point is modelled in ln. `validate` evaluates the simulator at random
points of the box and keeps the largest absolute error per bin; `chol_with_error` adds it to each target covariance as
an uncorrelated component (P10): the emulator error enters the likelihood, the emulator is never treated as exact.
`quadratic_features`, `quadratic_parts` and `quadratic_edm` are the full quadratic regression of the response-surface
optimizer (F1C rule F1C-R7). RESPONSE_MODELS lists every response model with the way its error enters the likelihood.
An emulator served as a provider (EMULATOR_PROVIDERS, EMULATOR_ERROR_SOURCES; hep-statistics DOM-4) adds its error to
the data covariance through `prediction_error_covariance` (its own numerical uncertainty components) or
`accuracy_bound_covariance` (fraction x sigma_data under a declared accuracy rule); CLIENTS lists the engine's clients.
`closure_study` runs the closure test G8 (the `closure` component) for any client that gives its pseudo-data generator
and its fit (hep-statistics R3b: propagation_fit.py's engine_closure is the first non-simcal client).

Command line (one operation, `check`): fits the total-degree model to a design table, predicts a held-out table and
reports the largest error over sigma and the error component to add to the data covariance.
  python3 core/simulator_inference/engine.py check --input table.json [--applicability FILE]
Input JSON: {"box": {"lo": [...], "hi": [...]}, "degree": p, "sigma": [per bin],
             "design": [{"t": [...], "y": [...]}, ...], "held_out": [{"t": [...], "y": [...]}, ...]}
Applicability (contracts/tool_contracts/simcal_engine.json, through core/stats/applicability_table.json):
design-size (reject below twice the term count), held-out-points (reject without held-out points), inside-box
(reject a point outside the box), held-out-fraction (warn below 0.2 of all points), response-within-tolerance
(refuse above 0.02 sigma, overridable); printed as "assumption_ledger"; --applicability FILE gives overrides.
Exit codes: 0 ok; 1 refused (above tolerance); 2 rejected input (or NumPy missing); 3 incomplete (the declaration is
missing, a programming error). Output is labeled [General method]. Needs NumPy (not for --help).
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

import argparse
import importlib
import json
import sys
import warnings
from dataclasses import dataclass
from itertools import product
from pathlib import Path

try:  # --help works without NumPy; the response models and main() need it
    import numpy as np
except ImportError:
    np = None  # type: ignore[assignment]  # optional dependency: None marks it absent

if __package__ in (None, ""):  # run as a script: put the plugin root on sys.path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

ENTRY = "core/simulator_inference/engine.py"   # key of the declarations in the applicability table
LABEL = "[General method]"
COMPONENTS = ("design", "emulator", "likelihood", "fit", "closure", "pooling")
HELD_OUT_MIN_FRACTION = 0.2       # as the emulator-pbar accuracy rule (P2-R5): n_held_out >= 0.2 n_total

# Every response model of the engine and how its error enters the likelihood (Part B section 4 R3 response-model list)
RESPONSE_MODELS = {
    "kriging": {"where": "core.simcal.emulator.Surrogate",
                "error_entry": "predict() returns V_emu; likelihood.py adds it to V_G (V_data + V_MC + V_emu + V_learn)"},
    "tensor-chebyshev": {"where": "core.simulator_inference.engine.TensorChebyshevResponse",
                         "error_entry": "largest |error| per bin at random validation points, added as an uncorrelated "
                                        "covariance component (chol_with_error, P10)"},
    "total-degree-chebyshev": {"where": "core.simulator_inference.engine.TotalDegreeChebyshevResponse",
                               "error_entry": "as tensor-chebyshev (validation points or a held-out table)"},
    "direct": {"where": "core.simulator_inference.engine.DirectResponse",
               "error_entry": "none here: the simulator is evaluated; a simulator that is itself an emulator carries its "
                              "declared error into the data covariance outside the engine (P10)"},
    "quadratic-response-surface": {"where": "core.simulator_inference.engine.quadratic_features, quadratic_parts, quadratic_edm",
                                   "error_entry": "white noise sigma per point in the regression; accepted only under "
                                                  "the F1C campaign verdict (rule F1C-R7: positive definite, minimum "
                                                  "within 0.055 Mahalanobis sigma, EDM below threshold with a standard "
                                                  "error below half of it, direct checks below their 99% chi2 "
                                                  "quantile), else not used"},
    "emulator-pbar": {"where": "the cr-propagation adapter's emulator_pbar_model.py (a provider, response kind direct)",
                      "error_entry": "declared accuracy ACCURACY_RULE (|emulator - direct| <= 0.1 sigma_data at every "
                                     "held-out point, held out >= 0.2 of the design); the caller adds the declared error "
                                     "to the data covariance; refused by its provider when the rule fails"},
}

# How an emulator's error enters the likelihood when the emulator is served as a provider (hep-statistics DOM-4): the
# source a client names (propagation_fit.py emulator_error.from) and the providers that are emulators, with the source
# each one supports. "datasets" is the caller's statement that the dataset covariance already holds the error (as in
# the C2UF emulator study); it is recorded, not checked.
EMULATOR_ERROR_SOURCES = {
    "provider": "the provider's uncertainty components of kind numerical, read at the start point: a fully correlated "
                "component adds the outer product of its values, an uncorrelated one their squares on the diagonal "
                "(prediction_error_covariance)",
    "accuracy-bound": "an uncorrelated component fraction x sigma_data per bin, for an emulator whose error is bounded "
                      "by a declared accuracy rule (accuracy_bound_covariance): an approximation that uses a maximum "
                      "bound as an uncorrelated 1-sigma error",
    "datasets": "the dataset covariance given by the caller already holds the emulator error (stated, not checked)",
}
EMULATOR_PROVIDERS = {
    "emulator": {"where": "the cr-propagation adapter's emulator_provider.py (Gaussian-process emulator of USINE B/C)",
                 "sources": ("provider", "datasets"),
                 "note": "returns its error as numerical uncertainty components (one fully correlated per principal "
                         "component, one uncorrelated for the dropped components)"},
    "emulator-pbar": {"where": "the cr-propagation adapter's emulator_pbar_provider.py (local quadratic-plus-Jacobian "
                               "emulator)",
                      "sources": ("accuracy-bound", "datasets"), "fraction": 0.1,
                      "note": "returns no uncertainty; its ACCURACY_RULE bounds only the background part, by a "
                              "maximum of 0.1 sigma_data per bin at every held-out point (its dark-matter part is "
                              "bounded by 5% relative, and an observable with sigma_data null, the pbar flux, is not "
                              "judged); accuracy-bound with fraction 0.1 uses that maximum bound as an uncorrelated "
                              "1-sigma error, an approximation that covers neither the dark-matter part nor an "
                              "unjudged observable"},
}
# The clients of the engine and what each uses (Part B section 4 R3; DOM-4 connects propagation_fit.py)
CLIENTS = {
    "simcal": {"where": "the hep-statistics simcal_*.py scripts", "uses": COMPONENTS},
    "propagation_fit": {"where": "the hep-statistics propagation_fit.py script",
                        "uses": ("TensorChebyshevResponse", "TotalDegreeChebyshevResponse", "DirectResponse",
                                 "quadratic_features", "quadratic_parts", "quadratic_edm",
                                 "prediction_error_covariance", "accuracy_bound_covariance", "EMULATOR_PROVIDERS",
                                 "closure_study"),
                        "verdicts": "the noise-aware newton_fit verdict (optimizer.noise) and the F1C campaign "
                                    "verdict (whitened coordinates, verdict_iterations, damped Newton trials, "
                                    "response_surface through quadratic_*) stay in propagation_fit.py until R7c "
                                    "generalizes them into core/stats/fit_diagnostics.py"},
}


def __getattr__(name):
    """engine.<component>: the core.simcal module of that component, imported on first use (PEP 562)."""
    if name in COMPONENTS:
        mod = importlib.import_module(f"core.simcal.{name}")
        globals()[name] = mod
        return mod
    raise AttributeError(f"module 'core.simulator_inference.engine' has no attribute {name!r}")


def __dir__():
    return sorted(list(globals()) + list(COMPONENTS))


class EngineError(ValueError):
    """A response model that cannot be built as asked (code: response-model-dimension, response-model-design-size,
    response-model-input), an emulator error that cannot be read (emulator-error-input) or a closure study that
    cannot be run as asked (closure-input)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Target:
    """A target of the response model: observed values y, per-bin sigma, covariance cov (bins x bins)."""
    name: str
    y: object
    sigma: object
    cov: object


# --------------------------------------------------------------------------- quadratic response surface (F1C-R7)
def quadratic_features(U):
    """Rows (1, u_i, u_i u_j for i <= j) of a full quadratic in u."""
    U = np.atleast_2d(np.asarray(U, dtype=float))
    n = U.shape[1]
    cols = [np.ones(len(U))] + [U[:, i] for i in range(n)]
    cols += [U[:, i] * U[:, j] for i in range(n) for j in range(i, n)]
    return np.column_stack(cols)


def quadratic_parts(beta, n):
    """(b, A) of q(u) = c + b.u + u^T A u / 2 from the coefficients of quadratic_features."""
    b = np.asarray(beta[1:1 + n], dtype=float)
    A = np.zeros((n, n))
    k = 1 + n
    for i in range(n):
        for j in range(i, n):
            if i == j:
                A[i, i] = 2 * beta[k]
            else:
                A[i, j] = A[j, i] = beta[k]
            k += 1
    return b, A


def quadratic_edm(beta, n):
    """EDM on -ln L of the regression of -2 ln L at u = 0: g = b/2, H = A/2, EDM = g^T H^-1 g / 2 = b^T A^-1 b / 4."""
    b, A = quadratic_parts(beta, n)
    return float(b @ np.linalg.solve(A, b) / 4.0)


# --------------------------------------------------------------------------- emulator error (DOM-4)
def prediction_error_covariance(uncertainties, bins: int) -> tuple:
    """(bins x bins covariance, component names) of the numerical uncertainty components of one prediction: a
    fully-correlated component adds outer(v, v), an uncorrelated one diag(v^2). Components of another kind are not
    the emulator's error and are skipped. EngineError (code emulator-error-input) on a component with the wrong length,
    a non-finite value or another correlation."""
    cov, names = np.zeros((bins, bins)), []
    for comp in uncertainties or []:
        if not isinstance(comp, dict) or comp.get("kind") != "numerical":
            continue
        name = str(comp.get("name"))
        values = comp.get("values")
        if not isinstance(values, list) or len(values) != bins:
            raise EngineError("emulator-error-input", f"uncertainty component {name}: {bins} values are required")
        v = np.asarray(values, dtype=float)
        if not np.all(np.isfinite(v)):
            raise EngineError("emulator-error-input", f"uncertainty component {name}: values must be finite")
        if comp.get("correlation") == "fully-correlated":
            cov += np.outer(v, v)
        elif comp.get("correlation") == "uncorrelated":
            cov += np.diag(v ** 2)
        else:
            raise EngineError("emulator-error-input", f"uncertainty component {name}: correlation must be "
                              "fully-correlated or uncorrelated")
        names.append(name)
    return cov, names


def accuracy_bound_covariance(sigma, fraction: float):
    """diag((fraction x sigma)^2): the error of an emulator bounded by fraction x sigma_data per bin, uncorrelated."""
    fraction = float(fraction)
    if not (np.isfinite(fraction) and 0.0 < fraction <= 1.0):
        raise EngineError("emulator-error-input", f"the accuracy fraction must be in (0, 1], got {fraction}")
    s = np.asarray(sigma, dtype=float)
    return np.diag((fraction * s) ** 2)


# --------------------------------------------------------------------------- closure G8 for any client (R3b)
BOUNDARY_INDEX_OFFSET = 10 ** 6   # toy indices of the boundary point's seed stream start here (interior: from 0)
CLOSURE_LEVELS = ("standard", "full")


def closure_seeds(seed: int, offset: int):
    """The seed stream toy_seed(seed, offset + i), i = 0, 1, ... of one injection point (independent of chunking)."""
    from core.stats.toy_ensemble import toy_seed
    i = 0
    while i < BOUNDARY_INDEX_OFFSET:
        yield toy_seed(int(seed), offset + i)
        i += 1


def _ensemble_counts(run: dict, names: list, reasons: dict | None = None) -> dict:
    """The counts of one injection point's ensemble: completed, converged and not converged pseudo-data sets (with
    the count per reason the client gave, "unrecorded" when it gave none), the seeds drawn, the interval toys, and per
    parameter the covered counts at 68% and 95% and the sums of the error and of its square over the converged sets
    (additive, so the bias and its standard error follow from them)."""
    err = np.asarray(run["errors"], dtype=float).reshape(-1, len(names))
    c68 = np.asarray(run["cover68"], dtype=bool).reshape(-1, len(names))
    c95 = np.asarray(run["cover95"], dtype=bool).reshape(-1, len(names))
    return {"completed": int(run["n_completed"]), "converged": int(len(err)), "not_converged": int(run["X"]),
            "not_converged_reasons": dict(sorted((reasons or {}).items())),
            "seeds_used": len(run["seeds_used"]), "interval_toys": run["interval_toys"],
            "cover68": {n: int(c68[:, i].sum()) for i, n in enumerate(names)},
            "cover95": {n: int(c95[:, i].sum()) for i, n in enumerate(names)},
            "error_sum": {n: float(err[:, i].sum()) for i, n in enumerate(names)},
            "error_sum_sq": {n: float((err[:, i] ** 2).sum()) for i, n in enumerate(names)}}


def closure_study(make_pseudo, fit_and_cover, names, sigma_design, bounds, center, seed: int,
                  level: str = "standard", which: int = 0) -> dict:
    """The closure test G8 (core.simcal.closure, Part B of the simcal task section 8.4) for a client of the engine.

    make_pseudo(point, seed) -> pseudo-data at the injected point (truth); fit_and_cover(point, pseudo, seed) ->
    (converged, error = estimate - truth per parameter, cover68 and cover95 per parameter, interval toys {n, X},
    basin_ok[, reason]); the optional seventh entry, the reason a fit did not converge, is counted per ensemble
    (not_converged_reasons; "unrecorded" without it). The injection points come from closure.injection_points (an interior point >= 2 sigma_design from every
    bound, a boundary point 0.5 sigma_design inside the lower bound of parameter `which`); each point is an estimation
    ensemble of N_c = closure.n_c(d, level) converged pseudo-data sets with replacement (closure.run_point, the ratio
    test on the non-converged ones), on the seed streams toy_seed(seed, i) (interior) and toy_seed(seed, 10^6 + i)
    (boundary); closure.g8 decides (Holm over bias and undercoverage, alpha 0.05). Returns the G8 record with the
    points, N_c and the counts of each ensemble. EngineError (closure-input) on a wrong level, length or bound."""
    if level not in CLOSURE_LEVELS:
        raise EngineError("closure-input", f"level must be one of {list(CLOSURE_LEVELS)}, got {level!r}")
    names = [str(n) for n in names]
    d = len(names)
    sig = np.asarray(sigma_design, dtype=float)
    c = np.asarray(center, dtype=float)
    if d == 0 or sig.shape != (d,) or c.shape != (d,) or len(bounds) != d:
        raise EngineError("closure-input", "names, sigma_design, center and bounds need one entry per parameter")
    if not (np.all(np.isfinite(sig)) and np.all(sig > 0)):
        raise EngineError("closure-input", "sigma_design must be positive and finite")
    if not 0 <= int(which) < d:
        raise EngineError("closure-input", f"which must index a parameter (0 to {d - 1})")
    C, F = __getattr__("closure"), __getattr__("fit")
    try:
        interior, boundary = C.injection_points(None, [tuple(b) for b in bounds], sig, c, int(which))
    except F.FitError as exc:
        raise EngineError("closure-input", str(exc)) from None
    tol = 1e-12 * np.maximum(1.0, np.abs(interior))
    if not all(lo + 2 * s - t <= x <= hi - 2 * s + t for x, s, t, (lo, hi) in zip(interior, sig, tol, bounds)):
        raise EngineError("closure-input", "no interior injection point 2 sigma_design inside every bound: a bounded "
                          "parameter spans less than 4 sigma_design")
    nc = C.n_c(d, level)
    runs: dict = {}
    reasons: dict = {"interior": {}, "boundary": {}}

    def fit_counted(pr, s, why: dict):
        out = tuple(fit_and_cover(pr[0], pr[1], s))
        if not out[0]:
            r = str(out[6]) if len(out) > 6 and out[6] else "unrecorded"
            why[r] = why.get(r, 0) + 1
        return out[:6]
    for label, pt, offset in (("interior", interior, 0), ("boundary", boundary, BOUNDARY_INDEX_OFFSET)):
        runs[label] = C.run_point(lambda s, pt=pt: (pt, make_pseudo(pt, s)),
                                  lambda pr, s, why=reasons[label]: fit_counted(pr, s, why),
                                  nc["N_c"], closure_seeds(seed, offset))
    short = [k for k, v in runs.items() if len(v["errors"]) < nc["N_c"]]
    if short:   # an ensemble stopped by its ratio test before N_c converged pseudo-data sets (section 7.3)
        rec = {"gate": "G8", "status": "failed", "finding": "g8.ratio_test", "stopped": short,
               "X": int(sum(v["X"] for v in runs.values())), "remedy": "plan"}
    else:
        rec = C.g8(level, names, sig, runs["interior"], runs["boundary"])
    return {"gate": "G8", "status": rec["status"], "decision": rec, "level": level, "names": names,
            "sigma_design": sig.tolist(), "injection_points": {"interior": interior.tolist(),
                                                               "boundary": boundary.tolist()},
            "boundary_parameter": names[int(which)], "N_c": nc,
            "ensembles": {k: _ensemble_counts(v, names, reasons[k]) for k, v in runs.items()},
            "seed_streams": {"interior": "toy_seed(seed, i), i >= 0",
                             "boundary": f"toy_seed(seed, {BOUNDARY_INDEX_OFFSET} + i), i >= 0"}}


# --------------------------------------------------------------------------- response models (P10)
def total_degree_terms(d: int, degree: int) -> list:
    """Multi-indices m with sum(m) <= degree in d coordinates: C(d + degree, degree) terms."""
    return [m for m in product(range(int(degree) + 1), repeat=d) if sum(m) <= int(degree)]


class TensorChebyshevResponse:
    """Tensor Chebyshev interpolation of the simulator components on a box in the fit coordinates."""

    max_dim = 3

    def __init__(self, simulate, targets, lo, hi, nodes):
        self._simulator = simulate
        self.targets = list(targets)
        self.lo, self.hi, self.nodes = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float), int(nodes)
        d = len(self.lo)
        if not 1 <= d <= self.max_dim:
            raise EngineError("response-model-dimension",
                              f"a tensor response model spans 1 to {self.max_dim} coordinates, got {d}")
        k = np.arange(self.nodes)
        self.u_nodes = np.cos(np.pi * (k + 0.5) / self.nodes)[::-1]    # Chebyshev points in (-1, 1)
        grids = np.meshgrid(*([self.u_nodes] * d), indexing="ij")
        pts = np.stack([g.ravel() for g in grids], axis=1)
        tables = {}
        for u in pts:
            t = self._t(u)
            comps = self.simulate(t)
            for ds in self.targets:
                tables.setdefault(ds.name, []).append(comps[ds.name])
        vinv = np.linalg.inv(np.polynomial.chebyshev.chebvander(self.u_nodes, self.nodes - 1))
        self.coef, self.logged = {}, {}
        for name, rows in tables.items():
            arr = np.array(rows).reshape([self.nodes] * d + list(rows[0].shape))
            logged = bool(np.all(arr > 0))
            vals = np.log(arr) if logged else arr
            for axis in range(d):
                vals = np.moveaxis(np.tensordot(vinv, np.moveaxis(vals, axis, 0), axes=(1, 0)), 0, axis)
            self.coef[name], self.logged[name] = vals, logged
        self.evaluations = len(pts) * len(self.targets)
        self.error = {ds.name: np.zeros(len(ds.y)) for ds in self.targets}
        self.validation: dict = {}

    def simulate(self, t) -> dict:
        """The simulator outputs at t: the callable given to the constructor (subclasses may override this)."""
        if self._simulator is None:
            raise NotImplementedError("pass simulate(t) -> {target: channels x bins} or override simulate")
        return self._simulator(t)

    def _t(self, u):
        return self.lo + 0.5 * (np.asarray(u) + 1.0) * (self.hi - self.lo)

    def _u(self, t):
        return 2.0 * (np.asarray(t, dtype=float) - self.lo) / (self.hi - self.lo) - 1.0

    def inside(self, t, tol=1e-9) -> bool:
        u = self._u(t)
        return bool(np.all(u >= -1 - tol) and np.all(u <= 1 + tol))

    def components(self, t) -> dict:
        u = np.clip(self._u(t), -1.0, 1.0)
        rows = [np.polynomial.chebyshev.chebvander(np.array([x]), self.nodes - 1)[0] for x in u]
        out = {}
        for name, c in self.coef.items():
            v = c
            for row in rows:
                v = np.tensordot(row, v, axes=(0, 0))
            out[name] = np.exp(v) if self.logged[name] else v
        return out

    def _keep_error(self, exact, approx, worst):
        """Largest |exact - approx| per bin (channels summed) into self.error; the worst error over sigma."""
        for ds in self.targets:
            diff = np.abs(exact[ds.name].sum(axis=0) - approx[ds.name].sum(axis=0))
            self.error[ds.name] = np.maximum(self.error[ds.name], diff)
            worst = max(worst, float(np.max(diff / ds.sigma)))
        return worst

    def validate(self, n_points, tolerance, seed) -> dict:
        rng = np.random.default_rng(seed)
        worst = 0.0
        for _ in range(n_points):
            t = self.lo + rng.uniform(0, 1, len(self.lo)) * (self.hi - self.lo)
            exact = self.simulate(t)
            approx = self.components(t)
            worst = self._keep_error(exact, approx, worst)
        self.evaluations += n_points * len(self.targets)
        self.validation = {"points": n_points, "seed": seed, "max_error_over_sigma": worst, "tolerance": tolerance,
                           "passed": worst <= tolerance}
        return self.validation

    def validate_table(self, t_points, exact_tables, tolerance) -> dict:
        """As validate, at given held-out points with given simulator outputs ({target: [channels x bins per point]})."""
        worst = 0.0
        for k, t in enumerate(t_points):
            exact = {ds.name: np.asarray(exact_tables[ds.name][k], dtype=float) for ds in self.targets}
            worst = self._keep_error(exact, self.components(t), worst)
        self.validation = {"points": len(t_points), "seed": None, "max_error_over_sigma": worst,
                           "tolerance": tolerance, "passed": worst <= tolerance}
        return self.validation

    def covariance_with_error(self) -> dict:
        """Target covariance plus the response-model error as an uncorrelated component (P10)."""
        return {ds.name: ds.cov + np.diag(self.error[ds.name] ** 2) for ds in self.targets}

    def chol_with_error(self) -> dict:
        """Target covariance plus the response-model error as an uncorrelated component (P10), Cholesky factors."""
        return {ds.name: np.linalg.cholesky(ds.cov + np.diag(self.error[ds.name] ** 2)) for ds in self.targets}

    def summary(self) -> dict:
        return {"kind": "tensor Chebyshev", "box": [[float(a), float(b)] for a, b in zip(self.lo, self.hi)],
                "nodes_per_axis": self.nodes, "simulator_evaluations": self.evaluations,
                "validation": self.validation,
                "error_component": {k: [float(x) for x in v] for k, v in self.error.items()}}


class TotalDegreeChebyshevResponse(TensorChebyshevResponse):
    """Total-degree Chebyshev polynomial (in ln of the component when it is positive) fitted by least squares to
    simulator evaluations at the points of a scrambled Sobol design in the box: far fewer evaluations than a tensor
    grid in 4 to 6 coordinates (a total degree p in d coordinates has C(d + p, p) terms). Validated like the tensor
    model; its error enters the covariance the same way (P10)."""

    max_dim = 6

    def __init__(self, simulate, targets, lo, hi, degree, design_points, seed):
        from scipy.stats import qmc
        self._setup(simulate, targets, lo, hi, degree)
        d = len(self.lo)
        if design_points < 2 * len(self.terms):
            raise EngineError("response-model-design-size",
                              f"design_points {design_points} must be at least twice the {len(self.terms)} terms of "
                              f"total degree {self.degree} in {d} coordinates")
        with warnings.catch_warnings():   # a count that is not a power of 2 loses only Sobol's balance property
            warnings.simplefilter("ignore", UserWarning)
            u = 2.0 * qmc.Sobol(d, scramble=True, seed=int(seed)).random(int(design_points)) - 1.0
        tables: dict = {}
        for row in u:
            comps = self.simulate(self._t(row))
            for ds in self.targets:
                tables.setdefault(ds.name, []).append(comps[ds.name])
        self._fit(u, tables)
        self.design = {"kind": "scrambled Sobol", "points": int(design_points), "seed": int(seed)}
        self.error = {ds.name: np.zeros(len(ds.y)) for ds in self.targets}
        self.validation: dict = {}

    @classmethod
    def from_table(cls, targets, lo, hi, degree, t_points, tables):
        """The model fitted to a given design: t_points (points x d) and tables {target: [channels x bins per point]}."""
        self = cls.__new__(cls)
        self._setup(None, targets, lo, hi, degree)
        t_points = np.atleast_2d(np.asarray(t_points, dtype=float))
        if t_points.shape[1] != len(self.lo):
            raise EngineError("response-model-input", f"design points have {t_points.shape[1]} coordinates, the box "
                              f"{len(self.lo)}")
        if len(t_points) < 2 * len(self.terms):
            raise EngineError("response-model-design-size",
                              f"{len(t_points)} design points must be at least twice the {len(self.terms)} terms of "
                              f"total degree {self.degree} in {len(self.lo)} coordinates")
        self._fit(self._u(t_points), {ds.name: [np.asarray(v, dtype=float) for v in tables[ds.name]]
                                      for ds in self.targets})
        self.design = {"kind": "table", "points": int(len(t_points))}
        self.error = {ds.name: np.zeros(len(ds.y)) for ds in self.targets}
        self.validation = {}
        return self

    def _setup(self, simulate, targets, lo, hi, degree):
        self._simulator = simulate
        self.targets = list(targets)
        self.lo, self.hi = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float)
        d = len(self.lo)
        if not 1 <= d <= self.max_dim:
            raise EngineError("response-model-dimension",
                              f"a total-degree response model spans 1 to {self.max_dim} coordinates, got {d}")
        self.degree, self.nodes = int(degree), None
        self.terms = total_degree_terms(d, self.degree)

    def _fit(self, u, tables):
        basis = self._basis(u)
        self.coef, self.logged = {}, {}
        for name, rows in tables.items():
            arr = np.array(rows)                                   # points x channels x bins
            logged = bool(np.all(arr > 0))
            vals = (np.log(arr) if logged else arr).reshape(len(u), -1)
            coef, *_ = np.linalg.lstsq(basis, vals, rcond=None)
            self.coef[name], self.logged[name] = (coef, arr.shape[1:]), logged
        self.evaluations = len(u) * len(self.targets)

    def _basis(self, u):
        u = np.atleast_2d(u)
        cheb = [np.polynomial.chebyshev.chebvander(u[:, j], self.degree) for j in range(u.shape[1])]
        return np.array([[np.prod([cheb[j][r, m[j]] for j in range(u.shape[1])]) for m in self.terms]
                         for r in range(u.shape[0])])

    def components(self, t) -> dict:
        b = self._basis(np.clip(self._u(t), -1.0, 1.0))[0]
        out = {}
        for name, (coef, shape) in self.coef.items():
            v = (b @ coef).reshape(shape)
            out[name] = np.exp(v) if self.logged[name] else v
        return out

    def summary(self) -> dict:
        rec = super().summary()
        rec.pop("nodes_per_axis", None)
        rec.update(kind="total-degree polynomial", degree=self.degree, terms=len(self.terms), design=self.design)
        return rec


class DirectResponse(TensorChebyshevResponse):
    """No response model: the simulator itself is evaluated (for a simulator that is already a validated emulator,
    whose error enters the data covariance outside the engine, P10). The box only bounds the fits; the error component
    is zero because nothing is approximated here."""

    direct_note = "no response model: the simulator itself is evaluated"

    def __init__(self, simulate, targets, lo, hi):
        self._simulator = simulate
        self.targets = list(targets)
        self.lo, self.hi, self.nodes = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float), None
        self.evaluations = 0
        self.error = {ds.name: np.zeros(len(ds.y)) for ds in self.targets}
        self.validation: dict = {}

    def components(self, t) -> dict:
        return self.simulate(np.asarray(t, dtype=float))

    def validate(self, n_points, tolerance, seed) -> dict:
        self.validation = {"points": 0, "seed": seed, "max_error_over_sigma": 0.0, "tolerance": tolerance,
                           "passed": True, "note": self.direct_note}
        return self.validation

    def summary(self) -> dict:
        rec = super().summary()
        rec.pop("nodes_per_axis", None)
        rec["kind"] = "direct (no response model)"
        return rec


# --------------------------------------------------------------------------- command line: check
class InputError(ValueError):
    """Malformed input: exit 2 with {"status": "rejected"}."""


def _vector(value, what: str, length: int | None = None) -> list:
    if not isinstance(value, list) or not value or not all(
            isinstance(x, (int, float)) and not isinstance(x, bool) for x in value):
        raise InputError(f"{what} must be a non-empty list of numbers")
    vals = [float(x) for x in value]
    if not all(np.isfinite(vals)):
        raise InputError(f"{what} must hold finite numbers")
    if length is not None and len(vals) != length:
        raise InputError(f"{what} has {len(vals)} entries, expected {length}")
    return vals


def _rows(value, what: str, d: int, bins: int) -> tuple:
    if not isinstance(value, list):
        raise InputError(f"{what} must be a list of {{t, y}} objects")
    ts, ys = [], []
    for k, row in enumerate(value):
        if not isinstance(row, dict) or set(row) != {"t", "y"}:
            raise InputError(f"{what}[{k}] must be an object with exactly the keys t and y")
        ts.append(_vector(row["t"], f"{what}[{k}].t", d))
        ys.append(_vector(row["y"], f"{what}[{k}].y", bins))
    return ts, ys


def load_input(path: str) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read --input: {exc}") from None
    if not isinstance(doc, dict):
        raise InputError("--input must hold a JSON object")
    unknown = sorted(set(doc) - {"box", "degree", "sigma", "design", "held_out"})
    if unknown:
        raise InputError(f"unknown keys {unknown}")
    box = doc.get("box")
    if not isinstance(box, dict) or set(box) != {"lo", "hi"}:
        raise InputError("box must be an object with exactly the keys lo and hi")
    lo, hi = _vector(box["lo"], "box.lo"), _vector(box["hi"], "box.hi")
    if len(lo) != len(hi) or not all(a < b for a, b in zip(lo, hi)):
        raise InputError("box.lo and box.hi need the same length and lo < hi in every coordinate")
    degree = doc.get("degree")
    if not isinstance(degree, int) or isinstance(degree, bool) or not 1 <= degree <= 10:
        raise InputError("degree must be an integer from 1 to 10")
    sigma = _vector(doc.get("sigma"), "sigma")
    if not all(s > 0 for s in sigma):
        raise InputError("sigma must be positive in every bin")
    design = _rows(doc.get("design"), "design", len(lo), len(sigma))
    held = _rows(doc.get("held_out", []), "held_out", len(lo), len(sigma))
    return {"lo": lo, "hi": hi, "degree": degree, "sigma": sigma, "design": design, "held_out": held}


def run_check(doc: dict, ctx) -> dict:
    """The check operation: conditions in the declared order, then the fit and the held-out comparison."""
    lo, hi, d = doc["lo"], doc["hi"], len(doc["lo"])
    if not 1 <= d <= TotalDegreeChebyshevResponse.max_dim:
        raise InputError(f"a total-degree response model spans 1 to {TotalDegreeChebyshevResponse.max_dim} "
                         f"coordinates, got {d}")
    terms = len(total_degree_terms(d, doc["degree"]))
    (t_design, y_design), (t_held, y_held) = doc["design"], doc["held_out"]
    ctx.check("design-size", len(t_design) / terms, evidence={"design_points": len(t_design), "terms": terms,
                                                               "ratio": len(t_design) / terms},
              message=f"{len(t_design)} design points for {terms} terms: at least twice as many points as terms")
    ctx.check("held-out-points", len(t_held), message="no held-out points: the response model cannot be validated")
    outside = [k for k, t in enumerate(t_design + t_held) if not all(a <= x <= b for x, a, b in zip(t, lo, hi))]
    ctx.check("inside-box", not outside, evidence={"points_outside": len(outside)},
              message=f"{len(outside)} point(s) outside the box (first index {outside[0] if outside else None}, "
                      "design then held_out): the model is not defined there")
    frac = len(t_held) / (len(t_held) + len(t_design))
    ctx.check("held-out-fraction", frac, message=f"held out {frac:.3g} of all points, below {HELD_OUT_MIN_FRACTION}")
    target = Target("target", np.zeros(len(doc["sigma"])), np.asarray(doc["sigma"]), np.diag(np.square(doc["sigma"])))
    rm = TotalDegreeChebyshevResponse.from_table([target], lo, hi, doc["degree"], t_design,
                                                 {"target": [[y] for y in y_design]})
    tol = ctx.threshold("response-within-tolerance")
    val = rm.validate_table(t_held, {"target": [[y] for y in y_held]}, tol)
    item = ctx.check("response-within-tolerance", val["max_error_over_sigma"],
                     message=f"largest held-out error {val['max_error_over_sigma']:.3g} sigma, above {tol}: the "
                             "response model is not used")
    out = {"status": "ok", "operation": "check", "response_model": rm.summary(),
           "max_error_over_sigma": val["max_error_over_sigma"], "tolerance_sigma": tol,
           "error_component": [float(x) for x in rm.error["target"]],
           "covariance_rule": "add diag(error_component^2) to the data covariance (P10): the emulator error enters "
                              "the likelihood"}
    if item.get("result") == "fail":
        out["status"] = "refused"
    return out


def build_parser() -> argparse.ArgumentParser:
    from core.stats import applicability
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    ck = sub.add_parser("check", help="fit the total-degree response model to a design table and check it on held-out "
                                      "points")
    ck.add_argument("--input", required=True, help="JSON file (module --help): box, degree, sigma, design, held_out")
    applicability.add_argument(ck)
    return parser


# errors main() reports as rejected (exit 2); NumPy's LinAlgError only when NumPy is present
_REJECTED: tuple[type[BaseException], ...] = (InputError, EngineError) + ((np.linalg.LinAlgError,) if np is not None else ())


def main(argv: list[str] | None = None) -> int:
    from core.stats import applicability
    from core.status import exit_code
    args = build_parser().parse_args(argv)
    try:
        if np is None:
            raise InputError("NumPy is required (pip install numpy)")
        options = applicability.read_options(args.applicability, InputError)
        ctx = applicability.Context(applicability.load(ENTRY, args.command), options, error=InputError)
        out = run_check(load_input(args.input), ctx)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
        return 3
    except _REJECTED as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=1))
        return 2
    out = ctx.finish(out)
    print(json.dumps({"label": LABEL, **out}, indent=1))
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
