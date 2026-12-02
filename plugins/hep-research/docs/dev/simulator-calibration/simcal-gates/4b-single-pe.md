# Simulator calibration gate record: every mid-chain injection into Table 1 row 4b refused (issue H-SIMCAL-4B-SINGLE-PE)

**State: T1, T2, T5 and T7 recorded; T8 (item 3, Slurm) waiting for the user's approval to submit (E7.3).** The
worktree is frozen at the commit that adds this record. The item-3 scripts refuse to run at any other commit or on a
dirty tree.

- **The rule is fixed and tested.** `g4sim_findings` now refuses every mid-chain injection reference into a row-4b
  node (A58). The three new tests fail at the fix's parent and pass at the fix. Three local mutants are killed.
- **Items 2 and 4 are unchanged from the 0.73.1 base (A45 reading, applied by A58).** They fail by their literal rule
  exactly as at a324bd805: the same 5 rename-era harness files, and the same 7 of 55 identity cases.
- **T7: every listed check passes**, except one order-dependent test error that also occurs at the base (below).

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/4b-single-pe.md` (a named task, not a section 17 phase) |
| Worktree | `/dicos_ui_home/hsinyichou/hep-research-dc/h-simcal-4b` (verified: toplevel, branch, separate worktree) |
| Branch | `detector-content/h-unit/H-SIMCAL-4B`, from `main` a324bd805 (release 0.73.1); A58 at 9ba4658b5 |
| Gate commits | fix `cf52e5e43`; items 2 and 4 at `8f8cee638`; static checks rerun at `ede9b4719`; item 3 at the frozen commit that adds this record |
| Task-card SHA-256 (as registered before any judged run) | `44de32067334fd3b6e726042abc3b51ff9336b022e837c4264a60efc31a04eec` (`card_commit` 8b6f2f993, registry 691d4dba9) |
| Environment | Login host. Items 2 and 4: the capture environment (conda `ml`: Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), one BLAS thread. Other tests: the task venv (Python 3.13.2, NumPy 2.4.6, SciPy 1.17.1). Item 3: Slurm `edr1-al9_short_serial` (scripts only) |
| Versions | hep-research 0.73.1 plus this branch; `CORE_VERSION` unchanged (proposal: patch bump at merge, a checker verdict changes); contracts unchanged; g4sim not run |
| Approvals | A58 (recorded by the lead, 9ba4658b5); A45 reading for items 2 and 4; A49 for the phase-4 `generic_layer` literal failure at 342c0ded3 |
| Evidence folder | `$WORK/out/H-SIMCAL-4B/2/` (`gates/`, `slurm/`) |
| Date | 2026-12-02 |

## Gates and thresholds (card "Thresholds and test designs")

| # | Threshold as registered | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| T1 | `prior_gates_static` unchanged from the a324bd805 base; no protected file changed by this task | head: the 5 protected harness files of the 0.70.0 rename are flagged, as at a324bd805. Registry phase-0..4 entries are 70 = 70, none differing. `test_simcal_phase5_gates` (the A38 form) passes | fail by rule as at base; **unchanged from base (A45 reading)** | `gates/items24-head.json`, `gates/items24-base.json` |
| T2 | rows identical to the item at a324bd805, capture environment | 48 of 55 cases, as at base. All 55 rows equal the base's. The 7 differing cases are the base's 7 (`contract_check_*`, `p5base_*`) | fail by rule as at base; **unchanged from base (A45 reading)** | `gates/items24-head.json`, `gates/items24-base.json` |
| T5 | new tests pass, fail at the base; exhaustive class 0 mismatches; no finding on the binding examples; Q1-Q3 classes still pass | 3 new tests fail at cabd3e800 by assertion and pass at cf52e5e43. `ExhaustiveIntoSensor`: 9,984 references, 0 mismatches. The RICH example has no finding as shipped (control). `ExhaustiveQ1`-`Q3`, `test_simcal_specialization`, `test_simcal_chain`: pass | pass | `gates/parent-cabd3e800.log`, `gates/tests-at-fix.log`, `gates/mutants.log` |
| T7 | common checks; simcal modules; scifix; contracts | `run_all_checks.py --part static --no-cli` at ede9b4719 (see note); `tests.contracts` 2268 tests OK (45 skipped); `tests.tools.test_scifix_*` 57 tests OK; `scifix_advisories.py check` passed (59 advisories). The 49 simcal modules: 847 tests, 1 error, `test_simcal_toy.ToyDetector.test_unknown_evaluator_is_incomplete`. It passes alone, and it errors the same way at the base a324bd805 when `test_simcal_g4sim_eval` runs first in the same process (order dependence: the g4sim evaluator kind is registered) | pass (the toy error is inherited, not from this task) | `gates/simcal-tests.log`, `gates/toy-order-base.log`, `gates/contracts.log`, `gates/scifix.log`, `gates/run_all_checks-static-2.log` |
| T8 | `prior_gates_rerun`: each earlier item passes by its rule at the frozen commit (Slurm) | scripts written by `simcal_phase5_gates.py --dispatch`; not submitted | **pending: waiting for the user's approval** | `$WORK/out/H-SIMCAL-4B/2/slurm/` |

Note on T7: the first static run at 8f8cee638 failed two checks: `naming` (a new oracle helper name, renamed in
260215a7d) and `reference_inventory` (stale after the rich.md and dirc.md edits, regenerated in ede9b4719; the
regeneration is droppable if the lead regenerates at merge). The rerun is recorded in `run_all_checks-static-2.log`.

## This task's tests

| Test | Kind | Result |
| --- | --- | --- |
| `test_simcal_g4sim_binding.py::Refusals::test_a58_every_injection_into_the_sensor_row_is_refused` | negative (0, 1, 2, 3, 4a, 4b, 5e, 5r, 6-7 -> 4b; also under the PDE split with efficiency 1) and positive control (4b -> 5e) | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a58_rich_radiator_to_sensor_is_refused` | negative (RICH radiator -> sensor) and positive control (the example as shipped) | caught; pass |
| `test_simcal_chain_rule_oracle.py::ExhaustiveIntoSensor::test_every_injection_into_row_4b_is_refused` | exhaustive oracle, 9,984 references | 0 mismatches |
| `test_simcal_g4sim_binding.py::Refusals::test_single_photoelectron_injection` | existing (4a -> 4b) | pass, unchanged |
| Mutants MS1 (revert), MS2 (1 -> 4b exempt), MS3 (4b -> 4b exempt) | negative controls of the tests | all killed |

## Review (E4.10)

Pending: the lead's fresh-context review.

## Open items

- T8: submit the item-3 arrays with the user's approval (`$WORK/out/H-SIMCAL-4B/2/slurm/submit.sh`, then `login.sh`).
- Part B line 2807 goes to the author for an Appendix E note (A58).
- Later issue (not this task): edges that skip stage 3 into rows 5e or 5r get no finding.
- Inherited: `test_simcal_toy` `test_unknown_evaluator_is_incomplete` depends on the test order.
