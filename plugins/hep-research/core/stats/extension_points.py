"""Statistical extension points of the controlled registry (hep-statistics R8). Standard library only. No CLI.

The registry mechanics (declaration files, loading user code only with --allow-plugin, no search, closure records)
are core/provider/extensions.py (extension-registry/1, the pattern of the cr-provider/1 registry). This module defines
the seven statistical points, their built-in components and the correctness requirement each point imposes, and
gives inference engines one way to use a component:

    from core.stats import applicability, extension_points as xp
    reg = xp.registry()                                       # the built-ins
    if args.extension_registry:                               # a user declaration file, named explicitly
        xp.load_user_file(reg, args.extension_registry, allow_plugin=args.allow_plugin)
    opts = applicability.read_options(args.applicability)     # closure evidence, overrides, declarations
    sel = xp.select(reg, "prior", "uniform", params={"lower": 0, "upper": 10}, options=opts, error=MyError)
    logpdf = sel.prior()                                      # admission check ran here (normalization)
    ...                                                       # use it; then fulfil the point's obligations:
    sel.fulfil("prior-sensitivity", {"method": "prior-sensitivity", "outcome": "holds", "verdict": "..."})
    out = xp.finish(out, [sel])                               # ledger, warnings, status, components, label

Points (name: implementation interface; requirement; obligation checked at finish()):
  model               nll(theta_list, blocks) -> -ln L. Binds through core/stats/model_spec.py from_document (the
                      model-spec invariants; the caller validates the document with contracts/validate.py). Injection-
                      and-recovery closure is mandatory: a user model is labeled component-unclosed until it is attached.
  prior               prior(params) -> {"logpdf": f(x), "support": [lo, hi]} (one parameter). Declares normalized
                      (checked: |integral - 1| <= 1e-3 [Proposal], tanh-sinh quadrature) or improper (with a
                      justification; recorded as declared, which the publication gate holds until reviewed; never a
                      Bayes-factor prior, INF-3). Obligation prior-sensitivity.
  correlation         covariance(points, params) -> n x n matrix. Symmetric and positive semidefinite (smallest
                      eigenvalue >= -1e-12 of the largest |eigenvalue|; never repaired); the result is marked [Proposal]
                      (the build_covariance.py convention).
  test-statistic      statistic(mu, fit, params) -> float; fit = {"mu_hat", "nll_hat", "profile": nll(mu)}. Built-ins
                      q-mu and q-tilde-mu may use the asymptotic formulas only while min expected count >= 10
                      [Proposal] (else route to toys); a user statistic is always calibrated with toys (obligation
                      toy-calibration).
  ordering            rank(x, mu, params) -> float (larger first into the acceptance region; params["background"]).
                      Built-ins feldman-cousins, central, upper. The built-in central uses the per-tail Neyman
                      construction (at most (1 - cl)/2 excluded from each tail: central_region), which no rank with
                      the greedy fill expresses. A user ordering needs its coverage verified with toys
                      (obligation coverage-toys).
  regularization      unfold(response, observed, strength, params) -> truth estimate. Phase 2 checks the interface on
                      a probe problem (interface-check) and requires the existing Tikhonov coverage report of
                      unfolding_diagnostics.py outer-coverage (obligation coverage-report; CMB-2's gate later).
  sampler-optimizer   declares kind optimizer: minimize(f, x0, params) -> {"x", "fun"}; kind sampler:
                      sample(logp, x0, n, seed, params) -> draws. A user component is compared against the core oracle
                      (fit_diagnostics.newton_fit on fixed problems; analytic moments for a sampler) at selection.
                      Built-ins: core-newton (optimizer) and core-metropolis (sampler, core/stats/mcmc.py, INF-3;
                      params burn, scales, cov).
Every component declares its own applicability conditions (tool contract 1.2.0 condition format); the consumer
evaluates them with sel.ctx.check(condition_id, value) (core/stats/applicability.py Context). Built-in and user
conditions together with the point's own conditions form one applicability Context per selection, whose method is
"<point>_<id>" (ledger source applicability:<point>_<id>). Condition outcomes and obligations go into assumption_ledger; finish() adds "extension_components"
(one record per selection: point, id, version, origin, source, sha256, closure) and, when a user component has no
closure evidence (an --applicability evidence item for component-closure), "component_label": "component-unclosed",
which result_artifact.py carries into the artifact (a sticky label: unresolved at the publication gate).
Errors: ExtensionError (reject, exit 2), UserCodeError (status failed, exit 1), ComponentRefused (an admission check
refused the component: status refused, exit 1; finish() still writes the ledger), and the consumer's own error class
for rejects raised by the applicability Context.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Mapping

from core.provider.extensions import (CLOSURE_EVIDENCE, Component, ExtensionError, ExtensionPoint, ExtensionRegistry,
                                      UNCLOSED_LABEL, UserCodeError, closure_record, unclosed_labels)
from core.stats import applicability
from core.stats._linalg import LinAlgError, eigh, solve

POINTS = ("model", "prior", "correlation", "test-statistic", "ordering", "regularization", "sampler-optimizer")
NORMALIZATION_TOL = 1e-3          # [Proposal] relative tolerance of a declared-normalized prior
PSD_REL_TOL = 1e-12               # smallest eigenvalue >= -PSD_REL_TOL * max |eigenvalue|; protects correctness
SYMMETRY_REL_TOL = 1e-12
MIN_EXPECTED_COUNT = 10.0         # [Proposal] asymptotic-counts threshold of q-mu and q-tilde-mu
ORACLE_FUN_TOL = 1e-6             # [Proposal] |f_user - f_oracle| at the oracle problems
ORACLE_X_TOL = 1e-3               # [Proposal] max |x_user - x_oracle|
SAMPLER_DRAWS = 4000
SAMPLER_MEAN_TOL = 0.15           # [Proposal] |mean| of a standard normal from SAMPLER_DRAWS draws
SAMPLER_VAR_TOL = 0.25            # [Proposal] |variance - 1|
PROPOSAL = "[Proposal]"
SOURCE = "extension"

__all__ = ["POINTS", "Selection", "ComponentRefused", "registry", "load_user_file", "select", "finish",
           "acceptance_region", "central_region", "normalization_error", "describe", "ExtensionError", "UserCodeError", "UNCLOSED_LABEL",
           "CLOSURE_EVIDENCE"]


class ComponentRefused(RuntimeError):
    """An admission condition with on_fail refuse fired (normalization, PSD, interface, oracle comparison). The run
    status is refused (exit 1); call finish(out, selections) to write the ledger, then stop."""

    def __init__(self, selection: Selection, condition: str) -> None:
        item = next((i for i in selection.ctx.items if i["name"] == condition), {})
        super().__init__(f"{selection.component.key}: {condition}: {item.get('note', 'refused')}")
        self.selection, self.condition = selection, condition


# --------------------------------------------------------------------------------------------- the point table
def _cond(cid: str, computed: str, op: str, on_fail: str, reason: str, *, value=None, proposal=False,
          overridable=False, **extra) -> dict:
    c: dict = {"id": cid, "check": {"computed": computed, "op": op}, "on_fail": on_fail, "reason": reason}
    if op not in ("true", "false"):
        c["threshold"] = {"value": value, "proposal": proposal, "overridable": overridable}
    c.update(extra)
    return c


def _obligation(cid: str, reason: str, calibration_input: str) -> dict:
    return _cond(cid, cid.replace("-", "_") + "_done", "true", "calibrate", reason,
                 calibration_input=calibration_input)


POINT_TABLE: dict[str, dict] = {
    "model": {
        "point": ExtensionPoint("model", "a likelihood (user NLL, plugin functional form)",
                                "passes the model-spec validator; injection-and-recovery closure is mandatory",
                                ("parameters",), ("builtin", "family", "constants", "properties", "generator"),
                                "nll(theta_list, blocks) -> -ln L"),
        "conditions": [], "user_conditions": []},
    "prior": {
        "point": ExtensionPoint("prior", "a prior density of one parameter",
                                "normalized (checked) or explicitly declared improper; a prior-sensitivity report is "
                                "mandatory; improper priors never enter a Bayes factor (INF-3)",
                                (), ("normalized", "improper", "justification"),
                                "prior(params) -> {'logpdf': f(x), 'support': [lo, hi]}"),
        "conditions": [
            _cond("prior-normalized", "prior_normalization_error", "<=", "refuse",
                  "a prior declared normalized must integrate to 1 over its support (tanh-sinh quadrature)",
                  value=NORMALIZATION_TOL, proposal=True, overridable=True),
            _obligation("prior-sensitivity", "a prior-sensitivity report is mandatory for every prior",
                        "a prior-sensitivity study (alternative priors, the result's shift)")],
        "user_conditions": []},
    "correlation": {
        "point": ExtensionPoint("correlation", "a covariance kernel or correlation model",
                                "positive-semidefinite (checked, never repaired); the covariance is marked [Proposal]",
                                (), (), "covariance(points, params) -> n x n matrix"),
        "conditions": [
            _cond("covariance-symmetric", "covariance_asymmetry", "<=", "refuse",
                  "a covariance matrix is symmetric (relative to its largest entry)", value=SYMMETRY_REL_TOL),
            _cond("covariance-psd", "covariance_min_relative_eigenvalue", ">=", "refuse",
                  "a covariance is positive semidefinite; it is never repaired (COV-NOREPAIR)", value=-PSD_REL_TOL)],
        "user_conditions": []},
    "test-statistic": {
        "point": ExtensionPoint("test-statistic", "a test statistic (q_mu, q-tilde_mu, user-defined)",
                                "built-ins may use the asymptotic formulas of Cowan-Cranmer-Gross-Vitells inside "
                                "asymptotic-counts, otherwise toys; a user statistic is always calibrated with toys",
                                (), (), "statistic(mu, fit, params) -> float; fit = {mu_hat, nll_hat, profile}"),
        "conditions": [],
        "builtin_conditions": [
            _cond("asymptotic-counts", "min_expected_count", ">=", "route",
                  "the asymptotic distribution of the statistic needs enough expected counts in every bin",
                  value=MIN_EXPECTED_COUNT, proposal=True, overridable=True, route_to="toys")],
        "user_conditions": [
            _obligation("toy-calibration", "the distribution of a user-defined statistic is always calibrated with "
                        "toys", "a toy calibration of the statistic's distribution")]},
    "ordering": {
        "point": ExtensionPoint("ordering", "an ordering rule of a Neyman construction (FC, central, upper)",
                                "coverage verified with toys", (), (),
                                "rank(x, mu, params) -> float; larger ranks enter the acceptance region first"),
        "conditions": [],
        "user_conditions": [
            _obligation("coverage-toys", "the coverage of a user ordering rule is verified with toys",
                        "a toy coverage study of the construction")]},
    "regularization": {
        "point": ExtensionPoint("regularization", "an unfolding regularization (Tikhonov, TSVD, iterations, user)",
                                "phase 2 checks the interface and attaches the existing Tikhonov coverage report "
                                "(unfolding_diagnostics.py outer-coverage); CMB-2's coverage gate once available",
                                (), (), "unfold(response, observed, strength, params) -> truth estimate"),
        "conditions": [
            _cond("interface-check", "probe_interface_ok", "true", "refuse",
                  "unfold() returns one finite value per truth bin on the probe problem"),
            _obligation("coverage-report", "the Tikhonov coverage report (unfolding_diagnostics.py outer-coverage) is "
                        "attached to every regularized result", "the outer-coverage report")],
        "user_conditions": []},
    "sampler-optimizer": {
        "point": ExtensionPoint("sampler-optimizer", "a sampler or an optimizer (emcee, PyMC, Minuit, SciPy, ...)",
                                "compared against the core oracle", ("kind",), (),
                                "minimize(f, x0, params) -> {'x', 'fun'} | sample(logp, x0, n, seed, params) -> draws"),
        "conditions": [],
        "user_conditions": [
            _cond("oracle-comparison", "oracle_agreement", "true", "refuse",
                  "a user optimizer reproduces the core oracle (fit_diagnostics.newton_fit) on fixed problems; a "
                  "user sampler reproduces the analytic moments of a standard normal")]},
}


def check_component_applicability(component: Component) -> None:
    """Structural check of a component's own applicability block (the condition format of tool contract 1.2.0);
    ExtensionError (reject) names every problem."""
    block = component.applicability
    problems: list[str] = []
    if set(block) - {"conditions", "shared", "validated_by"}:
        problems.append("applicability holds only conditions, shared and validated_by")
    reserved = {c["id"] for t in POINT_TABLE.values() for key in ("conditions", "user_conditions",
                                                                    "builtin_conditions") for c in t.get(key, [])}
    ids = set()
    for k, c in enumerate(block.get("conditions", [])):
        where = f"conditions[{k}]"
        if not isinstance(c, dict) or not isinstance(c.get("id"), str) or not c["id"]:
            problems.append(f"{where}: an object with an id")
            continue
        if c["id"] in ids or c["id"] in reserved:
            problems.append(f"{where}: id {c['id']!r} is repeated or reserved by an extension point")
        ids.add(c["id"])
        chk = c.get("check")
        if not isinstance(chk, dict) or len({"computed", "static", "declared"} & set(chk)) != 1:
            problems.append(f"{where}: check is one of computed, static or declared")
        elif "computed" in chk and chk.get("op") not in (">=", ">", "<=", "<", "true", "false"):
            problems.append(f"{where}: a computed check names op")
        elif "computed" in chk and chk["op"] not in ("true", "false") and not (
                isinstance(c.get("threshold"), dict) and isinstance(c["threshold"].get("value"), (int, float))):
            problems.append(f"{where}: a comparison needs threshold.value")
        if c.get("on_fail") not in applicability.ON_FAIL:
            problems.append(f"{where}: on_fail is one of {', '.join(applicability.ON_FAIL)}")
        if c.get("on_fail") == "route" and not c.get("route_to"):
            problems.append(f"{where}: on_fail route needs route_to")
        if not isinstance(c.get("reason"), str) or not c["reason"]:
            problems.append(f"{where}: a reason")
    shared = block.get("shared", {})
    if not isinstance(shared, dict) or set(shared) - set(applicability.SHARED):
        problems.append(f"shared names only {', '.join(applicability.SHARED)}")
    if problems:
        raise ExtensionError(f"{component.key} applicability: " + "; ".join(problems))


def _registry_points():
    return [POINT_TABLE[p]["point"] for p in POINTS]


def registry() -> ExtensionRegistry:
    """A registry with the seven points and their built-in components."""
    reg = ExtensionRegistry(_registry_points(), validator=_validate_component)
    for c in _builtins():
        reg.register(c)
    return reg


def _validate_component(c: Component) -> None:
    check_component_applicability(c)
    _check_declares(c)


def load_user_file(reg: ExtensionRegistry, path, *, allow_plugin: bool) -> list:
    """Load an extension-registry/1 declaration file (user components) into reg; checks each component's
    applicability block and the point's declaration rules."""
    return reg.load_user_file(path, allow_plugin=allow_plugin)


