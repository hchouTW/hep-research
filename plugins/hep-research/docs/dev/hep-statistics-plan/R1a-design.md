# R1a design: the shared model specification (`model-spec/1`, next version of `statistical_model.json`)

- Status: design for the user's confirmation (A6.1: a design-only package is done when the user confirms it). R1a
  changes nothing in `contracts/schemas/`, `contracts/*.py`, `core/` or any script; the schema diff below is a
  proposal that R1b carries out after confirmation. Revision 2 (2026-12-07) handles the ten findings of the step-8
  review (list in the R1a record, "Independent review").
- Spec: task spec v10.16, Part B §3.3 and §4 R1, with the R1/R2 rules of §4 R2, the invariants of §2.3 (C7), the
  ensemble rule of §3.5, the ledger of §3.6, the guards of §3.7, the vocabularies of §3.8, §5 and §7.1–§7.4.
- Consumers of this design: R1b (schema, validator rules, executable layer, adapters), R2 (`toy_ensemble.py` accepts a
  model), R6a/R6b (ledger items for opaque models, ensemble-consistency check), R7b, R8 (user NLLs as an extension
  point), R9 (Python API), T1 (property and metamorphic tests).
- Aligned with the parallel R6a design (`R6a-design.md`, revision under review, read-only here): ledger `source`
  `model-spec`, `action: none` with `optional`, label `component-unclosed`, the toy record of the ensemble check, and
  the version-number rule (section 11). Remaining conflicts are questions in section 12.
- Base: FORK `1e951bbe3` (contracts 3.30.0, `CORE_VERSION` 2.2.0, plugin 0.77.0 plus empty Unreleased).
- Labels: decisions **D1…D14**; questions **Q1…Q11** (section 12: all decided by recommendation except Q9, open). Thresholds marked `[Proposal]` are
  overridable defaults in the sense of §3.8.

## 1. What exists today (verified at FORK; details in the R1a record)

| Item | Repository state | Consequence for the design |
|---|---|---|
| `contracts/schemas/statistical_model.json` | Model card, owner hep-statistics, since contracts 2.2.0. Required: `poi` (one string), `ensemble` (4 kinds), `channels` (`name`, `role`, `observed`), `samples` (`name`, `channel`, `yields`, `modifiers` of type `poi` / `free-normalization` / `constrained-normalization`), `constraints` (`parameter`, `kind` auxiliary-measurement/prior, `aux_id`, `form` gaussian/poisson/lognormal, `width`). Optional `signal_contamination`. **No `additionalProperties: false` anywhere**, so unknown fields are accepted and ignored today. | New optional fields would already pass the current schema silently; the new rules must therefore be version-gated and the new fields made visible to old readers through a capability (D4). |
| Where the card lives | Not an artifact type. Nested as `extension.likelihood.model_card` of a statistical-result through the overlay `ext_statistical_result_v2_2.json` (`$ref`), applied to contract ≥ 2.2.0. The same `likelihood` object has `backend`, `backend_version`, `model_ref`, `model_sha256` (64 hex, `stats.model_sha256_malformed`; publication-gate rule `gate.model_provenance_missing` (`validate.py` ~2806) requires backend plus model_ref or model_sha256). The result's `parameters_of_interest` is an array (several POIs allowed). | The model-spec must not reuse the name `likelihood` inside the card (it would read `likelihood.model_card.likelihood`); the NLL block is called `nll` (D3). |
| Semantic rules | `contracts/validate.py` `check_model_card` (alias `_model_card_rules`), ~line 2639: `stats.duplicate_auxiliary`, `stats.prior_in_frequentist_model`, `stats.model_unknown_channel`, `stats.model_unconstrained_parameter`, `stats.model_poi_mismatch` (every `poi` modifier must name the card's single `poi`), `stats.contamination_not_in_model`, unresolved `stats.contamination_not_modeled`. Called from `_stat_semantics` and directly by `adapters/pyhf-combine/assets/model_card.py`. | All kept unchanged (§3.3 "old validator rules are unchanged"); new rules are added in a separate function. `stats.model_poi_mismatch` limits several POIs to documents without `samples` (D6). |
| Schema engine and shape errors | `contracts/schema.py` implements only `$ref anyOf oneOf not type const enum minLength pattern minimum exclusiveMinimum maximum exclusiveMaximum x-vocab required properties additionalProperties minItems maxItems items`; `tests/contracts/test_schema_keywords.py` fails on any other keyword. `validate.py:101` `SHAPE_ERRORS = {"schema.type", "schema.any_of"}`: when either occurs, `validate_artifact` skips every semantic rule (`_stat_semantics`, ~:2968). `anyOf` reports only the first form's first error. | A top-level `anyOf` in the card would turn a missing field into `schema.any_of` and silence all statistics findings. Form-dependent requirements are therefore Python rules that keep the existing `schema.required` code and paths (D2). |
| Users of the schema | `model_card.py` (card → pyhf workspace; refuses non-Gaussian constraint forms; hard-codes POI bounds [−10, 50] and free normalizations [0, 50]); `_stat_semantics`; tests `tests/adapters/test_sr_cr_model_card.py` (asserts `schema.required` for a card without `ensemble`, :150), `tests/contracts/test_statistical_semantics.py` (`ReviewFindings`), `test_pyhf_adapter_statuses.py`, `test_adapter_missing_dependency.py`, `test_cli_robustness.py`. The `model-card/v1` cross-artifact suite was removed in 0.28.0. | Adapters must refuse model-spec forms they cannot map (`model_card.py` would otherwise `KeyError` on a document without `channels`). |
| Existing executable models | No common abstraction. Objective conventions differ: −2 ln L / χ² (`covariance_fit.py`, `core/simcal/likelihood.py` deviance), −ln L (`likelihood_limits._ShapeModel.nll`, `unbinned_fit.nll`, `tail_extrapolation._fit`, `propagation_fit` `0.5·|r|²`), +ln L (`template_fit._ll_naive`, `_ll_bb`, `_ll_w`). `ln n!` is never included; Gaussian constraints drop `ln(σ√2π)`; `core/simcal` uses the saturated deviance; `likelihood_limits._nll_saturated` exists for GoF. Only `core/simcal/likelihood.py` has an analytic gradient (`score_fisher`). All are float64 in practice, none declares it. Out-of-domain sentinels: `1e300` (`unbinned_fit.nll` :90, `tail_extrapolation._fit`), `NEG = -1e300` on +ln L (`template_fit`), `INVALID = inf` (`likelihood_limits`). Parameters are positional everywhere except `core/simcal` (`Layout`) and `propagation_fit` (named `params`). `likelihood_limits` interpolates normalization nuisances with HistFactory code0/code1/code4 and shapes with code0/code4p (:62-66, `_interp_norm` :743), and profiles `mc_stat` γ factors inside `nll`. `covariance_fit` broken power laws call `core.stats.broken_power_law` (:150). | One sign and scale convention (D5), declared constants, `inf` outside the domain (D10); adapters convert. The consistency test needs prediction code independent of the tools' (D13). |
| Toy harness | `core/stats/toy_ensemble.py` (stdlib only): `EnsembleSpec(kind, seed, n_toys, task_id, n_tasks, failure_policy, timeout_s, max_attempts=0, notes)`; `run(spec, generate, evaluate)` builds `random.Random(toy_seed(seed, i))` itself (:119) and calls `generate(rng, index)`; `record()` writes the caller's `kind`. Per-index `toy_seed` users: `likelihood_limits.shape_toy_generator` (all four kinds, `random.Random`), `examples/stats-benchmarks/coverage-grid/run.py` `profile_coverage` (plug-in, `random.Random`), `unfolding_diagnostics.outer_coverage` (plug-in), `propagation_fit.run_toys` and `modulation_series_fit.py` closures and toys (:1474, :2007, :2639; both `numpy.random.default_rng(toy_seed(seed, i))`, own loops). Sequential single-RNG tools (no `toy_seed`): `statistical_toys.py`, `likelihood_limits.profile_fc/profile_cls`, `_toy_cls` (per-toy seeds from `random.Random(seed).getrandbits(63)`), `template_fit.bb_toys`, `covariance_fit.break_scan`, `examples/multi-era-fit`. | Generator interface keeps `generate(rng, index)` (D8); a NumPy RNG needs an additive change to `run()` (R2). Bit-identity is achievable only for per-index `toy_seed` tools that get an adapter (section 9, Q6). |
| Hashing | `core/canonical/encoding.py` `canonical_sha256` (hep-computing; canonical/1 refuses binary floats in the hash scope); `result_artifact.py` writes `model_sha256 = sha256(model file bytes)`. No data hash of a model's inputs exists. | A data hash with its own byte definition is needed (D7). |
| Versions | `CONTRACTS_VERSION` 3.30.0, `KNOWN_CAPABILITIES` contains `stats:result-semantics`; `CORE_VERSION` 2.2.0. Gating pattern: `*_FROM` constants plus `_at_least(contract_version, …)`. Sidecar documents identify themselves with `"schema": "<name>/1"` (`source-density/1`, `detector-task/1`). | Contracts minor bump with a `MODEL_SPEC_FROM` constant and a new capability (D4); standalone documents carry `"schema": "model-spec/1"`. |

## 2. Design overview

The model specification has two layers:

1. **The declarative document** (JSON; the next version of `statistical_model.json`): what the model is — parameters,
   constraints, likelihood family, constant-term convention, property declarations, metadata, a data hash and a
   reference to the executable implementation. It is validated by `contracts/schema.py` plus Python rules, can be
   nested in a statistical-result exactly as the card is today, and can stand alone as the input of a tool.
2. **The executable binding** (Python; R1b, `core/stats/model_spec.py`): a `ModelSpec` object built from a validated
   document plus the implementation it names. It exposes `nll`, optional `gradient`/`hessian`, `magnitude` (for the
   R1 tolerance), `toy_generator` and the data. Inference engines and `toy_ensemble.py` consume only this object (G1).

A callable cannot live in JSON; the document names it (`nll.implementation`) and pins the data it is evaluated on
(`nll.data_sha256`). This is the "callable plus a hash of the input data" of §3.3.

## 3. Decisions

**D1 Extend, do not fork.** The new fields go into `contracts/schemas/statistical_model.json` itself, not into a new
schema file; the existing card is one form of the same document. (An overlay file in the style of
`ext_statistical_result_v2_2.json` was considered: the card is reached only through `$ref`, so an overlay would need a
second `$ref` path in the result overlays and in `model_card.py`, for no gain, since D2 and D4 preserve every existing
outcome.)

**D2 Two forms, selected in Python by `schema`.** Today all of `poi`, `channels`, `samples`, `constraints`, `ensemble`
are required, which only binned counting models can fill: a χ² fit to published points with covariance, an unbinned
fit or a plug-in model has no `channels`/`samples`. Making every new field optional (literal §3.3) would force such
models to invent placeholder channels. So the document has two forms:

- **card form** (no `schema` key): `poi`, `channels`, `samples`, `constraints`, `ensemble` required, as today;
  optionally enriched with the new fields;
- **spec form** (`"schema": "model-spec/1"`): `parameters` and `nll` required; `ensemble` required when
  `generator.provides` is true; `poi`, `channels`, `samples`, `constraints` optional (with `samples` present, `poi` and
  `channels` are required, so `check_model_card` keeps its meaning).

The form is **not** selected by a schema `anyOf` (revision 1): `schema.any_of` is a shape error, so it would skip every
semantic rule and replace today's `schema.required` findings (the step-8 reviewer reproduced the failure of
`test_sr_cr_model_card.py:150` and the loss of six findings for a card without `constraints`). Instead:

