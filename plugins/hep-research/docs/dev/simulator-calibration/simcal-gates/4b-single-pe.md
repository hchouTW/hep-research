# Simulator calibration gate record: every mid-chain injection into Table 1 row 4b refused (issue H-SIMCAL-4B-SINGLE-PE)

Placeholders: `$AMS_SHARED` is the maintainer's folder in the site's shared Ceph work area (also reached as `~/AMS/<user>`); `$HOME` is the maintainer's home folder on the login node.

**State: gates recorded.** T1 and T2 are unchanged from the 0.73.1 base (A45 reading). T5 and T7 pass. T8 (item 3,
Slurm) at the frozen commit dead2ba60: every item passes by its rule except the phase-4 gate. The phase-4 gate fails
only by the literal `generic_layer` rule, through the inherited commit 342c0ded3 (A49). It is judged unchanged from
the base under A58's A45 reading. The phase-3 part E Geant4 tasks ran with the 0.73.x opt-out (A60). The fresh review
(E4.10) is next.

- **The rule is fixed and tested.** `g4sim_findings` now refuses every mid-chain injection reference into a row-4b
  node (A58). The three new tests fail at the fix's parent and pass at the fix. Three local mutants are killed.
- **Items 2 and 4 are unchanged from the 0.73.1 base (A45 reading, applied by A58).** They fail by their literal rule
  exactly as at a324bd805: the same 5 rename-era harness files, and the same 7 of 55 identity cases.
