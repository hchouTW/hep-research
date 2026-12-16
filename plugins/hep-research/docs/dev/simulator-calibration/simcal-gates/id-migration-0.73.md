# Simulator calibration gate record: the simcal id migration and checker questions Q1-Q4 (before 0.73.0)

Placeholders: `$HOME` is the maintainer's home folder on the login node.

**State: gates recorded; T8 complete under A49.** Item 3 (`prior_gates_rerun`) at the rework-4 head ac2ed5603: every Slurm item passes by its rule; the phase-4 gate fails by the literal rule of its item `generic_layer` only because 342c0ded3 (review V13) touched a specialization document and a `description` string of `contracts/schemas/simcal_plan.json` in one commit, and the author judged it a pass (A49). Items 2 and 4 are judged unchanged from the 0.72.0 base under A45. T3-T5 and T7 pass at 342c0ded3. After ac2ed5603 the follow-up H-SIMCAL-FOLLOW (V14-V16) and H-SIMCAL-FLIP part A (the legacy-0.69 attestation, A48) were joined to this branch (d6bcfd718); item 3 is not due for either (below). The flip itself (part B) stays off this branch until the 0.73.0 release; its Slurm rerun of `tests/core/test_simcal_*` under the flip is a release-time item (F6 of V-H-SIMCAL-FLIP). `tools/reference_inventory.py` needs a regeneration by the lead (hep-detector `simulation-calibration/index.md` changed).

- **The tool, the off-by-default reader rule and the golden attestation work.** The attestation tool, the 0.73.0 reader rule and the attestation of the 23 old-id golden inputs (A41) pass their tests and negative controls.
- **The 0.73.0 flip keeps the golden (T3).** Under the rule with the attestation, 21 of the 23 old-id cases are byte-identical to the golden. The other 2 differ since 0.70.0 by script names, and agree in exit code. Without the attestation every case is refused.
- **Q1-Q4 are fixed, with tests.** Q4 was reproduced first: 9 of 30 toys were off before the fix and 0 of 30 after. Q3 now enforces efficiency 1 (review V1): at plan level from the plan's stated `node_binding.sensor_efficiency`, and with `--model-documents` from the production detector spec.
- **Items 2 and 4 fail by their registered rule, exactly as at the 0.72.0 base.**
  - Item 4 (`default_off_identity`): 48 of 55 cases are identical. The 7 that differ are the ones that already differ at 051928ebc: the two `contract_check_*` script-name cases and the five `p5base_*` case-code cases, all from the 0.70.0 rename.
  - Item 2 (`prior_gates_static`): the 5 rename-changed harness files are flagged, as at base.
  - The A38 form of both items passes.
  - These items were registered as "passes by its rule" (T1, T2) without allowing for the pre-existing rename differences. That was my registration error. The author decided A45: they are judged against the base they inherit.