def _check_declares(c: Component) -> None:
    d = c.declares
    if c.point == "prior":
        if (d.get("normalized") is True) == (d.get("improper") is True):
            raise ExtensionError(f"{c.key}: a prior declares exactly one of normalized: true and improper: true")
        if d.get("improper") is True and not (isinstance(d.get("justification"), str) and d["justification"].strip()):
            raise ExtensionError(f"{c.key}: an improper prior needs a justification")
    if c.point == "sampler-optimizer" and d.get("kind") not in ("optimizer", "sampler"):
        raise ExtensionError(f"{c.key}: kind is optimizer or sampler")
    if c.point == "model":
        if c.user_supplied and "builtin" in d:
            raise ExtensionError(f"{c.key}: a user model is a plugin NLL, not a builtin")
        if not isinstance(d.get("parameters"), list) or not d["parameters"]:
            raise ExtensionError(f"{c.key}: a model declares its parameter table")


# ------------------------------------------------------------------------------------------------ selections
class Selection:
    """One component chosen for one run: the component, its parameters and the applicability Context of
    "<point>_<id>" (the point's conditions plus the component's own). Use the point's method (model, prior,
    covariance, statistic, calibration, acceptance, unfold, minimize, sample), then fulfil the obligations."""

    def __init__(self, component: Component, params: Mapping, ctx: applicability.Context, obligations: list,
                 error: type[Exception]) -> None:
        self.component, self.params, self.ctx, self.error = component, dict(params), ctx, error
        self.obligations = obligations
        self.notes: dict = {}

    # ---- common
    @property
    def point(self) -> str:
        return self.component.point

    def _call(self, *args):
        try:
            return self.component.implementation(*args)
        except (ExtensionError, UserCodeError):
            raise
        except Exception as exc:  # noqa: BLE001 - a component's failure is reported, never hidden
            if self.component.user_supplied:
                raise UserCodeError(f"{self.component.key} raised {type(exc).__name__}: {exc}", exc) from exc
            raise

    def check(self, condition_id: str, value=None, **kw) -> dict:
        """Evaluate one of the component's own declared conditions (applicability.Context.check)."""
        return self.ctx.check(condition_id, value, **kw)

    def _admit(self, condition_id: str, value, **kw) -> dict:
        item = self.ctx.check(condition_id, value, **kw)
        if self.ctx.fired.get(condition_id) in ("refuse", "fail"):
            raise ComponentRefused(self, condition_id)
        return item

    def fulfil(self, obligation: str, calibration: Mapping) -> dict:
        """Record that an obligation (prior-sensitivity, toy-calibration, coverage-toys, coverage-report) was done:
        calibration = {"method", "outcome": "holds" | "fails" | "undecided", "verdict", "n_toys", ...} as for an
        on_fail calibrate condition (outcome fails needs method_switched_to, else the run is incomplete)."""
        if obligation not in self.obligations:
            raise ExtensionError(f"{self.component.key} has no obligation {obligation!r} (it has {self.obligations})")
        return self.ctx.check(obligation, False, calibration=dict(calibration))

    def record(self) -> dict:
        rec = closure_record(self.component, self.ctx.ledger())
        rec.update(self.notes)
        return rec

    # ---- model
    def model(self, dataset=None):
        """The bound ModelSpec (core/stats/model_spec.py). A document problem is ExtensionError (reject)."""
        self._expect("model")
        from core.stats import model_spec
        d = self.component.declares
        if "builtin" in d:
            impl = {"kind": "builtin", "ref": d["builtin"]}
            family = d.get("family", d["builtin"].split("/", 1)[0])
        else:
            impl = {"kind": "plugin", "ref": self.component.source}
            family = d.get("family", "user-supplied")
        doc: dict = {"schema": model_spec.SCHEMA, "parameters": list(d["parameters"]),
                     "nll": {"family": family, "implementation": impl}}
        if "constants" in d:
            doc["nll"]["constants"] = d["constants"]
        for key in ("properties", "generator"):
            if key in d:
                doc[key] = d[key]
        try:
            spec = model_spec.from_document(doc, allow_plugin=self.component.user_supplied, dataset=dataset)
            spec.nll(spec.init())
        except model_spec.ModelSpecError as exc:
            raise ExtensionError(f"{self.component.key}: the model-spec check failed: {exc}") from None
        except model_spec.ModelEvaluationError as exc:
            raise UserCodeError(f"{self.component.key}: {exc}", exc) from exc
        # what is checked: the document binds (model_spec.from_document: parameter table, bounds, init) and the NLL
        # evaluates at init; contracts/validate.check_model_spec is not run here (no CLI uses the registry yet)
        self.ctx.items.append({"name": "model-spec-binds", "source": self.ctx.source, "result": "pass",
                               "action": "none", "evidence": {"family": family, "kind": impl["kind"],
                                                              "checked": "from_document and nll(init)"}})
        return spec

    # ---- prior
    def prior(self) -> Callable[[float], float]:
        """logpdf after the admission check: normalization (declared normalized) or the improper declaration."""
        self._expect("prior")
        out = self._call(self.params)
        if not (isinstance(out, Mapping) and callable(out.get("logpdf")) and isinstance(out.get("support"), (list,
                                                                                                             tuple))
                and len(out["support"]) == 2):
            raise ExtensionError(f"{self.component.key}: prior(params) returns {{'logpdf', 'support': [lo, hi]}}")
        lo, hi = (float(v) for v in out["support"])
        if not lo < hi:
            raise ExtensionError(f"{self.component.key}: support needs lo < hi")
        logpdf = out["logpdf"]
        if self.component.declares.get("improper"):
            self.ctx.items.append({"name": "prior-normalized", "source": self.ctx.source, "result": "not-checked",
                                   "action": "declared", "justification": self.component.declares["justification"],
                                   "note": "improper prior: never valid in a Bayes factor (INF-3)"})
            self.notes["improper"] = True
        else:
            err = normalization_error(logpdf, lo, hi)
            self._admit("prior-normalized", err)
            self.notes["improper"] = False
        self.notes["support"] = [lo, hi]
        return logpdf

    # ---- correlation
    def covariance(self, points) -> dict:
        """The covariance matrix at points, checked symmetric and PSD (refuse otherwise; never repaired); returned as
        {"matrix", "label": "[Proposal]", "min_eigenvalue", "max_abs_eigenvalue"}."""
        self._expect("correlation")
        pts = [float(p) for p in points]
        m = self._call(pts, self.params)
        n = len(pts)
        try:
            mat = [[float(m[i][j]) for j in range(n)] for i in range(n)]
        except (TypeError, IndexError, ValueError):
            raise ExtensionError(f"{self.component.key}: covariance() must return an {n} x {n} matrix") from None
        if len(m) != n or any(len(r) != n for r in m) or not all(math.isfinite(v) for r in mat for v in r):
            raise ExtensionError(f"{self.component.key}: covariance() must return a finite {n} x {n} matrix")
        top = max((abs(v) for r in mat for v in r), default=0.0) or 1.0
        asym = max((abs(mat[i][j] - mat[j][i]) for i in range(n) for j in range(n)), default=0.0) / top
        self._admit("covariance-symmetric", asym)
        sym = [[0.5 * (mat[i][j] + mat[j][i]) for j in range(n)] for i in range(n)]  # only for the eigenvalues
        values, _ = eigh(sym) if n else ([], [])
        biggest = max((abs(v) for v in values), default=0.0) or 1.0
        rel = min(values, default=0.0) / biggest
        self.notes["covariance"] = {"points": len(pts), "min_eigenvalue": min(values, default=0.0),
                                    "max_abs_eigenvalue": biggest, "label": PROPOSAL}
        self._admit("covariance-psd", rel)
        return {"matrix": mat, "label": PROPOSAL, "min_eigenvalue": min(values, default=0.0),
                "max_abs_eigenvalue": biggest}

    # ---- test statistic
    def statistic(self, mu: float, fit: Mapping) -> float:
        self._expect("test-statistic")
        v = self._call(float(mu), fit, self.params)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            raise UserCodeError(f"{self.component.key}: the statistic must be a finite number, got {v!r}")
        return float(v)

    def calibration(self, min_expected_count: float | None) -> str:
        """'asymptotic' or 'toys': a built-in q-mu or q-tilde-mu inside asymptotic-counts may use the asymptotic
        formulas; outside it routes to toys; a user statistic is always calibrated with toys."""
        self._expect("test-statistic")
        if self.component.user_supplied:
            return "toys"
        item = self.ctx.check("asymptotic-counts", min_expected_count)
        return "asymptotic" if item["result"] == "pass" else "toys"

    # ---- ordering
    def acceptance(self, mu: float, cl: float, x_max: int | None = None) -> dict:
        """The acceptance region of a counting experiment n ~ Poisson(mu + background) at confidence level cl under
        this ordering: acceptance_region()."""
        self._expect("ordering")
        if self.component.origin == "builtin" and self.component.implementation is _central_rank:
            return central_region(mu, float(self.params.get("background", 0.0)), cl, x_max)
        return acceptance_region(lambda x, m: self._call(x, m, self.params), mu,
                                 float(self.params.get("background", 0.0)), cl, x_max)

    # ---- regularization
    def unfold(self, response, observed, strength: float) -> list:
        self._expect("regularization")
        if "interface-check" not in {i["name"] for i in self.ctx.items}:
            self._probe_regularization()
        out = self._call(response, observed, float(strength), self.params)
        vals = _floats(out)
        if vals is None or len(vals) != len(response[0]):
            raise ExtensionError(f"{self.component.key}: unfold() must return {len(response[0])} finite values")
        return vals

    def _probe_regularization(self) -> None:
        resp = [[0.8, 0.1, 0.0], [0.2, 0.8, 0.2], [0.0, 0.1, 0.8]]
        try:
            vals = _floats(self._call(resp, [100.0, 200.0, 150.0], 1e-6, self.params))
        except UserCodeError:
            vals = None
        self._admit("interface-check", vals is not None and len(vals) == 3,
                       evidence={"probe": "3 x 3 response, strength 1e-6", "returned": vals})

    # ---- sampler / optimizer
    def minimize(self, f, x0) -> dict:
        self._expect("sampler-optimizer", kind="optimizer")
        out = self._call(f, list(x0), self.params)
        if not (isinstance(out, Mapping) and _floats(out.get("x")) is not None
                and isinstance(out.get("fun"), (int, float))):
            raise UserCodeError(f"{self.component.key}: minimize() returns {{'x': [...], 'fun': number}}")
        return {"x": _floats(out["x"]), "fun": float(out["fun"])}

    def sample(self, logp, x0, n: int, seed: int) -> list:
        self._expect("sampler-optimizer", kind="sampler")
        draws = self._call(logp, list(x0), int(n), int(seed), self.params)
        if not isinstance(draws, (list, tuple)) or len(draws) != int(n):
            raise UserCodeError(f"{self.component.key}: sample() returns {n} draws")
        return list(draws)

    def _expect(self, point: str, kind: str | None = None) -> None:
        if self.point != point or (kind and self.component.declares.get("kind") != kind):
            raise ExtensionError(f"{self.component.key} is not a {kind or point} component")


