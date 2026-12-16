# Simulator calibration task: the simcal id migration (attestation) and the Stage B checker questions Q1-Q4

Placeholders: `$AMS_SHARED` is the maintainer's folder in the site's shared Ceph work area (also reached as `~/AMS/<user>`); `$HOME` is the maintainer's home folder on the login node.

## Background

The simcal rename (0.70.0, A34) moved the simcal schema ids from `calibration-*/1` to `simcal-*/1`; the old ids stay
readable through `core/simcal/legacy.py`, whose aliases are removed in 0.73.0 (A39, `REMOVED_IN`). Files written by 0.69.0
and earlier carry the old ids, and four kinds of them (contract, plan, data release, result) carry a hash that covers the
`schema` field, so rewriting an id changes a hash that other files cite. The lead's design study (read-only study of main
051928ebc, release 0.72.0) lists the files, the hash chain a rewrite invalidates, and three strategies. The author chose
option (c) now and the verifying core of (a) later (A40-A43), and added the four Stage B checker questions of
`core/simcal/chain.py` and `core/stats/template_fit.py` to the same simcal-protocol PR (A44).

This is a named task, not a phase of Part B section 17: it has no section 17 row and no section 8.7 threshold. It runs
under Part A of `simcal-task.md` (E2 worktree, E4 loop, E5 card, E6 gate record, E7 stop points, E8 report).

## Objective

#### Goal

Ship, off by default in 0.72.x, the means to retire the old ids at 0.73.0 without rewriting any user file: a tool that
verifies old-id files and writes a `simcal-id-attestation/1`, a reader rule that (once one switch is flipped at the
0.73.0 release) reads an old id only for an attested document, the attestation of the 23 old-id golden inputs of the
phase-5 identity gate (A41), and the verifying rewrite core behind `--rewrite`, unused until the author approves it (A40);
and fix the checker questions Q1-Q3, with Q4 reproduced first (A44). The phase-5 gate items 2 and 4 stay passing.

## Scope

### In Scope

#### Scope checklist

