"""Uncertainty breakdown and reporting on any model-spec/1 model: impacts, ranking and pull-plot data, and grouped
breakdowns of the uncertainty of one parameter of interest (hep-statistics UNC-3). The general, pyhf-free version of
adapters/pyhf-combine/assets/pyhf_nuisance_diagnostics.py: the same conventions, on any model the shared model
specification binds (core/stats/model_spec.py; the adapters of core/stats/model_adapters.py are registered).

Subcommands:
  impacts    --model FILE [--dataset FILE] [--poi NAME] [--prefit FILE]
             Global fit, then for every free nuisance the POI shift when that nuisance is fixed at theta_hat +- sigma
             and every other free parameter (the POI included) is refitted: post-fit impacts (sigma_postfit, from the
             inverse finite-difference Hessian at the best fit) and pre-fit impacts (sigma_prefit, where a pre-fit
             width is known). Up and down shifts are kept separate, with their signs. Beside each refit impact the
             linear Hessian approximation +-sigma C_mu,k / C_k,k is given, labeled hessian-approximation; the
             ranking uses the refit impacts only. Pull-plot data: pull (theta_hat - centre) / sigma_prefit and
             constraint sigma_postfit / sigma_prefit.
  breakdown  --model FILE --groups FILE [--dataset FILE] [--poi NAME] [--prefit FILE] [--sigma-method M]
             [--stat-definition D] [--stat-free NAME ...]
             The POI uncertainty split by groups of nuisances, in both conventions: freeze-one (each group frozen at its
             post-fit values theta_hat, component sqrt(sigma_total^2 - sigma_frozen^2)) and sequential (groups frozen
             cumulatively, in the given and in the reversed order); the statistical component and the total
             systematic sqrt(sigma_total^2 - sigma_stat^2). --sigma-method hessian (default; symmetric) or profile
             (the profile-likelihood interval at Delta(-ln L) = 1/2, up and down kept separate).

Conventions (each echoed in the output under "conventions"):
  frozen values  a frozen group is fixed at its post-fit values theta_hat (never at nominal values).
  statistical    --stat-definition frozen-at-postfit (default): every nuisance except those of --stat-free frozen at
                 theta_hat; stat-only-fit: those nuisances fixed at their nominal centres (from the card or --prefit)
                 and the POI refitted. --stat-free lists parameters that stay free in the statistical component (for
                 example data-driven normalizations); default none.
  non-additivity correlated nuisances share variance, so the squares of the freeze-one components and the statistical
                 component need not add up to sigma_total^2. The difference is reported ("closure"), never adjusted:
                 no rescaling, no clipping. A negative squared difference (sigma_frozen > sigma_total) gives a null
                 component with the raw squared difference and a warning. The sequential components add up to
                 sigma_total^2 together with the width left when every group is frozen, by construction, but depend
                 on the order (both orders are reported).
  impacts        impacts are POI shifts, not uncertainty components: correlated impacts are never added in
                 quadrature into a total.
Pre-fit widths and centres: a builtin binned-poisson card gives them (Gaussian and log-normal constraints: centre the
auxiliary datum, width 1 in the standardized parameter; Poisson constraints Poisson(tau a | tau f): centre the
auxiliary datum a, width sqrt(a / tau) = w sqrt(a), the Gaussian approximation at f = a, flagged as such; no width when
a <= 0); free normalizations are unconstrained. --prefit FILE, a JSON
object {name: {"centre": c, "sigma": s}} (sigma null: unconstrained), gives or overrides them for any model.
--groups FILE: {"group name": ["parameter", ...]}; groups are disjoint sets of free nuisances.

Applicability (hep-statistics R6b pattern): the conditions of contracts/tool_contracts/uncertainty_breakdown.json
(through core/stats/applicability_table.json) are printed as "assumption_ledger"; --applicability FILE takes
overrides and declarations (references/applicability.md). Output is labeled [General method]; no random numbers are
used. "artifact_uncertainty_breakdown" of breakdown has the shape of the uncertainty_breakdown field of
ext_statistical_result (method group-freeze, order, groups, closure).
Usage (from the skill directory):
  python3 scripts/uncertainty_breakdown.py impacts --model card.json
  python3 scripts/uncertainty_breakdown.py breakdown --model card.json --groups groups.json --sigma-method profile
Exit codes: 0 ok; 1 refused or failed (the global fit or a refit failed, a non-positive-definite Hessian, a profile
crossing not bracketed); 2 rejected input; 3 the applicability declaration is missing. Standard library only.
Importable: Engine, impacts, breakdown, prefit_from_card, read_groups.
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

try:  # importing this module changes sys.path only when the plugin root is not importable yet
    import core.stats  # noqa: F401
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from core import trace  # noqa: E402
from core.stats import applicability  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats._linalg import LinAlgError, cholesky, solve  # noqa: E402

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/uncertainty_breakdown.py"  # key of the declarations in the applicability table
SIGMA_METHODS = ("hessian", "profile")
STAT_DEFINITIONS = ("frozen-at-postfit", "stat-only-fit")
ZERO_REL = 1e-9          # a squared difference within ZERO_REL sigma_total^2 below 0 is 0 within numerical precision
PROFILE_LEVEL = 0.5      # Delta(-ln L) of a 68.27% two-sided profile interval
CONVENTIONS = {
    "impact": "POI shift with the nuisance fixed at theta_hat +- sigma and every other free parameter refitted; "
              "post-fit sigma from the inverse Hessian at the best fit, pre-fit sigma the constraint width; signs kept, "
              "up and down separate",
    "impact_hessian_approximation": "+-sigma C_mu,k / C_k,k (linear, from the inverse Hessian); labeled, never ranked",
    "ranking": "by max(|post-fit up|, |post-fit down|) of the refit impacts",
    "pull": "(theta_hat - centre) / sigma_prefit; constraint sigma_postfit / sigma_prefit",
    "frozen_values": "post-fit theta_hat (not nominal)",
    "freeze_one": "sqrt(sigma_total^2 - sigma_frozen^2) with one group frozen at theta_hat",
    "sequential": "groups frozen cumulatively; component sqrt(sigma_before^2 - sigma_after^2); both orders",
    "non_additivity": "reported as closure (sum of squares against sigma_total^2), never adjusted",
    "quadrature": "impacts are not uncertainty components: never add correlated impacts in quadrature",
}


class BreakdownError(ValueError):
    """Rejected input (exit 2)."""


# --------------------------------------------------------------------------------------------- inputs
def _read_json(path, what: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise BreakdownError(f"cannot read the {what} file: {exc}") from exc
    except ValueError as exc:
        raise BreakdownError(f"the {what} file is not JSON: {exc}") from exc


def prefit_from_card(model) -> dict:
    """{name: {"centre", "sigma", "form"}} of a builtin binned-poisson card: constrained normalizations with their
    auxiliary datum as centre (width 1 standardized; Poisson(tau a | tau f): w sqrt(a), the curvature width at
    f = a, None when a <= 0), free
    normalizations unconstrained (sigma None). Empty for other implementations."""
    card = iv._card(model)
    if card is None:
        return {}
    out = {}
    aux = list(model.blocks.get("aux", []))
    for k, (i, form, w) in enumerate(card.constraints):
        centre = float(aux[k]) if k < len(aux) else (1.0 if form == "poisson" else 0.0)
        if form == "poisson":
            sigma = float(w) * math.sqrt(centre) if centre > 0 else None
        else:
            sigma = 1.0
        out[model.names[i]] = {"centre": centre, "sigma": sigma, "form": form}
    for s in model.doc.get("samples", []):
        for m in s.get("modifiers", []):
            if m.get("type") == "free-normalization" and m.get("parameter") in model.names:
                out.setdefault(m["parameter"], {"centre": None, "sigma": None, "form": "unconstrained"})
    return out


def read_prefit(path, model) -> tuple[dict, str]:
    """The pre-fit centres and widths: the card's, overridden by --prefit entries. Returns (table, source)."""
    table = prefit_from_card(model)
    source = "card" if table else "none"
    if path is None:
        return table, source
    raw = _read_json(path, "prefit")
    if not isinstance(raw, dict):
        raise BreakdownError("--prefit must be a JSON object {parameter: {\"centre\": c, \"sigma\": s}}")
    for name, v in raw.items():
        if name not in model.names:
            raise BreakdownError(f"--prefit names {name!r}, not a parameter of the model")
        if not isinstance(v, dict) or not set(v) <= {"centre", "sigma"}:
            raise BreakdownError(f"--prefit {name!r}: give an object with keys centre and sigma")
        c, s = v.get("centre"), v.get("sigma")
        for key, val in (("centre", c), ("sigma", s)):
            if val is not None and (isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val)):
                raise BreakdownError(f"--prefit {name!r}: {key} must be a finite number or null")
        if s is not None and not s > 0:
            raise BreakdownError(f"--prefit {name!r}: sigma must be positive (null: unconstrained)")
        table[name] = {"centre": None if c is None else float(c), "sigma": None if s is None else float(s),
                       "form": "declared" if s is not None else "unconstrained"}
    return table, ("card+prefit-file" if source == "card" else "prefit-file")


