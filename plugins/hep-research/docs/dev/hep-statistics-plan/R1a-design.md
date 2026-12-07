# R1a design: the shared model specification (`model-spec/1`, next version of `statistical_model.json`)

- Status: design for the user's confirmation (A6.1: a design-only package is done when the user confirms it). Nothing in
  `contracts/schemas/`, `contracts/*.py`, `core/` or any script is changed by R1a; the schema diff below is a proposal
  that R1b carries out after confirmation.
- Spec: task spec v10.16, Part B §3.3 and §4 R1, with the R1/R2 rules of §4 R2, the invariants of §2.3 (C7), the
  ensemble rule of §3.5, the ledger of §3.6, the guards of §3.7, the vocabularies of §3.8, §5 and §7.1–§7.4.
- Consumers of this design: R1b (schema, validator rules, executable layer, adapters), R2 (`toy_ensemble.py` accepts a
  model), R6a/R6b (ledger items written for opaque models and for property checks), R7b, R8 (user NLLs as an extension
  point), R9 (Python API), T1 (property and metamorphic tests).
- Base: FORK `1e951bbe3` (contracts 3.30.0, `CORE_VERSION` 2.2.0, plugin 0.77.0 plus empty Unreleased).
- Labels: decisions are **D1…D14**; questions for the user are **Q1…Q8** (section 12). Thresholds marked `[Proposal]`
  are overridable defaults in the sense of §3.8.

## 1. What exists today (verified at FORK; details in the R1a record)

| Item | Repository state | Consequence for the design |
|---|---|---|
| `contracts/schemas/statistical_model.json` | Model card, owner hep-statistics, since contracts 2.2.0. Required: `poi` (one string), `ensemble` (4 kinds), `channels` (`name`, `role`, `observed`), `samples` (`name`, `channel`, `yields`, `modifiers` of type `poi` / `free-normalization` / `constrained-normalization`), `constraints` (`parameter`, `kind` auxiliary-measurement/prior, `aux_id`, `form` gaussian/poisson/lognormal, `width`). Optional `signal_contamination`. **No `additionalProperties: false` anywhere**, so unknown fields are accepted and ignored today. | New optional fields would already pass the current schema silently; the new rules must therefore be version-gated and the new fields made visible to old readers through a capability (D4). |
| Where the card lives | Not an artifact type. Nested as `extension.likelihood.model_card` of a statistical-result through the overlay `ext_statistical_result_v2_2.json` (`$ref`), applied to contract ≥ 2.2.0. The same `likelihood` object has `backend`, `backend_version`, `model_ref`, `model_sha256` (64 hex, `stats.model_sha256_malformed`; publication-gate rule `gate.model_provenance_missing` (`validate.py` ~2806) requires backend plus model_ref or model_sha256). The result's `parameters_of_interest` is an array (several POIs allowed). | The model-spec must not reuse the name `likelihood` inside the card (it would read `likelihood.model_card.likelihood`); the NLL block is called `nll` (D3). Several POIs must be possible. |
| Semantic rules | `contracts/validate.py` `check_model_card` (alias `_model_card_rules`), ~line 2639: `stats.duplicate_auxiliary`, `stats.prior_in_frequentist_model`, `stats.model_unknown_channel`, `stats.model_unconstrained_parameter`, `stats.model_poi_mismatch`, `stats.contamination_not_in_model`, unresolved `stats.contamination_not_modeled`. Called from `_stat_semantics` and directly by `adapters/pyhf-combine/assets/model_card.py`. | All kept unchanged (§3.3 "old validator rules are unchanged"); new rules are added in a separate function. |
| Schema engine | `contracts/schema.py` implements only `$ref anyOf oneOf not type const enum minLength pattern minimum exclusiveMinimum maximum exclusiveMaximum x-vocab required properties additionalProperties minItems maxItems items`; `tests/contracts/test_schema_keywords.py` fails on any other keyword (no `if/then`, `uniqueItems`, `dependentRequired`). | Every conditional rule (form-dependent requirements, uniqueness of names, bounds order) is a Python rule in `validate.py`, not schema. |
| Users of the schema | `model_card.py` (card → pyhf workspace; refuses non-Gaussian constraint forms; hard-codes POI bounds [−10, 50] and free normalizations [0, 50]); `_stat_semantics`; tests `tests/adapters/test_sr_cr_model_card.py`, `tests/contracts/test_statistical_semantics.py` (`ReviewFindings`), `test_pyhf_adapter_statuses.py`, `test_adapter_missing_dependency.py`, `test_cli_robustness.py`. The `model-card/v1` cross-artifact suite was removed in 0.28.0. | Adapters must refuse model-spec forms they cannot map (`model_card.py` would otherwise `KeyError` on a document without `channels`). |
| Existing executable models | No common abstraction. Objective conventions differ: −2 ln L / χ² (`covariance_fit.py`, `core/simcal/likelihood.py` deviance), −ln L (`likelihood_limits._ShapeModel.nll`, `unbinned_fit.nll`, `tail_extrapolation._fit`, `propagation_fit` `0.5·|r|²`), +ln L (`template_fit._ll_naive`, `_ll_bb`, `_ll_w`). `ln n!` is never included; Gaussian constraints drop `ln(σ√2π)`; `core/simcal` uses the saturated deviance; `likelihood_limits._nll_saturated` exists for GoF. Only `core/simcal/likelihood.py` has an analytic gradient (`score_fisher`); all others use finite differences. All are float64 in practice, none declares it. Parameters are positional everywhere except `core/simcal` (`Layout`) and `propagation_fit` (named `params`). | The specification fixes one sign and scale convention (D5) and declares the dropped constants explicitly; adapters convert. Parameter names are introduced by the adapter. |
| Toy harness | `core/stats/toy_ensemble.py` (stdlib only): `EnsembleSpec(kind, seed, n_toys, task_id, n_tasks, failure_policy, timeout_s, max_attempts=0, notes)`, `run(spec, generate, evaluate)` with `generate(rng: random.Random, index)`, per-toy `random.Random(toy_seed(seed, i))`. `likelihood_limits.shape_toy_generator(model, aux_obs, mu, kind, theta)` already returns such a `generate` for all four kinds. `propagation_fit.run_toys` uses `numpy.random.default_rng(toy_seed(...))` and its own loop. `statistical_toys.py`, `likelihood_limits.profile_fc/profile_cls`, `template_fit.bb_toys`, `covariance_fit.break_scan` and `examples/multi-era-fit` draw from one sequential `Random(seed)` / `default_rng(seed)` and do not use `toy_seed`. | The generator interface is the existing `generate(rng, index)` (D8). R2's "bit-identical with the same seed and EnsembleSpec" is only achievable for tools that already draw per index from `toy_seed` (difference recorded; Q6). |
| Hashing | `core/canonical/encoding.py` `canonical_sha256` (hep-computing; canonical/1 refuses binary floats in the hash scope); `result_artifact.py` writes `model_sha256 = sha256(model file bytes)`. No data hash of a model's inputs exists. | A data hash with its own byte definition is needed (D7). |
| Versions | `CONTRACTS_VERSION` 3.30.0, `KNOWN_CAPABILITIES` contains `stats:result-semantics`; `CORE_VERSION` 2.2.0. Gating pattern: `*_FROM` constants plus `_at_least(contract_version, …)`. Sidecar documents identify themselves with `"schema": "<name>/1"` (`source-density/1`, `detector-task/1`). | Contracts minor bump with a `MODEL_SPEC_FROM` constant and a new capability (D4); standalone documents carry `"schema": "model-spec/1"`. |

