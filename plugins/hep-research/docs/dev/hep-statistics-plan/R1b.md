# R1b Shared model specification: implementation and adapters

- Spec: Part B §3.3, §4 R1 (phase 2, order 2.1; depends on R1a); design `R1a-design.md` (confirmed by the user 2026-12-07)
- Branch / FORK: hepstats/r1b / 6c25a9488f55eb42dbb9ec8921ff75a41c1ea7b9
- Status: done-ready-for-review (step-8 review resolved; toy-CLs verdict pass; integration 9f95ea549 (R6b) merged and
  the 3.33.0 version move redone at 89c733369; static-final and units-final2 complete at the merge commit).

## Current state check

- Search commands (worktree `plugins/hep-research`):
  - `rg -n "model_card|statistical_model|check_model_card|model_provenance_missing" contracts adapters skills core examples tests --glob '!release-manifests/**'`
  - `rg -n "CONTRACTS_VERSION|KNOWN_CAPABILITIES|CORE_VERSION" contracts/__init__.py core/__init__.py`;
    `rg -n '"3\.31\.0"' --glob '!release-manifests/**' .` (fixtures, templates, `make_artifacts.py` constants)
  - `rg -n "shape_toy_generator|shape_q_evaluator|_ShapeModel|_ll_naive|_ll_bb|def model_fn|def nll|def generate" core skills adapters examples`
  - `rg -n "toy_seed|EnsembleSpec|ToyFailure" core/stats/toy_ensemble.py`; `grep -n HELPERS tests/skills/hep_statistics/test_core_stats_guide.py`;
    `grep -n NO_CLI tests/skills/hep_statistics/test_cli_input_fuzz.py`; `grep -n '"stats"' -A12 core/OWNERS.json`
- Existing implementations found (at FORK):
  - The R1a findings hold unchanged (`R1a.md` Current state check): the card schema with top-level `required`, the
    seven `check_model_card` codes, no executable model layer, the adapters' wrapped functions at the lines R1a lists.
  - `contracts/__init__.py`: `CONTRACTS_VERSION = "3.31.0"` (R7a); 3.32.0 is assigned to R6b by the orchestrator, so
    R1b takes 3.33.0. `core/__init__.py`: `CORE_VERSION = "2.2.0"`.
  - `core/stats/toy_ensemble.py`: `run(spec, generate(rng, index), evaluate)` builds `random.Random(toy_seed(seed, i))`
    itself; there is no `rng_factory` and no `run_model` yet (both R2).
  - `examples/stats-benchmarks/coverage-grid/run.py` `profile_coverage`: the toy draw is a lambda.
  - `skills/hep-statistics/references/core-stats-guide.md`: quick load 21,402 of 21,500 B (98 B headroom).
- Differences from the spec's "Current state": none beyond R1a's.

## Scope

As specified, narrowed in four places (all recorded under Open issues):
- the `modulation-series` adapter (design §6, "for R2") is transferred to R2: its toys are the tool's per-index
  `default_rng(toy_seed(seed, i))` streams, which need the `rng_factory` path of `toy_ensemble` that R2 adds (scope
  transfer recorded after the step-8 review; the orchestrator carries it in the progress file). The
  `tail_extrapolation` plugin adapter needs neither `run_model` nor `rng_factory` and was built after the review
  (`tail-extrapolation`, all four families including the plugin). The R1 acceptance (at least three models) is met by
  five models;
- the `template-fit` adapter provides the NLL only (no toy generator);
- the `covariance-fit`, `unbinned-gauss-exp`, `pyhf-workspace` and `counting-on-off` adapters live in the modules they
  wrap (no new `skills/hep-statistics/scripts/model_spec_adapters.py`, which would need a Skill-scripts line in the
  budget-limited guide);
- the toy-CLs comparison uses the builtin's own generator and fits in the study script instead of R2's `run_model`.

## Design

Implemented as `R1a-design.md` §3-§8; deviations below.

Files:
- `core/stats/model_spec.py` (new, standard library only; owner hep-statistics in `core/OWNERS.json`): `SCHEMA`,
  `ModelSpecError`, `ModelEvaluationError`, `Parameter`, `Toy(main, aux, theta_gen)`, `Binding`, the adapter registry
  (`register_adapter`, `registered_adapters`), `normalize_blocks`, `data_sha256` (model-data/1), `ModelSpec` (`theta`,
  `nll` = -ln L, +inf outside the domain, NaN raises; `magnitude`; `gradient`, `hessian` return None; `toy_generator`
  for the four ensemble kinds; `aux_obs`; `data_sha256`; `ledger_items`), builtins `binned-poisson` (code4 Gaussian,
  log-normal and Poisson constraints, own conditional fit for the conditional kinds), `binned-poisson-bb` (per-bin
  Barlow-Beeston profiling by bisection) and `gaussian-chi2/<constant|line|broken-power-law>`, `from_document`,
  `from_callable` (opaque).
- `core/stats/model_adapters.py` (new): `likelihood-limits-shape` (card to shape input; generator wraps
  `shape_toy_generator`, all four kinds; under `unconditional-prior` the nuisance entries of `theta_gen` are None,
  since the tool draws them per toy and does not return them) and `template-fit` (`_ll_naive`, `_ll_bb`; `NEG` to inf).
- Adapters registered at import by the modules they wrap: `covariance_fit.py` (`covariance-fit`: chi2/2 from
  `model_fn` and the subspace, model named in `metadata.provenance.covariance_fit_model`, constraints from the
  provenance, multivariate-normal plug-in generator on `numpy-pcg64`; `tabulated-grid` refused),
  `adapters/unbinned-fit/assets/unbinned_fit.py` (`unbinned-gauss-exp`; `1e300` to inf), `adapters/pyhf-combine/assets/model_card.py`
  (`pyhf-workspace`, -logpdf, pyhf imported lazily, constants `full`), `examples/stats-benchmarks/coverage-grid/run.py`
  (`counting-on-off`; the lambda moved into `counting_draw(rng, s, b, sig)` without changing the draw order).
