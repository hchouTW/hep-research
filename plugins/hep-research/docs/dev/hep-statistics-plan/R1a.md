# R1a Design document for the shared model specification (extension of `statistical_model.json`)

- Spec: Part B §3.3, §4 R1 (with the R1/R2 rules of §4 R2, §2.3, §3.5–§3.8, §5, §7.1–§7.4)
- Branch / FORK: hepstats/r1a / 1e951bbe380072d70357782955d2e30d22c2a919
- Status: in progress (design written; waiting for the user's confirmation of the design, A6.1, and for the A4 #3
  answer on the contract change; step 8 by the orchestrating agent first, A5.1)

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
  3. The schema engine supports no conditional keywords; all form-dependent rules must be Python rules.
  4. No existing model includes `ln n!`; objective sign/scale conventions differ (−2 ln L, −ln L, +ln L); only
     `core/simcal` has an analytic gradient; none declares float64.
  5. The "numerically computed normalizations" term of R1 does not apply to the unbinned adapter (analytic erf/expm1
     normalizations); it applies to plug-ins such as the positron profile's 16-node Gauss–Legendre bin averages, which
     have no declared error bound.
  6. The existing pyhf comparison (`backend_comparison.py` TOL pointwise 1e-9 + 1e-9·|ΔNLL|) already compares ΔNLL only,
     with a tighter absolute term than R1's 1e-8 + 1e-12·M.
  7. For R2: most existing toy tools (`statistical_toys.py`, `profile_fc`/`profile_cls`, `bb_toys`, `break_scan`,
     `multi-era-fit`) draw from one sequential RNG, not `toy_seed(seed, index)`; only the coverage-grid example,
     `shape_toy_generator`, `unfolding_diagnostics.outer_coverage` and `propagation_fit.run_toys` (numpy) can be
     reproduced bit for bit through `toy_ensemble` (Q6).
  8. `model_card.py` validates any document against `statistical_model.json` and then reads `channels`; a
     spec-form document without channels would raise `KeyError`, so R1b adds a `CardRefused` guard.

## Scope
As specified (a): a design-only package. Deliverable `docs/dev/hep-statistics-plan/R1a-design.md` (development
record; source repository only). No change to `contracts/schemas/`, `contracts/*.py`, `core/`, scripts, SKILL.md or
`core-stats-guide.md`. The schema change, capability and contracts version bump are proposed only (A4 #3; not
pre-approved per the task message), together with Q1–Q8.

## Design
See `R1a-design.md`. Key decisions:
- D1 extend `statistical_model.json` in place; D2 two forms (card form unchanged, new spec form requiring `schema`,
  `parameters`, `nll`, `ensemble`) via top-level `anyOf`; D3 field names avoid existing meanings (`nll`, `parameters`,
  `properties`, `metadata`).
- D4 contracts minor bump with `MODEL_SPEC_FROM` and capability `stats:model-spec`; new fields in older artifacts are
  `stats.model_spec_version` errors; standalone documents carry `"schema": "model-spec/1"`.
- D5 one NLL convention (−ln L, float64) with declared `constants` and `dropped_terms`; D6 parameter table with
  bounds and a reference to the existing `constraints` (one home per auxiliary measurement, keeps
  `stats.duplicate_auxiliary`); `user-supplied` constraint form.
- D7 data hash "model-data/1" over float64 bytes; D8 generator = existing `generate(rng, index)` interface for the
  four ensemble kinds, declared RNG type; D9 tri-state, testable property declarations; D10 `inf` outside the domain,
  never NaN.
- D11 opaque mode and its ledger items; D12 implementation reference (builtin/adapter/plugin/opaque);
  D13 consistency tests against an independent builtin builder with negative controls; D14 `core/stats/model_spec.py`
  without importing `contracts`.
- Schema diff: design §4. Validator rules (16 new codes): design §5. Adapters (6): design §6. Interface: §7.
  Acceptance tests for R1b: §8. R2 hook (`run_model`): §9.
- Applicability conditions: none new (R1 provides the model facts R6 reads, design §10). Ledger items: the five
  opaque-model items of D11 (names [Proposal], to be aligned with R6a).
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

## Independent review

## Step 0 default tools

## Test timings and optional modules
None (no new test module).

## Deferred metamorphic tests
None from R1a. R1b's design (§8) lists the property and metamorphic tests it must add itself or defer to T1.

## Batch runs
None. R1b's toy-CLs agreement study (design §8 item 4, about 1.2×10⁵ toys per ensemble per implementation) is
job-class work for R1b (A9.3, A9.6).

## Open issues
- 2026-12-07 A4 #3 (contract change) and A6.1 (design confirmation): the user must confirm the design and the
  proposed schema/validator/version change before R1b starts. Questions Q1–Q8 with recommendations are in
  `R1a-design.md` §12:
  - Q1 two forms (card form unchanged + spec form) instead of only optional fields — recommend yes.
  - Q2 contracts minor bump + capability `stats:model-spec`; `CORE_VERSION` bump for the new core module per
    hep-computing's convention — recommend contracts bump yes, CORE_VERSION per convention.
  - Q3 data hash in `core/stats` (not `core/canonical`, which would be A4 #2) — recommend `core/stats`.
  - Q4 opaque-model ledger items keep such results `unresolved` at the gate until justified and reviewed; names
    aligned with R6a — recommend yes.
  - Q5 acceptance models: `likelihood-limits-shape`, `template-fit`, `covariance-fit` against independent builtin
    builders with negative controls (pyhf, unbinned optional) — recommend yes.
  - Q6 R2 bit-identity limited to `toy_seed`-based tools; sequential-RNG tools only by independent-seed agreement —
    recommend yes.
  - Q7 NLL convention −ln L with declared constants — recommend yes.
  - Q8 `inf` outside the domain, NaN raises, sentinels mapped in adapters only — recommend yes.
- Coordination with R6a: ledger item names and `source` string of D11 (design §3 D11) depend on R6a's ledger schema.