def select(reg: ExtensionRegistry, point: str, component_id: str, *, params: Mapping | None = None,
           options: Mapping | None = None, error: type[Exception] = ExtensionError) -> Selection:
    """Choose a component for one run and run the admission checks that need no data (oracle comparison of a user
    sampler or optimizer). options: applicability.read_options() of the tool's --applicability file (overrides,
    declarations, closure evidence). error: the tool's reject class (raised by the Context for reject conditions)."""
    component = reg.get(point, component_id)
    table = POINT_TABLE[point]
    conds = list(table["conditions"]) + list(table.get("user_conditions" if component.user_supplied
                                                       else "builtin_conditions", []))
    conds += list(component.applicability.get("conditions", []))
    decl = {"method": f"{point}_{component_id}", "conditions": conds,
            "shared": dict(component.applicability.get("shared", {}))}
    ctx = applicability.Context(decl, dict(options) if options else None, error=error)
    obligations = [c["id"] for c in conds if c["on_fail"] == "calibrate" and c["check"].get("op") == "true"
                   and c["check"].get("computed", "").endswith("_done")]
    sel = Selection(component, params or {}, ctx, obligations, error)
    if point == "sampler-optimizer" and component.user_supplied:
        ok, evidence = _oracle_comparison(sel)
        sel._admit("oracle-comparison", ok, evidence=evidence)
    return sel