- Contracts 3.33.0: `statistical_model.json` drops its top-level `required` and gains `schema`, `mode`, `parameters`,
  `nll`, `generator`, `properties`, `metadata` and the constraint form `user-supplied`; `contracts/validate.py`
  `check_model_form` (card or spec form chosen in Python; a missing field keeps `schema.required` with the same path
  and message; `SHAPE_ERRORS` stop the semantic rules), `check_model_spec` (every §5 code), `_gate_model_spec`
  (publication gate `stats.model_data_hash_missing`), called from `validate_artifact` after the v2_2 overlay, from
  `_stat_semantics` after `check_model_card` and from `publication_gate` after `model_provenance_missing`. No overlay
  file (`_v3_33` not needed). Capability `stats:model-spec`; `MODEL_SPEC_FROM = "3.33.0"`.
- Fixtures regenerated with `tests/contracts/make_fixtures.py`; templates and six `make_artifacts.py` constants moved to
  3.33.0; `CORE_VERSION` 2.3.0; `core-stats-commands.md` gains the section "Model specification (`model_spec.py`)";
  `HELPERS` and `NO_CLI` registries updated. SKILL.md and `core-stats-guide.md` untouched (quick load 21,402 B).

Applicability conditions and ledger items: as design §10; `ledger_items()` returns the D11 items in the R6a item form
(`source: model-spec`, `result: not-checked`, `action: none`, `optional` flag); they reach results only once R6b's
ledger exists (deferred test below).

Deviations from the design:
1. `from_document(..., dataset=None)` and `nll(theta, dataset=None)` instead of `data=`: the naming check forbids the
   bare name `data`. The data blocks are `ModelSpec.blocks` (not `.data`).
2. `from_callable` gains `kinds=`, `constants=` and `dataset=` (the opaque model must state what its generator
   supports and which constants it drops for the ledger).
3. Adapter placement (D14): no `skills/hep-statistics/scripts/model_spec_adapters.py`; see Scope.
4. `template-fit` without a generator; `modulation-series` transferred to R2. The `template-fit` Barlow-Beeston
   adapter returns +inf at a yield of exactly 0 although the table's bound is 0 inclusive: `template_fit._ll_bb` is
   discontinuous there (Open issues).
5. Toy-CLs study (design §8 item 4): `run_model` of R2 does not exist; the twin side uses `ModelSpec.toy_generator`
   and newton_fit fits of the builtin's NLL in `studies/R1b/toy_cls.py`. m = 10 (two cards, five points each)
   instead of the example 20; N per point from the design's formula. Toy CLs is compared on `likelihood_limits`'
   shape model only, because it is the one tool among the acceptance models that computes CLs (`template_fit` and
   `covariance_fit` report fits and intervals, not CLs); the other models are covered by the deterministic Delta NLL,
   MLE and interval rules.
6. Visible change for old artifacts (within the pre-approved D4 outline; corrected after the step-8 review, which
   found the first statement too narrow): a card that already carried a key the spec form now declares changes
   outcome. An object-valued `metadata` or `properties`, or `schema: "model-spec/1"`, turns a valid 3.31 card into
   `stats.model_spec_version` (error); a non-object `metadata`, `parameters` or `nll` gives `schema.type`, a shape
   error that suppresses the statistical semantic findings (`stats.coverage_untyped`, `stats.capability_not_declared`
   disappear); `mode: "fast"` gives `schema.enum` and `stats.model_spec_version`. 140-case comparison
   (`out_fork2.json`, `out_head2.json`): the 91 cases without these keys identical, 47 of the 49 probe cases changed
   as stated. Cards without these keys keep their findings; a missing field is still `schema.required`, listed after
   the schema findings (`check_model_form` runs after the schema pass). `contracts/vocab/core.json` changes only in
   `contracts_version`.
7. `data_sha256` hashes the float64 bytes: -0.0 and 0.0 hash differently (3 and 3.0 alike); documented in
   `core-stats-commands.md`.

## Verification

- Baseline: static checks at FORK run as the Slurm check campaign `static-fork` (Batch runs; not on the login node,
  user preference 2026-12-07). Outcome baseline for the contract change: 98 validation cases at FORK
  (`$HUB/.hepstats/R1b/evidence/out_fork.json`, script `r1b_outcomes.py`): contract versions 2.2.0, 3.30.0, 3.31.0,
  strict and not, artifacts and standalone cards from `tests/adapters/test_sr_cr_model_card.py`'s `card()` with every
  required field removed, a duplicate auxiliary, a wrong POI type, a prior constraint and the D4 probe. Targeted
  modules (146, about 2,733 s by `tools/module_timings.json`, above the 300 s login-node budget): campaign `units-fork`.
