# Simulator calibration task: refuse every mid-chain injection into Table 1 row 4b (issue H-SIMCAL-4B-SINGLE-PE)

Placeholders: `$AMS_SHARED` is the maintainer's folder in the site's shared Ceph work area (also reached as `~/AMS/<user>`); `$HOME` is the maintainer's home folder on the login node.

## Background

`core/simcal/chain.py` `g4sim_findings` reports `binding.injection_single_pe` for a mid-chain injection reference only
when the edge runs from Table 1 row 2, 3 or 4a into row 4b. Edges into 4b from rows 0, 1 and 4b, and the backward
edges from 5e, 5r and 6-7, get no finding (issue H-SIMCAL-4B-SINGLE-PE, found by V-H-SIMCAL-EVID V2; introduced in
0.67.0 at f4603c8cf). Part B section 11.4 (lines 2801-2803, 2807) and section 19 (lines 3739, 3741, row C5) say no
stage hand-off exists before or inside response stage 3. The author decided A58: every edge into 4b is refused,
whatever its source row, with no exception for 1 -> 4b on the full optical tracking path.

This is a named task, not a phase of Part B section 17: it has no section 17 row and no section 8.7 threshold. It runs
under Part A of `simcal-task.md` (E2 worktree, E4 loop, E5 card, E6 gate record, E7 stop points, E8 report).

## Objective

#### Goal

Make `g4sim_findings` refuse every mid-chain injection reference whose edge ends in a row-4b node (A58), leave every
other finding unchanged (4b -> 5e stays legal), correct the hep-detector RICH and DIRC pages and the RICH example note,
record the sci-fix SIMCAL-CHAIN-INJECTION-INTO-SENSOR (S2) and advisory SFA-2026-065, and keep the earlier gates
passing as judged under A45.

## Scope

### In Scope

#### Scope checklist

- [ ] A58 recorded in `simcal-approvals.md` (E7.1) before any other work (the lead, 9ba4658b5).
- [ ] Rule (A58; Part B section 11.4 lines 2801-2807, section 19 lines 3739, 3741, C5): a `mid-chain-injection` reference with edge exactly `{from, to}` whose `to` node is bound to row 4b gets `binding.injection_single_pe`, for every source row.
- [ ] Tests first, failing at the base: binding cases in `tests/core/test_simcal_g4sim_binding.py` (0 -> 4b, 1 -> 4b, 4b -> 4b refused; 2/3/4a -> 4b unchanged; 4b -> 5e legal; the fixture unchanged) and a new exhaustive class in `tests/core/test_simcal_chain_rule_oracle.py` over every edge of its node domain.
- [ ] Docs: hep-detector `simulation-calibration/rich.md`, `dirc.md`, `rich.binding.example.json` note (A58 wording); CHANGELOG Unreleased bullet.
- [ ] Sci-fix ledger entry SIMCAL-CHAIN-INJECTION-INTO-SENSOR (S2, changelog unreleased) and new advisory `docs/evidence/advisories/SFA-2026-065.json`.
- [ ] Gate record `docs/dev/simulator-calibration/simcal-gates/4b-single-pe.md` (new; E6).
- [ ] Added 2026-12-03 at the author's instruction: an Appendix E part for Part B line 2807 (A58), lines edited in place, `tools/restore_spec.py` EXPECTED updated.
- [ ] Item 3 (`prior_gates_rerun`) dispatch scripts written; submission only with the user's approval (E7.3).

### Out of Scope

- Edges that skip stage 3 into rows 5e or 5r (rows 0-4a -> 5e/5r, 4b -> 5r): a later issue.
- Editing Part B beyond the Appendix E part for line 2807 that the author instructed on 2026-12-03 (A58); goldens, protected harnesses, earlier cards or gate records.
- Submitting Slurm jobs, pushing, opening pull requests.

## Repository Context

- `core/simcal/chain.py` `g4sim_findings` (the A44 Q2/Q3 block and the single-photoelectron check).
- `tests/core/test_simcal_g4sim_binding.py`, `tests/core/simcal_g4sim_fixtures.py`, `tests/core/test_simcal_chain_rule_oracle.py`.
- `tests/core/simcal_phase5_gates.py`: items 2 (`prior_gates_static`), 3 (`prior_gates_rerun`, `--dispatch`) and 4 (`default_off_identity`).
- `docs/evidence/sci-fixes.json`, `docs/evidence/advisories/SFA-2026-062.json` (precedent).

## Technical Approach

1. Worktree `$HOME/hep-research-dc/h-simcal-4b`, branch `detector-content/h-unit/H-SIMCAL-4B` from main a324bd805, A58 at 9ba4658b5 (E2).
2. Write and register this card before any judged run (E4.4).
3. Commit the failing tests first; record their failure at the base; then the one-condition fix in `chain.py`.
4. Docs, ledger, advisory, CHANGELOG; tests and common checks; items 2 and 4 in the capture environment.
5. Item 3: dispatch scripts at a frozen commit; STOP for the user's approval (E7.3).
6. Gate record, result file and E8 report; the review (E4.10) is the lead's fresh verifier.

