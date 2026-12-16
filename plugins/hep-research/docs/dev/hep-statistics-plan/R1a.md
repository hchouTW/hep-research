# R1a Design document for the shared model specification (extension of `statistical_model.json`)

- Spec: Part B §3.3, §4 R1 (with the R1/R2 rules of §4 R2, §2.3, §3.5–§3.8, §5, §7.1–§7.4)
- Branch / FORK: hepstats/r1a / 1e951bbe380072d70357782955d2e30d22c2a919
- Status: done (design confirmed 2026-12-07 under the user's standing instruction "auto continue with your recommendation"; Q1–Q8, Q10, Q11 decided by recommendation; Q9 decided by the orchestrating agent 2026-12-07: no pyhf install, the acceptance does not need it)

## Current state check
- Search commands (worktree `plugins/hep-research`):
  - `rg -n "statistical_model|model_card|model-card|modelcard|model card" -g '!release-manifests/**' .`
  - `rg -n "model_card|statistical_model|_v2_2|_v2_6|contract_version" contracts/validate.py`
  - `rg -n "stats\.model_" contracts/validate.py`; `rg -n "SUPPORTED_KEYWORDS" contracts/schema.py`
  - `rg -n "toy_ensemble|EnsembleSpec|toy_seed" --type py .`; `rg -n "KNOWN_CAPABILITIES|CONTRACTS_VERSION" contracts/__init__.py`
  - two read-only survey agents over `covariance_fit.py`, `template_fit.py`, `likelihood_limits.py`,
    `adapters/pyhf-combine/assets/{model_card,backend_comparison}.py`, `adapters/unbinned-fit/assets/unbinned_fit.py`,
    `core/simcal/likelihood.py`, `propagation_fit.py`, `tail_extrapolation.py`, `toy_ensemble.py`,
    `statistical_toys.py`, `tests/core/test_properties.py`; key claims spot-checked by hand (unbinned `nll` :84,
    `likelihood_limits._lnl` :166 "without the n! term", `covariance_fit._plugin` :216, `backend_comparison.TOL` :63,
    `_nll_saturated` :1369).
- Existing implementations found:
  - `contracts/schemas/statistical_model.json` — model card (owner hep-statistics, since 2.2.0); required `poi`,
    `channels`, `samples`, `constraints`, `ensemble`; no `additionalProperties: false`.
  - `contracts/schemas/ext_statistical_result_v2_2.json:61` — `likelihood.model_card` `$ref`s the card; same object has
    `backend`, `backend_version`, `model_ref`, `model_sha256`.
  - `contracts/validate.py:2639` `check_model_card` (7 codes), called at :2350 from `_stat_semantics` and by
    `adapters/pyhf-combine/assets/model_card.py:59`; gate rule `gate.model_provenance_missing` ~:2806;
    `stats.model_sha256_malformed` :2531.
  - `contracts/schema.py:64` `SUPPORTED_KEYWORDS` (no `if/then`, `uniqueItems`); enforced by
    `tests/contracts/test_schema_keywords.py`.
  - `contracts/__init__.py:2` `CONTRACTS_VERSION = "3.30.0"`, :300 `KNOWN_CAPABILITIES` (`stats:result-semantics`);
    `core/__init__.py:2` `CORE_VERSION = "2.2.0"`.
  - `adapters/pyhf-combine/assets/model_card.py:90` `to_pyhf` (Gaussian constraints only; POI bounds [−10, 50], free
    norms [0, 50] hard-coded :114-117).
  - `core/stats/toy_ensemble.py:81` `EnsembleSpec`, :113 `run(spec, generate, evaluate)` with
    `generate(rng: random.Random, index)`; `core/stats/likelihood_limits.py:1112` `shape_toy_generator` (all four
    ensemble kinds).
  - Executable models: `likelihood_limits._ShapeModel.nll` :955 (−ln L), `template_fit._ll_naive` :138 /
    `_ll_bb` :150 / `_ll_w` :553 (+ln L), `covariance_fit.fit` :372 / `fit_datasets` :549 (−2 ln L),
    `unbinned_fit.nll` :84 (−ln L, analytic normalization), `core/simcal/likelihood.py:448` deviance (saturated,
    analytic gradient `score_fisher` :508), `tail_extrapolation._fit` :204, `propagation_fit` `fit_family` :2531.
  - Hashing: `core/canonical/encoding.py:37` `canonical_sha256` (canonical/1 refuses binary floats);
    `result_artifact.py:187` `model_sha256` of the model file bytes; no data hash of a model's inputs.
- Differences from the spec's "Current state" (§3.3, Appendix A):
  1. §3.3 says all new fields are optional; the current required set (`channels`, `samples`) cannot be filled by
     χ²-to-points, unbinned or plug-in models, so the design proposes a second (spec) form with its own required core
     (D2, Q1).
  2. The schema has no `additionalProperties: false`, so new fields already pass the 3.30 schema silently; old readers
     would ignore them. The design gates them by contract version and a new capability (D4).
  3. The schema engine supports no conditional keywords; all form-dependent rules must be Python rules. A top-level
     `anyOf` is not an option either: `schema.any_of` is in `SHAPE_ERRORS` (`validate.py:101`), which skips all
     semantic rules (found by the step-8 review).
  4. No existing model includes `ln n!`; objective sign/scale conventions differ (−2 ln L, −ln L, +ln L); only
     `core/simcal` has an analytic gradient; none declares float64.
  5. The "numerically computed normalizations" term of R1 does not apply to the unbinned adapter (analytic erf/expm1
     normalizations); it applies to plug-ins such as the positron profile's 16-node Gauss–Legendre bin averages, which
     have no declared error bound.
  6. The existing pyhf comparison (`backend_comparison.py` TOL pointwise 1e-9 + 1e-9·|ΔNLL|) already compares ΔNLL only,
     with a tighter absolute term than R1's 1e-8 + 1e-12·M.
  7. For R2: most existing toy tools (`statistical_toys.py`, `profile_fc`/`profile_cls`, `bb_toys`, `break_scan`,
     `multi-era-fit`) draw from one sequential RNG, not `toy_seed(seed, index)`; per-index `toy_seed` users are the
     coverage-grid example, `shape_toy_generator`, `unfolding_diagnostics.outer_coverage`, and (NumPy, own loops)
     `propagation_fit.run_toys` and `modulation_series_fit.py` (:1474, :2007, :2639); `run()` builds `random.Random`
     itself (:119) (Q6, Q10).
  8. `model_card.py` validates any document against `statistical_model.json` and then reads `channels`; a
     spec-form document without channels would raise `KeyError`, so R1b adds a `CardRefused` guard.

## Scope
As specified (a): a design-only package. Deliverable `docs/dev/hep-statistics-plan/R1a-design.md` (development
record; source repository only). No change to `contracts/schemas/`, `contracts/*.py`, `core/`, scripts, SKILL.md or
`core-stats-guide.md`. The schema change, capability and contracts version bump are proposed only (A4 #3; not
pre-approved per the task message), together with Q1–Q8.

## Design
See `R1a-design.md` (revision 2). Key decisions:
- D1 extend `statistical_model.json` in place; D2 two forms selected in Python by `"schema": "model-spec/1"` (card
  form unchanged; spec form requires `parameters`, `nll`, and `ensemble` when it generates toys); the schema's top-level
  `required` moves to `check_model_form`, which reports `schema.required` at the existing paths, so no `anyOf` shape
  error silences the statistics rules; D3 field names avoid existing meanings.
- D4 contracts minor bump with `MODEL_SPEC_FROM` and capability `stats:model-spec` (next free minor, shared rule with
  R6b); D5 −ln L in float64 with declared constants (they cancel in ΔNLL at fixed data; verified across datasets);
  D6 parameter table, constraints referenced by `aux_id`, several POIs only without `samples`.
- D7 "model-data/1" data hash; D8 generator `generate(rng, index) -> Toy(main, aux, theta_gen)` (the R6b ensemble
  check reads it), RNG declared, `run()` gets an optional `rng_factory`; D9 tri-state testable properties; D10 `inf`
  outside the domain.
- D11 opaque mode with R6a's ledger format (`source: model-spec`, `not-checked`, `none`, `optional` per item);
  D12 implementation reference and builtin card-modifier semantics (code4); D13 independent builtin builders, restricted
  acceptance cases, negative controls that can fail; D14 `core/stats/model_spec.py`, adapters placed by layer and
  registered by the caller.
- Schema diff: design §4. Validator rules: design §5 (15 new codes plus the moved `schema.required`). Adapters (8):
  design §6. Interface: §7. Acceptance tests for R1b, including the toy-CLs preregistration and the toy-count formula:
  §8. R2 hook (`run_model`, `rng_factory`, bit-identity candidates): §9. R6a alignment and version order: §11.
- Applicability conditions: none new (design §10). Ledger items: the five opaque-model items of D11.
- Test plan: for R1b (design §8); R1a itself adds no executable behavior.

## Verification
- Baseline: `$HUB/.hepstats/R1a/baseline` (static part, `--no-cli`, `--jobs 2`): `check-run-2026-12-07T004132Z.json`: 30 pass, 2 skip (`claude-plugin-validate`, `codex-plugin-load`: `--no-cli`), 0 fail.
  Targeted units (`$HUB/.hepstats/R1a/baseline/units.txt`): `tests.skills.test_reference_links`,
  `tests.tools.test_check_retired_names`, `tests.tools.test_shipped_links`, `tests.contracts.test_schema_keywords`,
  `tests.adapters.test_sr_cr_model_card`, `tests.contracts.test_statistical_semantics` — 56 tests, OK (6 skipped:
  pyhf not installed). The package touches only `docs/dev/hep-statistics-plan/`; no test reads that folder by path,
  so the modules are the generic docs/link checks plus the tests of the schema the design is about.
- Tests: none (design-only package).
- Full checks: `$HUB/.hepstats/R1a/after/check-run-2026-12-07T010701Z.json`: 30 pass, 2 skip (same as baseline), no new
  failures; units 56 tests OK (6 skipped), same as baseline. Step-7 checks: append-only OK; signed-off sci-fix entries
  unchanged (none); `chk` 0-3 (check_wiring, measure_entrypoints --no-cli, check_routing_static, check_layering) exit 0;
  `check_wiring.py --since FORK` exit 0; path-join check not applicable (no Python changed).
- Final (step 7 rerun after revision 2, `$HUB/.hepstats/R1a/final/check-run-2026-12-07T013920Z.json`): 30 pass,
  2 skip (`--no-cli`), same as baseline; units 56 tests OK (6 skipped), same as baseline; append-only OK; `chk` 0-3
  exit 0; `check_wiring.py --since FORK` exit 0. Step 9: record only (design-only package; no shipped documentation or
  registry changes).

## Independent review
Step 8 (orchestrating agent, fresh-context reviewer; reviewer applied the §4 diff to a scratch copy): 10 findings,
all handled in `R1a-design.md` revision 2 (2026-12-07).
1. (blocking) Top-level `anyOf` breaks `test_sr_cr_model_card.py:150` (`schema.any_of` instead of `schema.required`).
   Fixed: no `anyOf`; form selected in Python by `schema`; `check_model_form` re-emits `schema.required` with the same
   path and message (D2, §4, §5); the test is named in §8.6.
2. (blocking) `schema.any_of` is a shape error, so `_stat_semantics` is skipped and findings are lost; `stats.model_form`
   could never run; misleading first-form message. Fixed: as 1; `check_model_form` runs where the schema check ran;
   `stats.model_form` dropped; §8.6 requires identical finding sets for cards missing each required field.
3. (should-fix) Negative control "undeclared constant dropped" cancels in ΔNLL; D5 reasoning wrong. Fixed: control
   removed (D13); D5 states that θ-free constants cancel at fixed data; new cross-dataset test §8.1b verifies
   `constants` (with its own negative control).
4. (should-fix) Toy-CLs condition untestable (pyhf optional, statistic/generation/ensemble/m not pinned). Fixed:
   §8.4 pre-registers q̃_μ, generation points, ensembles, μ points and m, and compares `_toy_cls` with the R2 harness on
   the builtin model (no pyhf); pyhf in the study environment is a flagged question (Q9, A4 #10).
5. (should-fix) Toy counts valid only at one point; q_obs offset; "whichever is larger"; point count; ε_int above the
   floor. Fixed: N formula per pre-registered point with the reviewer's four numbers reproduced (119,503; 149,464;
   307,721; 597,517); common observed q, |Δq_obs| checked separately; §8.3 uses 0.01σ (relative 1e-4 only without σ);
   §8.1 4k + 1 structured points topped up to 20; tolerance above 0.005 → model not usable, `inconclusive`.
6. (should-fix) Independence (shared `broken_power_law`; code0/code4 and `mc_stat` not expressible). Fixed: D12
   builtin card semantics (code4, Gaussian), D13 independent builder code with an import test (§8.9), restricted
   acceptance cases.
7. (should-fix) Several POIs conflict with `check_model_card` (`stats.model_poi_mismatch`). Fixed: several POIs only
   without `samples`; with `samples` exactly one `role: poi` equal to `poi` (D6, `stats.model_poi_role`); gap stated.
8. (should-fix) R2 hook gaps. Fixed: adapters `counting-on-off` and `modulation-series` added (§6);
   `modulation_series_fit.py` per-index `toy_seed` added to §1/§9; `run()` builds `random.Random` itself, so an
   additive `rng_factory` is specified; the reading of "EnsembleSpec accepts the model spec" is stated (Q10).
9. (should-fix) Conflicts with R6a. Fixed by following R6a: (a) `source: model-spec` exactly; (b) `action: none` with
   `optional` per item, gradient/properties/generator optional, data hash blocking, constant terms blocking only with a
   cross-dataset statistic; (c) the label comparison is kept only as a refusal of contradictory declarations, and the
   generator returns `Toy(main, aux, theta_gen)` for R6b's toy-signature check (one type for both); (d) `user-supplied`
   mention withdrawn, `component-unclosed` (R6a D6, R8); (e) next free contracts minor version, whoever integrates
   first (§11).
10. (minor) Fixed: `stats.model_spec_version` false-positive risk noted and checked (no committed card carries a new
   field name); `ensemble` required in the spec form only when the model generates toys; `x-vocab` moved onto items as
   in `envelope.json`; unbinned `1e300` sentinel (:90) added to D10/§6; `weighted_events` check made non-tautological
   (D9).

## Step 0 default tools

## Test timings and optional modules
None (no new test module).

## Deferred metamorphic tests
None from R1a. R1b's design (§8) lists the property and metamorphic tests it must add itself or defer to T1.

## Batch runs
None. R1b's toy-CLs agreement study (design §8 item 4, about 1.2×10⁵ toys per ensemble per implementation) is
job-class work for R1b (A9.3, A9.6).

## Open issues
- 2026-12-07 (revision 1) A4 #3 / A6.1: questions Q1–Q8 asked; superseded by the entries below.
- 2026-12-07 user (relayed by the orchestrating agent): coordination points pre-approved ("accept all coordination
  recommendations": the `statistical_model` contract extension and the contracts minor / `CORE_VERSION` bumps as
  outlined), then "auto continue with your recommendation".
- Decided by recommendation (user, 2026-12-07: auto continue with your recommendation):
  - Q1 two forms: card form unchanged; spec form `"schema": "model-spec/1"` (parameters, nll; ensemble when toys), chosen in Python, `schema.required` kept.
  - Q2 versions: contracts minor bump + `MODEL_SPEC_FROM` + capability `stats:model-spec`; `CORE_VERSION` minor bump (one 2.3.0 with R6b if same release); next free number.
  - Q3 data hash: "model-data/1" float64-byte SHA-256 in `core/stats/model_spec.py`.
  - Q4 opaque ledger items: R6a format; optional gradient/properties/generator/constant terms (unless cross-dataset statistic); blocking data hash.
  - Q5 acceptance models: likelihood-limits-shape (restricted), template-fit, covariance-fit vs independent builtin builders with negative controls.
  - Q6 R2 bit-identity: likelihood-limits-shape, counting-on-off, modulation-series; sequential-RNG tools by independent seeds only.
  - Q7 NLL convention: −ln L, float64, declared constants, cross-dataset test.
  - Q8 sentinels: `inf` outside the domain, NaN raises, adapters map `1e300`/`NEG`.
  - Q10 R2 reading: `EnsembleSpec` unchanged; `run_model` + optional `rng_factory` in `run()`.
  - Q11 toy return type: `Toy(main, aux, theta_gen)` shared with R6b's ensemble check; R6a's name wins if it fixes another.
- **Open, flagged (A4 #10, not covered by the pre-approval):** Q9 — install pyhf in the Slurm study environment as a
  third toy-CLs implementation? The R1b acceptance does not need it (harness vs `_toy_cls` on the builtin model).
  Recommendation: no.
- R6a alignment (R6a owns the ledger; its names used): `source: model-spec`; `action: none` + `optional`;
  `component-unclosed`; ensemble check by toy signature reading `Toy`; next-free contracts/`CORE_VERSION` number.
- Still required: the user's confirmation of the design document (A6.1); then step 10/11 by the orchestrating agent.
- Q9 decided (orchestrating agent, 2026-12-07, by recommendation under the user's standing instruction): pyhf is NOT installed in the study environment; the toy-CLs acceptance compares `_toy_cls` with the R2 harness on the builtin model. Installing it would be A4 #10 and is not requested.
