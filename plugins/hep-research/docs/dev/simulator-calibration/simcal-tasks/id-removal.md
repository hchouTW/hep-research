# Simulator calibration task: the 0.74.0 removal of the old simcal ids, the opt-out, the shim and the stubs

Placeholders: `$AMS_SHARED` is the maintainer's folder in the site's shared Ceph work area (also reached as `~/AMS/<user>`); `$HOME` is the maintainer's home folder on the login node.

## Background

The simcal rename (0.70.0, A34) moved the simcal schema ids from `calibration-*/1` to `simcal-*/1`, the engine from
`core.calibration` to `core.simcal` and the scripts from `calib_*.py` to `simcal_*.py`, keeping aliases. The id
migration (task card `simcal-tasks/id-migration.md`) made old ids readable only for attested documents from 0.73.0,
with the temporary opt-out `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` (A40, A46). A46 removes the opt-out and the old-id code
in 0.74.0, and A47 removes the `core/calibration` shim, the 18 hep-statistics `calib_*.py` stubs and the geant4
adapter's `g4sim_calib_eval.py` with them, under `CORE_VERSION` 2.0.0. The author's answers A50-A57 (2026-12-02) settle
what the approvals left open: the tool stays (A50), a reader refuses an old id with guidance (A51), how phase-5 item 4
is judged (A52), the inherited literal failures (A53), profiles (A54), landing and `CORE_VERSION` (A55), versions
(A56), no new checker (A57).

This is a named task, not a phase of Part B section 17: it has no section 17 row and no section 8.7 threshold. It runs
under Part A of `simcal-task.md` (E2 worktree, E4 loop, E5 card, E6 gate record, E7 stop points, E8 report). The
id-migration card puts this work out of its scope; its card and gate record are not edited.

## Objective

#### Goal

Remove in 0.74.0, as A46 and A47 approve and no wider: every reading path of the old schema ids (the reader rule, the
attestation reader, the opt-out), the alias package `core.calibration`, the 18 script stubs and the old g4sim
evaluator name; keep the offline migration tool (A50); refuse an old id with guidance (A51); make the shipped profiles
valid under `CORE_VERSION` 2.0.0 without setting it (A54, A55). Earlier simcal gates keep their results, read under
A52 and A53.

## Scope

### In Scope

#### Scope checklist

- [ ] A50-A57 recorded in `simcal-approvals.md` (E7.1) before any other work (lead, 6e1a52e3f).
- [ ] The old-id reader removed (A46): the module `core/simcal/legacy.py` is deleted; the `is_schema` call sites of
  `core/simcal/io.py`, `core/simcal/deps.py`, `core/simcal/emulator.py` and the hep-statistics `simcal_chain.py` compare
  new ids only; the six simcal schemas accept only the new id.
- [ ] A51: `io.load` refuses a document holding an old id at any depth (matched by pattern, no table), exit 2, with a
  message naming 0.74.0, 0.73.x and `contracts/migrate_simcal_ids.py --check`.
- [ ] A50: the tool `contracts/migrate_simcal_ids.py` unchanged in behaviour; the id table and the hash helpers it
  needs move into `core/simcal/migrate.py`; the legacy-0.69 data (A48) stay as its test data.
- [ ] A47: the shim package, the 18 stubs and the old g4sim evaluator alias deleted; `core/OWNERS.json`, the
  hep-statistics README count and the test filters and maps that listed them follow.
- [ ] A56: geant4 adapter 0.19.0 (`adapters/geant4/adapter.json`, its version test); contracts 3.29.0 unchanged.
- [ ] A54: the 14 profiles declare core `>=1.0,<3.0` with patch version bumps; `profiles/registry.json`,
  `tests/contracts/make_registry_fixtures.py` and its fixtures follow.
- [ ] A55: `CORE_VERSION` is not set here; a dry run with 2.0.0 (uncommitted) is reported.
- [ ] Tests: the compatibility tests become removal tests; the reader-rule tests of the migration tests go; the T3 test
  becomes the A52 expectation.
