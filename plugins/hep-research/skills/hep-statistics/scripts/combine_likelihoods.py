#!/usr/bin/env python3
"""Likelihood-level combination of measurements with correlated, non-Gaussian inputs, and the scan of the combined
result against an uncertain correlation coefficient (hep-statistics CMB-1).

Purpose: combine_measurements.py combines Gaussian inputs with a joint covariance, combine_asymmetric.py non-Gaussian
inputs without correlations. This tool adds one profile-likelihood combination of the published likelihoods of
several measurements of one parameter of interest (POI) in which every shared systematic is an exposed nuisance,
profiled once, jointly. The contracts combination plan (contracts/comparison/combination.py, plan_combination: same
observable, every cross-dataset correlation declared with evidence or a scoped assumption, shared auxiliary
measurements declared) runs first.

Subcommands (operations of contracts/tool_contracts/combine_likelihoods.json):
  combine   the combined POI: maximum of the joint profile likelihood and the interval where -ln L rises by 1/2
            (68.27% CL in the asymptotic limit), the profile curve, the nuisances at the maximum and, for parametric
            inputs, the Gaussian-approximation BLUE weights.
  rho-scan  the same combination at each value of the correlation coefficient of one shared nuisance (--nuisance,
            --rho), with the spread of the central value and of the interval over the scan.

Input likelihoods (key "likelihoods", one per dataset id), each in -ln L units of one input:
  gaussian    {"kind": "gaussian", "value", "sigma", "shifts"?: {nuisance: shift}}
  asymmetric  {"kind": "asymmetric", "value", "plus", "minus", "method"?: "linear_variance" | "linear_sigma",
               "shifts"?: {...}}: Barlow's approximate likelihoods of combine_asymmetric.py for the statistical part
  table       {"kind": "table", "poi": [grid], "nll": [values]} a profile curve in the POI (no exposed nuisance), or
              {"kind": "table", "poi": [grid], "nuisance": name, "nuisance_values": [grid], "nll": [[...] per POI
               value], "constraint_removed": true|false} a curve in (POI, theta) with theta in units of its unit
               Gaussian; cubic-spline interpolation; a profiled theta outside its grid fails table-range.
  "shifts" are the signed linear shifts of the measured value per unit of each nuisance: measured value = POI +
  sum_k shift_k nu_k + statistical fluctuation. The constraint terms of exposed nuisances are never part of an input.
Correlation model ("nuisances": {name: {"rho": r, "declared"?: true}}): for a nuisance exposed by several inputs,
  nu_ik = sqrt(rho_k) theta_k + sqrt(1 - rho_k) eta_ik with unit-Gaussian constraints on theta_k and every eta_ik,
  each added once, so nu_ik is a unit Gaussian and corr(nu_ik, nu_jk) = rho_k (0 <= rho_k <= 1). rho = 1 is one shared
  nuisance. "declared": false marks a nominal rho that is not known: the run is incomplete unless "rho_scan":
  {name: [rho values in [0, 1]]} is attached (the scan is then reported beside the nominal result; every scan row
  must pass the same failure checks as the nominal fit, its BLUE weights are checked too, and the spread counts the
  rows whose interval is open).
Other keys: "poi": {"name", "low", "high"} (scan range, inside every table's POI grid), "datasets" (plan_combination
  datasets: id, observable, auxiliary, uncertainties; a dataset with a likelihood counts as covariance present),
  "correlations" (plan_combination correlations; a correlation between two inputs names the shared nuisance as its
  "source"), "grid_points"? (profile scan points, default 101).
Refusals (applicability conditions, exit 1): the plan refuses; a declared correlation whose source is not exposed as a
  nuisance by both inputs (profile curves are added only for independent inputs: summing curves profiles a shared
  nuisance separately in each and underestimates the combined error; give the joint likelihood or curves in
  (POI, theta_shared) instead); an exposed shared nuisance with rho > 0 and no declared correlation, or with a declared
  independence; a constraint term counted twice (a table with constraint_removed false, checked by
  contracts/validate.py check_model_card, stats.duplicate_auxiliary); the same likelihood under two ids.
Output JSON: label, operation, status, method, poi, value, interval, minus, plus, nll_min, profile {poi, delta_nll},
  nuisances, nuisances_at_mle, blue (parametric inputs), rho_scan (rows and spread), plan, assumption_ledger, warnings.
The applicability conditions are declared in the tool contract (through core/stats/applicability_table.json);
--applicability FILE gives overrides and declarations (skills/hep-statistics/references/applicability.md).
Usage:
  python3 combine_likelihoods.py combine --input combination.json
  python3 combine_likelihoods.py rho-scan --input combination.json --nuisance lumi --rho 0,0.25,0.5,0.75,1
Exit codes: 0 ok; 1 refused or failed (an applicability condition); 2 rejected input; 3 incomplete (rho not declared
and not scanned, NumPy or SciPy missing, the applicability declaration missing).
Requires NumPy and SciPy (not needed for --help). All examples SYNTHETIC.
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

sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
_ROOT = str(Path(__file__).resolve().parents[3])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

ENTRY = "skills/hep-statistics/scripts/combine_likelihoods.py"  # key of the declarations in the applicability table
LABEL = "[General method]"
OPERATIONS = ("combine", "rho-scan")
METHOD = "joint-profile-likelihood"
KINDS = ("gaussian", "asymmetric", "table")
DELTA_NLL = 0.5             # -ln L rise of the interval (68.27% CL for one POI in the asymptotic limit)
GRID_DEFAULT = 101          # profile scan points over [low, high]
GRID_MAX = 2001
TABLE_WALL = 1.0e4          # quadratic penalty per unit^2 of a nuisance beyond its table grid (continuity only)
EDGE_REL = 1e-6             # a profiled nuisance within this fraction of the grid span of an edge is at the edge
GRAD_TOL = 1e-5             # gradient norm accepted as converged when the optimizer reports precision loss
MAX_RHO_POINTS = 101


class CombineError(ValueError):
    """A rejected input (exit 2)."""


def _num(x, what: str, positive: bool = False) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise CombineError(f"{what} must be a finite number, got {x!r}")
    if positive and x <= 0:
        raise CombineError(f"{what} must be positive, got {x!r}")
    return float(x)


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise CombineError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise CombineError(f"cannot read {path}: {exc}") from None
    except ValueError as exc:
        raise CombineError(f"cannot parse {path}: {exc}") from None


# ------------------------------------------------------------------------------------------------ input terms
class Term:
    """One input's -ln L as a function of the POI and the values nu of its exposed nuisances (order: self.nuisances)."""

    nuisances: list

    def value_grad(self, mu: float, nu):
        raise NotImplementedError


