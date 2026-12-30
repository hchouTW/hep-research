#!/usr/bin/env python3
"""Handling of systematic templates: positivity guard, smoothing, symmetrization, pruning by impact, decorrelation
across eras and template morphing, each with a "with versus without" comparison (hep-statistics MOD-2).

Purpose: turn raw systematic variations into the templates a binned likelihood uses, and show what each treatment
does to the result. The template set is a shape-limit input of core/stats/likelihood_limits.py (bins {n, b, s,
mc_stat}, nuisances background_norm / signal_norm / background_shape / signal_shape, optional correlation); every
operation that changes it prints the changed set as "shape_input", which shape-limit and
core/stats/model_adapters.py shape_spec() (the model-spec/1 binding) read unchanged. The likelihood is shape-limit's
_ShapeModel: Poisson bins, mu s + b, unit-constrained nuisances.

Subcommands (each is an operation of contracts/tool_contracts/syst_templates.json):
  fit          mu_hat and its Hessian sigma for a template set, on the observed counts or on the Asimov data set
               (--compare-on), with the positivity guard at every evaluated parameter point. With a piecewise interpolation
               (code0, code1) also mu_errors, the lower and upper error where the profile -ln L is 1/2 above its minimum.
  positivity   per nuisance and jointly, where the expected yield of a sample in a bin reaches zero or below as the
               nuisances move (histosys code0 and code4p, normsys code0, the additive sum of several shape shifts),
               and the largest symmetric box |theta| <= a in which every yield stays positive (to declare as a bound).
  smooth       smooth the relative variation (up - nominal) / nominal and (down - nominal) / nominal of named shape
               nuisances: --method poly (weighted least squares, --degree) or kernel (Gaussian kernel in the bin index,
               --bandwidth in bins). A smoothing whose residuals from the raw variation are significant (chi2 with the
               MC errors up_err / down_err, p below the threshold) removed a real shape effect: that nuisance keeps its
               raw templates (route). The POI result is compared with the unsmoothed one.
  symmetrize   --method average (up and down replaced by nominal +- (up - down) / 2), mirror-up, mirror-down
               (down = 2 nominal - up, or the reverse), larger-side (the side with the larger total |shift|, mirrored;
               chosen for the whole template, never bin by bin) or one-sided (down = nominal). A two-point variation
               ("two_point": true, or no down) takes only mirror-up or one-sided. Both shifts moving the same way in
               most of the shift is refused for average (it would cancel the effect). A mirrored template below 0 in a
               bin fails (never clipped). The POI result is compared with the raw one.
  prune        impacts by refit on the Asimov data set (each nuisance fixed at +-1 with the others refitted; POI shift
               over sigma_mu); nuisances below --impact-threshold are pruning candidates (by impact on the result, never
               by template size). The pruned and the full set are both fitted on the analysis data (--compare-on); when
               the POI result moves by more than the declared threshold the pruning is not adopted and the full set is
               the result (route). Decisions on the observed data need the declaration pruning-frozen-before-unblinding.
  decorrelate  build one template set from several eras: each systematic carries era_correlation (correlated |
               uncorrelated | partial with rho; the vocabulary of systematics[].era_correlation of
               ext_measurement_spec.json, read from --measurement-spec by name when the input does not give it).
               correlated: one nuisance over all eras; uncorrelated: one per era; partial: one per era with constraint
               correlation rho. The result under the declared scheme, under all-correlated and all-uncorrelated, and a
               rho scan (--rho-scan) for partial systematics are reported. Channels and experiments are not handled:
               that needs a contract change of the measurement spec, never a parallel field.
  morph        a template at a parameter value (mass, width) between template points: --method vertical (bin contents
               interpolated linearly), horizontal (quantile functions interpolated, Read 1999), moment (mean and width
               interpolated, each neighbour shifted and scaled, Baak et al. 2015) or quadratic (EFT morphing: per bin
               b + sum c_k I_k + sum c_k c_l Q_kl solved from the template points, one or two coefficients; the
               coefficients are printed as eft_scan.py input). Closure: every interior template point is left out and
               morphed from the others; the chi2 with the template errors gives a p-value per point (Bonferroni
               adjusted), and the nearest template without morphing is compared beside it.

Input JSON (--input):
  fit, positivity, smooth, symmetrize, prune: a shape-limit input. Every shape nuisance and every hi/lo normalization
    names its "interpolation" (code0, code4p for shapes; code0, code1, code4 for hi/lo) (rejected otherwise). smooth
    needs per-bin "up_err" and "down_err" on the smoothed nuisances (the MC statistical error of up - nominal and
    down - nominal) and a positive nominal in every bin of the smoothed sample.
  decorrelate: {"eras": {"<era>": {"bins": [...]}, ...}, "nuisances": [normalizations applied to every bin],
    "systematics": [{"name", "kind": "background_shape" | "signal_shape", "interpolation", "era_correlation"
    (optional with --measurement-spec), "rho" (partial), "up": {"<era>": [...]}, "down": {"<era>": [...]}}]} (an era
    a systematic does not list is unaffected by it).
  morph: {"parameter": "<name>", "edges": [n + 1], "templates": [{"value": m or [c1, c2], "counts": [n],
    "errors": [n] (MC statistical errors; or "unweighted": true for Poisson errors sqrt(counts))}]}.
Declared bound: --nuisance-bound A restricts every nuisance to |theta| <= A (a parameter-space restriction); it needs a
declaration nuisance-bound in --applicability (with its justification), and the ledger records it.

Output JSON: status, label, operation, the results of the operation, "shape_input" (operations that change the
template set), comparisons {"without", "with", "delta_mu_over_sigma", "delta_sigma_over_sigma"}, guard {evaluated,
non_positive, first}, assumption_ledger, warnings. Applicability conditions are declared in the tool contract
(core/stats/applicability_table.json); --applicability FILE gives overrides and declarations
(skills/hep-statistics/references/applicability.md).
Usage (from the skill directory):
  python3 scripts/syst_templates.py positivity --input shapes.json
  python3 scripts/syst_templates.py smooth --input shapes.json --nuisance jes --method poly --degree 2
  python3 scripts/syst_templates.py prune --input shapes.json --impact-threshold 0.05
  python3 scripts/syst_templates.py morph --input masses.json --target 125 --method moment
Exit codes: 0 ok; 1 failed (a fit did not converge, an expected yield <= 0 at an evaluated point, a mirrored or
smoothed template <= 0, a morphing closure failure) or refused (average of a one-sided or same-direction variation);
2 rejected input; 3 incomplete (no closure point for a morphing, or the applicability declaration missing).
Standard library only. Importable: load_set, fit_set, positivity, smooth, symmetrize, prune, decorrelate, morph.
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
import itertools
import json
import math
import sys
from pathlib import Path

try:  # importing this module changes sys.path only when the plugin root is not importable yet
    import core.stats  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core.stats import _caps, applicability  # noqa: E402
from core.stats import eft_quadratic  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats._linalg import LinAlgError, cholesky, solve  # noqa: E402
from core.stats.statistical_toys import chi2_sf  # noqa: E402

ENTRY = "skills/hep-statistics/scripts/syst_templates.py"
LABEL = "[General method]"
OPERATIONS = ("fit", "positivity", "smooth", "symmetrize", "prune", "decorrelate", "morph")
SHAPE_CODES = ("code0", "code4p")
NORM_CODES = ("code0", "code1", "code4")
SCAN_RANGE = 5.0           # positivity: default half-width of the theta box scanned without a declared bound ([Proposal])
SCAN_POINTS = 2001         # positivity: grid points per nuisance on [-range, range] (plus the exact code4p minima)
MAX_DEGREE = 5             # smooth poly degree
MAX_MORPH_POINTS = 50      # morph template points (o)
MAX_MORPH_BINS = 1000      # morph bins (o)
MAX_ERAS = 8               # decorrelate eras (o)
DEFAULT_RHO_SCAN = (0.0, 0.25, 0.5, 0.75, 1.0)
SYMMETRIZE_METHODS = ("average", "mirror-up", "mirror-down", "larger-side", "one-sided")
MORPH_METHODS = ("vertical", "horizontal", "moment", "quadratic")
CORRELATIONS = ("correlated", "uncorrelated", "partial")   # systematics[].era_correlation of ext_measurement_spec


class TemplateError(ValueError):
    """A rejected input (exit 2)."""


# --------------------------------------------------------------------------------------------- input
def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise TemplateError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise TemplateError(f"cannot read {path}: {exc}") from None
    except ValueError as exc:
        raise TemplateError(f"cannot parse {path}: {exc}") from None
    if not isinstance(doc, dict):
        raise TemplateError("the input is a JSON object")
    return doc


def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _vector(v, n: int, what: str, low: float | None = None) -> list:
    if not (isinstance(v, list) and len(v) == n and all(_finite(t) for t in v)):
        raise TemplateError(f"{what} is a list of {n} finite numbers")
    if low is not None and any(t < low for t in v):
        raise TemplateError(f"{what} entries are >= {low:g}")
    return [float(t) for t in v]


def _undeclared_codes(doc: dict) -> list:
    """Names of shape and hi/lo normalization nuisances that do not name their interpolation code."""
    out = []
    for k, d in enumerate(doc.get("nuisances") or []):
        if not isinstance(d, dict):
            continue
        shape = str(d.get("kind", "")).endswith("_shape")
        if (shape or "hi" in d or "lo" in d) and "interpolation" not in d:
            out.append(str(d.get("name", f"nuisance{k}")))
    return out


def _clean(doc: dict) -> dict:
    """The shape-limit input without this tool's own keys (up_err, down_err, two_point)."""
    out = {k: copy.deepcopy(v) for k, v in doc.items() if k in ("bins", "nuisances", "correlation", "cl")}
    for d in out.get("nuisances") or []:
        if isinstance(d, dict):
            for key in ("up_err", "down_err", "two_point"):
                d.pop(key, None)
    return out


