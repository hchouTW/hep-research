# Extension points and closure requirements

How to plug a model, prior, correlation model, test statistic, ordering rule, regularization, sampler or optimizer
into the hep-statistics engines without changing their code, what each kind of component must satisfy, and when a
result made with a user component counts as closed. The registry is `core/provider/extensions.py` (format
`extension-registry/1`, the same pattern as the propagation-provider registry `cr-provider/1`); the statistical
points are `core/stats/extension_points.py`. Ledger items and the publication gate:
[applicability and the assumption ledger](applicability.md).

## Contents

1. [Rules](#rules)
2. [The seven extension points](#the-seven-extension-points)
3. [Declaring user components](#declaring-user-components)
4. [Using a component in an engine (Python API)](#using-a-component-in-an-engine-python-api)
5. [Closure and the label component-unclosed](#closure-and-the-label-component-unclosed)
6. [Existing --allow-plugin options](#existing---allow-plugin-options)
7. [Errors and exit codes](#errors-and-exit-codes)

## Rules

- Nothing is searched for. A component runs only if it is a built-in or is listed in a declaration file that the
  caller names explicitly.
- User code runs only with `--allow-plugin` (in Python, `allow_plugin=True`), because it runs your Python file with
  your permissions. The entrypoint path is read relative to the declaration file's folder. An absolute path, a path
  with `..`, and a path that goes through a link (the file itself or any folder below the declaration folder) are
  refused; the file must be a regular file. Loading writes no `__pycache__`.
- A user component never replaces a built-in or another component of the same point: ids are unique per point.
- Every component declares its own applicability conditions, in the condition format of tool contract 1.2.0 (block
  `applicability`, see [applicability](applicability.md)). An empty list is allowed, but it has to be written.
- Each point imposes a correctness requirement (next section). Some are checked when the component is selected or
  first used: a failed check refuses the run. The others are obligations: the engine records that the work was done,
  and an obligation left open makes the run `incomplete` (calibration not done).
- A result made with a user component carries the artifact label `component-unclosed` until closure evidence is
  attached ([closure](#closure-and-the-label-component-unclosed)).

## The seven extension points

| Point | Built-in components | Interface of the implementation | Requirement (checked) | Obligation (recorded) |
|---|---|---|---|---|
| `model` | `gaussian-chi2-line` (the model-spec builtin `gaussian-chi2/line`) | `nll(theta_list, blocks) -> -ln L`; declares `parameters` (model-spec parameter table), optional `constants`, `properties`, `generator` | `model-spec-binds`: the document binds through `model_spec.from_document` (parameter table, bounds, init) and the NLL evaluates at init; `contracts/validate.check_model_spec` is not run, and `dropped_terms` is not a declared key in phase 2 | injection-and-recovery closure (label until attached) |
| `prior` | `uniform` (normalized), `jeffreys-poisson` (improper) | `prior(params) -> {"logpdf": f(x), "support": [lo, hi]}`; declares `normalized: true` or `improper: true` with a `justification` | `prior-normalized`: \|integral of the density - 1\| <= 1e-3 `[Proposal]` (tanh-sinh quadrature, infinite ends mapped), refuse otherwise; an improper prior is recorded `not-checked, declared` | `prior-sensitivity` report; an improper prior never enters a Bayes factor (INF-3) |
| `correlation` | `exponential` | `covariance(points, params) -> n x n matrix` | `covariance-symmetric`, `covariance-psd`: smallest eigenvalue >= -1e-12 of the largest \|eigenvalue\| (not overridable; never repaired); the matrix is labeled `[Proposal]`, as in `build_covariance.py` | — |
| `test-statistic` | `q-mu`, `q-tilde-mu` | `statistic(mu, fit, params) -> float`, `fit = {"mu_hat", "nll_hat", "profile": nll(mu)}` | built-ins: `asymptotic-counts` (minimum expected count >= 10 `[Proposal]`, overridable) allows the asymptotic formulas; otherwise `route` to toys | user statistics: `toy-calibration` (always calibrated with toys) |
| `ordering` | `feldman-cousins`, `central`, `upper` | `rank(x, mu, params) -> float`; larger ranks enter the acceptance region first; `params["background"]`. The built-in `central` does not use the rank fill: its acceptance is `central_region()`, the per-tail construction (at most (1 - cl)/2 excluded from each tail) | an `x_max` too small for the region is refused | user orderings: `coverage-toys` |
| `regularization` | `tikhonov` (second-difference penalty, absolute strength) | `unfold(response, observed, strength, params) -> truth estimate` | `interface-check` on a 3 x 3 probe problem: one finite value per truth bin | `coverage-report`: the Tikhonov coverage report of `unfolding_diagnostics.py outer-coverage`; CMB-2's coverage gate replaces it once available |
| `sampler-optimizer` | `core-newton` (`fit_diagnostics.newton_fit`, the core oracle); `core-metropolis` (`mcmc.core_metropolis`, a `sampler`: adaptive random-walk Metropolis, params `burn`, `scales`, `cov`, `adapt`; used by `bayes_diagnostics.py posterior`) | declares `kind`. An `optimizer` implements `minimize(f, x0, params) -> {"x", "fun"}`. A `sampler` implements `sample(logp, x0, n, seed, params) -> draws` | user components: `oracle-comparison` at selection. An optimizer must match `newton_fit` on a correlated quadratic and the Rosenbrock function (\|dx\| <= 1e-3, \|df\| <= 1e-6 `[Proposal]`). A sampler draws 4000 points from a standard normal: \|mean\| <= 0.15 and \|variance - 1\| <= 0.25 `[Proposal]` | — |

The thresholds of `prior-normalized` and `asymptotic-counts` are overridable defaults (`--applicability` overrides
with a justification, written to the ledger). The PSD and symmetry tolerances protect correctness and cannot be
overridden. The `oracle-comparison` tolerances (optimizer \|dx\| and \|df\|, sampler mean and variance) are marked
`[Proposal]` but are fixed in the code in phase 2: that condition has no threshold, so they cannot be overridden. The
sampler tolerances are loose: 0.15 is about 9.5 standard errors of the mean of 4000 independent draws (0.0158), and
0.25 about 11 standard errors of the variance (0.022). They catch a broken sampler, not a slightly biased one. The
sampler is compared with the analytic moments of the standard normal, not with a core sampler.

The CMB-2 coverage gate is available (phase 3): fulfil `coverage-report` with the gate's calibration record,
`sel.fulfil("coverage-report", out["coverage_report"])` from `unfolding_coverage_gate.py gate` or `choose` (method
`unfolding-coverage-gate`; a passing gate is `holds`, action `calibrated`; a failing or undecided gate leaves the run
`incomplete`, and the gate's own status is `failed` or `incomplete`) ([unfolding](unfolding.md#coverage-gate-over-a-family-of-truths)).

## Declaring user components

```json
{"format": "extension-registry/1",
 "components": [
  {"point": "prior", "id": "half-normal", "version": "1", "entrypoint": "my_components.py:half_normal",
   "declares": {"normalized": true},
   "applicability": {"conditions": [
     {"id": "scale-positive", "check": {"computed": "scale", "op": ">"},
      "threshold": {"value": 0.0, "proposal": false, "overridable": false},
      "on_fail": "reject", "reason": "the half-normal scale must be positive"}]}},
  {"point": "sampler-optimizer", "id": "nelder-mead", "version": "1", "entrypoint": "my_components.py:nelder_mead",
   "declares": {"kind": "optimizer"}, "applicability": {"conditions": []}}]}
```

- Keys: `point`, `id`, `version`, `entrypoint` and `applicability` are required. `declares` (the point's keys from the
  table) and `description` are optional. Ids are lower-case letters, digits and `-`, at most 46 characters.
- Applicability ids must not reuse a point's condition ids (`prior-normalized`, `covariance-psd`,
  `asymptotic-counts`, `toy-calibration`, `coverage-toys`, `interface-check`, `coverage-report`,
  `oracle-comparison`, ...). `shared` may name `davies`, `ensemble-consistency` and `flip-flopping`.
- Problems are reported together, and a document is loaded whole or not at all.
- The file hash (SHA-256) of each user entrypoint goes into the output record.

## Using a component in an engine (Python API)

For engine authors (INF-1 intervals and tests, INF-3 Bayesian support, CMB-2 unfolding coverage):

```python
from core.stats import applicability, extension_points as xp

reg = xp.registry()                                         # the seven points and their built-ins
if args.extension_registry:                                 # a user declaration file, named explicitly
    xp.load_user_file(reg, args.extension_registry, allow_plugin=args.allow_plugin)
opts = applicability.read_options(args.applicability)       # overrides, declarations, closure evidence
sel = xp.select(reg, "prior", args.prior, params=prior_params, options=opts, error=EngineInputError)
logpdf = sel.prior()                                        # admission check (normalization) runs here
sel.check("scale-positive", prior_params["scale"])          # the component's own conditions
# ... run the inference ...
sel.fulfil("prior-sensitivity", {"method": "prior-sensitivity", "outcome": "holds", "verdict": "shift 0.05 sigma"})
out = xp.finish(out, [sel])                                 # ledger, warnings, status, extension_components, label
```

- Each point has its own `Selection` methods: `model(dataset)`, `prior()`, `covariance(points)`,
  `statistic(mu, fit)` and `calibration(min_expected_count)` (returns `asymptotic` or `toys`),
  `acceptance(mu, cl)` (Neyman acceptance region of a Poisson count with background; `xp.acceptance_region` is the
  generic rank fill, and `xp.central_region` the per-tail region used by the built-in `central`), `unfold(response, observed, strength)`, `minimize(f, x0)` and `sample(logp, x0, n, seed)`.
- `sel.ctx` is the applicability `Context` of the selection, with method `<point>_<id>` and ledger source
  `applicability:<point>_<id>`. It holds the point's conditions and the component's own; overrides go through the
  usual `--applicability` file. A tool that makes several selections of one component in a run must keep the
  sources distinct (a repeated source and name is refused by `contracts/validate.py`, `stats.ledger_duplicate`):
  `bayes_diagnostics.py` writes `applicability:prior_<id>_<parameter>` for the prior of each parameter, and in
  `bayes-factor` `applicability:prior_<id>_m<k>-<parameter>` and `applicability:sampler-optimizer_<id>_m<k>` for
  model k (k = 1, 2 in input order). A source that would repeat another (after the 63-character limit, or when two
  parameter names map to the same tag, such as `p2` and `P2`) gets a hashed suffix in place of the parameter; each
  entry of `model.priors` in the output gives its `ledger_source`.
  Write publication-gate obligations (`ledger:<source>#<name>`) against these sources.
- `sel.fulfil(obligation, calibration)` takes the same calibration object as an `on_fail: calibrate` condition.
  Outcome `holds` writes `result fail, action calibrated` to the ledger. Outcome `fails` together with
  `method_switched_to` writes `method-switched`. Outcome `fails` alone and `undecided` leave the run `incomplete`.
- `xp.finish(out, selections)` fires every obligation that was not fulfilled (status `incomplete`, reason
  `calibration-not-done`). It appends the selections' ledger items after any already in `out` and keeps the worst
  status. It also writes `extension_components`: one record per selection, with `point`, `id`, `version`, `origin`,
  `source`, `sha256` and `closure` (`builtin`, `attached` or `missing`), plus point notes such as `improper`, `support`
  or `covariance`.
- `reg.describe()` lists the points and components as JSON. `ExtensionRegistry` and `ExtensionPoint` in
  `core/provider/extensions.py` are generic: another layer can define its own points with them.

## Closure and the label component-unclosed

- A built-in component is validated with the plugin: closure `builtin`, no label.
- A user component without closure evidence: closure `missing`. The output gets
  `"component_label": "component-unclosed"`, and `result_artifact.py` adds that label to the artifact. The label is
  sticky, and the publication gate holds it `unresolved` (`gate.component_unclosed`).
- Closure evidence is an injection-and-recovery (closure) study of the result's user components, stored as an
  artifact file. Attach it with the tool's `--applicability` file: `"evidence": [{"for": "component-closure",
  "ref": "closure/result.json", "sha256": "<64 hex>"}]`. The ledger then holds a `component-closure` item with
  `result: pass` and an `evidence_ref`, the record says `attached`, and no label is added. The gate resolves the
  reference relative to the artifact folder and checks its hash: a mismatch fails the gate, and a missing file holds
  it `unresolved`.
- One evidence item covers every user component of the run. Make the closure study exercise all of them together.

## Existing --allow-plugin options

The existing `--allow-plugin` options keep their behaviour in phase 2 and load user code through the registry's
loader:

| User | Point | Phase 2 behaviour |
|---|---|---|
| `covariance_fit.py fit --allow-plugin` (model `plugin`) | `model` | Unchanged results, messages and exit codes. Adds the record `extension_components` (`id` `allow-plugin`, file hash, closure `not-assessed`). No label |
| `tail_extrapolation.py --allow-plugin` (family `plugin`) | `model` | The same as `covariance_fit.py` |
| `model_spec.py` plugin NLL (`allow_plugin=True`) | `model` | The same loader, with the same messages |
| hep-measurement `spectrum_transform.py --allow-plugin` (composition plugin), hep-detector `propagate_scale_distortion.py --allow-plugin` | not statistical results | Unchanged: R8 does not touch these files; labelling them is not planned |

- `--allow-plugin` results are not labeled `component-unclosed` in phase 2. This applies to the plug-in model of the
  in-v1 capability `positron-flux-source-term-fits` (theory profile `cr-positron-phenomenology`). Labelling them
  would change that capability's output. The capability's evidence is the reproduction recorded in `VALIDATION.md`
  (CRFLUX-R3), not an injection-and-recovery closure of the plug-in model. Labelling waits until such a closure
  artifact exists to attach.
- To get the label and the closure rules for a plug-in model now, declare it as a `model` component of the
  registry.

## Errors and exit codes

| Condition | Exception | Run status, exit |
|---|---|---|
| Unusable declaration, unknown point or component, user code without `--allow-plugin`, entrypoint link or `..`, a model that fails the model-spec check | `ExtensionError` | `rejected`, 2 |
| An admission check fails (`prior-normalized`, `covariance-symmetric`, `covariance-psd`, `interface-check`, `oracle-comparison`) | `xp.ComponentRefused`; then call `xp.finish` | `refused`, 1 |
| User code fails to load or raises | `UserCodeError` | `failed`, 1 |
| An obligation left open | — (`xp.finish`) | `incomplete`, 3 |