class Parametric(Term):
    """gaussian or asymmetric: d = POI + shifts . nu - value (Barlow's sign convention of combine_asymmetric.py)."""

    def __init__(self, lid: str, spec: dict):
        self.kind = spec["kind"]
        self.value = _num(spec.get("value"), f"{lid} value")
        shifts = spec.get("shifts", {})
        if not isinstance(shifts, dict):
            raise CombineError(f"{lid} shifts must be an object {{nuisance: shift}}")
        self.nuisances = sorted(shifts)
        self.shift = [_num(shifts[k], f"{lid} shift of {k}") for k in self.nuisances]
        if self.kind == "gaussian":
            self.sigma = _num(spec.get("sigma"), f"{lid} sigma", positive=True)
            self.method = "gaussian"
        else:
            self.plus = _num(spec.get("plus"), f"{lid} plus", positive=True)
            self.minus = _num(spec.get("minus"), f"{lid} minus", positive=True)
            self.method = spec.get("method", "linear_variance")
            if self.method not in ("linear_variance", "linear_sigma"):
                raise CombineError(f"{lid} method must be linear_variance or linear_sigma")

    def stat_sigma(self) -> float:
        return self.sigma if self.kind == "gaussian" else 0.5 * (self.plus + self.minus)

    def nll_d(self, d: float):
        """-ln L and its derivative in d."""
        if self.method == "gaussian":
            s2 = self.sigma * self.sigma
            return 0.5 * d * d / s2, d / s2
        p, m = self.plus, self.minus
        if self.method == "linear_variance":
            floor = 1e-6 * p * m
            v = p * m + (p - m) * d
            if v < floor:  # outside the approximation's domain: a steep finite wall instead of -inf
                v = floor
                return 0.5 * d * d / v, d / v
            return 0.5 * d * d / v, d / v - 0.5 * d * d * (p - m) / (v * v)
        s, sp = 2.0 * p * m / (p + m), (p - m) / (p + m)
        w = s + sp * d
        floor = 1e-3 * s
        if w < floor:
            w = floor
            return 0.5 * (d / w) ** 2, d / (w * w)
        return 0.5 * (d / w) ** 2, (d / w) * s / (w * w)

    def value_grad(self, mu, nu):
        d = mu - self.value + sum(s * x for s, x in zip(self.shift, nu))
        f, g = self.nll_d(d)
        return f, [g * s for s in self.shift], g


