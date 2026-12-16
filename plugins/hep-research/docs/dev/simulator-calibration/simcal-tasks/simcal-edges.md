# Simulator calibration task: injections into node 5 only on the hand-offs, every injection endpoint bound (issue H-SIMCAL-EDGES)

Placeholders: `$HOME` is the maintainer's home folder on the login node.

## Background

`core/simcal/chain.py` `g4sim_findings` judges a mid-chain injection reference (edge exactly `{from, to}`) only when
its target row is 3, 4a (A44 Q2, Q3) or 4b (A58). Two gaps remain (issue H-SIMCAL-EDGES; the later-issue list of
`simcal-gates/4b-single-pe.md`; review V-H-SIMCAL-4B round 2 note N3). Gap 1: an edge into row 5e or 5r gets no
finding, also when no stage hand-off lies on it (rows 0-4a -> 5e/5r, 4b -> 5r, same-row and backward edges). Gap 2:
an endpoint with no Table 1 row (no `node_binding` entry, no `table1`, or a value that is not a Table 1 row) matches
no rule, so the reference is accepted although the evaluator cannot place it. Both came with the node binding in
0.67.0 (f4603c8cf). Part B section 11.4 (Table 1, lines 2785-2803), section 7.1 (line 1469), section 19 (line 3739,
row C5 at 3763) and section 3.1 (line 653) say the only stage hand-offs are 3->4 and 4->5 and that the plan binds
the g4sim object each node maps to. The author decided A66.

This is a named task, not a phase of Part B section 17: it has no section 17 row and no section 8.7 threshold. It runs
under Part A of `simcal-task.md` (E2 worktree, E4 loop, E5 card, E6 gate record, E7 stop points, E8 report).

## Objective

#### Goal

Make `g4sim_findings` refuse every mid-chain injection reference into a row-5e node unless its source row is 4b, and
into a row-5r node unless its source row is 5e (A66 Q1, new finding `binding.injection_without_handoff`), and every
mid-chain injection reference with an endpoint that has no Table 1 row (A66 Q2, new finding
`binding.injection_node_unbound`); leave every other finding unchanged (4b -> 5e and 5e -> 5r stay legal); record the
sci-fixes SIMCAL-CHAIN-INJECTION-INTO-NODE5 and SIMCAL-CHAIN-INJECTION-UNBOUND-NODE (S2) and advisory SFA-2026-066;
keep the earlier gates passing as judged under A66.

## Scope

### In Scope

#### Scope checklist

- [ ] A66 recorded in `simcal-approvals.md` (E7.1) before any other work (the lead, 5b22f1899).
- [ ] Rule Q1 (A66; Part B lines 2802, 1469, 3739, C5): a `mid-chain-injection` reference with edge exactly `{from, to}` whose `to` node is bound to row 5e gets `binding.injection_without_handoff` unless the `from` node is bound to row 4b; into row 5r unless the `from` node is bound to row 5e.
- [ ] Rule Q2 (A66; Part B line 653, section 11.4): such a reference whose `from` or `to` node has no `node_binding` entry, no `table1`, or a `table1` that is not a Table 1 row gets `binding.injection_node_unbound`, whatever the node kind, alongside any other rule that fires.
- [ ] Tests first, failing at the base: two new exhaustive classes in `tests/core/test_simcal_chain_rule_oracle.py` on a separate node domain (the existing classes and their asserted counts unchanged) and behavioural cases in `tests/core/test_simcal_g4sim_binding.py` (the review N3 reproduction on the RICH example; the 4b -> 5e test pulse and 5e -> 5r stay legal).
- [ ] Docs that list the injection rules: hep-detector `references/simulation-calibration/index.md` (known limits); CHANGELOG Unreleased bullet. Part B is not edited (A66 Q3).
- [ ] Sci-fix ledger entries SIMCAL-CHAIN-INJECTION-INTO-NODE5 and SIMCAL-CHAIN-INJECTION-UNBOUND-NODE (S2) and new advisory `docs/evidence/advisories/SFA-2026-066.json`; VALIDATION section DC-H-SIMCAL-EDGES.
- [ ] Gate record `docs/dev/simulator-calibration/simcal-gates/simcal-edges.md` (new; E6); `simcal-status.json` entry.
- [ ] Item 3 (`prior_gates_rerun`) dispatch scripts written at a frozen commit; submission only with the user's approval (E7.3).

### Out of Scope

- Injection edges into row 6-7 (five binding examples go 5e -> 6-7 with no 5r node): recorded as an observation in the gate record.
- Editing Part B or Appendix E (A66 Q3); goldens, protected harnesses, earlier cards or gate records.
- Submitting Slurm jobs, pushing, opening pull requests.