- [ ] A40-A44 recorded in `simcal-approvals.md` (E7.1) before any other work.
- [ ] Attestation tool `contracts/migrate_simcal_ids.py` (new; A43 location): `PATH... --check | --attest OUT | --rewrite OUTDIR --record OUT [--dry-run]`; JSON report `{status, files, open_citations, refusals, hash_map}`; exit 0 ok, 1 refused (a self-hash that does not recompute, a rewrite over an open citation or without its payload), 2 bad input (unknown old-looking id, unreadable or non-JSON file, no file). Design section 5 with (c).
- [ ] Engine module `core/simcal/migrate.py` (new): load set (files and folders, nested documents of fixtures), citation graph, `verify()`, `attest()`, `rewrite()`; never writes in place.
- [ ] The rewrite core (A40, design option (a)): verify every hash first; refuse an open citation or a result without its version payload; rewrite bottom-up (releases, plans, contracts, results and their payloads), event records left as written (A43); a rewritten result whose validation data were opened gains `id-migrated` in `grade.flags` and its record says its lock is attested only by the record (A42); results keep grade and uses (A43). Writing files is refused while `REWRITE_APPROVED` is false; `--dry-run` computes the record only.
- [ ] Reader rule (design section 5, `legacy.is_schema` gains an attestation set): `core/simcal/legacy.py` `ATTESTED_ONLY = False` in 0.72.x; the 0.73.0 release sets it to `True` (one switch). When on, `is_schema` and `core/simcal/io.py` `load` accept an old id only for a document whose canonical SHA-256 (or an enclosing document's) is in an attestation named by `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS`; the environment variable `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=1` turns the rule on early (it cannot turn it off).
- [ ] Schemas (new): `contracts/schemas/simcal_id_attestation.json`, `contracts/schemas/simcal_id_migration.json`.
- [ ] A41: the attestation of the 23 old-id golden cases' inputs, new file `tests/core/data/simcal_p5_identity.attestation.json` beside the golden; the harness `tests/core/simcal_phase5_gates.py` passes its path to the CLI cases through the environment (no effect while the switch is off); golden and gate rule unchanged.
- [ ] Tests, new module `tests/core/test_simcal_migrate.py` (design section 5 list): round trip on `tests/core/data/legacy-0.69/` (8 files, nested fixtures); the 23 golden cases under the switch with the attestation byte-identical to the golden; a real chain built in the test (releases, contract, plan, result with payload, downstream result, ledger with an opening); idempotence; negative controls: tampered `result_sha256`, citation outside the set (rewrite refused), unknown id, ledger with an opening (attested with `validation_opened`, rewrite adds `id-migrated`), byte-modified attested file (refused under the switch), tampered attestation (ignored), the 23 cases without the attestation under the switch (they differ).
- [ ] Docs: `docs/dev/simcal-naming-map.md` (alias window: attestation, the 0.73.0 switch), `core/OWNERS.json` (purpose of simcal lists `migrate`), CHANGELOG entry proposed.
- [ ] Q1 (A44): a response-pipeline binding naming a stage parameter that the bound node's stage never reads gets a finding `binding.parameter_not_read` from `g4sim_findings` (plan level: the node's Table 1 row), and the parameter gets no candidate.
- [ ] Q2 (A44): a mid-chain injection reference on an edge before response stage 3 gets a finding `binding.injection_before_stage3`.
- [ ] Q3 (A44): a known-photon-count injection between a full-optical-tracking node (Table 1 row 1, e.g. DIRC/RICH `tir`) and the PDE node (row 4a) gets a finding `binding.injection_optical_pde` unless the PDE split is declared with the sensor surfaces set to efficiency 1 (`contract.pde_split.sensor_surfaces`, checked against the detector spec by `simcal_contract.py --model-documents`) and the plan's `node_binding.pde_split`.
- [ ] Q4 (A44): CHK-AT-08-01's reproducer run against `core/stats/template_fit.py` `bb_fit`; fixed only if reproduced.
- [ ] Ledger and advisory drafts for Q1/Q2 (and Q3/Q4 if they change a released verdict) in the lead's output folder.
- [ ] Gate record `docs/dev/simulator-calibration/simcal-gates/id-migration-0.73.md` (new; E6).

### Out of Scope

- Flipping `ATTESTED_ONLY`, removing the `core.calibration` shim, the `calib_*.py` stubs and `g4sim_calib_eval.py`, and bumping `CORE_VERSION` to 2.0.0: the 0.73.0 release (A39).
- Using `--rewrite` on any file, and wiring the record's hash map into the engine's readers (Ledger opening, `deps.upstream_change`, `deps.identity_decision`, `use.check_export`, `contract.check`): after the author approves the rewrite (A40).
- Editing goldens, protected harnesses, phase-0..4 cards or gate records, or Part B.
- Submitting Slurm jobs (E7.3): dispatch scripts only.
- Running the generators (skill scripts index, interpreter guard, ledger, render_index, capability_map, make_cases, reference_inventory).

## Repository Context

- `core/simcal/legacy.py`: the old-to-new id map (10 ids), `is_schema`, `REMOVED_IN = "0.73.0"`.
- `core/simcal/io.py`: `load` is the reading point of every `simcal_*.py` script; `contract_and_plan` calls `is_schema` on fixtures.
- Hashes covering `schema`: `core/simcal/contract.py` `lock_hash`; `core/simcal/data_release.py` `release_hash`, `kappa_id`; `core/simcal/validate.py` `kappa_record`; `core/simcal/deps.py` `update_digest`, `version_id`, `finalize_result`.
- `core/simcal/chain.py`: `binding_row`, `binding_findings`, `g4sim_findings`, `g4sim_candidates` (Q1-Q3); `core/simcal/design_g4sim.py` `SENSOR_FIELDS`, `ELECTRONICS_FIELDS`.
- `core/stats/template_fit.py` `bb_fit` (Q4).
- `tests/core/simcal_phase5_gates.py`: items 2 (`prior_gates_static`) and 4 (`default_off_identity`, golden `tests/core/data/simcal_p5_identity.json`, capture environment Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1).
- `tests/core/test_simcal_compat.py`, `tests/core/data/legacy-0.69/`: the 0.70.0 compatibility tests and 0.69.0 files.
- Precedent: `contracts/migrate_statistical_result.py`; `docs/dev/simcal-naming-map.md`; `docs/dev/simulator-calibration/simcal-gates/rename-0.70.md`.

