# R1b Shared model specification: implementation and adapters

- Spec: Part B §3.3, §4 R1 (phase 2, order 2.1; depends on R1a); design `R1a-design.md` (confirmed by the user 2026-12-07)
- Branch / FORK: hepstats/r1b / 6c25a9488f55eb42dbb9ec8921ff75a41c1ea7b9
- Status: WAITING_JOBS (implementation and study committed; static checks, module campaigns at FORK and HEAD and the
  toy-CLs study pilot prepared with block 5; requests under Batch runs)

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
- the `modulation-series` adapter (for R2) and the `tail_extrapolation` plugin adapter are not built: deferred to R2,
  which needs the `rng_factory` path of `toy_ensemble` that does not exist yet; the R1 acceptance (at least three models)
  is met by five models without them;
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
4. `template-fit` without a generator; `modulation-series` and the `tail_extrapolation` plugin adapter deferred.
5. Toy-CLs study (design §8 item 4): `run_model` of R2 does not exist; the twin side uses `ModelSpec.toy_generator`
   and newton_fit fits of the builtin's NLL in `studies/R1b/toy_cls.py`. m = 10 (two cards, five points each)
   instead of the example 20; N per point from the design's formula.
6. One visible change for old artifacts (D4 class): a card with an unknown key `metadata` holding a non-object now
   gets `schema.type`.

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

## Independent review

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
| R1b-static-fork-1 | static-fork (`MODE=check`, `--layout static --shards 1 --jobs 2`, step-2 baseline) | full | FORK 6c25a9488 | 1 (1) | 8 CPU, 16000 MB, 02:00:00, edr1-al9_short_serial, at most 48 core-hours | prepared, not submitted |
| R1b-units-fork-2 | units-fork (`MODE=modules`, baseline) | pilot (c0000) | FORK 6c25a9488 | 146 modules of `$HUB/.hepstats/R1b/units-fork.list` (37 chunks of 4) | 1 CPU, 2000 MB, 01:00:00 | prepared, not submitted |
| R1b-static-head-3 | static-head (`MODE=check`, step 7) | full | 993d5fb3e | 1 (1) | 8 CPU, 16000 MB, 02:00:00 | prepared, not submitted |
| R1b-units-head-4 | units-head (`MODE=modules`, after) | pilot (c0000) | 993d5fb3e | the same 146 plus `tests.core.test_model_spec`, `tests.core.test_model_spec_consistency`, `tests.contracts.test_model_spec_contract` (149; 38 chunks of 4; `units-head.list`) | 1 CPU, 2000 MB, 01:00:00 | prepared, not submitted |
| R1b-toy-cls-5 | toy-cls (`MODE=study`, `studies/R1b/toy_cls.py` with `toy_cls.prereg.json`) | pilot (c0000) | 993d5fb3e | toy indices 0-60,211 (61 chunks of 1,000; a chunk runs every point whose count exceeds its start) | 1 CPU, 2000 MB, 01:00:00 | prepared, not submitted |

The module list: every test module that imports a changed file (`contracts`, `validate`, `covariance_fit`,
`unbinned_fit`, `model_card`, the coverage-grid example, `likelihood_limits`, `template_fit`) or reads a moved fixture,
template or `make_artifacts.py` constant; about 2,733 s by `tools/module_timings.json` (six modules without a timing),
sorted longest first, so the pilot chunk c0000 is the largest (four modules, about 734 s by the timings: about 1,100 s
expected at R7a's 1.47 ratio). Study sizing: c0000 runs all ten points (40 toy evaluations per index, about 3.4 ms each:
about 140 s expected); total about 0.76 M toy evaluations, about 45 CPU-minutes. Next steps are in
`$HUB/.hepstats/jobs/R1b/resume.json`.

## Open issues

- Contracts version: 3.33.0 as assigned (3.32.0 reserved for R6b). Expected merge conflicts with R6b, to resolve at
  integration: `CONTRACTS_VERSION` and the history comment block of `contracts/__init__.py`, `KNOWN_CAPABILITIES`, the
  regenerated fixtures (rebuild with `tests/contracts/make_fixtures.py` after merging), `contracts/vocab/core.json`
  `contracts_version`, the template and `make_artifacts.py` constants, `publication_gate` lines next to
  `model_provenance_missing`, and possibly `CORE_VERSION` 2.3.0 (identical value if R6b also bumps it).
- Q9 honoured: pyhf is not installed; the `pyhf-workspace` adapter is untested here (its test skips).
- Deferred to R2: `modulation-series` adapter (needs `rng_factory` for `numpy-pcg64` per-index streams) and the
  `tail_extrapolation` plugin adapter; `template-fit` toy generator. No R1 acceptance item depends on them.
- The R1 phase-2 gate condition "≥ 3 existing models consistent through the adapters" is met by the deterministic
  part (five models); the toy-CLs part waits for the study (Batch runs).