class Table(Term):
    def __init__(self, lid: str, spec: dict):
        import numpy as np
        from scipy.interpolate import CubicSpline, RectBivariateSpline
        self.kind = "table"
        grid = spec.get("poi")
        if not (isinstance(grid, list) and len(grid) >= 4):
            raise CombineError(f"{lid} table needs a poi grid of at least 4 points")
        self.poi = np.array([_num(x, f"{lid} poi grid") for x in grid])
        if np.any(np.diff(self.poi) <= 0):
            raise CombineError(f"{lid} poi grid must be strictly increasing")
        nll = spec.get("nll")
        name = spec.get("nuisance")
        self.constraint_removed = spec.get("constraint_removed")
        if name is None:
            self.nuisances = []
            if "nuisance_values" in spec or "constraint_removed" in spec:
                raise CombineError(f"{lid}: a profile curve (no nuisance) takes neither nuisance_values nor "
                                   "constraint_removed")
            if not (isinstance(nll, list) and len(nll) == len(self.poi)):
                raise CombineError(f"{lid} nll must be a list of one value per poi grid point")
            vals = np.array([_num(x, f"{lid} nll") for x in nll])
            self.spline1 = CubicSpline(self.poi, vals)
            self.lo = self.hi = None
        else:
            if not isinstance(name, str) or not name:
                raise CombineError(f"{lid} nuisance must be a name")
            if not isinstance(self.constraint_removed, bool):
                raise CombineError(f"{lid}: a table in (POI, {name}) must say constraint_removed true or false")
            self.nuisances = [name]
            ng = spec.get("nuisance_values")
            if not (isinstance(ng, list) and len(ng) >= 4):
                raise CombineError(f"{lid} needs nuisance_values with at least 4 points")
            self.nu_grid = np.array([_num(x, f"{lid} nuisance_values") for x in ng])
            if np.any(np.diff(self.nu_grid) <= 0):
                raise CombineError(f"{lid} nuisance_values must be strictly increasing")
            if not (isinstance(nll, list) and len(nll) == len(self.poi)
                    and all(isinstance(r, list) and len(r) == len(self.nu_grid) for r in nll)):
                raise CombineError(f"{lid} nll must be a list of rows, one per poi value, each with one value per "
                                   "nuisance value")
            vals = np.array([[_num(x, f"{lid} nll") for x in r] for r in nll])
            self.spline2 = RectBivariateSpline(self.poi, self.nu_grid, vals, kx=3, ky=3, s=0)
            self.lo, self.hi = float(self.nu_grid[0]), float(self.nu_grid[-1])

    def value_grad(self, mu, nu):
        if not self.nuisances:
            return float(self.spline1(mu)), [], float(self.spline1(mu, 1))
        x = nu[0]
        xc = min(max(x, self.lo), self.hi)
        f = float(self.spline2.ev(mu, xc))
        gx = float(self.spline2.ev(mu, xc, dy=1))
        gm = float(self.spline2.ev(mu, xc, dx=1))
        if x != xc:  # continuous wall beyond the grid; table-range reports it
            f += 0.5 * TABLE_WALL * (x - xc) ** 2 + gx * (x - xc)
            gx = gx + TABLE_WALL * (x - xc)
        return f, [gx], gm

    def at_edge(self, x: float) -> bool:
        if not self.nuisances:
            return False
        tol = EDGE_REL * (self.hi - self.lo)
        return x <= self.lo + tol or x >= self.hi - tol


def make_term(lid: str, spec) -> Term:
    if not isinstance(spec, dict) or spec.get("kind") not in KINDS:
        raise CombineError(f"likelihood {lid}: kind must be one of {', '.join(KINDS)}")
    allowed = {"gaussian": {"kind", "value", "sigma", "shifts"},
               "asymmetric": {"kind", "value", "plus", "minus", "method", "shifts"},
               "table": {"kind", "poi", "nll", "nuisance", "nuisance_values", "constraint_removed"}}[spec["kind"]]
    unknown = sorted(set(spec) - allowed)
    if unknown:
        raise CombineError(f"likelihood {lid}: unknown key(s) {unknown} for kind {spec['kind']}")
    return Table(lid, spec) if spec["kind"] == "table" else Parametric(lid, spec)


# --------------------------------------------------------------------------------------------- the problem
class Problem:
    """The joint -ln L in (POI, theta_k, eta_ik) for one set of correlation coefficients."""

    def __init__(self, ids: list, terms: dict, rho: dict):
        self.ids, self.terms = ids, terms
        users: dict = {}
        for i in ids:
            for k in terms[i].nuisances:
                users.setdefault(k, []).append(i)
        self.users = users
        self.shared = sorted(k for k, u in users.items() if len(u) >= 2)
        self.rho = {k: rho[k] for k in self.shared}
        # parameter layout: theta_k (shared, rho > 0), eta_ik (shared with rho < 1, or a nuisance of one input)
        self.layout: list = []
        for k in sorted(users):
            if k in self.shared and self.rho[k] > 0:
                self.layout.append(("theta", k, None))
            for i in users[k]:
                if k not in self.shared or self.rho[k] < 1:
                    self.layout.append(("eta", k, i))
        self.index = {key: n for n, key in enumerate(self.layout)}

    @property
    def dim(self) -> int:
        return len(self.layout)

    def nu(self, p, i: str, k: str) -> float:
        if k not in self.shared:
            return p[self.index[("eta", k, i)]]
        r = self.rho[k]
        out = 0.0
        if r > 0:
            out += math.sqrt(r) * p[self.index[("theta", k, None)]]
        if r < 1:
            out += math.sqrt(1.0 - r) * p[self.index[("eta", k, i)]]
        return out

    def nll(self, mu: float, p):
        """-ln L, its gradient in p and its derivative in mu."""
        import numpy as np
        grad = np.array(p, dtype=float)    # the unit-Gaussian constraints, each parameter once
        f = 0.5 * float(np.dot(p, p))
        dmu = 0.0
        for i in self.ids:
            t = self.terms[i]
            nus = [self.nu(p, i, k) for k in t.nuisances]
            v, gnu, gmu = t.value_grad(mu, nus)
            f += v
            dmu += gmu
            for k, g in zip(t.nuisances, gnu):
                if k not in self.shared:
                    grad[self.index[("eta", k, i)]] += g
                    continue
                r = self.rho[k]
                if r > 0:
                    grad[self.index[("theta", k, None)]] += math.sqrt(r) * g
                if r < 1:
                    grad[self.index[("eta", k, i)]] += math.sqrt(1.0 - r) * g
        return f, grad, dmu

    def profile(self, mu: float, start):
        """min over p of -ln L at fixed mu: (value, p, converged)."""
        import numpy as np
        from scipy.optimize import minimize
        if self.dim == 0:
            return self.nll(mu, np.zeros(0))[0], np.zeros(0), True
        res = minimize(lambda q: self.nll(mu, q)[:2], np.asarray(start, float), jac=True, method="BFGS",
                       options={"gtol": 1e-9, "maxiter": 2000})
        g = self.nll(mu, res.x)[1]
        ok = bool(res.success) or float(np.max(np.abs(g))) < GRAD_TOL
        return float(res.fun), res.x, ok

    def joint_minimum(self, mu0: float, p0, low: float, high: float):
        """min over (mu, p) from a start: (mu, value, p, converged); mu kept inside [low, high]."""
        import numpy as np
        from scipy.optimize import minimize

        unit = poi_unit(low, high)

        def f(z):
            v, g, dmu = self.nll(float(z[0]) * unit, z[1:])
            return v, np.concatenate([[dmu * unit], g])
        bounds = [(low / unit, high / unit)] + [(None, None)] * self.dim
        res = minimize(f, np.concatenate([[mu0 / unit], np.asarray(p0, float)]), jac=True, method="L-BFGS-B",
                       bounds=bounds, options={"ftol": 1e-15, "gtol": 1e-10, "maxiter": 5000})
        mu = min(max(float(res.x[0]) * unit, low), high)
        val, p, ok = self.profile(mu, res.x[1:])   # polish the nuisances at the found POI
        return mu, val, p, ok and (bool(res.success) or abs(f(res.x)[1][0]) < GRAD_TOL or mu in (low, high))

    def nuisance_values(self, p) -> dict:
        return {i: {k: self.nu(p, i, k) for k in self.terms[i].nuisances} for i in self.ids
                if self.terms[i].nuisances}