## Deliverables

#### Deliverables

- `core/simcal/chain.py` (modified: one condition and the docstring).
- `tests/core/test_simcal_g4sim_binding.py`, `tests/core/test_simcal_chain_rule_oracle.py` (modified: new tests).
- `skills/hep-detector/references/simulation-calibration/rich.md`, `dirc.md`, `skills/hep-detector/assets/simulation-calibration/rich.binding.example.json` (modified).
- `docs/evidence/sci-fixes.json` (modified), `docs/evidence/advisories/SFA-2026-065.json` (new), `CHANGELOG.md` (modified).
- `docs/dev/simulator-calibration/simcal-gates/4b-single-pe.md` (new gate record), this card, its registry entry.

## Acceptance Criteria

#### Decisions this phase depends on

- The edge rule and the scope: A58 (needs the author; recorded by the lead, 9ba4658b5).
- Items 2 and 4 judged against the inherited base: the A45 reading, applied to this task by A58.
- Routine engineering: test layout, oracle domain. Recorded in the execution log.

#### Thresholds and test designs

Fixed before any run; never loosened.

- T1 `prior_gates_static` (phase-5 item 2): unchanged from the 0.73.1 base (A45 reading): the same flagged files as at a324bd805, and this task changes no protected file; the A38 form passes.
- T2 `default_off_identity` (phase-5 item 4): rows identical to the item at a324bd805, judged only in the capture environment (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1, one BLAS thread); the A38 form passes.
- T5 the rule: every new binding test passes; the 0 -> 4b, 1 -> 4b and 4b -> 4b cases and the exhaustive class fail at the base by assertion; the exhaustive class finds zero mismatches against a reference rule written from Part B and A58 (every `{from, to}` mid-chain injection into a row-4b node refused; nothing else gets the code); no finding on the 8 hep-detector binding examples; the existing Q1-Q3 exhaustive classes still pass.
- T7 common checks: `tools/run_all_checks.py --part static --no-cli`, the simcal test modules, `tests.tools.test_scifix_*`, `tests.contracts` pass.
- T8 `prior_gates_rerun` (phase-5 item 3): each earlier item passes by its own registered rule at the frozen commit (Slurm; each submission approved by the user); the phase-4 `generic_layer` literal failure at 342c0ded3 judged under A49.

## Validation

#### Environment