## 2. Design overview

The model specification has two layers:

1. **The declarative document** (JSON; the next version of `statistical_model.json`): what the model is — parameters,
   constraints, likelihood family, constant-term convention, property declarations, metadata, a data hash and a
   reference to the executable implementation. It is validated by `contracts/schema.py` plus new Python rules, can be
   nested in a statistical-result exactly as the card is today, and can stand alone as the input of a tool.
2. **The executable binding** (Python; R1b, `core/stats/model_spec.py`): a `ModelSpec` object built from a validated
   document plus the implementation it names. It exposes `nll`, optional `gradient`/`hessian`, `magnitude` (for the
   R1 tolerance), `toy_generator` and the data. Inference engines and `toy_ensemble.py` consume only this object (G1).

A callable cannot live in JSON; the document names it (`nll.implementation`) and pins the data it is evaluated on
(`nll.data_sha256`). This is the "callable plus a hash of the input data" of §3.3.

## 3. Decisions

**D1 Extend, do not fork.** The new fields go into `contracts/schemas/statistical_model.json` itself, not into a new
schema file; the existing card is one form of the same document. (An overlay file `statistical_model_v3_31.json` in
the style of `ext_statistical_result_v2_2.json` was considered: the card is reached only through `$ref`, so an overlay
would need a second `$ref` path in `ext_statistical_result_v2_x.json` and in `model_card.py`, for no gain, since D4
already preserves every existing outcome.)

**D2 Two forms in one schema.** Today all of `poi`, `channels`, `samples`, `constraints`, `ensemble` are required,
which only binned counting models can fill: a χ² fit to published points with covariance (`covariance_fit.py`), an
unbinned fit or a plug-in model has no `channels`/`samples`. Making every new field optional (literal §3.3) would force
such models to invent placeholder channels. The proposal is a top-level `anyOf` of:

- **card form** (unchanged required set: `poi`, `channels`, `samples`, `constraints`, `ensemble`), optionally enriched
  with the new fields;
- **spec form** (required: `schema`, `parameters`, `nll`, `ensemble`; `channels`/`samples` optional, `constraints`
  optional and defaulting to none).

Every currently valid card is valid in card form with exactly the current findings. This is a deliberate refinement of
§3.3's "all new fields are optional": they are optional for the card form; the spec form, which did not exist, requires
its own core. **Q1** asks the user to confirm it.

