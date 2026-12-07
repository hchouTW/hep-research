# Simulator calibration gate record: the 0.74.0 removal of the old simcal ids, the opt-out, the shim and the stubs

Placeholders: `$AMS_SHARED` is the maintainer's folder in the site's shared Ceph work area (also reached as `~/AMS/<user>`); `$HOME` is the maintainer's home folder on the login node.

**State: gates recorded.** R1-R6 are recorded below. R1 and R2 are judged "unchanged from the 0.73.1 base" under A53
and A52. R5 (item 3, `prior_gates_rerun`) ran at 0c0e3b277 (Slurm jobs 8131810-8131815): every item passes except the
phase-4 gate (its `generic_layer` literal failure on 342c0ded3 only, as at base: A53) and phase-3 part E, where every
reader of the recorded Geant4 products is refused with the removal message (their state files carry
`g4sim-calib-eval-state/1`): the 10 `zdc_fit_g4` tasks (A59) and 5 tests of unit task 1 `g4sim_zdc_positive` (A61,
which extends A59). The first fresh-context review (E4.10, V-H-REMOVE074) returned rework (F1-F8); the rework
is recorded under "Review V-H-REMOVE074" and its test runs under "Test coverage"; the second fresh review (round 2)
CONFIRMED, its minor findings N1-N4 addressed (N3 by A65).

- **Removed (A46, A47).** `core/simcal/legacy.py` with the attested-only rule, the attestation reader and the opt-out;
  the alias package `core/calibration`; the 18 hep-statistics `calib_*.py` stubs; the geant4 adapter's
  `g4sim_calib_eval.py` (adapter 0.19.0, A56). The six simcal schemas accept only the new id.
- **Refusal (A51).** `core.simcal.io.load` refuses a document holding an old id at any depth (pattern match), exit 2,
  `simcal.legacy_schema_id_removed`, naming 0.74.0, 0.73.x and `contracts/migrate_simcal_ids.py --check`.
- **The tool stays (A50).** `contracts/migrate_simcal_ids.py` is unchanged in behaviour; the id table and the
  attestation hash moved into `core/simcal/migrate.py`; the tool still writes the committed A41 and A48 attestations
  byte for byte (tests below).
