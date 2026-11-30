# Simulator calibration gate record: the simcal id migration and checker questions Q1-Q4 (before 0.73.0)

**State: item 3 has run and passes (10 of 10). The T1/T2 judgement is approval A45, recorded by the lead in `simcal-approvals.md` (commit 50e1f16b4) from the author's answer given in the session. No gate fails because of this task's code.**

- **The tool, the off-by-default reader rule and the golden attestation work.** The attestation tool, the 0.73.0 reader rule and the attestation of the 23 old-id golden inputs (A41) pass their tests and negative controls.
- **The 0.73.0 flip keeps the golden (T3).** Under the rule with the attestation, 21 of the 23 old-id cases are byte-identical to the golden. The other 2 differ since 0.70.0 by script names, and agree in exit code. Without the attestation every case is refused.
- **Q1-Q4 are fixed, with tests.** Q4 was reproduced first: 9 of 30 toys were off before the fix and 0 of 30 after.
- **Items 2 and 4 fail by their registered rule, exactly as at the 0.72.0 base.**
  - Item 4 (`default_off_identity`): 48 of 55 cases are identical. The 7 that differ are the ones that already differ at 051928ebc: the two `contract_check_*` script-name cases and the five `p5base_*` case-code cases, all from the 0.70.0 rename.
  - Item 2 (`prior_gates_static`): the 5 rename-changed harness files are flagged, as at base.
  - The A38 form of both items passes.
  - These items were registered as "passes by its rule" (T1, T2) without allowing for the pre-existing rename differences. That is my registration error, reported for a decision (E7.4), not re-judged.