- Login host, `nice`, at most 4 processes; never the full unittest suite on the login host.
- Tests: `$AMS_SHARED/hep-detector-content/venv/bin/python3` (Python 3.13.2, NumPy 2.4.6, SciPy 1.17.1).
- Items 2 and 4: the capture environment, conda env `ml` (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread.
- Slurm (item 3): `edr1-al9_short_serial`, account `ams`; scripts only, submitted by the user's approval.
- hep-research 0.73.1 (main a324bd805); standard library plus NumPy/SciPy (section 14). g4sim is not run.

#### Risks and stop points

- A golden or earlier gate fixture with an injection into 4b changes its output: gate conflict, STOP (E7.4).
- Item 3 needs Slurm: STOP with the dispatch list (E7.3).
- H-REMOVE074 changes `core/simcal` at the same time: keep the `chain.py` diff minimal.

#### Execution log

- 2026-12-02 session 1 (H-SIMCAL-4B): worktree verified at a324bd805; the spec left 1 -> 4b with sensor efficiency 1 and the `photons.csv` thinning undecided; stopped (out/H-SIMCAL-4B/1/result.json).
- 2026-12-02 session 2: A58 recorded by the lead (9ba4658b5): option (a), refuse every edge into 4b; new advisory SFA-2026-065.
- 2026-12-02 card registered (44de3206, card_commit 8b6f2f993, registry 691d4dba9) before any judged run. Tests first (cabd3e800: 3 fail by assertion), fix cf52e5e43 (one condition), docs f67550d6f, ledger/advisory/VALIDATION/CHANGELOG 8f8cee638, helper rename 260215a7d (naming check), reference inventory regenerated ede9b4719 (droppable).
- 2026-12-02 gates: T1/T2 unchanged from a324bd805 (A45 reading); T5 pass; T7 pass (static 30 pass, 2 skipped with --no-cli; contracts 2268 OK; scifix 57 OK; simcal 847 with one inherited order-dependent error in test_simcal_toy, reproduced at base). T8 dispatched, not submitted.
- 2026-12-02 E8 report: task 4b-single-pe, state blocked on E7.3 (item 3 Slurm submission needs the user's approval); the worktree is frozen at the commit that adds the gate record `simcal-gates/4b-single-pe.md`. Next: submit `$WORK/out/H-SIMCAL-4B/2/slurm/submit.sh`, then `login.sh`; the lead's fresh review.
- 2026-12-03 item 3 (T8) at the frozen commit dead2ba60, every submission approved by the user: arrays 8133188-8133193. The phase-3 Geant4-product tasks (10 `zdc_fit_g4`, unit task 1) were refused with `simcal.legacy_schema_id_unattested`, because the recorded products carry 0.69.0 ids and were never attested. A60 (recorded by the lead, c2e9e938a): rerun with `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0`, jobs 8137552 and 8138872, COMPLETED. Final merge (`login-3.log`): every item passes; p3 part E has 0 numeric leaves differing. The phase-4 gate fails only by `generic_layer`'s literal rule through the inherited 342c0ded3 (A49); judged unchanged from base under A58's A45 reading. Main (#447, the toy test-order fix) not merged: not needed for this task's tests.
- 2026-12-03 E8 report: task 4b-single-pe, state gates-recorded; gate record `simcal-gates/4b-single-pe.md`. Next: the lead's fresh review (E4.10).
- 2026-12-03 Part B line 2807 (author's instruction of 2026-12-03, “do "Still open for you"”): a new Appendix E part "Author decision of 2026-12-02 (injections into 4b; A58)", written on the author's behalf (items 727-731: lines 3, 38, 2803, 2807 edited in place; line count 4177 unchanged). `tools/restore_spec.py` now expects 354409b5… (was eb56a985…); the `simcal-task.md` version row says so. The decision index is unchanged when regenerated. No test pins the Part B hash; the phase-0 card's log keeps its historical eb56a985 (protected).
- 2026-12-03 session 4 (rework after review V-H-SIMCAL-4B round 1, stopped incomplete): F2 `candidates` only is affected, `p4` is unchanged (CHANGELOG, SFA-2026-065, ledger title; SFA-2026-062 and its two ledger titles too) 6448790bc; F3 gate record and ledger on line 2807, F6 A60 timing note, mutant rerun 69d98e24b; F4 line 2803 and item 729 name node 5 (electronics or readout) instead of the plugin ids 5e, 5r, `tools/restore_spec.py` now expects 2ec7cf5b... (was 354409b5...), F5 Part A E7.1 tag list, E12 wording, the external package left unchanged 0ecb19c72. F1 left for the author. Not-checked items of the review (static checks, check_naming, mutants, the evidence tests at cf52e5e43 alone, items 2 and 4) run at the registered head: `$WORK/out/H-SIMCAL-4B/4/`. Thresholds and test designs unchanged.
- 2026-12-03 session 5 (after review V-H-SIMCAL-4B round 2, CONFIRMED; post-review commits): N1 one test case in `tests/core/test_simcal_g4sim_binding.py`, an injection from a node the plan does not bind into sensor (4b) is refused with `binding.injection_single_pe` 0ffffd133; added after the gates at the reviewer's recommendation (no threshold or gate changed); it kills mutant M9 (unbound source exempt), which survived before. N2 the CHANGELOG Unreleased bullet says SFA-2026-062 and its two ledger titles were corrected to name `candidates` only, not `p4` 0b415e9a9; the released 0.73.0 entry is unchanged.
- 2026-12-03 session 6: the author's approval A64 recorded in `simcal-approvals.md` (answer "Approve A64" of 2026-12-03 to review V-H-SIMCAL-4B F1: the Appendix E part, items 727-731, and the Part B edits of lines 3, 38, 2803, 2807 approved as written at restore hash 2ec7cf5b...; the parenthesis of line 2803 left unchanged). A64 cited in the Appendix E part's preamble, the gate record (F1 closed), the ledger gap, `simcal-task.md` (version row, E7.1), `simcal-status.json` and the open questions; the preamble citation changes Appendix E only, so `tools/restore_spec.py` now expects e2f4365c... (was 2ec7cf5b...). Scope, thresholds and test designs unchanged; no judged run follows.

## Open Questions

- Part B line 2807: done in the Appendix E part of 2026-12-02 (A58), written on the author's behalf and approved by the author as written on 2026-12-03 (A64); its independent verification is pending.
- Review V-H-SIMCAL-4B F1: closed. The author approved the Part B edit (lines 3, 38, 2803, 2807; Appendix E items 727-731) as written on 2026-12-03, leaving the parenthesis of line 2803 unchanged; recorded as A64 in `simcal-approvals.md`.
- The external task package `simcal-task-2026-11-10.zip` (its `MANIFEST.sha256` all OK, its `tools/restore_spec.py` OK at eb56a985...) is deliberately left unchanged: it is the package of 2026-11-10 and checks its own copy of Part B; the repository files supersede it (simcal-task.md version row and E12).

## References

- `docs/dev/simulator-calibration/simcal-task.md` Part A (E1-E12); `docs/dev/simulator-calibration/simcal-approvals.md` A44, A45, A49, A58, A60, A64.
- Part B section 11.4 (Position of the PDE and the injection-point split), section 19 (PDE item, C5).
- `docs/dev/simulator-calibration/simcal-tasks/id-migration.md`, `simcal-gates/id-migration-0.73.md` (precedent).