def finish(out: dict, selections, base: str | None = None) -> dict:
    """Write the selections' outcome into the tool's output dict (in place): every obligation not fulfilled fires
    (calibration not done: status incomplete, exit 3), the ledger items are appended to assumption_ledger (after
    any already there), warnings are merged, the status is the worst of the tool's and the Contexts', and
    extension_components (and component_label when a user component has no closure evidence) are added."""
    ledger = list(out.get("assumption_ledger") or [])
    own = base if base is not None else out.get("status", "ok")
    status = own
    warnings = list(out.get("warnings") or [])
    reasons = list(out.get("incomplete_reasons") or [])
    records = []
    for sel in selections:
        done = {i["name"] for i in sel.ctx.items}
        for ob in sel.obligations:
            if ob not in done:
                sel.ctx.check(ob, False)
        status = sel.ctx.status(status)
        ledger += [i for i in sel.ctx.ledger() if i not in ledger]
        warnings += [w for w in sel.ctx.warnings if w not in warnings]
        reasons += [r for r in sel.ctx.incomplete_reasons if r not in reasons]
        records.append(sel.record())
    if status == "incomplete" and own == "incomplete" and reasons and not out.get("incomplete_reasons"):
        reasons.insert(0, "run-incomplete")  # the tool's own incomplete, as applicability.Context.finish does
    out["assumption_ledger"] = ledger
    out["status"] = status
    if warnings:
        out["warnings"] = warnings
    if reasons and status == "incomplete":
        out["incomplete_reasons"] = reasons
    out["extension_components"] = records
    labels = unclosed_labels(records)
    if labels:
        out["component_label"] = labels[0]
    return out