class TemplateSet:
    """A parsed shape-limit input: the model, the nuisance names and the raw document."""

    def __init__(self, doc: dict) -> None:
        if not isinstance(doc, dict):
            raise TemplateError("the template set is a JSON object (a shape-limit input)")
        self.doc = doc
        try:
            bins, nuis, chol = ll._load_shape(_clean(doc), asymptotic=True)
        except ll.LikelihoodError as exc:
            raise TemplateError(str(exc)) from None
        self.bins, self.nuis, self.chol = bins, nuis, chol
        self.model = ll._ShapeModel(bins, nuis, chol)
        self.names = [d["name"] for d in nuis]
        if len(set(self.names)) != len(self.names):
            raise TemplateError("nuisance names must be unique")
        self.nb, self.k = len(bins), len(nuis)

    def nuisance(self, name: str) -> tuple[int, dict]:
        if name not in self.names:
            raise TemplateError(f"no nuisance named {name!r} (names: {self.names})")
        i = self.names.index(name)
        return i, self.doc["nuisances"][i]


def load_set(doc: dict, ctx=None) -> TemplateSet:
    """Parse a template set; with ctx, the interpolation-declared condition is checked (reject)."""
    if ctx is not None:
        missing = _undeclared_codes(doc) if isinstance(doc, dict) else []
        ctx.check("interpolation-declared", not missing, evidence={"undeclared": missing} if missing else None,
                  message=f"nuisances without an interpolation code: {missing}; declare code0 or code4p (shapes), "
                          "code0, code1 or code4 (hi/lo factors) per nuisance")
    return TemplateSet(doc)


# --------------------------------------------------------------------------------------------- guard and fits
class Guard:
    """The expected-yield positivity guard (spec 3.7). At every parameter point (mu, theta) evaluated inside the
    declared bounds it flags, per bin: a total expected yield mu s + b <= 0 (< 0 in a bin whose nominal background is 0,
    where mu = 0 gives an empty bin that the likelihood allows without events); every normalization factor <= 0 (the
    domain of the likelihood); and, deliberately stricter than spec 3.7, each sample (signal, background) with a content
    <= 0 where its nominal is > 0 (< 0 where it is 0), so that a template never turns negative even where mu s + b
    stays positive. Points outside the declared bounds are excluded by the declaration and not counted."""

    def __init__(self, ts: TemplateSet, bound: float | None) -> None:
        self.ts, self.bound = ts, bound
        self.evaluated = 0
        self.non_positive = 0
        self.first: dict | None = None

    def bad_bins(self, th, mu: float | None = None) -> list:
        model = self.ts.model
        bad = []
        for d, t in zip(self.ts.nuis, th):
            if d["kind"].endswith("_norm"):
                f = model._factor(d, t)
                if not (math.isfinite(f) and f > 0.0):
                    bad.append({"bin": "all", "factor": d["name"], "value": f})
        ss, bs = model._parts(th)
        for i, (sv, bv, x) in enumerate(zip(ss, bs, self.ts.bins)):
            for name, val, nom in (("background", bv, x["b"]), ("signal", sv, x["s"])):
                if (nom > 0 and not val > 0.0) or (nom == 0 and val < 0.0) or not math.isfinite(val):
                    bad.append({"bin": i, "sample": name, "value": val})
            if mu is not None:
                total = mu * sv + bv
                if not math.isfinite(total) or total < 0.0 or (total == 0.0 and x["b"] > 0):
                    bad.append({"bin": i, "sample": "total", "mu": mu, "value": total})
        return bad

    def __call__(self, th, mu: float | None = None) -> None:
        if self.bound is not None and any(abs(t) > self.bound * (1 + 1e-9) for t in th):
            return
        self.evaluated += 1
        bad = self.bad_bins(th, mu)
        if bad:
            self.non_positive += 1
            if self.first is None:
                self.first = {"theta": dict(zip(self.ts.names, th)), "bins": bad[:5]}

    def report(self) -> dict:
        return {"evaluated": self.evaluated, "non_positive": self.non_positive, "first": self.first,
                "declared_bound": self.bound}


def asimov(ts: TemplateSet, mu: float) -> tuple[list, list]:
    """Expected counts at (mu, theta = 0) and the nominal auxiliary observables."""
    return ts.model.expected(mu, [0.0] * ts.k), ts.model.aux_obs()


SIDE_TOL = 0.02     # an error of mu may lie this far outside the errors of the sides of a kink
KINK_NOTE = ("no-error: the best fit lies at 0 of {}, where its piecewise interpolation (code0 or code1) changes its slope. mu_hat is certified, "
             "but -ln L has no second derivative there and so no Hessian error; use code4p or code4, or a profile interval (mu_errors of the operation fit)")
SIDES_DIFFER = 1.1  # [Proposal] ratio of the errors of the two sides of a kink above which one error of mu does not describe the fit
SIDES_NOTE = ("two-errors: the best fit lies at 0 of {}, where its piecewise interpolation (code0 or code1) changes its slope: the error of mu is {:.4g} "
              "or {:.4g}, depending on the side, and sigma_mu = {:.4g} lies between them. Quote the lower and the upper error (mu_errors of the "
              "operation fit); a change given in units of sigma_mu depends on this choice")
NO_END_NOTE = ("error-side-missing: no value for {} of mu_errors: a fit at a fixed mu could not be certified there, or an expected yield is not positive. "
               "Do not take the other side for it")
PROFILE_LEVEL = 0.5  # rise of the profile -ln L at the ends of the errors of mu
PROFILE_TOL = 1e-4   # deviation of the rise there at which the search for an end stops, relative to the level (half of it in the error)


def _piecewise(d: dict) -> bool:
    return d.get("interpolation", "code0" if d["kind"].endswith("_shape") else "") in ("code0", "code1")


def _one_side(d: dict, sign: int, bins: list) -> dict:
    """The nuisance d with the variation of one side of theta = 0 continued to the other: smooth, and equal to d on that side."""
    given, other = (("up", "down") if sign > 0 else ("down", "up")) if d["kind"].endswith("_shape") else (("hi", "lo") if sign > 0 else ("lo", "hi"))
    if d["kind"].endswith("_shape"):
        nominal = [x["b" if d["kind"] == "background_shape" else "s"] for x in bins]
        return {**d, other: [2.0 * v - u for u, v in zip(d[given], nominal)]}
    return {**d, other: 1.0 / d[given] if d["interpolation"] == "code1" else 2.0 - d[given]}


def _errors_of_the_sides(ts: TemplateSet, counts: list, aux: list, x: list, idx: list, sides: dict) -> list | None:
    """sigma_mu at x on each combination of the sides (sides: position in x -> signs) of the kinked nuisances, each from the Hessian of the
    smooth -ln L of that combination; None when one of them has none, or falls from x, so that the kink itself holds the fit."""
    out = []
    for signs in itertools.product(*sides.values()):
        nuis = list(ts.nuis)
        for i, sign in zip(sides, signs):
            nuis[i - 1] = _one_side(nuis[i - 1], sign, ts.bins)
        model = ll._ShapeModel(ts.bins, nuis, ts.chol)

        def smooth(v, model=model):
            return model.nll(v[0], list(v[1:]), counts, aux)
        hess, _ = iv.checked_hessian(smooth, x, idx, [0])
        if hess is None:
            return None
        try:
            size = [math.sqrt(1.0 / hess[a][a]) for a in range(len(idx))]
            slope = [(smooth([v + 1e-2 * s * (j == i) for j, v in enumerate(x)]) - smooth([v - 1e-2 * s * (j == i) for j, v in enumerate(x)]))
                     / (2e-2 * s) for i, s in zip(idx, size)]
            step = solve(hess, [[g, 1.0 if a == 0 else 0.0] for a, g in enumerate(slope)], error=TemplateError, what="Hessian")
        except (TemplateError, LinAlgError, ValueError, ZeroDivisionError):
            return None
        if not (step[0][1] > 0 and 0.5 * sum(g * v[0] for g, v in zip(slope, step)) < iv.DNLL_TOL):
            return None
        out.append(math.sqrt(step[0][1]))
    return out