## Technical Approach

1. Worktree `$HOME/hep-research-simcal-idmig`, branch `simcal/id-migration` from main 051928ebc (E2; a named task, so the path is not `hep-research-simcal-phase-<n>`).
2. Record A40-A44; write and register this card before any judged run (E4.4).
3. Implement in small commits `simcal id-migration: ...`: the reader switch (off), the engine module, the CLI and schemas, the golden attestation, the tests, Q1-Q3, docs.
4. Run the tests and negative controls, the common checks, then phase-5 items 2 and 4 in the capture environment. Q1-Q3 change verdicts: a golden case that covers them is a gate conflict (STOP, no golden edit without an approval).
5. Item 3 (`prior_gates_rerun`): engine reading paths change (Q1-Q3 in `chain.py`; the reader switch, off), so the dispatch scripts are written and the submission waits for the user (E7.3).
6. Gate record, result file and E8 report; the review (E4.10) is the lead's fresh verifier.

## Deliverables

#### Deliverables

- `contracts/migrate_simcal_ids.py`, `core/simcal/migrate.py`, `contracts/schemas/simcal_id_attestation.json`, `contracts/schemas/simcal_id_migration.json`, `tests/core/test_simcal_migrate.py`, `tests/core/data/simcal_p5_identity.attestation.json` (new files).
- `core/simcal/legacy.py`, `core/simcal/io.py`, `core/simcal/chain.py`, `tests/core/simcal_phase5_gates.py` (environment for CLI cases only), `docs/dev/simcal-naming-map.md`, `core/OWNERS.json` (modified); `core/stats/template_fit.py` only if Q4 reproduces.
- Tests for Q1-Q3 (new tests in `tests/core/test_simcal_migrate.py` or the chain tests).
- `docs/dev/simulator-calibration/simcal-gates/id-migration-0.73.md` (new gate record), this card, its registry entry.

## Acceptance Criteria

#### Decisions this phase depends on

- Strategy (design item 1): A40 (needs the author; recorded).
- The 23 old-id golden cases (item 2): A41 (needs the author; recorded).
- Files whose validation data were opened (item 3): A42 (needs the author; recorded).
- Event records, grades and uses, exported g4sim records, tool location, card registration (items 4-8): A43 (needs the author; recorded).
- Q1-Q4 in this PR: A44 (needs the author; recorded).
- Routine engineering (design study): CLI and report shape, discovery and graph order, canonical writing, exit codes, notice wording, test layout, which ids are neutral. Recorded in the execution log.

#### Thresholds and test designs

Fixed before any run; never loosened.

- T1 `prior_gates_static` (phase-5 item 2): passes by its rule at the gate commit (no protected file changed since the phase-5 base; phase-0..4 registry entries equal).
- T2 `default_off_identity` (phase-5 item 4): 55 of 55 cases byte-identical, `MASKED_KEYS` empty, judged only in the capture environment (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1); any other environment is `incomplete`, not judged.
- T3 the 0.73.0 flip (A41): with the switch on and the golden attestation, the 23 old-id cases are byte-identical to the golden (returncode, stdout, outputs); with the switch on and no attestation, every one of the 23 differs (negative control). Judged in the capture environment like T2.
- T4 every test of `tests/core/test_simcal_migrate.py` passes; each negative control of the scope checklist is caught (the test asserts the refusal or the finding); each positive control passes.
- T5 Q1-Q3: each new finding fires on its negative case and not on the unmodified binding examples in `skills/hep-detector/assets/simulation-calibration/` nor on the positive controls (3/4a with the PDE split; 1/4a with the split declared on its sensor surfaces).
- T6 Q4: a toy is off when 2(NLL_tool - NLL_oracle) > 0.1 in an independent oracle likelihood while the tool reports no failure; reproduced means at least one off toy in the CHK-AT-08-01 grid (5e4, 5e5, 1e6 events per bin; c = 1e-2, 5e-2; at least 5 toys per cell).
- T7 common checks: `tools/check_layering.py`, `tools/check_wiring.py --since hep-research--v0.72.0`, `tools/check_packaging.py`, `tools/check_naming.py` pass; Python 3.9 grammar; every `subprocess.run` has a timeout.
- T8 `prior_gates_rerun` (phase-5 item 3): each earlier item passes by its own registered rule at the gate commit (Slurm; each submission approved by the user).