# ----------------------------------------------------------------------------------------------- numerics
def _floats(x):
    try:
        vals = [float(v) for v in x]
    except (TypeError, ValueError):
        return None
    return vals if all(math.isfinite(v) for v in vals) else None


def _tanh_sinh(f: Callable[[float], float], a: float, b: float, h: float = 1 / 32, t_max: float = 4.0) -> float:
    """Integral of f over the finite interval (a, b) by tanh-sinh quadrature (endpoint singularities allowed)."""
    c, d = 0.5 * (a + b), 0.5 * (b - a)
    total, k_max = 0.0, int(t_max / h)
    for k in range(-k_max, k_max + 1):
        t = k * h
        u = 0.5 * math.pi * math.sinh(t)
        x = math.tanh(u)
        w = 0.5 * math.pi * math.cosh(t) / math.cosh(u) ** 2
        if w == 0.0 or abs(x) >= 1.0:
            continue
        total += w * f(c + d * x)
    return total * d * h


def normalization_error(logpdf: Callable[[float], float], lo: float, hi: float) -> float:
    """|integral of exp(logpdf) over (lo, hi) - 1|; infinite ends are mapped to (-1, 1) by x = t / (1 - t^2) or to
    (0, 1) by x = lo + t / (1 - t). A non-finite or NaN logpdf value (other than -inf) gives inf."""
    bad = []

    def dens(x: float) -> float:
        v = logpdf(x)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or math.isnan(v) or v == math.inf:
            bad.append(x)
            return 0.0
        return math.exp(v) if v > -745.0 else 0.0

    if math.isfinite(lo) and math.isfinite(hi):
        total = _tanh_sinh(dens, lo, hi)
    elif math.isfinite(lo):
        total = _tanh_sinh(lambda t: dens(lo + t / (1 - t)) / (1 - t) ** 2 if t < 1 else 0.0, 0.0, 1.0)
    elif math.isfinite(hi):
        total = _tanh_sinh(lambda t: dens(hi - t / (1 - t)) / (1 - t) ** 2 if t < 1 else 0.0, 0.0, 1.0)
    else:
        total = _tanh_sinh(lambda t: dens(t / (1 - t * t)) * (1 + t * t) / (1 - t * t) ** 2 if abs(t) < 1 else 0.0,
                           -1.0, 1.0)
    return math.inf if bad or not math.isfinite(total) else abs(total - 1.0)