- **Profiles (A54).** The 14 profiles declare core `>=1.0,<3.0` with a patch release each; the registry fixture
  generator and fixtures follow. `CORE_VERSION` stays 1.18.0 here (A55); the 2.0.0 dry run passes (R6).

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/id-removal.md` (a named task, not a section 17 phase) |
| Worktree | `$HOME/hep-research-dc/h-remove074` (verified: toplevel, branch, separate worktree) |
| Branch | `detector-content/h-unit/H-REMOVE074`, from `main` a324bd805 (release 0.73.1) |
| Gate commit | `d1b22653aa85d2b8fa8654f3779bd39eb90648a7` (items 2 and 4, the capture-environment tests, the unit tests); item 3 at `0c0e3b27739cdbae869bfa42f72ef45aeccb7ce6`, whose later commits after d1b22653a change only this record, the card's execution log, the registry and the status file. After 0c0e3b277: approval rows (54958baf5, 25e659a42, c918057da), example outputs and example/adapter/profile tests and READMEs (7c54981cc and the review-1 rework, A62, A63), the provider's own version (A63), `io.py`'s refusal pattern as a full match (review F7), and wording; none of them is a gate input of items 2-4 except `io.py`, whose change only stops refusing values that are not a whole old id (see "Review") |
| Task-card SHA-256 (as registered before any judged run) | `b21755f8035a95d77df4a4a7250a8b56f6dae257474378f4ab4a1a7762583fe3` (first registration, `card_commit` f1ab68e5d) |
| Environment | Login host, `nice`, at most 4 processes. Items 2 and 4 and the A52 test: the capture environment (conda env `ml`: Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread. Other tests: the task venv (Python 3.13.2, NumPy 2.4.6, SciPy 1.17.1). Item 3: Slurm `edr1-al9_short_serial`, node Python 3.13.18, submitted with the author's approval (jobs 8131810-8131815); phase 4 and the merge on the login host by the lead |
| Versions | hep-research 0.73.1 plus this branch; `CORE_VERSION` 1.18.0 (2.0.0 at the 0.74.0 release, A55); contracts 3.29.0 unchanged (A56); geant4 adapter 0.19.0 (A56); g4sim not run |
| Approvals | A46, A47 (the removal); A50-A57 (the author's answers, recorded by the lead, 6e1a52e3f); A59 (item 3, phase-3 part E, 54958baf5); A61 (extends A59 to phase-3 unit task 1, 25e659a42); A62 (regenerate the two example outputs) and A63 (the provider keeps its own version 0.1.0), c918057da; A65 (the third regenerated example output, ml-classifier-to-inference, review round 2 N3) |
| Evidence folder | `$WORK/out/H-REMOVE074/2/` (`gates/`, `logs/`, `slurm/`), `$WORK` = `$AMS_SHARED/hep-detector-content` |
| Date | 2026-12-02 (R1-R4, R6); 2026-12-03 (R5, A59, A61; review-1 rework) |

## Gates and thresholds (card "Thresholds and test designs")

| Item | Threshold as registered | Observed | Verdict | Evidence |
|---|---|---|---|---|
| R1 `prior_gates_static` (phase-5 item 2) | passes by its rule, or fails exactly as at the 0.73.1 base (A45, A53) | fails by its literal rule on the same 5 rename-touched protected files as at base (`simcal_exhaustive.py`, `simcal_phase{1,2,3,4}_gates.py`); registry entries of phases 0-4 equal (0 differing) | unchanged from the 0.73.1 base (A53) | `gates/items24-d1b22653a.json` |
| R2 `default_off_identity` (phase-5 item 4, A52) | 32 new-id cases byte-identical except exactly the inherited base differences; each of the 23 old-id cases exits 2 with the removal message naming one of its old ids | 27 of 32 new-id cases byte-identical; the 5 that differ (`p5base_evaluator_problem_standin`, `p5base_holdout_toy_detector`, `p5base_identify_p3_toy`, `p5base_toy_replica_paths`, `p5base_vmodel_columns_components`) are exactly the new-id cases that differ at the base (3418ced86, measured on a `git` export in the same environment); all 23 old-id cases differ, and each is refused (exit 2, status `rejected`, `simcal.legacy_schema_id_removed: <one of its old ids>`), with the A41 attestation named and without it | pass under A52, A53 | `gates/items24-d1b22653a.json`, `gates/item4-base-3418ced86.json`, `GoldenAttestation.test_0_74_refuses_the_23_cases` in `gates/a52-test.capture-env.log` and `gates/capture-env-tests-d1b22653a.log` |
| R3 removal tests | every test passes; each negative control caught | `tests.core.test_simcal_compat` 12 tests and `tests.core.test_simcal_migrate` 27 tests (venv: 1 capture-environment skip); in the capture environment both pass with the A52 test run | pass | `logs/shard-core-*.log`, `gates/capture-env-tests-d1b22653a.log` |
| R4 common checks | as registered | `check_layering`, `check_packaging`, `check_wiring --since hep-research--v0.73.1`, `check_retired_names`, `check_ownership`, `check_naming` (0 new findings, 0 stale), `skill_scripts --check`, `insert_interpreter_guard --check`, `reference_inventory --check`: exit 0. mypy (CI configuration, 196 files) and ruff on `core`, `contracts`: clean. Python 3.9 grammar of the 13 changed Python files: ok. `run_all_checks.py --part static --no-cli` at 0c0e3b277: 30 pass, 0 fail, 2 skip (`$WORK/out/H-REMOVE074/2/logs/run_all_checks-static-0c0e3b277.log`); for later runs see "Test coverage" | pass | `logs/` |
| R5 `prior_gates_rerun` (phase-5 item 3) | each earlier item passes by its own rule at the gate commit, or fails exactly as at base (phase-4 `generic_layer`, A49, A53); A59: the 10 phase-3 part E `zdc_fit_g4` tasks each refused with the removal message; A61: the 5 Geant4-product tests of phase-3 unit task 1 each refused with it, every other test of that task passes | at 0c0e3b277 (clean; submitted with the author's approval, node exclusions): p0 (8131810), misc (8131811, `--mem=64000M`), p2g1 (8131812), p3 (8131813, 8131814, 8131815); phase 4 and the merge on the login host (`login.sh`, by the lead). p0 Appendix C, p0 named, p0 fixtures, p1 gates 1 and 2, p2 gates 1, 2 and 3: pass. Phase-4 gate: `contrib_negatives` and `g4sim_binding` pass; `generic_layer` 11 of 11 tests pass and fails by its literal rule only on 342c0ded3 (`contracts/schemas/simcal_plan.json`), 1 of 57 commits, as at base. Phase-3 part E: `missing_gate_families` `zdc_fit_g4`: 10; tasks 8131815_0-9 each stop with `simcal.legacy_schema_id_removed: g4sim-calib-eval-state/1 at $` for `simcal-p3/zdc-fixture/state/nominal.json` (checked in each of the 10 logs; no other task log carries the message); the recorded `merged-E.json` differs only in `zdc_fit_g4` `passing`/`reps` (40 -> 0). Unit task 1 (`units|g4sim_zdc_positive`, `p3/out/task_00001.json`): 35 tests, 30 passed, 5 errors, exactly the 5 of A61, each with `simcal.legacy_schema_id_removed: g4sim-calib-eval-state/1` in its detail; no other task output carries the message or a failed test; four p2g1 chunks (tasks 19, 20, 23 `v_shift`; 25 `shape_total`) carry `ok: false` at chunk level, which the phase-2 gate-1 merge pools, and the pooled items pass with 0 numeric leaves differing from the recorded merge | pass under A53 (phase 4), A59 and A61 (phase-3 part E); the products stay unchanged, and the phase-3 Geant4 gate can no longer be rerun from them after 0.74.0 (A59) | `$WORK/out/H-REMOVE074/2/slurm/`: `submitted.txt`, `login.log`, `p4/gate.json`, `rerun-merged.json`, `p3/logs/task_8131815_{0..9}.log`, `p3/out/task_00001.json` |
| R6 `CORE_VERSION` 2.0.0 dry run | `tests.contracts` and the registry check pass under 2.0.0 (uncommitted) | in a copy of the tree with `CORE_VERSION = "2.0.0"`: `contracts/registry.py --strict-versions` ok (14 profiles); `tests.contracts` 2268 tests OK (45 skips), after the `incompatible_version` fixture was moved to core `>=99.0,<100.0` (the first dry run failed 14 tests that relied on `>=2.0,<3.0` being incompatible) | pass | `logs/registry-2.0.0-dryrun.json`, `logs/tests.contracts-2.0.0-dryrun.log` |

## This task's tests

| Test | Kind | Result |
|---|---|---|
| `test_simcal_compat.SchemaIds.test_schemas_accept_only_the_new_id` | negative: each 0.69.0 document fails `$.schema` validation; positive: its new-id copy passes | pass |
| `test_simcal_compat.Refusal.test_removed_id_at_any_depth` | negative: top level, nested, in a list, pattern-only id; positive: new ids, non-id `schema` values, `calib-map-joint/1` | pass |
| `test_simcal_compat.Refusal.test_load_refuses_with_guidance` | negative (message names the id, 0.74.0, 0.73.x, the tool) and positive (renamed file read) | pass |
| `test_simcal_compat.OldFiles` (6 tests) | every script family refuses the 0.69.0 files (chain, contract, kernel check, propagate, emulator state, nested old plan); the 0.73.x variables change nothing; renamed files read | pass |
| `test_simcal_compat.ToolData.test_attestation_is_the_tools_output` | positive: the tool still writes the A48 attestation byte for byte | pass |
| `test_simcal_compat.Removed` (2 tests) | negative: no stub file; `core.calibration`, `core.calibration.use`, `g4sim_calib_eval` not importable | pass |
| `test_simcal_migrate.RemovedReader` (3 tests) | negative: each 0.69.0 file refused, attested or not, with the variables at 0 or 1; positive: the tool keeps the 10-id table, `legacy.py` gone; V5 non-id values | pass |
| `test_simcal_migrate.GoldenAttestation.test_attestation_is_the_tools_output` | positive: the A41 attestation is the tool's output | pass |
| `test_simcal_migrate.GoldenAttestation.test_0_74_refuses_the_23_cases` | A52, capture environment only | pass |

Other suites at the gate commit (venv unless named): `tests/core/test_simcal_*` 875 tests with
`tests.skills.test_simcal_scripts`, one error (`test_simcal_toy.test_unknown_evaluator_is_incomplete`, an ordering
artefact of running `test_simcal_g4sim_eval` first in one process; reproduced at the base, passes alone; not this
task's); `tests.tools` 439 OK; `tests.contracts` 2268 OK; the CLI robustness, fuzz, guide and geant4 adapter tests 85 OK;
all 14 profile suites OK. These runs and item 3 did not cover the whole suite: item 3's `units` tasks run only the named phase tests (p0 named and fixtures, p1 gate 1, the phase-3 units lists), so the fresh review V-H-REMOVE074 found three profile-version failures no recorded run had seen (F1-F3). See "Test coverage" for the full-suite run of the rework.

## Readings recorded (routine engineering)

- **New-id comparison.** The four former `is_schema` sites compare `doc.get("schema")` with the new id inline; no
  helper module replaces `legacy.py`.
- **Refusal pattern.** `(calibration-[a-z0-9-]+|g4sim-calib-[a-z0-9-]+)/[0-9]+`, applied with `fullmatch` (the whole
  value; since review F7, `core/simcal/io.py`) on `schema` values only, the same pattern the tool uses for an
  "old-looking" id; a `schema` value that is not a string is never an id (review V5).
- **The tool's output is unchanged.** The attestation's `note` still names `legacy.ATTESTED_ONLY` (the 0.73.x reader
  it was written for); changing it would change the A41 and A48 attestations.
- **Theory profile tests.** Five theory profiles pinned their own version 0.1.0 in a temporary project; after the A54
  patch releases they read it from `profile.json`. Their committed artifacts and `make_artifacts.py` keep the 0.1.0
  that wrote them.

## Review V-H-REMOVE074

The first fresh-context review (verdict `rework`, findings F1-F8; the review records are the lead's and are not edited
here). The rework, in order of the findings:

| Finding | Severity | Resolution | Commit |
|---|---|---|---|
| F1 the closed-form provider's version moved with the profile patch (0.1.0 -> 0.1.1) | S2 | the author chose (a): the provider declaration keeps its own `"version": "0.1.0"` (A63, recorded by the lead in c918057da); `tests.skills.hep_statistics.test_propagation_fit` 54 OK (3 skips); `examples/propagation-fit/run.py` at its default toys rc 0, all six criteria true; the provider registry lists 0.1.0, as the hv1-request fixtures name | 8bb664c41 |
| F2 `test_cr_propagation` pinned the profile at 0.1.0 | S2 | the project pins read `profile.json`; `tests.adapters.test_cr_propagation` 128 OK (12 skips) | 8bb664c41 |
| F3 ml-classifier-to-inference outputs bound synthetic-collider 1.0.0 | S2 | the four profile-version fields and the cited sha256 of the edited `ml_artifact.json` updated (regenerated under `HEP_RESEARCH_REPRODUCIBLE=1`; the moving writer fields `versions.plugin` and the PNG not committed), the same kind of follow-up as A62; the module 10 OK | 862ae47c1 |
| F4 the test statement was not supported | S3 | the statement now says what ran; the full suite was run at head and base (see "Test coverage") | 0c25e1c7f, this section |
| F5 the "Regenerate both" decision had no approval row | S3 | recorded by the lead as A62 (with A63 for F1) in c918057da | c918057da (lead) |
| F6 four record inaccuracies | minor | header, Environment, Date, R4 and R5 sentences corrected | 0c25e1c7f |
| F7 (a) the refusal pattern matched a trailing newline | minor | the pattern is applied with `fullmatch`; tests for a trailing newline and a leading space. (b) a RecursionError beyond about 990 levels of nesting: identical at base (inherited), left and noted | 3bda88d25 |
| F8 stale wording | minor | `simcal_id_attestation.json` description no longer names `legacy.py` (description only; contracts version unchanged; no specialization file in that commit); CHANGELOG bullet adds A59/A61, A62/A63, the exact profile pins that must move, and the tool's changed docstring | 22e0312fc, 158004fe8 |

Follow-ups found during the rework (not findings of the review):

- **Repository-wide pin search** (every tracked file; each of the 14 profile ids with its old version within 150
  characters): project pins in five READMEs updated (22e0312fc); the behaviour eval cases in the repository `evals/`
  (`l2_execution.json`: `l2-th-qed-conventions`, `l2-th-benchmark-source` pin qed-benchmark 1.0.0, and both
  `l2-meas-ams-numbers` cases pin ams-02 2.0.0, stale before this branch; `l3_composition.json`:
  `l3-theory-vs-published`, qed-benchmark 1.0.0) now pin 1.0.1 and 2.2.1 (161743cfb; `run.py validate` 0 errors,
  `evals/behavior/tests` 55 OK). Left as records of the version that wrote them: committed example artifacts, the
  theory profiles' derivations, predictions and `make_artifacts.py`, the synthetic-collider dataset, the cr_propagation
  cost/runs fixtures, the invalid `theory_experiment_binding` contract fixture and its generator line in
  `tests/contracts/make_fixtures.py` (its error is the binding, not the version), the provider pins 0.1.0 (A63), and
  dated docs/dev records.
- **`tests.core.test_provider_conformance_mixin`** built its requests from the profile version, so after A63 the
  conforming classes were judged failing (3 failures at 161743cfb, 0 at base): it now requests the declaration's own
  version (5430c9f63); 2 tests OK. The same pattern as F1/F2, found only by the full-suite run.
- **Left for the lead:** the eic `plugin_version` and bc-propagation-fit `combined_sha256` writer fields of the A62
  outputs (not this task's change; the lead leans to the next full regeneration).

## Test coverage

Full unit suite (`tools/run_all_checks.py --part units --jobs 4`, one process per module, 600 s per module, venv
Python 3.13.2, login host, `nice`), head 161743cfb and base a324bd805 (an exported tree of the merge-base, not a git
checkout) run side by side. The head run's JSON records `git_commit` 161743cfb; its log files are named after
1f0f36193, which differs from 161743cfb only in `evals/behavior/cases` (outside the plugin tree tested); logs and
JSON summaries in `$WORK/out/H-REMOVE074/5/logs/`:

| Tree | Modules | Tests run | Failures | Errors | Skipped | Modules not finished (600 s) |
|---|---|---|---|---|---|---|
| base a324bd805 | 725 | 11692 | 0 | 0 | 584 | 1 (`tests.core.test_simcal_vmodel_infer`) |
| head 161743cfb | 725 | 11680 | 3 | 0 | 577 | 2 (`tests.core.test_simcal_vmodel_infer`, `tests.examples.test_design_minimal_spectrometer`) |

Every difference between the two runs:

- `tests.core.test_provider_conformance_mixin`: 3 failures at head, 0 at base; fixed in 5430c9f63 (above), then 2 OK.
- `tests.core.test_simcal_compat` 14 -> 12 tests and `tests.core.test_simcal_migrate` 31 -> 27 tests (migrate: 1 skip
  on each side, a different test; at head the A52 test, judged in the capture environment): this task's removals.
- Skips only at base (8): 7 need a git checkout or the repository around the plugin (`test_companion_independence` 4,
  `test_check_packaging_size` 1, `test_simcal_phase5_gates` 2), absent from the exported base tree; 1 is the base's
  0.73 capture-environment test of `test_simcal_migrate`, removed at head.
- `tests.core.test_simcal_vmodel_infer` timed out at both (600 s, load average up to about 60 from other users); run
  alone: head 19 OK (2 skips) and base 19 OK (2 skips), 861 s each.
- `tests.examples.test_design_minimal_spectrometer` (not touched by this branch) passed at base in 267 s and timed out
  at head in the same run; run alone at head: 6 OK in 822 s (load about 60); head and base side by side at a lower
  load: 6 OK each, 104 s and 103 s. The timeouts follow the host load, not the branch.
- All other modules have equal counts and status. By group at head: `tests.contracts` 102 modules, 2268 tests OK (45
  skips); `tests.tools` 34 modules, 439 OK; the simcal modules (`tests/core/test_simcal_*` and
  `tests.skills.test_simcal_scripts`, 50 modules) 856 tests, 0 failures (11 skips; `vmodel_infer` as above);
  `tests.examples` 28 modules, 229 tests, 0 failures (`design_minimal_spectrometer` as above).

Static checks at bcf3d8faf (the fifth registration; logs in `$WORK/out/H-REMOVE074/5/logs/`):
`run_all_checks.py --part static --no-cli --jobs 2 --module-timeout 1500`: 30 pass, 0 fail, 2 skip (the two host CLI
checks, `--no-cli`), the 14 profile suites included; `check_naming.py` alone: pass, 0 new findings, 0 stale (135 s);
`check_wiring.py --since hep-research--v0.73.1`: exit 0; ruff on `core` and `contracts` (the CI scope): clean; mypy
(CI configuration, 196 files): no issues. ruff on all 22 changed Python files reports 9 line-length findings in
`tests/contracts/make_registry_fixtures.py`, outside the CI scope and identical at base.

## Open items

1. **R5, item 3:** done (above).
2. **The two committed example outputs** (`examples/eic-profile-routing/output/results.json`,
   `examples/bc-propagation-fit/output/results.json`): the author chose to regenerate both under
   `HEP_RESEARCH_REPRODUCIBLE=1`; `tests/examples/test_bc_propagation_fit.py` reads the profile version. Recorded in the
   card's execution log. Item 3 is not due for it (examples and one example test only).
3. **The fresh-context review (E4.10):** review 1 (V-H-REMOVE074) returned rework, addressed above ("Review
   V-H-REMOVE074"); the second fresh review (round 2) CONFIRMED, minor findings N1-N4 addressed (N3 by A65).
4. **Outside this repository:** the ams02-research companion releases core `>=1.0,<3.0` before 0.74.0 (A54).
5. **For the release (A55):** `CORE_VERSION = "2.0.0"` in the 0.74.0 release commit; the VALIDATION section for this
   unit and the geant4 adapter 0.19.0; the release notes say the phase-3 Geant4 gate cannot be rerun from the recorded
   products after 0.74.0 (A59, A61).
6. **The third regenerated example output** (`ml-classifier-to-inference`, 862ae47c1, review V-H-REMOVE074 round 2,
   N3): closed: the author approved the regeneration under synthetic-collider 1.0.1 on 2026-12-03 (A65).