def fit_set(ts: TemplateSet, counts: list, aux: list, guard: Guard, poi_lower: float = 0.0,
            fixed: dict | None = None, start: list | None = None) -> dict:
    """Bounded fit of (mu, theta) with the indices of fixed (into theta) held; mu_hat, its Hessian sigma (None when
    the Hessian is not positive definite or sigma depends on the finite-difference step) and the fit verdict.
    Templates give -ln L several minima easily: the search of intervals.py looks for them (intervals.other_minima), the lowest one
    found is used, and several_minima lists the converged ones."""
    model = ts.model
    fixed = fixed or {}

    def f(x):
        th = list(x[1:])
        if x[0] >= poi_lower - 1e-12:
            guard(th, x[0])
        return model.nll(x[0], th, counts, aux)
    k = ts.k
    bound = guard.bound
    lower = [poi_lower] + [(-bound if bound is not None else None)] * k
    upper = [None] + [(bound if bound is not None else None)] * k
    several: list = []
    x0 = list(start) if start else [max(1.0, poi_lower), *([0.0] * k)]
    for j, v in fixed.items():
        x0[1 + j] = float(v)
    free = [0] + [1 + j for j in range(k) if j not in fixed]
    kinks = [1 + j for j, d in enumerate(ts.nuis) if _piecewise(d)]
    found = iv._Lowest(f, free, lower, upper, kinks)
    found.plain = lambda x: model.nll(x[0], list(x[1:]), counts, aux)
    found.attempt(x0)
    if found.ok:                             # the search itself is not a point of the fit: the guard does not judge it
        found.f = found.plain
        first = found.best
        ends = iv.other_minima(found, {1 + j: (0.0, 1.0) for j in range(k) if j not in fixed})
        if found.best is not first:
            f(found.best.x)
        several = iv.minima.distinct([e for e in ends if e[0] <= found.best.nll + iv.FAR_END], free)
    r = found.result()
    out = {"ok": bool(r.ok), "mu_hat": r.x[0], "theta": dict(zip(ts.names, r.x[1:])), "nll": r.nll,
           "sigma_mu": None, "reasons": list(r.reasons)}
    if r.at_bound:
        out["at_bound"] = {("mu" if i == 0 else ts.names[i - 1]): s for i, s in r.at_bound.items()}
    if found.unsearched:
        out["other_minima_not_searched"] = True
    if len(several) > 1:
        out["several_minima"] = [{"mu": e[1][0], "delta_nll": e[0] - several[0][0]} for e in several]
    kinked = [ts.names[i - 1] for i in kinks if i in free and r.ok and (r.at_bound.get(i) == "kink" or abs(r.x[i]) < iv.KINK_NEAR)]
    if any(r.at_bound.get(i) == "kink" for i in kinks):
        out["no_sigma"] = KINK_NOTE.format(", ".join(kinked))
    elif r.ok:
        idx = [i for i in free if i not in r.at_bound]
        if 0 in idx:
            hess, _ = iv.checked_hessian(f, r.x, idx, [0])
            try:
                if hess is None:
                    raise TemplateError(iv.STEP_REFUSAL)
                cholesky(hess, "Hessian", error=TemplateError)
                col = solve(hess, [[1.0 if a == 0 else 0.0] for a in range(len(idx))], error=TemplateError,
                            what="Hessian")
                out["sigma_mu"] = math.sqrt(col[0][0]) if col[0][0] > 0 else None
            except (TemplateError, LinAlgError):
                out["sigma_mu"] = None
            on = iv.at_kinks(found.plain, r.x, kinks, free, lower, upper) if kinked and hess is not None else None
            if out["sigma_mu"] is not None and any(i in idx for i in kinks):
                held = [i for i in kinks if on is not None and on.at_bound.get(i) == "kink"]
                errors = _errors_of_the_sides(ts, counts, aux, on.x if held else r.x, idx,
                                              {i: (1, -1) if i in held else (1,) if r.x[i] > 0 else (-1,) for i in kinks if i in idx})
                if errors is None and held:
                    out["sigma_mu"] = None
                elif errors and not (1 - SIDE_TOL) * min(errors) <= out["sigma_mu"] <= (1 + SIDE_TOL) * max(errors):
                    out["sigma_mu"] = None if held else errors[0]      # differences taken across a kink mix the two sides
                if out["sigma_mu"] is not None:
                    on = None
                    if held and errors and max(errors) > SIDES_DIFFER * min(errors):
                        out["sigma_mu_sides"] = [min(errors), max(errors)]
                        out["two_errors"] = SIDES_NOTE.format(", ".join(ts.names[i - 1] for i in held), min(errors), max(errors), out["sigma_mu"])
            if on is not None and on.nll <= r.nll + iv.DNLL_TOL:       # the minimum is on the kink itself: the Hessian beside it has no meaning
                r, hess, out["mu_hat"], out["theta"], out["nll"] = on, None, on.x[0], dict(zip(ts.names, on.x[1:])), on.nll
                out["at_bound"] = {("mu" if i == 0 else ts.names[i - 1]): s for i, s in on.at_bound.items()}
            if out["sigma_mu"] is None and kinked and hess is None:
                out["no_sigma"] = KINK_NOTE.format(", ".join(kinked))
            elif out["sigma_mu"] is None:
                out["ok"] = False
                out["reasons"].append("sigma_step_error" if hess is None else "hessian_not_positive_definite")
    out["x"] = list(r.x)
    return out


def profile_errors(ts: TemplateSet, counts: list, aux: list, guard: Guard, poi_lower: float, fit: dict) -> dict:
    """The lower and upper error of mu: the distances at which -ln L, minimized over the nuisances, lies 1/2 above the best fit. A side is
    None where mu reaches its bound first (minus_at_bound), where no end is found, or where an expected yield is not positive at the end.
    Raises intervals.LowerMinimum when a point lies below the best fit."""
    k, bound = ts.k, guard.bound
    lower, upper = [poi_lower] + [None if bound is None else -bound] * k, [None] + [bound] * k
    nuisances = list(range(1, 1 + k))
    kinks = [i for i in nuisances if _piecewise(ts.nuis[i - 1])]

    def f(x):
        return ts.model.nll(x[0], list(x[1:]), counts, aux)

    def lowest(mu, starts, search):
        found = iv._Lowest(f, nuisances, lower, upper, kinks)
        for s in starts:
            found.attempt([mu, *s[1:]])
        if found.ok and search:
            iv.other_minima(found, {i: (0.0, 1.0) for i in nuisances})
        r = found.result()
        if r.ok and r.nll < fit["nll"] - iv.DNLL_TOL:
            raise iv.LowerMinimum(r.x)
        return r if r.ok else None

    def end(direction, search):
        """(mu, at the bound) of one end, None without one."""
        near = [(fit["mu_hat"], fit["x"])]

        def rise(mu):
            r = lowest(mu, [min(near, key=lambda q: abs(q[0] - mu))[1], *([fit["x"]] if search else [])], search)
            if r is None:
                return None
            height = r.nll - fit["nll"]
            if height < PROFILE_LEVEL:
                near.append((mu, r.x))
            return PROFILE_LEVEL if abs(height - PROFILE_LEVEL) < PROFILE_TOL * PROFILE_LEVEL else max(0.0, height)
        scale = fit["sigma_mu"] or max(0.1 * abs(fit["mu_hat"]), 0.1)
        v, at_bound, ok = iv._crossing(rise, fit["mu_hat"], scale, poi_lower if direction < 0 else None, direction, PROFILE_LEVEL)
        if not ok:                                                       # the scan met another minimum or a failed fit
            return None if search else end(direction, True)
        if at_bound:
            return v, True
        r = lowest(v, [min(near, key=lambda q: abs(q[0] - v))[1], fit["x"]], True)
        if r is None or guard.bad_bins(r.x[1:], v):
            return None
        if r.nll - fit["nll"] < (1.0 - iv.END_TOL) * PROFILE_LEVEL:      # another minimum lies lower there: every fit looks for it
            return None if search else end(direction, True)
        return v, False
    out: dict = {"level_delta_nll": PROFILE_LEVEL}
    for key, direction in (("minus", -1), ("plus", 1)):
        at = end(direction, False)
        out[key] = abs(at[0] - fit["mu_hat"]) if at and not at[1] else None
        if at and at[1]:
            out[f"{key}_at_bound"] = True
    return out


def _public(fit: dict) -> dict:
    return {k: v for k, v in fit.items() if k not in ("x", "two_errors")}


def compare(without: dict, with_: dict) -> dict:
    """POI result with the treatment against without it, in units of the sigma without it."""
    out = {"without": {"mu_hat": without["mu_hat"], "sigma_mu": without["sigma_mu"]},
           "with": {"mu_hat": with_["mu_hat"], "sigma_mu": with_["sigma_mu"]}}
    s = without["sigma_mu"]
    if s and with_["sigma_mu"] is not None:
        out["delta_mu_over_sigma"] = (with_["mu_hat"] - without["mu_hat"]) / s
        out["delta_sigma_over_sigma"] = (with_["sigma_mu"] - s) / s
        out["change"] = max(abs(out["delta_mu_over_sigma"]), abs(out["delta_sigma_over_sigma"]))
    else:
        out["delta_mu_over_sigma"] = out["delta_sigma_over_sigma"] = out["change"] = None
    return out


class Run:
    """The options shared by the operations, the applicability context and the guard of every fit."""

    def __init__(self, op: str, options: dict | None = None, *, compare_on: str = "asimov", asimov_mu: float = 1.0,
                 nuisance_bound: float | None = None, poi_lower: float = 0.0) -> None:
        self.op = op
        self.ctx = applicability.Context(applicability.load(ENTRY, op), options, error=TemplateError)
        self.compare_on, self.asimov_mu = compare_on, asimov_mu
        self.bound, self.poi_lower = nuisance_bound, poi_lower
        self.guards: list[Guard] = []
        self.fits: list[dict] = []
        self.several = self.unsearched = False
        self.one_sided: dict = {}            # the fitted nuisances whose up and down variations lie on one side somewhere
        if nuisance_bound is not None:
            self.ctx.check("nuisance-bound-declared", None, evidence={"bound": nuisance_bound})

    def dataset_for(self, ts: TemplateSet, on: str | None = None) -> tuple[list, list]:
        on = on or self.compare_on
        if on == "observed":
            return [float(v) for v in ts.model.n], ts.model.aux_obs()
        return asimov(ts, self.asimov_mu)

    def fit(self, ts: TemplateSet, on: str | None = None, fixed: dict | None = None, start=None,
            dataset: tuple | None = None) -> dict:
        g = Guard(ts, self.bound)
        self.guards.append(g)
        n, aux = dataset if dataset is not None else self.dataset_for(ts, on)
        r = fit_set(ts, n, aux, g, self.poi_lower, fixed, start)
        self.fits.append(r)
        self.one_sided.update(dict.fromkeys(n for j, n in enumerate(ts.names) if n in ts.model.same_side and j not in (fixed or {})))
        return r

    def guard_summary(self) -> dict:
        return {"evaluated": sum(g.evaluated for g in self.guards),
                "non_positive": sum(g.non_positive for g in self.guards),
                "first": next((g.first for g in self.guards if g.first), None), "declared_bound": self.bound}

    def close(self, out: dict) -> dict:
        """The fit-level conditions over every fit of the run, then the ledger and the status."""
        if self.guards:
            gs = self.guard_summary()
            out["guard"] = gs
            self.ctx.check("expected-yield-positive", gs["non_positive"] == 0,
                           evidence={"evaluated": gs["evaluated"], "non_positive": gs["non_positive"],
                                     "first": gs["first"]},
                           message="an expected yield <= 0 at an evaluated parameter point (interpolation "
                                   "extrapolation, the additive sum of shape shifts, or code4p undershoot); never "
                                   "clipped: run positivity and declare a bound (--nuisance-bound) that excludes "
                                   "the region, or change the interpolation code or the templates")
        if any("several_minima" in f for f in self.fits):
            self.several = True
        self.unsearched = any("other_minima_not_searched" in f for f in self.fits)
        out.setdefault("warnings", []).extend(iv.minima_messages(self.several, list(self.one_sided), rate=iv.TEMPLATE_RATE.format(0.3), unsearched=self.unsearched))
        out["warnings"] += list(dict.fromkeys(f[key] for key in ("no_sigma", "two_errors") for f in self.fits if key in f))
        if not out["warnings"]:
            del out["warnings"]
        if self.fits:
            # an operation that compares fits needs their errors; the operation fit prints the value and says why it has none
            bad = [i for i, f in enumerate(self.fits) if not f["ok"] or "no_sigma" in f and self.op != "fit"]
            self.ctx.check("fit-converged", not bad, evidence={"fits": len(self.fits), "failed": len(bad),
                                                               "reasons": sorted({r for i in bad for r in
                                                                                  [*self.fits[i]["reasons"], *(["no_sigma"] if "no_sigma" in self.fits[i] else [])]})})
        return self.ctx.finish(out)