UNIT_SPANS = (0.1, 100.0)   # widths of the POI range that are searched in the user's unit


def poi_unit(low: float, high: float) -> float:
    """1, or the width of the POI range when that is far from one (a cross-section of 1e-45 cm^2): the minimizer's
    and the root finder's tolerances are of absolute size."""
    span = high - low
    return 1.0 if UNIT_SPANS[0] <= span <= UNIT_SPANS[1] else span


def fit(problem: Problem, low: float, high: float, n_grid: int) -> dict:
    """Profile scan, joint minimum and the Delta(-ln L) = 1/2 crossings."""
    import numpy as np
    from scipy.optimize import brentq
    grid = np.linspace(low, high, n_grid)
    start = np.zeros(problem.dim)
    vals, pars, converged = [], [], True
    for mu in grid:
        v, start, ok = problem.profile(float(mu), start)
        vals.append(v)
        pars.append(start.copy())
        converged &= ok
    vals = np.array(vals)
    j = int(np.argmin(vals))
    mu_hat, nll_min, p_hat, ok = problem.joint_minimum(float(grid[j]), pars[j], low, high)
    if nll_min > vals[j]:  # the grid point was better: keep it
        mu_hat, nll_min, p_hat = float(grid[j]), float(vals[j]), pars[j]
    converged &= ok
    target = nll_min + DELTA_NLL
    bracket_ok = [True]

    def crossing(n: int, inner: float) -> float:
        """The root of profile - target between grid point n (above the target) and inner (at or below it)."""
        g = lambda m: problem.profile(m, pars[n])[0] - target  # noqa: E731
        g_inner = g(inner)
        if g_inner >= 0:   # the warm start from grid point n sees no dip at the neighbour: use the maximum
            inner, g_inner = mu_hat, g(mu_hat)
        if g_inner >= 0:   # no sign change even at the maximum: the profile is inconsistent, so not converged
            bracket_ok[0] = False
            return inner
        return float(brentq(g, float(grid[n]), inner, xtol=1e-12 * poi_unit(low, high), rtol=1e-12))
    ends, inside = [None, None], [True, True]
    left = [n for n in range(len(grid)) if grid[n] < mu_hat and vals[n] > target]
    right = [n for n in range(len(grid)) if grid[n] > mu_hat and vals[n] > target]
    if left:   # every grid point between max(left) and the maximum is at or below the target
        n = max(left)
        ends[0] = crossing(n, float(grid[n + 1]) if grid[n + 1] < mu_hat else mu_hat)
    else:
        inside[0] = False
    if right:
        n = min(right)
        ends[1] = crossing(n, float(grid[n - 1]) if grid[n - 1] > mu_hat else mu_hat)
    else:
        inside[1] = False
    converged &= bracket_ok[0]
    lo_ok = ends[0] if ends[0] is not None else low
    hi_ok = ends[1] if ends[1] is not None else high
    disjoint = bool(any((grid[n] < lo_ok or grid[n] > hi_ok) and vals[n] < target for n in range(len(grid))))
    at_edge = []
    for side, mu in zip(("maximum", "lower end", "upper end"), [mu_hat] + ends):
        if mu is None:
            continue
        p = p_hat if side == "maximum" else problem.profile(mu, p_hat)[1]
        for i, nus in problem.nuisance_values(p).items():
            for k, x in nus.items():
                if problem.terms[i].kind == "table" and problem.terms[i].at_edge(x):
                    at_edge.append({"input": i, "nuisance": k, "at": side, "value": x})
    return {"value": mu_hat, "interval": ends, "inside": inside, "nll_min": nll_min, "converged": bool(converged),
            "minus": mu_hat - ends[0] if ends[0] is not None else None,
            "plus": ends[1] - mu_hat if ends[1] is not None else None,
            "profile": {"poi": grid.tolist(), "delta_nll": (vals - nll_min).tolist()}, "disjoint": disjoint,
            "nuisances_at_mle": problem.nuisance_values(p_hat), "table_edge": at_edge}


