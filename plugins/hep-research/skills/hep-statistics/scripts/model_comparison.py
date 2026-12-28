#!/usr/bin/env python3
"""Model comparison on model-spec models: nested likelihood ratios with their boundary references, toy calibration
(nested, a parameter not identified under the null, non-nested), information criteria, cross-validation and Bayes
factors (hep-statistics INF-4).

Purpose: one tool for the comparisons that inference-recipes.md "Model comparison" describes, on any model-spec/1
model (core/stats/model_spec.py: builtin, adapter or plugin NLL; the adapters of core/stats/model_adapters.py are
registered). The domain tools keep their own comparisons (propagation_fit.py families and break-toys,
covariance_fit.py break-scan, modulation_series_fit.py families, simcal_fit.py g2); this tool is the general form
of their common practice.

Subcommands (each but bayes-factor is an operation of contracts/tool_contracts/model_comparison.json):
  lrt                   nested likelihood ratio q = 2 (NLL_0 - NLL_1), the null being the model with the parameters of
                        null.fixed held at the given values (k tested parameters). Asymptotic reference: the
                        chi-bar-square sum_j w_j chi2_{k-b+j} over the b tested parameters whose null value lies on
                        one of their bounds, weights from the Fisher geometry (Kudo 1963; Shapiro 1985) of the
                        cone F theta_B >= 0 (F = -1 for a parameter tested at its upper bound), so Wilks
                        chi2_k for b = 0 and the Chernoff / Self-Liang half mixture 1/2 chi2_{k-1} + 1/2 chi2_k for
                        b = 1. It holds only when every other free parameter is interior and identified under the
                        null. Otherwise the run routes: a nuisance on a bound at the null fit, a singular information
                        matrix, b above 10 or weights that fail their sum checks route to lrt-toys; a parameter not
                        identified under the null (Davies:
                        the null NLL does not change with it, or the input declares it) routes the global p-value to
                        lrt-toys, and the fixed-position reference gives the local p only; a two-model input (no
                        null.fixed) is not shown to be nested and routes to non-nested. A route runs when the input
                        has toys; without them the run is incomplete (exit 3).
  lrt-toys              the same statistic calibrated by toys generated under the null at the null fit (the model's
                        generator, declared ensemble kind, seeds toy_ensemble.toy_seed(seed, i)); with a scan over a
                        parameter not identified under the null, every toy maximizes q over the same grid.
  non-nested            two models on the same data: T = 2 (NLL_A - NLL_B) at their fits; toys under each hypothesis,
                        generated at its fit and fitted by both models: p_A = P(T >= T_obs | A) and p_B = P(T <= T_obs
                        | B), both reported. No chi-square reference exists for a non-nested pair.
  information-criteria  AIC = 2 k + 2 NLL, AICc (needs n_obs > k + 1), BIC = k ln n_obs + 2 NLL per model, the
                        differences to the smallest and the Akaike weights. Heuristics for ranking, not tests.
  cross-validation      K-fold predictive NLL of held-out independent data units at the training fit, the per-fold
                        differences to the best model and their standard error. A score, not a test.
  bayes-factor          bayes_diagnostics.py bayes-factor on the same input (INF-3: nested-sampling evidence, its
                        refuse rules and the prior-range scan; that tool's contract and ledger).
Toy p-values: p = (1 + k + f) / (n + 1) with k the usable toys in the tail and f the failed toys counted in the tail
(conservative); p over the usable toys, (1 + k) / (n - f + 1), and the bracket are reported beside it; more than 2%
failed toys [Proposal] fail the run (toy-failures-max).
Same data (non-nested, information-criteria, cross-validation): the models' data hashes (model-spec data blocks, or a
declared 64-hex nll.data_sha256), nll.constants, dropped_terms and, unless constants is full, the likelihood family
agree; otherwise the comparison is refused (same-data), because the dropped constant terms need not cancel.

Input JSON (--input). One model is {"model": model-spec document, "data"?: data blocks, "start"?: {param: value},
  "generator"?: "path:function"} (generator: a toy generator for a model without one, such as a plugin NLL:
  function(theta, rng) returns the main data blocks of one toy, rng a random.Random; kind plug-in; --allow-plugin).
  lrt, lrt-toys: one model plus "null": {"fixed": {param: value}}, "scan"?: {param: [values]} (required for a
    parameter not identified under the null), "unidentified_under_null"?: [param], "toys"?: {"n", "seed",
    "ensemble"}; lrt also takes the two-model form {"models": {"null": model, "alternative": model}, "toys"?}.
  non-nested: {"models": {label_A: model, label_B: model}, "toys": {"n", "seed", "ensemble"}} (ensemble: a kind the
    models' generators support, toy_ensemble.ENSEMBLES; plug-in at each model's fit for gaussian-chi2 builtins).
  information-criteria: {"models": {label: model, ...}, "n_obs"?: number of independent observations}.
  cross-validation: {"models": {label: model, ...}, "folds": K, "seed": S, "units"?: {"split": [block, ...],
    "square": [block, ...]}} (default for gaussian-chi2 builtins: split x and y, square cov).
Output JSON: label, status, operation, method_switched_from (after a route), the statistic and its reference,
fits {null, alternative} with their verdicts, p-values (p_value_asymptotic with reference {kind, weights,
dof}, p_value_toys with the toy counts; at q = 0 the asymptotic p is P(q > 0): 1 for a two-sided test, 1 - w_0 (0.5 for
one parameter) when every tested parameter is on its bound under the null, and p_value_rule says which), assumption_ledger (the conditions of every operation run and the model-spec
items), warnings. The applicability conditions are declared in the tool contract (through
core/stats/applicability_table.json); --applicability FILE gives overrides and declarations
(skills/hep-statistics/references/applicability.md).
Usage:
  python3 model_comparison.py lrt --input nested.json
  python3 model_comparison.py lrt-toys --input bump.json
  python3 model_comparison.py non-nested --input two_backgrounds.json
  python3 model_comparison.py information-criteria --input models.json
Exit codes: 0 ok; 1 failed or refused (an applicability condition); 2 rejected input; 3 incomplete (a route without
toys, NumPy or SciPy missing, the applicability declaration missing).
Requires NumPy and SciPy (not needed for --help).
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
import re
import sys
from pathlib import Path

ENTRY = "skills/hep-statistics/scripts/model_comparison.py"  # key of the declarations in the applicability table
LABEL = "[General method]"
OPERATIONS = ("lrt", "lrt-toys", "non-nested", "information-criteria", "cross-validation")
COMMANDS = OPERATIONS + ("bayes-factor",)
MIN_TOYS = 99
MAX_TOYS = 1_000_000
MAX_BOUNDARY = 10           # boundary parameters with exact chi-bar-square weights (2^b orthant terms)
MAX_SCAN = 10_000           # grid points of a scan over parameters not identified under the null
FLAT_REL = 1e-8             # NLL change (relative to max(1, |NLL|)) below which a parameter is not identified
BOUND_REL = 1e-7            # distance to a bound (relative to max(1, |bound|)) that counts as on the bound
HESS_SIGMA = 5e-3           # step of the information matrix in conditional errors at theta (extrapolated with 2 steps)
EIG_REL = 1e-9              # eigenvalue of the information below this fraction of the largest: not positive definite
WEIGHT_TOL = 1e-6           # |sum w - 1| and |sum even - 1/2| above this: the weights are not accepted
_SHA256 = re.compile(r"[0-9a-f]{64}")


class ComparisonError(ValueError):
    """A rejected input (exit 2)."""


class FitFailed(RuntimeError):
    """A fit that cannot be judged (raised inside toys; the observed fits report their verdicts instead)."""


def _plugin_import(name: str):
    """core.stats.<name>, imported when first used (the plugin root is added to sys.path only if needed)."""
    import importlib
    try:
        return importlib.import_module(f"core.stats.{name}")
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        return importlib.import_module(f"core.stats.{name}")


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise ComparisonError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise ComparisonError(f"cannot read {path}: {exc}") from None
    except ValueError as exc:
        raise ComparisonError(f"cannot parse {path}: {exc}") from None


def _finite_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# ----------------------------------------------------------------------------- chi-bar-square
def orthant_probability(cov) -> float:
    """P(X >= 0) for X ~ N(0, cov): closed forms up to 3 dimensions (Sheppard; the three-dimensional orthant formula),
    above that scipy's randomized quasi-Monte Carlo integration (Genz) with a fixed generator and absolute error
    1e-7."""
    import numpy as np
    c = np.atleast_2d(np.asarray(cov, dtype=float))
    k = c.shape[0]
    if k == 0:
        return 1.0
    if k == 1:
        return 0.5
    d = np.sqrt(np.diag(c))
    r = c / np.outer(d, d)
    if k == 2:
        return 0.25 + math.asin(float(np.clip(r[0, 1], -1.0, 1.0))) / (2.0 * math.pi)
    if k == 3:
        s = sum(math.asin(float(np.clip(r[i, j], -1.0, 1.0))) for i, j in ((0, 1), (0, 2), (1, 2)))
        return 0.125 + s / (4.0 * math.pi)
    from scipy import stats
    mvn = stats.multivariate_normal(mean=np.zeros(k), cov=r, seed=np.random.default_rng(0), maxpts=200_000 * k,
                                    abseps=1e-7, releps=1e-7)
    return float(mvn.cdf(np.zeros(k)))


def chibar_weights(v) -> list:
    """Weights w_0..w_b of the chi-bar-square distribution of the likelihood ratio for H0: theta_B = 0 against
    theta_B >= 0 when theta_B-hat ~ N(theta_B, V) (b x b, positive definite): w_j = sum over the index sets S with
    |S| = j of P(N(0, (V_S'S')^-1) >= 0) P(N(0, V_SS.S') >= 0), S' the complement and V_SS.S' = V_SS - V_SS' V_S'S'^-1
    V_S'S (Kudo 1963; Shapiro 1985; Silvapulle and Sen 2005, prop. 3.6.1). b = 1 gives (1/2, 1/2); b = 2 gives
    w_0 = 1/4 - asin(rho)/(2 pi), w_1 = 1/2, w_2 = 1/4 + asin(rho)/(2 pi)."""
    import numpy as np
    V = np.atleast_2d(np.asarray(v, dtype=float))
    b = V.shape[0]
    w = [0.0] * (b + 1)
    idx = range(b)
    for j in range(b + 1):
        for S in itertools.combinations(idx, j):
            Sc = [i for i in idx if i not in S]
            S = list(S)
            if Sc:
                Vcc = V[np.ix_(Sc, Sc)]
                first = orthant_probability(np.linalg.inv(Vcc))
                second = 1.0 if not S else orthant_probability(
                    V[np.ix_(S, S)] - V[np.ix_(S, Sc)] @ np.linalg.solve(Vcc, V[np.ix_(Sc, S)]))
            else:
                first, second = 1.0, orthant_probability(V)
            w[j] += first * second
    return w


def mixture_sf(q: float, weights, dof_offset: int) -> float:
    """P(T >= q) for T = sum_j w_j chi2_{dof_offset + j}, chi2_0 a point mass at 0."""
    from scipy import stats
    if q <= 0.0:
        return 1.0
    p = 0.0
    for j, w in enumerate(weights):
        d = dof_offset + j
        if d > 0 and w > 0:
            p += w * float(stats.chi2.sf(q, d))
    return min(1.0, p)


def asymptotic_p(q: float, weights, dof_offset: int) -> tuple:
    """(p, rule at q = 0 or None). For q > 0 p = P(T >= q) = mixture_sf. At q = 0 p = P(T > 0), the limit from above, so
    that p does not depend on whether a fit that returns the null gives q = 0 or a rounding of 1e-16: 1 where T has no
    point mass at 0 (a two-sided test, Wilks), and 1 - w_0 where every tested parameter has its null value on a bound
    (0.5 for one parameter: half of the null's samples have their estimate on the bound and q = 0, the usual one-sided
    convention). P(T >= 0) itself is 1; no such p speaks against the null."""
    if q > 0.0:
        return mixture_sf(q, weights, dof_offset), None
    p = min(1.0, float(sum(w for j, w in enumerate(weights) if dof_offset + j > 0)))
    if dof_offset > 0:
        return p, "q = 0 and the reference has no point mass at 0 (two-sided test): p = 1"
    return p, (f"q = 0 and the null puts the weight w_0 = {weights[0]:.6g} at 0 (every tested parameter is on its bound): "
               "p = P(q > 0) = 1 - w_0")


# ----------------------------------------------------------------------------- models and fits
def load_model(entry, where: str, allow_plugin: bool, base_dir):
    """A model-spec model from {"model", "data"?, "start"?} (the adapters of core/stats/model_adapters.py are
    registered, as in intervals.py; DOM-11)."""
    ms = _plugin_import("model_spec")
    _plugin_import("model_adapters")
    if not isinstance(entry, dict) or not isinstance(entry.get("model"), dict):
        raise ComparisonError(f"{where}: needs model, a model-spec document (core/stats/model_spec.py)")
    unknown = sorted(set(entry) - {"model", "data", "start", "generator"})
    if unknown:
        raise ComparisonError(f"{where}: unknown key(s) {unknown}")
    try:
        model = ms.from_document(entry["model"], allow_plugin=allow_plugin, base_dir=base_dir,
                                 dataset=entry.get("data"))
    except ms.ModelSpecError as exc:
        raise ComparisonError(f"{where}: {exc}") from None
    if "generator" in entry:
        _plugin_generator(model, entry["generator"], where, allow_plugin, base_dir)
    start = entry.get("start", {})
    free = [p.name for p in model.parameters if p.role != "fixed"]
    if not free:
        raise ComparisonError(f"{where}: the model has no free parameter")
    if not isinstance(start, dict) or set(start) - set(free) or not all(_finite_number(v) for v in start.values()):
        raise ComparisonError(f"{where}: start maps free parameters to finite numbers")
    th = model.init()
    for n, v in start.items():
        p = model.parameters[model.index(n)]
        if not p.inside(float(v)):
            raise ComparisonError(f"{where}: start.{n} lies outside its bounds")
        th[model.index(n)] = float(v)
    model.start = th
    return model


def _plugin_generator(model, ref, where: str, allow_plugin: bool, base_dir) -> None:
    """A user toy generator "path:function" for a model without one (a plugin NLL): function(theta, rng) returns the
    main data blocks of one toy (theta: all parameters in table order; rng: random.Random seeded with
    toy_ensemble.toy_seed). Kind plug-in only (the toy is drawn at the given point). Runs your code: needs
    --allow-plugin."""
    ms = _plugin_import("model_spec")
    if not isinstance(ref, str):
        raise ComparisonError(f"{where}: generator is a 'path:function' reference")
    if not allow_plugin:
        raise ComparisonError(f"{where}: a generator plugin runs your Python file with your permissions: pass "
                              "--allow-plugin to run it")
    if model._binding.generator is not None:
        raise ComparisonError(f"{where}: the model has its own generator; a generator plugin is only for models "
                              "without one")
    try:
        fn = ms._load_plugin(ref, base_dir)
    except ms.ModelSpecError as exc:
        raise ComparisonError(f"{where}: generator: {exc}") from None

    def generator(kind, th, aux_obs):
        def generate(rng, index):
            main = fn(list(th), rng)
            if not isinstance(main, dict):
                raise ms.ModelEvaluationError("the generator plugin must return a dict of data blocks")
            return ms.Toy(main, (), tuple(th))
        return generate
    model._binding.generator, model._binding.kinds = generator, ("plug-in",)
    model._binding.rng = "python-random"


def convention(model) -> dict:
    """Data hash, constant-term convention and family of a model (as bayes_diagnostics.py bayes-factor-same-data)."""
    nll = model.doc.get("nll")
    if nll is None:
        nll = {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
               "constants": "theta-free-dropped"}
    nll = nll if isinstance(nll, dict) else {}
    if model.blocks:
        sha, src = model.data_sha256(), "blocks"
    else:
        want = nll.get("data_sha256")
        ok = isinstance(want, str) and _SHA256.fullmatch(want) is not None
        sha, src = (want, "declared nll.data_sha256") if ok else (None, "not identified")
    impl = nll.get("implementation") or {}
    if impl.get("kind") == "builtin":
        family = impl["ref"].split("/", 1)[0]
    else:
        fam = nll.get("family")
        family = fam if isinstance(fam, str) and fam in _plugin_import("model_spec").FAMILIES else None
    return {"constants": nll.get("constants"), "dropped_terms": sorted(nll.get("dropped_terms") or []),
            "data_sha256": sha, "data_from": src, "family": family}


def same_data(models: dict) -> tuple[bool, dict]:
    conv = {lab: convention(m) for lab, m in models.items()}
    rows = list(conv.values())
    differ = sorted({k for k in ("data_sha256", "constants", "dropped_terms") for r in rows[1:] if r[k] != rows[0][k]})
    undeclared = [lab for lab, c in conv.items() if c["constants"] is None]
    unidentified = [lab for lab, c in conv.items() if c["data_sha256"] is None]
    no_family = []
    if rows[0]["constants"] != "full":
        no_family = [lab for lab, c in conv.items() if c["family"] is None]
        if not no_family and any(r["family"] != rows[0]["family"] for r in rows[1:]):
            differ.append("family")
    ok = not differ and not undeclared and not unidentified and not no_family
    return ok, {"differ": differ, "constants_undeclared": undeclared, "data_not_identified": unidentified,
                "family_undeclared": no_family, "models": conv}


class Fit:
    """A fit of a model with some parameters held: theta (all parameters), nll, ok and the verdict."""

    def __init__(self, theta, nll, ok, verdict, active):
        self.theta, self.nll, self.ok, self.verdict, self.active = theta, nll, ok, verdict, active

    def record(self, model) -> dict:
        return {"theta": dict(zip(model.names, self.theta)), "nll": self.nll if math.isfinite(self.nll) else None,
                "converged": self.ok, "on_bound": list(self.active), **self.verdict}


def _error_at(f, x, i, lo, hi, guess=None):
    """Conditional error of coordinate i near x: the distance over which the second difference of the NLL f is 1 (within a
    factor of about 3): guess if it is one, else searched outwards from 1e-6 |x|; one-sided next to a bound; None when
    none is found (a flat, concave or undefined direction)."""
    evaluation_error = _plugin_import("model_spec").ModelEvaluationError

    def second(s):
        up, down = hi is None or x[i] + s <= hi, lo is None or x[i] - s >= lo
        shifts = (0.0, s, -s) if up and down else ((s, 0.0, 2 * s) if hi is None or x[i] + 2 * s <= hi else (-s, 0.0, -2 * s))
        if not (up and down) and (x[i] + shifts[2] < (lo if lo is not None else -math.inf)):
            return math.inf                          # wider than the box
        v = []
        for d in shifts:
            z = list(x)
            z[i] += d
            try:
                v.append(f(z))
            except evaluation_error:                 # the NLL cannot be evaluated there
                return math.inf
        if not all(math.isfinite(q) for q in v):
            return math.inf
        d, far = v[1] + v[2] - 2.0 * v[0], max(abs(q - v[0]) for q in v)
        return math.inf if far > 1e6 and abs(d) <= 1e-13 * far else d     # so far out that the curvature is lost in rounding
    if guess and 0.1 <= second(guess) <= 10.0:
        return guess
    s = 1e-6 * (abs(x[i]) or (hi - lo if lo is not None and hi is not None else 1.0))
    inside, outside = 0.0, math.inf         # distances with a second difference below and above the range
    for _ in range(700):
        d = second(s)
        if 0.1 <= d <= 10.0:
            return s
        if d < 0.1:                      # rounding, a flat or a concave part: further out
            inside = s
            s = 10.0 * s if outside == math.inf else math.sqrt(s * outside)
        else:                               # too far, or undefined there
            outside = s
            s = 0.1 * s if inside == 0.0 else math.sqrt(s * inside)
        if s > 1e290 or inside and outside <= inside * (1 + 1e-9):
            return None
    return None


def _sizes(f, x, parameters, guesses=None) -> list:
    """The size of every parameter at x: its error (_error_at), else (none found: a box narrower than the error, a flat
    direction) the width of its box, else |x|, else 1. Steps, stop conditions and the distance that counts as "on the
    bound" are fractions of it: a parameter has no size of its own, whether it is 1e-45 cm^2 or 1e8."""
    out = []
    for i, p in enumerate(parameters):
        e = _error_at(f, x, i, p.lower, p.upper, guesses[i] if guesses else None)
        if e is None:
            e = p.upper - p.lower if None not in (p.lower, p.upper) and p.upper > p.lower else abs(x[i]) or 1.0
        out.append(e)
    return out


def parameter_units(model) -> list:
    """_sizes at the model's start and on its own data, measured once and kept for its toys."""
    units = getattr(model, "_parameter_units", None)
    if units is None:
        units = _sizes(model.nll, [float(v) for v in model.start], model.parameters)
        try:
            model._parameter_units = units
        except AttributeError:   # a model with fixed attributes: measured again at every fit
            pass
    return units


def _on_bound(p, v: float, unit: float) -> int:
    """-1 on the lower bound, +1 on the upper bound, 0 inside; unit: the size of the parameter."""
    if p.lower is not None and abs(v - p.lower) <= max(BOUND_REL * unit, 1e-15 * abs(p.lower)):
        return -1
    if p.upper is not None and abs(v - p.upper) <= max(BOUND_REL * unit, 1e-15 * abs(p.upper)):
        return 1
    return 0


def fit(model, held: dict, dataset=None, starts=()) -> Fit:
    """Minimize the NLL over the free parameters not in held (name -> value): L-BFGS-B within the bounds from each
    start (full parameter lists), then the verdict of core/stats/fit_diagnostics.py: resolved_fit polishes the
    coordinates off their bounds (converged: finite, positive-definite Hessian, EDM below EDM_TOL) and
    boundary_minimum checks the first- and second-order (KKT) conditions on the bounds that are active. The lowest
    converged result wins (the lowest overall when none converged)."""
    import numpy as np
    from scipy import optimize
    fd = _plugin_import("fit_diagnostics")
    params = model.parameters
    free = [i for i, p in enumerate(params) if p.role != "fixed" and p.name not in held]
    base = list(model.start)
    for n, v in held.items():
        base[model.index(n)] = float(v)

    def full(x):
        z = list(base)
        for a, i in enumerate(free):
            z[i] = float(x[a])
        return z

    def f(x):
        return model.nll(full(x), dataset)
    if not free:
        v = f([])
        return Fit(base, v, math.isfinite(v), {"status": "converged" if math.isfinite(v) else "failed",
                                               "reasons": [] if math.isfinite(v) else ["invalid_domain"]}, [])
    bounds = [(params[i].lower, params[i].upper) for i in free]
    at_start = [parameter_units(model)[i] for i in free]
    huge = 1e300
    evaluation_error = _plugin_import("model_spec").ModelEvaluationError

    def f_safe(x):          # the search may try a point where the model overflows; it goes back from there
        try:
            v = f(x)
        except evaluation_error:
            return huge
        return v if math.isfinite(v) else huge

    def in_sizes(centre, units, func):
        """func of x = centre + unit * u, the bounds in u and x(u)."""
        def back(z):
            out = []
            for v, u, a, (lo, hi) in zip(z, units, centre, bounds):
                q = a + u * float(v)     # a point on the bound in u is on the bound, not one rounding beside it
                q = lo if lo is not None and (q < lo or v == (lo - a) / u) else (
                    hi if hi is not None and (q > hi or v == (hi - a) / u) else q)
                out.append(q)
            return out
        bnd = [tuple(None if b is None else (b - a) / u for b in bd) for bd, u, a in zip(bounds, units, centre)]
        return (lambda z: func(back(z))), bnd, back
    results = []
    for s in (starts or [base]):
        x = [min(max(float(s[i]), lo if lo is not None else -math.inf), hi if hi is not None else math.inf)
             for i, (lo, hi) in zip(free, bounds)]
        if not math.isfinite(f(x)):
            x = [base[i] for i in free]
        units = at_start
        for _ in range(2):          # the search, and again from its end where the sizes of the parameters are others
            fz, bz, back = in_sizes(x, units, f_safe)
            r = optimize.minimize(fz, np.zeros(len(free)), method="L-BFGS-B", bounds=bz,
                                  options={"maxiter": 5000, "ftol": 1e-14, "gtol": 1e-10})
            x = back(r.x)
            units, before = _sizes(f, x, [params[i] for i in free], units), units
            if all(0.1 <= u / b <= 10.0 for u, b in zip(units, before)):
                break
        for a, i in enumerate(free):           # snap to a bound within the tolerance (a boundary minimum)
            side = _on_bound(params[i], x[a], units[a])
            if side:
                x[a] = params[i].lower if side < 0 else params[i].upper
        fz, bz, back = in_sizes(x, units, f)
        z, *rest = _verdict(fd, fz, [0.0] * len(free), bz)
        results.append((back(z), *rest))
    ok = [r for r in results if r[2]]
    best = min(ok or results, key=lambda r: r[1])
    x, v, good, verdict, active = best
    return Fit(full(x), v, good, verdict, [params[free[a]].name for a in active])


def _verdict(fd, f, x, bounds):
    """The verdict at x (in the units of the fit); bounds: (lower, upper) per coordinate, None where open."""
    def near(v, b):
        return b is not None and abs(v - b) <= BOUND_REL * max(1.0, abs(b))
    active = [a for a, bd in enumerate(bounds) if near(x[a], bd[0]) or near(x[a], bd[1])]
    inner = [a for a in range(len(bounds)) if a not in active]

    def g(z):
        y = list(x)
        for t, a in enumerate(inner):
            y[a] = z[t]
        return f(y)
    if inner:
        r = fd.resolved_fit(g, [x[a] for a in inner], [bounds[a][0] for a in inner], [bounds[a][1] for a in inner])
        if r.fval <= f(x):
            for t, a in enumerate(inner):
                x[a] = r.x[t]
            if any(near(x[a], b) for a in inner for b in bounds[a]):    # the polish ended on a bound: judge it there
                return _verdict(fd, f, x, bounds)
        verdict = r.as_dict()
        ok = r.ok
    else:
        v = f(x)
        verdict = {"status": "converged" if math.isfinite(v) else "failed", "reasons": []}
        ok = math.isfinite(v)
    if active:
        upper = [bounds[a][1] is not None and x[a] == bounds[a][1] for a in active]
        bnd = [bounds[a][1] if u else bounds[a][0] for a, u in zip(active, upper)]
        one = len(active) == 1
        r = fd.boundary_minimum(f, x, active[0] if one else active, bnd[0] if one else bnd, inner,
                                upper=upper[0] if one else upper, free_verified=ok)
        verdict["boundary"] = r.as_dict()
        ok = ok and r.ok
        if not r.ok:
            verdict["status"] = "failed"
    v = f(x)
    ok = ok and math.isfinite(v)
    return x, v, ok, verdict, active


def information(model, theta, names, dataset=None):
    """scaled_information in the units of the parameters."""
    import numpy as np
    H, units = scaled_information(model, theta, names, dataset)
    return H / np.outer(units, units)


def scaled_information(model, theta, names, dataset=None):
    """Observed information (Hessian of the NLL) over the named parameters at theta, by finite differences with two
    steps, extrapolated to step 0, in units of the size of every parameter (_sizes at theta), and these sizes: no element
    depends on the unit of a parameter. A coordinate on a bound uses one-sided differences into the allowed region (the
    likelihood need not exist beyond it)."""
    import numpy as np
    idx = [model.index(n) for n in names]
    x0 = np.asarray(theta, float)
    units = _sizes(lambda z: model.nll(z, dataset), [float(v) for v in x0], model.parameters)
    units = [units[i] for i in idx]
    side = [-_on_bound(model.parameters[i], x0[i], u) for i, u in zip(idx, units)]   # +1: step upwards (on a lower bound)
    cache: dict = {}

    def f(shift):
        key = tuple(sorted(shift.items()))
        if key not in cache:
            z = x0.copy()
            for a, d in shift.items():
                z[idx[a]] += d * units[a]
            cache[key] = model.nll(list(z), dataset)
        return cache[key]
    one = _differences(f, side, HESS_SIGMA)
    two = _differences(f, side, 2.0 * HESS_SIGMA)
    # leading error h^2 (central, and one-sided on the diagonal) or h (an off-diagonal element with a one-sided step)
    order = [[2.0 if a == c or side[a] == side[c] == 0 else 1.0 for c in range(len(idx))] for a in range(len(idx))]
    return one + (one - two) / (2.0 ** np.array(order) - 1.0), units


def _differences(f, side, step: float):
    """Hessian of f(shift: index -> distance) at 0 with one step; side: 0 central, +1 or -1 one-sided."""
    import numpy as np
    n = len(side)
    h = [step] * n
    H = np.zeros((n, n))
    f0 = f({})
    for a in range(n):
        s, ha = side[a], h[a]
        if s == 0:
            H[a, a] = (f({a: ha}) - 2 * f0 + f({a: -ha})) / ha ** 2
        else:
            H[a, a] = (2 * f0 - 5 * f({a: s * ha}) + 4 * f({a: 2 * s * ha}) - f({a: 3 * s * ha})) / ha ** 2
    for a in range(n):
        for c in range(a + 1, n):
            sa, sc, ha, hc = side[a], side[c], h[a], h[c]
            if sa == 0 and sc == 0:
                v = (f({a: ha, c: hc}) - f({a: ha, c: -hc}) - f({a: -ha, c: hc}) + f({a: -ha, c: -hc})) / (4 * ha * hc)
            elif sa != 0 and sc == 0:
                v = ((f({a: sa * ha, c: hc}) - f({a: sa * ha, c: -hc})) - (f({c: hc}) - f({c: -hc}))) / (2 * hc * sa * ha)
            elif sa == 0 and sc != 0:
                v = ((f({c: sc * hc, a: ha}) - f({c: sc * hc, a: -ha})) - (f({a: ha}) - f({a: -ha}))) / (2 * ha * sc * hc)
            else:
                v = (f({a: sa * ha, c: sc * hc}) - f({a: sa * ha}) - f({c: sc * hc}) + f0) / (sa * ha * sc * hc)
            H[a, c] = H[c, a] = v
    return H


# ----------------------------------------------------------------------------- the nested problem
class Nested:
    """The nested comparison of one model: tested parameters held at their null values, parameters not identified
    under the null (Davies) with their scan grid."""

    def __init__(self, model, tested: dict, davies=(), scan=None):
        self.model, self.tested = model, dict(tested)
        self.davies = list(davies)
        self.scan = scan or {}
        self.grid = list(itertools.product(*[self.scan[n] for n in self.davies])) if self.davies else []
        self.free = [p.name for p in model.parameters if p.role != "fixed"]

    def null_held(self) -> dict:
        held = dict(self.tested)
        for n in self.davies:   # flat under the null: held at the start value
            held[n] = self.model.start[self.model.index(n)]
        return held

    def fit_null(self, dataset=None, starts=()) -> Fit:
        return fit(self.model, self.null_held(), dataset, starts or [self.model.start])

    def fit_alternative(self, null: Fit, dataset=None, extra=()) -> tuple[Fit, list]:
        """The alternative fit (started from the null fit and the model's start); with a scan, one fit per grid point
        with the scanned parameters held, the best one returned with the q profile."""
        starts = [null.theta, self.model.start] + list(extra)
        if not self.davies:
            return fit(self.model, {}, dataset, starts), []
        best, prof = None, []
        for point in self.grid:
            held = dict(zip(self.davies, point))
            st = []
            for s in starts:
                z = list(s)
                for n, v in held.items():
                    z[self.model.index(n)] = v
                st.append(z)
            r = fit(self.model, held, dataset, st)
            prof.append((point, r))
            if r.ok and (best is None or r.nll < best.nll):
                best = r
        if best is None:
            best = min((r for _, r in prof), key=lambda r: r.nll if math.isfinite(r.nll) else math.inf)
        return best, prof

    def statistic(self, dataset=None, extra=()) -> dict:
        null = self.fit_null(dataset)
        alt, prof = self.fit_alternative(null, dataset, extra)
        dnll = _plugin_import("fit_diagnostics").DNLL_TOL
        raw = 2.0 * (null.nll - alt.nll) if math.isfinite(null.nll) and math.isfinite(alt.nll) else math.nan
        nests = math.isfinite(raw) and raw >= -2.0 * dnll
        ok = null.ok and alt.ok and all(r.ok for _, r in prof)
        if ok and nests and all(n in alt.active and alt.theta[self.model.index(n)] == v for n, v in self.tested.items()):
            raw = 0.0     # the alternative's minimum is the null, on the bounds: what is left of raw is rounding
        return {"q": max(0.0, raw) if nests else math.nan, "q_raw": raw, "null": null, "alternative": alt,
                "profile": prof, "converged": ok, "nests": nests}


def detect_unidentified(model, tested: dict, scan: dict) -> list:
    """Free untested parameters on which the NLL does not depend at the null point (tested parameters at their null
    values, the others at the start): probed over the scan grid if given, else at five points across finite bounds
    (or the start +-1 and +-10 times max(1, |start|) without them). |Delta NLL| <= FLAT_REL max(1, |NLL|) at every
    probe where the NLL can be evaluated (at least two): not identified under the null (the Davies problem). A probe
    whose NLL raises or is NaN says nothing about the dependence and is skipped (step-8 r2 N1: a width that the
    model refuses at its bound); an infinite NLL is a dependence."""
    ms = _plugin_import("model_spec")
    th0 = list(model.start)
    for n, v in tested.items():
        th0[model.index(n)] = float(v)
    f0 = model.nll(th0)
    if not math.isfinite(f0):
        return []
    units = parameter_units(model)
    out = []
    for p in model.parameters:
        if p.role == "fixed" or p.name in tested:
            continue
        i = model.index(p.name)
        if p.name in scan:
            probes = [float(v) for v in scan[p.name]]
        elif p.lower is not None and p.upper is not None:
            probes = [p.lower + (p.upper - p.lower) * t for t in (0.05, 0.25, 0.5, 0.75, 0.95)]
        else:
            s = max(units[i], abs(th0[i]))
            probes = [th0[i] + d * s for d in (-10.0, -1.0, 1.0, 10.0)]
            probes = [v for v in probes if p.inside(v)]
        diffs = []
        for v in probes:
            z = list(th0)
            z[i] = v
            try:
                fz = model.nll(z)
            except ms.ModelEvaluationError:   # the NLL cannot be evaluated there: no information, skipped
                continue
            if math.isnan(fz):
                continue
            diffs.append(abs(fz - f0) if math.isfinite(fz) else math.inf)
        if len(diffs) >= 2 and max(diffs) <= FLAT_REL * max(1.0, abs(f0)):
            out.append(p.name)
    return out


def toy_dataset(model, toy) -> dict:
    """The data blocks of one generated toy: main (a dict of blocks, or a list for the observed block) and the
    auxiliary observables in the model's aux block."""
    if isinstance(toy.main, dict):
        blocks = dict(toy.main)
    elif "observed" in model.blocks:
        blocks = {"observed": list(toy.main)}
    else:
        raise ComparisonError("the model's generator returns a list but the model has no observed block")
    aux_name = getattr(model._binding, "aux_block", None)
    if aux_name and toy.aux:
        blocks[aux_name] = list(toy.aux)
    return blocks


def toy_p_value(values, observed: float, failed: int, upper: bool = True) -> dict:
    """p = (1 + k + f) / (n + 1), k usable toys in the tail (T >= T_obs, or T <= T_obs with upper false), f failed
    toys counted in the tail; p over the usable toys and the bracket beside it."""
    n_ok = len(values)
    n = n_ok + failed
    k = sum(1 for v in values if (v >= observed if upper else v <= observed))
    return {"p_value": (1 + k + failed) / (n + 1), "p_value_usable": (1 + k) / (n_ok + 1) if n_ok else None,
            "bracket": [(1 + k) / (n + 1), (1 + k + failed) / (n + 1)], "exceedances": k, "n_toys": n,
            "n_usable": n_ok, "n_failed": failed, "tail": "upper" if upper else "lower",
            "p_value_rule": "(1 + k + f) / (n + 1), failed toys counted in the tail",
            "smallest_reportable_p": 1.0 / (n + 1)}


# ----------------------------------------------------------------------------- runs
class Run:
    """One CLI run: the options and one applicability context per operation (and part) it executes."""

    def __init__(self, args, options: dict, base_dir: Path):
        self.args, self.options, self.base_dir = args, options, base_dir
        self.contexts: list = []
        self.used: set[str] = set()
        self.model_items: list = []

    def context(self, op: str, part: str | None = None):
        ap = _plugin_import("applicability")
        decl = ap.load(ENTRY, op)
        if part:
            decl = dict(decl, method=f"{decl['method']}_{part}")
        own = {c["id"] for c in decl.get("conditions", [])}
        self.used |= own
        opts = dict(self.options, overrides=[o for o in self.options["overrides"] if o["condition"] in own])
        ctx = ap.Context(decl, opts, error=ComparisonError)
        self.contexts.append(ctx)
        return ctx

    def declared(self, name: str) -> bool:
        return any(d["name"] == name for d in self.options["declarations"])

    def check_overrides(self) -> None:
        unknown = sorted({o["condition"] for o in self.options["overrides"]} - self.used)
        if unknown:
            raise ComparisonError(f"override of {unknown}: no such applicability condition of the operations run")

    def model(self, entry, where: str):
        m = load_model(entry, where, bool(getattr(self.args, "allow_plugin", False)), self.base_dir)
        for it in m.ledger_items():
            same = [i for i in self.model_items if i["name"] == it["name"] and i["source"] == it["source"]]
            if same:   # one item per (name, source): the models it concerns in its evidence
                same[0]["evidence"]["models"].append(where)
                same[0]["optional"] = same[0].get("optional", True) and it.get("optional", True)
            else:
                self.model_items.append(dict(it, evidence={"models": [where]}))
        return m


def _toys(doc: dict, required: bool):
    t = doc.get("toys")
    if t is None:
        if required:
            raise ComparisonError("toys {n, seed, ensemble} are required")
        return None
    if not isinstance(t, dict) or set(t) - {"n", "seed", "ensemble"}:
        raise ComparisonError("toys is {n, seed, ensemble}")
    te = _plugin_import("toy_ensemble")
    n, seed, kind = t.get("n"), t.get("seed"), t.get("ensemble")
    if isinstance(n, bool) or not isinstance(n, int) or n < MIN_TOYS:
        raise ComparisonError(f"toys.n must be an integer >= {MIN_TOYS}")
    if n > MAX_TOYS:
        _plugin_import("_caps").refuse("toys", n, MAX_TOYS, ComparisonError, f"toys.n must be at most {MAX_TOYS}",
                                       "partitioning")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ComparisonError("toys.seed must be an integer (recorded)")
    if kind not in te.ENSEMBLES:
        raise ComparisonError(f"toys.ensemble must be one of {', '.join(te.ENSEMBLES)} (no default)")
    return {"n": n, "seed": seed, "ensemble": kind}


def _nested_problem(run: Run, doc: dict) -> tuple:
    """The model, the tested parameters and the Davies parameters with their grid, from a one-model input."""
    model = run.model({k: doc[k] for k in ("model", "data", "start", "generator") if k in doc}, "model")
    null = doc.get("null")
    if not isinstance(null, dict) or set(null) != {"fixed"} or not isinstance(null["fixed"], dict) or not null["fixed"]:
        raise ComparisonError("null is {fixed: {parameter: value}} with at least one tested parameter")
    free = [p.name for p in model.parameters if p.role != "fixed"]
    tested = {}
    for n, v in null["fixed"].items():
        if n not in free:
            raise ComparisonError(f"null.fixed.{n}: not a free parameter of the model ({free})")
        if not _finite_number(v) or not model.parameters[model.index(n)].inside(float(v)):
            raise ComparisonError(f"null.fixed.{n}: a finite value inside the parameter's bounds")
        tested[n] = float(v)
    if len(tested) == len(free):
        raise ComparisonError("the null holds every free parameter: nothing is left to fit")
    scan = doc.get("scan", {})
    if not isinstance(scan, dict):
        raise ComparisonError("scan maps parameters to lists of values")
    size = 1
    for n, vals in scan.items():
        if n not in free or n in tested:
            raise ComparisonError(f"scan.{n}: a free parameter that the null does not hold")
        p = model.parameters[model.index(n)]
        if not isinstance(vals, list) or not vals or not all(_finite_number(v) and p.inside(float(v)) for v in vals):
            raise ComparisonError(f"scan.{n}: a non-empty list of values inside the parameter's bounds")
        size *= len(vals)
    if size > MAX_SCAN:
        raise ComparisonError(f"the scan grid has {size} points; at most {MAX_SCAN}")
    declared = doc.get("unidentified_under_null", [])
    if not isinstance(declared, list) or not all(n in free and n not in tested for n in declared):
        raise ComparisonError("unidentified_under_null lists free parameters that the null does not hold")
    detected = detect_unidentified(model, tested, scan)
    davies = sorted(set(declared) | set(detected), key=free.index)
    if set(scan) - set(davies):
        raise ComparisonError(f"scan: {sorted(set(scan) - set(davies))} are identified under the null; scan only "
                              "parameters not identified under the null")
    return model, tested, davies, scan, {"declared": list(declared), "detected": detected}


def _common_fit_checks(ctx, st: dict) -> None:
    ctx.check("fits-converged", st["converged"],
              evidence={"null": st["null"].verdict.get("status"), "alternative": st["alternative"].verdict.get("status"),
                        "scan_points_failed": sum(1 for _, r in st["profile"] if not r.ok)})
    ctx.check("nesting-holds", st["nests"], evidence={"q_raw": st["q_raw"]})


def _fit_records(model, st: dict) -> dict:
    out = {"null": st["null"].record(model), "alternative": st["alternative"].record(model)}
    if st["profile"]:
        out["scan_profile"] = [{"point": list(pt), "q": (2.0 * (st["null"].nll - r.nll)), "converged": r.ok}
                               for pt, r in st["profile"]]
    return out


def asymptotic_reference(model, problem: Nested, null_fit: Fit, dataset=None) -> dict:
    """The chi-bar-square reference of q at the null fit: boundary parameters, information, weights."""
    import numpy as np
    k = len(problem.tested)
    units = dict(zip(model.names, parameter_units(model)))
    sides = {n: _on_bound(model.parameters[model.index(n)], v, units[n]) for n, v in problem.tested.items()}
    boundary = [n for n in problem.tested if sides[n]]
    nuis = [n for n in problem.free if n not in problem.tested and n not in problem.davies]
    nuis_on_bound = [n for n in nuis if _on_bound(model.parameters[model.index(n)],
                                                  null_fit.theta[model.index(n)], units[n])]
    names = [n for n in problem.free if n not in problem.davies]
    out = {"tested": list(problem.tested), "k": k, "boundary_parameters": boundary,
           "boundary_sides": {n: ("upper" if sides[n] > 0 else "lower") for n in boundary},
           "nuisances_on_bound": nuis_on_bound}
    H, _ = scaled_information(model, null_fit.theta, names, dataset)
    ev = np.linalg.eigvalsh(H) if np.all(np.isfinite(H)) else np.array([math.nan])
    pd = bool(np.all(np.isfinite(ev)) and ev.min() > EIG_REL * max(abs(ev.max()), 1e-300) and ev.min() > 0)
    out["information"] = {"parameters": names, "min_eigenvalue": float(ev.min()) if ev.size else None,
                          "max_eigenvalue": float(ev.max()) if ev.size else None, "positive_definite": pd}
    out["valid"] = pd and not nuis_on_bound and len(boundary) <= MAX_BOUNDARY
    if not out["valid"]:
        return out
    if boundary:
        V = np.linalg.inv(H)
        ib = [names.index(n) for n in boundary]
        # the cone of the alternative is F theta_B >= 0 with F = diag(-1 on upper-bounded parameters): the weights
        # are those of F Vb F (a correlation between an upper- and a lower-bounded parameter changes sign)
        F = np.diag([-1.0 if sides[n] > 0 else 1.0 for n in boundary])
        Vb = F @ V[np.ix_(ib, ib)] @ F
        w = chibar_weights(Vb)
        even = sum(w[0::2])
        if abs(sum(w) - 1.0) > WEIGHT_TOL or abs(even - 0.5) > WEIGHT_TOL:
            out["valid"] = False
            out["weights_rejected"] = w
            out["weights_check"] = {"sum": sum(w), "sum_even": even, "tolerance": WEIGHT_TOL}
            return out
        d = np.sqrt(np.diag(Vb))
        out["boundary_correlation"] = (Vb / np.outer(d, d)).tolist()
    else:
        w = [1.0]
    b = len(boundary)
    kind = "wilks" if b == 0 else ("half-mixture" if b == 1 else "chi-bar-square")
    out.update(kind=kind, weights=w, dof=[k - b + j for j in range(b + 1)],
               formula=" + ".join(f"{wj:.6g} chi2_{k - b + j}" for j, wj in enumerate(w)))
    return out


def run_toys(model, theta, toys: dict, evaluate, ctx, part: str | None = None):
    """Toys of the model at theta (toy_ensemble.run_model), evaluate(dataset) -> value or raises FitFailed. Records
    ensemble-consistency in ctx. Returns (values, failed, signature rows)."""
    te = _plugin_import("toy_ensemble")
    spec = te.EnsembleSpec(kind=toys["ensemble"], seed=toys["seed"], n_toys=toys["n"], failure_policy="report-bounds")
    gens, auxs = [], []

    def ev(toy, i):
        gens.append(list(toy.theta_gen))
        auxs.append(list(toy.aux))
        try:
            return evaluate(toy_dataset(model, toy))
        except FitFailed:
            raise te.ToyFailure("fit_failed") from None
    try:
        res = te.run_model(spec, model, theta, ev, aux_obs=model.aux_obs() or None)
    except te.EnsembleError as exc:
        raise ComparisonError(f"toys: {exc}") from None
    values = [r[2] for r in res["rows"] if r[1] == "ok"]
    failed = res["generated"] - len(values)
    cond = list(theta) if toys["ensemble"].startswith("conditional") else None
    item = ctx.ensemble(toys["ensemble"], aux=auxs or None, generation=gens or None, conditional=cond)
    if item is not None and part is not None:
        item["evidence"] = dict(item.get("evidence") or {}, generated_under=part)
    return values, failed, {"outcomes": res["outcomes"], "ensemble": res["ensemble"], "model": res.get("model")}


def _failures(ctx, failed: int, n: int) -> None:
    ctx.check("toy-failures-max", failed / n if n else 1.0, evidence=failed / n if n else None)


def op_likelihood_ratio(run: Run, doc: dict) -> dict:
    ctx = run.context("lrt")
    if "models" in doc:
        return _lrt_two_models(run, ctx, doc)
    toys = _toys(doc, required=False)
    model, tested, davies, scan, dav = _nested_problem(run, doc)
    if davies and not all(n in scan for n in davies):
        missing = [n for n in davies if n not in scan]
        raise ComparisonError(f"{missing} are not identified under the null (Davies): give scan.<parameter> with the "
                              "grid to maximize over")
    problem = Nested(model, tested, davies, scan)
    st = problem.statistic()
    _common_fit_checks(ctx, st)
    ctx.check("nested-null", True, evidence={"null_fixed": tested})
    out = {"operation": "lrt", "statistic": "q = 2 (NLL_0 - NLL_1)", "q_observed": st["q"],
           "tested": tested, "unidentified_under_null": dav, "fits": _fit_records(model, st)}
    if ctx.status() != "ok":
        return out
    ref = asymptotic_reference(model, problem, st["null"])
    out["reference"] = ref
    ctx.check("nuisance-interior", not ref["nuisances_on_bound"], evidence={"on_bound": ref["nuisances_on_bound"]})
    ctx.check("fisher-positive-definite", ref["information"]["positive_definite"],
              evidence=ref["information"]["min_eigenvalue"])
    ctx.check("chibar-dimension", len(ref["boundary_parameters"]), evidence=len(ref["boundary_parameters"]))
    if "weights_rejected" in ref:
        ctx.check("chibar-weights", False, evidence=ref["weights_check"])
    elif ref.get("valid"):
        ctx.check("chibar-weights", True, evidence={"sum": sum(ref["weights"])})
    route = None
    if davies:
        ctx.davies(davies, asymptotic_global=True)
        route = "lrt-toys"
    if any(ctx.fired.get(c) == "route" for c in ("nuisance-interior", "fisher-positive-definite", "chibar-dimension",
                                                  "chibar-weights")):
        route = "lrt-toys"
    if ref.get("valid") and "weights" in ref:
        p, rule = asymptotic_p(st["q"], ref["weights"], ref["dof"][0])
        if rule:
            out["p_value_rule"] = rule
        if davies:
            out["p_value_local"] = p
            out["local_note"] = (f"local p at the best scan point {_best_point(st)} with the scanned parameters held "
                                 "(fixed-position reference); not the global p-value (Davies)")
        else:
            out["p_value_asymptotic"] = p
            out["p_value"] = p
    if route is None:
        return out
    ctx.check("toys-for-route", toys is not None, evidence={"route": route})
    if toys is None:
        out["p_value"] = None
        out["route_not_run"] = route
        return out
    switched = op_likelihood_ratio_toys(run, doc, source="lrt")
    switched["routed_from_lrt"] = {k: out[k] for k in ("reference", "p_value_local", "local_note") if k in out}
    return switched


def _best_point(st: dict):
    best = None
    for pt, r in st["profile"]:
        if r is st["alternative"]:
            best = list(pt)
    return best


def _lrt_two_models(run: Run, ctx, doc: dict) -> dict:
    """Two separate model documents: the null is not shown to be the alternative with parameters held, so no
    chi-square reference is used: route to non-nested (toys under each hypothesis)."""
    models = doc.get("models")
    if not isinstance(models, dict) or set(models) != {"null", "alternative"}:
        raise ComparisonError("the two-model form of lrt is {models: {null: model, alternative: model}}")
    if "null" in doc:
        raise ComparisonError("give either null.fixed (one model) or models (two models), not both")
    ctx.check("nested-null", False, evidence={"input": "two model documents; nesting not declared"})
    toys = _toys(doc, required=False)
    ctx.check("toys-for-route", toys is not None, evidence={"route": "non-nested"})
    if toys is None:
        return {"operation": "lrt", "p_value": None, "route_not_run": "non-nested",
                "note": "no Wilks p-value for models not shown to be nested; give toys to run non-nested"}
    inner = dict(doc, models={"null": models["null"], "alternative": models["alternative"]})
    return op_non_nested(run, inner, source="lrt")


def op_likelihood_ratio_toys(run: Run, doc: dict, source: str | None = None) -> dict:
    ctx = run.context("lrt-toys")
    toys = _toys(doc, required=True)
    if "models" in doc:
        raise ComparisonError("lrt-toys takes one model with null.fixed; two models: non-nested")
    model, tested, davies, scan, dav = _nested_problem(run, doc)
    if davies and not all(n in scan for n in davies):
        missing = [n for n in davies if n not in scan]
        raise ComparisonError(f"{missing} are not identified under the null (Davies): give scan.<parameter> with the "
                              "grid that every toy maximizes over")
    problem = Nested(model, tested, davies, scan)
    st = problem.statistic()
    _common_fit_checks(ctx, st)
    out = {"operation": "lrt-toys", "statistic": "q = 2 (NLL_0 - NLL_1)" + (
        ", maximized over the scan grid" if davies else ""), "q_observed": st["q"], "tested": tested,
        "unidentified_under_null": dav, "fits": _fit_records(model, st)}
    if source:
        out["method_switched_from"] = source
    if ctx.status() != "ok":
        return out
    theta0 = list(st["null"].theta)

    def evaluate(ds):
        r = problem.statistic(ds, extra=[st["alternative"].theta])
        if not r["converged"] or not r["nests"]:
            raise FitFailed("toy fit")
        return r["q"]
    values, failed, rec = run_toys(model, theta0, toys, evaluate, ctx)
    _failures(ctx, failed, toys["n"])
    out["generation_point"] = dict(zip(model.names, theta0))
    out["toys"] = dict(toys, outcomes=rec["outcomes"])
    out.update(toy_p_value(values, st["q"], failed))
    out["toy_q_quantiles"] = _quantiles(values)
    if not davies:
        ref = asymptotic_reference(model, problem, st["null"])
        if ref.get("valid") and "weights" in ref:
            out["reference_asymptotic"] = {"kind": ref["kind"], "weights": ref["weights"], "dof": ref["dof"],
                                           "p_value": asymptotic_p(st["q"], ref["weights"], ref["dof"][0])[0],
                                           "note": "asymptotic reference shown beside the toy p-value"}
    return out


def _quantiles(values) -> dict | None:
    if not values:
        return None
    import numpy as np
    v = np.asarray(values, float)
    return {q: float(np.quantile(v, float(q))) for q in ("0.5", "0.9", "0.95", "0.99")}


def op_non_nested(run: Run, doc: dict, source: str | None = None) -> dict:
    ctx = run.context("non-nested")
    models_in = doc.get("models")
    if not isinstance(models_in, dict) or len(models_in) != 2:
        raise ComparisonError("models maps two labels to {model, data?, start?}")
    toys = _toys(doc, required=True)
    models = {lab: run.model(m, f"models.{lab}") for lab, m in models_in.items()}
    ok, ev = same_data(models)
    ctx.check("same-data", ok, evidence=ev)
    out = {"operation": "non-nested", "statistic": "T = 2 (NLL_A - NLL_B)", "models": list(models)}
    if source:
        out["method_switched_from"] = source
    if ctx.status() != "ok":
        out["reason"] = ("the two NLLs are not shown to be on the same data with the same constant-term convention: "
                         "the difference would carry the terms one of them drops")
        return out
    (la, ma), (lb, mb) = models.items()
    fa, fb = fit(ma, {}, None, [ma.start]), fit(mb, {}, None, [mb.start])
    ctx.check("fits-converged", fa.ok and fb.ok, evidence={la: fa.verdict.get("status"), lb: fb.verdict.get("status")})
    out["fits"] = {la: fa.record(ma), lb: fb.record(mb)}
    if ctx.status() != "ok":
        return out
    t_obs = 2.0 * (fa.nll - fb.nll)
    out["T_observed"] = t_obs
    out["orientation"] = f"T > 0 favours {lb}; T < 0 favours {la}"

    def evaluate(ds):
        ra, rb = fit(ma, {}, ds, [fa.theta, ma.start]), fit(mb, {}, ds, [fb.theta, mb.start])
        if not (ra.ok and rb.ok):
            raise FitFailed("toy fit")
        return 2.0 * (ra.nll - rb.nll)
    res = {}
    for k, (lab, m, f, upper) in enumerate(((la, ma, fa, True), (lb, mb, fb, False))):
        sub = run.context("non-nested", part=f"under-{lab}")
        sub_toys = dict(toys, seed=toys["seed"] + k)
        values, failed, rec = run_toys(m, f.theta, sub_toys, evaluate, sub, part=lab)
        _failures(sub, failed, toys["n"])
        res[lab] = dict(toy_p_value(values, t_obs, failed, upper=upper), generated_under=lab,
                        seed=sub_toys["seed"], outcomes=rec["outcomes"], toy_T_quantiles=_quantiles(values))
    out["calibration"] = res
    out["p_values"] = {la: res[la]["p_value"], lb: res[lb]["p_value"]}
    out["note"] = (f"p under {la} is P(T >= T_obs | {la}) (large T disfavours {la}); p under {lb} is "
                   f"P(T <= T_obs | {lb}); both are reported, neither is a chi-square p-value")
    out["toys"] = toys
    return out


def op_information_criteria(run: Run, doc: dict) -> dict:
    ctx = run.context("information-criteria")
    models_in = doc.get("models")
    if not isinstance(models_in, dict) or len(models_in) < 2:
        raise ComparisonError("models maps two or more labels to {model, data?, start?}")
    n_obs = doc.get("n_obs")
    if n_obs is not None and (isinstance(n_obs, bool) or not isinstance(n_obs, int) or n_obs < 1):
        raise ComparisonError("n_obs is a positive integer (the number of independent observations)")
    models = {lab: run.model(m, f"models.{lab}") for lab, m in models_in.items()}
    ok, ev = same_data(models)
    ctx.check("same-data", ok, evidence=ev)
    out = {"operation": "information-criteria", "models": {}}
    if ctx.status() != "ok":
        out["reason"] = "the NLLs are not shown to be on the same data with the same constant-term convention"
        return out
    fits = {lab: fit(m, {}, None, [m.start]) for lab, m in models.items()}
    ctx.check("fits-converged", all(f.ok for f in fits.values()),
              evidence={lab: f.verdict.get("status") for lab, f in fits.items()})
    on_bound = {lab: f.active for lab, f in fits.items() if f.active}
    ctx.check("ic-interior", not on_bound, evidence={"on_bound": on_bound})
    points = {lab: len(m.blocks["y"]) for lab, m in models.items()
              if (m.doc.get("nll") or {}).get("family") == "gaussian-chi2" and isinstance(m.blocks.get("y"), list)}
    mismatch = {lab: n for lab, n in points.items() if n_obs is not None and n != n_obs}
    ctx.check("ic-sample-size", n_obs is not None and not mismatch,
              evidence={"n_obs": n_obs, "data_points": points, "differs_from_data_points": mismatch})
    rows = {}
    for lab, m in models.items():
        k = sum(1 for p in m.parameters if p.role != "fixed")
        nll = fits[lab].nll
        r = {"k": k, "nll": nll, "aic": 2 * k + 2 * nll, "fit": fits[lab].record(m)}
        if n_obs is not None:
            r["bic"] = k * math.log(n_obs) + 2 * nll
            r["aicc"] = r["aic"] + 2 * k * (k + 1) / (n_obs - k - 1) if n_obs > k + 1 else None
        rows[lab] = r
    for key in ("aic", "aicc", "bic"):
        vals = {lab: r.get(key) for lab, r in rows.items()}
        if any(v is None for v in vals.values()):
            continue
        best = min(vals.values())
        for lab in rows:
            rows[lab][f"delta_{key}"] = vals[lab] - best
    wsum = sum(math.exp(-0.5 * r["delta_aic"]) for r in rows.values())
    for r in rows.values():
        r["akaike_weight"] = math.exp(-0.5 * r["delta_aic"]) / wsum
    out["models"] = rows
    out["n_obs"] = n_obs
    out["note"] = ("heuristics for ranking models by fit quality and complexity, not tests: no p-value and no "
                   "probability that a model is true; BIC approximates a Bayes factor only under unit-information "
                   "priors (inference-recipes.md Model comparison)")
    return out


def _units(model, decl):
    """(split blocks, square blocks, n units) of a model for cross-validation."""
    impl = ((model.doc.get("nll") or {}).get("implementation") or {}) if isinstance(model.doc.get("nll"), dict) else {}
    builtin_chi2 = impl.get("kind") == "builtin" and str(impl.get("ref", "")).startswith("gaussian-chi2/")
    if decl is None:
        if not builtin_chi2:
            raise ComparisonError("cross-validation needs data units: a gaussian-chi2 builtin (x, y, cov), or units "
                                  "{split, square} naming the data blocks of a plugin NLL")
        split, square = ["x", "y"], ["cov"]
    else:
        if not isinstance(decl, dict) or set(decl) - {"split", "square"} or not isinstance(decl.get("split"), list) \
                or not decl["split"]:
            raise ComparisonError("units is {split: [block, ...], square?: [block, ...]}")
        split, square = list(decl["split"]), list(decl.get("square", []))
    shapes = model.shapes
    for b in split + square:
        if b not in shapes:
            raise ComparisonError(f"units: {b!r} is not a data block of the model ({sorted(shapes)})")
    n = shapes[split[0]][0] if shapes[split[0]] else None
    if n is None or any(not shapes[b] or shapes[b][0] != n for b in split) or \
            any(shapes[b] != [n, n] for b in square):
        raise ComparisonError("units: the split blocks need a common leading length n and the square blocks n x n")
    return split, square, n, builtin_chi2


def _subset(model, split, square, idx) -> dict:
    import numpy as np
    out = {}
    for name, flat in model.blocks.items():
        arr = np.asarray(flat, float).reshape(model.shapes[name])
        if name in split:
            out[name] = arr[idx].tolist()
        elif name in square:
            out[name] = arr[np.ix_(idx, idx)].tolist()
        else:
            out[name] = arr.tolist()
    return out


def op_cross_validation(run: Run, doc: dict) -> dict:
    import numpy as np
    ms = _plugin_import("model_spec")
    ctx = run.context("cross-validation")
    models_in = doc.get("models")
    if not isinstance(models_in, dict) or len(models_in) < 2:
        raise ComparisonError("models maps two or more labels to {model, data?, start?}")
    folds, seed = doc.get("folds"), doc.get("seed")
    if isinstance(folds, bool) or not isinstance(folds, int) or isinstance(seed, bool) or not isinstance(seed, int):
        raise ComparisonError("folds (an integer K) and seed (an integer) are required")
    models = {lab: run.model(m, f"models.{lab}") for lab, m in models_in.items()}
    units = {lab: _units(m, doc.get("units")) for lab, m in models.items()}
    n = {u[2] for u in units.values()}
    if len(n) != 1:
        raise ComparisonError("the models have different numbers of data units")
    n = n.pop()
    ctx.check("folds-min", 2 <= folds <= n, evidence={"folds": folds, "units": n})
    ok, ev = same_data(models)
    ctx.check("same-data", ok, evidence=ev)
    out = {"operation": "cross-validation", "folds": folds, "seed": seed, "units": n}
    if ctx.status() != "ok":
        out["reason"] = "the NLLs are not shown to be on the same data with the same constant-term convention"
        return out
    indep, evid = True, {}
    for lab, m in models.items():
        split, square, _, builtin = units[lab]
        if square:
            off = 0.0
            for b in square:
                a = np.asarray(m.blocks[b], float).reshape(m.shapes[b])
                off = max(off, float(np.max(np.abs(a - np.diag(np.diag(a))))))
            evid[lab] = {"max_off_diagonal": off}
            indep = indep and off == 0.0
        if not builtin:
            evid[lab] = dict(evid.get(lab, {}), declared=run.declared("independent-units"))
            indep = indep and run.declared("independent-units")
    ctx.check("independent-units", indep, evidence=evid)
    if ctx.status() != "ok":
        out["reason"] = ("held-out units must be independent of the training units: a correlated covariance (or an "
                         "undeclared plugin) leaks information between folds")
        return out
    order = np.random.default_rng(seed).permutation(n)
    parts = [sorted(int(i) for i in p) for p in np.array_split(order, folds)]
    rows = {lab: [] for lab in models}
    failed = {}
    for k, fold in enumerate(parts):
        held_out = set(fold)
        train = [i for i in range(n) if i not in held_out]
        for lab, m in models.items():
            split, square, _, _ = units[lab]
            try:
                m_tr = ms.from_document(m.doc, allow_plugin=bool(getattr(run.args, "allow_plugin", False)),
                                        base_dir=run.base_dir, dataset=_subset(m, split, square, train))
                m_te = ms.from_document(m.doc, allow_plugin=bool(getattr(run.args, "allow_plugin", False)),
                                        base_dir=run.base_dir, dataset=_subset(m, split, square, fold))
            except ms.ModelSpecError as exc:
                raise ComparisonError(f"models.{lab}: fold {k}: {exc}") from None
            m_tr.start = list(m.start)
            r = fit(m_tr, {}, None, [m.start])
            if not r.ok:
                failed.setdefault(lab, []).append(k)
            rows[lab].append(m_te.nll(r.theta))
    ctx.check("fits-converged", not failed, evidence={"failed_folds": failed})
    scores = {lab: math.fsum(v) for lab, v in rows.items()}
    best = min(scores, key=scores.get)
    res = {}
    for lab, v in rows.items():
        d = np.asarray(v) - np.asarray(rows[best])
        se = float(math.sqrt(folds * d.var(ddof=1))) if folds > 1 else None
        res[lab] = {"cv_nll": scores[lab], "per_fold_nll": v, "delta_to_best": float(d.sum()),
                    "delta_standard_error": se}
    out.update(models=res, best=best, fold_units=parts,
               note=("K-fold predictive -ln L of held-out units at the training fit (lower is better); the standard "
                     "error of a difference is sqrt(K var(per-fold differences)); a score for ranking, not a test"))
    return out


def op_bayes_factor(args) -> int:
    """bayes_diagnostics.py bayes-factor on the same input, in process (INF-3)."""
    import importlib
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    bd = importlib.import_module("bayes_diagnostics")
    ns = argparse.Namespace(cmd="bayes-factor", input=args.input, extension_registry=args.extension_registry,
                            allow_plugin=args.allow_plugin, applicability=args.applicability)
    return bd._engine_main(ns)


RUNNERS = {"lrt": op_likelihood_ratio, "lrt-toys": op_likelihood_ratio_toys, "non-nested": op_non_nested,
           "information-criteria": op_information_criteria, "cross-validation": op_cross_validation}


_RESULT_RANK = {"pass": 0, "not-checked": 1, "inconclusive": 2, "fail": 3}


def _merge_item(ledger: list, it: dict) -> None:
    """Append a ledger item; a shared condition met again (the ensembles of the two non-nested hypotheses) becomes one
    item (a ledger holds one item per name and source) with the worse result and every evidence in evidence.parts."""
    for k, old in enumerate(ledger):
        if old["name"] == it["name"] and old["source"] == it["source"]:
            parts = old["evidence"]["parts"] if isinstance(old.get("evidence"), dict) and "parts" in old["evidence"] \
                else [old.get("evidence")]
            worse = it if _RESULT_RANK.get(it.get("result"), 1) > _RESULT_RANK.get(old.get("result"), 1) else old
            ledger[k] = dict(worse, evidence={"parts": parts + [it.get("evidence")]})
            return
    ledger.append(it)


def finish(run: Run, result: dict) -> dict:
    """The ledgers of every operation run (the routing one first), the model-spec items, warnings, worst status."""
    ledger, warnings, status, reasons = [], [], "ok", []
    for ctx in run.contexts:
        part = ctx.finish({"status": "ok"})
        for it in part["assumption_ledger"]:
            _merge_item(ledger, it)
        warnings += [w for w in part.get("warnings", []) if w not in warnings]
        status = ctx.status(status)
        reasons += [r for r in part.get("incomplete_reasons", []) if r not in reasons]
    ledger += run.model_items   # model-spec items (result not-checked): the publication gate holds the blocking ones
    result["status"] = status
    result["assumption_ledger"] = ledger
    if warnings:
        result["warnings"] = warnings
    if reasons:
        result["incomplete_reasons"] = reasons
    return result


def execute(args, doc: dict, options: dict, base_dir: Path) -> dict:
    """Run one operation on a parsed input document. Raises ComparisonError for a rejected input and
    DeclarationMissing when the declaration is missing."""
    if not isinstance(doc, dict):
        raise ComparisonError("the input is a JSON object")
    one = {"model", "data", "start", "generator", "null", "scan", "unidentified_under_null", "toys"}
    allowed = {"lrt": one if "models" not in doc else {"models", "toys"}, "lrt-toys": one,
               "non-nested": {"models", "toys"}, "information-criteria": {"models", "n_obs"},
               "cross-validation": {"models", "folds", "seed", "units"}}[args.command]
    unknown = sorted(set(doc) - allowed)
    if unknown:
        raise ComparisonError(f"unknown key(s) {unknown} for {args.command} (module --help)")
    run = Run(args, options, base_dir)
    ms = _plugin_import("model_spec")
    try:
        result = RUNNERS[args.command](run, doc)
    except ms.ModelEvaluationError as exc:
        result = {"operation": args.command, "error": f"the NLL failed: {exc}"}
        ctx = run.contexts[-1] if run.contexts else run.context(args.command)
        if "fits-converged" in ctx.conditions:
            ctx.check("fits-converged", False, evidence={"error": str(exc)})
    run.check_overrides()
    out = finish(run, result)
    out.update(_plugin_import("_caps").report())
    return out


def _json_safe(x):
    """NaN and infinities as null (strict JSON parsers refuse NaN)."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_safe(v) for v in x]
    try:
        import numpy as np
        if isinstance(x, np.generic):
            return _json_safe(x.item())
        if isinstance(x, np.ndarray):
            return _json_safe(x.tolist())
    except ImportError:
        pass
    return x


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"lrt": "nested likelihood ratio with the Wilks / boundary / chi-bar-square reference",
             "lrt-toys": "nested likelihood ratio calibrated by toys under the null (Davies scans too)",
             "non-nested": "two non-nested models: toy-calibrated likelihood ratio under each hypothesis",
             "information-criteria": "AIC, AICc, BIC and Akaike weights (heuristics, not tests)",
             "cross-validation": "K-fold predictive NLL of independent data units (a score, not a test)",
             "bayes-factor": "Bayes factor: bayes_diagnostics.py bayes-factor on the same input (INF-3)"}
    for name in COMMANDS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        g.add_argument("--allow-plugin", action="store_true", help="run plugin NLLs (your Python code)")
        if name == "bayes-factor":
            g.add_argument("--extension-registry", help="extension-registry/1 file of user priors and samplers")
        else:
            _plugin_import("_caps").add_argument(g)
        _plugin_import("applicability").add_argument(g)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        print(json.dumps({"label": LABEL, "status": "incomplete",
                          "error": "NumPy and SciPy are required: pip install numpy scipy"}))
        return 3
    if args.command == "bayes-factor":
        return op_bayes_factor(args)
    caps = _plugin_import("_caps")
    ap = _plugin_import("applicability")
    caps.allow_outside(args.allow_outside_validated_range)
    try:
        options = ap.read_options(args.applicability, ComparisonError)
        doc = read_json(args.input)
        out = execute(args, doc, options, Path(args.input).resolve().parent)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except (ComparisonError, ap.ApplicabilityError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "operation": args.command, "error": str(exc)}))
        return 2
    print(json.dumps(_json_safe({"label": LABEL, **out}), indent=1, default=float, allow_nan=False))
    from core.status import exit_code
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