**D3 Field names avoid existing meanings.** `nll` (not `likelihood`, which is the enclosing object in the result),
`parameters` (an array of objects; the result's `parameters_of_interest` stays the list of POI names),
`properties` (property declarations; not `assumptions`, which §3.6 reserves for string arrays elsewhere, and not
`assumption_ledger`, which belongs to the result), `metadata.status_labels` (values of `artifact_statuses`, never a
new label), `metadata.provenance`.

**D4 Version gating and old readers.** The schema file is not per-version, so new constructs become schema-valid for
every contract version. To keep "every 3.30 artifact keeps its outcome":

- contracts **minor bump** (3.30.0 → the next minor at R1b's integration, written `3.N.0` below) with
  `MODEL_SPEC_FROM = "3.N.0"` in `validate.py`;
- new capability **`stats:model-spec`** in `KNOWN_CAPABILITIES`; a statistical-result whose card uses any spec-form or
  new field must list it in `required_capabilities`, so a 3.30 reader refuses the artifact instead of silently ignoring
  the fields (warning `stats.model_spec_capability_not_declared`, mirroring `stats.capability_not_declared`);
- a card in an artifact with `contract_version < MODEL_SPEC_FROM` that uses a new field or the spec form is an error
  `stats.model_spec_version` (in `--strict` too: strict applies newer rules to old artifacts, it does not legalize new
  fields in them);
- standalone model-spec documents (tool inputs, R2) carry `"schema": "model-spec/1"`; they have no contract_version,
  so all model-spec rules apply to them.
- `CORE_VERSION`: R1b adds `core/stats/model_spec.py`. Whether a new core module is a minor bump of `CORE_VERSION`
  (2.2.0 → 2.3.0) follows hep-computing's convention for core additions; **Q2**.

These are A4 #3 changes (schema, capability, contracts version), which is why this design needs confirmation.

**D5 One NLL convention.** `ModelSpec.nll(θ)` returns **−ln L** (not −2 ln L, not +ln L) as a Python float in
float64. Adapters convert (`covariance_fit` χ² → χ²/2; `template_fit` +ln L → −ln L; simcal deviance → deviance/2).
Constant terms are declared, never silently mixed:

- `nll.constants`: `"full"` (every normalization constant, including ln n! and ln(σ√2π)), `"theta-free-dropped"`
  (terms that do not depend on θ omitted; the existing practice of every core model), or `"saturated"` (NLL relative
  to the saturated model, e.g. Σ[ν − n + n ln(n/ν)]);
- `nll.dropped_terms`: a free-text list of what is omitted (e.g. `["ln n!", "ln(sigma sqrt(2 pi)) of Gaussian
  constraints"]`), required unless `constants` is `"full"`.

Since only ΔNLL(θ) = NLL(θ) − NLL(θ_ref) is compared (R1), two implementations with different but declared constants
are comparable; an undeclared difference is caught by the consistency test as a constant offset only if it depends on
the data, which is exactly what must be declared. (Also the existing `backend_comparison.py` compares ΔNLL only.)

**D6 Parameters and constraints have one home each.** Each parameter row is
`{name, role, init, lower?, upper?, constraint?, unit?, scale?}` with `role ∈ {poi, nuisance, fixed}`:

- bounds: `lower`/`upper` numbers, absent = unbounded on that side (JSON has no infinities); `init` must lie inside;
- `constraint`: the `aux_id` of an entry of the existing `constraints` array. Constraint terms stay in
  `constraints` only, so `stats.duplicate_auxiliary` (one auxiliary measurement enters once, C7 "never multiply
  correlated likelihoods twice") keeps working unchanged; a parameter cannot carry a second, inline constraint;
- the `constraints[].form` enum gains `"user-supplied"` (§3.3: Gaussian, Poisson, log-normal, user-supplied); a
  user-supplied form requires `nll.implementation.kind ∈ {plugin, opaque}` (it has no declarative meaning) and
  `model_card.py` keeps refusing every non-Gaussian form;
- a nuisance without `constraint` is a free nuisance (as `free-normalization` today); a `fixed` parameter may not have
  a constraint; a `poi` with a constraint of `kind: prior` in a frequentist result remains
  `stats.prior_in_frequentist_model`;
- several `role: poi` rows are allowed; in the card form `poi` must be one of them; the result's
  `parameters_of_interest` must equal the set of `role: poi` names when `parameters` is given;
- `scale` (`linear` / `log`) is a hint to optimizers (as in `propagation_fit` and `covariance_fit` grid mode), not a
  reparametrization of the NLL; the NLL is always a function of the declared parameters.

The order of `parameters` is the order of θ in every positional call of the executable layer.

**D7 Data hash.** `nll.data_sha256` is SHA-256 over a defined byte stream "model-data/1": for each data block in
sorted name order, the canonical JSON header `{"name": …, "dtype": "<f8", "shape": [...]}` followed by the block's
values as little-endian IEEE-754 float64. Reasons: the NLL consumes float64, so the hash pins exactly what is
evaluated; it does not depend on number spelling (`3` vs `3.0`); canonical/1 (`core/canonical`) refuses binary floats
in its hash scope, so `canonical_sha256` cannot be used unchanged. Data blocks are model-specific (e.g. `observed`,
`aux`, `x`, `y`, `cov`, `weights`) and listed in `nll.data_blocks`. `likelihood.model_sha256` of the result keeps
its existing meaning (hash of the model file) and is not replaced. **Q3** (whether hep-computing wants this
serialization in `core/canonical` instead of `core/stats`).

**D8 Generator interface = the existing harness interface.** `ModelSpec.toy_generator(kind, theta, aux_obs=None)`
returns `generate(rng, index) -> data` exactly as `toy_ensemble.run` expects, for each of the four ensemble kinds of
`toy_ensemble.ENSEMBLES`, with the semantics of the existing `likelihood_limits.shape_toy_generator`:

- `conditional-fluctuated-aux`: nuisances at the conditional fit given θ_POI on the observed data, auxiliary data
  redrawn; `conditional-fixed-aux`: same, auxiliary data fixed at observed; `unconditional-prior`: nuisances drawn from
  their constraint terms read as priors, auxiliary data fixed; `plug-in`: θ fixed at the supplied point.
- The conditional fit is done by the model's engine (the caller passes the fitter, or the adapter uses the tool's own
  `cond`), never re-implemented in the harness.
- `generator.rng` declares which RNG the generator consumes: `"python-random"` (`random.Random`, what `run()` passes
  today) or `"numpy-pcg64"` (`numpy.random.default_rng`, as `propagation_fit` seeds from `toy_seed`). R2 creates that
  RNG from `toy_seed(seed, index)`; nothing else changes in `EnsembleSpec` or `record()`.
- `generator.kinds`: the subset of the four kinds the model supports (an unconditional-prior generator is impossible
  for a model without proper constraint distributions); asking for another kind is `EnsembleError`.
- Adapters wrap the tool's existing generator function, never re-implement it, so that the same seed consumes the same
  random stream (bit-identity of R2).
- A model with `generator.provides: false` (e.g. an opaque NLL) cannot run toys; R2 refuses it with a clear message.

**D9 Property declarations are tri-state and testable.** `properties` holds:

| Field | Type | Meaning | How R1b checks the declaration matches the model |
|---|---|---|---|
| `extended` | bool | NLL includes the total-yield Poisson term | scaling all expected yields by k changes ΔNLL by the Poisson term only (property test) |
| `weighted_events` | bool | data carry per-event or per-bin weights (Σw ≠ n) | data blocks contain a `weights` / `sumw2` block iff true |
| `boundary_parameters` | list of names | parameters whose physical bound can be active at the MLE (e.g. μ ≥ 0, yields ≥ 0) | each named parameter has the corresponding bound; a fit with the true value at the bound stops there (fault-injection class "parameter at a boundary", §7.4) |
| `nll_finite_everywhere` | bool | NLL finite at every point inside the bounds | Hypothesis sampling inside the bounds; when false the model must return `+inf` (never NaN, never a sentinel such as 1e300, see D10) outside its domain |
| `symmetries` | list of `{kind: label-swap|sign-flip|shift, parameters: [...]}` | known exact invariances | NLL invariant under the transformation at random points (metamorphic, §7.3 label swap) |
| `degenerate_directions` | list of `{parameters: [...], kind: exact|approximate}` | known flat directions | Hessian at the MLE has a (near-)zero eigenvalue along the span; R7's identifiability scan is told where to look |

A field that is absent means "not declared" (distinct from `false`). Undeclared properties are not checked and are
reported as ledger items `result: not-checked` by the consumer that needs them (D11).

**D10 Domain and sentinels.** Existing models return `1e300`, `NEG = -1e300` or `INVALID = inf` outside their domain.
The executable contract is: outside the declared domain `nll` returns `math.inf`; NaN is never returned (an adapter
maps NaN to a raised `ModelEvaluationError`, never to a number). Adapters convert `1e300`/`NEG` to `inf`. This
matters for §3.7 expected-yield positivity (a non-positive total yield is `failed` unless a declared bound excludes
the point) and for optimizers that would treat 1e300 as a finite value.

**D11 Opaque mode.** `mode: "opaque"` with `nll.implementation.kind ∈ {plugin, opaque}` accepts a model given only as
a callable plus its parameter table. Available: NLL evaluation, numerical derivatives, finiteness at the evaluated
points, bounds. Unavailable, and recorded by the consuming tool as ledger items (`source: "model-spec:opaque"`):

| Ledger `name` [Proposal] | `result` | `action` |
|---|---|---|
| `model-analytic-gradient` | `not-checked` | `declared` |
| `model-constant-terms` (ΔNLL comparison with another implementation) | `not-checked` | `declared` |
| `model-properties` (each undeclared or uncheckable property) | `not-checked` | `declared` |
| `model-data-hash` (when the caller cannot expose the data blocks) | `not-checked` | `declared` |
| `model-generator` (no generator: toys and coverage unavailable) | `not-checked` | `declared` |

Under the §3.8 gate rules a `declared` item blocks (`unresolved`) until a justification and a hep-review approval are
attached; that is the "price" of §5 ("some checks are unavailable, which is recorded in the ledger"). The item names
and the source string depend on R6a's ledger design and must be aligned with it (**Q4**). Plug-ins and user NLLs also
fall under R8 (`component-unclosed` or `user-supplied` label until closure); R1 only records `implementation.kind` so
R8 can apply its rule.

**D12 Implementation reference.** `nll.implementation = {kind, ref, version?}`:

- `builtin`: a family evaluated by the generic builder of R1b from the declarative document alone (`binned-poisson`
  from card form; `gaussian-chi2` from `y`, `cov` and a declared prediction family);
- `adapter`: an existing tool model, `ref` = adapter id (§6);
- `plugin`: user code loaded only with `--allow-plugin` (existing rule), `ref` = `path:function`;
- `opaque`: a callable passed through the Python API, `ref` = free text.

`nll.family` ∈ `binned-poisson`, `binned-poisson-bb` (Barlow–Beeston), `gaussian-chi2`, `unbinned-extended`,
`unbinned`, `deviance-mixed` (simcal), `user-supplied`. `nll.normalization = {method: analytic|quadrature|none,
rel_error_bound?}`; `quadrature` requires `rel_error_bound` (ε_int of R1); without it the R1 ΔNLL tolerance cannot be
computed and the rule `stats.model_normalization_error_missing` is `unresolved`.

**D13 The consistency test must have teeth.** If an adapter merely wraps a tool's function and the test compares the
wrapper with the same function, ΔNLL agrees trivially and the acceptance "≥3 existing models pass the consistency
tests" proves nothing. Therefore:

- each of the ≥3 acceptance models is compared between **two independent evaluation paths**: the tool's own NLL (via
  its adapter) and the generic `builtin` builder of R1b fed the same declarative document (or, for pyhf, the pyhf
  backend);
- each comparison carries a **negative control** that must fail the same tolerance: a perturbed model (one yield
  scaled by 1.01, a constraint width doubled, or an undeclared constant dropped in one path only);
- wrapper-only checks (plugin, opaque) are plumbing tests and do not count towards the ≥3.

**D14 Placement and dependencies.** `core/stats/model_spec.py` (owner hep-statistics; added to
`modules.stats.files` in `core/OWNERS.json`, to `HELPERS`, named in `core-stats-commands.md` rather than the
budget-limited guide). Standard library at import (lazy NumPy only in builders that need it), so `--help` of every
script keeps working without NumPy (A3.1). `tools/check_layering.py` allows `core` to import only `core`, so
`model_spec.py` does not import `contracts`: the caller validates the document (`contracts.validate`), and
`model_spec.py` consumes the validated dict and re-checks only the invariants it relies on (e.g. bounds order),
raising `ModelSpecError`.

## 4. Proposed schema diff (`contracts/schemas/statistical_model.json`)

Shown pretty-printed; the file is currently one compact JSON object and R1b keeps its existing layout. Unchanged
properties are elided with `…`.

```diff
 {"$comment": "Owner: hep-statistics. Since 2.2.0: a statistical model card, nested in a statistical-result as
-  likelihood.model_card (not an artifact type). …",
+  likelihood.model_card (not an artifact type). Since 3.N.0 also model-spec/1: the same document in spec form
+  (schema, parameters, nll, ensemble) for models without channels and samples, and optional executable fields in
+  either form. New fields and the spec form need contract_version >= 3.N.0 and required_capabilities
+  stats:model-spec; semantic rules in contracts.validate.check_model_spec.",
  "type": "object",
- "required": ["poi", "channels", "samples", "constraints", "ensemble"],
+ "anyOf": [
+  {"$comment": "card form (2.2.0)", "required": ["poi", "channels", "samples", "constraints", "ensemble"]},
+  {"$comment": "spec form (3.N.0)", "required": ["schema", "parameters", "nll", "ensemble"]}
+ ],
  "properties": {
+  "schema": {"const": "model-spec/1"},
+  "mode": {"type": "string", "enum": ["declared", "opaque"]},
   "poi": {"type": "string", "minLength": 1},
   "ensemble": {… unchanged …},
   "channels": {… unchanged …},
   "samples": {… unchanged …},
   "constraints": {"type": "array", "items": {"type": "object", "required": ["parameter", "kind", "aux_id", "form"],
    "properties": {"parameter": {"type": "string"}, "kind": {"type": "string", "enum": ["auxiliary-measurement", "prior"]},
     "aux_id": {"type": "string", "minLength": 1},
-    "form": {"type": "string", "enum": ["gaussian", "poisson", "lognormal"]},
+    "form": {"type": "string", "enum": ["gaussian", "poisson", "lognormal", "user-supplied"]},
     "width": {"type": "number", "exclusiveMinimum": 0}}}},
   "signal_contamination": {… unchanged …},
+  "parameters": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["name", "role", "init"],
+   "properties": {
+    "name": {"type": "string", "minLength": 1},
+    "role": {"type": "string", "enum": ["poi", "nuisance", "fixed"]},
+    "init": {"type": "number"},
+    "lower": {"type": "number"},
+    "upper": {"type": "number"},
+    "constraint": {"type": "string", "minLength": 1, "$comment": "aux_id of an entry of constraints"},
+    "unit": {"type": "string"},
+    "scale": {"type": "string", "enum": ["linear", "log"]}}}},
+  "nll": {"type": "object", "required": ["family", "implementation", "constants"],
+   "properties": {
+    "family": {"type": "string", "enum": ["binned-poisson", "binned-poisson-bb", "gaussian-chi2",
+                                          "unbinned-extended", "unbinned", "deviance-mixed", "user-supplied"]},
+    "implementation": {"type": "object", "required": ["kind", "ref"],
+     "properties": {"kind": {"type": "string", "enum": ["builtin", "adapter", "plugin", "opaque"]},
+                    "ref": {"type": "string", "minLength": 1}, "version": {"type": "string"}}},
+    "constants": {"type": "string", "enum": ["full", "theta-free-dropped", "saturated"]},
+    "dropped_terms": {"type": "array", "items": {"type": "string", "minLength": 1}},
+    "data_blocks": {"type": "array", "items": {"type": "string", "minLength": 1}},
+    "data_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
+    "provides": {"type": "object", "properties": {"gradient": {"type": "string", "enum": ["analytic", "numerical", "none"]},
+                                                  "hessian": {"type": "string", "enum": ["analytic", "numerical", "none"]}}},
+    "normalization": {"type": "object", "required": ["method"],
+     "properties": {"method": {"type": "string", "enum": ["analytic", "quadrature", "none"]},
+                    "rel_error_bound": {"type": "number", "exclusiveMinimum": 0}}},
+    "precision": {"const": "float64"}}},
+  "generator": {"type": "object", "required": ["provides"],
+   "properties": {"provides": {"type": "boolean"},
+    "kinds": {"type": "array", "minItems": 1, "items": {"type": "string",
+              "enum": ["conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in"]}},
+    "rng": {"type": "string", "enum": ["python-random", "numpy-pcg64"]}}},
+  "properties": {"type": "object", "properties": {
+    "extended": {"type": "boolean"},
+    "weighted_events": {"type": "boolean"},
+    "boundary_parameters": {"type": "array", "items": {"type": "string", "minLength": 1}},
+    "nll_finite_everywhere": {"type": "boolean"},
+    "symmetries": {"type": "array", "items": {"type": "object", "required": ["kind", "parameters"],
+     "properties": {"kind": {"type": "string", "enum": ["label-swap", "sign-flip", "shift"]},
+                    "parameters": {"type": "array", "minItems": 1, "items": {"type": "string"}}}}},
+    "degenerate_directions": {"type": "array", "items": {"type": "object", "required": ["parameters", "kind"],
+     "properties": {"parameters": {"type": "array", "minItems": 1, "items": {"type": "string"}},
+                    "kind": {"type": "string", "enum": ["exact", "approximate"]}}}}}},
+  "metadata": {"type": "object", "properties": {
+    "observable": {"type": "string"},
+    "binning": {"type": "object", "properties": {"edges": {"type": "array", "items": {"type": "number"}, "minItems": 2}}},
+    "units": {"type": "object", "additionalProperties": {"type": "string"}},
+    "status_labels": {"type": "array", "items": {"type": "string"}, "x-vocab": "artifact_statuses"},
+    "provenance": {"type": "object"}}}
  }}
```

Notes on the diff:

- Every keyword used is in `SUPPORTED_KEYWORDS` (`test_schema_keywords.py` stays green). The top-level `anyOf`
  reports only the first form's message on failure; R1b adds a semantic rule `stats.model_form` that names the
  missing fields of the closer form, so users get a useful message.
- The property named `properties` inside the schema's `properties` is legal (the container keys are names), and
  `test_schema_keywords.py` treats container keys as names. If R1b finds a tooling problem with it, the fallback name
  is `declared_properties`.
- `metadata.status_labels` uses the existing `x-vocab: artifact_statuses` mechanism, as `envelope.json` does.
- `poi` stays a string for the card form; several POIs are expressed only through `parameters`.

## 5. New validator rules (`contracts/validate.py`, R1b)

A new `check_model_spec(card, paradigm, rep, path, contract_version, required_capabilities)` is called after the
unchanged `check_model_card`, from `_stat_semantics` and from `model_card.py`'s `check()`. Codes (all new; none
collides with an existing `stats.model_*` code, checked by `rg 'stats\.model_' contracts/validate.py`):

