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
  fit       --input FILE
            Fit nonnegative template yields to unweighted binned counts with the Poisson likelihood (the
            Baker-Cousins likelihood chi2 = the deviance D above), valid at any count: the default for fits to
            unweighted histograms. With every yield free the fitted total equals the observed total exactly. Pearson
            and Neyman chi2 at the fitted point are shown for display only, under the gof rule (--min-expected).
            Weighted histograms are rejected (the Poisson likelihood does not apply to them).
  chi2-fit  --input FILE --form pearson|neyman
            The same model fitted by minimizing Pearson's sum (n - nu)^2/nu or Neyman's sum (n - nu)^2/n. Both bias
            the fitted normalization, and the bias accumulates over the k bins: with one free normalization the
            fitted total tends to N + (k - 1)/2 (Pearson) or N - (k - 1) (Neyman) for N observed events at high
            counts per bin (it does not vanish there); the output and the routing use k/2 and k, a conservative
            bound. Neyman with a zero count is undefined and refused (exit 1); a count or fitted expectation
            below --min-expected (default 5 [Proposal]), or a normalization bias (k/2 or k) above 0.1 [Proposal] of
            the Poisson error sqrt(N) of the total, routes to fit (Baker-Cousins).
  compare-weighted  --input FILE --toys N --seed S
            Homogeneity of two weighted histograms (sum of weights w and of squared weights s2 per bin):
              X2 = sum_i (W1 w2_i - W2 w1_i)^2 / (W1^2 s2_2i + W2^2 s2_1i),  W_j = sum_i w_ji,
            the binned chi2 of hep-ml's domain_shift_report.py, over bins not empty in both. It follows chi2 with
            (bins - 1) degrees of freedom only for unweighted or uniformly weighted histograms with large effective
            counts; when the weight scale s2/w differs between bins it ignores the covariance of each bin with the
            random total. The p-value is therefore calibrated with seeded toys: each bin is a scaled Poisson variable
            (w = r m, m ~ Poisson(W_j p_i / r_ji), r_ji = s2_ji / w_ji, the total weight of an empty bin's histogram
            for its r), with the common bin probabilities p_i estimated from both histograms; toy p-value
            (1 + #{X2_toy >= X2_obs}) / (toys + 1). The asymptotic reference is printed only when the weight scale
            is uniform across bins and every effective count w^2/s2 is at least 5 [Proposal]. Negative weights are
            rejected. The scaled Poisson is exact for one event weight per bin and matches only the mean and variance
            of a weight distribution within a bin; p_i is a plug-in estimate, not the maximum-likelihood one. The
            calibration was validated with one weight per bin and 50 to 1000 events per bin (VALIDATION HEPSTATS-TST-3),
            not at low effective counts.

Input JSON for gof: {"observed": [n_i], "templates": {"name": [t_i], ...}} (templates are shapes; their yields are
fitted, each >= 0). Output: JSON with the statistic, the observed value, the toy p-value (binomial Monte Carlo error,
or a 95% bound with zero exceedances), the asymptotic chi2 reference (labeled as such), the seed and the toy count.
fit and chi2-fit read the same input. compare-weighted reads {"histogram_1": {"sumw": [...], "sumw2": [...]},
"histogram_2": {...}} (equal bin counts).
Needs NumPy (and SciPy for the chi2 reference of gof). Exit codes: 0 ok; 1 the fit did not converge, or chi2-fit refused
(Neyman with a zero count); 2 rejected input, or a model that cannot describe the data at all (status 'infeasible':
a bin with data where every template is zero); 3 incomplete (applicability declaration missing).
Applicability (hep-statistics R6b, TST-3): every subcommand except asimov-z checks the conditions declared in
contracts/tool_contracts/sensitivity_and_gof.json (through core/stats/applicability_table.json) and prints them as
"assumption_ledger"; --applicability FILE gives overrides (skills/hep-statistics/references/applicability.md). A
--min-expected other than the declared default is recorded as a threshold override of chi2-expected-counts (gof,
fit) or chi2-fit-counts (chi2-fit); the publication gate asks for its justification.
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
    q0 = _core_poisson().asimov_q0_counting        # the shared implementation (core/stats/_poisson.py, R5b)
    if sigma_b is None:
        return math.sqrt(q0(s, b))
    return math.sqrt(max(q0(s, b, sigma_b ** 2), 0.0))


def _core_poisson():
    """core.stats._poisson, imported when first used (as _applicability)."""
    try:
        from core.stats import _poisson
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        from core.stats import _poisson
    return _poisson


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


def _rounding_allowance(n, nu, f, form):
    """The floating-point uncertainty of the objective at the means nu: an increase within it is rounding, not a worse
    point. Near the minimum the decrease a Newton step predicts can be far below it (Neyman chi2 at N = 1e6: ~1e-18
    against ~1e-13 from rounding nu ~ 1e5), and halving on noise rejected every step, so a fit at the optimum failed its
    KKT check on one platform (macOS CI, PR #481). The bound is 32 ulp of each mean times |df/dnu|, plus 1e-14 |f|."""
    nu = np.maximum(nu, 1e-300)
    if form == "poisson":
        d = np.abs(1.0 - n / nu)
    elif form == "pearson":
        d = np.abs(1.0 - n ** 2 / nu ** 2)
    else:
        d = np.abs(2.0 * (n - nu) / np.where(n > 0, n, 1.0))
    return 1e-14 * np.abs(f) + 32 * np.finfo(float).eps * np.sum(d * nu, axis=-1) + 1e-300


def _projected_newton(n, A, y, form, iters, tol):
    """Minimize the convex objective over yields y >= 0, each row of n separately. Newton steps on the free yields:
    a yield at (numerically) zero whose gradient pushes it below zero is held there (active set); the step is
    shortened so that no free yield above that floor falls below a tenth of its value, a free yield at the floor
    that the step moves down is projected to 0 (so it cannot shorten the step of the others), and the step is
    halved until the objective does not increase beyond its rounding (_rounding_allowance). Converged: the relative
    step is below tol and the KKT conditions hold (|y_j g_j| for the free yields and the negative part of g_j * total
    for the held ones within 1e-6 objective units). Returns (y, converged)."""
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
            limit = np.where((step < 0) & (y > floor), 0.9 * y / -step, np.inf).min(axis=1)
        t = np.minimum(1.0, limit)
        allow = _rounding_allowance(n, y @ A.T, f, form)
        for _ in range(60):
            y_new = np.maximum(y + t[:, None] * step, 0.0)  # a yield at the floor moving down is projected to 0
            f_new = _objective(n, y_new @ A.T, form)
            worse = ~(f_new <= f + allow)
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


def _template_model(doc, purpose="gof"):
    """(n, A with unit-normalized columns, template names, None) from a gof/fit input, or (.., infeasible output) when
    a bin with data has every template zero there. Malformed input raises ValueError (exit 2). purpose "gof" needs
    more bins than templates; "fit" needs observed counts (unweighted integers) that are not all zero."""
    if not isinstance(doc, dict) or not isinstance(doc.get("templates"), dict) or not doc["templates"]:
        raise ValueError("input needs 'observed' and a non-empty 'templates' object")
    n = np.asarray(doc.get("observed", []), float)
    names = list(doc["templates"])
    A = np.asarray([doc["templates"][k] for k in names], float).T
    if n.ndim != 1 or n.size == 0 or A.shape[0] != n.size:
        raise ValueError("every template needs one entry per observed bin")
    if not np.all(np.isfinite(n)) or np.any(n < 0) or np.any(n != np.round(n)):
        raise ValueError("observed counts must be nonnegative integers" + (
            "; the Poisson likelihood (Baker-Cousins) does not apply to weighted histograms: compare two weighted "
            "histograms with compare-weighted" if purpose == "fit" else ""))
    if not np.all(np.isfinite(A)) or np.any(A < 0) or np.any(A.sum(axis=0) <= 0):
        raise ValueError("templates must be finite, nonnegative and non-empty")
    if purpose == "gof" and A.shape[1] >= n.size:
        raise ValueError("need more bins than templates for a goodness-of-fit test")
    if purpose == "fit" and A.shape[1] > n.size:
        raise ValueError("need at least as many bins as templates for a fit")
    if purpose == "fit" and n.sum() <= 0:
        raise ValueError("every observed count is zero: nothing to fit")
    empty = [int(i) for i in np.where((A.sum(axis=1) <= 0) & (n > 0))[0]]
    if empty:  # no yield can put events there: the model is infeasible, not a fit that failed to converge (STH-T3.8)
        return n, A, names, {"status": "infeasible", "error": f"bins {empty} have data but every template is zero "
                                                              "there: no choice of yields can describe them; add the "
                                                              "missing component or drop the bins"}
    return n, A / A.sum(axis=0), names, None


def gof(doc, toys, seed, min_expected=5.0):
    n, A, names, infeasible = _template_model(doc)
    if infeasible:
        return infeasible, 2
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
           "fit_statistic": "Poisson likelihood (Baker-Cousins likelihood chi2)",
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
    _display_chi2(res, n, nu, min_expected)
    return res, 0


FORMS = ("pearson", "neyman")


def chi2_value(n, nu, form):
    """Pearson sum (n - nu)^2/nu or Neyman sum (n - nu)^2/n over the last axis (Neyman needs every n > 0)."""
    return np.sum((n - nu) ** 2 / (nu if form == "pearson" else n), axis=-1)


def fit_yields_chi2(n, A, form, start, iters=200, tol=1e-10):
    """Minimize Pearson's or Neyman's chi2 (both convex in y) over nonnegative yields y, each row of n, from start
    (the Poisson ML yields), by the projected Newton steps of fit_yields. Returns (y, converged)."""
    n = np.atleast_2d(np.asarray(n, float))
    return _projected_newton(n, A, np.array(start, float, copy=True), form, iters, tol)


def _display_chi2(res, n, nu, min_expected):
    """Pearson and Neyman chi2 at the fitted point, for display, under the gof rule (else withheld)."""
    if np.all(nu >= min_expected) and np.all(n > 0):
        res["pearson_chi2"] = float(np.sum((n - nu) ** 2 / nu))
        res["neyman_chi2"] = float(np.sum((n - nu) ** 2 / n))
    else:
        res["chi2_withheld"] = f"Pearson/Neyman chi2 need every fitted expectation >= {min_expected} and every count > 0"


def fit_counts(doc, min_expected=5.0):
    """Poisson maximum-likelihood (Baker-Cousins) fit of nonnegative template yields to unweighted counts.
    Returns (output, exit code)."""
    n, A, names, infeasible = _template_model(doc, "fit")
    if infeasible:
        return infeasible, 2
    y, conv = fit_yields(n, A)
    nu = (y @ A.T)[0]
    if not conv[0] or np.any((nu <= 0) & (n > 0)):
        return {"status": "failed", "error": "the Poisson fit of the observed data did not converge" if not conv[0]
                else "a bin with data has zero fitted expectation (model infeasible)"}, 1
    res = {"status": "ok", "form": "baker-cousins", "statistic": "Poisson likelihood (Baker-Cousins likelihood chi2)",
           "fitted_yields": dict(zip(names, map(float, y[0]))), "fitted_total": float(nu.sum()),
           "observed_total": int(n.sum()), "bins": int(n.size), "templates": len(names),
           "deviance": float(deviance(n, nu)), "ndof": int(n.size - len(names)),
           "min_fitted_expectation": float(np.min(nu)), "min_observed_count": int(np.min(n)),
           "note": "maximum-likelihood yields, valid at any count; with every yield free the fitted total equals the "
                   "observed total; for a goodness-of-fit p-value use gof (toy-calibrated deviance)"}
    _display_chi2(res, n, nu, min_expected)
    return res, 0


def normalization_bias_over_error(form, bins, total):
    """Conservative normalization bias of a Pearson (+k/2) or Neyman (-k) fit in units of sqrt(N); the high-count limit
    for one free normalization is (k - 1)/2 or k - 1."""
    return (bins / 2.0 if form == "pearson" else float(bins)) / math.sqrt(total)


def chi2_fit(n, A, names, form, start):
    """Pearson or Neyman chi2 fit (the applicability checks are made by the caller). Returns (output, exit code)."""
    y, conv = fit_yields_chi2(n, A, form, start)
    nu = (y @ A.T)[0]
    if not conv[0]:
        return {"status": "failed", "error": f"the {form} chi2 fit of the observed data did not converge"}, 1
    k, total = int(n.size), int(n.sum())
    bias = k / 2.0 if form == "pearson" else -float(k)
    res = {"status": "ok", "form": form, "statistic": f"{form.capitalize()} chi2",
           "fitted_yields": dict(zip(names, map(float, y[0]))), "fitted_total": float(nu.sum()),
           "observed_total": total, "bins": k, "templates": len(names),
           "chi2": float(chi2_value(n, nu, form)), "ndof": int(k - len(names)),
           "expected_normalization_bias": {"value": bias, "relative": bias / total,
                                           "label": "conservative: k/2 (Pearson) or k (Neyman); with one free "
                                                    "normalization the high-count limit is (k - 1)/2 or k - 1; it "
                                                    "accumulates over bins and does not vanish at high counts"},
           "note": "display or high-count use only; the Poisson likelihood (fit) gives the maximum-likelihood yields "
                   "and the exact total"}
    return res, 0


def _histogram(doc, key):
    h = doc.get(key)
    if not isinstance(h, dict) or not isinstance(h.get("sumw"), list) or not isinstance(h.get("sumw2"), list):
        raise ValueError(f"input needs '{key}' with lists 'sumw' and 'sumw2'")
    try:
        w, s2 = np.asarray(h["sumw"], float), np.asarray(h["sumw2"], float)
    except (TypeError, ValueError):
        raise ValueError(f"'{key}': sumw and sumw2 must be numbers") from None
    if w.ndim != 1 or w.shape != s2.shape or not np.all(np.isfinite(w)) or not np.all(np.isfinite(s2)):
        raise ValueError(f"'{key}': sumw and sumw2 must be finite lists of equal length")
    return w, s2


def weighted_chi2(w, s2):
    """X2 of two weighted histograms; w, s2 shaped [..., 2, k]. Bins empty in both histograms are skipped; nan when
    a histogram has zero total weight."""
    W = w.sum(axis=-1, keepdims=True)
    num = (W[..., 0, :] * w[..., 1, :] - W[..., 1, :] * w[..., 0, :]) ** 2
    den = W[..., 0, :] ** 2 * s2[..., 1, :] + W[..., 1, :] ** 2 * s2[..., 0, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        x2 = np.where(den > 0, num / np.where(den > 0, den, 1.0), 0.0).sum(axis=-1)
    return np.where((W[..., 0, 0] > 0) & (W[..., 1, 0] > 0), x2, np.nan)


def compare_weighted(doc, toys, seed, chunk=20000):
    """Toy-calibrated homogeneity test of two weighted histograms (module docstring). Returns (output, facts) where
    facts are the values the applicability conditions check."""
    if not isinstance(doc, dict):
        raise ValueError("input must be a JSON object with 'histogram_1' and 'histogram_2'")
    (w1, s1), (w2, s2b) = _histogram(doc, "histogram_1"), _histogram(doc, "histogram_2")
    if w1.size != w2.size or w1.size < 2:
        raise ValueError("the two histograms need the same number of bins, at least 2")
    w, s2 = np.stack([w1, w2]), np.stack([s1, s2b])
    consistent = bool(np.all(w >= 0) and np.all(s2 >= 0) and np.all((w > 0) == (s2 > 0))
                      and np.all(s2 <= w ** 2 * (1 + 1e-12)))
    if not consistent:
        return None, {"weights_consistent_nonnegative": False}
    W = w.sum(axis=1)
    if np.any(W <= 0):
        raise ValueError("each histogram needs a positive total weight")
    used = (w[0] + w[1]) > 0
    k_used = int(used.sum())
    if k_used < 2:
        raise ValueError("need at least 2 bins that are not empty in both histograms")
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(w > 0, s2 / np.where(w > 0, w, 1.0), (s2.sum(axis=1) / W)[:, None])
        neff = np.where(w > 0, w ** 2 / np.where(s2 > 0, s2, 1.0), 0.0)
    spread = max(float(r[j][w[j] > 0].max() / r[j][w[j] > 0].min() - 1.0) for j in range(2))
    x2_obs = float(weighted_chi2(w, s2))
    p_hat = np.where(used, (w[0] / r[0] + w[1] / r[1]) / (W[0] / r[0] + W[1] / r[1]), 0.0)
    p_hat = p_hat / p_hat.sum()
    lam = W[:, None] * p_hat[None, :] / r
    rng = np.random.default_rng(seed)
    exceed = undefined = 0
    done = 0
    while done < toys:
        m = rng.poisson(lam, size=(min(chunk, toys - done), 2, w1.size)).astype(float)
        x2 = weighted_chi2(r * m, r * r * m)
        bad = ~np.isfinite(x2)
        undefined += int(bad.sum())
        exceed += int(np.sum(bad | (x2 >= x2_obs - 1e-9 * max(1.0, x2_obs))))
        done += m.shape[0]
    out = {"status": "ok", "statistic": "weighted binned chi2 (W1 w2 - W2 w1)^2 / (W1^2 s2_2 + W2^2 s2_1)",
           "observed": x2_obs, "ndof": k_used - 1, "bins_used": k_used, "total_weights": [float(W[0]), float(W[1])],
           "toys": toys, "seed": seed, "exceedances": exceed, "p_value": (1 + exceed) / (toys + 1),
           "toys_undefined": undefined,
           "calibration": "parametric bootstrap: scaled-Poisson bins (w = r m, m ~ Poisson(W p / r)) with the common "
                          "bin probabilities estimated from both histograms; p = (1 + exceedances) / (toys + 1)",
           "weight_scale_spread": spread, "min_effective_count": float(neff[:, used].min())}
    if undefined:
        out["note"] = "toys with an empty histogram have no statistic; they are counted as exceedances"
    return out, {"weights_consistent_nonnegative": True, "weight_scale_spread": spread,
                 "min_effective_count": out["min_effective_count"]}


def _chi2_sf(x, ndf):
    """The chi2 survival function of core/stats/statistical_toys.py (standard library)."""
    try:
        from core.stats.statistical_toys import chi2_sf
    except ImportError:
        root = str(Path(__file__).resolve().parents[3])
        if root not in sys.path:
            sys.path.insert(0, root)
        from core.stats.statistical_toys import chi2_sf
    return chi2_sf(float(x), int(ndf))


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
    f = sub.add_parser("fit")
    f.add_argument("--input", required=True)
    f.add_argument("--min-expected", type=float, default=None,
                   help="fitted expectation below which the displayed Pearson/Neyman chi2 are withheld (default: the "
                        "declared chi2-expected-counts threshold, 5 [Proposal])")
    _applicability().add_argument(f)
    c = sub.add_parser("chi2-fit")
    c.add_argument("--input", required=True)
    c.add_argument("--form", choices=FORMS, required=True)
    c.add_argument("--min-expected", type=float, default=None,
                   help="count or fitted expectation below which the fit routes to the Poisson likelihood (default: "
                        "the declared chi2-fit-counts threshold, 5 [Proposal])")
    _applicability().add_argument(c)
    w = sub.add_parser("compare-weighted")
    w.add_argument("--input", required=True)
    w.add_argument("--toys", type=int, default=1000)
    w.add_argument("--seed", type=int, required=True)
    _applicability().add_argument(w)
    return p


def _gof_context(args, operation="gof", cond="chi2-expected-counts", options=None):
    """The applicability context of an operation; a --min-expected other than the declared default is a threshold
    override of cond. options: already-read --applicability options (default: read args.applicability)."""
    ap = _applicability()
    if options is None:
        options = ap.read_options(args.applicability, ValueError)
    ctx = ap.Context(ap.load(ENTRY, operation), options, error=ValueError)
    if getattr(args, "min_expected", None) is not None:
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


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _merge(first, out):
    """A routed run: the origin's ledger (with its method-switched item) followed by the target's."""
    out["assumption_ledger"] = first.ledger() + out.get("assumption_ledger", [])
    if first.warnings:
        out["warnings"] = first.warnings + [w for w in out.get("warnings", []) if w not in first.warnings]
    out["status"] = first.status(out.get("status", "ok"))
    return out


def run_fit(args, doc, options=None):
    ctx = _gof_context(args, "fit", options=options)
    out, code = fit_counts(doc, ctx.threshold("chi2-expected-counts"))
    if out.get("status") == "failed":
        ctx.check("fit-converged", False, message=out.get("error"))
    elif out.get("status") == "ok":
        ctx.check("fit-converged", True)
        ctx.check("chi2-expected-counts", out["min_fitted_expectation"] if out["min_observed_count"] > 0 else 0.0,
                  evidence={"min_fitted_expectation": out["min_fitted_expectation"],
                            "min_observed_count": out["min_observed_count"]},
                  message="the displayed Pearson and Neyman chi2 are withheld: a fitted expectation is below the "
                          "threshold or a count is zero (the Poisson fit itself is valid at any count)")
    else:
        return out, code
    return ctx.finish(out, out["status"]), code


def run_chi2_fit(args, doc):
    ap = _applicability()
    options = ap.read_options(args.applicability, ValueError)
    own = {c["id"] for c in ap.load(ENTRY, "chi2-fit")["conditions"]}
    target = {c["id"] for c in ap.load(ENTRY, "fit")["conditions"]}
    unknown = [o["condition"] for o in options["overrides"] if o["condition"] not in own | target]
    if unknown:
        raise ValueError(f"override of {unknown[0]!r}: no such applicability condition of chi2-fit or of fit (its "
                         "route target)")
    # overrides of fit's own conditions are kept for the routed fit (a condition of both applies to both)
    routed = dict(options, overrides=[o for o in options["overrides"] if o["condition"] in target], evidence=[])
    ctx = _gof_context(args, "chi2-fit", "chi2-fit-counts",
                       options=dict(options, overrides=[o for o in options["overrides"] if o["condition"] in own]))
    n, A, names, infeasible = _template_model(doc, "fit")
    if infeasible:
        return infeasible, 2
    y0, c0 = fit_yields(n, A)
    if args.form == "neyman":
        ctx.check("neyman-zero-count", bool(np.all(n > 0)), evidence={"min_observed_count": int(np.min(n))},
                  message="Neyman's chi2 divides by the observed counts and is undefined with a zero count; it was "
                          "asked for explicitly, so the fit is refused: fit (Baker-Cousins) is valid at any count")
        if ctx.fired.get("neyman-zero-count") == "refuse":
            return ctx.finish({"status": "refused", "form": "neyman",
                               "error": "Neyman chi2 is undefined: an observed count is zero"}, "refused"), 1
    nu0 = (y0 @ A.T)[0]
    counts = float(min(np.min(n), np.min(nu0)))
    ctx.check("chi2-fit-counts", counts, evidence={"min_observed_count": int(np.min(n)),
                                                   "min_fitted_expectation_poisson": float(np.min(nu0))})
    ctx.check("chi2-normalization-bias", normalization_bias_over_error(args.form, n.size, n.sum()),
              evidence={"bins": int(n.size), "observed_total": int(n.sum()),
                        "bias_over_sqrt_total": normalization_bias_over_error(args.form, n.size, n.sum())})
    if "route" in (ctx.fired.get("chi2-fit-counts"), ctx.fired.get("chi2-normalization-bias")):
        out, code = run_fit(argparse.Namespace(min_expected=None, applicability=None), doc, routed)
        out["requested_form"] = args.form
        return _merge(ctx, out), code
    out, code = chi2_fit(n, A, names, args.form, y0)
    ctx.check("fit-converged", out["status"] == "ok", message=out.get("error"))
    return ctx.finish(out, out["status"]), code


def run_compare_weighted(args, doc):
    if args.toys < 1:
        raise ValueError("--toys must be positive")
    ap = _applicability()
    ctx = ap.Context(ap.load(ENTRY, "compare-weighted"), ap.read_options(args.applicability, ValueError),
                     error=ValueError)
    out, facts = compare_weighted(doc, args.toys, args.seed)
    ctx.check("nonnegative-weights", facts["weights_consistent_nonnegative"])  # reject raises
    ctx.check("weights-uniform-across-bins", facts["weight_scale_spread"],
              message="the weight scale s2/w differs between bins: X2 is not chi2(bins - 1) distributed; the "
                      "asymptotic reference is withheld and the toy p-value is the result")
    ctx.check("effective-counts", facts["min_effective_count"],
              message="an effective count w^2/s2 is below the threshold: the asymptotic reference is withheld and the "
                      "toy p-value is the result")
    if not ({"weights-uniform-across-bins", "effective-counts"} & set(ctx.fired)):
        out["asymptotic_reference"] = {"p_value": _chi2_sf(out["observed"], out["ndof"]),
                                       "label": f"chi2 with {out['ndof']} dof: uniform weights and large effective "
                                                "counts; asymptotic only"}
    else:
        out["asymptotic_reference"] = None
    return ctx.finish(out, "ok"), 0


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
        elif args.cmd in ("fit", "chi2-fit", "compare-weighted"):
            if np is None:
                raise ValueError(f"NumPy is required for {args.cmd}")
            try:
                doc = _read(args.input)
                runner = {"fit": run_fit, "chi2-fit": run_chi2_fit, "compare-weighted": run_compare_weighted}
                out, code = runner[args.cmd](args, doc)
            except _applicability().DeclarationMissing as exc:
                print(json.dumps({"status": "incomplete", "error": str(exc)}))
                return 3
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