def blue(problem: Problem) -> dict | None:
    """Gaussian-approximation BLUE weights of parametric inputs (None when an input is a table)."""
    import numpy as np
    if any(problem.terms[i].kind == "table" for i in problem.ids):
        return None
    n = len(problem.ids)
    c = np.zeros((n, n))
    for a, i in enumerate(problem.ids):
        ti = problem.terms[i]
        c[a, a] = ti.stat_sigma() ** 2
        for b, j in enumerate(problem.ids):
            tj = problem.terms[j]
            for k, si in zip(ti.nuisances, ti.shift):
                if k not in tj.nuisances:
                    continue
                sj = tj.shift[tj.nuisances.index(k)]
                corr = 1.0 if a == b else (problem.rho[k] if k in problem.shared else 0.0)
                c[a, b] += corr * si * sj
    try:
        ci = np.linalg.inv(c)
    except np.linalg.LinAlgError:
        return {"weights": None, "note": "the Gaussian-approximation covariance is singular"}
    one = np.ones(n)
    w = ci @ one / float(one @ ci @ one)
    return {"weights": dict(zip(problem.ids, w.tolist())), "covariance": c.tolist(),
            "min_weight": float(w.min()),
            "note": "Gaussian approximation (symmetrized statistical errors and linear shifts); information only"}


# ------------------------------------------------------------------------------------------------ the checks
class Inputs:
    """The parsed and planned input document."""

    def __init__(self, doc: dict):
        from contracts.comparison.combination import plan_combination
        if not isinstance(doc, dict):
            raise CombineError("the input is a JSON object")
        unknown = sorted(set(doc) - {"poi", "datasets", "correlations", "likelihoods", "nuisances", "rho_scan",
                                     "grid_points"})
        if unknown:
            raise CombineError(f"unknown key(s) {unknown} (module --help)")
        poi = doc.get("poi")
        if not (isinstance(poi, dict) and set(poi) <= {"name", "low", "high"} and isinstance(poi.get("name"), str)):
            raise CombineError("poi must be {\"name\", \"low\", \"high\"}")
        self.poi_name = poi["name"]
        self.low, self.high = _num(poi.get("low"), "poi low"), _num(poi.get("high"), "poi high")
        if not self.low < self.high:
            raise CombineError("poi low must be below poi high")
        n_grid = doc.get("grid_points", GRID_DEFAULT)
        if isinstance(n_grid, bool) or not isinstance(n_grid, int) or not 11 <= n_grid <= GRID_MAX:
            raise CombineError(f"grid_points must be an integer in [11, {GRID_MAX}]")
        self.n_grid = n_grid
        datasets, lik = doc.get("datasets"), doc.get("likelihoods")
        if not (isinstance(datasets, list) and all(isinstance(d, dict) and isinstance(d.get("id"), str)
                                                   for d in datasets)):
            raise CombineError("datasets must be a list of objects with an id (plan_combination datasets)")
        if not isinstance(lik, dict):
            raise CombineError("likelihoods must be an object {dataset id: likelihood}")
        self.ids = [d["id"] for d in datasets]
        missing = [i for i in self.ids if i not in lik]
        extra = sorted(set(lik) - set(self.ids))
        if missing or extra:
            raise CombineError(f"every dataset needs exactly one likelihood: missing {missing}, unknown {extra}")
        correlations = doc.get("correlations", [])
        if not isinstance(correlations, list):
            raise CombineError("correlations must be a list (plan_combination correlations)")
        planned = []
        for d in datasets:
            d = copy.deepcopy(d)
            d["covariance"] = "present"   # a published likelihood is the complete information of its input
            planned.append(d)
        try:
            self.plan = plan_combination(planned, correlations)
        except (KeyError, TypeError, AttributeError) as exc:
            raise CombineError(f"the datasets or correlations do not have the plan_combination form: {exc!r}") from None
        self.raw = {i: lik[i] for i in self.ids}
        self.terms = {i: make_term(i, lik[i]) for i in self.ids}
        for i, t in self.terms.items():
            if t.kind == "table" and not (t.poi[0] <= self.low and self.high <= t.poi[-1]):
                raise CombineError(f"{i}: the poi range [{self.low}, {self.high}] must lie inside its table grid "
                                   f"[{t.poi[0]}, {t.poi[-1]}] (no extrapolation)")
        users: dict = {}
        for i in self.ids:
            for k in self.terms[i].nuisances:
                users.setdefault(k, []).append(i)
        self.users = users
        nuis = doc.get("nuisances", {})
        if not isinstance(nuis, dict):
            raise CombineError("nuisances must be an object {name: {\"rho\", \"declared\"}}")
        self.rho, self.undeclared = {}, []
        for k, spec in nuis.items():
            if not (isinstance(spec, dict) and set(spec) <= {"rho", "declared"}):
                raise CombineError(f"nuisance {k}: {{\"rho\": number in [0, 1], \"declared\"?: true|false}}")
            r = _num(spec.get("rho"), f"nuisance {k} rho")
            if not 0.0 <= r <= 1.0:
                raise CombineError(f"nuisance {k}: rho must lie in [0, 1] (the shared-fraction model has no negative "
                                   "correlation)")
            declared = spec.get("declared", True)
            if not isinstance(declared, bool):
                raise CombineError(f"nuisance {k}: declared must be true or false")
            self.rho[k] = r
            if not declared:
                self.undeclared.append(k)
        shared = sorted(k for k, u in users.items() if len(u) >= 2)
        for k in shared:
            if k not in self.rho:
                raise CombineError(f"nuisance {k} is exposed by {users[k]}: give its correlation model "
                                   f"(nuisances.{k}.rho)")
        stray = sorted(set(self.rho) - set(users))
        if stray:
            raise CombineError(f"nuisances {stray} are exposed by no input")
        self.shared = shared
        scan = doc.get("rho_scan", {})
        if not isinstance(scan, dict):
            raise CombineError("rho_scan must be an object {nuisance: [rho values]}")
        self.rho_scan = {}
        for k, vals in scan.items():
            if k not in shared:
                raise CombineError(f"rho_scan {k}: not a nuisance shared by two or more inputs")
            self.rho_scan[k] = rho_values(vals, f"rho_scan {k}", unit=True)

    def problem(self, override: dict | None = None) -> Problem:
        rho = dict(self.rho)
        rho.update(override or {})
        return Problem(self.ids, self.terms, rho)