| Code | Severity | Condition |
|---|---|---|
| `stats.model_spec_version` | error | a new field or the spec form in an artifact with `contract_version < MODEL_SPEC_FROM` |
| `stats.model_spec_capability_not_declared` | warning | new fields used without `stats:model-spec` in `required_capabilities` |
| `stats.model_form` | error | neither form's required set is complete (names the missing fields of the closer form) |
| `stats.model_parameter_duplicate` | error | two `parameters` rows with the same name |
| `stats.model_parameter_bounds` | error | `lower >= upper`, or `init` outside [lower, upper] |
| `stats.model_unknown_parameter` | error | a modifier, constraint, symmetry, degenerate direction or boundary parameter names a parameter missing from `parameters` (when `parameters` is given) |
| `stats.model_constraint_unknown` | error | `parameters[].constraint` is not an `aux_id` of `constraints` |
| `stats.model_constraint_parameter_mismatch` | error | the constraint referenced by a parameter names another `parameter` |
| `stats.model_fixed_constrained` | error | a `fixed` parameter has a constraint |
| `stats.model_poi_role` | error | card-form `poi` is not a `role: poi` row; or `parameters_of_interest` of the result differs from the `role: poi` set |
| `stats.model_boundary_unbounded` | error | a `boundary_parameters` entry has no bound on any side |
| `stats.model_user_constraint_not_executable` | error | a `user-supplied` constraint form with `implementation.kind` not in {plugin, opaque} |
| `stats.model_opaque_kind` | error | `mode: opaque` with `implementation.kind` in {builtin, adapter} |
| `stats.model_dropped_terms_missing` | unresolved | `constants` is not `full` and `dropped_terms` is absent or empty |
| `stats.model_normalization_error_missing` | unresolved | `normalization.method: quadrature` without `rel_error_bound` |
| `stats.model_data_hash_missing` | unresolved | spec form without `nll.data_sha256` in a result submitted to the publication gate |