- [ ] Docs: `docs/dev/simcal-naming-map.md` (the record, A57); CHANGELOG Unreleased bullet.
- [ ] Gate record (new, E6) and item-3 dispatch scripts (E7.3).

### Out of Scope

- Setting `CORE_VERSION` 2.0.0 (the 0.74.0 release commit, A55).
- Approving or using `--rewrite` (A40); any change to the tool's behaviour.
- Editing goldens, the phase-5 harness, phase-0..5 cards or gate records, the id-migration card and gate record, the
  approval rows, Part B, CHANGELOG past sections, VALIDATION past sections or release manifests.
- The ams02-research companion's range (its own release, A54).
- A checker for removed names (A57).
- Submitting Slurm jobs (E7.3): dispatch scripts only.

## Repository Context

- `core/simcal/legacy.py`: the old-to-new id map, the attested-only rule, the opt-out, `is_schema`.
- `core/simcal/io.py`: `load` is the reading point of every `simcal_*.py` script.
- `core/simcal/migrate.py`, `contracts/migrate_simcal_ids.py`: the attestation tool (A40-A43, A50).
- `tests/core/simcal_phase5_gates.py`: item 2 (`prior_gates_static`), item 3 (`prior_gates_rerun`), item 4
  (`default_off_identity`, golden `tests/core/data/simcal_p5_identity.json`, 23 old-id cases, A41 attestation).
- `tests/core/simcal_phase4_gates.py` `generic_layer` (A49).
- `tests/core/test_simcal_compat.py`, `tests/core/test_simcal_migrate.py`, `tests/core/data/legacy-0.69/` (A48).
- `contracts/registry.py` (the profile compatibility check), `profiles/registry.json`.
- Precedent: `docs/dev/simulator-calibration/simcal-gates/id-migration-0.73.md`, `simcal-gates/rename-0.70.md`.

## Technical Approach

1. Worktree `$HOME/hep-research-dc/h-remove074`, branch `detector-content/h-unit/H-REMOVE074`
   from main a324bd805 (0.73.1), verified (E2.2); a named task, so the path is not `hep-research-simcal-phase-<n>`.
2. Write and register this card before any judged run (E4.4).
3. Small commits `simcal id-removal: ...`: the shim and stubs (A47); the old-id reader (A46, A50, A51); tests;
   profiles (A54); docs; the gate record. No commit touches a specialization path of hep-detector
   (`simulation-calibration/` references and assets) together with the generic layer (phase-4 `generic_layer`).
4. Tests, common checks, the `CORE_VERSION` 2.0.0 dry run, then items 2 and 4 in the capture environment.
5. Item 3 (`prior_gates_rerun`): `io.load` and the `is_schema` call sites are reading paths of every simcal script, so
   item 3 is due: the dispatch scripts are written and the submission waits for the user (E7.3).
6. Gate record, result file and E8 report; the review (E4.10) is the lead's fresh verifier.

## Deliverables

#### Deliverables

- Deleted: `core/simcal/legacy.py`, `core/calibration/__init__.py`, `skills/hep-statistics/scripts/calib_*.py` (18),
  `adapters/geant4/assets/g4sim_calib_eval.py`.
- Modified: `core/simcal/io.py`, `core/simcal/deps.py`, `core/simcal/emulator.py`, `core/simcal/migrate.py`,
  `skills/hep-statistics/scripts/simcal_chain.py`, the six simcal schemas
  (`contracts/schemas/simcal_{contract,plan,data_release,fixture,ledger,result}.json`),
  `contracts/migrate_simcal_ids.py` (docstring), `core/OWNERS.json`, `skills/hep-statistics/README.md`,
  `adapters/geant4/adapter.json`, the 14 `profiles/*/*/profile.json`, `profiles/registry.json`,
  `tests/contracts/make_registry_fixtures.py` and its fixtures, `docs/dev/simcal-naming-map.md`, `CHANGELOG.md`.
- Tests: `tests/core/test_simcal_compat.py` (rewritten), `tests/core/test_simcal_migrate.py`,
  `tests/skills/test_cli_robustness.py`, `tests/skills/hep_statistics/test_cli_input_fuzz.py`,
  `tests/skills/hep_statistics/test_core_stats_guide.py`, `tests/adapters/test_geant4.py`.