## Repository Context

- `core/simcal/chain.py` `g4sim_findings` (the mid-chain injection loop: A44 Q2/Q3 and A58).
- `tests/core/test_simcal_g4sim_binding.py`, `tests/core/simcal_g4sim_fixtures.py`, `tests/core/test_simcal_chain_rule_oracle.py`.
- `tests/core/simcal_phase5_gates.py`: items 2 (`prior_gates_static`), 3 (`prior_gates_rerun`, `--dispatch`) and 4 (`default_off_identity`).
- `docs/evidence/sci-fixes.json`, `docs/evidence/advisories/SFA-2026-065.json` (precedent).

## Technical Approach

1. Worktree `$HOME/hep-research-dc/h-simcal-edges`, branch `detector-content/h-unit/H-SIMCAL-EDGES` from main 06f990ebb (release 0.74.0), A66 at 5b22f1899 (E2).
2. Write and register this card before any judged run (E4.4).
3. Commit the failing tests first; record their failure at the parent; then the two-condition fix in `chain.py`.
4. Docs, ledger, advisory, CHANGELOG; tests and common checks; items 2 and 4 in the capture environment.
5. Item 3: dispatch scripts at a frozen commit; STOP for the user's approval (E7.3).
6. Gate record, result file and E8 report; the review (E4.10) is the lead's fresh verifier.

## Deliverables

#### Deliverables

- `core/simcal/chain.py` (modified: two conditions and the docstring).
- `tests/core/test_simcal_g4sim_binding.py`, `tests/core/test_simcal_chain_rule_oracle.py` (modified: new tests).
- `skills/hep-detector/references/simulation-calibration/index.md` (modified), `docs/reference-inventory.*` if regenerated.
- `docs/evidence/sci-fixes.json` (modified), `docs/evidence/advisories/SFA-2026-066.json` (new), `CHANGELOG.md`, `VALIDATION.md` (modified).
- `docs/dev/simulator-calibration/simcal-gates/simcal-edges.md` (new gate record), this card, its registry entry, `simcal-status.json`.

## Acceptance Criteria

#### Decisions this phase depends on

- The edge rules, the severity and the gate scope: A66 (needs the author; recorded by the lead, 5b22f1899).
- Items 2 and 4 judged against the inherited base, and the phase-4 `generic_layer` and phase-3 part E readings: A66 (A45, A49/A53, A59/A61 readings).
- Routine engineering: test layout, oracle domain, the name of the Q1 finding (`binding.injection_without_handoff`, after the A44/A58 style). Recorded in the execution log.

#### Thresholds and test designs

Fixed before any run; never loosened.

- T1 `prior_gates_static` (phase-5 item 2): unchanged from the 0.74.0 base (A45 reading): the same flagged files as at 06f990ebb, and this task changes no protected file; the A38 form passes.
- T2 `default_off_identity` (phase-5 item 4): rows identical to the item at 06f990ebb, judged only in the capture environment (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1, one BLAS thread); the A38 form passes.
- T5 the rule: every new binding test passes; the new refusal cases and both exhaustive classes fail at the fix's parent by assertion; each exhaustive class finds zero mismatches against a reference rule written from Part B and A66 without reading `chain.py`, over 17 nodes (the 13 bound nodes of the existing domain plus a node with no entry, an entry with no `table1`, `table1` "9", and an integer `table1` 1), every ordered pair including self-loops (289) x reference type (2) x edge form (2) x PDE split (2): 2,312 references each; no finding on the 8 hep-detector binding examples; the existing Q1-Q3 and IntoSensor classes still pass with their counts unchanged; mutants (revert of each condition, and per-condition exemptions) killed.
- T7 common checks: `tools/run_all_checks.py --part static --no-cli`, `check_naming --base origin/main`, `reference_inventory.py --check`, `scifix_advisories.py check`, the simcal test modules, `tests.tools.test_scifix_*`, `tests.contracts` pass.
- T8 `prior_gates_rerun` (phase-5 item 3): each earlier item passes by its own registered rule at the frozen commit (Slurm; each submission approved by the user); the phase-4 `generic_layer` literal failure at 342c0ded3 judged as A49/A53 judge it; phase-3 part E judged as A59/A61 judge it (the 10 `zdc_fit_g4` tasks and the 5 Geant4-product tests of unit task 1 each refused with `simcal.legacy_schema_id_removed`).

## Validation

#### Environment