The existing gate requirement "backend plus model_ref or model_sha256" is unchanged. Existing codes keep their
severities and messages.

## 6. Adapters (R1b deliverable "adapters for the covariance_fit models, template_fit, pyhf workspaces, the unbinned adapter and plugins")

| Adapter id | Wraps | Parameters introduced | NLL conversion | Constants | Generator | Notes |
|---|---|---|---|---|---|---|
| `likelihood-limits-shape` | `likelihood_limits._ShapeModel.nll(mu, th, ns, aux)` | `mu` (poi, lower 0), `th[k]` named from the input's nuisances | already −ln L | `theta-free-dropped` (ln n!, Gaussian normalizations) | `shape_toy_generator`, all four kinds, `python-random` | `mc_stat` γ profiled inside nll: declared in `dropped_terms` as "MC-stat factors profiled"; `INVALID` → inf |
| `covariance-fit` | `covariance_fit.fit`/`fit_datasets` `m2ll` for families `constant`, `line`, `exponential-normalized`, (smoothly-)broken-power-law, `plugin` | positional θ named `p0…` unless the family defines names | χ²/2 | `theta-free-dropped` (ln det C, ln 2π), except multiplicative `model` mode with `logdet` (declared) | multivariate normal from `cov`, `numpy-pcg64` (new: `break_scan` draws from a sequential rng, so its stream is not reused) | `tabulated-grid` goes through `_grid_one`, a separate path: adapted later or refused |
| `template-fit` | `template_fit._ll_naive`, `_ll_bb`, `_ll_w` | yields `y_j` (lower 0), wbb nuisances | −(+ln L) | `theta-free-dropped` (ln n!, ln w!, saturated w ln w) | Poisson data and MC templates as `statistical_toys.template_bb` | `NEG` → inf; the 1e-9 clamp in `_fit_yields_full` is an optimizer detail, not a bound |
| `pyhf-workspace` | a pyhf workspace (directly, or a card through `model_card.to_pyhf`) | pyhf parameter names | `twice_nll / 2` | pyhf convention (includes the Poisson and Gaussian constants) → declared `full` or by pyhf's own definition, checked at R1b | pyhf sampling via `model.make_pdf(...).sample` with an explicit numpy backend in float64 | optional dependency; tests skip without pyhf; JAX backend refused unless float64 is set explicitly |
| `unbinned-gauss-exp` | `adapters/unbinned-fit/assets/unbinned_fit.nll(theta, x, lo, hi)` | `n_sig n_bkg mu sigma slope`, bounds from `_bounds` | already −ln L (extended) | `theta-free-dropped` (ln N!) | `unbinned_fit.generate`, `numpy-pcg64` | normalization `analytic` (erf, expm1), so the ε_int term of R1 is 0 |
| `plugin` | `covariance_fit` plugins `fn(theta, x)`, `tail_extrapolation` plugins `bin_integral(theta, lo, hi)` + `START` | from the plugin spec (`n_params`) | as for the host | host convention | host generator | `mode: opaque` unless the plugin declares more; still needs `--allow-plugin`; profile `theory:cr-positron-phenomenology` is reached only through this adapter (no change to the profile) |