def read_groups(path, nuisances: list) -> dict:
    """{group: [names]} as an ordered dict; groups are non-empty, disjoint sets of free nuisances."""
    raw = _read_json(path, "groups")
    if not isinstance(raw, dict) or not raw:
        raise BreakdownError("--groups must be a non-empty JSON object {group: [parameter, ...]}")
    seen: dict = {}
    for g, names in raw.items():
        if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
            raise BreakdownError(f"group {g!r}: give a non-empty list of parameter names")
        for n in names:
            if n not in nuisances:
                raise BreakdownError(f"group {g!r}: {n!r} is not a free nuisance of the model (free nuisances: "
                                     f"{nuisances})")
            if n in seen:
                raise BreakdownError(f"{n!r} is in groups {seen[n]!r} and {g!r}: groups must be disjoint")
            seen[n] = g
    return {g: list(v) for g, v in raw.items()}


# --------------------------------------------------------------------------------------------- engine
class Engine:
    """Bounded fits of one model with any set of parameters fixed, Hessian covariances and profile widths."""

    def __init__(self, model, poi: str | None = None) -> None:
        try:
            self.prob = iv.Problem(model, poi)
        except iv.IntervalsError as exc:
            raise BreakdownError(str(exc)) from exc
        self.model = model
        self.p = self.prob.p
        self.poi = self.prob.poi
        self.free = list(self.prob.free)
        self.nuisances = [model.names[i] for i in self.free if i != self.p]
        self.f = self.prob.nll_fn()
        self.n_fits = 0
        self.no_covariance: str | None = None
        self.failed_fits = 0

    def fit(self, fixed: dict | None = None, starts=()) -> iv.Fit:
        """Bounded fit with the parameters of fixed (index -> value) held; starts are tried in order, then init."""
        fixed = fixed or {}
        free = [i for i in self.free if i not in fixed]
        best = None
        for s in list(starts) + [self.model.init()]:
            x0 = [float(v) for v in s]
            for i, v in fixed.items():
                x0[i] = float(v)
            x0 = [self.prob._inside(i, v) if i in free else v for i, v in enumerate(x0)]
            r = iv._bounded_fit(self.f, x0, free, self.prob.lower, self.prob.upper)
            self.n_fits += 1
            if best is None or (r.ok and (not best.ok or r.nll < best.nll - 1e-12)):
                best = r
            if best.ok:
                break
        if not best.ok:
            self.failed_fits += 1
        best.constant = self.model.objective_constant()
        return best

    def covariance(self, x, frozen=(), watch=None) -> tuple[dict | None, list]:
        """Inverse finite-difference Hessian of -ln L in the free parameters not frozen, at x: ({(i, j): C_ij}, idx),
        or (None, idx) when the Hessian is not positive definite, or a sigma of watch (default: all) depends on the
        finite-difference step (intervals.checked_hessian); no_covariance then says which."""
        self.no_covariance = None
        idx = [i for i in self.free if i not in set(frozen)]
        hess, _ = iv.checked_hessian(self.f, x, idx, watch)
        if hess is None:
            self.no_covariance = iv.STEP_REFUSAL
            return None, idx
        try:
            cholesky(hess, "Hessian", error=BreakdownError)
            cols = solve(hess, [[1.0 if r == c else 0.0 for c in range(len(idx))] for r in range(len(idx))],
                         error=BreakdownError, what="Hessian")
        except (BreakdownError, LinAlgError):
            return None, idx
        return {(i, j): cols[a][b] for a, i in enumerate(idx) for b, j in enumerate(idx)}, idx

    def profile_width(self, x_hat: list, nll_hat: float, frozen: dict, scale: float) -> dict:
        """Profile-likelihood widths of the POI with frozen (index -> value) held: {"up", "down"} (None where the
        crossing is not bracketed) and the bracketing flags."""
        lo_b, hi_b = self.prob.poi_bounds
        mu_hat = x_hat[self.p]
        cache: dict = {}

        def rise(mu):
            if mu not in cache:
                c = self.fit({**frozen, self.p: mu}, [x_hat])
                cache[mu] = (c.nll - nll_hat) if c.ok else None
            return cache[mu]
        out: dict = {}
        for key, direction, limit in (("up", +1, hi_b), ("down", -1, lo_b)):
            v, at_bound, ok = iv._crossing(rise, mu_hat, scale, limit, direction, PROFILE_LEVEL)
            out[key] = abs(v - mu_hat) if ok and not at_bound else None
            out[f"{key}_bracketed"] = bool(ok and not at_bound)
        return out


