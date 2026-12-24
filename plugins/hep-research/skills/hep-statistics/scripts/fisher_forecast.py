#!/usr/bin/env python3
"""Fisher forecasts for experiment design: Fisher matrix, marginal errors and degenerate directions (hep-statistics UNC-5).

Needs NumPy. Every output is labeled `projection` (a core artifact status): a forecast, never a result; a
statistical-result written from it (result_artifact.py carries the label) fails the publication gate (gate.projection).

forecast --spec FILE [--poi NAME] [--k 2,4,10] [--toys N --seed S] [--tau-approx T] [--applicability FILE]
The spec (JSON) gives the expected information at a parameter point theta0 in one of four forms:
  linear-gaussian   {"parameters": [names], "design_matrix": A (n x p), "covariance": C (n x n)}: mu = A theta
                    exactly; F = A^T C^-1 A is the exact information (the linear Gaussian model, whose analytic
                    result is the acceptance oracle of the plan).
  jacobian-gaussian {"parameters", "jacobian": J, "covariance": C}: a linearization J = d mu / d theta at theta0
                    of a model the tool cannot see; F = J^T C^-1 J. Linearity is not checked (ledger not-checked).
  jacobian-poisson  {"parameters", "jacobian": J, "expected": nu}: Poisson counts with expectations nu > 0 at theta0;
                    F = J^T diag(1 / nu) J. Linearity is not checked.
  model-spec        {"model": a model-spec/1 document (or "model_file": path relative to the spec), "dataset":
                    {blocks} (gaussian-chi2 needs x and cov; y is replaced), "theta0": {name: value} (default: the
                    parameter table's init)}: the builtins binned-poisson (card form) and gaussian-chi2/<family> of
                    core/stats/model_spec.py. The expected data at theta0 (Asimov) replace the document's data
                    (its nll.data_sha256 is dropped for the forecast); fixed parameters stay at their value. The data
                    information comes from the central-difference Jacobian of the expected counts (Poisson) or the
                    prediction (chi2); each constraint of a card adds its information (Gaussian and log-normal 1,
                    Poisson tau / theta0 with tau = 1 / width^2).
  Common optional keys: "theta0" {name: value} (jacobian and linear forms: only for relative errors), "priors"
  {name: Gaussian width} (external constraints added to F), "prior_ranges" {name: [lo, hi]} (bounded uniform priors:
  sigma_prior = (hi - lo) / sqrt(12) for the information gain and the identifiability measures of
  core/simcal/identify.py; also the box of the degeneracy screen), "covariance_fixed" (gaussian forms: the part of
  the covariance that does not shrink with the exposure, n x n or 0; required with --k). One convention for every
  Gaussian form: the given covariance ("covariance" of the linear and jacobian forms, dataset.cov of gaussian-chi2) is
  the TOTAL covariance at the current exposure (k = 1), and covariance_fixed is the part of it that stays; at k the
  covariance is (C - C_fixed) / k + C_fixed, so covariance_fixed never changes the k = 1 forecast.
Output: the Fisher matrix (the data part and the fixed part of constraints and priors), Sigma = F^-1, marginal errors
(every other parameter profiled), conditional errors (the others fixed), the correlation matrix, the eigen screen of
degeneracy.py (condition number, flat directions: an eigenvalue below 1e-10 of the largest, or a 1-sigma half-width
beyond half the prior box), the information gain sigma_marginal / sigma_prior, --poi: expected_relative_uncertainty
= sigma_poi / |theta0_poi| (what hep-detector's design evaluation reads back, below), --k: projections at k times the
exposure (the data information scales by k, constraints, priors and covariance_fixed do not; with statistical
information alone this is project_uncertainty.py's statistical-like class, sigma / sqrt(k)).
Nonlinear models (section "Correctness conditions" of UNC-5): the Asimov -ln L is evaluated at theta0 +- 1 sigma along
each eigen-direction of Sigma; a quadratic model gives exactly 0.5. The largest relative departure |Delta - 0.5| / 0.5
is the asimov-quadratic condition (threshold 0.1 [Proposal], on_fail calibrate). Calibration: --toys N --seed S
(model-spec form) generates N toys at theta0 with the model's generator (binned-poisson: conditional-fluctuated-aux on
the Asimov data, so constraints fluctuate; gaussian-chi2: plug-in; priors fluctuate around theta0), fits each (damped
Newton, core/stats/fit_diagnostics.py, in u = x / sigma with sigma the Fisher conditional error at theta0, not centred,
a bound mapping back to itself exactly, and once more in parameter units when that fails; a fit counts only when its
minimum is resolved above the rounding of -ln L, otherwise the toy fails; with theta0 on or within one error of a
lower or upper bound the fits start one error inside; a fit that fails on a bound counts when the refit on the bound is
not higher and the KKT derivative, taken in error units with the bound shifted to 0, is >= -1e-4 (a valid boundary
minimum); when that derivative points inside, one refit from the point it names) and compares each forecast error with the toy standard deviation by the R1
approximation rule (|sigma_F / sigma_toys - 1| <= tau + z_{1-alpha/(2m)} sigma_comb, tau = --tau-approx, alpha = 0.05,
m = the number of compared parameters, sigma_comb the relative error of the toy spread with its kurtosis): holds ->
calibrated, the Fisher errors stand; fails -> method-switched, forecast_errors are the toy spreads; too few toys for
power 0.8 at tau -> undecided, incomplete (exit 3). More than 1% failed toy fits [Proposal] -> failed (exit 1).
Without --toys a failing asimov-quadratic leaves the run incomplete (exit 3). A degenerate Fisher matrix (no inverse)
gives no marginal error (null) and warns. Conditions, thresholds and overrides: the applicability declaration in
contracts/tool_contracts/fisher_forecast.json (through core/stats/applicability_table.json), printed as
"assumption_ledger"; --applicability FILE gives overrides (references/applicability.md).

Design evaluation (hep-detector): write the output into a statistical-result with result_artifact.py --paradigm
likelihood-only --label asimov (it keeps `projection`); design_estimates.py precision-from-result reads its
results.expected_relative_uncertainty, and evaluate_design.py run --figure-of-merit expected-precision --fidelity F3
uses it (skills/hep-detector/references/system-design-workflow.md).
Exit codes: 0 ok; 1 failed (toy fits failed); 2 rejected input (malformed spec, non-positive-definite covariance, a
non-positive expected count, an unsupported model family; a refusal of the Fisher algebra, as JSON); 3 incomplete (calibration not done, or undecided; or the
applicability declaration is missing).
Run: python3 <plugin root>/skills/hep-statistics/scripts/fisher_forecast.py forecast --spec spec.json --poi mu --k 2,4
Importable: forecast(spec, base_dir=None, poi=None, ks=(), toys=0, seed=None, tau=0.1) -> (result, context inputs).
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
import copy
import json
import math
import sys
from pathlib import Path

try:  # --help works without NumPy; main() refuses to run without it
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
try:  # importing this module changes sys.path only when the plugin root is not importable yet
    import core.stats  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core import trace  # noqa: E402
from core.stats import applicability  # noqa: E402
from core.status import add_status_argument  # noqa: E402

LABEL = "projection"
ENTRY = "skills/hep-statistics/scripts/fisher_forecast.py"  # key of the declarations in the applicability table
FORMS = ("linear-gaussian", "jacobian-gaussian", "jacobian-poisson", "model-spec")
MAX_PARAMS = 50
MAX_ROWS = 20_000
MAX_TOYS = 100_000
MAX_K = 1e6
TOY_KIND = {"binned-poisson": "conditional-fluctuated-aux", "gaussian-chi2": "plug-in"}
DEFINITION = ("Cramer-Rao forecast at theta0: Sigma = F^-1 of the expected (Asimov) information of -ln L; marginal "
              "errors profile every other free parameter, conditional errors fix them; local and quadratic by "
              "construction (a projection, not a result)")
NOTE = ("a projection, not a result: labeled 'projection', it cannot pass the publication gate; the forecast is the "
        "best case of an unbiased estimator at theta0 and says nothing about systematics the input does not declare")


class ForecastError(ValueError):
    """A refused input (exit 2)."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"label": LABEL, "status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _num(x, what: str, positive: bool = False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or (positive and x <= 0):
        raise ForecastError(f"{what} must be a finite number{' > 0' if positive else ''}")
    return float(x)


def _names(x) -> list:
    if (not isinstance(x, list) or not x or len(x) > MAX_PARAMS
            or not all(isinstance(n, str) and n.strip() for n in x) or len(set(x)) != len(x)):
        raise ForecastError(f"parameters must be 1..{MAX_PARAMS} distinct non-empty names")
    return list(x)


def _matrix(x, what: str, rows: int | None = None, cols: int | None = None):
    if not isinstance(x, list) or not x or not all(isinstance(r, list) and r for r in x):
        raise ForecastError(f"{what} must be a matrix (a list of rows of numbers)")
    if len(x) > MAX_ROWS:
        raise ForecastError(f"{what} has more than {MAX_ROWS} rows")
    a = np.array([[_num(v, what) for v in r] for r in x], dtype=float) if all(
        len(r) == len(x[0]) for r in x) else None
    if a is None:
        raise ForecastError(f"{what} has rows of different lengths")
    if (rows is not None and a.shape[0] != rows) or (cols is not None and a.shape[1] != cols):
        raise ForecastError(f"{what} is {a.shape[0]} x {a.shape[1]}, expected {rows or a.shape[0]} x {cols or a.shape[1]}")
    return a


def _named(d, what: str, names: list, check) -> dict:
    if d is None:
        return {}
    if not isinstance(d, dict):
        raise ForecastError(f"{what} must be an object {{parameter: value}}")
    unknown = sorted(set(d) - set(names))
    if unknown:
        raise ForecastError(f"{what} names unknown parameters {unknown}")
    return {k: check(v, f"{what}.{k}") for k, v in d.items()}


def _range(v, what):
    if not isinstance(v, list) or len(v) != 2:
        raise ForecastError(f"{what} must be [lo, hi]")
    lo, hi = _num(v[0], what), _num(v[1], what)
    if not hi > lo:
        raise ForecastError(f"{what} needs hi > lo")
    return [lo, hi]


# ------------------------------------------------------------------------------------------------ the forms
class Problem:
    """One forecast problem: the free-parameter names, theta0, the information at k = 1 (data part, and the fixed
    part of the model's constraints), at_k(k, prior_info) -> the total information at k times the exposure, the
    Asimov -ln L over the free parameters (None for the jacobian forms) and the toy hooks (model-spec form)."""

    def __init__(self, names, theta0, data_info, at_k, nll=None, model=None, family=None, constraint_info=None):
        self.names, self.theta0 = names, theta0
        self.data_info = data_info
        self.constraint_info = constraint_info if constraint_info is not None else np.zeros_like(data_info)
        self.at_k = at_k
        self.nll = nll
        self.model, self.family = model, family
        self.min_expected = None
        self.toy = None                 # (full-theta builder, free indices, full theta0) for the model-spec form


def _gaussian_parts(spec, names, jac, ks_needed):
    n = jac.shape[0]
    cov = _matrix(spec.get("covariance"), "covariance", n, n)
    cf_raw = spec.get("covariance_fixed")
    if cf_raw is None and ks_needed:
        raise ForecastError("--k with a Gaussian form needs covariance_fixed: the part of the covariance that does not "
                            "shrink with the exposure (n x n, or 0 when the whole covariance is statistical); there is "
                            "no default")
    cf = np.zeros((n, n)) if cf_raw in (None, 0, 0.0) and not isinstance(cf_raw, bool) else _matrix(
        cf_raw, "covariance_fixed", n, n)
    from core.stats import fisher as FI
    stat = cov - cf                    # covariance is the total at k = 1; covariance_fixed is the part that stays
    try:
        FI.check_covariance(cov, n, "covariance (the total at the current exposure)")
        if np.any(cf):
            FI.check_covariance(stat, n, "covariance - covariance_fixed (the statistical part)")
        info_data = FI.fisher_gaussian(jac, cov)
    except FI.FisherError as exc:
        raise ForecastError(str(exc)) from None

    def at_k(k, prior_info):
        return FI.fisher_gaussian(jac, stat / k + cf) + prior_info
    return info_data, at_k, cov


def _linear(spec, form, ks_needed):
    names = _names(spec.get("parameters"))
    key = "design_matrix" if form == "linear-gaussian" else "jacobian"
    jac = _matrix(spec.get(key), key, cols=len(names))
    theta0 = _named(spec.get("theta0"), "theta0", names, _num)
    th0 = np.array([theta0.get(n, 0.0) for n in names])
    if form == "jacobian-poisson":
        from core.stats import fisher as FI
        nu = spec.get("expected")
        if not isinstance(nu, list) or len(nu) != jac.shape[0]:
            raise ForecastError(f"expected must list {jac.shape[0]} expected counts")
        nu = np.array([_num(v, "expected") for v in nu])
        try:
            info_data = FI.fisher_poisson(jac, nu)
        except FI.FisherError as exc:
            raise ForecastError(str(exc)) from None
        prob = Problem(names, th0, info_data, lambda k, prior: k * info_data + prior)
        prob.min_expected = float(nu.min())
        return prob
    info_data, at_k, ctot = _gaussian_parts(spec, names, jac, ks_needed)
    prob = Problem(names, th0, info_data, at_k)
    if form == "linear-gaussian":
        cinv = np.linalg.inv(ctot)

        def nll(x):
            r = jac @ (np.asarray(x, dtype=float) - th0)
            return 0.5 * float(r @ cinv @ r)
        prob.nll = nll
    return prob


def _model_spec(spec, base_dir):
    from core.stats import model_spec as MS
    doc = spec.get("model")
    if doc is None and isinstance(spec.get("model_file"), str):
        path = Path(spec["model_file"])
        path = path if path.is_absolute() or base_dir is None else Path(base_dir) / path
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ForecastError(f"cannot read model_file {path}: {exc}") from None
    if not isinstance(doc, dict):
        raise ForecastError("the model-spec form needs model (a model-spec/1 document) or model_file")
    doc = copy.deepcopy(doc)
    nll_block = doc.get("nll") if isinstance(doc.get("nll"), dict) else None
    if nll_block is not None:
        nll_block.pop("data_sha256", None)      # the forecast binds the Asimov data, not the document's
        impl = nll_block.get("implementation") or {}
        ref = impl.get("ref") if impl.get("kind") == "builtin" else None
    else:
        ref = "binned-poisson" if "channels" in doc else None
    if not isinstance(ref, str) or not (ref == "binned-poisson" or ref.startswith("gaussian-chi2/")):
        raise ForecastError("the model-spec form supports the builtins binned-poisson and gaussian-chi2/<family>: "
                            "other families have no Asimov expectation here (give a jacobian form instead)")
    blocks = spec.get("dataset") or {}
    if not isinstance(blocks, dict):
        raise ForecastError("dataset must be an object of data blocks")
    try:
        params = MS.parameters_from(doc["parameters"]) if "parameters" in doc else MS._card_parameters(doc)
    except (MS.ModelSpecError, KeyError, TypeError, ValueError) as exc:
        raise ForecastError(f"model parameters: {exc}") from None
    all_names = [p.name for p in params]
    free = [i for i, p in enumerate(params) if p.role != "fixed"]
    names = [all_names[i] for i in free]
    if not names or len(names) > MAX_PARAMS:
        raise ForecastError(f"the model needs 1..{MAX_PARAMS} free parameters")
    theta0 = _named(spec.get("theta0"), "theta0", all_names, _num)
    full0 = [theta0.get(p.name, p.init) for p in params]
    for p, v in zip(params, full0):
        if not p.inside(v):
            raise ForecastError(f"theta0 {p.name} = {v} is outside the parameter's bounds")
    lower = [params[i].lower if getattr(params[i], "lower", None) is not None else None for i in free]
    upper = [params[i].upper if getattr(params[i], "upper", None) is not None else None for i in free]

    def full(x):
        z = list(full0)
        for a, i in enumerate(free):
            z[i] = float(x[a])
        return z

    from core.stats import fisher as FI
    x0 = np.array([full0[i] for i in free])
    try:
        if ref == "binned-poisson":
            family = "binned-poisson"
            card = MS._Card(doc, params)
            nu0 = np.array(card.expected(full0))
            jac = FI.jacobian(lambda x: card.expected(full(x)), x0, lower, upper)
            used = (nu0 > 0) | np.any(jac != 0, axis=1)
            if np.any(nu0[used] <= 0):
                raise ForecastError("a bin with zero expectation at theta0 depends on the parameters: the Poisson "
                                    "information is undefined there")
            info_data = FI.fisher_poisson(jac[used], nu0[used])
            cons = np.zeros((len(names), len(names)))
            aux0 = {}
            for i, form, w in card.constraints:
                aux0[all_names[i]] = full0[i]
                if i in free:
                    a = free.index(i)
                    if form == "poisson":
                        if not full0[i] > 0:
                            raise ForecastError(f"{all_names[i]}: a Poisson constraint needs theta0 > 0")
                        cons[a, a] += 1.0 / (w * w) / full0[i]
                    else:
                        cons[a, a] += 1.0
            dataset = {"observed": nu0.tolist(), "aux": aux0}
            min_expected = float(nu0[used].min()) if np.any(used) else None
        else:
            family = "gaussian-chi2"
            fam = ref.split("/", 1)[1]
            for k in ("x", "cov"):
                if k not in blocks:
                    raise ForecastError(f"gaussian-chi2 needs the data block {k} in dataset")
            xs = [_num(v, "dataset.x") for v in blocks["x"]]
            n = len(xs)
            flat = blocks["cov"]
            flat = [v for r in flat for v in r] if flat and isinstance(flat[0], list) else list(flat)
            if len(flat) != n * n:
                raise ForecastError("dataset.cov must be n x n")
            cov = np.array([_num(v, "dataset.cov") for v in flat]).reshape(n, n)
            pred = lambda x: MS.chi2_prediction(fam, full(x), xs)  # noqa: E731
            jac = FI.jacobian(pred, x0, lower, upper)
            cf_raw = spec.get("covariance_fixed")
            cf = np.zeros((n, n)) if cf_raw in (None, 0, 0.0) and not isinstance(cf_raw, bool) else _matrix(
                cf_raw, "covariance_fixed", n, n)
            stat = cov - cf
            FI.check_covariance(cov, n, "dataset.cov")
            if np.any(cf):
                FI.check_covariance(stat, n, "dataset.cov - covariance_fixed (the statistical part)")
            info_data = FI.fisher_gaussian(jac, cov)
            cons = np.zeros((len(names), len(names)))
            dataset = {"x": xs, "y": list(MS.chi2_prediction(fam, full0, xs)), "cov": cov.reshape(-1).tolist()}
            min_expected = None
        model = MS.from_document(doc, dataset=dataset)
    except FI.FisherError as exc:
        raise ForecastError(str(exc)) from None
    except MS.ModelSpecError as exc:
        raise ForecastError(f"model: {exc}") from None
    nll0 = model.nll(full0)

    def nll(x):
        return model.nll(full(x)) - nll0

    if family == "binned-poisson":
        at_k = lambda k, prior: k * info_data + cons + prior  # noqa: E731
    else:
        at_k = lambda k, prior: FI.fisher_gaussian(jac, stat / k + cf) + prior  # noqa: E731
    prob = Problem(names, x0, info_data, at_k, nll=nll, model=model, family=family, constraint_info=cons)
    prob.min_expected = min_expected
    prob.toy = (full, free, full0)
    return prob


def build(spec: dict, base_dir=None, ks_needed: bool = False) -> tuple[Problem, str]:
    if not isinstance(spec, dict):
        raise ForecastError("the spec must be a JSON object")
    form = spec.get("form")
    if form not in FORMS:
        raise ForecastError(f"form must be one of {list(FORMS)}, got {form!r}")
    if form == "model-spec":
        prob = _model_spec(spec, base_dir)
        if ks_needed and prob.family == "gaussian-chi2" and spec.get("covariance_fixed") is None:
            raise ForecastError("--k with a Gaussian form needs covariance_fixed (n x n, or 0 when the whole "
                                "covariance is statistical); there is no default")
    else:
        prob = _linear(spec, form, ks_needed)
    return prob, form


# ---------------------------------------------------------------------------------------------- the forecast
def _prior_parts(spec, names):
    from core.stats import fisher as FI
    widths = _named(spec.get("priors"), "priors", names, lambda v, w: _num(v, w, positive=True))
    ranges = _named(spec.get("prior_ranges"), "prior_ranges", names, _range)
    info = FI.add_gaussian_priors(np.zeros((len(names), len(names))), [widths.get(n) for n in names])
    return widths, ranges, info


def asimov_quadratic(prob: Problem, cov, prior_widths) -> dict | None:
    """Delta(-ln L) on the Asimov data at theta0 +- 1 sigma along each eigen-direction of Sigma (0.5 if quadratic)."""
    if prob.nll is None or cov is None:
        return None
    lam, vec = np.linalg.eigh(cov)
    th0 = np.asarray(prob.theta0, dtype=float)
    points, worst = [], 0.0
    for j in range(len(lam)):
        step = math.sqrt(max(float(lam[j]), 0.0)) * vec[:, j]
        for sign in (1.0, -1.0):
            x = th0 + sign * step
            d = prob.nll(x) + 0.5 * sum(((x[i] - th0[i]) / w) ** 2 for i, w in enumerate(prior_widths) if w)
            dev = abs(d - 0.5) / 0.5 if math.isfinite(d) else math.inf
            worst = max(worst, dev)
            points.append({"direction": j, "sign": int(sign), "delta_nll": d if math.isfinite(d) else None,
                           "departure": dev if math.isfinite(dev) else None})
    return {"deviation": worst, "points": points,
            "definition": "max over eigen-directions u_j of Sigma and signs of |Delta(-ln L)(theta0 +- sqrt(lambda_j) "
                          "u_j) - 0.5| / 0.5 on the Asimov data (0 for a quadratic -ln L)"}


def _boundary_minimum(f, fit, bounds):
    """A failed toy fit whose minimum lies on a bound. For each bounded coordinate and side, the coordinate is put on
    the bound and the others refitted; the point is accepted when that fit converges, is not above the failed fit and
    the KKT condition holds (a valid boundary minimum, section 7.4). f, fit and bounds are in error units (run_toys:
    u = x / sigma, bounds (lo / sigma, hi / sigma)). The KKT derivative is taken in coordinates shifted so that the
    bound is 0 and the allowed side positive, so its step (1e-4) and tolerance (1e-4) are in errors whatever the
    parameter's unit and the bound's distance from 0: a minimum more than about 1e-4 sigma inside is refused. When the
    KKT derivative says the minimum lies inside (Newton stalled next to the bound), the fit is retried once from the
    bound moved inward by that distance (at most one error) and accepted if it converges inside the bounds no higher.
    Otherwise None (a failed fit)."""
    from core.stats.fit_diagnostics import boundary_kkt, newton_fit
    n = len(fit.x)
    for a, (lo, hi) in enumerate(bounds):
        for bound, sign in ((lo, 1.0), (hi, -1.0)):
            if bound is None:
                continue
            x = [float(v) for v in fit.x]
            x[a] = bound
            others = [b for b in range(n) if b != a]
            if others:
                def g(y, x=x, others=others):
                    z = list(x)
                    for b, v in zip(others, y):
                        z[b] = v
                    return f(z)
                r = newton_fit(g, [x[b] for b in others])
                if not r.ok:
                    continue
                for b, v in zip(others, r.x):
                    x[b] = float(v)
            fx = f(x)
            if not math.isfinite(fx) or (math.isfinite(fit.fval) and fx > fit.fval + 1e-9):
                continue

            def shifted(z, x=x, a=a, bound=bound, sign=sign):
                y = list(x)
                y[a] = bound + sign * z[a]
                return f(y)
            ok, d = boundary_kkt(shifted, [0.0] * n, a, 0.0, scale=0.01)
            if ok:
                return x
            if math.isfinite(d) and d < 0:                    # one retry from the inward point the derivative names
                y0 = list(x)
                y0[a] = bound + sign * min(max(-d, 1e-3), 1.0)
                r2 = newton_fit(f, y0)
                y = [float(v) for v in r2.x]
                inside = all((lb is None or v >= lb) and (ub is None or v <= ub) for v, (lb, ub) in zip(y, bounds))
                if r2.ok and inside and r2.fval <= fx + 1e-9:
                    return y
    return None


def _toy_scales(prob: Problem, prior_widths) -> list:
    """Per free parameter, the Fisher conditional error at theta0 (data, constraints and priors): the error unit in which
    run_toys fits (u = x / sigma, not centred), so the inward start and the boundary KKT test do not depend on the
    parameter's unit."""
    total = np.array(prob.data_info, dtype=float) + np.array(prob.constraint_info, dtype=float)
    for a, w in enumerate(prior_widths):
        if w:
            total[a, a] += 1.0 / w ** 2
    d = np.diag(total)
    return [float(1.0 / math.sqrt(v)) if v > 0 and math.isfinite(v) else 1.0 for v in d]


def _inward_start(t: float, lo, hi) -> float:
    """The fit start in error units: theta0, moved one error inside a bound it is on or within one error of (a start
    on a bound cannot leave it: the derivative stencil steps outside the domain); the middle of a bounded interval
    narrower than two errors."""
    if lo is not None and hi is not None and hi - lo < 2.0:
        return 0.5 * (lo + hi)
    if lo is not None and t - lo < 1.0:
        return lo + 1.0
    if hi is not None and hi - t < 1.0:
        return hi - 1.0
    return t


NEWTON_STEP = 1e-4          # newton_fit's derivative stencil h = 1e-4 max(1, |x|) (fit_diagnostics._derivatives)
RESOLVED_SIGMA = 1e-2       # largest accepted rounding-limited position noise of a toy minimum, in errors


def _resolved(fval: float, steps_sigma) -> bool:
    """Whether a fit's minimum is resolved above the rounding of -ln L. A stencil step of h errors carries a gradient
    noise of about eps |f| / h (per error), so the position of the minimum is uncertain by about eps |f| / h errors
    (unit curvature in error units). The fit counts only when that is at most RESOLVED_SIGMA for its smallest step;
    otherwise its convergence tests pass or fail on rounding noise, and the toy counts as failed (review r3 B1-r3.2)."""
    return sys.float_info.epsilon * max(1.0, abs(fval)) / min(steps_sigma) <= RESOLVED_SIGMA


def _to_params(u, scales, lower, upper, bounds):
    """x = u * sigma with every bounded coordinate mapped exactly: u on a bound gives the bound itself, and a point
    inside the bound in u never rounds to outside it in x (for about 5% of (bound, sigma) pairs (lo / s) * s is one ulp
    outside, where the model is +inf; review r3 B1-r3.1). Points outside the bound in u stay outside."""
    x = []
    for v, s, lo, hi, (lb, ub) in zip(u, scales, lower, upper, bounds):
        if lb is not None and v == lb:
            x.append(lo)
        elif ub is not None and v == ub:
            x.append(hi)
        else:
            w = v * s
            if lb is not None and v > lb and w < lo:
                w = lo
            if ub is not None and v < ub and w > hi:
                w = hi
            x.append(w)
    return x


def run_toys(prob: Problem, n_toys: int, seed: int, prior_widths, start: int = 0):
    """Fit n_toys toys generated at theta0 (indices start .. start + n_toys - 1, seeds toy_seed(seed, i)). Returns the
    free-parameter estimates of the converged fits, the failure count and the generation records."""
    from core.stats.fit_diagnostics import newton_fit
    from core.stats.toy_ensemble import rng_factory_for, toy_seed
    full, free, full0 = prob.toy
    lower = [prob.model.parameters[i].lower for i in free]
    upper = [prob.model.parameters[i].upper for i in free]
    kind = TOY_KIND[prob.family]
    gen = prob.model.toy_generator(kind, full0)
    make_rng = rng_factory_for(prob.model.rng)
    th0 = list(prob.theta0)
    scales = _toy_scales(prob, prior_widths)
    # fits run in u = x / sigma (not centred: newton_fit's stencil 1e-4 max(1, |u|) is then 1e-4 max(sigma, |x|) in
    # parameter units, above the rounding of a large -ln L); theta0 stays the generation point
    bounds = [(None if lo is None else lo / s, None if hi is None else hi / s)
              for lo, hi, s in zip(lower, upper, scales)]
    u_start = [_inward_start(t / s, lb, ub) for t, s, (lb, ub) in zip(th0, scales, bounds)]
    est, fails, aux_rows, gen_rows = [], 0, [], []
    for i in range(start, start + n_toys):
        rng = make_rng(toy_seed(seed, i))
        toy = gen(rng, i)
        centres = [th0[a] + w * rng.gauss(0.0, 1.0) if w else None for a, w in enumerate(prior_widths)]
        main = toy.main
        toy_data = main if isinstance(main, dict) else {"observed": list(main), "aux": list(toy.aux)}

        def f(x, toy_data=toy_data, centres=centres):
            v = prob.model.nll(full(x), toy_data)
            if not math.isfinite(v):
                return math.inf
            return v + 0.5 * sum(((x[a] - c) / w) ** 2 for a, (c, w) in enumerate(zip(centres, prior_widths)) if w)

        def fu(u, f=f):
            return f(_to_params(u, scales, lower, upper, bounds))
        x = None
        r = newton_fit(fu, u_start)
        if r.ok and _resolved(r.fval, [NEWTON_STEP * max(1.0, abs(v)) for v in r.x]):
            x = _to_params([float(v) for v in r.x], scales, lower, upper, bounds)
        elif not r.ok:
            u = _boundary_minimum(fu, r, bounds)
            # the KKT step on a bound is NEWTON_STEP errors; the other coordinates are Newton-refitted in u
            if u is not None and _resolved(fu(u), [NEWTON_STEP if v in (lb, ub) else NEWTON_STEP * max(1.0, abs(v))
                                                   for v, (lb, ub) in zip(u, bounds)]):
                x = _to_params(u, scales, lower, upper, bounds)
        if x is None:
            # the convergence tests are in the fit's coordinates: at very high statistics with theta0 >> sigma the
            # rounding of -ln L can stall them in error units while the minimum is resolved in parameter units, so
            # refit there, from the same start and from the stalled point; a boundary minimum is decided first, in
            # error units. A refit counts only if its minimum is resolved (stencil 1e-4 max(1, |x|) in errors) and
            # it is not above the point the failed fit reached (a refit that stops early on its EDM test higher up
            # is not the minimum: review r3 B1-r3.2)
            ceiling = (r.fval + 4.0 * sys.float_info.epsilon * max(1.0, abs(r.fval)) if math.isfinite(r.fval)
                       else math.inf)
            for u0 in (u_start, r.x):
                if not all(math.isfinite(v) for v in u0):
                    continue
                r_raw = newton_fit(f, _to_params(u0, scales, lower, upper, bounds))
                if (r_raw.ok and r_raw.fval <= ceiling and all((lo is None or v >= lo) and (hi is None or v <= hi)
                                     for v, lo, hi in zip(r_raw.x, lower, upper))
                        and _resolved(r_raw.fval, [NEWTON_STEP * max(1.0, abs(v)) / s
                                                   for v, s in zip(r_raw.x, scales)])):
                    x = [float(v) for v in r_raw.x]
                    break
        if x is not None:
            x = [max(v, lo) if lo is not None else v for v, lo in zip(x, lower)]   # the bound exactly, not lo +- ulp
            x = [min(v, hi) if hi is not None else v for v, hi in zip(x, upper)]
            est.append(x)
        else:
            fails += 1
        aux_rows.append(list(toy.aux))
        gen_rows.append(list(toy.theta_gen))
    return est, fails, kind, aux_rows, gen_rows


def forecast(spec: dict, base_dir=None, poi: str | None = None, ks=(), toys: int = 0, seed: int | None = None,
             tau: float = 0.1, ctx: applicability.Context | None = None) -> dict:
    from core.stats import fisher as FI
    prob, form = build(spec, base_dir, ks_needed=bool(ks))
    names = prob.names
    if poi is not None and poi not in names:
        raise ForecastError(f"--poi {poi!r} is not a free parameter ({names})")
    widths, ranges, prior_info = _prior_parts(spec, names)
    wlist = [widths.get(n) for n in names]
    fixed = prior_info + prob.constraint_info
    total = prob.data_info + fixed
    cov = FI.covariance(total)
    span = [ranges[n][1] - ranges[n][0] if n in ranges else math.inf for n in names]
    cond, eig, degenerate, _ = FI.eigen_screen(total, names, span)
    th0 = [float(v) for v in prob.theta0]
    out: dict = {"form": form, "forecast_definition": DEFINITION, "parameters": names,
                 "theta0": dict(zip(names, th0)),
                 "fisher": {"coordinates": names, "matrix": total.tolist(), "data_part": prob.data_info.tolist(),
                            "fixed_part": fixed.tolist()},
                 "condition_number": cond, "eigen": eig,
                 "degenerate_directions": [e["eigenvector"] for e, _, _ in degenerate],
                 "conditional_errors": dict(zip(names, FI.conditional_errors(total)))}
    if ctx is not None:
        ctx.check("fisher-nondegenerate", cov is not None and not degenerate,
                  evidence={"condition_number": cond, "degenerate_directions": len(degenerate)},
                  message="the Fisher matrix has a degenerate direction (an eigenvalue below 1e-10 of the largest, or a "
                          "1-sigma half-width beyond half the prior box): the design does not constrain that "
                          "combination; marginal errors along it are not reported (add a prior or change the design)")
    sig = FI.marginal_errors(cov) if cov is not None else None
    out["covariance"] = cov.tolist() if cov is not None else None
    out["marginal_errors"] = dict(zip(names, sig)) if sig is not None else None
    out["correlation"] = FI.correlation(cov) if cov is not None else None
    sp = {n: (ranges[n][1] - ranges[n][0]) / math.sqrt(12.0) if n in ranges else widths.get(n) for n in names}
    if sig is not None:
        out["information_gain"] = {n: s / sp[n] for n, s in zip(names, sig) if sp.get(n)}
        if all(n in ranges for n in names) and len(names) > 1:
            out["identifiability"] = FI.correlation_measures(cov, [sp[n] for n in names])
    if form == "jacobian-poisson" or prob.family == "binned-poisson":
        out["min_expected_count"] = prob.min_expected
        if ctx is not None and form == "jacobian-poisson":
            ctx.check("expected-counts", prob.min_expected)
    quad = asimov_quadratic(prob, cov, wlist)
    out["asimov_quadratic"] = quad if quad is not None else {
        "deviation": None, "note": ("not checked: the jacobian forms carry no model to evaluate" if prob.nll is None
                                    else "not checked: the Fisher matrix has no inverse")}
    forecast_err, source = (dict(zip(names, sig)) if sig is not None else None), "fisher"
    calibration = None
    if toys:
        if prob.model is None:
            raise ForecastError("--toys needs the model-spec form (the other forms carry no model to generate from)")
        if sig is None:
            raise ForecastError("--toys needs an invertible Fisher matrix (nothing to compare)")
        est, fails, kind, aux_rows, gen_rows = run_toys(prob, toys, seed, wlist)
        frac = fails / toys
        comp = {"n_toys": toys, "seed": seed, "ensemble": kind, "failed_fits": fails, "failure_fraction": frac,
                "tau_approx": tau, "parameters": {}}
        if ctx is not None:
            ctx.check("toy-fit-failures", frac,
                      message=f"{fails} of {toys} toy fits failed: the toy spread is not a calibration")
            ctx.ensemble(kind, aux=aux_rows if aux_rows and aux_rows[0] else None, generation=gen_rows,
                         conditional=gen_rows[0] if kind.startswith("conditional") else None)
        verdicts = []
        if len(est) >= 4:
            arr = np.array(est)
            for a, n in enumerate(names):
                try:
                    spread = FI.spread_from_sums(FI.moment_sums(arr[:, a] - th0[a]))
                except FI.FisherError as exc:   # a calibration outcome, not bad input: no spread to compare
                    comp["parameters"][n] = {"fisher_sd": sig[a], "verdict": "undecided",
                                             "note": f"no toy spread: {exc} (every converged estimate equal, e.g. all "
                                                     "on a bound); the comparison cannot be made"}
                    verdicts.append("undecided")
                    continue
                rule = FI.approximation_rule(sig[a], spread, tau, m=len(names))
                comp["parameters"][n] = {"toy_sd": spread["sd"], "toy_bias": float(arr[:, a].mean() - th0[a]),
                                         "kurtosis": spread["kurtosis"], "fisher_sd": sig[a], **rule}
                verdicts.append(rule["verdict"])
        no_spread = any("toy_sd" not in v for v in comp["parameters"].values())
        outcome = ("undecided" if no_spread or not verdicts else "fails" if "fails" in verdicts
                   else "undecided" if "undecided" in verdicts else "holds")
        comp["verdict"] = outcome
        out["toy_comparison"] = comp
        calibration = {"method": "toys (R1 approximation rule)", "n_toys": toys, "tolerance": tau, "outcome": outcome,
                       "verdict": outcome}
        if outcome == "fails":
            calibration["method_switched_to"] = "toy-spread"
            forecast_err = {n: comp["parameters"][n]["toy_sd"] for n in names}
            source = "toys"
    if ctx is not None:
        dev = quad["deviation"] if quad is not None else None
        ctx.check("asimov-quadratic", dev, calibration=calibration,
                  evidence=(None if dev is None else round(dev, 6) if math.isfinite(dev) else "inf"),
                  message=f"the Asimov -ln L departs from a quadratic by {dev:.3g} (relative) at 1 sigma: the model is "
                          "nonlinear at theta0 and the Fisher forecast must be compared with toys" if dev is not None
                  and math.isfinite(dev) else "the Asimov -ln L is not finite at theta0 +- 1 sigma (a bound or the "
                  "edge of the model's domain): the Fisher forecast must be compared with toys")
        if toys and calibration is not None and quad is not None and ctx.fired.get("asimov-quadratic") is None \
                and calibration["outcome"] == "fails":
            ctx.warnings.append("toy comparison: the toys disagree with the Fisher forecast although the Asimov -ln L "
                                "is quadratic within the threshold; forecast_errors are the toy spreads")
    out["forecast_errors"] = forecast_err
    out["forecast_errors_from"] = source if forecast_err is not None else None
    if poi is not None:
        out["poi"] = poi
        a = names.index(poi)
        if forecast_err is not None and th0[a] != 0.0:
            out["expected_relative_uncertainty"] = forecast_err[poi] / abs(th0[a])
    if ks:
        rows = []
        for k in ks:
            ck = FI.covariance(prob.at_k(k, prior_info))
            row = {"k": k, "marginal_errors": dict(zip(names, FI.marginal_errors(ck))) if ck is not None else None}
            if poi is not None and ck is not None and th0[names.index(poi)] != 0.0:
                row["expected_relative_uncertainty"] = row["marginal_errors"][poi] / abs(th0[names.index(poi)])
            rows.append(row)
        out["projections"] = rows
        out["exposure_scaling"] = ("data information x k; constraints, priors and covariance_fixed do not scale; the "
                                   "projections are Fisher errors (not toy-calibrated)")
    out["note"] = NOTE
    return out


def parse_k(text: str | None) -> list:
    if text is None:
        return []
    try:
        ks = [float(x) for x in text.split(",") if x.strip()]
    except ValueError:
        raise ForecastError(f"--k must be a comma-separated list of numbers, got {text!r}") from None
    if not ks or any(not math.isfinite(k) or not 0 < k <= MAX_K for k in ks):
        raise ForecastError(f"every exposure factor k must be a finite number in (0, {MAX_K:g}]")
    return ks


def build_parser():
    p = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)
    f = sub.add_parser("forecast", help="Fisher matrix, marginal errors and degenerate directions at theta0 (projection)")
    f.add_argument("--spec", required=True, help="JSON forecast spec (forms in the module docstring)")
    f.add_argument("--poi", help="parameter whose expected relative uncertainty is reported")
    f.add_argument("--k", help="comma-separated exposure factors, e.g. 2,4,10")
    f.add_argument("--toys", type=int, default=0, help=f"toys for the comparison with the forecast (model-spec form), "
                                                       f"0 or 20..{MAX_TOYS}")
    f.add_argument("--seed", type=int, help="integer seed of the toys (required with --toys)")
    f.add_argument("--tau-approx", type=float, default=0.1,
                   help="tau_approx of the R1 approximation rule, relative to the toy spread (default 0.1 [Proposal])")
    add_status_argument(f)
    applicability.add_argument(f)
    return p