- Login host, `nice`, at most 4 processes, `OMP_NUM_THREADS=1`; never the full unittest suite on the login host.
- Tests: conda env `ml` (`$HOME/software/miniconda3/envs/ml/bin/python`).
- Items 2 and 4: the capture environment, conda env `ml` (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread.
- Slurm (item 3): `edr1-al9_short_serial`, account `ams`; scripts only, submitted by the user's approval.
- hep-research 0.74.0 (main 06f990ebb); standard library plus NumPy/SciPy (section 14). g4sim is not run.

#### Risks and stop points

- A golden, example or earlier gate fixture with an injection the new rules refuse changes its output: gate conflict, STOP (E7.4). Session 1 found none.
- Item 3 needs Slurm: STOP with the dispatch list (E7.3).
- Anything outside A66 or earlier approvals that needs the author: STOP with the question.

#### Execution log

- 2026-12-04 session 1: worktree verified at 06f990ebb; the spec leaves the source rows into node 5 and the unbound endpoint undecided (Appendix E line 986); stopped with Q1-Q4 (out/H-SIMCAL-EDGES/1/result.json).
- 2026-12-04 session 2: A66 recorded by the lead (5b22f1899): Q1 only the hand-offs 4b -> 5e and 5e -> 5r are legal into node 5; Q2 refuse either unbound endpoint; Q3 no Part B edit; Q4 two S2 entries, advisory SFA-2026-066; gate scope as above.
- 2026-12-04 card registered (468988d0, card_commit fee8fe314, registry 94c723647) before any judged run. Tests first (196224a18: 6 fail by assertion, the shipped-examples control passes), fix 11e0241ac (two conditions and the docstring), hep-detector index 552000066, reference inventory regenerated ddb7bc355 (droppable), ledger/advisory/VALIDATION/CHANGELOG 34307c7e1, test variable rename ab23f360e (naming check). Routine engineering: the Q1 finding is named `binding.injection_without_handoff`; a `table1` given as the JSON number 1 counts as row 1 (as the plan's `binding.table1` check reads it); introducing commit f4603c8cf confirmed with `git log -S`.
- 2026-12-04 gates: T1/T2 unchanged from 06f990ebb (A45 reading, A66); T5 pass (2 x 2,312 references, 0 mismatches; 17 of 17 mutants killed); T7 pass (static 29 pass, 2 skipped with --no-cli, naming passing after ab23f360e; contracts 2268 OK; scifix 57 OK; advisories check passed; simcal 849 OK). T8 dispatched at the frozen commit, the commit that registers this card version; not submitted.
- 2026-12-04 E8 report: task simcal-edges, state blocked on E7.3 (item 3 Slurm submission needs the user's approval); the worktree is frozen at the commit that registers this card version. Next: submit `$WORK/out/H-SIMCAL-EDGES/2/slurm/submit.sh`, then `login.sh`; the lead's fresh review.
- 2026-12-04 session 3: T8 at 4773b4e8e (jobs 8172450-8172455, the six submissions approved by the user; merge `login.log`): 232 tasks COMPLETED, the 10 `zdc_fit_g4` tasks FAILED with `simcal.legacy_schema_id_removed`; p0, p1 and p2 items pass; phase-3 part E fails only by `zdc_fit_g4`: 10 and unit task 1 has exactly the 5 A61 tests refused with the removal message (30 pass); phase-4 `generic_layer` fails only by its literal rule on 342c0ded3; judged pass under A66 (A49/A53, A59/A61).
- 2026-12-04 review V-H-SIMCAL-EDGES round 1: pass, findings F1-F4 (low). F1 and F2: tests added (8f014e94c; reviewer mutants R7 and R11 killed, survive the old tests). F3: SFA-2026-066 and the UNBOUND-NODE ledger title use the tracker example (c0a9f65e0). F4: T1, T2, T7 rerun at c0a9f65e0 (static 30 pass; simcal 850 OK; contracts 2268 OK; scifix 57 OK). Thresholds and test designs unchanged.
- 2026-12-04 E8 report: task simcal-edges, state gates-recorded; card registered again at this log entry's commit.

## Open Questions

- None at registration.

## References

- `docs/dev/simulator-calibration/simcal-task.md` Part A (E1-E12); `docs/dev/simulator-calibration/simcal-approvals.md` A44, A45, A49, A53, A58, A59, A61, A66.
- Part B section 3.1 (line 653), section 7.1 (line 1469), section 11.4 (Table 1, lines 2785-2803), section 19 (line 3739, C5); Appendix E line 986.
- `simcal-tasks/4b-single-pe.md`, `simcal-gates/4b-single-pe.md` (precedent).