def _settings(run: Run) -> dict:
    return {"compare_on": run.compare_on, "asimov_mu": run.asimov_mu if run.compare_on == "asimov" else None,
            "poi_lower": run.poi_lower, "nuisance_bound": run.bound}


# --------------------------------------------------------------------------------------------- fit
def op_fit(run: Run, doc: dict) -> dict:
    ts = load_set(doc, run.ctx)
    r = run.fit(ts)
    errors = None
    if any(_piecewise(d) for d in ts.nuis):
        counts, aux = run.dataset_for(ts)
        for _ in range(iv.MAX_RESTARTS):
            if not r["ok"] or "mu" in r.get("at_bound", {}):
                break
            try:
                errors = profile_errors(ts, counts, aux, run.guards[-1], run.poi_lower, r)
                break
            except iv.LowerMinimum as exc:                  # the best fit was not the lowest minimum: again from there
                again = run.fit(ts, start=exc.x)
                if again["ok"] and again["nll"] < r["nll"]:
                    run.fits.remove(r)
                    r = again
                else:
                    r["ok"] = False
                    r["reasons"].append("global_above_conditional")
    out = {"operation": "fit", "settings": _settings(run), "result": {**_public(r), **({"mu_errors": errors} if errors else {})}}
    missing = [key for key in ("minus", "plus") if errors and errors[key] is None and f"{key}_at_bound" not in errors]
    if missing:
        out["warnings"] = [NO_END_NOTE.format(" and ".join(missing))]
    return out


# --------------------------------------------------------------------------------------------- positivity
def _shift_minima(d: dict, i: int, nom: float, a: float) -> tuple[float, float]:
    """(min over theta in [-a, a] of the additive shift of bin i, argmin) for a shape nuisance."""
    up, dn, code = d["up"][i], d["down"][i], d["interpolation"]
    cands = [-a, a, 0.0]
    if code == "code4p":
        cands += [-1.0 + 2.0 * i / (SCAN_POINTS - 1) for i in range(SCAN_POINTS)]
    cands = [t for t in cands if -a <= t <= a]
    best = min(cands, key=lambda t: ll._interp_shape(t, nom, up, dn, code))
    if code == "code4p" and abs(best) < 1.0:   # refine the polynomial minimum by golden section
        lo, hi = max(-a, best - 2.0 / (SCAN_POINTS - 1)), min(a, best + 2.0 / (SCAN_POINTS - 1))
        g = (math.sqrt(5.0) - 1.0) / 2.0
        for _ in range(80):
            m1, m2 = hi - g * (hi - lo), lo + g * (hi - lo)
            if ll._interp_shape(m1, nom, up, dn, code) < ll._interp_shape(m2, nom, up, dn, code):
                hi = m2
            else:
                lo = m1
        t = 0.5 * (lo + hi)
        if ll._interp_shape(t, nom, up, dn, code) < ll._interp_shape(best, nom, up, dn, code):
            best = t
    return ll._interp_shape(best, nom, up, dn, code), best


def _norm_min(d: dict, a: float) -> tuple[float, float]:
    grid = [-a + 2.0 * a * i / (SCAN_POINTS - 1) for i in range(SCAN_POINTS)]
    vals = [(ll._ShapeModel._factor(None, d, t), t) for t in grid]  # _factor reads only d
    return min(vals)


def positivity(ts: TemplateSet, a: float) -> dict:
    """Minimum expected content of each sample and bin over the box |theta_k| <= a (exact: the shape shifts are
    additive and separable, the normalization factors multiply), per nuisance alone and jointly."""
    per = []
    joint_min = {"background": [x["b"] for x in ts.bins], "signal": [x["s"] for x in ts.bins]}
    for d in ts.nuis:
        entry = {"name": d["name"], "kind": d["kind"], "interpolation": d.get("interpolation"), "bins": []}
        if d["kind"].endswith("_shape"):
            sample = "background" if d["kind"] == "background_shape" else "signal"
            for i, x in enumerate(ts.bins):
                nom = x["b"] if sample == "background" else x["s"]
                m, t = _shift_minima(d, i, nom, a)
                joint_min[sample][i] += m
                if nom + m <= 0.0 and nom > 0 or nom + m < 0.0:
                    entry["bins"].append({"bin": i, "min_content": nom + m, "at_theta": t})
        else:
            f, t = _norm_min(d, a)
            entry["min_factor"] = {"value": f, "at_theta": t}
            if not f > 0.0:
                entry["bins"].append({"bin": "all", "min_factor": f, "at_theta": t})
        per.append(entry)
    joint = []
    for sample, nominal in (("background", [x["b"] for x in ts.bins]), ("signal", [x["s"] for x in ts.bins])):
        for i, (v, nom) in enumerate(zip(joint_min[sample], nominal)):
            if (nom > 0 and not v > 0.0) or v < 0.0:
                joint.append({"bin": i, "sample": sample, "min_content": v})
    norm_bad = any("min_factor" in e and not e["min_factor"]["value"] > 0.0 for e in per)
    return {"range": a, "per_nuisance": per, "joint_non_positive": joint, "ok": not joint and not norm_bad}


def safe_box(ts: TemplateSet, a_max: float) -> float | None:
    """The largest a <= a_max with every expected content positive on |theta| <= a (bisection); None if even a tiny
    box fails (a nominal content is already <= 0)."""
    if positivity(ts, a_max)["ok"]:
        return a_max
    lo, hi = 0.0, a_max
    if not positivity(ts, 1e-6)["ok"]:
        return None
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if positivity(ts, mid)["ok"]:
            lo = mid
        else:
            hi = mid
    return lo


def op_positivity(run: Run, doc: dict, scan_range: float) -> dict:
    ts = load_set(doc, run.ctx)
    a = run.bound if run.bound is not None else scan_range
    res = positivity(ts, a)
    out = {"operation": "positivity", "scan": res, "safe_symmetric_bound": safe_box(ts, max(a, SCAN_RANGE)),
           "box": {"half_width": a, "source": "declared bound" if run.bound is not None else "scan range"}}
    run.ctx.check("expected-yield-positive", res["ok"],
                  evidence={"half_width": a, "joint_non_positive": res["joint_non_positive"][:10]},
                  message=f"an expected yield reaches <= 0 inside |theta| <= {a:g}; never clipped: declare a bound "
                          "inside safe_symmetric_bound (--nuisance-bound), or change the interpolation or templates")
    return out


# --------------------------------------------------------------------------------------------- smooth
def _poly_smoother(n: int, degree: int, w: list) -> list:
    """Smoother matrix S (n x n) of a weighted least-squares polynomial in the scaled bin index."""
    x = [(-1.0 + 2.0 * i / (n - 1)) if n > 1 else 0.0 for i in range(n)]
    p = degree + 1
    a = [[sum(w[i] * x[i] ** (r + c) for i in range(n)) for c in range(p)] for r in range(p)]
    inv = solve(a, [[1.0 if r == c else 0.0 for c in range(p)] for r in range(p)], error=TemplateError,
                what="smoothing normal equations")
    return [[sum(x[i] ** r * inv[r][c] * x[j] ** c for r in range(p) for c in range(p)) * w[j] for j in range(n)]
            for i in range(n)]


def _kernel_smoother(n: int, h: float, w: list) -> list:
    rows = []
    for i in range(n):
        k = [w[j] * math.exp(-0.5 * ((i - j) / h) ** 2) for j in range(n)]
        tot = sum(k)
        rows.append([v / tot for v in k])
    return rows


def smooth_variation(raw: list, err: list, method: str, degree: int, bandwidth: float) -> dict:
    """Smoothed relative variation, chi2 of the raw against the smoothed one with err, effective parameters
    (trace of the smoother) and the p-value with n - trace degrees of freedom (at least 1)."""
    n = len(raw)
    w = [1.0 / (e * e) for e in err]
    s = _poly_smoother(n, degree, w) if method == "poly" else _kernel_smoother(n, bandwidth, w)
    sm = [sum(s[i][j] * raw[j] for j in range(n)) for i in range(n)]
    chi2 = sum(((r - v) / e) ** 2 for r, v, e in zip(raw, sm, err))
    trace = sum(s[i][i] for i in range(n))
    ndf = max(1, int(round(n - trace)))
    return {"smoothed": sm, "chi2": chi2, "effective_parameters": trace, "ndf": ndf, "p_value": chi2_sf(chi2, ndf)}