Deliberately not adapted in R1b: `core/simcal/likelihood.py` (R3a owns its connection to the engine) and
`propagation_fit.py` models (DOM-4/R3b). Both already fit the interface (simcal has an analytic gradient and a named
layout; `propagation_fit` has named parameters) and are listed so R3 can reuse the adapter pattern.

## 7. Executable interface (R1b, `core/stats/model_spec.py`)

```python
class ModelSpecError(ValueError): ...           # invalid document or binding (exit 2 in CLIs)
class ModelEvaluationError(RuntimeError): ...   # NaN or an exception inside the NLL

@dataclass(frozen=True)
class Parameter:
    name: str; role: str; init: float; lower: float | None; upper: float | None
    constraint: str | None; scale: str = "linear"

class ModelSpec:
    doc: dict                                    # the validated document (read-only)
    parameters: tuple[Parameter, ...]            # order = order of theta
    def nll(self, theta, data=None) -> float     # -ln L, float64; inf outside the domain; never NaN
    def gradient(self, theta, data=None) -> list[float] | None   # None unless provides.gradient == "analytic"
    def hessian(self, theta, data=None) -> list[list[float]] | None
    def magnitude(self, theta, data=None) -> float | None        # M of the R1 tolerance (sum of |term magnitudes|)
    def toy_generator(self, kind, theta, aux_obs=None): ...      # -> generate(rng, index), D8
    data: Mapping[str, Sequence[float]]           # the data blocks; data_sha256() recomputes D7
    def data_sha256(self) -> str
    def ledger_items(self) -> list[dict]          # the D11 items for what this model cannot provide

def from_document(doc: dict, *, allow_plugin: bool = False, base_dir=None, data=None) -> ModelSpec
def from_callable(nll, parameters, *, generator=None, properties=None) -> ModelSpec   # opaque mode
```