- the schema's top-level `required` is **removed** (keeping only `"required": ["ensemble"]` would not fit the spec
  form, where `ensemble` is needed only for toys) and both requirement sets move to a Python rule
  `check_model_form(card, rep, path)` in `validate.py`;
- `check_model_form` reports each missing field with **the existing code `schema.required`, the existing path
  `<card path>.<field>` and the existing message** `missing required field '<field>'`, so every current finding is
  reproduced exactly (same code, path, severity and message; only its origin moves from the schema walker to Python);
- it runs where the schema check ran: in `validate_artifact` right after the `ext_statistical_result_v2_2.json` overlay
  (before the `SHAPE_ERRORS` test, which it does not affect because `schema.required` is not a shape error), and in
  `model_card.py`'s `check()` right after `validate(card, "statistical_model.json")`;
- `schema.required` for a nested card is emitted for every contract ≥ 2.2.0 exactly as now (the old outcome), and the
  spec-form branch only from `MODEL_SPEC_FROM` (D4).

This is a deliberate refinement of §3.3's "all new fields are optional": they are optional for the card form; the spec
form, which did not exist, requires its own core. **Q1**.

**D3 Field names avoid existing meanings.** `nll` (not `likelihood`, which is the enclosing object in the result),
`parameters` (an array of objects; the result's `parameters_of_interest` stays the list of POI names),
`properties` (property declarations; not `assumptions`, which §3.6 reserves for string arrays elsewhere, and not
`assumption_ledger`, which belongs to the result), `metadata.status_labels` (values of `artifact_statuses`, never a
new label), `metadata.provenance`.

**D4 Version gating and old readers.** The schema file is not per-version, so new constructs become schema-valid for
every contract version. To keep "every 3.30 artifact keeps its outcome":

- contracts **minor bump** (written `3.N.0`; R1b and R6b each take the next free minor version when they integrate,
  the rule R6a states for itself; section 11) with `MODEL_SPEC_FROM = "3.N.0"` in `validate.py`;
- new capability **`stats:model-spec`** in `KNOWN_CAPABILITIES`; a statistical-result whose card uses the spec form or
  any new field must list it in `required_capabilities`, so a 3.30 reader refuses the artifact instead of silently
  ignoring the fields (warning `stats.model_spec_capability_not_declared`, mirroring `stats.capability_not_declared`);
- a card in an artifact with `contract_version < MODEL_SPEC_FROM` that uses the spec form or a new field is an error
  `stats.model_spec_version` (also with `--strict`: strict applies newer rules to old artifacts, it does not legalize
  new fields in them). Known false positive: an existing card that happens to carry an unknown key with the same name
  as a new field (for example `metadata`) would turn from valid into an error. The risk is low: no committed card under
  `tests/`, `examples/`, `skills/` or `adapters/` has such a key (searched at FORK), and the schema never promised
  meaning for unknown keys. R1b's old-outcome test (§8.6) re-checks all committed cards;
- standalone model-spec documents (tool inputs, R2) carry `"schema": "model-spec/1"`; they have no contract_version,
  so all model-spec rules apply to them;
- `CORE_VERSION`: R1b adds `core/stats/model_spec.py`; R6a plans `CORE_VERSION` 2.3.0 under the same next-free rule.
  Whether a new core module needs a bump follows hep-computing's convention; **Q2**.

These are A4 #3 changes (schema, capability, contracts version), which is why this design needs confirmation.

**D5 One NLL convention.** `ModelSpec.nll(θ)` returns **−ln L** (not −2 ln L, not +ln L) as a Python float in float64.
Adapters convert (`covariance_fit` χ² → χ²/2; `template_fit` +ln L → −ln L; simcal deviance → deviance/2). Constant
terms are declared:

- `nll.constants`: `"full"` (every normalization constant, including ln n! and ln(σ√2π)), `"theta-free-dropped"`
  (terms that do not depend on θ omitted; the existing practice of every core model), or `"saturated"` (NLL relative
  to the saturated model, e.g. Σ[ν − n + n ln(n/ν)]);
- `nll.dropped_terms`: a free-text list of what is omitted (e.g. `["ln n!", "ln(sigma sqrt(2 pi)) of Gaussian
  constraints"]`), required unless `constants` is `"full"`.

Why it matters, stated correctly (revision 1 was wrong here): at fixed data every θ-free term, including ln n!,
cancels in ΔNLL(θ) = NLL(θ) − NLL(θ_ref), so the R1 ΔNLL comparison can neither use nor verify `constants`. The
declaration matters only when NLL values on **different data** are compared: goodness of fit, saturated-model
statistics, and any comparison of NLL values across toys. It is verified by the cross-dataset test of §8.1b.

**D6 Parameters and constraints have one home each.** Each parameter row is
`{name, role, init, lower?, upper?, constraint?, unit?, scale?}` with `role ∈ {poi, nuisance, fixed}`:

- bounds: `lower`/`upper` numbers, absent = unbounded on that side (JSON has no infinities); `init` must lie inside;
- `constraint`: the `aux_id` of an entry of the existing `constraints` array. Constraint terms stay in `constraints`
  only, so `stats.duplicate_auxiliary` (one auxiliary measurement enters once, C7) keeps working unchanged; a
  parameter cannot carry a second, inline constraint;
- the `constraints[].form` enum gains `"user-supplied"` (§3.3); a user-supplied form requires
  `nll.implementation.kind ∈ {plugin, opaque}` and `model_card.py` keeps refusing every non-Gaussian form;
- a nuisance without `constraint` is a free nuisance (as `free-normalization` today); a `fixed` parameter may not have
  a constraint; a constraint of `kind: prior` in a frequentist result remains `stats.prior_in_frequentist_model`;
- **POIs**: a document **with `samples`** has exactly one `role: poi` row, equal to `poi` (the unchanged
  `check_model_card` requires every `poi` modifier to name the single `poi`; two `poi` modifiers, or a `poi` modifier
  in a document without `poi`, raise `stats.model_poi_mismatch`, as the reviewer reproduced). Several `role: poi`
  rows are allowed only in spec-form documents **without `samples`** (e.g. a χ² fit with two POIs). Extending the card's
  modifiers to several POIs would change `check_model_card` and is out of scope (stated gap). The result's
  `parameters_of_interest` must equal the set of `role: poi` names when `parameters` is given;
- `scale` (`linear` / `log`) is a hint to optimizers (as in `propagation_fit` and `covariance_fit` grid mode), not a
  reparametrization of the NLL.

The order of `parameters` is the order of θ in every positional call of the executable layer.

**D7 Data hash.** `nll.data_sha256` is SHA-256 over a defined byte stream "model-data/1": for each data block in
sorted name order, the canonical JSON header `{"name": …, "dtype": "<f8", "shape": [...]}` followed by the block's
values as little-endian IEEE-754 float64. Reasons: the NLL consumes float64, so the hash pins exactly what is
evaluated; it does not depend on number spelling (`3` vs `3.0`); canonical/1 refuses binary floats in its hash scope,
so `canonical_sha256` cannot be used unchanged. Data blocks are model-specific (`observed`, `aux`, `x`, `y`, `cov`,
`weights`, …) and listed in `nll.data_blocks`. `likelihood.model_sha256` keeps its meaning (hash of the model file).
**Q3**.

**D8 Generator interface: the existing harness interface, with a toy record for the ensemble check.**
`ModelSpec.toy_generator(kind, theta, aux_obs=None)` returns `generate(rng, index)` as `toy_ensemble.run` expects, for
the four kinds of `toy_ensemble.ENSEMBLES`, with the semantics of `likelihood_limits.shape_toy_generator`:

- `conditional-fluctuated-aux`: nuisances at the conditional fit given θ_POI on the observed data, auxiliary data
  redrawn; `conditional-fixed-aux`: same, auxiliary data fixed at observed; `unconditional-prior`: nuisances drawn from
  their constraint terms read as priors, auxiliary data fixed; `plug-in`: θ fixed at the supplied point.
- The conditional fit is done by the model's engine (the adapter uses the tool's own `cond`, the builtin its own fit),
  never re-implemented in the harness.