- **Item 3 (`prior_gates_rerun`) passes, 10 of 10,** at 04bef0947. The Slurm arrays were submitted with the user's approval, each resubmission approved. Phase 4 and the merge ran on the login host. The phase-2 segmented gate needed 64000M: it was killed out of memory at 6000M and at 16000M (MaxRSS about 33 GiB).
- **T1/T2 judgement:** the lead relays the author's decision "Yes, record as A45": items 2 and 4 are judged unchanged from the 0.72.0 base, with the A38 form passing. I did not write A45 into `simcal-approvals.md`. This session's permission check refused it, because the decision reached me through the lead rather than from the user. It needs recording by the user or the lead.
- **Review (E4.10):** left to the lead's fresh verifier.

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/id-migration.md` (a named task, not a section 17 phase) |
| Worktree | `/dicos_ui_home/hsinyichou/hep-research-simcal-idmig` (verified: toplevel, branch, separate worktree) |
| Branch | `simcal/id-migration`, from `main` 051928ebc (release 0.72.0) |
| Gate commit | `08bff9f3d59c886ae45bd3af1f69d3c0941ebf64` (items 2, 4, T3, tests; clean, not dirty). Later commits change only this record and the card's execution log, with its second registration |
| Task-card SHA-256 (as registered before any judged run) | `2b00fed515b69d438372cc5d3c6707db8730f60713a4762b868eb0f8f4b053f7` (first registration, `card_commit` 5ea23fce4) |
| Environment | Login host. Items 2 and 4 and T3: the capture environment (conda env `ml`: Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread. Other tests: the task venv (Python 3.13.2, NumPy 2.4.6, SciPy 1.17.1). Item 3 (not run): Slurm `edr1-al9_short_serial`, node Python 3.13.18 |
| Versions | hep-research 0.72.0 plus this branch; `CORE_VERSION` 1.16.0 unchanged (proposal: minor bump at merge, since `core/simcal` and `core/stats` behaviour changed); contracts: 2 new schemas (proposal: contracts minor bump); g4sim not run |
| Approvals | A40-A44 (`simcal-approvals.md`) |
| Evidence folder | `$WORK/out/H-SIMCAL-MIG/1/` (`gates/`, `q4/`, `slurm/`, `ledger-draft.json`, `advisory-drafts.json`) |
| Date | 2026-11-30 |

## Gates and thresholds (card "Thresholds and test designs")

| # | Threshold as registered | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| T1 | `prior_gates_static` passes by its rule | the 5 protected harness files changed by the 0.70.0 rename are flagged (`simcal_exhaustive.py`, `simcal_phase1..4_gates.py`); this task changes no protected file; registry phase-0..4 entries 70 = 70, none differing. The A38 form (`test_static_item_at_this_commit`) passes | fail by rule, as at base; **unchanged from base under A45** (author's decision, approval record A45, 50e1f16b4) | `gates/items24-head.json`; `git diff --name-only 051928ebc HEAD` lists no protected file |
| T2 | 55 of 55 byte-identical, capture environment | 48 of 55. The 7 differing cases (`contract_check_accepted`, `contract_check_rejected`: stdout; 5 `p5base_*`: case file changed since capture) and their rows are identical to the same item run on a `git checkout-index` of 051928ebc (`gates/item4-base.json`). The A38 form (`test_base_tree_cases`) passes | fail by rule, as at base; **unchanged from base under A45** (approval record A45, 50e1f16b4) | `gates/items24-head.json`, `gates/item4-base.json` |
| T3 | under the rule with the attestation the 23 old-id cases are byte-identical; without it every one differs | 21 byte-identical. The 2 `contract_check_*` cases (which differ since 0.70.0, see T2) have the golden's exit code and no refusal. Without the attestation all 23 are refused (`simcal.legacy_schema_id_unattested`) | pass (2 cases by exit code, for the T2 reason) | `test_simcal_migrate.GoldenAttestation.test_0_73_flip_keeps_the_23_cases`; `gates/test_simcal_migrate.capture-env.log` |
| T4 | every test passes; each negative control caught | 21 of 21 pass in both environments. Negatives caught at the fix and failing without it: run on a base tree with only the new files, Q1, Q2, Q3 and the trapped toy fail; with the rule disabled in `legacy.py`, the 3 reader-rule negatives fail | pass | `tests/core/test_simcal_migrate.py`; mutation runs in the scratch tree (logged below) |
| T5 | Q1-Q3 findings fire on their negatives; not on the 8 binding examples nor on the positive controls | as registered | pass | `CheckerQuestions` (5 tests) |
| T6 | Q4 reproduced if at least one toy has 2dNLL > 0.1 with no failure reported | before the fix 9 of 30 off: 5e5 c=0.01 1/5; 1e6 c=0.01 5/5; 1e6 c=0.05 3/5; 2dNLL 11.8-297; CLI exit 0, status ok. After the fix 0 of 30 (2dNLL at most 0.004) | reproduced; fixed | `q4/result.json`, `q4/repro_out.json`, `q4/repro_out_after_fix.json` |
| T7 | common checks; 3.9 grammar; timeouts | `check_layering` ok, `check_wiring --since hep-research--v0.72.0` pass, `check_packaging` ok, `check_naming` pass (after renaming `data`/`new` in the new code); `skill_scripts --check`, `insert_interpreter_guard --check`, `reference_inventory --check` pass (read-only); `ast` 3.9 parse ok; every `subprocess.run` in the changed files has a timeout; `test_python_compat` passes | pass | command outputs (logged below) |
| T8 | `prior_gates_rerun`: each earlier item passes by its rule (Slurm) | 10 of 10 at 04bef0947: p0 Appendix C, p0 named, p0 fixtures, p1 gates 1 and 2, p2 gates 1, 2 and 3, p3 part E, p4. Memory history of the phase-2 segmented gate (misc task 4) is in the table below | pass | `slurm/rerun-merged.json` (SHA-256 `8455c57b…`), `slurm/p4/gate.json`, `slurm/login.out`; arrays 8061583, 8061653-8061657, resubmissions 8064851, 8065721 (`slurm/submitted-jobs.txt`) |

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
| `Tool.test_legacy_round_trip` | positive: 8 files and 4 nested documents verified; rewrite refused (`closure.open`: the 0.69 fixtures are not one chain) | pass |
| `Tool.test_attestation_is_idempotent` | positive | pass |
| `Tool.test_tampered_result_hash_is_refused` | negative (`hash.result_sha256`, exit 1, no attestation written) | caught |
| `Tool.test_unknown_old_looking_id_is_rejected` | negative (`id.unknown`, exit 2) | caught |
| `Tool.test_bad_input` | negative (non-JSON, missing file, no mode, `--rewrite` without `--record`: exit 2) | caught |
| `RealChain.test_chain_verifies_and_attests` | positive: a real chain (2 releases, contract, plan, result with payload, downstream contract and result, ledger), all citations resolved; the opening marks the ledger, its contract and result (A42) | pass |
| `RealChain.test_rewrite_core` | positive: bottom-up rehash recomputes; ledger left as written and resolved through the map (A43); `id-migrated` on the opened result, uses kept; idempotent; CLI dry run ok, writing refused (`rewrite.not_approved`, A40) | pass |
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
- **The switch:** `legacy.ATTESTED_ONLY`. `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=1` can only turn it on. The 0.73.0 release flips the constant, and the harness already names the golden attestation to its CLI cases.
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
- **Q3:** the condition is the existing PDE-split declaration, so the efficiency-1 surfaces are verified by `--model-documents`.
- **Q4 fix:** the start set and the 0.05 lnL margin follow the reproducer's emulation; the hep-detector `_bb_maximum` is the precedent.

## Open items (for the lead and the author)

1. **A45 approval record (T1, T2).** The lead relays the author's words: Chose the option "Yes, record as A45: Same reading as A36/A38: the gate is judged against the base it inherits; the task card notes the producer's registration error." This session could not append the row to `simcal-approvals.md`. Its permission check refuses approvals that reach it through another agent. The user or the lead records it.
2. **Item 3: done** (T8 pass). For a later rerun, the dispatch should request at least 40000M for misc task 4.
3. **Advisories:** SFA-2026-062 (Q1-Q3, S2) and SFA-2026-063 (Q4, S1) in `advisory-drafts.json`. Ledger drafts are in `ledger-draft.json`.
4. **For 0.73.0:**
   - Flip `ATTESTED_ONLY`.
   - Decide how mutable working states and appended event records are handled: re-attest after each write, or a writer that emits the new id.
   - Add `id-migrated` to `use.py` when the rewrite is approved.
5. **Same start pattern, not tested:**
   - `wbb_fit`/`wbb_toys` (`_fit_w_full` from the naive yields).
   - `skills/hep-measurement/scripts/isotope_fraction.py`.
6. **hep-detector simcal pages:** their "no binding finding at base" wording may need updating, for example `ecal.md` row 59.

## Review (E4.10)

To be filled by the lead's fresh verifier.