- `theta` is a sequence in parameter order or a mapping by name; both are accepted, mappings must name every
  non-fixed parameter.
- `magnitude(θ)` is required for every model used in the R1 consistency test: R1 defines M from the intermediate
  magnitudes of each term (e.g. Σ(|n ln ν| + ν)), not from the combined value. Opaque models return `None`, and the
  consistency comparison is then unavailable (ledger item `model-constant-terms`).
- `data` passed to `nll` evaluates the same model on other data (toys); its blocks must have the declared shapes.

## 8. Acceptance tests that R1b must provide (making §4 R1 testable)

All tolerances are registered before the tests run; none may be relaxed (A2 point 7).

1. **ΔNLL agreement** (`tests/core/test_model_spec_consistency.py`): for each acceptance model and ≥ 20 fixed
   parameter points (the MLE, ±1σ and ±3σ along each parameter, and 5 points drawn inside the bounds with a fixed
   seed), with θ_ref the first point:
   |ΔNLL_new − ΔNLL_old| ≤ 1e-8 + 1e-12·M, M = the largest of `magnitude()` of the two implementations at θ and at θ_ref
   (ΔNLL involves both points); plus, for numerically normalized models, 2·(N_events + max(Λ(θ), Λ(θ_ref)))·(ε_int,new + ε_int,old).
   All evaluations float64 (asserted). The statistical floor ΔNLL ≪ 0.5 is asserted as tolerance ≤ 0.005 [Proposal].
2. **Negative control** for each model (D13): the perturbed model must exceed the tolerance at ≥ 1 point.
3. **MLE and intervals**: MLE components agree within relative 1e-4 or 0.01σ (whichever is larger) [Proposal, the
   examples of R1]; profile-interval endpoints within 0.01σ.
4. **Toy CLs agreement** (only for models with a CLs path in both implementations, i.e. `likelihood-limits-shape` vs
   `pyhf-workspace`): |ΔCLs| ≤ z_{1−α/(2m)}·σ_comb with σ²_CLs/CLs² ≈ σ²(p_{s+b})/p²_{s+b} + σ²(p_b)/(1−p_b)²,
   independent s+b and b ensembles, α = 0.05, m and toy counts pre-registered so that
   (z_{1−α/(2m)} + z_{0.8})·σ_comb ≤ 0.1·CLs [Proposal]; at m = 20, CLs = 0.05, CLb = 0.5 this is about 1.2×10⁵ toys
   per ensemble per implementation. This is job-class work (A9.3/A9.6): R1b pre-registers it and runs it as a Slurm
   study; the committed test is a small-tier smoke version.
5. **Property declarations match** (§4 R1, D9): Hypothesis tests per declared property; a deliberately mis-declared
   copy (e.g. `extended: true` on a non-extended model, a wrong symmetry) must be caught.
6. **Schema compatibility**: every committed card under `tests/` and `examples/` and every card built in the existing
   tests validates with the same findings before and after (old-outcome test, as `T08Migration` does for the result);
   an old-contract artifact with new fields gets `stats.model_spec_version`; each new code of §5 has one positive and
   one negative test.
7. **Opaque mode**: a callable-only model evaluates, refuses toys, and returns the D11 ledger items.
8. **Four-part set (§7.1)** for the executable layer: oracle (closed-form single-bin Poisson and a 2-point Gaussian
   χ²), coverage (via R2, not R1b), negative benchmarks (refusals above), label/ledger propagation (D11 items reach the
   result through `result_artifact.py` once R6b exists; until then a deferred test listed for T1/R6b).

**Proposed acceptance models (≥ 3, without optional dependencies):** `likelihood-limits-shape` against the `builtin`
`binned-poisson` builder from the same card; `template-fit` (naive and BB) against `builtin` `binned-poisson` /
`binned-poisson-bb`; `covariance-fit` (`line` and `broken-power-law`) against `builtin` `gaussian-chi2`. Additional,
skipped without the dependency: `pyhf-workspace` against `likelihood-limits-shape` (extends the existing
`backend_comparison.py` check, whose pointwise tolerance 1e-9 + 1e-9·|ΔNLL| is tighter than R1's in the absolute
term); `unbinned-gauss-exp` against a `builtin` unbinned builder. **Q5**.