- **Item 3 (`prior_gates_rerun`) at the rework-4 head ac2ed5603: pass under A49.** Nine of ten items pass by their rule; the phase-4 gate fails only by the literal rule of `generic_layer` (342c0ded3, a description-only schema edit bundled with a page edit; its 11 tests pass). Earlier: 10 of 10 at d84fe3c41 and at 04bef0947. The Slurm arrays were submitted with the user's approval, each resubmission approved. Phase 4 and the merge ran on the login host. The phase-2 segmented gate needed 64000M: it was killed out of memory at 6000M and at 16000M (MaxRSS about 33 GiB).
- **T1/T2 judgement:** A45 (recorded by the lead, 50e1f16b4). At the rework commit e13aa35df the items give the same result: 48 of 55, rows identical to base; static, the same 5 files.
- **Review (E4.10):** V-H-SIMCAL-MIG-1, verdict rework (V1-V8); its text and the resolutions are below.

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/id-migration.md` (a named task, not a section 17 phase) |
| Worktree | `$HOME/hep-research-simcal-idmig` (verified: toplevel, branch, separate worktree) |
| Branch | `simcal/id-migration`, from `main` 051928ebc (release 0.72.0) |
| Gate commit | `08bff9f3d59c886ae45bd3af1f69d3c0941ebf64` (first evaluation); rework 2: `e13aa35df18cd805bcfc4e04c23e5b9a03f77b27` (items 2, 4, T3, tests; clean). Item 3 (T8): 10 of 10 at `d84fe3c41fd87706a95cc5245c549795baf2ff18` (rework head; later commits change only this record, the card log and the status) and earlier at `04bef0947`; rework 4: `ac2ed5603e9edededba0d0f4dd7ed165b74c6ce0` (9 of 10 by rule, the phase-4 gate under A49) |
| Task-card SHA-256 (as registered before any judged run) | `2b00fed515b69d438372cc5d3c6707db8730f60713a4762b868eb0f8f4b053f7` (first registration, `card_commit` 5ea23fce4) |
| Environment | Login host. Items 2 and 4 and T3: the capture environment (conda env `ml`: Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread. Other tests: the task venv (Python 3.13.2, NumPy 2.4.6, SciPy 1.17.1). Item 3: Slurm `edr1-al9_short_serial`, node Python 3.13.18; phase 4 and the merge on the login host (Python 3.13.18) |
| Versions | hep-research 0.72.0 plus this branch; `CORE_VERSION` 1.16.0 unchanged (proposal: minor bump at merge, since `core/simcal` and `core/stats` behaviour changed); contracts: 2 new schemas (proposal: contracts minor bump); g4sim not run |
| Approvals | A40-A49 (`simcal-approvals.md`; A45-A48 recorded by the lead: 50e1f16b4, a9835a859, 28da29cb7, 2da9b5c76; A49 on the lead's brief H-SIMCAL-T8: 06c62a493) |
| Evidence folder | `$WORK/out/H-SIMCAL-MIG/1/` (first run: `gates/`, `q4/`, `slurm/`), `$WORK/out/H-SIMCAL-MIG/2/` (rework 2: `gates/`, `slurm/`, drafts), `$WORK/out/H-SIMCAL-MIG/4/` (rework 4: `gates/`, `slurm/`, drafts) |
| Date | 2026-11-30; item 3 at the rework-4 head 2026-12-01 |

## Gates and thresholds (card "Thresholds and test designs")

| # | Threshold as registered | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| T1 | `prior_gates_static` passes by its rule | the 5 protected harness files changed by the 0.70.0 rename are flagged; this task changes no protected file; registry phase-0..4 entries 70 = 70, none differing; same at e13aa35df. The A38 form passes | fail by rule, as at base; **unchanged from base under A45** | `1/gates/items24-head.json`, `2/gates/items24-head.json` |
| T2 | 55 of 55 byte-identical, capture environment | 48 of 55 at 08bff9f3d and at e13aa35df. The 7 differing rows are identical to the item on 051928ebc | fail by rule, as at base; **unchanged from base under A45** | `1/gates/item4-base.json`, `2/gates/items24-head.json` |
| T3 | under the rule with the attestation the 23 old-id cases are byte-identical; without it every one differs | 21 byte-identical. The 2 `contract_check_*` cases have the golden's exit code and no refusal. Without the attestation all 23 are refused. Rerun at e13aa35df with the regenerated attestation (26 distinct documents) | pass | `2/gates/test_simcal_migrate.capture-env.log` |
| T3 (A46 note) | the same, plus the A46 opt-out (step 3, at bdef873e2) | with the switch flipped as at 0.73.0: an unattested old-id file is refused; `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` reads it with one `simcal.legacy_schema_id_opt_out` warning per id, naming 0.74.0; other values keep the rule on. In 0.72.x, 0 and other values keep the rule off, and 1 turns it on. The 23 golden cases are unaffected (T3 test passes); items 2 and 4 at bdef873e2 give rows identical to base | pass | `ReaderRule.test_a46_opt_out`; `3/gates/test_simcal_migrate.capture-env.log` (25 of 25); `3/gates/items24-head.json` |
| T3-T5 (rework 4) | as registered | at 342c0ded3 in the capture environment: `test_simcal_migrate` 29 of 29. The new tests are V9's classic-split counterexample (no finding), V1's 0.25 case with a PDE parameter on the `pde` node (finding at both levels), V10 to V12. Each fails on the pre-rework-4 code (6 failures). Also passing: pde_split 29, g4sim_binding 16, specialization 11, chain 7, phase5_gates 24, simcal_scripts 37. Items 2 and 4 give rows identical to base | pass | `4/gates/` |
| T4 | every test passes; each negative control caught | 24 of 24 in the capture environment. The rework's new negatives fail on the pre-rework code: 6 failures and 1 error on a tree with 457d49bf2's `migrate.py`, `legacy.py`, `chain.py` and `pde_split.py` | pass | `tests/core/test_simcal_migrate.py` |
| T5 | Q1-Q3 findings fire on their negatives; not on the 8 binding examples nor on the positive controls | as registered; Q3 also on the reviewer's efficiency 0.25 at both levels, none at efficiency 1 | pass | `CheckerQuestions` (5 tests) |
| T6 | Q4 reproduced if at least one toy has 2dNLL > 0.1 with no failure reported | before the fix 9 of 30 off: 5e5 c=0.01 1/5; 1e6 c=0.01 5/5; 1e6 c=0.05 3/5; 2dNLL 11.8-297; CLI exit 0, status ok. After the fix 0 of 30 (2dNLL at most 0.004) | reproduced; fixed | `q4/result.json`, `q4/repro_out.json`, `q4/repro_out_after_fix.json` |
| T7 | common checks; 3.9 grammar; timeouts | rerun at e13aa35df, bdef873e2 (A46), 52420a051 (A47) and 342c0ded3 (rework 4): `check_layering`, `check_wiring --since hep-research--v0.72.0`, `check_packaging`, `check_naming` exit 0; 3.9 parse ok | pass | command outputs |
| T8 | `prior_gates_rerun`: each earlier item passes by its rule (Slurm) | 10 of 10 at d84fe3c41: p0 Appendix C, p0 named, p0 fixtures, p1 gates 1 and 2, p2 gates 1, 2 and 3, p3 part E, p4. Arrays 8066522 (p0 69/69), 8066523 (misc 6/6, task 4 at 64000M: MaxRSS 34,904,660K, 18:46), 8066524 (p2g1 33/33), 8066525-8066527 (p3 17+107+10), all COMPLETED. Also 10 of 10 at 04bef0947 (memory history below) | pass | `2/slurm/rerun-merged.json` (SHA-256 `a827b15c…`), `2/slurm/p4/gate.json`, `2/slurm/login.out`, `2/slurm/submitted-jobs.txt`; `1/slurm/rerun-merged.json` |
| T8 (A46 step 3) | no rerun | With the default off, `attested_only()` and every reading path behave as at d84fe3c41 whatever the variable holds; only the notice text on stderr changed, and no gate compares stderr. The opt-out acts only when `ATTESTED_ONLY` is True, which no earlier gate sets | not due | `git diff d84fe3c41 bdef873e2 -- core/` (only `legacy.py`, `io.py` comment) |
| T8 (rework 4) | each earlier item passes by its rule at the rework-4 head | at ac2ed5603 (clean, Python 3.13.18): p0 Appendix C, p0 named, p0 fixtures, p1 gates 1 and 2, p2 gates 1, 2 and 3, p3 part E pass by their rule. The phase-4 gate (`p4/gate.json`) is `failed` by its literal rule: `contrib_negatives` and `g4sim_binding` pass; `generic_layer`'s 11 tests pass, but its diff rule flags 342c0ded (review V13), which touched both a specialization document (hep-detector `simulation-calibration/index.md`) and the generic layer (`contracts/schemas/simcal_plan.json`: a `description` string added to `node_binding`, no type or validation change); the other 55 of the 56 commits since 307a364d that touch the specialization documents touch no generic-layer file. So the merge reports `passed: false` (9 of 10). Arrays 8074515 (p0 69/69), 8074516 (misc 6/6, at 64000M), 8074517 (p2g1 33/33), 8074518-8074520 (p3 17+107+10); after the Ceph fault of 2026-11-30 (`/ceph` read-only from about 23:50Z) 8084711 (misc task 4, 64000M) and 8084712 (p2g1 tasks 0, 12-32) were resubmitted with the author's approval; every submission approved by the user | **pass under A49** (literal failure of `generic_layer` stated here) | `4/slurm/rerun-merged.json` (SHA-256 `2848d9ef6e833cbee10b488f4cfdbc69cd7edc7ade4b41655fd87c056c45c1ed`), `4/slurm/p4/gate.json` (SHA-256 `b858354e…`), `4/slurm/login.out`, `4/slurm/submitted-jobs.txt` |
| T8 (H-SIMCAL-FOLLOW, H-SIMCAL-FLIP part A) | no rerun | FOLLOW changes, outside documentation, `core/simcal/migrate.py` only (inside `rewrite()`, read only by `contracts/migrate_simcal_ids.py` and its tests; confirmed by V-H-SIMCAL-MIG-3 verdict-2). FLIP part A changes test files and attestation data only (`tests/core/test_simcal_compat.py`, `tests/core/test_simcal_migrate.py`, `tests/core/data/legacy-0.69.attestation.json`), no engine reading path. The flip itself (part B) is off this branch; its Slurm rerun of `tests/core/test_simcal_*` under the flip is a release-time item (F6 of V-H-SIMCAL-FLIP) | not due | `git diff --stat ac2ed5603 d6bcfd718` |

### Item 3: memory history of the phase-2 segmented gate (misc task 4)

| Job | Requested memory | State | MaxRSS | Elapsed | Node |
| --- | --- | --- | --- | --- | --- |
| 8061653_4 | 6000M | OUT_OF_MEMORY | 6,137,932K | 00:02:40 | hpa-wn23 |
| 8064851_4 | 16000M | OUT_OF_MEMORY | 16,377,340K | 00:03:50 | hpa-wn16 |
| 8065721_4 | 64000M (62.5G) | COMPLETED, `passed` | 34,675,624K (about 33 GiB) | 00:18:19 | hpa-wn15 |

- Each resubmission was approved by the user.
- The rename and phase-5 reruns ran this task at 40000M. The dispatch's default of 6000M is too small for it.
- The result, `joint_posterior agree` (max dtheta/sigma 0.0026), is the gate's own pass. It is judged by the phase-2 rule.

## This task's tests

| Test | Kind | Result |
| --- | --- | --- |
| `ReaderRule.test_off_by_default_in_0_72` | positive (switch off, 0.72.x behaviour) | pass |
| `ReaderRule.test_rule_on_reads_old_ids_only_when_attested` | negative (unattested refused by `is_schema` and `io.load`) and positive (attested 0.69.0 files read as written) | caught; pass |
| `ReaderRule.test_byte_modified_attested_file_is_refused` | negative | caught |
| `ReaderRule.test_tampered_attestation_is_ignored` | negative | caught |
| `Tool.test_legacy_round_trip` | positive: 8 files and 6 nested documents (contract, plan, release of each fixture) verified. Only the result and its contract have open citations; a rewrite of the folder is refused (`closure.open`) | pass |
| `Tool.test_nested_release_hash_is_verified` | negative (V2: a fixture's nested release with a wrong `release_sha256` is refused) | caught |
| `ReaderRule.test_schema_values_that_are_not_ids` | V5: list or object `schema` values read under the rule, no TypeError | pass |
| `RealChain.test_opened_result_without_its_ledger_is_refused` | negative (V4: `rewrite.opening_unproven`) | caught |
| `Tool.test_attestation_is_idempotent` | positive | pass |
| `Tool.test_tampered_result_hash_is_refused` | negative (`hash.result_sha256`, exit 1, no attestation written) | caught |
| `Tool.test_unknown_old_looking_id_is_rejected` | negative (`id.unknown`, exit 2) | caught |
| `Tool.test_bad_input` | negative (non-JSON, missing file, no mode, `--rewrite` without `--record`: exit 2) | caught |
| `RealChain.test_chain_verifies_and_attests` | positive: a real chain (2 releases, contract, plan, result with payload, downstream contract and result, ledger), all citations resolved; the opening marks the ledger, its contract and result (A42) | pass |
| `RealChain.test_rewrite_core` | positive: bottom-up rehash recomputes, including a release's `lineage.derived_from`, a result's `nuisance_versions` and `kappa` (V3); after the rewrite, `--check` finds open citations only in the ledger, which keeps the old hashes (A43) and every one of which is in `hash_map`; `id-migrated` on the opened result; idempotent; CLI dry run ok, writing refused | pass |
| `RealChain.test_rewrite_needs_closure_and_payload` | negative (`closure.open`, `rewrite.payload_missing`) | caught |
| `GoldenAttestation.test_attestation_is_the_tools_output` | positive: the committed attestation equals the tool's output on the 23 cases (A41) | pass |
| `GoldenAttestation.test_0_73_flip_keeps_the_23_cases` | T3 (positive and negative) | pass (capture env; skipped elsewhere) |
| `CheckerQuestions.*` (5) | Q1, Q2, Q3 negatives; examples and PDE-split positive controls | caught; pass |
| `BbFitStart.test_trapped_toy`, `test_untrapped_fit_unchanged` | Q4 negative; bit-identity of untrapped fits | caught; pass |
| Existing modules rerun | `test_simcal_compat` (10), `test_simcal_g4sim_binding` (16), `test_simcal_specialization` (11), `test_simcal_design_g4sim` (23), `test_simcal_chain` (7), `test_simcal_phase5_gates` (24), `test_simcal_scripts` (37), `test_stats_template_fit` (26), `test_stats_edge_cases` (22), `test_analysis_to_paper` (7, byte comparison of the bb-fit output; 2 optional skips), `test_cap_override_s7` (12), `test_protected_entry_points` (18), `test_python_compat` (7) | pass |

The full unittest suite was not run on the login host (brief). It runs in item 3's `units` tasks and in CI.

## This task's thresholds

No section 8.7 row applies (a named task). Every input is `synthetic`.

## Readings recorded (routine engineering, A40-A44 do not dictate)

- **Attested identity:** the canonical SHA-256 of the parsed document, which is what `is_schema` and `io.load` see. A whitespace-only change keeps it; any value change breaks it. The file SHA-256 is recorded too.
- **The switch:** `legacy.ATTESTED_ONLY`. `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=1` can only turn it on. The 0.73.0 release flipped the constant, and the harness already names the golden attestation to its CLI cases.
- **Closure:**
  - For an attestation, open citations are listed, not refused: nothing changes, so no citation breaks.
  - For a rewrite, an open citation is refused.
  - A result is rewritten only with its version payload, because `version_id` cannot be recomputed without it.
- **Neutral files:** a JSON value that is not an object, or a document with no simcal id, is never attested.
- **`id-migrated`** goes into `grade.flags`, a free list in the schema. `use.py` does not yet know the flag; that waits for the rewrite approval.
- **Q1 scope:**
  - Checked: Table 1 row 4b (`sensor` stage: `SENSOR_FIELDS`), and row 2 nodes with stage `scintillation`.
  - Not checked: row 5e, because `electronics_external` passes any parameter.
  - Plan level only: `simcal_contract.py check` has no node binding.
- **Q2 edges:** an injection into row 3, or into row 4a from a row other than 3 or 1. The 1→2 edge (the hit file into quanta) stays allowed.
- **Q3 (reviews V1, V9, V13):**
  - Plan level (`simcal_chain.py`): the detector spec is not an input, so the efficiency is the plan's statement `node_binding.sensor_efficiency` {surface: [values]}. That field is documented in the `simcal_plan.json` `node_binding` description and in hep-detector `simulation-calibration/index.md`. A missing statement or a value other than 1 gives `binding.injection_optical_pde`; this level does not check the statement against the detector spec.
  - With `simcal_contract.py check --model-documents`, `pde_split.optical_injection_findings` reads the production spec. It applies only to a mid-chain injection from a black-box node into a node the declared PDE parameters act on, and only when the model entry gives neither an efficiency map nor a `mapping` and the split is fixed (V9). The classic split of section 6.7 keeps its physical production efficiency; other edges out of the simulation are judged at plan level. Without a declared PDE parameter on the target node, Q3 is judged at plan level only.
- **Rewrite (V10-V12):** a fixture is ordered by its nested documents' citations. `rewrite.opening_unproven` keys on evidence of an opening: a kappa, a validated-in-scope grade, or a V state of passed or failed. `kappa` is recomputed over either plan-hash form.
- **Rewrite (V14):** a hash resolves to its top-level carrier before a nested copy in a fixture, and a citation whose new hash is already known (any carrier rewritten) no longer waits, so the order does not depend on file names.
- **Q4 fix:** the start set and the 0.05 lnL margin follow the reproducer's emulation; the hep-detector `_bb_maximum` is the precedent.

## Open items (for the lead and the author)

0. **A46/A47, the shim and stub dates: settled.** A47 (recorded by the lead, 28da29cb7) removes them in 0.74.0 with the old ids under `CORE_VERSION` 2.0.0. Their notices, the hep-statistics README, `core/OWNERS.json`, the naming map and the test comments now name 0.74.0 (step 4). Item 3 is not due, since only notice text changed.

1. **Item 3 at the rework head: done** (10 of 10 at d84fe3c41, each submission approved by the user).
2. **Item 3 at 04bef0947: done** (10 of 10).
3. **Advisories:** SFA-2026-062 (Q1-Q3, S2) and SFA-2026-063 (Q4, S1) in `advisory-drafts.json`. Ledger drafts are in `ledger-draft.json`.
4. **For 0.73.0:**
   - Flip `ATTESTED_ONLY`: done with the 0.73.0 release commit (this commit sets `ATTESTED_ONLY = True`; prepared by H-SIMCAL-FLIP on top of the release-independent tests, which pass with the switch off and on).
   - Decide how mutable working states and appended event records are handled: re-attest after each write, or a writer that emits the new id.
   - Add `id-migrated` to `use.py` when the rewrite is approved.
5. **Same start pattern, not tested:**
   - `wbb_fit`/`wbb_toys` (`_fit_w_full` from the naive yields).
   - `skills/hep-measurement/scripts/isotope_fraction.py`.
6. **hep-detector simcal pages:** their "no binding finding at base" wording may need updating, for example `ecal.md` row 59.

## Review (E4.10)

**Fresh-context review (E4.10), 2026-11-30, at 457d49bf2 (detached tree, clean before and after). Verdict: rework, for V1 and V2. The reviewer did not write the unit and was told not to read the producer's output folder beyond `slurm/`, `gates/` and the two drafts; that instruction was neither observed nor enforced. This is a recorded review by one fresh-context reviewer, not a statement that the unit is correct.**

Gates, as re-evaluated:

| # | Reviewer's result | Follows from evidence at the recorded commit? |
| --- | --- | --- |
| T1 | capture environment: fails by rule with the 5 rename-changed harness files; registry 70 = 70; no protected file in `git diff 051928ebc HEAD`; A38 form passes | yes; unchanged from base (A45) |
| T2 | capture environment: 48 of 55; the 7 differing rows are identical on a checkout of 051928ebc; A38 form passes | yes; unchanged from base (A45) |
| T3 | capture environment: test passes; with `ATTESTED_ONLY = True` as the only edit, item 4 gives the same 48 of 55 and the same 7 rows | yes |
| T4 | 21 of 21 in the capture environment, 20 and 1 skip in the venv; four mutations each fail the negatives they should | yes |
| T5 | no finding and identical candidates on the 8 binding examples at base and HEAD; Q1 and Q2 fire as registered | yes for Q1 and Q2; Q3 see V1 |
| T6 | own seeds and own oracle: 8 of 30 off before (2dNLL 20 to 258, status ok), 0 of 30 after (at most 0.003); 52 of 52 other fits byte-identical | yes (the record's 9 of 30 is with the producer's seeds; same cells) |
| T7 | four common checks exit 0; 3.9 grammar; timeouts; card lint 0 errors | yes |
| T8 | not rerun; `rerun-merged.json` (8455c57b...) 10 of 10 at 04bef0947, accounting states as recorded | yes, from the evidence |

Reader rule: off by default; the environment variable only turns it on; an attestation whose self-hash does not recompute is ignored; a value change in an attested file is refused. Registry append-only; re-registrations changed the execution log only. Drafts: severities S2 (Q1-Q3) and S1 (Q4) agree with the Stage B record and the reproduction.

Findings:

- **V1 (S3), `core/simcal/chain.py:514`.** Q3 is enforced as a declaration, not as efficiency 1. With plan `pde_split` and any `pde_split.sensor_surfaces`, `binding.injection_optical_pde` is silent, and `simcal_contract.py --model-documents` without an efficiency map (the optical path has none) checks only that the surface exists. Reproduced with a sensor efficiency of 0.25: no finding at either level. The message, "Readings recorded" (Q3) and the ledger-draft note say it is verified. Fix the check or the wording, with the author's decision on A44's "requires efficiency = 1".
- **V2 (S3), `core/simcal/migrate.py:94`.** `_nested` reads `releases`; fixtures carry `release`. A nested release is not verified (a wrong declared `release_sha256` is attested, exit 0), not indexed (3 of the 10 open citations of `legacy-0.69` resolve inside their own fixture) and not listed (3 golden cases). Reading under the rule is unaffected.
- **V3 (S3), `core/simcal/migrate.py:161`.** The rewrite core does not remap a release's `lineage.derived_from` or a result's `nuisance_versions`, and leaves `kappa` as written: status ok with dangling citations. Inert until approved; to fix before `REWRITE_APPROVED`.
- **V4 (S3), `core/simcal/migrate.py:459`.** Without its ledger in the set, an opened result is rewritten with no `id-migrated` and no refusal (A42). Inert until approved.
- **V5 (S4), `core/simcal/legacy.py:118`.** Under the rule, a list or object as a `schema` value anywhere in a file raises `TypeError` instead of being read.
- **V6-V8 (minor).** This record still says A45 is unrecorded in two places, and `simcal-status.json` lists it as blocking; `opened_releases` is unused and the scintillation read list is unpinned by a test; an attestation is not authenticated (by design), which the naming map should say.

Resolution (producer, rework 2):
- **V1:** addressed in b0bfbef26. Plan level: `node_binding.sensor_efficiency`. With the model documents: `pde_split.optical_injection_findings`. Wording, readings and the ledger-draft note now say what is checked.
- **V2:** addressed in 0b45dffaa. The fixtures' `release` is verified, indexed and listed. The golden attestation was regenerated (e13aa35df; 26 distinct documents, golden unchanged, T3 passes). The legacy statement is corrected.
- **V3:** addressed in 0b45dffaa. `lineage.derived_from`, `nuisance_versions` and `kappa` are remapped or recomputed; tested in e13aa35df.
- **V4:** addressed in 0b45dffaa. Refused with `rewrite.opening_unproven`; tested.
- **V5:** addressed in 0b45dffaa. Non-string `schema` values are not ids; tested.
- **V6:** addressed in this record and in `simcal-status.json`.
- **V7:** addressed in 0b45dffaa and e13aa35df. `opened_releases` removed; the scintillation list is pinned to `job_from_documents`.
- **V8:** addressed in e13aa35df (naming map).


### Second fresh-context review (V-H-SIMCAL-MIG-2)

**Second fresh-context review (E4.10) after rework 2, 2026-11-30, at 9078fbcae (detached tree, clean before and after). Verdict: rework, for V9 only. V1-V8 are resolved as recorded. The reviewer did not write the unit and was told not to read the producer's output folder beyond `2/slurm/`; that instruction was neither observed nor enforced. This is a recorded review by one fresh-context reviewer, not a statement that the unit is correct.**

First-review findings:

| # | Reviewer's result at 9078fbcae |
| --- | --- |
| V1 | resolved for the reference it names. Efficiency 0.25: `binding.injection_optical_pde` at plan level and `pde_split.optical_efficiency_not_one` with the model documents. Efficiency 1: neither. The 8 binding examples are unchanged. The new model-documents rule also fires where it should not: V9 |
| V2 | resolved. The fixtures' `release` is verified, indexed and listed; a wrong nested `release_sha256` is refused by `--attest` (exit 1, nothing written); the golden attestation lists the 26 distinct old-id documents of the 23 cases; the golden is byte-identical to 0.72.0; the 23 cases read under the switch (T3) |
| V3 | resolved for top-level documents: `lineage.derived_from`, `nuisance_versions` and `kappa` recompute and resolve on my own chains in four kappa forms. A fixture's nested contract is not covered: V10 |
| V4 | resolved: an opened result without its ledger is refused (`rewrite.opening_unproven`). Limits: V11 |
| V5 | resolved: no `TypeError`; such files read with the rule on and off |
| V6-V8 | resolved in the record, `simcal-status.json`, the code and the naming map |

Gates:

| # | Reviewer's result | Follows from the evidence? |
| --- | --- | --- |
| T1, T2 | capture environment: item 4 gives 48 of 55 with the 7 rows of 051928ebc; A38 forms pass (24 of 24) | yes; unchanged from base (A45) |
| T3 | capture environment: the flip test passes; with `ATTESTED_ONLY = True` as the only edit item 4 gives the same rows | yes |
| T4 | 24 of 24 (capture), 23 and 1 skip (venv); the pre-rework code under the new tests gives 6 failures and 1 error | yes |
| T5 | Q1, Q2 as before; Q3 fires at 0.25 and not at 1, at both levels | yes; see V9 for the model-documents level |
| T6 | `template_fit.py` is byte-identical to the first-review commit | yes (first review's result stands) |
| T7 | four common checks exit 0; 3.9 grammar; timeouts | yes |
| T8 | not rerun. `2/slurm/rerun-merged.json` (a827b15c...) is 10 of 10 at d84fe3c41, not dirty; accounting shows the six arrays COMPLETED; `git diff d84fe3c41..HEAD` changes only this record, the status, the registry and the card log | yes, from the evidence |

Findings:

- **V9 (S3), `core/simcal/pde_split.py:704`.** The model-documents rule treats "no efficiency map" as full optical tracking. The classic split in `varies-with-theta` mode also has no map (it carries `mapping`), and its production sensor efficiency is rightly not 1. With such a contract and a mid-chain injection out of the black-box node (for example the allowed 1→2 edge), `simcal_contract.py check --model-documents` now adds `pde_split.optical_efficiency_not_one`; at 457d49bf2 it did not. The plan-level rule allows the same edges. A valid contract is rejected, with a message that is false for it. No shipped example or earlier gate case has this combination.
- **V10 (S4, inert), `core/simcal/migrate.py:428`.** A fixture's nested contract that cites top-level documents of the set keeps the old hashes after a rewrite (status ok); `--check` of the rewritten set lists them as open. To settle before `REWRITE_APPROVED`.
- **V11 (minor, inert), `core/simcal/migrate.py:405`.** `rewrite.opening_unproven` fires on any non-empty `validation`, so an unvalidated result stating a V state is refused even with its ledger; a hand-made result with an empty `validation`, no `kappa` and a validated grade is not caught.
- **V12 (minor, inert), `core/simcal/migrate.py:547`.** A kappa record over the ASCII-form plan hash, in a result that cites the canonical plan hash of a non-ASCII plan, is refused (`rewrite.kappa_unknown`): safe, but not rewritable.
- **V13 (minor), `core/simcal/chain.py:470`.** `node_binding.sensor_efficiency` is described only in the finding's message and this record. The ledger-draft note was not read.

Resolution (producer, rework 4):
- **V9:** addressed in 6dd17d8f0, tested in 4932f3664.
- **V10:** addressed in abcd4dd10, tested in 4932f3664.
- **V11:** addressed in abcd4dd10, tested in 4932f3664.
- **V12:** addressed in abcd4dd10, tested in 4932f3664.
- **V13:** addressed in 342c0ded3 (`simcal_plan.json` description, hep-detector `index.md`) and in the ledger-draft note (`$WORK/out/H-SIMCAL-MIG/4/ledger-draft.json`).

### Third fresh-context review (V-H-SIMCAL-MIG-3)

**Third fresh-context review (E4.10) after rework 4 and approvals A46/A47, 2026-12-01, at ac2ed5603 (detached tree, clean before and after). Verdict: pass for what was judged; T8 (item 3) is pending and was not judged. V9 is resolved. The reviewer did not write the unit and was told not to read other evaluations beyond the second review's verdict and code; that instruction was neither observed nor enforced. This is a recorded review by one fresh-context reviewer, not a statement that the unit is correct.**

Second-review findings:

| # | Reviewer's result at ac2ed5603 |
| --- | --- |
| V9 | resolved. The classic-split counterexamples (both map modes, with and without `mapping`, every injection out of the simulation node except into the PDE node of a fixed split) give no `pde_split.optical_efficiency_not_one`, in the function and through the CLI. V1's case (dirc `tir`->`pde`, PDE parameter on `pde`, efficiency 0.25) is still caught at both levels; efficiency 1 gives neither finding. The 8 binding examples are unchanged. Limits of the narrowed rule: V15 |
| V10 | resolved for the silent part: no rewrite returns ok with an old hash left (8 variants). The second review's own case is now refused with a false `rewrite.cycle`: V14 |
| V11 | resolved: `{"V": "not-applicable"}` with its ledger is rewritten; a validated grade with an empty `validation` and no kappa is refused |
| V12 | resolved: kappa over either plan-hash form is recomputed (6 forms, independent recomputation agrees) |
| V13 | resolved: `simcal_plan.json` and hep-detector `index.md` describe `node_binding.sensor_efficiency`; the ledger-draft note names it |

Approvals:

| # | Reviewer's result |
| --- | --- |
| A46 | as approved. 0.72.x: 12 values other than 1, plus unset, leave reading and stderr identical to unset [lead correction of a reviewer slip, "13 values of the variable other than 1"; noted in V-H-SIMCAL-MIG-3 verdict-2]; 1 turns the rule on. Under a simulated flip: only 0 reads unattested old-id files, with one `simcal.legacy_schema_id_opt_out` warning per id naming 0.74.0; unset and every other value refuse |
| A47 | as approved. The 19 stubs and the shim print 0.74.0; README, `OWNERS.json`, naming map and test comments agree; nothing current claims removal in 0.73.0 except the wording in V16 |

Gates:

| # | Reviewer's result | Follows from the evidence? |
| --- | --- | --- |
| T1, T2 | capture environment: item 4 gives 48 of 55 with the same 7 rows and golden; item 2 fails on the same 5 files; A38 forms pass (24 of 24) | yes; unchanged from base (A45) |
| T3 | capture environment: the flip test passes within 29 of 29; the A46 cases reproduced in separate processes | yes |
| T4 | 29 of 29 (capture). The pre-rework code under the new tests gives 6 failures and 2 errors, one or more per finding V9 to V12 and for A46 | yes |
| T5 | Q3 fires at 0.25 and not at 1 at both levels; no finding on the 8 examples or the classic split | yes |
| T7 | four common checks exit 0; 3.9 grammar; timeouts. `reference_inventory --check` is stale, as recorded | yes |
| T8 | **pending, not judged.** The 10 of 10 at d84fe3c41 predates the `pde_split.py` and `simcal_contract.py` changes | open |

Findings:

- **V14 (S4, inert), `core/simcal/migrate.py:397`.** When a fixture nests a plan identical to a top-level plan file that sorts after it, and its nested contract cites a contract or result of the set, the rewrite is refused with `rewrite.cycle` although no cycle exists (the hash index takes the first carrier in path order). The second review's V10 case is one such set; renaming the fixture makes it rewrite correctly. Safe and loud; the rewrite cannot write files in this release. To settle before `REWRITE_APPROVED`.
- **V15 (minor), `core/simcal/pde_split.py:712`.** With the narrowed rule, a plan that states efficiency 1 against a spec at 0.25 is not contradicted by the model documents when the entry has `mapping`, the split varies with theta, or the PDE parameter does not list the target node. The gate record says so; hep-detector `index.md` l.48 states the check without these conditions.
- **V16 (minor), `CHANGELOG.md:8`.** The Unreleased entry's title still says "the 0.73.0 removal of the old schema ids"; the gate record keeps the superseded V3/V4 sentence on `rewrite.opening_unproven` (l.109).

Resolution (producer, follow-up H-SIMCAL-FOLLOW, branch `detector-content/h-unit/H-SIMCAL-FOLLOW` from ac2ed5603):
- **V14:** addressed in 68b931363 (`migrate.py`: top-level carrier first; a citation whose new hash is known does not wait), tested in 68b931363 (`RealChain.test_nested_copy_of_a_top_level_plan`: the third review's shape, fixture named before and after `plan.json`, identical rewrite and hash map, no stale hash; it fails on ac2ed5603's code with the false `rewrite.cycle`). The reviewer's `code/v10.py` gives rewrite ok with no stale hash and `--check` open only in the ledger for all 8 variants (`$WORK/out/H-SIMCAL-FOLLOW/1/v10_fixed.log`). Issue H-SIMCAL-REWRITE-CYCLE closed.
- **V15:** addressed in 04b7d638b (hep-detector `simulation-calibration/index.md` states the narrowed rule's conditions and the cases judged at plan level only).
- **V16:** addressed in 04b7d638b (Unreleased title: rule on in 0.73.0 with a temporary opt-out, removal in 0.74.0 with `CORE_VERSION` 2.0.0) and in this record (the superseded V3/V4 rewrite sentence removed).
- **Item 3 (T8) for this follow-up: not due.** `core/simcal/migrate.py` is read only by `contracts/migrate_simcal_ids.py` and its tests; no engine reading path that the earlier gates (phases 0-5) exercise imports it, and the rewrite it changes ships unused (`REWRITE_APPROVED` False, writing refused). The other changes are documentation. The item-3 rerun at the rework-4 head stays pending as recorded above; this follow-up does not add to it.

Resolution (H-SIMCAL-T8, 2026-12-01), T8 pending at this review:
- **T8:** run at ac2ed5603 with the user's approval for each submission. Every Slurm item passes by its rule; the phase-4 gate fails by the literal rule of `generic_layer` only for 342c0ded3 (a description-only schema edit bundled with the V13 page edit; its 11 tests pass). The author judged it a pass (A49), so T8 is complete (gate table row "T8 (rework 4)").
- **V17 (second-follow-up review, minor):** the State line now names the follow-up and FLIP part A; `simcal-status.json` carries the card's current registration and a note through review 3 and A49.

**Lead note, 2026-12-01 (campaign simcal-int-1 at 2f132e6ab).** mypy reported 9 type errors in the new code and T3 ran outside its environment (capture versions, several BLAS threads; `contrib_variance` differed). 8d23c1323 fixes both: type-only changes with no runtime effect, and T3 now also requires one BLAS thread. T8 is not due again (no reading path changes). In the capture environment with one thread, `test_simcal_migrate`, `test_simcal_compat`, `test_simcal_phase5_gates` and `test_simcal_chain_rule_oracle` pass 72 of 72.