- **Return type, coordinated with R6a** (its ensemble-consistency check inspects the toys, because comparing the
  caller's `kind` label with the card's `ensemble` label is circular): a model-spec generator returns a
  `Toy(main, aux, theta_gen)` named tuple — the main data, the auxiliary observables of this toy, and the full
  parameter point it was generated at. `run()` passes the value unchanged to `evaluate`; R6b's checker reads `aux` and
  `theta_gen`. Existing callers' generators keep returning plain data and get `result: not-checked` from the check
  (R6a's rule for user generators). This is one contract for R1b, R2 and R6b; R6a's change to `toy_ensemble.py`
  ("generate returns auxiliary observables and generation point") is realized by this type, not by a second one.
- `generator.rng` declares the RNG the generator consumes: `"python-random"` (`random.Random`, what `run()` builds
  today) or `"numpy-pcg64"` (`numpy.random.default_rng`, as `propagation_fit` and `modulation_series_fit` seed from
  `toy_seed`). **`run()` builds `random.Random` itself (:119), so `numpy-pcg64` needs an additive change to `run()` in
  R2**: an optional `rng_factory(seed) -> rng` argument, default `random.Random`, so every existing caller is
  unchanged.
- `generator.kinds`: the subset of kinds the model supports; asking for another kind is `EnsembleError`.
- Adapters wrap the tool's existing generator function, never re-implement it, so the same seed consumes the same
  stream (bit-identity of R2).
- A model with `generator.provides: false` (e.g. an opaque NLL) cannot run toys; R2 refuses it with a clear message.
- The label comparison of revision 1 (model `ensemble` vs `spec.kind`) stays only as a cheap refusal of two
  contradictory declarations in `run_model` (`EnsembleError`); it is not the §3.5 ensemble-consistency check, which is
  R6b's toy-signature check.

**D9 Property declarations are tri-state and testable.**

| Field | Type | Meaning | How R1b checks the declaration matches the model |
|---|---|---|---|
| `extended` | bool | NLL includes the total-yield Poisson term | scaling all expected yields by k changes ΔNLL by the Poisson term only (property test) |
| `weighted_events` | bool | the likelihood uses per-event or per-bin weights | true: perturbing one weight (or Σw² entry) changes the NLL at a fixed θ; false: the NLL does not depend on any weight block (unit weights give the same NLL as no weights) |
| `boundary_parameters` | list of names | parameters whose physical bound can be active at the MLE (e.g. μ ≥ 0, yields ≥ 0) | each named parameter has the bound; a fit with the true value at the bound stops there (§7.4 boundary class) |
| `nll_finite_everywhere` | bool | NLL finite at every point inside the bounds | Hypothesis sampling inside the bounds; when false the model must return `+inf` outside its domain (D10) |
| `symmetries` | list of `{kind: label-swap|sign-flip|shift, parameters: [...]}` | known exact invariances | NLL invariant under the transformation at random points (metamorphic, §7.3 label swap) |
| `degenerate_directions` | list of `{parameters: [...], kind: exact|approximate}` | known flat directions | Hessian at the MLE has a (near-)zero eigenvalue along the span; R7's identifiability scan is told where to look |

A field that is absent means "not declared" (distinct from `false`). Undeclared properties are not checked; a
consumer that needs one records a ledger item (D11).

**D10 Domain and sentinels.** Outside the declared domain `nll` returns `math.inf`; NaN is never returned (an adapter
maps NaN to a raised `ModelEvaluationError`). Adapters convert the existing sentinels: `1e300` (`unbinned_fit.nll`
:90, `tail_extrapolation._fit`), `NEG = -1e300` of +ln L (`template_fit`), and keep `INVALID = inf`
(`likelihood_limits`). The tools themselves are unchanged. This matters for §3.7 expected-yield positivity and for
optimizers that would treat 1e300 as a finite value.

**D11 Opaque mode, aligned with R6a.** `mode: "opaque"` with `nll.implementation.kind ∈ {plugin, opaque}` accepts a
model given only as a callable plus its parameter table. Available: NLL evaluation, numerical derivatives, finiteness
at evaluated points, bounds. Unavailable checks are recorded by the consuming tool as ledger items in R6a's format:
`source: "model-spec"` (exactly; R6a's `source` pattern allows no suffix), `result: "not-checked"`,
`action: "none"`, and `optional` per item:

| Ledger `name` [Proposal] | `optional` | Reason |
|---|---|---|
| `model-analytic-gradient` | true | no method's validity depends on an analytic gradient; numerical derivatives are used |
| `model-properties` (one item per undeclared property a consumer would have used) | true | a method that needs a property (e.g. boundary handling) has its own applicability condition, which fires on its own |
| `model-generator` (no generator) | true | a method that needs toys has its own `calibrate`/`route` condition, which makes the run `incomplete`; the model item would only duplicate it |
| `model-constant-terms` | true, **false when the tool reports a GoF, saturated or cross-dataset NLL statistic** | ΔNLL at fixed data does not depend on constants (D5); cross-dataset statistics do |
| `model-data-hash` (the caller cannot expose the data blocks) | false | provenance of the evaluated data; the gate requires a data hash for a spec-form result (§5) |

Non-optional items hold the gate (`gate.ledger_not_checked`, R6a §8). This is the "price" of §5 ("some checks are
unavailable, which is recorded in the ledger") without blocking checks that no method needs. R6a's Q14 asks which
model-spec checks are optional; the table above is R1a's answer, to be confirmed by the user (**Q4**). Plug-ins and
user NLLs are also R8 components: R1 only records `implementation.kind`, and R8 applies `component-unclosed` (R6a D6)
until closure is attached; revision 1's mention of `user-supplied` for this purpose is withdrawn.

**D12 Implementation reference.** `nll.implementation = {kind, ref, version?}`:

- `builtin`: a family evaluated by the generic builder of R1b from the declarative document alone (`binned-poisson`
  from card form; `gaussian-chi2` from `y`, `cov` and a declared prediction family);
- `adapter`: an existing tool model, `ref` = adapter id (§6);
- `plugin`: user code loaded only with `--allow-plugin` (existing rule), `ref` = `path:function`;
- `opaque`: a callable passed through the Python API, `ref` = free text.

`nll.family` ∈ `binned-poisson`, `binned-poisson-bb` (Barlow–Beeston), `gaussian-chi2`, `unbinned-extended`,
`unbinned`, `deviance-mixed` (simcal), `user-supplied`. `nll.normalization = {method: analytic|quadrature|none,
rel_error_bound?}`; `quadrature` requires `rel_error_bound` (ε_int of R1), else `stats.model_normalization_error_missing`
(unresolved).

**Builtin card-modifier semantics** (needed to compare with `likelihood_limits`): `poi` and `free-normalization`
multiply the sample's yields; `constrained-normalization` with `hi`/`lo` (or 1 ± `width`) uses HistFactory **code4**
interpolation (the same convention `model_card.py` passes to pyhf), with the parameter's Gaussian constraint; Poisson
and log-normal constraint forms use their declared density. The card cannot express shape nuisances, `mc_stat`
(Barlow–Beeston-lite) factors, correlated constraints or code0/code1 interpolation; the builtin does not model them.

**D13 The consistency test must have teeth.** If an adapter merely wraps a tool's function and the test compares the
wrapper with the same function, ΔNLL agrees trivially. Therefore:

- each acceptance model is compared between **two independent evaluation paths**: the tool's own NLL (via its adapter)
  and the generic `builtin` builder of R1b fed the same declarative document;
- **independent code**: the builtin's predictions and interpolations are written in `core/stats/model_spec.py`'s
  builders and must not import the tool's model code (`core.stats.broken_power_law`, `likelihood_limits`,
  `template_fit`, `covariance_fit`); an import test enforces it. Shared numerical helpers of the standard library or
  NumPy are allowed;
- **restricted acceptance cases**: only models the declarative document can express exactly. For
  `likelihood-limits-shape`: normalization nuisances with `hi`/`lo` and code4, Gaussian constraints, no shape
  nuisances, no `mc_stat`, no correlation matrix. For `covariance-fit`: the families the builtin re-implements
  (`constant`, `line`, `broken-power-law`) with `fit`'s plain χ² (no constraint rows, no multiplicative mode);
- each comparison carries a **negative control** that must fail the same tolerance: the same model with one yield
  scaled by 1.01, or a constraint width doubled, in one path only. (Revision 1's "undeclared constant dropped in one
  path" is removed: a θ-free constant cancels in ΔNLL at fixed data, so it could never fail.)
- wrapper-only checks (plugin, opaque) are plumbing tests and do not count towards the ≥ 3 models.

**D14 Placement and dependencies.** `core/stats/model_spec.py` (owner hep-statistics; added to `modules.stats.files`
in `core/OWNERS.json`, to `HELPERS`, named in `core-stats-commands.md` rather than the budget-limited guide). Standard
library at import (lazy NumPy only in builders that need it), so `--help` of every script keeps working without NumPy
(A3.1). `tools/check_layering.py` allows `core` to import only `core`, so `model_spec.py` does not import
`contracts`: the caller validates the document (`contracts.validate`), and `model_spec.py` consumes the validated dict
and re-checks only the invariants it relies on (e.g. bounds order), raising `ModelSpecError`.

**Adapter placement follows the same layering** (`core` → core only; `skills/<s>/scripts` and `adapters/<a>` → core
and contracts; `examples/` → anything): the builtins and the `likelihood-limits-shape` and `template-fit` adapters live
in `core/stats` (they wrap `core/stats` modules); `covariance-fit`, `modulation-series` and the `plugin` adapter for
hep-statistics hosts live in one hep-statistics script module (`skills/hep-statistics/scripts/model_spec_adapters.py`,
which may import sibling scripts of the same skill); `unbinned-gauss-exp` and `pyhf-workspace` live in their adapter
folders; `counting-on-off` lives in `examples/stats-benchmarks/coverage-grid/`. Adapters register by id in a lookup in
`core/stats/model_spec.py`; the calling script, adapter or example imports its adapter module, which registers itself,
and `from_document` refuses an unregistered id (`ModelSpecError`). `core` never imports or names skills, adapters or
examples (`check_layering.py` import and text rules; the registry pattern R8 generalizes).

## 4. Proposed schema diff (`contracts/schemas/statistical_model.json`)

Shown pretty-printed; the file is one compact JSON object and R1b keeps its layout. Unchanged properties are elided
with `…`.

```diff
 {"$comment": "Owner: hep-statistics. Since 2.2.0: a statistical model card, nested in a statistical-result as
-  likelihood.model_card (not an artifact type). …",
+  likelihood.model_card (not an artifact type). Since 3.N.0 also model-spec/1: with \"schema\": \"model-spec/1\" the
+  spec form (parameters and nll; ensemble when it generates toys) for models without channels and samples, and
+  optional executable fields in either form. Required fields of each form are checked by
+  contracts.validate.check_model_form (reported as schema.required, as before 3.N.0); new fields and the spec form need
+  contract_version >= 3.N.0 and required_capabilities stats:model-spec; semantic rules in check_model_card and
+  check_model_spec. …",
  "type": "object",
- "required": ["poi", "channels", "samples", "constraints", "ensemble"],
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
+    "status_labels": {"type": "array", "items": {"type": "string", "x-vocab": "artifact_statuses"}},
+    "provenance": {"type": "object"}}}
  }}
```

Notes on the diff:

- No `anyOf`/`oneOf` at the top level (D2). Removing the top-level `required` does not change any outcome, because
  `check_model_form` re-emits the same findings; §8.6 proves it on the existing tests and fixtures.
- Every keyword used is in `SUPPORTED_KEYWORDS` (`test_schema_keywords.py` stays green). The property named
  `properties` inside the schema's `properties` is legal (container keys are names); if R1b hits a tooling problem,
  the fallback name is `declared_properties`.
- `metadata.status_labels` puts `x-vocab` on the items, as `envelope.json` does for `status` (the walker accepts it on
  the array too).
- `poi` stays a string; several POIs only through `parameters` in documents without `samples` (D6).

## 5. Validator rules (`contracts/validate.py`, R1b)

`check_model_form(card, rep, path, contract_version)` (D2) and `check_model_spec(card, paradigm, rep, path,
contract_version, required_capabilities, ext)`; the latter runs after the unchanged `check_model_card`, from
`_stat_semantics` and from `model_card.py`'s `check()`. Codes (none collides with an existing `stats.model_*` code,
checked with `rg 'stats\.model_' contracts/validate.py`):

| Code | Severity | Condition |
|---|---|---|
| `schema.required` (existing code, moved) | error | card form: one of `poi`, `channels`, `samples`, `constraints`, `ensemble` missing; spec form: `parameters` or `nll` missing, `ensemble` missing while `generator.provides` is true, or `poi`/`channels` missing while `samples` is present |
| `stats.model_spec_version` | error | spec form or a new field in an artifact with `contract_version < MODEL_SPEC_FROM` |
| `stats.model_spec_capability_not_declared` | warning | new fields used without `stats:model-spec` in `required_capabilities` |
| `stats.model_parameter_duplicate` | error | two `parameters` rows with the same name |
| `stats.model_parameter_bounds` | error | `lower >= upper`, or `init` outside [lower, upper] |
| `stats.model_unknown_parameter` | error | a modifier, constraint, symmetry, degenerate direction or boundary parameter names a parameter missing from `parameters` (when `parameters` is given) |
| `stats.model_constraint_unknown` | error | `parameters[].constraint` is not an `aux_id` of `constraints` |
| `stats.model_constraint_parameter_mismatch` | error | the constraint referenced by a parameter names another `parameter` |
| `stats.model_fixed_constrained` | error | a `fixed` parameter has a constraint |
| `stats.model_poi_role` | error | with `samples`: not exactly one `role: poi` row, or it differs from `poi`; in any form: the result's `parameters_of_interest` differs from the `role: poi` set |
| `stats.model_boundary_unbounded` | error | a `boundary_parameters` entry has no bound on any side |
| `stats.model_user_constraint_not_executable` | error | a `user-supplied` constraint form with `implementation.kind` not in {plugin, opaque} |
| `stats.model_opaque_kind` | error | `mode: opaque` with `implementation.kind` in {builtin, adapter} |
| `stats.model_dropped_terms_missing` | unresolved | `constants` is not `full` and `dropped_terms` is absent or empty |
| `stats.model_normalization_error_missing` | unresolved | `normalization.method: quadrature` without `rel_error_bound` |
| `stats.model_data_hash_missing` | unresolved (gate) | spec form without `nll.data_sha256` in a result submitted to the publication gate |

Revision 1's `stats.model_form` is dropped: the form is chosen by `schema`, and missing fields keep `schema.required`.
The gate requirement "backend plus model_ref or model_sha256" is unchanged. Existing codes keep their severities and
messages.

## 6. Adapters (R1b deliverable "adapters for the covariance_fit models, template_fit, pyhf workspaces, the unbinned adapter and plugins", plus two for R2)

| Adapter id | Wraps | Parameters introduced | NLL conversion | Constants | Generator | Notes |
|---|---|---|---|---|---|---|
| `likelihood-limits-shape` | `likelihood_limits._ShapeModel.nll(mu, th, ns, aux)` | `mu` (poi, lower 0), `th[k]` named from the input's nuisances | already −ln L | `theta-free-dropped` (ln n!, Gaussian normalizations) | `shape_toy_generator`, all four kinds, `python-random`, returns `Toy` | `mc_stat` γ profiled inside nll (declared in `dropped_terms`; outside the acceptance cases, D13); `INVALID` kept as inf |
| `covariance-fit` | `covariance_fit.fit`/`fit_datasets` `m2ll` for families `constant`, `line`, `exponential-normalized`, (smoothly-)broken-power-law, `plugin` | positional θ named `p0…` unless the family defines names | χ²/2 | `theta-free-dropped` (ln det C, ln 2π), except multiplicative `model` mode with `logdet` (declared) | multivariate normal from `cov`, `numpy-pcg64` (new: `break_scan` draws sequentially, so its stream is not reused) | `tabulated-grid` (`_grid_one`) is refused by the adapter in R1b |
| `template-fit` | `template_fit._ll_naive`, `_ll_bb`, `_ll_w` | yields `y_j` (lower 0), wbb nuisances | −(+ln L) | `theta-free-dropped` (ln n!, ln w!, saturated w ln w) | Poisson data and MC templates as `statistical_toys.template_bb` | `NEG` → inf; the 1e-9 clamp in `_fit_yields_full` is an optimizer detail, not a bound |
| `pyhf-workspace` | a pyhf workspace (directly, or a card through `model_card.to_pyhf`) | pyhf parameter names | `twice_nll / 2` | as defined by pyhf, declared by R1b after checking pyhf's constant terms | pyhf sampling with the numpy backend in float64 | optional dependency; tests skip without pyhf; JAX backend refused unless float64 is set |
| `unbinned-gauss-exp` | `adapters/unbinned-fit/assets/unbinned_fit.nll(theta, x, lo, hi)` | `n_sig n_bkg mu sigma slope`, bounds from `_bounds` | already −ln L (extended) | `theta-free-dropped` (ln N!) | `unbinned_fit.generate`, `numpy-pcg64` | `1e300` (:90) → inf; normalization `analytic`, so the ε_int term of R1 is 0 |
| `plugin` | `covariance_fit` plugins `fn(theta, x)`, `tail_extrapolation` plugins `bin_integral(theta, lo, hi)` + `START` | from the plugin spec (`n_params`) | as for the host | host convention | host generator | `mode: opaque` unless the plugin declares more; still needs `--allow-plugin`; profile `theory:cr-positron-phenomenology` is reached only through this adapter (no change to the profile) |
| `counting-on-off` (for R2) | the model of `examples/stats-benchmarks/coverage-grid/run.py` `profile_coverage`: n ~ Poisson(s + b), auxiliary b̂ ~ N(b, σ_b) | `s` (poi, lower 0), `b` (nuisance, Gaussian constraint) | −ln L | `theta-free-dropped` | the example's own draw `(ppf(u, s + b), b + σ·gauss)` moved behind the adapter without changing the draw order, `python-random`, plug-in | the draw is a lambda inside `profile_coverage`; R1b moves it into a named function of the example without changing the draw order (outputs unchanged, checked against the committed example output), and the adapter lives in the example folder (D14) |
| `modulation-series` (for R2) | `modulation_series_fit.SeriesModel` closures and toys | the family's parameter names (`model.all_names`) | χ²/2 | `theta-free-dropped` | the tool's per-index draw from `default_rng(toy_seed(seed, i))`, `numpy-pcg64`, plug-in | exercises the `rng_factory` path of R2; in-v1 capability `lepton-charge-sign-transition-fits` output must not change (wrapping only) |

Deliberately not adapted in R1b: `core/simcal/likelihood.py` (R3a owns its connection to the engine),
`propagation_fit.py` models (DOM-4/R3b) and `unfolding_diagnostics.outer_coverage` (an unfolding coverage loop, not an
NLL model; R2 may still use it as a harness-level bit-identity check, section 9).

## 7. Executable interface (R1b, `core/stats/model_spec.py`)

```python
class ModelSpecError(ValueError): ...           # invalid document or binding (exit 2 in CLIs)
class ModelEvaluationError(RuntimeError): ...   # NaN or an exception inside the NLL

@dataclass(frozen=True)
class Parameter:
    name: str; role: str; init: float; lower: float | None; upper: float | None
    constraint: str | None; scale: str = "linear"

class Toy(NamedTuple):                          # D8; read by R6b's ensemble-consistency check
    main: object; aux: tuple[float, ...]; theta_gen: tuple[float, ...]

class ModelSpec:
    doc: dict                                    # the validated document (read-only)
    parameters: tuple[Parameter, ...]            # order = order of theta
    def nll(self, theta, data=None) -> float     # -ln L, float64; inf outside the domain; never NaN
    def gradient(self, theta, data=None) -> list[float] | None   # None unless provides.gradient == "analytic"
    def hessian(self, theta, data=None) -> list[list[float]] | None
    def magnitude(self, theta, data=None) -> float | None        # M of the R1 tolerance (sum of |term magnitudes|)
    def toy_generator(self, kind, theta, aux_obs=None): ...      # -> generate(rng, index) -> Toy
    data: Mapping[str, Sequence[float]]           # the data blocks; data_sha256() recomputes D7
    def data_sha256(self) -> str
    def ledger_items(self, *, reports_cross_dataset_statistic=False) -> list[dict]   # D11 items

def from_document(doc: dict, *, allow_plugin: bool = False, base_dir=None, data=None) -> ModelSpec
def from_callable(nll, parameters, *, generator=None, properties=None) -> ModelSpec   # opaque mode
```

- `theta` is a sequence in parameter order or a mapping by name; mappings must name every non-fixed parameter.
- `magnitude(θ)` is required for every model used in the R1 consistency test: R1 defines M from the intermediate
  magnitudes of each term (e.g. Σ(|n ln ν| + ν)), not from the combined value. Opaque models return `None`.
- `data` passed to `nll` evaluates the same model on other data (toys, the cross-dataset test); blocks must have the
  declared shapes.

## 8. Acceptance tests that R1b must provide (making §4 R1 testable)

All tolerances, points, toy counts and comparison counts m are registered before the tests run; none may be relaxed
(A2 point 7).

1. **ΔNLL agreement** (`tests/core/test_model_spec_consistency.py`). Points per model with k free parameters: the MLE,
   ±1σ and ±3σ along each parameter (4k + 1 points), plus points drawn inside the bounds with a fixed seed until there
   are at least 20 in total (so 15, 11 and 7 random points for k = 1, 2, 3); θ_ref is the MLE. At each point:
   |ΔNLL_new − ΔNLL_old| ≤ 1e-8 + 1e-12·M, M = the largest `magnitude()` of the two implementations at θ and at θ_ref;
   plus, for numerically normalized models, 2·(N_events + max(Λ(θ), Λ(θ_ref)))·(ε_int,new + ε_int,old). All
   evaluations float64 (asserted). Statistical floor: the total tolerance must be ≤ 0.005 [Proposal] (≪ 0.5). If the
   ε_int term pushes it above 0.005, the model is **not usable as an acceptance model** until ε_int is reduced or both
   paths use identical quadrature; the test reports `inconclusive`, never passes.
   1b. **Constant terms across data** (verifies `constants`, D5): for two datasets D1, D2 of the same shape (the
   observed data and one toy), compare [NLL(θ, D1) − NLL(θ, D2)] between the two paths after adding back each path's
   declared dropped terms (e.g. ln n!) at the MLE and two other points, with the same tolerance. A mis-declared
   constant fails this test (negative control: declare `full` on a path that drops ln n!).
2. **Negative control** for each model of item 1 (D13): the perturbed model (one yield × 1.01, or a constraint width
   × 2, in one path only) must exceed the tolerance at ≥ 1 point.
3. **MLE and intervals**: per model a pre-registered optimizer tolerance, default |Δθ̂_i| ≤ 0.01·σ_i [Proposal]
   (σ_i from the old implementation's Hessian), the "0.01σ" example of R1; relative 1e-4 only where no σ exists
   (e.g. a parameter at a boundary). No "whichever is larger". Profile-interval endpoints within 0.01σ.
4. **Toy CLs agreement**. Pre-registered for R1b's study:
   - statistic q̃_μ (as `likelihood_limits._toy_cls`); CLs+b toys at (μ, nuisances profiled on the observed data at
     μ) and CLb toys at (0, nuisances profiled at μ = 0), auxiliary measurements redrawn (the
     `conditional-fluctuated-aux` scheme at those two points); independent s+b and b ensembles; μ points and the
     number of comparisons m fixed in the preregistration (e.g. 5 μ points × 4 models = m = 20);
   - **implementations compared**: old = `likelihood_limits._toy_cls` on a restricted `likelihood-limits-shape`
     model; new = the R2 harness (`toy_ensemble.run_model`) on the `builtin` `binned-poisson` model of the same card,
     with independent seeds. This needs no new dependency. pyhf's ToyCalculator is an optional extra only if the user
     allows pyhf in the study environment (A4 #10, **Q9**); its statistic, generation point and ensemble would then
     be pinned to the same choices;
   - **common observed statistic**: both implementations use the same q_obs (computed once by the old one), so the
     comparison is of the toy distributions; the deterministic difference of the two q_obs (optimizer tolerance) is
     outside σ_comb and is checked separately under item 3 (|Δq_obs| ≤ 2e-3 + 2e-3·q, the existing
     `backend_comparison.TOL`);
   - criterion |ΔCLs| ≤ z_{1−α/(2m)}·σ_comb, α = 0.05;
   - **toy count per pre-registered point**, from σ²_CLs/CLs² ≈ σ²(p_{s+b})/p²_{s+b} + σ²(p_b)/(1−p_b)²
     (binomial variances, N toys per ensemble per implementation, two implementations):
     N = 2·K·((z_{1−α/(2m)} + z_{1−β})/τ)², K = (1 − p_{s+b})/p_{s+b} + p_b/(1 − p_b), p_{s+b} = CLs·CLb,
     p_b = 1 − CLb, β = 0.2, τ = 0.1 relative [Proposal]. Examples (checked): CLs 0.05, CLb 0.5: 119,503 (m = 20),
     149,464 (m = 100); CLs 0.05, CLb 0.2: 307,721 (m = 20); CLs 0.01, CLb 0.5: 597,517 (m = 20). N is computed from
     the expected CLs and CLb at each pre-registered point (from an Asimov or pilot estimate recorded in the
     preregistration), never fixed in advance;
   - this is job-class work (A9.3/A9.6): R1b pre-registers it and runs it as a Slurm study; the committed test is a
     small-tier smoke version.
5. **Property declarations match** (§4 R1, D9): Hypothesis tests per declared property; a deliberately mis-declared copy
   (e.g. `extended: true` on a non-extended model, a wrong symmetry, `weighted_events: false` on a weighted model)
   must be caught.
6. **Schema compatibility** (old outcomes kept):
   - `tests/adapters/test_sr_cr_model_card.py` `ModelCardContract.test_contract_rules` (:150, `schema.required` for a
     card without `ensemble`) passes unchanged — the test that revision 1's `anyOf` broke;
   - for a card without `constraints` (and for each other required field) the full finding set of
     `validate_artifact` is identical before and after, code, path, severity and message (revision-1 failure: six
     findings collapsed into one `schema.any_of`);
   - every committed card under `tests/`, `examples/`, `skills/` and `adapters/` validates with identical findings;
   - an old-contract artifact with a new field gets `stats.model_spec_version`; each new code of §5 has one positive
     and one negative test.
7. **Opaque mode**: a callable-only model evaluates, refuses toys, and returns the D11 items with the `optional` flags
   of the table (and `model-constant-terms` non-optional when `reports_cross_dataset_statistic=True`).
8. **Four-part set (§7.1)** for the executable layer: oracle (closed-form single-bin Poisson and a 2-point Gaussian
   χ²), coverage (via R2, not R1b), negative benchmarks (refusals above), label/ledger propagation (D11 items reach the
   result through `result_artifact.py` once R6b exists; until then a deferred test listed for T1/R6b).
9. **Independence**: an import test asserts the builtin builders import none of the tool modules named in D13.

**Proposed acceptance models (≥ 3, no optional dependencies):** `likelihood-limits-shape` (restricted, D13) against the
`builtin` `binned-poisson`; `template-fit` (naive and BB) against `builtin` `binned-poisson` / `binned-poisson-bb`;
`covariance-fit` (`line`, `broken-power-law`) against `builtin` `gaussian-chi2` with its own power-law code. Optional
extras, skipped without the dependency: `pyhf-workspace` against `likelihood-limits-shape` (extends the existing
`backend_comparison.py` check, whose pointwise tolerance 1e-9 + 1e-9·|ΔNLL| is tighter in the absolute term);
`unbinned-gauss-exp` against a `builtin` unbinned builder. **Q5**.

## 9. What R2 needs from this design (making R2 testable)

- **Reading of "make EnsembleSpec accept the model specification"**: `EnsembleSpec` itself stays unchanged (its
  `record()` is serialized into every existing toy result and merged by `merge()`); the model enters through a new
  function `toy_ensemble.run_model(spec: EnsembleSpec, model: ModelSpec, theta, evaluate, aux_obs=None)`, which builds
  `generate = model.toy_generator(spec.kind, theta, aux_obs)` and runs the existing loop. The alternative, an optional
  `model` field on `EnsembleSpec`, would change `record()` and the merge key. **Q10**.
- `run()` gains the optional `rng_factory` argument (D8), default `random.Random`; `run_model` passes
  `numpy.random.default_rng` for `numpy-pcg64` models. `coverage()`, `coverage_gate()`, `merge()` and `partition()`
  are unchanged, so failure accounting, Clopper–Pearson intervals, ensemble labels and partition/merge behavior are
  kept (R2 correctness conditions).
- Toys returned as `Toy` (D8) give R6b its ensemble-consistency evidence; `run_model` refuses a model whose declared
  `ensemble` contradicts `spec.kind` (`EnsembleError`).
- `toy_ensemble.py` stays standard library only: it imports `core.stats.model_spec` (stdlib) lazily and imports NumPy
  only through the factory of a `numpy-pcg64` model.
- **Bit-identity candidates** (same seed and `EnsembleSpec`), each with an R1b adapter: `likelihood-limits-shape`
  (`shape_toy_generator`, all four kinds, `python-random`), `counting-on-off` (coverage-grid `profile_coverage`,
  plug-in, `python-random`) and `modulation-series` (closure toys, plug-in, `numpy-pcg64`). `unfolding_diagnostics.
  outer_coverage` already runs through `run()` and can serve as a harness-only regression check, not as a model-spec
  case. Sequential-RNG tools (`statistical_toys.py`, `profile_fc`/`profile_cls`, `_toy_cls`, `bb_toys`, `break_scan`,
  `multi-era-fit`) can only be compared with independent seeds; moving them to `toy_seed` would change their output
  (A4 #8). **Q6**.

## 10. Applicability conditions and ledger items introduced by R1

R1 adds no applicability condition of its own (§3.5 conditions belong to methods, R6). It defines the model facts the
R6 checker reads: `properties.boundary_parameters` (→ `regular-mle`, Davies), `degenerate_directions` (→ R7
identifiability), `generator.kinds`, `ensemble` and the `Toy` record (→ ensemble consistency), `nll.normalization`
(→ tolerance), and the D11 ledger items for opaque models.

## 11. Compatibility, ownership and coordination

- Owner of `statistical_model.json` and of the stats section of `validate.py`: hep-statistics. Changing the schema,
  adding a capability and bumping the contracts version are A4 #3 (this confirmation). No file of another skill, no
  `core/status.py`, `core/blinding`, `core/provider` or `contracts/vocab/core.json` change is needed by R1b.
- **Version order with R6b** (and R10b): each package takes the next free contracts minor version when it integrates
  (R6a's stated rule; R1a adopts it). Whichever of R1b and R6b integrates first takes 3.31.0; the other renames its
  `*_FROM` constant to the next minor version. The two capabilities and overlays are independent, so either order
  works. Same for `CORE_VERSION` 2.3.0.
- **R6a alignment** (R6a-design.md as read on 2026-12-07): ledger `source: model-spec` (pattern at R6a ~:402), items
  `result: not-checked`, `action: none`, `optional` (R6a ~:372-375, :429, :458); `component-unclosed` reserved for
  unclosed components (R6a D6); ensemble check by toy signature (R6a ~:351-361) using D8's `Toy`. R6a's planned
  change "`toy_ensemble.py`: generate returns auxiliary observables and generation point" (R6a ~:660) should name the
  `Toy` type of this design; if R6a prefers a different return type, Q11.
- `adapters/pyhf-combine/assets/model_card.py` (hep-statistics adapter) gets two changes: it calls
  `check_model_form` after the schema check (D2), and a spec-form document without `channels` is `CardRefused`
  (exit 2, existing convention), not a `KeyError`.
- Profile `theory:cr-positron-phenomenology`, in-v1 capabilities `positron-flux-source-term-fits` and
  `lepton-charge-sign-transition-fits`: untouched; adapters only wrap existing calls.
- No default behavior or output format of an existing tool changes in R1b; outputs change only when a tool opts in to
  `model_spec` (R2, R9 and later packages).
- CHANGELOG (Unreleased) and VALIDATION entries, `docs/capability-matrix.md` row for the model specification,
  `core/OWNERS.json` `modules.stats.files`, `HELPERS`, `core-stats-commands.md` section: R1b, per A3.1.

## 12. Questions and how they were resolved

On 2026-12-07 the user pre-approved the coordination points ("accept all coordination recommendations": the
`statistical_model` contract extension and the contracts minor / `CORE_VERSION` bumps as outlined) and then said "auto
continue with your recommendation". Q1–Q8, Q10 and Q11 are therefore **decided by recommendation**; Q9 needs a new
package in the study environment (A4 #10), which is not covered, so it stays **open and flagged**. Where R1a and R6a
named the same thing differently, R6a's names are used (R6a owns the ledger). The design still needs the user's
confirmation as a design-only package (A6.1).

| Q | Question | Decision |
|---|---|---|
| Q1 | Two forms (D2) | Decided: card form unchanged; spec form `"schema": "model-spec/1"` requiring `parameters` and `nll` (`ensemble` when it generates toys), selected in Python; missing fields reported as `schema.required` at the existing paths. |
| Q2 | Versions (D4) | Decided: contracts minor bump with `MODEL_SPEC_FROM` and capability `stats:model-spec`, next free minor version (shared rule with R6b); `CORE_VERSION` minor bump for `core/stats/model_spec.py`, a single 2.3.0 bump if R1b and R6b land in one release, else the next free minor. |
| Q3 | Data hash (D7) | Decided: "model-data/1" float64-byte hash in `core/stats/model_spec.py`; no `core/canonical` change. |
| Q4 | Opaque-model ledger items (D11; R6a Q14) | Decided, in R6a's format (`source: model-spec`, `result: not-checked`, `action: none`): optional — analytic gradient, undeclared properties, missing generator, constant terms unless a cross-dataset statistic is reported; blocking — data hash, and constant terms with a GoF or saturated statistic. |
| Q5 | Acceptance models (§8) | Decided: `likelihood-limits-shape` (restricted), `template-fit`, `covariance-fit`, each against an independent `builtin` builder (no tool-model imports) with a negative control; pyhf and unbinned as optional extras that skip without the dependency. |
| Q6 | R2 bit-identity (§9) | Decided: bit-identical acceptance on `likelihood-limits-shape`, `counting-on-off`, `modulation-series`; independent-seed agreement only for sequential-RNG tools, which are not switched to `toy_seed`. |
| Q7 | NLL convention (D5) | Decided: −ln L, float64, declared `constants` ∈ {full, theta-free-dropped, saturated}, verified by the cross-dataset test (§8.1b). |
| Q8 | Domain sentinel (D10) | Decided: `inf` outside the domain, NaN raises; adapters map `1e300` / `NEG`; tools unchanged. |
| Q9 | pyhf in the R1b toy-CLs Slurm study (§8.4) | **Open, flagged (A4 #10: new package in the study environment).** The acceptance does not need it: toy CLs are compared between `likelihood_limits._toy_cls` and the R2 harness on the independent builtin model. Option for the user: allow pyhf (CPU, numpy backend, float64) in the study environment as a third implementation. Recommendation: do not install; keep pyhf an optional local extra. |
| Q10 | R2 reading (§9) | Decided: `EnsembleSpec` unchanged; `toy_ensemble.run_model(spec, model, …)` plus an optional `rng_factory` in `run()`. |
| Q11 | Toy return type (D8) | Decided: model-spec generators return `Toy(main, aux, theta_gen)`, which is the "auxiliary observables and generation point" that R6a's ensemble-consistency check reads (R6a ~:353-356, ~:660 names no type); if R6b fixes a different name, R6a's name is used and R1b follows it. |