## 9. What R2 needs from this design (making R2 testable)

- `toy_ensemble.run_model(spec: EnsembleSpec, model: ModelSpec, theta, evaluate, aux_obs=None)` [R2]: builds
  `generate = model.toy_generator(spec.kind, theta, aux_obs)` and an RNG of the declared type from
  `toy_seed(spec.seed, index)`, then runs exactly the existing loop. `EnsembleSpec`, `record()`, `merge()`,
  `coverage()` and `coverage_gate()` are unchanged, so failure accounting, Clopper–Pearson intervals, ensemble labels
  and partition/merge behavior are kept (R2 correctness conditions).
- Ensemble consistency: if the model document declares `ensemble` and `spec.kind` differs, `run_model` raises
  `EnsembleError` (the §3.5 consistency check; R6 later records it as `fail`).
- `toy_ensemble.py` stays standard library only: it imports `core.stats.model_spec` (stdlib) lazily and creates a
  NumPy generator only when the model declares `numpy-pcg64`.
- **Bit-identity candidates** (same seed, same `EnsembleSpec`): only tools whose toys are already drawn per index
  from `toy_seed` can be reproduced bit for bit: `examples/stats-benchmarks/coverage-grid/run.py` `profile_coverage`
  (plug-in), `likelihood_limits.shape_toy_generator` (all four kinds) and `unfolding_diagnostics.outer_coverage`
  (plug-in); `propagation_fit.run_toys` (numpy) is a fourth, but heavy. `statistical_toys.py`,
  `likelihood_limits.profile_fc/profile_cls`, `template_fit.bb_toys`, `covariance_fit.break_scan` and
  `examples/multi-era-fit` draw from one sequential RNG; reproducing them through the harness can only be the
  independent-seed comparison, or would change their output (A4 #8). **Q6**.

## 10. Applicability conditions and ledger items introduced by R1

R1 adds no applicability condition of its own (§3.5 conditions belong to methods, R6). It defines the model facts the
R6 checker reads: `properties.boundary_parameters` (→ `regular-mle`, Davies), `degenerate_directions` (→ R7
identifiability), `generator.kinds` and `ensemble` (→ ensemble consistency), `nll.normalization` (→ tolerance), and the
D11 ledger items for opaque models.

## 11. Compatibility, ownership and coordination

- Owner of `statistical_model.json` and of the stats section of `validate.py`: hep-statistics. Changing the schema,
  adding a capability and bumping the contracts version are A4 #3 (this confirmation). No file of another skill, no
  `core/status.py`, `core/blinding`, `core/provider` or `contracts/vocab/core.json` change is needed by R1b.
- `adapters/pyhf-combine/assets/model_card.py` (hep-statistics adapter) gets one guard: a spec-form document without
  `channels` is `CardRefused` (exit 2, existing convention), not a `KeyError`.
- Profile `theory:cr-positron-phenomenology` and in-v1 capability `positron-flux-source-term-fits`: untouched; the
  `plugin` adapter only wraps `covariance_fit`'s existing plugin call.
- No default behavior or output format of an existing tool changes in R1b; outputs change only when a tool opts in to
  `model_spec` (R2, R9 and later packages).
- CHANGELOG (Unreleased) and VALIDATION entries, `docs/capability-matrix.md` row for the model specification
  (status `tested` after R1b), `core/OWNERS.json` `modules.stats.files`, `HELPERS`, `core-stats-commands.md` section:
  R1b, per A3.1.

## 12. Open questions for the user

- **Q1 Two forms (D2).** Accept the top-level `anyOf` (card form unchanged; new spec form requiring `schema`,
  `parameters`, `nll`, `ensemble`) instead of "every new field optional" with placeholder channels for non-binned
  models? *Recommendation: yes.*
- **Q2 Versions (D4).** Contracts minor bump with `MODEL_SPEC_FROM` and the capability `stats:model-spec`; and is a
  `CORE_VERSION` minor bump (2.2.0 → 2.3.0) wanted for the new `core/stats/model_spec.py`? *Recommendation: contracts
  minor + capability: yes; `CORE_VERSION`: follow hep-computing's convention (bump if adding a core module counts as
  a minor change there).*
- **Q3 Data hash (D7).** Float64-byte hash "model-data/1" in `core/stats/model_spec.py`, or should hep-computing host
  it in `core/canonical` (an A4 #2 coordination)? *Recommendation: `core/stats`, no cross-owner change.*
- **Q4 Opaque-model ledger items (D11).** Accept that the listed items are `not-checked`/`declared` and therefore
  keep an opaque-model result `unresolved` at the publication gate until justified and reviewed; names to be aligned
  with R6a. *Recommendation: yes; R6a confirms the names.*
- **Q5 Acceptance models (§8).** Accept `likelihood-limits-shape`, `template-fit` and `covariance-fit`, each against
  an independent `builtin` builder with a negative control, as the ≥ 3 models of the R1 acceptance (pyhf and
  unbinned as optional extras)? *Recommendation: yes.*
- **Q6 R2 bit-identity (§9).** Limit R2's bit-identical acceptance to the `toy_seed`-based tools (coverage-grid
  profile model, `shape_toy_generator`, unfolding outer coverage) and use only the independent-seed agreement for the
  sequential-RNG tools, rather than switching those tools to `toy_seed` (an output change, A4 #8)?
  *Recommendation: yes.*
- **Q7 NLL convention (D5).** −ln L with declared `constants` ∈ {full, theta-free-dropped, saturated}.
  *Recommendation: yes; it matches `likelihood_limits` and `unbinned_fit` and needs only scale conversions elsewhere.*
- **Q8 Domain sentinel (D10).** `nll` returns `inf` outside the domain, adapters map the existing `1e300`/`NEG`
  sentinels to `inf`, NaN raises. *Recommendation: yes (inside the adapters only; the tools themselves are unchanged).*