def run(args) -> tuple[dict, applicability.Context]:
    ctx = applicability.Context(applicability.load(ENTRY, args.command),
                                applicability.read_options(args.applicability, ForecastError), error=ForecastError)
    if args.toys and not 20 <= args.toys <= MAX_TOYS:
        raise ForecastError(f"--toys must be 0 or in [20, {MAX_TOYS}]")
    if args.toys and args.seed is None:
        raise ForecastError("--toys needs --seed")
    if not (math.isfinite(args.tau_approx) and 0 < args.tau_approx < 1):
        raise ForecastError("--tau-approx must be in (0, 1)")
    ks = parse_k(args.k)
    try:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise ForecastError(f"cannot read --spec {args.spec}: {exc}") from None
    res = forecast(spec, Path(args.spec).resolve().parent, args.poi, ks, args.toys, args.seed, args.tau_approx, ctx)
    return res, ctx


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if np is None:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": "NumPy is required"}, indent=1))
        return 2
    from core.stats.fisher import FisherError
    try:
        try:
            out, ctx = run(args)
        except applicability.DeclarationMissing as exc:
            print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
            return 3
    except ForecastError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=1))
        return 2
    except FisherError as exc:          # the shared algebra refused (never a traceback)
        print(json.dumps({"label": LABEL, "status": "rejected", "error": f"Fisher algebra: {exc}"}, indent=1))
        return 2
    inputs = {k: v for k, v in vars(args).items() if k not in ("status", "command")}
    out = {"label": LABEL, "operation": args.command, "status": "ok", "status_label": args.status, "inputs": inputs,
           **out}
    out = ctx.finish(out)
    print(json.dumps({**out, "trace": trace.provenance()}, indent=1))
    return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(out["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