- **T7: every listed check passes**, except one order-dependent test error that also occurs at the base (below).

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/4b-single-pe.md` (a named task, not a section 17 phase) |
| Worktree | `$HOME/hep-research-dc/h-simcal-4b` (verified: toplevel, branch, separate worktree) |
| Branch | `detector-content/h-unit/H-SIMCAL-4B`, from `main` a324bd805 (release 0.73.1); A58 at 9ba4658b5 |
| Gate commits | fix `cf52e5e43`; items 2 and 4 at `8f8cee638`; static checks rerun at `ede9b4719`; item 3 at the frozen commit `dead2ba60a6d55755f073b021963400396c63437` (clean) |
| Task-card SHA-256 (as registered before any judged run) | `44de32067334fd3b6e726042abc3b51ff9336b022e837c4264a60efc31a04eec` (`card_commit` 8b6f2f993, registry 691d4dba9) |
| Environment | Login host. Items 2 and 4: the capture environment (conda `ml`: Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread. Other tests: the task venv (Python 3.13.2, NumPy 2.4.6, SciPy 1.17.1). Item 3: Slurm `edr1-al9_short_serial` (scripts only) |
| Versions | hep-research 0.73.1 plus this branch; `CORE_VERSION` unchanged (proposal: patch bump at merge, a checker verdict changes); contracts unchanged; g4sim not run |
| Approvals | A58 (recorded by the lead, 9ba4658b5); A45 reading for items 2 and 4 and for the phase-4 `generic_layer` literal failure (inherited 342c0ded3, A49); A60 (recorded by the lead, c2e9e938a): the opt-out rerun of the phase-3 Geant4-product tasks. Every Slurm submission was approved by the user |
| Evidence folder | `$WORK/out/H-SIMCAL-4B/2/` (`gates/`, `slurm/`) |
| Date | 2026-12-02; item 3 2026-12-02 to 2026-12-03 |

## Gates and thresholds (card "Thresholds and test designs")

| # | Threshold as registered | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| T1 | `prior_gates_static` unchanged from the a324bd805 base; no protected file changed by this task | head: the 5 protected harness files of the 0.70.0 rename are flagged, as at a324bd805. Registry phase-0..4 entries are 70 = 70, none differing. `test_simcal_phase5_gates` (the A38 form) passes | fail by rule as at base; **unchanged from base (A45 reading)** | `gates/items24-head.json`, `gates/items24-base.json` |
| T2 | rows identical to the item at a324bd805, capture environment | 48 of 55 cases, as at base. All 55 rows equal the base's. The 7 differing cases are the base's 7 (`contract_check_*`, `p5base_*`) | fail by rule as at base; **unchanged from base (A45 reading)** | `gates/items24-head.json`, `gates/items24-base.json` |
| T5 | new tests pass, fail at the base; exhaustive class 0 mismatches; no finding on the binding examples; Q1-Q3 classes still pass | 3 new tests fail at cabd3e800 by assertion and pass at cf52e5e43. `ExhaustiveIntoSensor`: 9,984 references, 0 mismatches. The RICH example has no finding as shipped (control). `ExhaustiveQ1`-`Q3`, `test_simcal_specialization`, `test_simcal_chain`: pass | pass | `gates/parent-cabd3e800.log`, `gates/tests-at-fix.log`, `gates/mutants.log` |
| T7 | common checks; simcal modules; scifix; contracts | `run_all_checks.py --part static --no-cli` at ede9b4719 (see note); `tests.contracts` 2268 tests OK (45 skipped); `tests.tools.test_scifix_*` 57 tests OK; `scifix_advisories.py check` passed (59 advisories). The 49 simcal modules: 847 tests, 1 error, `test_simcal_toy.ToyDetector.test_unknown_evaluator_is_incomplete`. It passes alone, and it errors the same way at the base a324bd805 when `test_simcal_g4sim_eval` runs first in the same process (order dependence: the g4sim evaluator kind is registered) | pass (the toy error is inherited, not from this task) | `gates/simcal-tests.log`, `gates/toy-order-base.log`, `gates/contracts.log`, `gates/scifix.log`, `gates/run_all_checks-static-2.log` |
| T8 | `prior_gates_rerun`: each earlier item passes by its rule at the frozen commit (Slurm) | at dead2ba60 (clean): p0 Appendix C, p0 named, p0 fixtures, p1 gates 1 and 2, p2 gates 1, 2 and 3, and p3 part E pass by their rule. p3 part E reports `numeric_leaves_differing` 0 against the recorded `merged-E.json`, with products tell.json `cefc811d…`. The phase-4 gate fails only by the literal rule of `generic_layer`: `contrib_negatives` and `g4sim_binding` pass, and `generic_layer`'s 11 tests pass. Its diff rule lists 58 commits since 307a364d that touch the specialization documents. Only 342c0ded3 touches a generic-layer file (`contracts/schemas/simcal_plan.json`, the inherited A49 case). This task's f67550d6f touches none. Arrays: 8133188 (p0), 8133189 (misc, at 64000M), 8133190 (p2g1), 8133191-8133193 (p3). In 8133193, the 10 `zdc_fit_g4` tasks failed, and p3 unit task 1 `g4sim_zdc_positive` was refused, both with `simcal.legacy_schema_id_unattested`: the recorded G4 products carry 0.69.0 ids and were never attested. That is the state of every 0.73.x tree under A46, not caused by this task. Rerun with `HEP_RESEARCH_SIMCAL_ATTESTED_ONLY=0` (A60): 8137552 (10 tasks) and 8138872 (task 1), all COMPLETED; products unchanged. Merges: `login.log` and `login-2.log` (before the opt-out reruns: p3_gate_e and p4_gate false), `login-3.log` (final) | **pass under the A45 reading (A58)**; the phase-4 `generic_layer` literal failure is unchanged from base (342c0ded3, A49); the phase-3 Geant4 tasks ran under A60 | `slurm/rerun-merged.json` (SHA-256 `dfa77f1bad4662edcd4096959d85902611175d5e14ea0f636c601d82a964c17b`), `slurm/p4/gate.json` (SHA-256 `01534d8ae4d3d46654d52b53d2d3df67ee9a850d19dc3b2d6228a61379230885`), `slurm/login-3.log`, `slurm/submitted.txt`, `slurm/p3-optout.sbatch` |

Note on T7: the first static run at 8f8cee638 failed two checks: `naming` (a new oracle helper name, renamed in
260215a7d) and `reference_inventory` (stale after the rich.md and dirc.md edits, regenerated in ede9b4719; the
regeneration is droppable if the lead regenerates at merge). The rerun is recorded in `run_all_checks-static-2.log`.

Note on T8 and A60 (review V-H-SIMCAL-4B F6): the A60 row was committed (c2e9e938a, 2026-12-03 02:21 UTC) after
both opt-out jobs had run: 8137552 (tasks 27164-27173, 01:18-01:24 UTC and later) and 8138872 (task 1, 02:04-02:17
UTC). The row records the author's decision after the fact; whether it preceded each submission is not shown by the
tree. `p3-optout.sbatch` keeps its template header `--array=16-122`; the logs show what ran: array 0-9 with offset
27164 (`task_8137552_0.log` to `_9.log`) and array index 1 with offset 0 (`task_8138872_1.log`), both at dead2ba6
with the opt-out line. `submitted.txt` lists the job ids only.

## This task's tests

| Test | Kind | Result |
| --- | --- | --- |
| `test_simcal_g4sim_binding.py::Refusals::test_a58_every_injection_into_the_sensor_row_is_refused` | negative (0, 1, 2, 3, 4a, 4b, 5e, 5r, 6-7 -> 4b; also under the PDE split with efficiency 1) and positive control (4b -> 5e) | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a58_rich_radiator_to_sensor_is_refused` | negative (RICH radiator -> sensor) and positive control (the example as shipped) | caught; pass |
| `test_simcal_chain_rule_oracle.py::ExhaustiveIntoSensor::test_every_injection_into_row_4b_is_refused` | exhaustive oracle, 9,984 references | 0 mismatches |
| `test_simcal_g4sim_binding.py::Refusals::test_single_photoelectron_injection` | existing (4a -> 4b) | pass, unchanged |
| Mutants MS1 (revert), MS2 (1 -> 4b exempt), MS3 (4b -> 4b exempt) | negative controls of the tests | all killed |
| Mutants rerun 2026-12-03 (session 4, head d17daddb7, 4 modules, 40 tests): MS1-MS3, M4 (0 -> 4b exempt), M5 (5e/5r/6-7 -> 4b exempt), M6 (exempt under the PDE split), M7 (also refuse into 5e), M8 (also refuse out of 4b), M9 (unbound source exempt), M10 (rule removed) | negative controls | 9 of 10 killed; M9 survives: no test has a source node the plan does not bind (the head refuses it, as the advisory says) |