def _poisson_pmf(x: int, lam: float) -> float:
    if lam <= 0:
        return 1.0 if x == 0 else 0.0
    return math.exp(x * math.log(lam) - lam - math.lgamma(x + 1))


def acceptance_region(rank: Callable[[int, float], float], mu: float, background: float, cl: float,
                      x_max: int | None = None) -> dict:
    """Neyman acceptance region of n ~ Poisson(mu + background): counts enter in decreasing rank (ties: smaller n
    first) until their probability reaches cl; an x_max below which the probability never reaches cl is ExtensionError.
    Returns {"counts": sorted accepted n, "probability", "x_max"}; the
    probability is the exact coverage at mu (>= cl by construction when x_max covers the tail)."""
    if not 0 < cl < 1 or mu < 0 or background < 0:
        raise ExtensionError("acceptance_region needs 0 < cl < 1, mu >= 0 and background >= 0")
    lam = mu + background
    x_max = x_max if x_max is not None else int(lam + 12 * math.sqrt(lam + 1) + 20)
    ranked = []
    for x in range(x_max + 1):
        r = rank(x, mu)
        if isinstance(r, bool) or not isinstance(r, (int, float)) or math.isnan(r):
            raise UserCodeError(f"the ordering rank at n = {x} is not a number: {r!r}")
        ranked.append((-float(r), x))
    ranked.sort()
    acc, prob = [], 0.0
    for _, x in ranked:
        acc.append(x)
        prob += _poisson_pmf(x, lam)
        if prob >= cl:
            break
    if prob < cl:
        raise ExtensionError(f"acceptance_region: x_max = {x_max} is too small, P(n <= x_max) = {prob:.6g} < cl = {cl}")
    return {"counts": sorted(acc), "probability": prob, "x_max": x_max}