- `docs/dev/simulator-calibration/simcal-gates/id-removal-0.74.md` (new gate record), this card, its registry entry,
  the status entry `tasks.id-removal`.

## Acceptance Criteria

#### Decisions this phase depends on

- The removal itself and its date: A46, A47 (needs the author; recorded).
- The tool (Q1): A50. The reader's refusal (Q2): A51. Item 4 (Q3): A52. Inherited literal failures (Q4): A53.
  Profiles (Q5): A54. Landing and `CORE_VERSION` (Q6): A55. Versions (Q7): A56. No checker (Q8): A57. All need the
  author; all recorded.
- Routine engineering: refusal wording, where the new-id comparison lives, test layout. Recorded in the execution log.

#### Thresholds and test designs

Fixed before any run; never loosened.

- R1 `prior_gates_static` (phase-5 item 2): passes by its rule, or fails exactly as at the 0.73.1 base (the five
  rename-touched protected files of A45), judged "unchanged from the 0.73.1 base" (A53). Capture environment.
- R2 `default_off_identity` (phase-5 item 4, A52): the 32 new-id cases byte-identical to the golden, except exactly the
  rename-era differences inherited from the base (A45, A53); each of the 23 old-id cases exits 2 with the removal
  message on stdout naming its old id. Judged only in the capture environment (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1,
  one BLAS thread); elsewhere `incomplete`, not judged.
- R3 every test of `tests/core/test_simcal_compat.py` and `tests/core/test_simcal_migrate.py` passes; each negative
  control (an old id at top level and nested refused; the old schema ids rejected by the schemas; the shim and the old
  evaluator not importable; no stub file) is caught.
- R4 common checks: `tools/check_layering.py`, `tools/check_wiring.py --since hep-research--v0.73.1`,
  `tools/check_packaging.py`, `tools/check_naming.py` (no new finding against base), `tools/run_all_checks.py --part
  static --no-cli`; Python 3.9 grammar; every `subprocess.run` has a timeout; mypy clean on the changed simcal modules.
- R5 `prior_gates_rerun` (phase-5 item 3): each earlier item passes by its own rule at the gate commit, or fails exactly
  as at the base (phase-4 `generic_layer`, 342c0ded3, A49, A53). Slurm; each submission approved by the user.
- R6 the `CORE_VERSION` 2.0.0 dry run (uncommitted): `tests.contracts` and `contracts/registry.py` on the shipped
  profiles pass.

## Validation

#### Environment

- Login host, `nice`, at most 4 processes; never the full unittest suite on the login host.
- Tests: `$AMS_SHARED/hep-detector-content/venv/bin/python3` (Python 3.13.2, NumPy 2.4.6, SciPy
  1.17.1).
- Items 2 and 4: the capture environment, conda env `ml` (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread.
- Slurm (item 3): `edr1-al9_short_serial`, account `ams`; scripts only, submitted by the user's approval.
- hep-research 0.73.1 (main a324bd805), `CORE_VERSION` 1.18.0 unchanged; standard library plus NumPy/SciPy.

#### Risks and stop points

- A gate result outside the A52/A53 readings: STOP (E7.4).
- Item 3 needs Slurm: STOP with the dispatch list (E7.3).
- A decision A46, A47 and A50-A57 do not cover: STOP (E7.1).

#### Execution log

- 2026-12-02 session 1 (survey and plan, read-only), questions Q1-Q8; the author's answers recorded as A50-A57 by the
  lead (6e1a52e3f).
- 2026-12-02 session 2 started on the lead's brief: worktree verified (toplevel, branch, separate worktree) at
  6e1a52e3f; this card written and registered before any judged run.
- 2026-12-02 implementation (commits 16392d57a to d1b22653a): the shim, stubs and old evaluator removed, geant4 0.19.0
  (A47, A56); the old-id reader removed, `io.load` refusal by pattern, the tool's table and hash in `migrate.py` (A46,
  A50, A51); removal tests; profiles `>=1.0,<3.0` with patch releases, fixture generator and fixtures (A54); the five
  theory profile tests that pinned 0.1.0 read their version (README headers follow); naming map and CHANGELOG.
