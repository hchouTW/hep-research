# Simulator calibration gate record: injections into node 5 only on the hand-offs, every injection endpoint bound (issue H-SIMCAL-EDGES)

Placeholders: `$HOME` is the maintainer's home folder on the login node.

**State: gates recorded.** T1 and T2 are unchanged from the 0.74.0 base (A45 reading, applied by A66). T5 and T7
pass. T8 (item 3, Slurm, at the frozen commit 4773b4e8e) passes under A66 (A49/A53 for phase 4, A59/A61 for phase-3
part E). The fresh review V-H-SIMCAL-EDGES round 1 passed; its findings F1-F4 (all low) are fixed below.

- **The rules are fixed and tested.** `g4sim_findings` now refuses a mid-chain injection into a row-5e node unless it
  comes from row 4b, and into a row-5r node unless it comes from row 5e (`binding.injection_without_handoff`, A66
  Q1). It refuses a mid-chain injection whose `from` or `to` node has no Table 1 row
  (`binding.injection_node_unbound`, A66 Q2). The 6 new tests fail at the fix's parent and pass at the fix; 17 local
  mutants are killed, and the 2 reviewer mutants that survived round 1 are killed by the tests added for F1 and F2.
- **T8 passes under A66.** Every earlier item passes by its rule except two, each failing exactly as the approvals
  allow: phase-3 part E (the 10 `zdc_fit_g4` tasks and the 5 Geant4-product tests of unit task 1 refused with
  `simcal.legacy_schema_id_removed`, A59/A61) and phase-4 `generic_layer` (the inherited 342c0ded3, A49/A53).
- **Items 2 and 4 are unchanged from the 0.74.0 base (A45 reading, applied by A66).** They fail by their literal rule
  exactly as at 06f990ebb: the same 5 rename-era harness files, and the same 28 of the identity cases with all rows
  equal to the base's.