def rho_values(vals, what: str, unit: bool = False) -> list:
    """2 to MAX_RHO_POINTS distinct numbers; unit=True also requires each in [0, 1] (the rho_scan key of the input;
    --rho of rho-scan is checked by the static condition rho-in-unit-interval)."""
    if not (isinstance(vals, list) and 2 <= len(vals) <= MAX_RHO_POINTS):
        raise CombineError(f"{what}: a list of 2 to {MAX_RHO_POINTS} correlation coefficients")
    out = [_num(v, what) for v in vals]
    if unit and any(not 0.0 <= v <= 1.0 for v in out):
        raise CombineError(f"{what}: every rho must lie in [0, 1] (the construction sqrt(rho) theta + sqrt(1 - rho) "
                           f"eta gives the declared correlation only there); got {out}")
    if len(set(out)) != len(out):
        raise CombineError(f"{what}: repeated values")
    return out


def structural_checks(ctx, inp: Inputs) -> bool:
    """The refuse conditions shared by both operations, in order; False when one fired."""
    from contracts.schema import Report
    from contracts.validate import check_model_card
    plan = inp.plan
    ctx.check("combination-plan", bool(plan["combinable"]), evidence={"combinable": bool(plan["combinable"]),
              "problems": [p["code"] for p in plan["problems"]]},
              message="the combination plan refused the inputs (see plan)")
    if not plan["combinable"]:
        return False
    blocks = plan["cross_blocks"]
    curve, conflict = [], []
    for a_n, a in enumerate(inp.ids):
        for b in inp.ids[a_n + 1:]:
            decl = blocks.get(" x ".join(sorted((a, b))), [])
            sources = {c.get("source") for c in decl if not c.get("independent")}
            for s in sorted(x for x in sources if x is not None):
                if s not in inp.terms[a].nuisances or s not in inp.terms[b].nuisances:
                    curve.append(f"{a} and {b} share {s}, which is not an exposed nuisance of both")
            if any(not c.get("independent") and c.get("source") is None for c in decl):
                curve.append(f"{a} and {b} have a declared correlation without a source nuisance")
            both = sorted(set(inp.terms[a].nuisances) & set(inp.terms[b].nuisances))
            for k in both:
                if inp.rho.get(k, 0.0) > 0 and k not in sources:
                    why = "are declared independent" if any(c.get("independent") for c in decl) else \
                        "have no declared correlation with that source"
                    conflict.append(f"{a} and {b} both expose {k} with rho {inp.rho[k]:g} but {why}")
    ctx.check("curve-sum-independent", not curve, evidence={"problems": curve},
              message=("profile curves are added only for independent inputs: summing curves profiles a shared "
                       "nuisance separately in each input and underestimates the combined error (" + "; ".join(curve)
                       + "). Use the joint likelihood: give the published likelihoods, or curves in (POI, "
                       "theta_shared) with each shared constraint term removed, so the nuisance is profiled once"))
    if curve:
        return False
    ctx.check("correlation-declared-consistent", not conflict, evidence={"problems": conflict},
              message="the correlation model contradicts the declared correlations: " + "; ".join(conflict))
    if conflict:
        return False
    constraints = []
    for i in inp.ids:   # constraint terms an input still contains (tables with constraint_removed false)
        t = inp.terms[i]
        if t.kind == "table" and t.nuisances and t.constraint_removed is False:
            constraints.append({"aux_id": t.nuisances[0], "parameter": f"{t.nuisances[0]}@{i}", "kind": "gaussian"})
    for k in sorted(inp.users):   # and the ones this tool adds, once per nuisance
        constraints.append({"aux_id": k, "parameter": k, "kind": "gaussian"})
    rep = Report()
    check_model_card({"constraints": constraints}, "frequentist", rep, "$.combined_constraints")
    dups = [f.message for f in rep.errors if f.code == "stats.duplicate_auxiliary"]
    ctx.check("constraint-counted-once", not dups, evidence={"stats.duplicate_auxiliary": dups},
              message=("a constraint term would be counted twice (contracts/validate.py check_model_card, "
                       "stats.duplicate_auxiliary): " + "; ".join(dups) + ". Remove the constraint term of every "
                       "exposed nuisance from the inputs; it is added once"))
    if dups:
        return False
    canon = {}
    dup_ids = []
    for i in inp.ids:
        key = json.dumps(inp.raw[i], sort_keys=True)
        if key in canon:
            dup_ids.append([canon[key], i])
        canon.setdefault(key, i)
    ctx.check("duplicate-input", not dup_ids, evidence={"identical": dup_ids},
              message=("the same likelihood appears under two ids " + str(dup_ids) + ": a fully correlated copy "
                       "(rho = 1) would be counted twice; enter each measurement once"))
    return not dup_ids