# --------------------------------------------------------------------------------------------- shared steps
def _ctx(op: str, options) -> applicability.Context:
    return applicability.Context(applicability.load(ENTRY, op), options, error=BreakdownError)


def _global(eng: Engine, ctx) -> iv.Fit:
    glob = eng.fit()
    if not glob.ok and glob.reasons[:1] == ["boundary_not_a_minimum"]:
        # a boundary stop that is not a valid minimum: boundary-minimum fails before fit-converged reports it
        ctx.check("boundary-minimum", False, evidence={"parameters": {eng.model.names[i]: s for i, s in
                                                                     (glob.at_bound or {}).items()}})
    elif glob.at_bound and glob.ok:
        # a failure for another reason is fit-converged's, not boundary-minimum's
        ctx.check("boundary-minimum", True, evidence={"parameters": {eng.model.names[i]: s for i, s in
                                                                         glob.at_bound.items()}})
    ctx.check("fit-converged", glob.ok, evidence={"reasons": glob.reasons} if not glob.ok else None)
    if glob.ok:
        regular = not glob.at_bound
        ctx.check("regular-mle", regular, evidence=None if regular else
                  {"at_bound": [eng.model.names[i] for i in glob.at_bound]})
    return glob


def _new_bounds(eng: Engine, fit: iv.Fit, glob: iv.Fit) -> list:
    """Names of the parameters a refit left on a bound that were interior in the global fit: the refit result is
    cut off there (an artificial asymmetry), so it is not reported as a valid impact or width."""
    return [eng.model.names[i] for i in sorted(set(fit.at_bound) - set(glob.at_bound))]