def smooth(run: Run, doc: dict, names: list, method: str, degree: int, bandwidth: float) -> dict:
    ts = load_set(doc, run.ctx)
    changed = copy.deepcopy(doc)
    alpha = run.ctx.threshold("smoothing-keeps-shape")
    report = []
    for name in names:
        j, d = ts.nuisance(name)
        if not d.get("kind", "").endswith("_shape"):
            raise TemplateError(f"{name}: smoothing applies to shape nuisances")
        nominal = [x["b"] if d["kind"] == "background_shape" else x["s"] for x in ts.bins]
        if any(v <= 0 for v in nominal):
            raise TemplateError(f"{name}: smoothing works on the relative variation and needs a nominal > 0 in every "
                                "bin of the sample")
        entry = {"name": name, "method": method, "parameters": {"degree": degree} if method == "poly" else
                 {"bandwidth_bins": bandwidth}, "sides": {}}
        smoothed_sides = {}
        for side in ("up", "down"):
            err = _vector(d.get(f"{side}_err"), ts.nb, f"{name} {side}_err")
            if any(e <= 0 for e in err):
                raise TemplateError(f"{name} {side}_err entries are > 0 (the MC statistical error of {side} - nominal)")
            raw = [(v - nm) / nm for v, nm in zip(d[side], nominal)]
            rel_err = [e / nm for e, nm in zip(err, nominal)]
            res = smooth_variation(raw, rel_err, method, degree, bandwidth)
            entry["sides"][side] = {"chi2": res["chi2"], "ndf": res["ndf"], "p_value": res["p_value"],
                                    "effective_parameters": res["effective_parameters"]}
            smoothed_sides[side] = [nm * (1.0 + v) for nm, v in zip(nominal, res["smoothed"])]
        entry["min_p"] = min(entry["sides"][s]["p_value"] for s in ("up", "down"))
        entry["_j"], entry["_smoothed"], entry["_nominal"] = j, smoothed_sides, nominal
        report.append(entry)
    # one ledger item for the run (the ledger keeps one item per condition): the smallest p over the nuisances, with
    # every nuisance's p and the nuisances that keep their raw templates in the evidence
    p_all = min(e["min_p"] for e in report)
    below = [e["name"] for e in report if e["min_p"] < alpha]
    item = run.ctx.check("smoothing-keeps-shape", p_all,
                         evidence={"min_p": {e["name"]: e["min_p"] for e in report}, "kept_raw": below},
                         message=f"{', '.join(below)}: the smoothed variation departs from the raw one beyond the MC "
                                 "errors: the smoothing removed a real shape effect; the raw templates are kept for "
                                 "these nuisances")
    routed = set(below) if item.get("action") == "method-switched" else set()
    negative = []
    for e in report:
        j, sm, nominal = e.pop("_j"), e.pop("_smoothed"), e.pop("_nominal")
        if e["name"] in routed:
            e["adopted"] = "raw"
            continue
        e["adopted"] = "smoothed"
        e["smoothed"] = sm
        for side in ("up", "down"):
            changed["nuisances"][j][side] = sm[side]
            negative += [{"nuisance": e["name"], "side": side, "bin": i, "value": v}
                         for i, (v, nm) in enumerate(zip(sm[side], nominal)) if not v > 0.0]
    run.ctx.check("template-nonnegative", not negative, evidence={"bins": negative[:20]} if negative else None,
                  message="a smoothed template has a content <= 0 where its nominal is > 0; never clipped: keep the raw "
                          "templates or choose another smoothing")
    for side_key in ("up_err", "down_err"):   # the smoothed templates no longer carry the raw MC errors
        for d in changed.get("nuisances") or []:
            if any(e["name"] == d.get("name") and e["adopted"] == "smoothed" for e in report):
                d.pop(side_key, None)
    if negative:
        return {"operation": "smooth", "settings": _settings(run), "nuisances": report, "shape_input": changed}
    raw_fit = run.fit(ts)
    changed_ts = TemplateSet(changed)
    changed_fit = run.fit(changed_ts)
    cmp = compare(raw_fit, changed_fit)
    _poi_shift(run, cmp, "smoothing")
    return {"operation": "smooth", "settings": _settings(run), "nuisances": report, "comparison": cmp,
            "shape_input": changed}


def _poi_shift(run: Run, cmp: dict, what: str) -> None:
    run.ctx.check("poi-shift-small", cmp["change"], evidence={"delta_mu_over_sigma": cmp["delta_mu_over_sigma"],
                                                            "delta_sigma_over_sigma": cmp["delta_sigma_over_sigma"]},
                  message=f"the {what} moves the POI result (mu_hat or sigma_mu) by more than the threshold in units "
                          "of sigma_mu: report it as a modeling choice with both results")


# --------------------------------------------------------------------------------------------- symmetrize
def same_direction_fraction(nominal: list, up: list, down: list) -> float:
    """Share of the total |shift| in bins where up and down move the same way (both above or both below nominal)."""
    tot = same = 0.0
    for nm, u, d in zip(nominal, up, down):
        a, b = u - nm, d - nm
        mag = abs(a) + abs(b)
        tot += mag
        if a * b > 0:
            same += mag
    return same / tot if tot > 0 else 0.0


def smaller_side_share(nominal: list, up: list, down: list) -> float:
    """Total |shift| of the smaller side over the total |shift| of both sides (0 for a one-sided variation, 0.5 for a
    symmetric one; 0.5 when nothing moves)."""
    su = sum(abs(u - nm) for nm, u in zip(nominal, up))
    sd = sum(abs(d - nm) for nm, d in zip(nominal, down))
    return min(su, sd) / (su + sd) if su + sd > 0 else 0.5


def symmetrize(run: Run, doc: dict, name: str, method: str) -> dict:
    ts = load_set(doc, run.ctx)
    j, d = ts.nuisance(name)
    if not d.get("kind", "").endswith("_shape"):
        raise TemplateError(f"{name}: symmetrization applies to shape nuisances (hi/lo factors are symmetrized by the "
                            "choice of hi and lo)")
    nominal = [x["b"] if d["kind"] == "background_shape" else x["s"] for x in ts.bins]
    up, down = list(ts.nuis[j]["up"]), list(ts.nuis[j]["down"])
    two_point = bool(d.get("two_point"))
    if two_point and method not in ("mirror-up", "one-sided"):
        raise TemplateError(f"{name}: a two-point variation (one alternative, no down) takes mirror-up or one-sided, "
                            f"not {method}")
    frac = same_direction_fraction(nominal, up, down)
    small = smaller_side_share(nominal, up, down)
    info = {"name": name, "method": method, "two_point": two_point, "same_direction_fraction": frac,
            "smaller_side_share": small}
    if method == "average":
        run.ctx.check("variation-not-one-sided", small, evidence={"nuisance": name, "smaller_side_share": small},
                      message=f"{name}: one side carries {small:.1%} of the total shift: a one-sided variation; "
                              "averaging would halve its effect; use one-sided or mirror-up / mirror-down (with the "
                              "declaration symmetric-effect)")
        if "variation-not-one-sided" in run.ctx.fired:
            return {"operation": "symmetrize", "settings": _settings(run), "nuisance": info}
        run.ctx.check("variation-two-sided", frac, evidence={"nuisance": name, "same_direction_fraction": frac},
                      message=f"{name}: up and down move the same way in {frac:.0%} of the total shift: averaging "
                              "would cancel the effect and this is not a +-1 sigma pair; get a source-level "
                              "explanation (hep-measurement), or use larger-side or one-sided with the declaration "
                              "symmetric-effect")
        if "variation-two-sided" in run.ctx.fired:
            return {"operation": "symmetrize", "settings": _settings(run), "nuisance": info}
        half = [(u - dn) / 2.0 for u, dn in zip(up, down)]
        new_up = [nm + h for nm, h in zip(nominal, half)]
        new_dn = [nm - h for nm, h in zip(nominal, half)]
    else:
        if method in ("mirror-up", "mirror-down", "larger-side"):
            run.ctx.check("symmetric-effect", None)
        if method == "one-sided":
            new_up, new_dn = up, list(nominal)
        else:
            if method == "larger-side":
                su = sum(abs(u - nm) for u, nm in zip(up, nominal))
                sd = sum(abs(dn - nm) for dn, nm in zip(down, nominal))
                side = "up" if su >= sd else "down"
                info["larger_side"] = side
            else:
                side = "up" if method == "mirror-up" else "down"
            src = up if side == "up" else down
            mirrored = [2.0 * nm - v for nm, v in zip(nominal, src)]
            new_up, new_dn = (src, mirrored) if side == "up" else (mirrored, src)
    negative = [i for i, (a, b, nm) in enumerate(zip(new_up, new_dn, nominal))
                if (nm > 0 and not (a > 0 and b > 0)) or a < 0 or b < 0]
    run.ctx.check("template-nonnegative", not negative, evidence={"bins": negative[:20]} if negative else None,
                  message=f"{name}: the symmetrized template is <= 0 (where the nominal is > 0) or < 0 in bins "
                          f"{negative[:20]}; never clipped: the "
                          "variation is too large to mirror; keep the raw templates or model it otherwise")
    changed = copy.deepcopy(doc)
    changed["nuisances"][j]["up"], changed["nuisances"][j]["down"] = new_up, new_dn
    changed["nuisances"][j].pop("two_point", None)
    out = {"operation": "symmetrize", "settings": _settings(run), "nuisance": info, "shape_input": changed}
    if negative:
        return out
    if two_point:   # without the treatment there is no down template: the raw set is not a model
        out["comparison"] = None
        out["comparison_note"] = "a two-point variation has no raw down template: no fit without the treatment"
        run.fit(TemplateSet(changed))
        return out
    raw_fit = run.fit(ts)
    changed_fit = run.fit(TemplateSet(changed))
    out["comparison"] = compare(raw_fit, changed_fit)
    _poi_shift(run, out["comparison"], "symmetrization")
    return out


# --------------------------------------------------------------------------------------------- prune
def without(doc: dict, drop: list) -> dict:
    """The template set without the nuisances named in drop (their correlation rows and columns removed)."""
    changed = copy.deepcopy(doc)
    names = [str(d.get("name", f"nuisance{k}")) for k, d in enumerate(doc.get("nuisances") or [])]
    keep = [k for k, nm in enumerate(names) if nm not in drop]
    changed["nuisances"] = [changed["nuisances"][k] for k in keep]
    if "correlation" in changed:
        if len(keep) > 1:
            changed["correlation"] = [[doc["correlation"][a][b] for b in keep] for a in keep]
        else:
            changed.pop("correlation")
    return changed