## Validation

#### Environment

- Login host, `nice`, at most 4 processes; never the full unittest suite on the login host.
- Tests: `$AMS_SHARED/hep-detector-content/venv/bin/python3` (Python 3.13.2, NumPy 2.4.6, SciPy 1.17.1).
- Gate items 2 and 4 and T3: the capture environment, conda env `ml` (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1).
- Slurm (item 3): `edr1-al9_short_serial`, account `ams`, node Python 3.13.18; scripts only, submitted by the user's approval.
- hep-research 0.72.0 (main 051928ebc), `CORE_VERSION` unchanged; standard library plus NumPy/SciPy (section 14). g4sim is not run.

#### Risks and stop points

- A Q1-Q3 finding on a golden input changes a golden output: gate conflict, STOP (E7.4), no golden edit without an approval.
- Item 3 needs Slurm: STOP with the dispatch list (E7.3).
- A design point left to the author and not settled by A40-A44: STOP (E7.1).
- Using `--rewrite` on users' files is irreversible: refused in code until approved (E7.8).
- Mutable working states (`calibration-ask-tell/1`, `g4sim-calib-eval-state/1`) and appended event records (ledger, decisions) change their hash when written again; under the 0.73.0 rule they need a fresh `--attest` after each write. Reported for the 0.73.0 release.

#### Execution log