def _common(eng: Engine, op: str) -> dict:
    impl = (eng.model.doc.get("nll") or {}).get("implementation") if isinstance(eng.model.doc.get("nll"), dict) else None
    return {"label": LABEL, "operation": op, "poi": eng.poi,
            "model": {"implementation": impl or {"kind": "builtin", "ref": "binned-poisson"},
                      "data_sha256": eng.model.data_sha256() if eng.model.blocks else None},
            "conventions": dict(CONVENTIONS), "seed": None}


def _fits(eng: Engine) -> dict:
    return {"fits": eng.n_fits, "failed": eng.failed_fits}


# --------------------------------------------------------------------------------------------- impacts
def impacts(eng: Engine, prefit: dict, ctx) -> dict:
    """Impacts, ranking and pull-plot data (module docstring); the conditions are checked on ctx."""
    out = _common(eng, "impacts")
    names = eng.model.names
    glob = _global(eng, ctx)
    out["global_fit"] = glob.as_dict(names)
    if not glob.ok:
        out["status"] = "failed"
        return out
    cov, idx = eng.covariance(glob.x)
    ctx.check("hessian-pd", cov is not None, message=eng.no_covariance)
    if cov is None:
        return out
    p = eng.p
    mu_hat, sig_mu = glob.x[p], math.sqrt(cov[(p, p)])
    out["best_fit"] = {"poi_hat": mu_hat, "poi_sigma_hessian": sig_mu, "nll": glob.nll + glob.constant}
    missing_width = [n for n in eng.nuisances if n not in prefit]
    ctx.check("prefit-widths-declared", not missing_width,
              evidence={"without_width": missing_width} if missing_width else None)
    rows, failures, outside, at_bound_refits = [], [], [], []
    for i in idx:
        if i == p:
            continue
        name = names[i]
        s_post = math.sqrt(cov[(i, i)])
        pre = prefit.get(name) or {}
        s_pre, centre = pre.get("sigma"), pre.get("centre")
        r: dict = {"name": name, "theta_hat": glob.x[i], "sigma_postfit": s_post, "sigma_prefit": s_pre,
                   "centre": centre}
        if s_pre is not None and centre is not None:
            r["pull"] = (glob.x[i] - centre) / s_pre
            r["constraint"] = s_post / s_pre
            if pre.get("form") == "poisson":
                r["note"] = "Poisson constraint: the Gaussian pull scale is an approximation"
        elif s_pre is None:
            r["note"] = ("unconstrained: no pre-fit width, no pull, no pre-fit impact" if name in prefit else
                         "no pre-fit width known (give it with --prefit): no pull, no pre-fit impact")
        kinds = [("postfit", s_post)] + ([("prefit", s_pre)] if s_pre is not None else [])
        imp, lin, stat = {}, {}, {}
        for kind, s in kinds:
            for sign, label in ((1, "up"), (-1, "down")):
                key = f"{kind}_{label}"
                lin[key] = sign * s * cov[(p, i)] / cov[(i, i)]
                val = glob.x[i] + sign * s
                lo, hi = eng.prob.lower[i], eng.prob.upper[i]
                if (lo is not None and val < lo) or (hi is not None and val > hi):
                    imp[key], stat[key] = None, "outside-bounds"
                    outside.append(f"{name} {key}")
                    continue
                fit = eng.fit({i: val}, [glob.x])
                cut = _new_bounds(eng, fit, glob) if fit.ok else []
                if fit.ok and cut:
                    imp[key], stat[key] = None, "at-bound"
                    r.setdefault("impacts_cut_at_bound", {})[key] = {"shift": fit.x[p] - mu_hat, "at_bound": cut}
                    at_bound_refits.append(f"{name} {key}")
                elif fit.ok:
                    imp[key], stat[key] = fit.x[p] - mu_hat, "ok"
                else:
                    imp[key], stat[key] = None, "failed"
                    failures.append({"fit": f"{name} {key}", "status": "failed", "reasons": fit.reasons})
        r["impacts"] = imp
        r["impacts_hessian_approximation"] = lin
        r["refit_status"] = stat
        rows.append(r)

    def rank_key(r):
        vals = [abs(v) for k, v in r["impacts"].items() if k.startswith("postfit") and v is not None]
        return -max(vals) if vals else math.inf
    rows.sort(key=rank_key)
    out["nuisances"] = rows
    out["ranking"] = [r["name"] for r in rows]
    out["pull_plot"] = [{"name": r["name"], "pull": r.get("pull"), "constraint": r.get("constraint"),
                         "postfit_up": r["impacts"].get("postfit_up"), "postfit_down": r["impacts"].get("postfit_down"),
                         "prefit_up": r["impacts"].get("prefit_up"), "prefit_down": r["impacts"].get("prefit_down")}
                        for r in rows]
    ctx.check("shift-inside-bounds", not outside, evidence={"shifts": outside} if outside else None)
    ctx.check("refits-interior", not at_bound_refits,
              evidence={"refits": at_bound_refits} if at_bound_refits else None)
    ctx.check("refits-converged", not failures, evidence={"failed": [f["fit"] for f in failures]} if failures else None)
    out["failures"] = failures
    out["fit_count"] = _fits(eng)
    return out