def numeric_checks(ctx, res: dict) -> None:
    ctx.check("fit-converged", res["converged"], evidence={"converged": res["converged"]},
              message="a profile fit did not converge; the combined result is not reliable")
    ctx.check("interval-inside-range", all(res["inside"]), evidence={"inside": res["inside"]},
              message="-ln L does not rise by 1/2 inside the poi range on both sides: widen poi low/high")
    ctx.check("table-range", not res["table_edge"], evidence={"at_edge": res["table_edge"]},
              message="a profiled nuisance sits at the edge of its table grid: the table does not cover the fit")


def _blue_check(ctx, rows: list) -> None:
    weights = [r for r in rows if r is not None and r.get("weights") is not None]
    if not weights:
        ctx.check("blue-weights-positive", None)
        return
    worst = min(r["min_weight"] for r in weights)
    ctx.check("blue-weights-positive", worst >= 0, evidence={"min_weight": worst},
              message=(f"a Gaussian-approximation BLUE weight is negative ({worst:.3g}): with sigma_1 < sigma_2 and "
                       "rho > sigma_1 / sigma_2 the less precise input gets a negative weight; the combined value can "
                       "lie outside the inputs and depends strongly on the assumed correlation (show the rho scan)"))


def scan_rows(inp: Inputs, nuisance: str, values: list) -> dict:
    rows = []
    for r in values:
        prob = inp.problem({nuisance: r})
        res = fit(prob, inp.low, inp.high, inp.n_grid)
        b = blue(prob)
        rows.append({"rho": r, "value": res["value"], "interval": res["interval"], "minus": res["minus"],
                     "plus": res["plus"], "converged": res["converged"], "inside": all(res["inside"]),
                     "table_edge": bool(res["table_edge"]), "blue_min_weight": None if b is None else b.get("min_weight"),
                     "_res": res, "_blue": b})
    vals = [x["value"] for x in rows]
    widths = [x["interval"][1] - x["interval"][0] for x in rows if None not in x["interval"]]
    spread = {"value_min": min(vals), "value_max": max(vals), "value_range": max(vals) - min(vals),
              "width_min": min(widths) if widths else None, "width_max": max(widths) if widths else None,
              "open_interval_rows": len(rows) - len(widths),
              "open_interval_rho": [x["rho"] for x in rows if None in x["interval"]]}
    return {"nuisance": nuisance, "rows": rows, "spread": spread}


def _public(scan: dict) -> dict:
    return {"nuisance": scan["nuisance"], "spread": scan["spread"],
            "rows": [{k: v for k, v in r.items() if not k.startswith("_")} for r in scan["rows"]]}


def _merged(results: list) -> dict:
    """numeric_checks input over several fits (the nominal fit and every scan row): each must pass."""
    return {"converged": all(r["converged"] for r in results),
            "inside": [all(all(r["inside"]) for r in results)] * 2,
            "table_edge": [e for r in results for e in r["table_edge"]]}