- 2026-12-02 the first `CORE_VERSION` 2.0.0 dry run failed 14 contracts tests: the `incompatible_version` registry
  fixture asked for core `>=2.0,<3.0`, which 2.0.0 satisfies; the generator now asks for `>=99.0,<100.0` (within A54's
  "the fixture generator and its fixtures follow"). Second dry run: 2268 OK (R6).
- 2026-12-02 gate items at d1b22653a in the capture environment: item 2 fails on the same 5 files as at base, item 4
  differs on the 23 old-id cases (each refused with the removal message) and on the 5 `p5base_*` cases that differ at
  base (measured at 3418ced86): R1, R2 pass under A53, A52. R3, R4, R6 pass. Item 3 is due (reading paths changed):
  dispatched, not submitted (E7.3).
- 2026-12-02 not covered by A54 (STOP, E7.1 for the lead or author): two committed example outputs record the old
  profile versions (`eic-profile-routing`, `bc-propagation-fit`; 6 `tests.examples` failures until regenerated).
- 2026-12-02 E8 report: task id-removal, state **blocked** (E7.3 item 3; the example outputs above); worktree
  `$HOME/hep-research-dc/h-remove074`, branch `detector-content/h-unit/H-REMOVE074`. Gates: R1, R2
  unchanged from base (A52, A53); R3, R4, R6 pass; R5 gap (gate record `simcal-gates/id-removal-0.74.md`). No section
  8.7 threshold; everything synthetic. Needed: the user's approval of each item-3 submission; a decision on the two
  example outputs. Next: run item 3, merge it, the fresh-context review.
- 2026-12-03 item 3 (R5) at 0c0e3b277, submitted with the author's approval (jobs 8131810-8131815; node exclusions),
  phase 4 and the merge by the lead (`login.sh`). Every item passes except the phase-4 gate (`generic_layer` literal
  failure on 342c0ded3 only, its 11 tests pass: A53) and phase-3 part E (the 10 `zdc_fit_g4` tasks 8131815_0-9 each
  refused with `simcal.legacy_schema_id_removed: g4sim-calib-eval-state/1` for the recorded products'
  zdc-fixture state file nominal.json, outside the repository; checked in the 10 logs, no other log carries it).
  The author judged the latter as expected: A59 (recorded by the lead, 54958baf5). R5 passes under A53 and A59.
