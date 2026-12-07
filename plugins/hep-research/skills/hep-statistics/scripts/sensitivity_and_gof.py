#!/usr/bin/env python3
"""Expected discovery sensitivity for a counting experiment, and a toy-calibrated goodness of fit for a binned
Poisson template model.

Subcommands:
  asimov-z  --s S --b B [--sigma-b SB]
            Median discovery significance from the Asimov data set (Cowan, Cranmer, Gross, Vitells 2011, eq. 97):
              Z_A = sqrt(2 ((s+b) ln(1 + s/b) - s)).
            With --sigma-b, the version with a background uncertainty (G. Cowan, "Discovery sensitivity for a
            counting experiment with background uncertainty", 2012 note, eq. 20), which assumes the background is
            constrained by a Poisson auxiliary measurement m ~ Pois(tau b) with tau = b / sigma_b^2 (not a Gaussian
            constraint):
              Z_A = sqrt(2 [(s+b) ln((s+b)(b+sb^2) / (b^2 + (s+b) sb^2)) - (b^2/sb^2) ln(1 + sb^2 s / (b (b+sb^2)))]).
            The large-b limits s/sqrt(b) and s/sqrt(b + sb^2) are printed only as such. For the expected median and
            1/2-sigma bands of an upper limit use core/stats poisson_diagnostics.py cls-limit (known background) or
            likelihood_limits.py profile-cls / multibin-limit.
  gof       --input FILE --toys N --seed S [--min-expected E]
            Fit nonnegative yields of fixed templates to binned counts (Poisson maximum likelihood), compute the
            saturated-model deviance D = 2 sum(nu - n + n ln(n/nu)) (zero-count terms by their limit 2 nu), and
            calibrate it with seeded toys drawn from the fitted model and refitted one by one. Pearson and Neyman
            chi2 are reported only when every fitted expectation is at least --min-expected (default 5 [Proposal])
            and every count is positive; otherwise they are withheld, not approximated. A good GoF p-value does not
            show the absence of bias: that needs closure or injection tests.

Input JSON for gof: {"observed": [n_i], "templates": {"name": [t_i], ...}} (templates are shapes; their yields are
fitted, each >= 0). Output: JSON with the statistic, the observed value, the toy p-value (binomial Monte Carlo error,
or a 95% bound with zero exceedances), the asymptotic chi2 reference (labeled as such), the seed and the toy count.
Needs NumPy (and SciPy for the chi2 reference). Exit codes: 0 ok; 1 the fit did not converge; 2 rejected input, or a
model that cannot describe the data at all (status 'infeasible': a bin with data where every template is zero).
Applicability (hep-statistics R6b): gof checks the conditions declared in contracts/tool_contracts/sensitivity_and_gof.json
(through core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives
overrides (skills/hep-statistics/references/applicability.md). A --min-expected other than the declared default is
recorded as a threshold override of chi2-expected-counts (the publication gate asks for its justification).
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

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from pathlib import Path  # noqa: E402

ENTRY = "skills/hep-statistics/scripts/sensitivity_and_gof.py"  # key of the declarations in the applicability table


def _applicability():
    """core.stats.applicability, imported when first used: importing this module changes neither sys.path nor the
    bytecode setting (the plugin root is added only if the import needs it, as when the file is run as a script)."""
    try:
        from core.stats import applicability
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        from core.stats import applicability
    return applicability


def z_asimov(s, b, sigma_b=None):
    if not (s >= 0 and b > 0) or (sigma_b is not None and not sigma_b > 0):
        raise ValueError("need s >= 0, b > 0 and sigma_b > 0")
    if sigma_b is None:
        return math.sqrt(2 * ((s + b) * math.log1p(s / b) - s))
    v = sigma_b ** 2
    t1 = (s + b) * math.log((s + b) * (b + v) / (b * b + (s + b) * v))
    t2 = (b * b / v) * math.log1p(v * s / (b * (b + v)))
    return math.sqrt(max(2 * (t1 - t2), 0.0))


def chi2_value(n, nu, form):
    """Pearson sum (n - nu)^2/nu or Neyman sum (n - nu)^2/n over the last axis (Neyman needs every n > 0)."""
    return np.sum((n - nu) ** 2 / (nu if form == "pearson" else n), axis=-1)


_ACTIVE_REL = 1e-12  # a yield at or below this fraction of (1 + total) whose gradient pushes it down is held there
_KKT_ABS = 1e-6      # KKT tolerance in units of the objective (-ln L or chi2), plus a floating-point allowance


def _objective(n, nu, form):
    """The objective minimized: Poisson sum(nu - n ln nu) (= -ln L up to a constant; zero-count terms nu), or
    Pearson's or Neyman's chi2."""
    if form == "poisson":
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.sum(nu - np.where(n > 0, n * np.log(np.where(n > 0, nu, 1.0)), 0.0), axis=-1)
    return chi2_value(n, nu, form)


def _grad_hess(n, A, y, form):
    nu = np.maximum(y @ A.T, 1e-300)
    if form == "poisson":
        g, w = (1.0 - n / nu) @ A, n / nu ** 2
    elif form == "pearson":
        g, w = (1.0 - n ** 2 / nu ** 2) @ A, 2.0 * n ** 2 / nu ** 3
    else:
        g, w = -2.0 * ((n - nu) / n) @ A, 2.0 / n
    return g, np.einsum("ti,ij,ik->tjk", w, A, A)


def _projected_newton(n, A, y, form, iters, tol):
    """Minimize the convex objective over yields y >= 0, each row of n separately. Newton steps on the free yields:
    a yield at (numerically) zero whose gradient pushes it below zero is held there (active set); the step is
    shortened so that no free yield falls below a tenth of its value, then halved until the objective does not
    increase. Converged: the relative step is below tol and the KKT conditions hold (|y_j g_j| for the free yields
    and the negative part of g_j * total for the held ones within 1e-6 objective units). Returns (y, converged)."""
    T, J = y.shape
    eye = np.eye(J)
    f = _objective(n, y @ A.T, form)
    small = np.zeros(T, bool)
    for it in range(iters + 1):
        g, h = _grad_hess(n, A, y, form)
        total = y.sum(axis=1, keepdims=True)
        floor = _ACTIVE_REL * (1.0 + total)
        held = (y <= floor) & (g > 0)
        scale = (_KKT_ABS + 1e-12 * (np.abs(f) + n.sum(axis=1)))[:, None]
        kkt = np.where(y <= floor, g * total >= -scale, np.abs(y * g) <= scale).all(axis=1)
        if it == iters or (it > 0 and np.all(small & kkt)):
            break
        free = ~held
        hm = h * free[:, :, None] * free[:, None, :] + eye * held[:, :, None] + 1e-12 * eye
        step = -np.linalg.solve(hm, np.where(free, g, 0.0)[..., None])[..., 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            limit = np.where(step < 0, 0.9 * y / -step, np.inf).min(axis=1)
        t = np.minimum(1.0, limit)
        for _ in range(60):
            y_new = y + t[:, None] * step
            f_new = _objective(n, y_new @ A.T, form)
            worse = ~(f_new <= f + 1e-14 * np.abs(f) + 1e-300)
            if not worse.any():
                break
            t = np.where(worse, t / 2, t)
        else:
            y_new, f_new = np.where(worse[:, None], y, y_new), np.where(worse, f, f_new)
        small = np.max(np.abs(y_new - y) / (1.0 + y), axis=1) < tol
        y, f = y_new, f_new
    return y, small & kkt


def fit_yields(n, A, em_iters=30, newton_iters=200, tol=1e-10):
    """Poisson ML of nonnegative yields y (columns of A are unit-normalized shapes) for each row of n.
    A few multiplicative (EM) updates, which keep y >= 0, then projected Newton steps on the convex -ln L
    (_projected_newton: yields whose optimum is 0 are held at the boundary, so they do not stall the others).
    Returns (y [T, J], converged [T])."""
    n = np.atleast_2d(np.asarray(n, float))
    col = A.sum(axis=0)
    y = np.tile(n.sum(axis=1, keepdims=True) / A.shape[1], (1, A.shape[1])) + 1e-9
    for _ in range(em_iters):
        nu = y @ A.T
        ratio = np.where(nu > 0, n / np.where(nu > 0, nu, 1.0), 0.0)
        y = y * (ratio @ A) / col
    return _projected_newton(n, A, y, "poisson", newton_iters, tol)


def deviance(n, nu):
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(n > 0, nu - n + n * np.log(n / nu), nu)
    return 2 * term.sum(axis=-1)


def gof(doc, toys, seed, min_expected=5.0):
    if not isinstance(doc, dict) or not isinstance(doc.get("templates"), dict) or not doc["templates"]:
        raise ValueError("input needs 'observed' and a non-empty 'templates' object")
    n = np.asarray(doc.get("observed", []), float)
    names = list(doc["templates"])
    A = np.asarray([doc["templates"][k] for k in names], float).T
    if n.ndim != 1 or n.size == 0 or A.shape[0] != n.size:
        raise ValueError("every template needs one entry per observed bin")
    if np.any(n < 0) or np.any(n != np.round(n)):
        raise ValueError("observed counts must be nonnegative integers")
    if not np.all(np.isfinite(A)) or np.any(A < 0) or np.any(A.sum(axis=0) <= 0):
        raise ValueError("templates must be finite, nonnegative and non-empty")
    if A.shape[1] >= n.size:
        raise ValueError("need more bins than templates for a goodness-of-fit test")
    empty = [int(i) for i in np.where((A.sum(axis=1) <= 0) & (n > 0))[0]]
    if empty:  # no yield can put events there: the model is infeasible, not a fit that failed to converge (STH-T3.8)
        return {"status": "infeasible", "error": f"bins {empty} have data but every template is zero there: no choice of "
                                                 "yields can describe them; add the missing component or drop the bins"}, 2
    A = A / A.sum(axis=0)
    y, conv = fit_yields(n, A)
    if not conv[0]:
        return {"status": "failed", "error": "the fit of the observed data did not converge"}, 1
    nu = (y @ A.T)[0]
    if np.any((nu <= 0) & (n > 0)):
        return {"status": "failed", "error": "a bin with data has zero fitted expectation (model infeasible)"}, 1
    d_obs = float(deviance(n, nu))
    rng = np.random.default_rng(seed)
    nt = rng.poisson(nu, size=(toys, n.size)).astype(float)
    yt, ct = fit_yields(nt, A)
    d_toys = deviance(nt, yt @ A.T)
    failed = int(np.sum(~ct))
    k = int(np.sum(d_toys >= d_obs - 1e-9))
    ndof = n.size - A.shape[1]
    res = {"status": "ok", "statistic": "saturated Poisson deviance", "observed": d_obs, "ndof": ndof,
           "fitted_yields": dict(zip(names, map(float, y[0]))), "toys": toys, "seed": seed, "exceedances": k,
           "toy_fits_not_converged": failed,
           "calibration": "toys from the fitted model, each refitted (parametric bootstrap)"}
    if failed:
        res["note"] = "some toy fits did not converge; they are kept in the count, check the model"
    if k == 0:
        res.update(p_value=None, p_upper_95=1 - 0.05 ** (1 / toys))
    else:
        p = k / toys
        res.update(p_value=p, mc_error=math.sqrt(p * (1 - p) / toys))
    try:
        from scipy.stats import chi2
        res["asymptotic_reference"] = {"p_value": float(chi2.sf(d_obs, ndof)),
                                       "label": f"chi2 with {ndof} dof; valid only for large expected counts"}
    except ImportError:
        pass
    res["min_fitted_expectation"] = float(np.min(nu))
    res["min_observed_count"] = int(np.min(n))
    if np.all(nu >= min_expected) and np.all(n > 0):
        res["pearson_chi2"] = float(np.sum((n - nu) ** 2 / nu))
        res["neyman_chi2"] = float(np.sum((n - nu) ** 2 / n))
    else:
        res["chi2_withheld"] = f"Pearson/Neyman chi2 need every fitted expectation >= {min_expected} and every count > 0"
    return res, 0


def build_parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("asimov-z")
    a.add_argument("--s", type=float, required=True)
    a.add_argument("--b", type=float, required=True)
    a.add_argument("--sigma-b", type=float)
    g = sub.add_parser("gof")
    g.add_argument("--input", required=True)
    g.add_argument("--toys", type=int, default=1000)
    g.add_argument("--seed", type=int, required=True)
    g.add_argument("--min-expected", type=float, default=None,
                   help="fitted expectation below which Pearson/Neyman chi2 are withheld (default: the declared "
                        "chi2-expected-counts threshold, 5 [Proposal])")
    _applicability().add_argument(g)
    return p


def _gof_context(args):
    """The applicability context of gof; a --min-expected other than the declared default is a threshold override."""
    ap = _applicability()
    ctx = ap.Context(ap.load(ENTRY, "gof"), ap.read_options(args.applicability, ValueError), error=ValueError)
    cond = "chi2-expected-counts"
    if args.min_expected is not None:
        given = ctx._overrides.get(cond)
        if given is not None and given.get("value") != args.min_expected:
            raise ValueError(f"--min-expected {args.min_expected:g} differs from the {cond} override "
                             f"{given.get('value')!r} in --applicability")
        if given is None and args.min_expected != ctx.threshold(cond):
            ctx._overrides[cond] = {"condition": cond, "value": args.min_expected}
    return ctx


def _gof_ledger(ctx, out: dict) -> None:
    if out.get("status") == "failed":
        ctx.check("fit-converged", False, message=out.get("error"))
        return
    ctx.check("fit-converged", True)
    ctx.check("toy-fit-failures", out["toy_fits_not_converged"] / out["toys"],
              message=f"{out['toy_fits_not_converged']} of {out['toys']} toy fits did not converge and are kept in the "
                      "count: the toy p-value may be biased; check the model")
    ctx.check("chi2-expected-counts", out["min_fitted_expectation"] if out["min_observed_count"] > 0 else 0.0,
              evidence={"min_fitted_expectation": out["min_fitted_expectation"],
                        "min_observed_count": out["min_observed_count"]},
              message="Pearson and Neyman chi2 are withheld: a fitted expectation is below the threshold or a count is "
                      "zero; use the toy-calibrated deviance p-value")


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "asimov-z":
            z = z_asimov(args.s, args.b, args.sigma_b)
            out = {"z_asimov": z, "s": args.s, "b": args.b, "sigma_b": args.sigma_b,
                   "formula": "Cowan et al. 2011 eq. 97" if args.sigma_b is None else
                   "Cowan 2012 note eq. 20 (Poisson auxiliary measurement, tau = b / sigma_b^2)",
                   "large_b_limit": {"value": args.s / math.sqrt(args.b + (args.sigma_b or 0) ** 2),
                                     "label": "s/sqrt(b + sigma_b^2): large-b limit only, not a significance"}}
            code = 0
        else:
            if np is None:
                raise ValueError("NumPy is required for gof")
            if args.toys < 1:
                raise ValueError("--toys must be positive")
            try:
                ctx = _gof_context(args)
            except _applicability().DeclarationMissing as exc:
                print(json.dumps({"status": "incomplete", "error": str(exc)}))
                return 3
            with open(args.input, encoding="utf-8") as fh:
                out, code = gof(json.load(fh), args.toys, args.seed, ctx.threshold("chi2-expected-counts"))
            if out.get("status") in ("ok", "failed"):
                _gof_ledger(ctx, out)
                out = ctx.finish(out, out["status"])
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(out, indent=1))
    return code


if __name__ == "__main__":
    sys.exit(main())