# --------------------------------------------------------------------------------------------- breakdown
class _Widths:
    """The POI width with a set of parameters frozen: sides ("symmetric",) for hessian, ("up", "down") for profile."""

    def __init__(self, eng: Engine, method: str, ctx, failures: list) -> None:
        self.eng, self.method, self.ctx, self.failures = eng, method, ctx, failures
        self.sides = ("symmetric",) if method == "hessian" else ("up", "down")
        self.hessian_ok = True
        self.unbracketed: list = []

    def at(self, label: str, x_hat: list, nll_hat: float, frozen: dict, scale: float) -> dict | None:
        """{side: width} at the minimum x_hat (frozen held), or None on a failure (recorded)."""
        eng = self.eng
        if self.method == "hessian":
            cov, _ = eng.covariance(x_hat, frozen, [eng.p])
            if cov is None:
                self.hessian_ok = False
                self.failures.append({"fit": f"{label} Hessian", "status": "failed",
                                      "reasons": ["sigma_step_error" if eng.no_covariance else "hessian_not_positive_definite"]})
                return None
            return {"symmetric": math.sqrt(cov[(eng.p, eng.p)])}
        w = eng.profile_width(x_hat, nll_hat, frozen, scale)
        if not (w["up_bracketed"] and w["down_bracketed"]):
            self.unbracketed.append(label)
            return None
        return {"up": w["up"], "down": w["down"]}