- Tests (login node, lrun, Python 3.13.18, NumPy 2.4.6, SciPy 1.17.1, Hypothesis 6.155.7):
  - `tests/core/test_model_spec_consistency.py` 10 tests OK (1.0 s): R1 acceptance on five models
    (evidence `$HUB/.hepstats/R1b/evidence/consistency.txt`; table in VALIDATION HEPSTATS-R1B-MODEL-SPEC):
    Delta NLL within 1e-8 + 1e-12 M at 20 points each (largest ratio to the tolerance 1.9e-5; total tolerance at most
    1.32e-8, below the 0.005 floor), negative controls fail by 6.9e6 to 2.0e8 times the tolerance, MLEs within
    2.15e-4 sigma, M1 profile-interval endpoints within 0.01 sigma, cross-dataset constants and a mis-declared
    constant caught, independence of the builtins (`ast`), the study script's partial runs merge to the whole.
  - `tests/core/test_model_spec.py` 26 tests: 25 OK, 1 skipped (pyhf absent) (0.7 s): closed-form oracles
    (single-bin Poisson, two-point chi2), refusals, toys of every kind, `counting-on-off` toys equal to
    `counting_draw`, ledger items, opaque mode, Hypothesis property tests with mis-declared copies.
  - `tests/contracts/test_model_spec_contract.py` 15 tests OK: old outcomes, spec form, version gate (also strict),
    capability warning, a positive and a negative case per new code, the gate rule, `model_card.py` refusal.
  - Outcome comparison after (`out_head.json`): 91 of 98 identical; the 7 differences are all the D4 probe
    (`schema.type` at `$.extension.likelihood.model_card.metadata`). The committed card artifact
    `examples/ml-classifier-to-inference/output/artifacts/statistical_result.json` validates with identical (empty)
    findings at FORK and HEAD code, strict and not.
  - Coverage-grid `profile_coverage` output identical to FORK (md5, 300 toys).
  - Toy-CLs study: preregistered (`studies/R1b/toy_cls.prereg.json`); smoke run (toys 0-5, verdict inconclusive as
    expected for short counts; q_obs of the two implementations differ by at most 1.4e-14). Pilot estimates (old
    implementation, 1000 toys per ensemble, seed 777) and the per-point toy counts are in the preregistration. Micro-
    benchmark: 3.0 ms (old) and 3.8 ms (twin) per toy; about 0.76 M toy evaluations, about 45 CPU-minutes.
- Full checks (after, login node, at 918e88722 / 993d5fb3e): `check_layering` ok; `check_wiring --since FORK` no
  findings; `skill_scripts --check` ok after regeneration; `reference_inventory --check` ok after regeneration (line
  numbers in `core-stats-commands.md`); `capability_map --check` ok; `check_instruction_text` no findings;
  `check_routing_static` ok; `measure_entrypoints --no-cli`: hep-statistics quick load 21,402 B, unchanged;
  `insert_interpreter_guard.py --check` no problems; `check_naming.py --base BASE_COMMIT`: two new findings
  (`new`, `cf` in tests and the study) renamed, then one (`pts`) renamed; final rerun under Batch runs' notes;
  `tests.tools.test_shipped_links` OK. Static checks at HEAD: campaign `static-head`; targeted modules at HEAD
  (the 146 plus the three new ones): campaign `units-head`.

- Step 8 rework (login node, lrun, at f59005c32): `tests/core/test_model_spec.py` 35 tests, 34 OK, 1 skipped (pyhf);
  `tests/core/test_model_spec_consistency.py` 11 tests OK (evidence `$HUB/.hepstats/R1b/evidence/consistency2.txt`);
  `tests/contracts/test_model_spec_contract.py` 15 OK; `tests.skills.hep_statistics.test_tail_extrapolation`,
  `test_core_stats_guide`, `tests.tools.test_shipped_links`: 28 tests OK (138 s). Outcome comparison with the review's
  probe classes: `out_fork2.json` / `out_head2.json`, 140 cases, 93 identical (the 91 earlier cases and the two
  standalone object probes), 47 changed as stated in deviation 6. `check_naming --base BASE_COMMIT` no new findings
  (`naming2.json`); `check_layering`, `check_wiring --since FORK`, `skill_scripts --check`, `reference_inventory
  --check` (regenerated), `capability_map --check`, `check_instruction_text`, `insert_interpreter_guard --check`:
  all pass. Study smoke run (toys 0-5) at the fixed code: counts identical to the run before the fixes.

## Independent review