def op_combine(ctx, inp: Inputs) -> dict:
    out = {"operation": "combine", "method": METHOD, "poi": inp.poi_name, "plan": inp.plan,
           "nuisances": sorted(inp.users)}
    if not structural_checks(ctx, inp):
        return dict(out, status="refused")
    prob = inp.problem()
    res = fit(prob, inp.low, inp.high, inp.n_grid)
    b = blue(prob)
    out.update({k: res[k] for k in ("value", "interval", "minus", "plus", "nll_min", "profile", "nuisances_at_mle")})
    out["rho"] = {k: inp.rho[k] for k in inp.shared}
    if res["disjoint"]:
        out["warnings"] = ["the profile falls below the interval threshold again outside the reported interval "
                           "(disjoint region); the interval is the one around the maximum"]
    if b is not None:
        out["blue"] = b
    scans = {k: scan_rows(inp, k, vals) for k, vals in inp.rho_scan.items()}
    rows = [r for sc in scans.values() for r in sc["rows"]]
    # the nominal fit and every scan row: a calibrating scan with a failed row cannot support the result (as rho-scan)
    numeric_checks(ctx, _merged([res] + [r["_res"] for r in rows]))
    _blue_check(ctx, [b] + [r["_blue"] for r in rows])
    if scans:
        out["rho_scan"] = {k: _public(s) for k, s in scans.items()}
    if inp.undeclared:
        done = all(k in scans for k in inp.undeclared)
        cal = None
        if done:
            used = [r for k in inp.undeclared for r in scans[k]["rows"]]
            good = all(r["converged"] and r["inside"] and not r["table_edge"] for r in used)
            cal = {"method": "rho-scan", "outcome": "holds" if good else "fails",
                   "verdict": "; ".join(f"{k}: central value range {scans[k]['spread']['value_range']:.4g} over rho "
                                        f"{inp.rho_scan[k]}, {scans[k]['spread']['open_interval_rows']} row(s) with "
                                        f"an open interval" for k in inp.undeclared)}
        ctx.check("rho-declared", False, evidence={"undeclared": inp.undeclared, "scanned": sorted(scans)},
                  calibration=cal,
                  message=("the correlation coefficient of " + ", ".join(inp.undeclared) + " is not declared: the "
                           "result at the nominal rho holds only with the attached rho scan"))
    else:
        ctx.check("rho-declared", True, evidence={"undeclared": []})
    return dict(out, status="ok")


def op_rho_scan(ctx, inp: Inputs, nuisance: str, values: list) -> dict:
    out = {"operation": "rho-scan", "method": METHOD, "poi": inp.poi_name, "plan": inp.plan,
           "nuisances": sorted(inp.users)}
    if nuisance not in inp.shared:
        raise CombineError(f"--nuisance {nuisance}: not a nuisance exposed by two or more inputs "
                           f"(shared: {inp.shared})")
    ctx.check("rho-in-unit-interval", values)
    if not structural_checks(ctx, inp):
        return dict(out, status="refused")
    scan = scan_rows(inp, nuisance, values)
    merged = {"converged": all(r["converged"] for r in scan["rows"]),
              "inside": [all(r["inside"] for r in scan["rows"])] * 2,
              "table_edge": [e for r in scan["rows"] for e in r["_res"]["table_edge"]]}
    numeric_checks(ctx, merged)
    _blue_check(ctx, [r["_blue"] for r in scan["rows"]])
    out["rho_scan"] = _public(scan)
    out["nominal_rho"] = inp.rho.get(nuisance)
    return dict(out, status="ok")


# ------------------------------------------------------------------------------------------------------- CLI
class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"label": LABEL, "status": "rejected", "error": message}))
        sys.exit(2)


def build_parser() -> argparse.ArgumentParser:
    p = _Parser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="command", required=True, parser_class=_Parser)
    helps = {"combine": "joint profile-likelihood combination with shared nuisances profiled once",
             "rho-scan": "the combination at each correlation coefficient of one shared nuisance"}
    from core.stats import applicability
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        if name == "rho-scan":
            g.add_argument("--nuisance", required=True, help="the shared nuisance whose rho is scanned")
            g.add_argument("--rho", required=True, help="comma-separated correlation coefficients in [0, 1]")
        applicability.add_argument(g)
    return p


def _json_safe(x):
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_safe(v) for v in x]
    return x


def run(command: str, doc: dict, options: dict, nuisance: str | None = None, rho_text: str | None = None) -> dict:
    """One operation on a parsed document (library entry; raises CombineError for a rejected input)."""
    from core.stats import applicability
    ctx = applicability.Context(applicability.load(ENTRY, command), options, error=CombineError)
    inp = Inputs(doc)
    if command == "combine":
        out = op_combine(ctx, inp)
    else:
        try:
            values = [float(v) for v in str(rho_text).split(",")]
        except ValueError:
            raise CombineError("--rho must be comma-separated numbers") from None
        values = rho_values(values, "--rho")
        out = op_rho_scan(ctx, inp, nuisance, values)
    return ctx.finish(out, out.pop("status"))


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        print(json.dumps({"label": LABEL, "status": "incomplete",
                          "error": "NumPy and SciPy are required: pip install numpy scipy"}))
        return 3
    from core.stats import applicability
    from core.status import exit_code
    try:
        options = applicability.read_options(args.applicability, CombineError)
        doc = read_json(args.input)
        out = run(args.command, doc, options, getattr(args, "nuisance", None), getattr(args, "rho", None))
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except (CombineError, applicability.ApplicabilityError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "operation": args.command, "error": str(exc)}))
        return 2
    print(json.dumps(_json_safe({"label": LABEL, **out}), indent=1, allow_nan=False))
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