def _component(total: dict, after: dict | None, sides) -> dict:
    """sqrt(total^2 - after^2) per side, with the raw squared difference; never clipped (module docstring)."""
    out = {}
    for s in sides:
        if after is None or total is None:
            out[s] = {"component": None, "squared_difference": None, "reason": "a width could not be computed"}
            continue
        d = total[s] ** 2 - after[s] ** 2
        if d >= 0.0:
            out[s] = {"component": math.sqrt(d), "squared_difference": d}
        elif d >= -ZERO_REL * total[s] ** 2:
            out[s] = {"component": 0.0, "squared_difference": d, "note": "zero within numerical precision"}
        else:
            out[s] = {"component": None, "squared_difference": d,
                      "reason": "negative: the width grows when the group is frozen (not clipped to 0)"}
    return out


def breakdown(eng: Engine, prefit: dict, groups: dict, method: str, stat_definition: str, stat_free: list,
              ctx) -> dict:
    """Grouped breakdown in both conventions (module docstring); the conditions are checked on ctx."""
    out = _common(eng, "breakdown")
    names = eng.model.names
    idx_of = {n: names.index(n) for n in names}
    out.update(sigma_method=method, stat_definition=stat_definition, stat_free=list(stat_free),
               groups={g: list(v) for g, v in groups.items()})
    if method not in SIGMA_METHODS or stat_definition not in STAT_DEFINITIONS:
        raise BreakdownError(f"sigma method one of {SIGMA_METHODS}, statistical definition one of {STAT_DEFINITIONS}")
    for n in stat_free:
        if n not in eng.nuisances:
            raise BreakdownError(f"--stat-free names {n!r}, not a free nuisance of the model")
        owner = next((g for g, v in groups.items() if n in v), None)
        if owner is not None:
            raise BreakdownError(f"--stat-free {n!r} is also in group {owner!r}: its share would be counted twice")
    stat_frozen = [n for n in eng.nuisances if n not in stat_free]
    centres = {}
    if stat_definition == "stat-only-fit":
        for n in stat_frozen:
            c = (prefit.get(n) or {}).get("centre")
            if c is None:
                raise BreakdownError(f"stat-only-fit needs a nominal centre for {n!r}: give it with --prefit or list "
                                     "it in --stat-free")
            centres[idx_of[n]] = c
    glob = _global(eng, ctx)
    out["global_fit"] = glob.as_dict(names)
    if not glob.ok:
        out["status"] = "failed"
        return out
    failures: list = []
    at_bound_refits: list = []
    widths = _Widths(eng, method, ctx, failures)
    p = eng.p
    cov0, _ = eng.covariance(glob.x, watch=[p])
    if method == "hessian":
        ctx.check("hessian-pd", cov0 is not None, message=eng.no_covariance)
        if cov0 is None:
            return out
    scale = math.sqrt(cov0[(p, p)]) if cov0 is not None else 0.1 * max(1.0, abs(glob.x[p]))
    sides = widths.sides
    total = widths.at("total", glob.x, glob.nll, {}, scale)
    out["best_fit"] = {"poi_hat": glob.x[p], "nll": glob.nll + glob.constant}
    out["total"] = total

    def frozen_at_hat(members) -> dict:
        return {idx_of[n]: glob.x[idx_of[n]] for n in members}

    def width_frozen(label, members):
        fx = frozen_at_hat(members)
        fit = eng.fit(fx, [glob.x])    # theta_hat is the global minimum: the conditional fit returns it
        if not fit.ok:
            failures.append({"fit": label, "status": "failed", "reasons": fit.reasons})
            return None
        return widths.at(label, fit.x, fit.nll, fx, scale)

    # freeze-one
    freeze_one = {}
    for g, members in groups.items():
        after = width_frozen(f"freeze-one {g}", members)
        freeze_one[g] = {"frozen_width": after, **_component(total, after, sides)}
    out["freeze_one"] = freeze_one
    # sequential, both orders
    seq_out = {}
    for order_name, order in (("given", list(groups)), ("reversed", list(groups)[::-1])):
        frozen: list = []
        before, comps = total, {}
        for g in order:
            frozen += groups[g]
            after = width_frozen(f"sequential {order_name} {g}", frozen)
            comps[g] = {"frozen_width": after, **_component(before, after, sides)}
            before = after
        seq_out[order_name] = {"order": order, "components": comps, "remainder_all_groups_frozen": before}
    out["sequential"] = seq_out
    # statistical component
    if stat_definition == "frozen-at-postfit":
        stat_w = width_frozen("statistical (frozen at theta_hat)", stat_frozen)
        stat_info = {"definition": "every nuisance except --stat-free frozen at theta_hat", "width": stat_w}
    else:
        fit = eng.fit(centres, [glob.x])
        cut = _new_bounds(eng, fit, glob) if fit.ok else []
        if not fit.ok:
            failures.append({"fit": "statistics-only fit", "status": "failed", "reasons": fit.reasons})
            stat_w = None
        elif cut:
            at_bound_refits.append("statistics-only fit")
            stat_w = None
        else:
            stat_w = widths.at("statistics-only fit", fit.x, fit.nll, centres, scale)
        stat_info = {"definition": "statistics-only fit: every nuisance except --stat-free fixed at its nominal centre, "
                                   "the POI refitted", "width": stat_w,
                     "poi_hat_stat_only": fit.x[p] if fit.ok else None,
                     "nominal_centres": {names[i]: v for i, v in centres.items()}}
        if cut:
            stat_info["poi_hat_stat_only"] = None
            stat_info["cut_at_bound"] = {"poi_hat": fit.x[p], "at_bound": cut,
                                         "note": "the statistics-only fit stopped on a bound that was interior in "
                                                 "the global fit: no width is reported"}
    out["statistical"] = stat_info
    out["systematic_total"] = _component(total, stat_w, sides)
    # coverage of the nuisances by the groups
    grouped = {n for v in groups.values() for n in v}
    ungrouped = [n for n in eng.nuisances if n not in grouped and n not in stat_free]
    out["ungrouped"] = ungrouped
    ctx.check("groups-cover-nuisances", not ungrouped, evidence={"ungrouped": ungrouped} if ungrouped else None)
    # closure (non-additivity), never adjusted
    closure = {}
    worst = None
    if total is not None:
        for s in sides:
            sq = [freeze_one[g][s]["squared_difference"] for g in groups]
            st = stat_w[s] ** 2 if stat_w is not None else None
            if any(v is None for v in sq) or st is None:
                closure[s] = {"sum_of_squares": None, "reason": "a component could not be computed"}
                continue
            total_sq = total[s] ** 2
            sum_sq = math.fsum(sq) + st
            ratio = math.sqrt(sum_sq) / total[s] if sum_sq >= 0 else None
            closure[s] = {"sum_of_squares": sum_sq, "total_squared": total_sq, "difference": total_sq - sum_sq,
                          "ratio_quadrature_sum_to_total": ratio,
                          "note": "freeze-one components and the statistical component in quadrature against the "
                                  "total; a ratio away from 1 means the groups share variance (correlated "
                                  "nuisances) or nuisances are ungrouped: the decomposition is not additive"}
            dev = abs(ratio - 1.0) if ratio is not None else math.inf
            worst = dev if worst is None else max(worst, dev)
    out["closure"] = closure
    if worst is not None:
        ctx.check("breakdown-closure", worst, evidence={"max_abs_ratio_minus_1": worst})
    negative = [f"freeze-one {g} {s}" for g in groups for s in sides
                if freeze_one[g][s].get("component") is None and freeze_one[g][s].get("squared_difference") is not None]
    negative += [f"sequential {o} {g} {s}" for o, v in seq_out.items() for g, c in v["components"].items()
                 for s in sides if c[s].get("component") is None and c[s].get("squared_difference") is not None]
    negative += [f"statistical {s}" for s in sides if out["systematic_total"][s].get("component") is None and
                 out["systematic_total"][s].get("squared_difference") is not None]
    ctx.check("quadrature-difference-nonnegative", not negative, evidence={"negative": negative} if negative else None)
    if method == "profile":
        ctx.check("profile-bracketed", not widths.unbracketed,
                  evidence={"not_bracketed": widths.unbracketed} if widths.unbracketed else None)
    ctx.check("refits-interior", not at_bound_refits,
              evidence={"refits": at_bound_refits} if at_bound_refits else None)
    ctx.check("refits-converged", not failures and widths.hessian_ok,
              evidence={"failed": [f["fit"] for f in failures]} if failures else None)
    out["failures"] = failures
    out["fit_count"] = _fits(eng)
    out["artifact_uncertainty_breakdown"] = {
        "method": "group-freeze", "order": list(groups),
        "groups": [{"name": g, "freeze_one": {s: freeze_one[g][s]["component"] for s in sides},
                    "sequential_given": {s: seq_out["given"]["components"][g][s]["component"] for s in sides},
                    "sequential_reversed": {s: seq_out["reversed"]["components"][g][s]["component"] for s in sides},
                    "members": list(groups[g])} for g in groups],
        "closure": {"freeze_one_with_statistical": closure, "sigma_method": method,
                    "statistical_definition": stat_definition, "frozen_values": "post-fit theta_hat",
                    "total": total, "statistical": stat_w}}
    return out