def prune(run: Run, doc: dict, impact_threshold: float, decision_data: str) -> dict:
    ts = load_set(doc, run.ctx)
    if decision_data == "observed":
        run.ctx.check("pruning-frozen-before-unblinding", None)
    dec = run.dataset_for(ts, decision_data)
    full = run.fit(ts, dataset=dec)
    impacts = []
    candidates = []
    if full["ok"] and full["sigma_mu"]:
        for j, name in enumerate(ts.names):
            shifts = {}
            for side, v in (("up", 1.0), ("down", -1.0)):
                if run.bound is not None and abs(v) > run.bound:
                    v = math.copysign(run.bound, v)
                r = run.fit(ts, fixed={j: v}, start=full["x"], dataset=dec)
                shifts[side] = (r["mu_hat"] - full["mu_hat"]) if r["ok"] else None
            known = [abs(s) for s in shifts.values() if s is not None]
            rel = max(known) / full["sigma_mu"] if len(known) == 2 else None
            impacts.append({"name": name, "shift_up": shifts["up"], "shift_down": shifts["down"],
                            "impact_over_sigma": rel})
            if rel is not None and rel < impact_threshold:
                candidates.append(name)
    out = {"operation": "prune", "settings": {**_settings(run), "decision_data": decision_data,
                                              "decision_asimov_mu": run.asimov_mu if decision_data == "asimov" else None,
                                              "impact_threshold": impact_threshold},
           "decision_fit": _public(full), "impacts": impacts, "candidates": candidates}
    if not candidates:
        out.update(adopted="full", pruned=[], shape_input=copy.deepcopy(doc), comparison=None)
        return out
    pruned_doc = without(doc, candidates)
    full_a = run.fit(ts)
    pruned_a = run.fit(TemplateSet(pruned_doc))
    cmp = compare(full_a, pruned_a)
    out["comparison"] = cmp
    item = run.ctx.check("pruning-poi-change", cmp["change"],
                         evidence={"pruned": candidates, "delta_mu_over_sigma": cmp["delta_mu_over_sigma"],
                                   "delta_sigma_over_sigma": cmp["delta_sigma_over_sigma"]},
                         message="removing the candidates together moves the POI result by more than the declared "
                                 "threshold (in units of sigma_mu of the full set): the pruning is not adopted and the "
                                 "full nuisance set is the result")
    if item.get("action") == "method-switched" or cmp["change"] is None:
        out.update(adopted="full", pruned=[], shape_input=copy.deepcopy(doc), result=_public(full_a))
    else:
        out.update(adopted="pruned", pruned=candidates, shape_input=pruned_doc, result=_public(pruned_a))
    return out


# --------------------------------------------------------------------------------------------- decorrelate
def _spec_correlations(spec: dict | None) -> dict:
    """{systematic name: era_correlation} from a measurement spec (the systematics list at the top or in extension)."""
    if spec is None:
        return {}
    found = {}
    for holder in (spec, spec.get("extension") if isinstance(spec.get("extension"), dict) else None):
        if isinstance(holder, dict) and isinstance(holder.get("systematics"), list):
            for s in holder["systematics"]:
                if isinstance(s, dict) and isinstance(s.get("name"), str) and s.get("era_correlation") is not None:
                    found[s["name"]] = s["era_correlation"]
    return found


def build_eras(doc: dict, schemes: dict, rho_override: dict | None = None) -> dict:
    """One template set from the eras: bins concatenated in the order given, systematics per their scheme
    (schemes: {name: correlated | uncorrelated | partial}); rho_override {name: rho} for partial."""
    eras = doc["eras"]
    order = list(eras)
    offsets, bins = {}, []
    for e in order:
        offsets[e] = len(bins)
        bins += copy.deepcopy(eras[e]["bins"])
    nb = len(bins)
    nuis = copy.deepcopy(doc.get("nuisances") or [])
    groups = []
    for s in doc["systematics"]:
        sample = "b" if s["kind"] == "background_shape" else "s"

        def arrays(only=None, s=s, sample=sample):
            up = [x[sample] for x in bins]
            dn = [x[sample] for x in bins]
            for e in order:
                if (only is None or e == only) and e in s["up"]:
                    o = offsets[e]
                    up[o:o + len(eras[e]["bins"])] = s["up"][e]
                    dn[o:o + len(eras[e]["bins"])] = s["down"][e]
            return up, dn
        scheme = schemes[s["name"]]
        if scheme == "correlated":
            up, dn = arrays()
            nuis.append({"name": s["name"], "kind": s["kind"], "interpolation": s["interpolation"], "up": up,
                         "down": dn})
        else:
            first = len(nuis)
            for e in order:
                if e in s["up"]:
                    up, dn = arrays(e)
                    nuis.append({"name": f"{s['name']}[{e}]", "kind": s["kind"], "interpolation": s["interpolation"],
                                 "up": up, "down": dn})
            if scheme == "partial":
                rho = (rho_override or {}).get(s["name"], s.get("rho"))
                groups.append((list(range(first, len(nuis))), rho))
    out = {"bins": bins, "nuisances": nuis}
    if groups:
        k = len(nuis)
        c = [[1.0 if a == b else 0.0 for b in range(k)] for a in range(k)]
        for idx, rho in groups:
            for a in idx:
                for b in idx:
                    if a != b:
                        c[a][b] = rho
        out["correlation"] = c
    assert nb == len(out["bins"])
    return out


def _check_eras(doc: dict, spec_corr: dict) -> dict:
    eras = doc.get("eras")
    if not isinstance(eras, dict) or not eras:
        raise TemplateError("eras is an object {era: {bins: [...]}} with at least one era")
    if len(eras) > MAX_ERAS:
        _caps.exceed("decorrelate eras", len(eras), MAX_ERAS, TemplateError, f"at most {MAX_ERAS} eras")
    for e, v in eras.items():
        if not isinstance(v, dict) or not isinstance(v.get("bins"), list) or not v["bins"]:
            raise TemplateError(f"era {e}: bins is a non-empty list")
        if set(v) - {"bins"}:
            raise TemplateError(f"era {e}: only bins is read (normalizations go in the top-level nuisances)")
    for key in ("correlation", "channel_correlation", "experiment_correlation"):
        if key in doc:
            raise TemplateError(f"{key} is not read: correlations across eras come from systematics[].era_correlation; "
                                "channels and experiments need a contract change of the measurement spec")
    syst = doc.get("systematics")
    if not isinstance(syst, list) or not syst:
        raise TemplateError("systematics is a non-empty list")
    schemes = {}
    for s in syst:
        if not isinstance(s, dict) or not isinstance(s.get("name"), str):
            raise TemplateError("every systematic is an object with a name")
        if s.get("kind") not in ("background_shape", "signal_shape"):
            raise TemplateError(f"{s['name']}: kind is background_shape or signal_shape (a normalization effect per era "
                                "is a uniform shape)")
        if s.get("interpolation") not in SHAPE_CODES:
            raise TemplateError(f"{s['name']}: interpolation is code0 or code4p (declared per systematic)")
        corr = s.get("era_correlation", spec_corr.get(s["name"]))
        if corr not in CORRELATIONS:
            raise TemplateError(f"{s['name']}: era_correlation (correlated, uncorrelated or partial) is missing or "
                                "invalid, in the input and in --measurement-spec")
        if corr == "partial":
            rho = s.get("rho")
            if not (_finite(rho) and 0.0 < rho < 1.0):
                raise TemplateError(f"{s['name']}: partial needs rho in (0, 1) (the scheme the measurement spec keeps in "
                                    "correlation_evidence or notes)")
        for side in ("up", "down"):
            m = s.get(side)
            if not isinstance(m, dict) or not m or set(m) - set(eras):
                raise TemplateError(f"{s['name']}: {side} is an object {{era: [per-bin values]}} over known eras")
            for e, arr in m.items():
                _vector(arr, len(eras[e]["bins"]), f"{s['name']} {side}[{e}]", 0.0)
        if set(s["up"]) != set(s["down"]):
            raise TemplateError(f"{s['name']}: up and down list the same eras")
        schemes[s["name"]] = corr
    if len(set(schemes)) != len(syst):
        raise TemplateError("systematic names must be unique")
    return schemes


def decorrelate(run: Run, doc: dict, spec: dict | None, rho_scan: list) -> dict:
    spec_corr = _spec_correlations(spec)
    try:
        schemes = _check_eras(doc, spec_corr)
    except TemplateError as exc:
        missing = "era_correlation" in str(exc)
        if missing:
            run.ctx.check("era-correlation-declared", False, message=str(exc))
        raise
    run.ctx.check("era-correlation-declared", True,
                  evidence={n: {"scheme": c, "source": "input" if "era_correlation" in s else "measurement spec"}
                            for s in doc["systematics"] for n, c in [(s["name"], schemes[s["name"]])]})
    declared = build_eras(doc, schemes)
    ts = load_set(declared, run.ctx)
    base = run.fit(ts)
    variants = {}
    for label, sch in (("all-correlated", {n: "correlated" for n in schemes}),
                       ("all-uncorrelated", {n: "uncorrelated" for n in schemes})):
        if sch != schemes:
            variants[label] = compare(base, run.fit(TemplateSet(build_eras(doc, sch))))
    scans = {}
    for name, sch in schemes.items():
        if sch != "partial":
            continue
        rows = []
        for rho in rho_scan:
            if rho >= 1.0:
                alt = dict(schemes, **{name: "correlated"})
                d2 = build_eras(doc, alt)
            elif rho <= 0.0:
                d2 = build_eras(doc, dict(schemes, **{name: "uncorrelated"}))
            else:
                d2 = build_eras(doc, schemes, {name: rho})
            r = run.fit(TemplateSet(d2))
            rows.append({"rho": rho, **compare(base, r)})
        scans[name] = rows
    changes = [v["change"] for v in variants.values()] + [r["change"] for rows in scans.values() for r in rows]
    known = [c for c in changes if c is not None]
    spread = max(known) if known else 0.0
    run.ctx.check("scheme-sensitivity", spread, evidence={"max_change_over_sigma": spread},
                  message="the POI result depends on the correlation scheme by more than the threshold in units of "
                          "sigma_mu: report the alternatives (and the rho scan) beside the result")
    return {"operation": "decorrelate", "settings": _settings(run), "schemes": schemes,
            "eras": list(doc["eras"]), "result": _public(base), "alternatives": variants, "rho_scans": scans,
            "shape_input": declared}


# --------------------------------------------------------------------------------------------- morph
def _cdf(edges: list, counts: list):
    """Piecewise-linear CDF of a histogram (uniform within bins); 0 below, 1 above."""
    tot = sum(counts)
    cum = [0.0]
    for c in counts:
        cum.append(cum[-1] + c / tot)
    cum[-1] = 1.0

    def f(x):
        if x <= edges[0]:
            return 0.0
        if x >= edges[-1]:
            return 1.0
        lo, hi = 0, len(edges) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if edges[mid] <= x:
                lo = mid
            else:
                hi = mid
        return cum[lo] + (cum[lo + 1] - cum[lo]) * (x - edges[lo]) / (edges[lo + 1] - edges[lo])
    return f, cum