def central_region(mu: float, background: float, cl: float, x_max: int | None = None) -> dict:
    """The central (equal-tailed) Neyman acceptance region of n ~ Poisson(mu + background): [lo, hi] with lo the
    largest count such that P(n < lo) <= (1 - cl)/2 and hi the smallest count such that P(n > hi) <= (1 - cl)/2. Each
    tail excludes at most (1 - cl)/2, so the coverage is >= cl. An x_max with P(n > x_max) > (1 - cl)/2 is
    ExtensionError. Returns the keys of acceptance_region() and
    "construction": "per-tail"."""
    if not 0 < cl < 1 or mu < 0 or background < 0:
        raise ExtensionError("central_region needs 0 < cl < 1, mu >= 0 and background >= 0")
    lam, half = mu + background, (1.0 - cl) / 2.0
    x_max = x_max if x_max is not None else int(lam + 12 * math.sqrt(lam + 1) + 20)
    pmf = [_poisson_pmf(x, lam) for x in range(x_max + 1)]
    lo, below = 0, 0.0           # below = P(n < lo)
    while lo < x_max and below + pmf[lo] <= half:
        below += pmf[lo]
        lo += 1
    hi, upto = lo, below + pmf[lo]  # upto = P(n <= hi)
    while hi < x_max and 1.0 - upto > half:
        hi += 1
        upto += pmf[hi]
    if 1.0 - upto > half:
        raise ExtensionError(f"central_region: x_max = {x_max} is too small, P(n > x_max) = {1.0 - upto:.6g} > "
                             f"(1 - cl)/2 = {half:.6g}")
    return {"counts": list(range(lo, hi + 1)), "probability": upto - below, "x_max": x_max,
            "construction": "per-tail"}


def _oracle_comparison(sel: Selection) -> tuple[bool, dict]:
    from core.stats.fit_diagnostics import newton_fit
    if sel.component.declares.get("kind") == "optimizer":
        problems = {
            "correlated-quadratic": (lambda x: (x[0] - 1) ** 2 + 10 * (x[1] + 2) ** 2 + 2 * (x[0] - 1) * (x[1] + 2),
                                     [0.0, 0.0]),
            "rosenbrock": (lambda x: (1 - x[0]) ** 2 + 100 * (x[1] - x[0] ** 2) ** 2, [-1.2, 1.0]),
        }
        rows: dict[str, dict] = {}
        ok = True
        for name, (f, x0) in problems.items():
            ref = newton_fit(f, list(x0), max_iter=200)
            try:
                got = sel.minimize(f, x0)
            except UserCodeError as exc:
                rows[name] = {"error": str(exc)}
                ok = False
                continue
            dx = max(abs(a - b) for a, b in zip(got["x"], ref.x)) if len(got["x"]) == len(ref.x) else math.inf
            df = abs(got["fun"] - ref.fval)
            good = ref.ok and dx <= ORACLE_X_TOL and df <= ORACLE_FUN_TOL
            ok = ok and good
            rows[name] = {"dx": dx, "dfun": df, "oracle_converged": ref.ok, "pass": good}
        return ok, {"oracle": "fit_diagnostics.newton_fit", "x_tol": ORACLE_X_TOL, "fun_tol": ORACLE_FUN_TOL,
                    "problems": rows}
    try:
        draws = sel.sample(lambda x: -0.5 * x[0] * x[0], [0.0], SAMPLER_DRAWS, 20261207)
        xs = [float(d[0] if isinstance(d, (list, tuple)) else d) for d in draws]
    except (UserCodeError, TypeError, ValueError, IndexError) as exc:
        return False, {"oracle": "standard normal moments", "error": str(exc)}
    mean = sum(xs) / len(xs)
    var = sum((x - mean) ** 2 for x in xs) / (len(xs) - 1)
    good = abs(mean) <= SAMPLER_MEAN_TOL and abs(var - 1) <= SAMPLER_VAR_TOL
    return good, {"oracle": "standard normal moments", "draws": len(xs), "mean": mean, "variance": var,
                  "mean_tol": SAMPLER_MEAN_TOL, "variance_tol": SAMPLER_VAR_TOL}


# ------------------------------------------------------------------------------------------------- built-ins
def _uniform_prior(params):
    lo, hi = float(params["lower"]), float(params["upper"])
    if not (math.isfinite(lo) and math.isfinite(hi) and lo < hi):
        raise ExtensionError("the uniform prior needs finite lower < upper")
    return {"logpdf": lambda x: -math.log(hi - lo) if lo <= x <= hi else -math.inf, "support": [lo, hi]}


def _jeffreys_poisson(params):
    del params
    return {"logpdf": lambda x: -0.5 * math.log(x) if x > 0 else -math.inf, "support": [0.0, math.inf]}


def _exponential_kernel(points, params):
    s, ell = float(params["sigma"]), float(params["length"])
    if not (s > 0 and ell > 0):
        raise ExtensionError("the exponential kernel needs sigma > 0 and length > 0")
    return [[s * s * math.exp(-abs(a - b) / ell) for b in points] for a in points]


def _q_mu(mu, fit, params):
    del params
    if fit["mu_hat"] > mu:
        return 0.0
    return max(0.0, 2.0 * (fit["profile"](mu) - fit["nll_hat"]))


def _q_tilde_mu(mu, fit, params):
    del params
    if fit["mu_hat"] > mu:
        return 0.0
    if fit["mu_hat"] < 0:
        return max(0.0, 2.0 * (fit["profile"](mu) - fit["profile"](0.0)))
    return max(0.0, 2.0 * (fit["profile"](mu) - fit["nll_hat"]))


def _fc_rank(x, mu, params):
    b = float(params.get("background", 0.0))
    best = max(0.0, x - b)
    num, den = _poisson_pmf(x, mu + b), _poisson_pmf(x, best + b)
    return num / den if den > 0 else 0.0


def _central_rank(x, mu, params):
    """The smaller of the two tail probabilities P(n <= x) and P(n >= x). Selection.acceptance() of the built-in
    central does not fill by this rank: it uses central_region(), the per-tail construction."""
    lam = mu + float(params.get("background", 0.0))
    below = sum(_poisson_pmf(k, lam) for k in range(x + 1))
    above = 1.0 - below + _poisson_pmf(x, lam)
    return min(below, above)


def _upper_rank(x, mu, params):
    del mu, params
    return float(x)   # large counts first: the region [n_min, inf) gives an upper limit