- **T7: every listed check passes** (the naming check after one variable rename, below; all rerun at c0a9f65e0).

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/simcal-edges.md` (a named task, not a section 17 phase) |
| Worktree | `$HOME/hep-research-dc/h-simcal-edges` (verified: toplevel, branch, separate worktree) |
| Branch | `detector-content/h-unit/H-SIMCAL-EDGES`, from `main` 06f990ebb (release 0.74.0); A66 at 5b22f1899 |
| Gate commits | tests 196224a18 (the fix's parent); fix `11e0241ac`; items 2 and 4, simcal modules and contracts at `34307c7e1`; static checks at `34307c7e1`, naming rerun at `ab23f360e`; item 3 at the frozen commit `4773b4e8e`; review fixes `8f014e94c` (tests, F1 and F2) and `c0a9f65e0` (advisory and ledger, F3); items 2 and 4, simcal modules, contracts, scifix and static checks rerun at `c0a9f65e0` (F4) |
| Task-card SHA-256 (as registered before any judged run) | `468988d09f03136cb02a9a676e3e6599e079aa308f92b8bcc3df1edb0fef0a4f` (`card_commit` fee8fe314, registry 94c723647) |
| Environment | Login host, `nice`, one BLAS thread. Tests and items 2 and 4: conda `ml` (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), the capture environment. Item 3: Slurm `edr1-al9_short_serial`, account `ams`; the phase-4 gate and the merge on the login host (Python 3.13.18, the py313 env of earlier runs) |
| Versions | hep-research 0.74.0 plus this branch; `CORE_VERSION` unchanged (proposal: patch bump 2.0.0 -> 2.0.1 at merge, a checker verdict changes); contracts unchanged; g4sim not run |
| Approvals | A66 (recorded by the lead, 5b22f1899): the rules, the severity, no Part B edit, and the gate scope (A45 reading for items 2 and 4; phase-4 `generic_layer` as A49/A53; phase-3 part E as A59/A61; each Slurm submission approved by the user). The user approved the six item-3 submissions on 2026-12-04 ("Submit all 6 now (Recommended)") |
| Evidence folder | `$WORK/out/H-SIMCAL-EDGES/2/` (`gates/`, `slurm/`); review fixes and reruns `$WORK/out/H-SIMCAL-EDGES/3/gates/` |
| Date | 2026-12-04 |

## Gates and thresholds (card "Thresholds and test designs")

| # | Threshold as registered | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| T1 | `prior_gates_static` unchanged from the 06f990ebb base; no protected file changed by this task | head: the 5 protected harness files of the 0.70.0 rename are flagged, as at 06f990ebb. Registry phase-0..4 entries are 70 = 70, none differing. `test_simcal_phase5_gates` (the A38 form) passes | fail by rule as at base; **unchanged from base (A45 reading, A66)** | `gates/items24-head.json`, `gates/items24-base.json`; rerun at c0a9f65e0 (clean), equal to the head record: `3/gates/items24-head.json` |
| T2 | rows identical to the item at 06f990ebb, capture environment | 28 differing cases, as at base (the 23 old-id cases refused since 0.74.0 and the 5 inherited `p5base_*` cases). Every field of the item, rows included, equals the base's | fail by rule as at base; **unchanged from base (A45 reading, A66)** | `gates/items24-head.json`, `gates/items24-base.json` (base run on a full extract of 06f990ebb); rerun at c0a9f65e0 (clean): the same 28 cases, the item equal to the head record (`3/gates/items24-head.json`) |
| T5 | new tests pass, fail at the parent; exhaustive classes 0 mismatches; no finding on the binding examples; earlier classes still pass with their counts; mutants killed | 6 new tests fail at 196224a18 by assertion (62 and 186 references unflagged in the two exhaustive classes) and pass at 11e0241ac. `ExhaustiveIntoNode5` and `ExhaustiveUnboundEndpoint`: 2,312 references each, 0 mismatches. The 8 binding examples get neither new finding (`test_a66_shipped_binding_examples_unchanged`, passing at the parent too). `ExhaustiveQ1`-`Q3` and `ExhaustiveIntoSensor` pass unchanged. Mutants: 17 of 17 killed. After review round 1 (F1, F2): `test_a66_same_row_between_distinct_nodes_is_refused` added and a comparison endpoint added to `test_a66_unbound_endpoint_is_refused`; reviewer mutants R7 and R11 survive the tests of 4773b4e8e and are killed at 8f014e94c; the 17 mutants stay killed | pass | `gates/parent-196224a18.log`, `gates/tests-at-fix.log`, `gates/mutants.log`, `gates/mutants.py`, `3/gates/mutants-r1.log`, `3/gates/mutants-r1.py`, `3/gates/mutants-17.log` |
| T7 | common checks; simcal modules; scifix; contracts | `run_all_checks.py --part static --no-cli` at 34307c7e1: 29 checks pass, 2 skipped with `--no-cli`, and `naming` fails (one new finding: a test variable named `new`, renamed in ab23f360e; `check_naming.py --base origin/main` rerun at ab23f360e, `pass`, no new finding: `check_naming-2.log`). `reference_inventory.py --check` pass (regenerated in ddb7bc355). `scifix_advisories.py check` passed (60 advisories). `tests.tools.test_scifix_*` 57 tests OK. `tests.contracts` 2268 tests OK (10 skipped). The 49 simcal modules: 849 tests OK (10 skipped). Rerun at c0a9f65e0 (F4; clean): static 30 pass, 0 fail, 2 skipped; `check_naming.py --base origin/main` pass; `reference_inventory.py --check` pass; advisories check passed (60); scifix 57 OK; contracts 2268 OK (10 skipped); simcal modules 850 OK (10 skipped; the new F1 test). The reviewer's reruns at 4773b4e8e agree (verdict F4) | pass | `gates/run_all_checks-static.log`, `gates/check_naming.log`, `gates/check_naming-2.log`, `gates/reference_inventory.log`, `gates/scifix.log`, `gates/contracts.log`, `gates/simcal-tests.log`; `3/gates/` (same names, `rerun.commit`) |
| T8 | `prior_gates_rerun`: each earlier item passes by its rule at the frozen commit (Slurm); phase-4 `generic_layer` as A49/A53; phase-3 part E as A59/A61 | at 4773b4e8e (clean; every task's log and output names it; the misc, p2g1 and p3 outputs record dirty false, the 69 p0 outputs have no dirty field and rest on the sbatch guard and the merge's guard-line check). Arrays 8172450 (p0, 69), 8172451 (misc, 6, `--mem=64000M`), 8172452 (p2g1, 33), 8172453 and 8172454 (p3, 17 + 107), 8172455 (p3 `zdc_fit_g4`, 10): `sacct` 232 COMPLETED, 10 FAILED (all of 8172455, exit 1), about 30 core-hours. p0 Appendix C, p0 named, p0 fixtures, p1 gates 1 and 2, p2 gates 1, 2 and 3 pass (Appendix C and p2 gate 1: 0 numeric leaves differing from the recorded merges; p2g1 chunks 19, 20, 23 and 25 carry chunk-level `ok: false`, pooled by the merge, as in the id-removal record). Phase-3 part E: `missing_gate_families` `zdc_fit_g4`: 10 only; each of 8172455_0-9 stops with `simcal.legacy_schema_id_removed: g4sim-calib-eval-state/1 at $` on `simcal-p3/zdc-fixture/state/nominal.json` (checked in each log; no other log carries it); against `merged-E.json` only `zdc_fit_g4` `passing`/`reps` differ (40 -> 0); products tell.json `cefc811d…`. Unit task 1 (`g4sim_zdc_positive`, `p3/out/task_00001.json`): 35 tests, 30 passed, 5 errors, exactly the 5 of A61, each with the removal message; no other output carries it or a non-passing test. Phase 4: `contrib_negatives` and `g4sim_binding` pass; `generic_layer` 11 of 11 tests pass and fails by its literal rule only on 342c0ded3 (`contracts/schemas/simcal_plan.json`), 1 of 59 commits since 307a364d, as at base; this task's 552000066 touches no generic-layer file. Merge: `login.log` | **pass under A66** (phase 4 unchanged from base, A49/A53; phase-3 part E as A59/A61) | `slurm/rerun-merged.json` (SHA-256 `3b3e2bb94df835320770d1c367e8696dffd74e7ede06102f1d6c2bf3acaa9874`), `slurm/p4/gate.json` (SHA-256 `6a9aa1166fdfc71475d9587cf5d8bea83f22caf4447bebc0ba0efd2b4493a4de`), `slurm/login.log`, `slurm/submitted.txt`, `slurm/p3/logs/`, `slurm/p3/out/` |

## This task's tests

| Test | Kind | Result |
| --- | --- | --- |
| `test_simcal_chain_rule_oracle.py::ExhaustiveIntoNode5::test_every_injection_into_5e_or_5r_off_the_hand_offs_is_refused` | exhaustive oracle, 2,312 references (31 refused per document pair set) | 0 mismatches |
| `test_simcal_chain_rule_oracle.py::ExhaustiveUnboundEndpoint::test_every_injection_with_an_endpoint_of_no_table1_row_is_refused` | exhaustive oracle, 2,312 references (93 refused) | 0 mismatches |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_injection_into_node5_only_on_the_hand_offs` | negative (0, 1, 2, 3, 4a, 5e, 5r, 6-7 -> 5e; 0, 1, 2, 3, 4a, 4b, 5r, 6-7 -> 5r; also under the PDE split) and positive controls (4b -> 5e, 5e -> 5r get no injection finding) | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_tracker_test_pulse_stays_legal` | the tracker example: preamp -> electronics and electronics -> hits legal; sharing -> electronics refused | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_unbound_endpoint_is_refused` | negative (no entry as source, target and both; no table1; table1 "9"; an observation node; a comparison node, added for review r1 F2) and a bound control | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_same_row_between_distinct_nodes_is_refused` | added for review r1 F1: a second 5e and 5r node; 5e -> 5e and 5r -> 5r between distinct nodes refused; 4b -> 5e and 5e -> 5r onto them legal (controls) | caught; pass (added after the fix, no parent record) |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_rich_sensor_binding_removed_is_refused` | review V-H-SIMCAL-4B round 2 N3: the RICH example, sensor entry removed, radiator -> sensor; controls (as shipped, and with the sensor bound) | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_shipped_binding_examples_unchanged` | control: no binding example gets either finding | pass (also at the parent) |
| Mutants M1-M17 (`gates/mutants.log`) | revert; Q1 removed; Q2 removed; 4b -> 5r, 5e -> 5e, 5r -> 5r, 6-7, 5r -> 5e exempt; rows 0-2 only; unbound source into node 5 exempt; only without the PDE split; 4b -> 5e refused; unbound target exempt; unbound source exempt; table1 "9" bound; entry without table1 bound; observation endpoint exempt | 17 of 17 killed (M10 by the exhaustive class alone; M17 by the behavioural test alone, since the oracle domain has stage nodes only); still 17 of 17 at 8f014e94c |
| Reviewer mutants R7 (5e -> 5e, 5r -> 5r exempt between distinct nodes) and R11 (a comparison endpoint exempt) (`3/gates/mutants-r1.log`) | survived round 1 | survive the tests of 4773b4e8e; killed at 8f014e94c (by the two tests above) |

## Decisions recorded in this task (routine engineering, card "Decisions")

- The Q1 finding is named `binding.injection_without_handoff`, after the style of `injection_before_stage3` and
  `injection_single_pe`; the Q2 name `binding.injection_node_unbound` is A66's.
- A `table1` given as the JSON number 1 counts as row 1, as the existing `binding.table1` check of the plan reads it;
  only a missing entry, a missing `table1` or a value naming no Table 1 row is unbound.
- An unbound source into node 5 gets both findings (it is not 4b or 5e, and it has no row), as A58 does for 4b.

## Observations

- Edges into row 6-7 are out of scope (A66; card). Five binding examples (DIRC, HCAL, RICH, TOF, TRD) go 5e -> 6-7
  with no 5r node, so a hand-off rule extended to 6-7 would refuse natural edges; recorded for a later decision.
- Part B Appendix E line 986 still records edges into node 5 as "for a later issue"; A66 Q3 keeps Part B unchanged.
- The tracker page (`tracker.md`) places a charge-injection pulse on `sharing` -> `preamp` (3 -> 4b, refused by A58),
  while the generic tracker fixture puts it on preamplifier -> electronics (4b -> 5e, legal); both are consistent with
  A66, and neither is declared in an example.

## Review (E4.10)

V-H-SIMCAL-EDGES round 1 (`$WORK/out/V-H-SIMCAL-EDGES/1/verdict.json`, head 4773b4e8e, item 3 not judged): **pass**,
four low findings, each fixed in this task:

- F1 (test gap, 5e -> 5e and 5r -> 5r only as self-loops; mutant R7 survived): new behavioural case
  `test_a66_same_row_between_distinct_nodes_is_refused` (8f014e94c); R7 killed (`3/gates/mutants-r1.log`).
- F2 (Q2 "whatever the node kind" tested for an observation endpoint only; mutant R11 survived): a comparison endpoint
  added to `test_a66_unbound_endpoint_is_refused` (8f014e94c); R11 killed.
- F3 (the advisory and ledger gave the RICH radiator -> sensor case with the sensor entry removed as a plan that
  passed; at the base it failed, gain having no candidate): SFA-2026-066 and the SIMCAL-CHAIN-INJECTION-UNBOUND-NODE
  title now use the tracker example with the preamp entry removed (status ok at the base, failed at the head with both
  findings), and say the RICH case got no finding but already failed (c0a9f65e0; checked in `3/gates/f3-base-head.log`).
  CHANGELOG states the rule only and needed no change; VALIDATION DC-H-SIMCAL-EDGES has a review note.
- F4 (no recorded test run after ab23f360e): T1, T2 and T7 rerun at c0a9f65e0 (rows above); the reviewer's reruns at
  4773b4e8e agree. T7 was rerun again at the final head (result file).

T8 was judged by the session after the review; the review did not judge it.

Fresh-context review V-H-SIMCAL-EDGES round 2 (model fable, at 1513726e9; `$WORK/out/V-H-SIMCAL-EDGES/2/verdict.json`): pass. It judged T8 from the Slurm evidence (A59/A61, A49/A53; its own phase-3 merge and phase-4 rerun agree with the record) and the F1-F4 fixes. Low findings: G1 the F3 evidence script called `chain.candidate_methods` with a stage node as observation, which the CLI refuses as `reference.observation`; the reviewer's CLI run with a valid observation confirms the advisory and ledger wording (not changed); G2 each non-stage endpoint kind is tested on one side only (mutants "comparison target exempt" and "observation source exempt" survive; the code is right; left as a known test gap); G3 this record's T8 row overstated `dirty false` for the p0 outputs (corrected above).

## Open items

- None for the gates. Merge: CORE_VERSION patch bump proposed (2.0.0 -> 2.0.1); version numbers are assigned at merge.