def _quantile(edges: list, cum: list):
    """Inverse of the piecewise-linear CDF (the leftmost x for flat parts)."""
    def q(p):
        if p <= 0.0:
            return next(edges[i] for i in range(len(cum) - 1) if cum[i + 1] > 0.0)
        if p >= 1.0:
            return next(edges[i + 1] for i in range(len(cum) - 2, -1, -1) if cum[i] < 1.0)
        lo, hi = 0, len(cum) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if cum[mid] < p:
                lo = mid
            else:
                hi = mid
        width = cum[lo + 1] - cum[lo]
        return edges[lo] + (edges[lo + 1] - edges[lo]) * ((p - cum[lo]) / width if width > 0 else 0.0)
    return q


def _moments(edges: list, counts: list) -> tuple[float, float]:
    tot = sum(counts)
    mean = sum(c * 0.5 * (a + b) for c, a, b in zip(counts, edges, edges[1:])) / tot
    second = sum(c * (((a + b) / 2) ** 2 + (b - a) ** 2 / 12.0) for c, a, b in zip(counts, edges, edges[1:])) / tot
    return mean, math.sqrt(max(second - mean * mean, 0.0))


def morph_pair(edges: list, h1: list, h2: list, w: float, method: str) -> list:
    """Morphed histogram at fraction w in [0, 1] between h1 (w = 0) and h2 (w = 1)."""
    n1, n2 = sum(h1), sum(h2)
    norm = (1.0 - w) * n1 + w * n2
    if method == "vertical" or norm <= 0 or n1 <= 0 or n2 <= 0:
        return [(1.0 - w) * a + w * b for a, b in zip(h1, h2)]
    f1, c1 = _cdf(edges, h1)
    f2, c2 = _cdf(edges, h2)
    if method == "horizontal":
        q1, q2 = _quantile(edges, c1), _quantile(edges, c2)

        def qm(p):
            return (1.0 - w) * q1(p) + w * q2(p)

        def fm(x):
            if x <= qm(0.0):
                return 0.0
            if x >= qm(1.0):
                return 1.0
            lo, hi = 0.0, 1.0
            for _ in range(60):
                mid = 0.5 * (lo + hi)
                if qm(mid) < x:
                    lo = mid
                else:
                    hi = mid
            return 0.5 * (lo + hi)
        cdf = [fm(x) for x in edges]
        return [norm * (b - a) for a, b in zip(cdf, cdf[1:])]
    # moment morphing: each neighbour shifted and scaled to the interpolated mean and width, then mixed
    m1, s1 = _moments(edges, h1)
    m2, s2 = _moments(edges, h2)
    mm, sm = (1.0 - w) * m1 + w * m2, (1.0 - w) * s1 + w * s2
    out = [0.0] * len(h1)
    for f, mk, sk, wt in ((f1, m1, s1, 1.0 - w), (f2, m2, s2, w)):
        if wt == 0.0:
            continue
        ratio = sk / sm if sm > 0 else 1.0
        cdf = [f(mk + (x - mm) * ratio) for x in edges]
        for j in range(len(out)):
            out[j] += wt * (cdf[j + 1] - cdf[j])
    return [norm * v for v in out]


def _interp_1d(points: list, target: float, method: str, edges: list) -> tuple[list, list, float]:
    """(morphed counts, morphed errors (linear propagation), w) from the two neighbours of target."""
    pts = sorted(points, key=lambda p: p["value"])
    for a, b in zip(pts, pts[1:]):
        if a["value"] <= target <= b["value"]:
            w = (target - a["value"]) / (b["value"] - a["value"])
            mo = morph_pair(edges, a["counts"], b["counts"], w, method)
            err = [math.hypot((1.0 - w) * ea, w * eb) for ea, eb in zip(a["errors"], b["errors"])]
            return mo, err, w
    raise TemplateError(f"target {target:g} is outside the template points")


def in_convex_hull(points: list, target: list, tol: float = 1e-12) -> bool:
    """Whether target lies in the convex hull of 2D points (boundary included; monotone-chain hull)."""
    pts = sorted({(float(p[0]), float(p[1])) for p in points})

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    if len(pts) < 3:
        return False
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]
    if len(hull) < 3:
        return False
    t = (float(target[0]), float(target[1]))
    return all(cross(hull[i], hull[(i + 1) % len(hull)], t) >= -tol for i in range(len(hull)))


def _monomials(c) -> list:
    c = [float(c)] if not isinstance(c, list) else c
    if len(c) == 1:
        return [1.0, c[0], c[0] * c[0]]
    return [1.0, c[0], c[1], c[0] * c[0], c[0] * c[1], c[1] * c[1]]


def quadratic_basis(points: list) -> list:
    """Per-bin coefficients of the monomials (least squares over the points; exact when as many points as terms)."""
    rows = [_monomials(p["value"]) for p in points]
    m = len(rows[0])
    ata = [[sum(r[a] * r[b] for r in rows) for b in range(m)] for a in range(m)]
    nb = len(points[0]["counts"])
    rhs = [[sum(r[a] * p["counts"][j] for r, p in zip(rows, points)) for j in range(nb)] for a in range(m)]
    try:
        return solve(ata, rhs, error=TemplateError, what="morphing basis (template points in degenerate positions)")
    except LinAlgError as exc:
        raise TemplateError(str(exc)) from None


def _quadratic_eval(coef: list, c: list) -> list:
    mono = _monomials(c)
    return [sum(mono[a] * coef[a][j] for a in range(len(mono))) for j in range(len(coef[0]))]


def _eft_input(coef: list, dim: int) -> dict:
    """The b, I, Q of eft_scan.py (nu = b + sum c_k I_k + sum_kl c_k c_l Q_kl): the shared quadratic form of
    core/stats/eft_quadratic.py (hep-statistics DOM-11), which also binds it as the model-spec adapter eft-quadratic."""
    return eft_quadratic.from_morphing_basis(coef, dim)


def _closure_chi2(pred: list, perr: list, held: list, herr: list) -> tuple[float, int]:
    chi2, ndf = 0.0, 0
    for a, ea, b, eb in zip(pred, perr, held, herr):
        var = ea * ea + eb * eb
        if var <= 0:
            if a != b:
                return math.inf, max(ndf, 1)
            continue
        chi2 += (a - b) ** 2 / var
        ndf += 1
    return chi2, max(ndf, 1)


def _read_morph(doc: dict) -> tuple[list, list, int]:
    edges = doc.get("edges")
    if not (isinstance(edges, list) and len(edges) >= 2 and all(_finite(e) for e in edges)
            and all(b > a for a, b in zip(edges, edges[1:]))):
        raise TemplateError("edges is a list of at least two increasing finite numbers")
    nb = len(edges) - 1
    if nb > MAX_MORPH_BINS:
        _caps.exceed("morph bins", nb, MAX_MORPH_BINS, TemplateError, f"at most {MAX_MORPH_BINS} bins")
    raw = doc.get("templates")
    if not isinstance(raw, list) or len(raw) < 2:
        raise TemplateError("templates is a list of at least two template points")
    if len(raw) > MAX_MORPH_POINTS:
        _caps.exceed("morph template points", len(raw), MAX_MORPH_POINTS, TemplateError,
                     f"at most {MAX_MORPH_POINTS} template points")
    pts, dim = [], None
    for k, t in enumerate(raw):
        if not isinstance(t, dict):
            raise TemplateError(f"template {k} is an object")
        v = t.get("value")
        val = [float(v)] if _finite(v) else (v if isinstance(v, list) and v and all(_finite(x) for x in v) else None)
        if val is None or len(val) > 2:
            raise TemplateError(f"template {k}: value is a number or a list of one or two numbers")
        dim = dim or len(val)
        if len(val) != dim:
            raise TemplateError("every template value has the same dimension")
        counts = _vector(t.get("counts"), nb, f"template {k} counts", 0.0)
        if "errors" in t:
            errors = _vector(t.get("errors"), nb, f"template {k} errors", 0.0)
        elif t.get("unweighted") is True:
            errors = [math.sqrt(c) for c in counts]
        else:
            raise TemplateError(f"template {k}: give errors (MC statistical errors) or unweighted: true; closure is "
                                "judged with them")
        pts.append({"value": val[0] if dim == 1 else [float(x) for x in val], "counts": counts, "errors": errors})
    if dim == 1 and len({p["value"] for p in pts}) != len(pts):
        raise TemplateError("template values are distinct")
    return edges, pts, dim