def _tikhonov(response, observed, strength, params):
    """argmin |R x - y|^2 + tau |L x|^2 with L the second-difference matrix (tau = strength, absolute)."""
    del params
    m, n = len(response), len(response[0])
    rtr = [[sum(response[k][i] * response[k][j] for k in range(m)) for j in range(n)] for i in range(n)]
    rty = [[sum(response[k][i] * observed[k] for k in range(m))] for i in range(n)]
    lap = [[0.0] * n for _ in range(max(n - 2, 0))]
    for r in range(n - 2):
        lap[r][r], lap[r][r + 1], lap[r][r + 2] = 1.0, -2.0, 1.0
    ltl = [[sum(lap[k][i] * lap[k][j] for k in range(n - 2)) for j in range(n)] for i in range(n)]
    a = [[rtr[i][j] + strength * ltl[i][j] for j in range(n)] for i in range(n)]
    try:
        sol = solve(a, rty)
    except LinAlgError as exc:
        raise ExtensionError(f"tikhonov: singular normal equations ({exc})") from None
    return [row[0] for row in sol]


def _core_metropolis(logp, x0, n, seed, params):
    from core.stats.mcmc import core_metropolis
    return core_metropolis(logp, x0, n, seed, params)


def _fit_in_own_units(f, x):
    """newton_fit from x in units of the conditional widths of f there."""
    from core.stats.fit_diagnostics import conditional_units, newton_fit
    unit = conditional_units(f, x, range(len(x)))
    r = newton_fit(lambda u: f([v + w * t for v, w, t in zip(x, unit, u)]), [0.0] * len(x))
    r.x = [v + w * t for v, w, t in zip(x, unit, r.x)]
    return r


def _core_newton(f, x0, params):
    from core.stats.fit_diagnostics import EDM_TOL, STEP_TARGET, newton_fit, resolved_fit
    r = newton_fit(f, list(x0), max_iter=int(params.get("max_iter", 200)))
    if math.isfinite(r.fval) and not (r.ok and (r.step_edm is None or r.step_edm <= STEP_TARGET)):
        r = resolved_fit(f, r.x)    # a minimum narrower than newton_fit's step
    for _ in range(30):             # a point that a fit with finer steps still lowers is not the minimum
        try:
            finer = _fit_in_own_units(f, r.x) if math.isfinite(r.fval) else r
        except OverflowError:       # a function without a minimum
            raise ExtensionError("core-newton: the fit did not converge (the parameters grow without limit)") from None
        if not finer.fval < r.fval - EDM_TOL:
            break
        r = finer
    else:
        raise ExtensionError("core-newton: the point did not become stable")
    if not r.ok:                    # minimize() hands on x and fun only
        raise ExtensionError(f"core-newton: the fit did not converge ({', '.join(r.reasons)})")
    return {"x": list(r.x), "fun": r.fval, "status": r.status}


_NONE: dict = {"conditions": []}


def _builtins() -> list:
    mod = "core/stats/extension_points.py"
    b = lambda point, cid, fn, declares=None, appl=None, desc="": Component(  # noqa: E731
        point, cid, "1", fn, appl or _NONE, declares or {}, "builtin", f"{mod}:{fn.__name__}", None, desc)
    chi2_line = {"builtin": "gaussian-chi2/line", "family": "gaussian-chi2", "constants": "theta-free-dropped",
                 "parameters": [{"name": "a", "role": "poi", "init": 0.0}, {"name": "b", "role": "nuisance",
                                                                             "init": 0.0}]}
    return [
        b("model", "gaussian-chi2-line", _model_placeholder, chi2_line,
          desc="model-spec builtin gaussian-chi2/line: points y at x with covariance cov"),
        b("prior", "uniform", _uniform_prior, {"normalized": True}, desc="uniform on [lower, upper]"),
        b("prior", "jeffreys-poisson", _jeffreys_poisson,
          {"improper": True, "justification": "Jeffreys prior of a Poisson mean, pi(mu) ~ mu^(-1/2) on (0, inf); the "
                                              "posterior is proper for any observed count"},
          desc="Jeffreys prior of a Poisson mean (improper)"),
        b("correlation", "exponential", _exponential_kernel,
          desc="sigma^2 exp(-|x_i - x_j| / length) (positive definite for distinct points)"),
        b("test-statistic", "q-mu", _q_mu, desc="one-sided profile-likelihood statistic for upper limits"),
        b("test-statistic", "q-tilde-mu", _q_tilde_mu, desc="q_mu with mu_hat bounded below by 0 (CCGV 2011)"),
        b("ordering", "feldman-cousins", _fc_rank, desc="likelihood-ratio ordering (Feldman-Cousins 1998)"),
        b("ordering", "central", _central_rank, desc="central (equal-tailed) intervals: per-tail Neyman construction, at most (1 - cl)/2 "
                                               "excluded from each tail"),
        b("ordering", "upper", _upper_rank, desc="upper limits: large counts first"),
        b("regularization", "tikhonov", _tikhonov, desc="second-difference Tikhonov penalty, absolute strength"),
        b("sampler-optimizer", "core-newton", _core_newton, {"kind": "optimizer"},
          desc="fit_diagnostics.newton_fit, the core oracle, with a finer step where its own does not resolve the minimum"),
        b("sampler-optimizer", "core-metropolis", _core_metropolis, {"kind": "sampler"},
          desc="mcmc.metropolis_chain: adaptive random-walk Metropolis (adaptation during burn-in only; INF-3)"),
    ]


def _model_placeholder(theta, blocks):
    """The built-in model is bound by model_spec from its builtin ref (Selection.model); never called directly."""
    raise ExtensionError("bind the built-in model with Selection.model()")


def describe() -> dict:
    """The built-in registry as JSON (for documentation and tests)."""
    return registry().describe()