- 2026-12-03 the author's decision on the example outputs ("Regenerate both"): both regenerated under
  `HEP_RESEARCH_REPRODUCIBLE=1`. Besides `profile.version` (and the eic report's line that prints it), two writer
  fields move that this task did not cause: eic `plugin_version` (0.66.0 -> 0.73.1) and bc-propagation-fit
  `combined_sha256` (the node artifacts carry `make_artifacts.PLUGIN_VERSION`, 0.73.0 at the last regeneration
  c67107d7e, 0.73.1 now); both are excluded from the reproduction tests. Committed: the `profile.version` fields and
  the eic report line only; the writer fields are left as they were, reported to the lead.
  `tests/examples/test_bc_propagation_fit.py` reads the profile version. State: gates-recorded; next, the review.
- 2026-12-03 the lead found that A59 was incomplete: phase-3 unit task 1 (`units|g4sim_zdc_positive`) also reads the
  recorded products, and its 5 Geant4-product tests are refused. The author extended A59: A61 (recorded in this
  worktree, 25e659a42, the lead's text). Checked from the task's output: 35 tests, 30 passed, the 5 of A61 errors each
  with the removal message; no other task output has a non-passing outcome. My session-3 check had read only the logs.
  R5 passes under A53, A59 and A61.
- 2026-12-03 fresh review V-H-REMOVE074 (verdict rework, F1-F8); A62 (the "Regenerate both" decision, recorded late)
  and A63 (the provider keeps 0.1.0) recorded by the lead (c918057da). Rework, commits 8bb664c41 to 0c25e1c7f: F1 the
  closed-form provider declares its own version 0.1.0 (A63): `test_propagation_fit` 54 OK, the propagation-fit
  example passes every criterion at its default toys, the provider registry lists 0.1.0 as the hv1-request fixtures
  name; F2 the cr_propagation test pins read the profile version (128 OK); F3 the ml-classifier-to-inference outputs
  record synthetic-collider 1.0.1, the same A54/A62 kind of follow-up as the two outputs of A62 (only the profile
  version fields and the cited sha256 of the edited ml_artifact.json committed; versions.plugin and the PNG also move
  on regeneration and are left); F7 the refusal matches the whole value; F8 schema description and CHANGELOG bullet;
  F4/F6 gate record wording. Repo-wide search for the 14 old profile versions: example project pins in five READMEs
  updated; committed artifacts that only record the version that wrote them left; the behaviour eval cases
  `l2_execution.json` and `l3_composition.json` (repository `evals/`, outside the plugin) pin qed-benchmark 1.0.0,
  listed for the lead; dated records in docs/dev left. WIP: the full unit suite (`run_all_checks.py --part units`)
  was started at 0c25e1c7f and stopped on the author's request before it finished; the static checks of the rework,
  its re-registration and the second fresh review are not done.
- 2026-12-03 rework, session 5. Full unit suite (`run_all_checks.py --part units --jobs 4`) at 1f0f36193 and at the
  base a324bd805 (exported tree) side by side: base 11692 tests, 0 failures; head 11680 tests, 3 failures, all in
  `tests.core.test_provider_conformance_mixin`, which built its requests from the profile version (the F1/F2 pattern
  after A63); it now requests the declaration's own version (5430c9f63), 2 OK. Two modules ran past 600 s under
  load from other users and pass alone (`test_simcal_vmodel_infer` at both trees; `test_design_minimal_spectrometer`,
  not touched by this branch, at head); every other difference is this task's removals or base-tree skips that need
  a git checkout. The behaviour eval cases now pin qed-benchmark 1.0.1 (3 places) and ams-02 2.2.1 (2 places, stale
  2.0.0 before this branch) (161743cfb). Gate record: sections "Review V-H-REMOVE074" and "Test coverage" added.
  The static checks run after this registration; their results are in the gate record ("Test coverage").
- 2026-12-03 fresh review V-H-REMOVE074 round 2: confirmed, minor findings N1-N4 and notes N5-N7. Post-review
  record fixes (db2074980): the CHANGELOG bullet lists the 14 profile versions old -> new (N1, checked against
  profile.json at a324bd805 and at head); gate record: A62, A63 in the Approvals row, the refusal pattern in its
  fullmatch form, open item 3 "above", the head full-suite run labelled 161743cfb (its JSON's `git_commit`; differs
  from 1f0f36193, the log files' name, only in `evals/`) (N2); the status note lists all approvals (N4). N3 (no
  approval row for the ml-classifier-to-inference regeneration) is the author's decision: open item 6 of the gate
  record says it awaits an approval row from the author; no row recorded here.
- 2026-12-03 the author approved the ml-classifier-to-inference regeneration under synthetic-collider 1.0.1 (N3):
  A65, recorded in `simcal-approvals.md` (the author's answer quoted). Gate record: open item 6 closed citing A65; A65
  in the Approvals row; the state paragraph and open item 3 say review 2 CONFIRMED. Status note and CHANGELOG bullet
  list A65; the status note no longer says the second fresh review is next.

## Open Questions

- The ams02-research companion's core range (A54): released there before 0.74.0; outside this repository.
- Whether `tasks.id-migration` in `simcal-status.json` becomes `merged` (E3.6: only on a human's word): the lead.

## References

- `docs/dev/simulator-calibration/simcal-task.md` Part A (E1-E12); `docs/dev/simulator-calibration/simcal-approvals.md`
  A39-A57.
- `docs/dev/simcal-naming-map.md`; `docs/dev/simulator-calibration/simcal-tasks/id-migration.md`;
  `docs/dev/simulator-calibration/simcal-gates/id-migration-0.73.md`.
- `skills/hep-computing/references/task-authoring-guide.md`, `skills/hep-computing/scripts/lint_task.py`.