## Review (E4.10)

V-H-SIMCAL-4B round 1 stopped incomplete (`$WORK/out/V-H-SIMCAL-4B/1/verdict.json`). F2-F6 were addressed in
session 4 (`$WORK/out/H-SIMCAL-4B/4/result.json`); F1 (an approval row for the author's instruction of 2026-12-03)
is closed: the author approved the Appendix E part and the Part B edits as written on 2026-12-03 (A64). Fresh-context review V-H-SIMCAL-4B round 2 (`$WORK/out/V-H-SIMCAL-4B/2/verdict.json`): CONFIRMED apart from F1 (now closed by A64); its minors N1 (test for an unbound source node, 0ffffd133) and N2 (CHANGELOG note on SFA-2026-062, 0b415e9a9) are fixed; notes N3-N7 recorded there.

## Open items

- The recorded phase-3 G4 products (`$AMS_SHARED/simcal-p3`) carry 0.69.0 ids and have no
  attestation. Under 0.74.0, which removes the opt-out (A46, A47), item 3 cannot read them until they are attested.
  This is a release-wide item, not this task's.
- Part B line 2807: the Appendix E part "Author decision of 2026-12-02 (injections into 4b; A58)" (items 727-731;
  Part B lines 3, 38, 2803, 2807 edited in place) was written on 2026-12-03 by the lead's session on the author's
  behalf, at the author's instruction of 2026-12-03 ("do "Still open for you""); `tools/restore_spec.py` expects
  e2f4365c... since the part's preamble cites A64 (2ec7cf5b... for the text the author approved; 354409b5... before
  review F4 replaced the plugin ids 5e, 5r on line 2803). Approved by the author on 2026-12-03 (A64, closing review
  V-H-SIMCAL-4B F1), as written: the parenthesis of line 2803 that leaves out rows 2 and 3 stays unchanged. It has had
  no independent verification.
- Later issue (not this task): edges that skip stage 3 into rows 5e or 5r get no finding.
- Inherited: `test_simcal_toy` `test_unknown_evaluator_is_incomplete` depends on the test order (fixed on main by #447; this branch does not merge it).