Step 8 (orchestrator's independent reviewer, 2026-12-07): nothing blocking; the deterministic R1 acceptance holds with
a wide margin (BB formula verified to 1.1e-13, tolerance implemented as §4 R1, consistency test independent,
preregistration sound). Probes: `/var/tmp/hepstats-59527/r1b-review/chk1-3.py`. Findings and resolutions:

| # | Finding | Resolution |
|---|---|---|
| 1 | `template-fit` adapter refused a yield of exactly 0 (`v <= 0`) although the bound is 0 | `v < 0`; boundary points (each lower-bounded parameter on its bound) added to the Delta NLL rule. Naive agrees at 0. Barlow-Beeston: `template_fit._ll_bb` is discontinuous at exactly 0 (it leaves a template with p = 0 out of the per-bin profiling and drops its MC term sum (m ln m - m), 595.75 for the M3 signal template; tool -1259.14 vs limit -1854.89); the adapter keeps y > 0 there (+inf, documented) and M3 compares at the tool's clamp 1e-9, asserting the refusal; recorded under Open issues |
| 2 | `likelihood-limits-shape` rounded non-integer counts | `_count` refuses them (`ModelSpecError`) at build and in `nll(dataset=...)`; test |
| 3 | `generator.provides: false` and `generator.kinds` ignored (D8) | `_declared_generator` applies both; a declared kind the implementation cannot generate is refused; tests |
| 4 | Backward-compatibility statement too narrow | Whole class stated in the CHANGELOG amendment, VALIDATION HEPSTATS-R1B-MODEL-SPEC-REVIEW, the contracts history comment and deviation 6; seven probe classes added to `r1b_outcomes.py` (140 cases: 91 unchanged, 47 of 49 probes changed as stated) |
| 5 | Log-normal and Poisson constraint forms untested; Poisson unconditional-prior draw an undeclared prior | Closed-form oracles for both forms; the draw is documented (scale prior 1/f, shape tau a; flat prior would give tau a + 1) in the module docstring and `core-stats-commands.md`, and tested (20,000 draws: mean and variance) |
| 6 | Design-§6 adapters deferred | `tail-extrapolation` adapter built (`tail_extrapolation.py`; plugin loading factored into `_load_plugin`, behaviour unchanged); test against `_fit`'s NLL at its MLE for three families; `modulation-series` transferred to R2 (Scope, Open issues) |
| 7 | Why toy CLs only on `likelihood_limits` | Stated (deviation 5): the only CLs tool among the acceptance models |
| 8 | Profile interval only for M1 | M4 slope interval added (endpoints within 0.01 sigma) |
| 9 | M5 twin MLE started at the old MLE | Every twin starts at its own init; M5 within 1.2e-5 sigma |
| 10 | -inf NLL, NaN theta, family vs builtin | -inf NLL raises `ModelEvaluationError`; `nll.family` must match the builtin's family; tests. NaN theta: raising was tried and reverted (9e457c6b0): `newton_fit` reaches NaN points and needs +inf to reject them (toy-CLs pilot job 8219187: 48 failed fits); a NaN parameter is +inf, documented and tested |
| 11 | Re-registration compared only `__qualname__` | Compares (`__module__`, `__qualname__`); test |
| 12 | Finding order from `check_model_form` | Noted (deviation 6, contracts history) |
| 13 | `core.json` | Noted: only `contracts_version` changed |
| 14 | -0.0 hash, `from_document` signature, counting-on-off | Hash note in deviation 7 and the reference; signature with `*` and `from_callable`'s keywords; `counting-on-off` and `tail-extrapolation` named in `core-stats-commands.md` |

Found while fixing: three `Binding(...)` calls (the `binned-poisson-bb` builtin, the `template-fit` and
`pyhf-workspace` adapters) passed their fields shifted by one position, so `gradient` was `()` (a call would raise) and
`rng` was wrong; fixed, with a test of the fields.

## Step 0 default tools

## Test timings and optional modules

- New modules (login node, lrun): `tests.core.test_model_spec_consistency` 1.0 s, `tests.core.test_model_spec` 0.7 s,
  `tests.contracts.test_model_spec_contract` about 1 s. Optional: `tests.core.test_model_spec` has one test that needs
  pyhf (`pyhf-workspace` adapter; skipped here, Q9: pyhf not installed); Hypothesis optional (property cases skip).

## Deferred metamorphic tests

- Ledger propagation (four-part set, part 4): the model-spec ledger items reaching a statistical-result through
  `result_artifact.py` need R6b's ledger; deferred to R6b / T1.
- For T1: invariance of Delta NLL and the MLE under a permutation of the parameter table (mapping theta), and of
  `data_sha256` under reordering of the data-block mapping.

## Batch runs

| Request | Campaign | Kind | Commit | Items (chunks) | Resources | Status |
|---|---|---|---|---|---|---|
| R1b-static-fork-1 | static-fork (`MODE=check`, `--layout static --shards 1 --jobs 2`, step-2 baseline) | full | FORK 6c25a9488 | 1 (1) | 8 CPU, 16000 MB, 02:00:00, edr1-al9_short_serial, at most 48 core-hours | completed (job 8218282) |
| R1b-units-fork-2 | units-fork (`MODE=modules`, baseline) | pilot (c0000) | FORK 6c25a9488 | 146 modules of `$HUB/.hepstats/R1b/units-fork.list` (37 chunks of 4) | 1 CPU, 2000 MB, 01:00:00 | pilot completed (job 8218286, 289 s, max RSS 128 MB) |
| R1b-static-head-3 | static-head (`MODE=check`, step 7) | full | 993d5fb3e | 1 (1) | 8 CPU, 16000 MB, 02:00:00 | completed (job 8218283); superseded by static-head2 (code changed after step 8) |
| R1b-units-head-4 | units-head (`MODE=modules`, after) | pilot (c0000) | 993d5fb3e | the same 146 plus `tests.core.test_model_spec`, `tests.core.test_model_spec_consistency`, `tests.contracts.test_model_spec_contract` (149; 38 chunks of 4; `units-head.list`) | 1 CPU, 2000 MB, 01:00:00 | pilot completed (job 8218287, about 283 s); superseded by units-head2, no full run |
| R1b-toy-cls-5 | toy-cls (`MODE=study`, `studies/R1b/toy_cls.py` with `toy_cls.prereg.json`) | pilot (c0000) | 993d5fb3e | toy indices 0-60,211 (61 chunks of 1,000; a chunk runs every point whose count exceeds its start) | 1 CPU, 2000 MB, 01:00:00 | pilot completed (job 8218288, 71 s); superseded by toy-cls2, no full run |
| R1b-units-fork-6 | units-fork | full, chunks c0001-c0036 | FORK 6c25a9488 | the remaining 142 modules | 1 CPU, 2000 MB, 00:30:00 (pilot 289 s for the largest chunk: about 6x headroom), all at once | completed (job 8219133) |
| R1b-static-head2-7 | static-head2 (`MODE=check`, step 7 after the step-8 fixes) | full | f59005c32 | 1 (1) | 8 CPU, 16000 MB, 02:00:00 | completed (job 8219173) |
| R1b-units-head2-8 | units-head2 (`MODE=modules`, after the fixes) | pilot (c0000) | f59005c32 | the 149 modules of `units-head.list` (38 chunks of 4) | 1 CPU, 2000 MB, 01:00:00 | pilot completed (job 8219177, 294 s, max RSS 96 MB); superseded by units-head3 (NaN fix), no full run |
| R1b-toy-cls2-9 | toy-cls2 (`MODE=study`, the same preregistration) | pilot (c0000) | f59005c32 | toy indices 0-60,211 (61 chunks of 1,000) | 1 CPU, 2000 MB, 01:00:00 | pilot completed (job 8219187, 75 s, max RSS 37 MB): 48 failed twin fits (NaN parameters, see below); superseded by toy-cls3, no full run |
| R1b-static-head3-10 | static-head3 (`MODE=check`, final code) | full | 3c678cb36 | 1 (1) | 8 CPU, 16000 MB, 02:00:00 | completed (job 8219279): 29 pass, 1 fail (reference_inventory, stale), 2 skip; see below |
| R1b-units-head3-11 | units-head3 (`MODE=modules`) | full, all chunks c0000-c0037 (the same module set piloted twice: 283 s and 294 s) | 3c678cb36 | the 149 modules of `units-head.list` | 1 CPU, 2000 MB, 00:30:00, all at once | completed (job 8219315): 148/149 OK; one timeout-only failure, see below |
| R1b-toy-cls3-12 | toy-cls3 (`MODE=study`, the same preregistration) | full, all chunks c0000-c0060 (study piloted twice: 71 s and 75 s, max RSS 37 MB) | 3c678cb36 | toy indices 0-60,211 | 1 CPU, 1000 MB, 00:15:00, throttle 50 | 61/61 chunks done (job 8219353); merge refused (chunks with different keys, A4 #14), superseded by toy-cls4 |
| R1b-toy-cls4-13 | toy-cls4 (`MODE=study`, the same preregistration; the study writes the full key set) | full, all chunks c0000-c0060 (piloted three times) | 8187183892 | toy indices 0-60,211 | 1 CPU, 1000 MB, 00:15:00, throttle 50 | completed (job 8219502), 61/61 chunks, merged complete; verdict pass |
| R1b-static-final-14 | static-final (`MODE=check`, `--layout static --shards 1 --jobs 2`, at the merge with R6b) | full | 89c733369 | 1 (1) | 8 CPU, 16000 MB, 02:00:00, edr1-al9_short_serial, at most 48 core-hours | completed (job 8220907, 469 s, max RSS 1777 MB): 30 pass, 0 fail, 2 skip, identical to static-fork; see below |
| R1b-units-final-15 | units-final (`MODE=modules`, at the merge with R6b) | full, all chunks | 89c733369 | the 151 modules of `$HUB/.hepstats/R1b/units-final.list` (`units-head.list` plus `tests.contracts.test_applicability_contracts` and `tests.core.test_applicability_tools`; `tests.contracts.test_reconstruction_old_recipes` was already in it; 38 chunks of 4) | 1 CPU, 2000 MB, 00:30:00 (sized from units-head3: largest chunk under 300 s), edr1-al9_short_serial, at most 39 core-hours | withdrawn: rejected by the orchestrator (A9.5: a new module set needs a pilot first); replaced by units-final2 |
| R1b-units-final2-16 | units-final2 (`MODE=modules`, at the merge with R6b; the 151-module set is new, so a pilot first) | pilot (c0000) | 89c733369 | the 151 modules of `units-final.list`, now sorted longest first (timings: units-head3 logs, plus R6b's units-head2 for `test_applicability_tools` 18.8 s and `test_applicability_contracts` 0.4 s; `$HUB/.hepstats/R1b/units-final.timings.json`); 38 chunks of 4, c0000 estimated 330 s of test time | 1 CPU, 2000 MB, 01:00:00 (S6 pilot), edr1-al9_short_serial | pilot completed (job 8220928, 579 s, max RSS 256 MB, 4/4 modules OK) |
| R1b-units-final2-17 | units-final2 | full, chunks c0001-c0037, all at once (throttle 38) | 89c733369 | the remaining 147 modules of `units-final.list` | 1 CPU, 2000 MB, 00:30:00 (the pilot chunk c0000 holds the four longest modules, 579 s: every other chunk is shorter, so at least 3x headroom; memory about 8x), edr1-al9_short_serial, at most 39 core-hours | completed (job 8222380): with the pilot, 38/38 chunks, 148/151 modules OK, 2,675 tests; see below |

The module list: every test module that imports a changed file (`contracts`, `validate`, `covariance_fit`,
`unbinned_fit`, `model_card`, the coverage-grid example, `likelihood_limits`, `template_fit`) or reads a moved fixture,
template or `make_artifacts.py` constant; about 2,733 s by `tools/module_timings.json` (six modules without a timing),
sorted longest first, so the pilot chunk c0000 is the largest (four modules, about 734 s by the timings: about 1,100 s
expected at R7a's 1.47 ratio). Study sizing: c0000 runs all ten points (40 toy evaluations per index, about 3.4 ms each:
about 140 s expected); total about 0.76 M toy evaluations, about 45 CPU-minutes. Next steps are in
`$HUB/.hepstats/jobs/R1b/resume.json`.

After the step-8 fixes (f59005c32): the FORK campaigns stay valid. The HEAD campaigns at 993d5fb3e are superseded
(static-head, units-head) and re-prepared at f59005c32 (static-head2, units-head2). The study is re-run as toy-cls2 at
f59005c32 with the same preregistration, because the fixes touch its code path: `ModelSpec.nll` now raises
`ModelEvaluationError` for a NaN parameter (it returned +inf, which a fit could step through silently), the shape
adapter's count handling changed (identical for the integer counts the study uses), and `toy_cls.py` now counts a
`ModelEvaluationError` inside a fit as a failed fit (the preregistered failure policy). A 5-toy smoke run gives counts
identical to the pre-fix code, but bit-identity of the whole run is not guaranteed, so the 993d5fb3e pilot (job
8218288) is kept only as a timing reference.

Evidence (A9.6), 2026-12-07:
- static-fork (job 8218282, FORK 6c25a9488; `batch-campaign-R1b-static-fork-978dc789eab1`) and static-head2 (job
  8219173, f59005c32; `batch-campaign-R1b-static-head2-0a0a64558870`): `run_all_checks.py --layout static` 30 pass,
  0 fail, 2 skip on both sides; every check has the same status. The only code change after f59005c32 is the
  NaN-parameter line of `ModelSpec.nll` (and its test, reference sentence, CHANGELOG and VALIDATION notes);
  static-head3 reruns the checks at 3c678cb36.
- units-fork (pilot job 8218286, full job 8219133; `batch-campaign-R1b-units-fork-0714c64f573c`): collected by block
  7, 37/37 chunks; `units-fork.merged.json` status complete, modules 146, modules_ok 146, modules_failed 0,
  modules_timed_out 0, no problems; 2,559 tests in the module logs; largest chunk 289 s, max RSS 315 MB. This is the
  FORK baseline for the per-module comparison with units-head3.
- toy-cls2 pilot (job 8219187, f59005c32): 48 failed twin fits in the M1 b ensembles (7 to 12 of 1,000 per point,
  above the preregistered 0.001; none in the 993d5fb3e pilot, job 8218288). Cause: the step-8 change that made
  `ModelSpec.nll` raise for a NaN parameter; `newton_fit` reaches NaN points through inf arithmetic in a step and
  rejects them as +inf. Reverted in 9e457c6b0 (a NaN parameter is +inf again; a NaN or -inf NLL still raises); chunk
  c0000 rerun on the login node gives counts identical to the 993d5fb3e pilot in all 120 fields, 0 failed. Hence new
  campaigns at 3c678cb36: static-head3, units-head3 and toy-cls3, the last two as full requests without another
  pilot because the module set and the study are unchanged and were each piloted twice. The superseded pilots are kept
  as timing references.

- static-head3 (job 8219279, 3c678cb36; `batch-campaign-R1b-static-head3-fa76ad78fab3`) against static-fork:
  29 pass, 1 fail, 2 skip at HEAD against 30 / 0 / 2 at FORK; the only differing check is `reference_inventory`
  ("the committed inventory is stale"). Cause: `docs/reference-inventory.json` and `.md` record the commit that last
  changed each reference, and the NaN-parameter commit 9e457c6b0 changed `core-stats-commands.md` without
  regenerating them. Fixed in the record commit after 3c678cb36 (inventory regenerated; `reference_inventory.py
  --check` passes on the login node). Every other check has the FORK status. No module of `units-head.list` reads
  the inventory.
- Commits after 3c678cb36 (the units-head3 and toy-cls3 campaign commit) change no executed code: the regenerated
  reference inventory (documentation), two comments in `studies/R1b/toy_cls.py` (lines 75 and 91 said a NaN
  parameter raises; now "a NaN or -inf NLL inside the fit") and this record. The running campaigns stay valid for the
  branch head.

- units-head3 (job 8219315, 3c678cb36; `batch-campaign-R1b-units-head3-4983f753c7cf`), merged: status complete, 149
  modules, 148 OK, 1 failed, 0 timed out. Per module against units-fork (last "Ran N tests" and final status line
  of every log): the 146 common modules have the same test counts (2,559 tests); 145 have the same status. The three
  new modules exist only at HEAD (`test_model_spec_contract` 15 OK, `test_model_spec` 35 OK 1 skipped,
  `test_model_spec_consistency` 11 OK; 2,620 tests in all). `tests.skills.hep_detector.test_hep_detector_audit`:
  51 tests at both commits, OK at FORK, two failures at HEAD. Both are the 10 s subprocess limit
  (`TIMEOUT_S = 10`) of `test_f04_scripts_report_a_run_status_and_a_label`, for `build_response.py` and
  `cherenkov_time_imaging.py`, which are unchanged between FORK and HEAD (the second takes 2.7 s on the login node).
  Login-node reruns of the module at HEAD with lrun: the first had one failure (output not kept), the next two were
  OK. Classified as a load-dependent timeout, not an R1b change.
- The study script is imported by no test module except `tests/core/test_model_spec_consistency.py` (StudyScript;
  `rg 'studies/R1b'` over tests, core, skills, adapters, examples and tools). units-head3 and static-head3 at
  3c678cb36 therefore stay valid for the model code. The study change in 8187183892 is rechecked by that module on
  the login node (11 OK, with the new disjoint-chunk check).
- toy-cls3 (job 8219353): all 61 chunks finished on the first attempt, but block 7 refused the merge
  (`merge.combine_failed: chunk results have different keys`, A4 #14). Each chunk wrote only the keys of the points
  its toy range covers, and `batch_campaign.py` sums keys only over identical key sets (`hepstats_job.py`: "the result
  is additive"; no key-union combine is documented). The orchestrator decided by recommendation: fix the study's
  output shape, no hand merge. 8187183892: `run()` starts from all keys of the grid at 0. Toy generation, seeds,
  counts, failure policy and verdict rule are unchanged, and the preregistration is byte-identical. A rerun of the
  range of c0060 gives the same 12 covered counts as toy-cls3 and 0 for the other 108 keys. toy-cls4 reruns the study
  at 8187183892.
- Cross-check only; the verdict comes from toy-cls4's merged file: summing the toy-cls3 chunk outputs key by key on
  the login node (`$HUB/.hepstats/R1b/evidence/xsum3.json`, verdict `xverdict3.json`) gives every point its
  preregistered toy count. The verdict would be pass (z = 2.807): every |dCLs| is below its bound, the largest ratio
  is 0.33 (M1 mu = 2.1: 0.0020 against 0.0060), every q_obs check holds and no fit failed.

- toy-cls4 (job 8219502, 8187183892; `batch-campaign-R1b-toy-cls4-7e188629c76e`): 61/61 chunks, merged status complete,
  no problems or provenance warnings. Preregistered verdict computed from `toy-cls4.merged.json` only
  (`$HUB/.hepstats/R1b/evidence/verdict_toy_cls4.json`): **pass**, z = 2.807, m = 10.

| Model | mu | N per ensemble | CLs old | CLs twin | abs dCLs | sigma_comb | bound z sigma | ratio | q_obs (old) | abs dq_obs | failed fraction |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M1 | 1.3 | 3,469 | 0.4371 | 0.4439 | 0.0068 | 0.0121 | 0.0340 | 0.20 | 0.0437 | 1.4e-14 | 0 |
| M1 | 1.5 | 5,992 | 0.3281 | 0.3270 | 0.0011 | 0.0087 | 0.0244 | 0.05 | 0.2824 | 1.4e-14 | 0 |
| M1 | 1.7 | 9,876 | 0.2191 | 0.2239 | 0.0048 | 0.0060 | 0.0168 | 0.29 | 0.7103 | 0 | 0 |
| M1 | 1.9 | 18,507 | 0.1459 | 0.1449 | 0.0010 | 0.0037 | 0.0104 | 0.10 | 1.3082 | 1.4e-14 | 0 |
| M1 | 2.1 | 35,412 | 0.0878 | 0.0858 | 0.0020 | 0.0021 | 0.0060 | 0.33 | 2.0589 | 0 | 0 |
| M2 | 0.6 | 4,047 | 0.5810 | 0.5708 | 0.0102 | 0.0169 | 0.0475 | 0.22 | 0.0690 | 7.1e-15 | 0 |
| M2 | 1.0 | 8,012 | 0.3367 | 0.3342 | 0.0025 | 0.0099 | 0.0277 | 0.09 | 0.5764 | 7.1e-15 | 0 |
| M2 | 1.4 | 16,259 | 0.1683 | 0.1718 | 0.0035 | 0.0051 | 0.0144 | 0.25 | 1.4925 | 7.1e-15 | 0 |
| M2 | 1.7 | 28,877 | 0.0911 | 0.0922 | 0.0011 | 0.0029 | 0.0081 | 0.13 | 2.3996 | 0 | 0 |
| M2 | 2.0 | 60,212 | 0.0490 | 0.0498 | 0.0008 | 0.0015 | 0.0042 | 0.19 | 3.4657 | 0 | 0 |

  The merged counts equal the toy-cls3 key-sum cross-check in all 120 fields (same verdict). VALIDATION
  HEPSTATS-R1B-TOY-CLS. With this, both parts of the R1 agreement rule hold: deterministic agreement on five models
  and toy CLs on the two shape cards.

## Open issues

- Contracts version: 3.33.0 as assigned (3.32.0 reserved for R6b). Expected merge conflicts with R6b, to resolve at
  integration: `CONTRACTS_VERSION` and the history comment block of `contracts/__init__.py`, `KNOWN_CAPABILITIES`, the
  regenerated fixtures (rebuild with `tests/contracts/make_fixtures.py` after merging), `contracts/vocab/core.json`
  `contracts_version`, the template and `make_artifacts.py` constants, `publication_gate` lines next to
  `model_provenance_missing`, and possibly `CORE_VERSION` 2.3.0 (identical value if R6b also bumps it).
- Q9 honoured: pyhf is not installed; the `pyhf-workspace` adapter is untested here (its test skips).
- Deferred to R2: `modulation-series` adapter (needs `rng_factory` for `numpy-pcg64` per-index streams) and the
  `tail_extrapolation` plugin adapter; `template-fit` toy generator. No R1 acceptance item depends on them.
  Update after the step-8 review: the `tail_extrapolation` plugin adapter is built in R1b (`tail-extrapolation`);
  **scope transfer to R2**: the `modulation-series` adapter (design §6) and the `template-fit` toy generator.
- Pre-existing tool behaviour (not changed by R1b; for R7b or the maintainer): `template_fit._ll_bb` at a yield of
  exactly 0 omits that template's MC term (sum over bins of m ln m - m), a jump of 595.75 in -ln L on the M3 card;
  the tool's fits clamp at 1e-9 and never evaluate 0, but `_hessian_cov` steps near a small yield could cross it.
  The `template-fit` BB adapter returns +inf at exactly 0.
- The R1 phase-2 gate condition "≥ 3 existing models consistent through the adapters" is met: deterministic
  agreement on five models, and the toy-CLs study passes (toy-cls4, Batch runs; VALIDATION HEPSTATS-R1B-TOY-CLS).
- Integration: R6b goes into integration first (it moves fixtures and templates to 3.32.0); then R1b takes
  integration in and redoes the 3.33.0 version move on top (fixtures with `make_fixtures.py`, templates,
  `make_artifacts.py` constants, `contracts/vocab/core.json`).

## Integration with R6b (block 4)

- The orchestrator started `git merge --no-ff hepstats/integration` (9f95ea549, R6b, contracts 3.32.0) in this
  worktree: 166 conflicted files. Resolved in merge commit 89c733369 under the orchestrator's rules 1-6:
  - 143 contract fixtures, the five asset/template JSONs (`hep-authoring`, `hep-citations`, `hep-detector`,
    `hep-measurement`, the EIC `measurement_spec_positive.json`), `contracts/vocab/core.json` and the six
    `profiles/theory/*/scripts/make_artifacts.py`: integration's files taken, then moved 3.32.0 -> 3.33.0 (fixtures by
    `tests/contracts/make_fixtures.py`: 47 valid, 140 invalid, 27 unresolved, 7 warning; the others in their version
    constant only; `core.json` only `contracts_version`, R6b's "(contracts 3.32.0)" descriptions kept). Verified: every
    fixture and asset differs from integration only in its version strings (143 x 2 fixture lines, 17 others).
  - `contracts/__init__.py`: `CONTRACTS_VERSION = "3.33.0"`; history R1b 3.33.0 entry, then R6b's 3.32.0 entry, then
    3.31.0 and older. `KNOWN_CAPABILITIES`: R6b added none, so the union is R1b's set (with `stats:model-spec`).
    `validate.py` (both sides' rules, the gate's `stats.model_data_hash_missing` and `gate.ledger_*` included) merged
    without conflict; R6b did not touch `statistical_model.json`.
  - `CORE_VERSION`: kept 2.3.0. Rule (`docs/maintenance.md` Versioning, SemVer for core; the release practice in
    CHANGELOG bumps core once per release): both packages add to core (R1b: `model_spec.py`, `model_adapters.py`;
    R6b: `applicability.py`, two status labels) since release 0.77.0 at 2.2.0; nothing is removed or renamed, so one
    minor bump for the coming release covers both. 2.4.0 would be needed only if 2.3.0 had been released.
  - CHANGELOG, VALIDATION: union (R6b's entries first, then R1b's); 0 deleted lines against either parent.
    `core/OWNERS.json`: `model_spec`, `model_adapters`, `applicability`. `core-stats-commands.md`: both sections
    (12 model specification, 13 applicability). Tests holding the version: 3.33.0
    (`test_statistical_result_v11`, `test_statistical_semantics`, `test_numerical_guards` with R6b's equality form).
    Regenerated: reference inventory, `tools/skill_scripts.json`, capability map (`--write`), routing cases.
- Interaction defect found by the merged tests and fixed in the merge commit: `tests/core/test_applicability_tools.py`
  loads `covariance_fit.py` by path as module `r6b_covariance_fit`, so its `register_model_spec_adapter()` presented
  the same factory under another `__module__`, and R1b's identity rule (module, qualified name; review item) refused
  it (3 errors). The identity is now (resolved source file, qualified name); a different factory under the same id is
  still refused (`test_reregistration`), and a by-path reload registers again
  (`test_reregistration_under_another_module_name`, new). CHANGELOG correction bullet appended.
- Login-node checks at the merge (lrun): `tests.contracts.test_model_spec_contract`, `test_statistical_result_v11`,
  `test_statistical_semantics`, `test_schema_keywords`, `test_applicability_contracts`,
  `test_reconstruction_old_recipes`, `tests.core.test_model_spec`, `test_model_spec_consistency`,
  `test_numerical_guards`, `test_applicability_tools`: 190 tests OK (1 pyhf skip). `check_layering`, `check_naming`
  (no new findings), `check_wiring`, `check_ownership`, `capability_map --check`, `reference_inventory --check`,
  `skill_scripts --check`, `build_applicability_table --check`: all pass. Append-only: CHANGELOG, VALIDATION and
  `docs/dev` have 0 deleted lines against both parents. No conflict markers remain.
- Prepared at 89c733369 (requests 14 and 15 above): static-final and units-final; this record will take their
  verdicts. Update: static-final approved and submitted by the orchestrator; units-final (request 15) rejected and
  withdrawn (A9.5: the 151-module set had never been piloted), replaced by the units-final2 pilot (request 16) with
  the module list sorted longest first; the full run is sized after the pilot.
- static-final (job 8220907, `R1b-static-final`, 89c733369) against static-fork (job 8218282, FORK 6c25a9488), A9.6:
  32 checks, 30 pass, 0 fail, 2 skip (`claude-plugin-validate`, `codex-plugin-load`, the same two as at FORK);
  merged status complete, no problems or provenance warnings. The static-head3 failure (reference_inventory stale)
  is gone, fixed in 60cf3d14b and regenerated again in the merge. No check differs from FORK.
- units-final2 pilot (job 8220928, chunk c0000: `test_cli_input_fuzz`, `test_stats_statistical_toys`,
  `test_design_minimal_spectrometer`, `test_bc_propagation_fit`): 4/4 OK, 579 s, max RSS 256 MB. Full run of the
  remaining 37 chunks prepared (request 17).
- units-final2 full (job 8222380, c0001-c0037; merged with the pilot: complete, 38/38 chunks, no problems or provenance
  warnings): 151 modules, 2,675 tests (units-head3 2,620, plus `test_applicability_tools` 36, `test_applicability_contracts`
  18 and the new `test_model_spec` test); 148 OK, 3 failed, 0 timed out. Per module against units-head3 and units-fork:
  every module runs the same number of tests except `tests.core.test_model_spec` (35 -> 36). The R1b and R6b modules all
  pass. The three failures are not R1b's:
  - `tests.skills.hep_measurement.test_cli_contract` (12 failures) and `tests.skills.hep_detector.test_hep_detector_audit`
    (8 failures, all status vocabulary this time): R6b's two new statuses `optimization-biased` and `component-unclosed`
    are missing from the scripts' STATUSES lists. Both modules pass at FORK (units-fork) and in units-head3 (except the
    detector audit's load-dependent timeouts), so the failure is inherited from integration 9f95ea549, not from R1b's
    changes. Fixed on the orchestrator's branch `hepstats/fix-statuses`, which integrates after R1b. (`hep-ml`
    `test_audit_cli_contract` is not in this module set.)
  - `tests.contracts.test_input_inspector` (1 error, `ColdProcess.test_a_small_budget_on_the_first_read_is_honest...`):
    its 25 s subprocess limit expired under batch load. The module and `contracts/input_inspector.py` are unchanged since
    FORK, and two login-node reruns at 89c733369 both pass (212 tests). The failure depends on load.
  VALIDATION HEPSTATS-R1B-FINAL-CAMPAIGNS. R1b is done-ready-for-review again.

## Follow-up 2026-12-10: applicability operation of its own (FIX-R1B-R2-APPLICABILITY)

Gate-2 matrix condition C1. The user (2026-12-10) rejected the indirect reading that R1b meets the R6 condition
through the operations built on it. The package FIX-R1B-R2-APPLICABILITY (branch hepstats/fix-r1b-r2-applicability,
FORK 688c4ed1a) adds tool contract `contracts/tool_contracts/model_spec.json` (1.2.0, operation `check`, method
`model-spec-binding`). Its conditions: `data-hash-declared` (warn), `data-hash-matches` (reject) and
`nll-finite-at-init` (reject). They are evaluated at run time by `model_spec.check_document` and the new CLI
`python3 core/stats/model_spec.py check`, and their outcomes come before `ledger_items()` in the `assumption_ledger`.
It also fixes `from_callable`, which passed the generator kinds into `Binding.gradient`. The capability-matrix row now
names the contract. Record: FIX-R1B-R2-APPLICABILITY.md.