- 2026-11-30 started on the lead's brief (H-SIMCAL-MIG): worktree `$HOME/hep-research-simcal-idmig`, branch `simcal/id-migration` at 051928ebc (release 0.72.0), verified (toplevel, branch, separate worktree); a named task, so the path is not `hep-research-simcal-phase-<n>`. A40-A44 recorded first (64a879629).
- 2026-11-30 design study claims checked: `lock_hash` contract.py:58-60, `release_hash` data_release.py:29-37, `kappa_id` 40-43, `kappa_record` validate.py:303-309 (plan hash by `json.dumps(sort_keys, compact)`, ASCII escapes, not `canonical_sha256`), `finalize_result` deps.py:150-179, T2 shape deps.py:432, `PROTECTED` simcal_phase5_gates.py:181-184, `MASKED_KEYS = ()`; 23 of the 55 golden cases carry old ids (40 occurrences).
- 2026-11-30 card registered (2b00fed5, card_commit 5ea23fce4) before any judged run.
- 2026-11-30 implementation (commits 831d0d4c5 to 08bff9f3d): the reader rule, off (`legacy.ATTESTED_ONLY`, `io.load`); `core/simcal/migrate.py` and `contracts/migrate_simcal_ids.py`; the golden attestation and the harness's environment for CLI cases (A41); Q1-Q3 in `chain.g4sim_findings`; two schemas; Q4 fix in `template_fit` (`_fit_bb`); tests; docs. Readings are recorded in the gate record ("Readings recorded").
- 2026-11-30 Q4 reproduced before any fix (T6): 9 of 30 toys off at 051928ebc's `template_fit.py`, 0 of 30 after (`$WORK/out/H-SIMCAL-MIG/1/q4/`).
- 2026-11-30 gate items at 08bff9f3d in the capture environment: item 2 and item 4 fail by their rule exactly as at the 0.72.0 base (the 5 renamed harness files; 7 rename-era cases). Their A38 form passes. T1/T2 were registered without allowing for the pre-existing rename differences (my registration error), so this is reported under E7.4, not re-judged. T3 to T7 pass; T8 (item 3, Slurm) is dispatched, not submitted (E7.3).
- 2026-11-30 E8 report: task id-migration, state **blocked** (E7.3 item 3 Slurm submission; E7.4 the judgement of items 2 and 4 as unchanged from 0.72.0); worktree `$HOME/hep-research-simcal-idmig`, branch `simcal/id-migration`. Gates: T3-T7 pass; T1, T2 fail by rule as at base; T8 gap (gate record `simcal-gates/id-migration-0.73.md`). No section 8.7 threshold; everything synthetic. Needed: the user's approval per Slurm submission of `$WORK/out/H-SIMCAL-MIG/1/slurm/submit.sh`; an author decision on T1/T2; two SFA numbers from the lead. Next: run item 3, merge it with `--merge-rerun`, then the fresh-context review.
- 2026-11-30 registration error (mine): T1 and T2 were registered as "passes by its rule", without allowing for the differences inherited from the 0.70.0 rename. Those differences make both items fail by rule at the 0.72.0 base too. The thresholds are not changed. The lead relays the author's decision A45: judged against the inherited base, A38 form. I did not write its approval row myself: the permission check refused an approval that reached this session through the lead.
- 2026-11-30 item 3 (T8): the Slurm arrays ran at 04bef0947, submitted with the user's approval (`$WORK/out/H-SIMCAL-MIG/1/slurm/submitted-jobs.txt`). Misc task 4, the phase-2 segmented gate, was killed out of memory at 6000M (8061653_4) and at 16000M (8064851_4), and completed at 64000M (8065721_4; MaxRSS about 33 GiB). `login.sh` (phase 4, then `--merge-rerun`): 10 of 10 earlier items pass (`rerun-merged.json`, 8455c57b…). SFA numbers 062 (Q1-Q3) and 063 (Q4) are taken from the lead.
- 2026-11-30 E8 report (update): state gates-recorded. T1/T2 are unchanged from base under A45, whose approval row is pending (user or lead). T3-T8 pass. The fresh-context review (E4.10) is with the lead.
- 2026-11-30 A45 recorded by the lead (50e1f16b4): T1/T2 are judged against the inherited 0.72.0 base. My registration error (T1/T2 registered without the inherited rename differences) stands as noted above.
- 2026-11-30 rework 2 after the fresh review V-H-SIMCAL-MIG-1 (verdict rework, V1-V8), from 457d49bf2. V1: Q3 enforces efficiency 1, from the plan's `node_binding.sensor_efficiency` at plan level and from the production detector spec through `--model-documents` (b0bfbef26). V2-V5, V7: the fixtures' `release`, lineage, `nuisance_versions`, `kappa`, unproven openings refused, non-string `schema` values (0b45dffaa). Tests, the golden attestation regenerated (26 documents; golden unchanged), and V8 in the naming map (e13aa35df). Items 2 and 4 rerun at e13aa35df: same as base (A45). T3-T7 pass. Item 3 is due again because `chain.py` and `pde_split.py` changed: dispatch written, STOP E7.3.
- 2026-11-30 item 3 at the rework head d84fe3c41 (submissions approved by the user): arrays 8066522-8066527 all COMPLETED, with misc task 4 at 64000M (MaxRSS about 33 GiB). `login.sh`: 10 of 10 earlier items pass (`2/slurm/rerun-merged.json`, a827b15c…). E8: state gates-recorded; T1/T2 unchanged from base under A45; T3-T8 pass; nothing blocked.
- 2026-11-30 step 3, A46 (recorded by the lead, a9835a859; amends A39 and A40): in 0.73.0 the rule is on by default and `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` is a temporary opt-out (a warning once per id); 0.74.0 removes the opt-out and the old ids, `CORE_VERSION` 2.0.0. Implemented in `legacy.py` (`RULE_ON_IN` 0.73.0, `REMOVED_IN` 0.74.0, `opted_out`, `opt_out_warning`) at 1a9fe6b03, with tests (b11fd7357) and docs (bdef873e2). T3-T5 and T7 rerun in the capture environment: pass. Item 3 is not rerun: with the default off no reading path changed. Open for the author (E7.1): A46 does not say whether the shim and stubs move from 0.73.0 to 0.74.0; their notices are unchanged.
- 2026-11-30 step 4, A47 (recorded by the lead, 28da29cb7; completes A46): the shim and the 18 `calib_*.py` stubs plus `g4sim_calib_eval.py` are removed in 0.74.0 with the old ids. Their notices, the hep-statistics README, `core/OWNERS.json`, the naming map "Removal" bullet and the test comments now name 0.74.0, which settles the E7.1 item of step 3. Item 3 is not due (notice and comment text only).
- 2026-11-30 rework 4 after the second review V-H-SIMCAL-MIG-2 (verdict rework; V9-V13). V9: the model-documents Q3 rule applies only to an injection into the PDE node of a fixed split without an efficiency map or mapping (6dd17d8f0). V10-V12: fixture ordering, opening evidence, kappa over either plan-hash form (abcd4dd10). Tests in 4932f3664. V13 docs in 342c0ded3. T3-T5 and T7 rerun in the capture environment: pass. `reference_inventory --check` is stale (`index.md` changed; regeneration is the lead's). Item 3 is due (`pde_split.py`, `simcal_contract.py` changed): dispatch written, STOP E7.3.
- 2026-12-01 follow-up H-SIMCAL-FOLLOW after the third review V-H-SIMCAL-MIG-3 (verdict pass; V14-V16), in a separate worktree (branch `detector-content/h-unit/H-SIMCAL-FOLLOW` from ac2ed5603) so the item-3 rerun pin stays. V14: the rewrite's hash index prefers a top-level carrier and a citation whose new hash is known does not wait (68b931363, test `test_nested_copy_of_a_top_level_plan`). V15, V16: hep-detector `index.md` states the narrowed Q3 rule's limits; the Unreleased title names A46/A47 (04b7d638b); gate record: superseded V3/V4 sentence removed, third review and resolutions added. Item 3 not due for this change (`migrate.py` is on no engine path the earlier gates exercise). Scope, thresholds T1-T8 and test designs unchanged.
- 2026-12-01 H-SIMCAL-FLIP (lead's brief; worktree `$HOME/hep-research-dc/units/H-SIMCAL-FLIP`, branch `detector-content/h-unit/H-SIMCAL-FLIP` from aa9a0f2b4), part A, release-independent: the release plan's dry run of the flip (H-REL073, `ATTESTED_ONLY = True` as the only edit) failed 7 tests, the 0.72 off-by-default test and six 0.70.0 compatibility tests that read `tests/core/data/legacy-0.69/` unattested. New `tests/core/data/legacy-0.69.attestation.json` (13 documents; written by `contracts/migrate_simcal_ids.py tests/core/data/legacy-0.69 --base tests/core/data/legacy-0.69 --attest ...`, data files unchanged); `test_simcal_compat.py` runs its scripts with that attestation named and the inherited rule variables dropped, attests its synthetic `{"schema": old_id}` documents in process, checks the attestation is the tool's output, and gains `RuleCases` (rule on: attested read, unattested refused with exit 2; the opt-out `=0`; the release default without an attestation). `test_simcal_migrate.py` `test_off_by_default_in_0_72` becomes `test_switch_follows_the_release`: `ATTESTED_ONLY` equals (plugin manifest version >= `RULE_ON_IN`), then off: read; on: refused, read with `=0`, read when attested. Reading on approvals (E7.1): no new author approval is needed for this attestation. `legacy-0.69/` is unit-test data, not a gate golden; no protected file (`PROTECTED` of `simcal_phase5_gates.py`) and no gate harness reads it; the data are not edited; the attestation is A40's mechanism applied to test inputs. A41 was needed because it changed how the phase-5 identity gate's golden inputs are read. The rename-0.70 gate record (item 5) is unchanged and stays true at its commit. The lead confirms or overrules this reading. With the switch off: `test_simcal_compat` and `test_simcal_migrate` 44 tests OK (1 skip, T3 outside the capture environment); layering and naming checks pass. The flip itself (part B) is prepared as one separate commit on top, to be applied at the 0.73.0 release; scope, thresholds T1-T8 and test designs unchanged.
- 2026-12-01 H-SIMCAL-FLIP rework after the fresh review V-H-SIMCAL-FLIP (verdict confirmed; F1-F6): A48 (recorded by the lead, 2da9b5c76) is the author's approval of the legacy-0.69 attestation and supersedes my reading above that no approval was needed. Part A also has 5580a92d5 (the opt-out case expects one warning per old id, nested ones included; found by the run with the switch on) and the F1 fix (the in-process rule tests drop the caller's `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY` and `HEP_RESEARCH_SIMCAL_ID_ATTESTATIONS`, with a test that runs them with the variables exported). F3 (wording after the flip) goes into the single flip commit; F5 (the flip and the 0.73.0 version bump land together) is for the release. Scope, thresholds T1-T8 and test designs unchanged.
- 2026-12-01 H-SIMCAL-T8 (lead's brief): item 3 (T8) at the rework-4 head ac2ed5603, each submission approved by the user (arrays 8074515-8074520; after the Ceph fault, 8084711 misc task 4 at 64000M and 8084712 p2g1 tasks 0, 12-32, approved by the author). Every Slurm item passes by its rule; the phase-4 gate fails by the literal rule of `generic_layer` only because 342c0ded3 (review V13) touched hep-detector `simulation-calibration/index.md` and a `description` string of `contracts/schemas/simcal_plan.json` together; its 11 tests pass (`$WORK/out/H-SIMCAL-MIG/4/slurm/rerun-merged.json`, `$WORK/out/H-SIMCAL-MIG/4/slurm/p4/gate.json`). A49 (the author; recorded on the lead's brief, 06c62a493): judged as pass, A45-style, the literal failure stated in the gate record. T8 is complete; state gates-recorded. Item 3 is not due for H-SIMCAL-FOLLOW (`migrate.py` only) nor for H-SIMCAL-FLIP part A (test files and attestation data); the flip's own Slurm rerun is a release-time item (F6 of V-H-SIMCAL-FLIP). Gate record: State line (V17), T8 rows, the third review's A46 slip corrected by the lead. Scope, thresholds T1-T8 and test designs unchanged.
- 2026-12-01 lead, campaign simcal-int-1 (2f132e6ab): mypy found 9 type errors in migrate.py, migrate_simcal_ids.py, chain.py and legacy.py, and T3 ran on the login host with the capture versions but several BLAS threads (contrib_variance differed). Fixed in 8d23c1323: type-only (annotations, typing.cast, a renamed loop variable; no runtime change) and T3 also requires one BLAS thread, as the gate record's capture environment states. Item 3 not due: no reading path changes. Capture environment, one thread: test_simcal_migrate, test_simcal_compat, test_simcal_phase5_gates, test_simcal_chain_rule_oracle 72 of 72; mypy clean.

## Open Questions

- For the 0.73.0 release (not this unit): mutable working states and appended event records under the attested-only rule (re-attest after each write, or a writer that emits the new id); `use.py` learns `id-migrated` as an information flag when the rewrite is approved.
- Requires confirmation (lead): the advisory number (next free SFA after any H-KAPPA2 drafts).

## References

- `docs/dev/simulator-calibration/simcal-task.md` Part A (E1-E12); `docs/dev/simulator-calibration/simcal-approvals.md` A34, A38, A39, A40-A44.
- `docs/dev/simcal-naming-map.md`; `docs/dev/simulator-calibration/simcal-gates/rename-0.70.md`.
- Part B section 11.4 (Position of the PDE and the injection-point split; Table 1, Table 2), section 6.7 (PDE split).
- `skills/hep-computing/references/task-authoring-guide.md`, `skills/hep-computing/scripts/lint_task.py`.