# --------------------------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--model", required=True, help="model-spec document (JSON)")
        p.add_argument("--dataset", help="JSON object of data blocks overriding the model's")
        p.add_argument("--poi", help="the parameter of interest (default: the single poi row)")
        p.add_argument("--prefit", help="JSON {parameter: {\"centre\": c, \"sigma\": s}}: pre-fit centres and widths")
        p.add_argument("--allow-plugin", action="store_true", help="run user code (a plugin NLL)")
        applicability.add_argument(p)
    p = sub.add_parser("impacts", help="pre- and post-fit impacts by refit, ranking, pull-plot data")
    common(p)
    p = sub.add_parser("breakdown", help="grouped breakdown: freeze-one and sequential (both orders), statistical part")
    common(p)
    p.add_argument("--groups", required=True, help="JSON {group: [parameter, ...]} (disjoint groups of nuisances)")
    p.add_argument("--sigma-method", choices=SIGMA_METHODS, default="hessian",
                   help="hessian (symmetric, default) or profile (Delta(-ln L) = 1/2, up and down separate)")
    p.add_argument("--stat-definition", choices=STAT_DEFINITIONS, default="frozen-at-postfit",
                   help="statistical component: every nuisance frozen at theta_hat (default) or a statistics-only fit")
    p.add_argument("--stat-free", nargs="+", default=[], metavar="NAME",
                   help="parameters that stay free in the statistical component (default none)")
    return parser