def morph(run: Run, doc: dict, target, method: str, alpha_note: bool = True) -> dict:
    edges, pts, dim = _read_morph(doc)
    if method != "quadratic" and dim != 1:
        raise TemplateError(f"{method} morphing takes one parameter; two coefficients need quadratic")
    out = {"operation": "morph", "parameter": doc.get("parameter"), "method": method, "target": target}
    if method == "quadratic":
        tgt = [float(t) for t in (target if isinstance(target, list) else [target])]
        if len(tgt) != dim:
            raise TemplateError(f"--target needs {dim} value(s)")
        n_terms = len(_monomials(tgt))
        if len(pts) < n_terms:
            raise TemplateError(f"quadratic morphing in {dim} coefficient(s) needs at least {n_terms} template points")
        if dim == 1:
            vals = [p["value"] for p in pts]
            inside = min(vals) <= tgt[0] <= max(vals)
        else:
            inside = in_convex_hull([p["value"] for p in pts], tgt)
        run.ctx.check("target-inside-range", inside, evidence={"target": tgt},
                      message=f"target {tgt} is outside the template points (their range, or for two coefficients "
                              "their convex hull): no extrapolation")
        coef = quadratic_basis(pts)
        morphed = _quadratic_eval(coef, tgt)
        out["morphed"] = morphed
        out["eft_scan_input"] = _eft_input(coef, dim)
        closures = []
        if len(pts) > n_terms:
            for k in range(len(pts)):
                rest = pts[:k] + pts[k + 1:]
                try:
                    pred = _quadratic_eval(quadratic_basis(rest), pts[k]["value"])
                except TemplateError:
                    continue
                chi2, ndf = _closure_chi2(pred, [0.0] * len(pred), pts[k]["counts"], pts[k]["errors"])
                closures.append({"value": pts[k]["value"], "chi2": chi2, "ndf": ndf, "p_value": chi2_sf(chi2, ndf)})
        values = morphed
    else:
        t = float(target if not isinstance(target, list) else target[0])
        vals = [p["value"] for p in pts]
        run.ctx.check("target-inside-range", min(vals) <= t <= max(vals),
                      evidence={"target": t, "range": [min(vals), max(vals)]},
                      message=f"target {t:g} is outside [{min(vals):g}, {max(vals):g}]: no extrapolation")
        morphed, err, w = _interp_1d(pts, t, method, edges)
        out.update(morphed=morphed, errors=err, fraction=w)
        srt = sorted(pts, key=lambda p: p["value"])
        closures = []
        for k in range(1, len(srt) - 1):
            rest = srt[:k] + srt[k + 1:]
            pred, perr, _ = _interp_1d(rest, srt[k]["value"], method, edges)
            chi2, ndf = _closure_chi2(pred, perr, srt[k]["counts"], srt[k]["errors"])
            near = min((srt[k - 1], srt[k + 1]), key=lambda p: abs(p["value"] - srt[k]["value"]))
            c0, n0 = _closure_chi2(near["counts"], near["errors"], srt[k]["counts"], srt[k]["errors"])
            closures.append({"value": srt[k]["value"], "chi2": chi2, "ndf": ndf, "p_value": chi2_sf(chi2, ndf),
                             "without_morphing": {"nearest": near["value"], "chi2": c0, "ndf": n0,
                                                  "p_value": chi2_sf(c0, n0)}})
        values = morphed
    out["closure"] = closures
    if not closures:
        run.ctx.check("closure-point-available", False, evidence={"template_points": len(pts)},
                      message="no template point is left over for a closure test (vertical, horizontal, moment: at "
                              "least three points; quadratic: more points than terms); add a template point")
    else:
        run.ctx.check("closure-point-available", True, evidence={"closure_points": len(closures)})
        p_adj = min(1.0, min(c["p_value"] for c in closures) * len(closures))
        out["closure_min_p_bonferroni"] = p_adj
        run.ctx.check("morphing-closure", p_adj, evidence={"min_p_bonferroni": p_adj, "points": len(closures)},
                      message="a template point left out is not reproduced by morphing from the others within the "
                              "template errors: the morphing does not close; add template points or change the method")
    negative = [j for j, v in enumerate(values) if v < 0.0 or not math.isfinite(v)]
    run.ctx.check("expected-yield-positive", not negative, evidence={"bins": negative[:20]} if negative else None,
                  message=f"the morphed template is below 0 in bins {negative[:20]} (a quadratic basis can undershoot); "
                          "never clipped: restrict the coefficients (a declared bound) or add template points")
    return out


# --------------------------------------------------------------------------------------------- CLI
def _float_list(text: str) -> list:
    try:
        vals = [float(t) for t in text.split(",") if t.strip()]
    except ValueError:
        raise TemplateError(f"not a comma-separated list of numbers: {text!r}") from None
    if not vals or not all(math.isfinite(v) for v in vals):
        raise TemplateError(f"not a list of finite numbers: {text!r}")
    return vals


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    helps = {"fit": "mu_hat and sigma_mu of a template set, with the positivity guard",
             "positivity": "where expected yields reach <= 0 as the nuisances move; the largest safe symmetric box",
             "smooth": "smooth shape variations (poly or kernel); raw kept when the smoothing removes a real shape",
             "symmetrize": "average, mirror, larger-side or one-sided treatment of a shape variation",
             "prune": "prune nuisances by Asimov impact, refit with the full set, keep the full set if the POI moves",
             "decorrelate": "build a multi-era template set from era_correlation; alternatives and rho scans",
             "morph": "vertical, horizontal, moment or quadratic (EFT) morphing with leave-one-out closure"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], allow_abbrev=False)
        g.add_argument("--input", required=True, help="JSON input (module --help)")
        if name not in ("morph", "positivity"):
            g.add_argument("--compare-on", choices=("asimov", "observed"), default="asimov",
                           help="data of the fits: the Asimov data set at --asimov-mu (default) or the observed counts")
            g.add_argument("--asimov-mu", type=float, default=1.0, help="signal strength of the Asimov data (default 1)")
            g.add_argument("--poi-lower", type=float, default=0.0, help="lower bound of mu (default 0)")
        if name != "morph":
            g.add_argument("--nuisance-bound", type=float, default=None,
                           help="declared bound |theta| <= A on every nuisance (needs the declaration nuisance-bound)")
        if name == "positivity":
            g.add_argument("--range", type=float, default=SCAN_RANGE, dest="scan_range",
                           help=f"half-width of the theta box scanned without a declared bound (default {SCAN_RANGE:g}, [Proposal])")
        if name == "smooth":
            g.add_argument("--nuisance", required=True, help="comma-separated shape nuisances to smooth")
            g.add_argument("--method", choices=("poly", "kernel"), required=True, help="smoothing method")
            g.add_argument("--degree", type=int, default=1, help=f"poly degree, 0 to {MAX_DEGREE} (default 1)")
            g.add_argument("--bandwidth", type=float, default=1.0, help="kernel bandwidth in bins (default 1)")
        if name == "symmetrize":
            g.add_argument("--nuisance", required=True, help="the shape nuisance to symmetrize")
            g.add_argument("--method", choices=SYMMETRIZE_METHODS, required=True, help="symmetrization method")
        if name == "prune":
            g.add_argument("--impact-threshold", type=float, default=0.05,
                           help="prune a nuisance whose Asimov impact is below this fraction of sigma_mu (default 0.05, [Proposal])")
            g.add_argument("--decision-data", choices=("asimov", "observed"), default="asimov",
                           help="data of the pruning decision (observed needs pruning-frozen-before-unblinding)")
        if name == "decorrelate":
            g.add_argument("--measurement-spec", default=None,
                           help="measurement spec whose systematics[].era_correlation is used by name")
            g.add_argument("--rho-scan", default=",".join(f"{v:g}" for v in DEFAULT_RHO_SCAN),
                           help="rho values scanned for partial systematics (default 0,0.25,0.5,0.75,1)")
        if name == "morph":
            g.add_argument("--target", required=True, help="parameter value (or c1,c2 for two EFT coefficients)")
            g.add_argument("--method", choices=MORPH_METHODS, required=True, help="morphing method")
        _caps.add_argument(g)
        applicability.add_argument(g)
    return p


def execute(args, doc: dict, options: dict) -> dict:
    kw = {}
    if hasattr(args, "compare_on"):
        kw = {"compare_on": args.compare_on, "asimov_mu": args.asimov_mu, "poi_lower": args.poi_lower}
    run = Run(args.command, options, nuisance_bound=getattr(args, "nuisance_bound", None), **kw)
    c = args.command
    if c == "fit":
        out = op_fit(run, doc)
    elif c == "positivity":
        out = op_positivity(run, doc, args.scan_range)
    elif c == "smooth":
        names = [t.strip() for t in args.nuisance.split(",") if t.strip()]
        if not names:
            raise TemplateError("--nuisance names at least one shape nuisance")
        out = smooth(run, doc, names, args.method, args.degree, args.bandwidth)
    elif c == "symmetrize":
        out = symmetrize(run, doc, args.nuisance, args.method)
    elif c == "prune":
        out = prune(run, doc, args.impact_threshold, args.decision_data)
    elif c == "decorrelate":
        spec = read_json(args.measurement_spec) if args.measurement_spec else None
        out = decorrelate(run, doc, spec, _float_list(args.rho_scan))
    else:
        tgt = _float_list(args.target)
        out = morph(run, doc, tgt if len(tgt) > 1 else tgt[0], args.method)
    out = run.close(out)
    out.update(_caps.report())
    return out


def _check_args(args) -> None:
    if getattr(args, "nuisance_bound", None) is not None and not (math.isfinite(args.nuisance_bound)
                                                                    and args.nuisance_bound > 0):
        raise TemplateError("--nuisance-bound is > 0")
    if hasattr(args, "asimov_mu") and not math.isfinite(args.asimov_mu):
        raise TemplateError("--asimov-mu is finite")
    if hasattr(args, "poi_lower") and not math.isfinite(args.poi_lower):
        raise TemplateError("--poi-lower is finite")
    if hasattr(args, "scan_range") and not (math.isfinite(args.scan_range) and args.scan_range > 0):
        raise TemplateError("--range is > 0")
    if hasattr(args, "degree") and not 0 <= args.degree <= MAX_DEGREE:
        raise TemplateError(f"--degree is 0 to {MAX_DEGREE}")
    if hasattr(args, "bandwidth") and not (math.isfinite(args.bandwidth) and args.bandwidth > 0):
        raise TemplateError("--bandwidth is > 0")
    if hasattr(args, "impact_threshold") and not (math.isfinite(args.impact_threshold) and
                                                  0 < args.impact_threshold < 1):
        raise TemplateError("--impact-threshold is in (0, 1)")
    if hasattr(args, "rho_scan"):
        if any(not 0.0 <= v <= 1.0 for v in _float_list(args.rho_scan)):
            raise TemplateError("--rho-scan values are in [0, 1]")


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    _caps.allow_outside(args.allow_outside_validated_range)
    try:
        _check_args(args)
        options = applicability.read_options(args.applicability, TemplateError)
        out = execute(args, read_json(args.input), options)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}))
        return 3
    except TemplateError as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(_finite_json({"label": LABEL, **out}), indent=1, default=_jsonable))
    from core.status import exit_code
    return exit_code(out["status"])


def _finite_json(x):
    """Non-finite floats as null (strict JSON)."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _finite_json(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finite_json(v) for v in x]
    return x


def _jsonable(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return str(x)


if __name__ == "__main__":
    sys.exit(main())