def run(args) -> tuple[dict, applicability.Context, Engine]:
    options = applicability.read_options(args.applicability, BreakdownError)
    try:
        model = iv.load_model(args.model, allow_plugin=args.allow_plugin, dataset_path=args.dataset)
    except iv.IntervalsError as exc:
        raise BreakdownError(str(exc)) from exc
    eng = Engine(model, args.poi)
    prefit, source = read_prefit(args.prefit, model)
    ctx = _ctx(args.command, options)
    if args.command == "impacts":
        out = impacts(eng, prefit, ctx)
    else:
        groups = read_groups(args.groups, eng.nuisances)
        out = breakdown(eng, prefit, groups, args.sigma_method, args.stat_definition, args.stat_free, ctx)
    out["prefit_source"] = source
    return out, ctx, eng


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        try:
            out, ctx, eng = run(args)
        except applicability.DeclarationMissing as exc:
            print(json.dumps({"label": LABEL, "status": "incomplete", "error": str(exc)}, indent=1))
            return 3
    except (BreakdownError, ms.ModelSpecError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}, indent=1))
        return 2
    except ms.ModelEvaluationError as exc:
        print(json.dumps({"label": LABEL, "status": "failed", "error": str(exc)}, indent=1))
        return 1
    out.setdefault("status", "ok")
    out = ctx.finish(out)
    led = eng.model.ledger_items()
    out["assumption_ledger"] += [i for i in led if i not in out["assumption_ledger"]]
    print(json.dumps({**out, "trace": trace.provenance()}, indent=1, default=_jsonable))
    from core.status import exit_code
    return exit_code(out["status"])


def _jsonable(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return str(x)


if __name__ == "__main__":
    sys.exit(main())
