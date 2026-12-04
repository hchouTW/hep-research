# Simulator calibration gate record: injections into node 5 only on the hand-offs, every injection endpoint bound (issue H-SIMCAL-EDGES)

**State: T8 dispatched, waiting for the user's approval (E7.3).** T1 and T2 are unchanged from the 0.74.0 base
(A45 reading, applied by A66). T5 and T7 pass. Item 3 (T8) needs Slurm: its scripts are written at the frozen
commit and no job has been submitted. The fresh review (E4.10) follows T8.

- **The rules are fixed and tested.** `g4sim_findings` now refuses a mid-chain injection into a row-5e node unless it
  comes from row 4b, and into a row-5r node unless it comes from row 5e (`binding.injection_without_handoff`, A66
  Q1). It refuses a mid-chain injection whose `from` or `to` node has no Table 1 row
  (`binding.injection_node_unbound`, A66 Q2). The 6 new tests fail at the fix's parent and pass at the fix; 17 local
  mutants are killed.
- **Items 2 and 4 are unchanged from the 0.74.0 base (A45 reading, applied by A66).** They fail by their literal rule
  exactly as at 06f990ebb: the same 5 rename-era harness files, and the same 28 of the identity cases with all rows
  equal to the base's.
- **T7: every listed check passes** (the naming check after one variable rename, below).

| Field | Value |
| --- | --- |
| Task | task card `simcal-tasks/simcal-edges.md` (a named task, not a section 17 phase) |
| Worktree | `/dicos_ui_home/hsinyichou/hep-research-dc/h-simcal-edges` (verified: toplevel, branch, separate worktree) |
| Branch | `detector-content/h-unit/H-SIMCAL-EDGES`, from `main` 06f990ebb (release 0.74.0); A66 at 5b22f1899 |
| Gate commits | tests 196224a18 (the fix's parent); fix `11e0241ac`; items 2 and 4, simcal modules and contracts at `34307c7e1`; static checks at `34307c7e1`, naming rerun at `ab23f360e`; item 3 at the frozen commit that registers the card again after this record (named in the card's execution log and the result file) |
| Task-card SHA-256 (as registered before any judged run) | `468988d09f03136cb02a9a676e3e6599e079aa308f92b8bcc3df1edb0fef0a4f` (`card_commit` fee8fe314, registry 94c723647) |
| Environment | Login host, `nice`, one BLAS thread. Tests and items 2 and 4: conda `ml` (Python 3.13.2, NumPy 2.2.2, SciPy 1.16.1), the capture environment. Item 3: Slurm `edr1-al9_short_serial` (scripts only) |
| Versions | hep-research 0.74.0 plus this branch; `CORE_VERSION` unchanged (proposal: patch bump 2.0.0 -> 2.0.1 at merge, a checker verdict changes); contracts unchanged; g4sim not run |
| Approvals | A66 (recorded by the lead, 5b22f1899): the rules, the severity, no Part B edit, and the gate scope (A45 reading for items 2 and 4; phase-4 `generic_layer` as A49/A53; phase-3 part E as A59/A61; each Slurm submission approved by the user) |
| Evidence folder | `$WORK/out/H-SIMCAL-EDGES/2/` (`gates/`, `slurm/`) |
| Date | 2026-12-04 |

## Gates and thresholds (card "Thresholds and test designs")

| # | Threshold as registered | Observed | Verdict | Evidence |
| --- | --- | --- | --- | --- |
| T1 | `prior_gates_static` unchanged from the 06f990ebb base; no protected file changed by this task | head: the 5 protected harness files of the 0.70.0 rename are flagged, as at 06f990ebb. Registry phase-0..4 entries are 70 = 70, none differing. `test_simcal_phase5_gates` (the A38 form) passes | fail by rule as at base; **unchanged from base (A45 reading, A66)** | `gates/items24-head.json`, `gates/items24-base.json` |
| T2 | rows identical to the item at 06f990ebb, capture environment | 28 differing cases, as at base (the 23 old-id cases refused since 0.74.0 and the 5 inherited `p5base_*` cases). Every field of the item, rows included, equals the base's | fail by rule as at base; **unchanged from base (A45 reading, A66)** | `gates/items24-head.json`, `gates/items24-base.json` (base run on a full extract of 06f990ebb) |
| T5 | new tests pass, fail at the parent; exhaustive classes 0 mismatches; no finding on the binding examples; earlier classes still pass with their counts; mutants killed | 6 new tests fail at 196224a18 by assertion (62 and 186 references unflagged in the two exhaustive classes) and pass at 11e0241ac. `ExhaustiveIntoNode5` and `ExhaustiveUnboundEndpoint`: 2,312 references each, 0 mismatches. The 8 binding examples get neither new finding (`test_a66_shipped_binding_examples_unchanged`, passing at the parent too). `ExhaustiveQ1`-`Q3` and `ExhaustiveIntoSensor` pass unchanged. Mutants: 17 of 17 killed | pass | `gates/parent-196224a18.log`, `gates/tests-at-fix.log`, `gates/mutants.log`, `gates/mutants.py` |
| T7 | common checks; simcal modules; scifix; contracts | `run_all_checks.py --part static --no-cli` at 34307c7e1: 29 checks pass, 2 skipped with `--no-cli`, and `naming` fails (one new finding: a test variable named `new`, renamed in ab23f360e; `check_naming.py --base origin/main` rerun at ab23f360e, `pass`, no new finding: `check_naming-2.log`). `reference_inventory.py --check` pass (regenerated in ddb7bc355). `scifix_advisories.py check` passed (60 advisories). `tests.tools.test_scifix_*` 57 tests OK. `tests.contracts` 2268 tests OK (10 skipped). The 49 simcal modules: 849 tests OK (10 skipped) | pass | `gates/run_all_checks-static.log`, `gates/check_naming.log`, `gates/check_naming-2.log`, `gates/reference_inventory.log`, `gates/scifix.log`, `gates/contracts.log`, `gates/simcal-tests.log` |
| T8 | `prior_gates_rerun`: each earlier item passes by its rule at the frozen commit (Slurm); phase-4 `generic_layer` as A49/A53; phase-3 part E as A59/A61 | dispatched at the frozen commit, not submitted: arrays p0 (69 tasks), misc (6, at `--mem=64000M`), p2g1 (33), p3 (124 + 10); phase 4 and the merge on the login host (`login.sh`) | **pending (E7.3)** | `$WORK/out/H-SIMCAL-EDGES/2/slurm/` (`dispatch.json`, `submit.sh`, `login.sh`) |

## This task's tests

| Test | Kind | Result |
| --- | --- | --- |
| `test_simcal_chain_rule_oracle.py::ExhaustiveIntoNode5::test_every_injection_into_5e_or_5r_off_the_hand_offs_is_refused` | exhaustive oracle, 2,312 references (31 refused per document pair set) | 0 mismatches |
| `test_simcal_chain_rule_oracle.py::ExhaustiveUnboundEndpoint::test_every_injection_with_an_endpoint_of_no_table1_row_is_refused` | exhaustive oracle, 2,312 references (93 refused) | 0 mismatches |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_injection_into_node5_only_on_the_hand_offs` | negative (0, 1, 2, 3, 4a, 5e, 5r, 6-7 -> 5e; 0, 1, 2, 3, 4a, 4b, 5r, 6-7 -> 5r; also under the PDE split) and positive controls (4b -> 5e, 5e -> 5r get no injection finding) | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_tracker_test_pulse_stays_legal` | the tracker example: preamp -> electronics and electronics -> hits legal; sharing -> electronics refused | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_unbound_endpoint_is_refused` | negative (no entry as source, target and both; no table1; table1 "9"; an observation node) and a bound control | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_rich_sensor_binding_removed_is_refused` | review V-H-SIMCAL-4B round 2 N3: the RICH example, sensor entry removed, radiator -> sensor; controls (as shipped, and with the sensor bound) | caught; pass |
| `test_simcal_g4sim_binding.py::Refusals::test_a66_shipped_binding_examples_unchanged` | control: no binding example gets either finding | pass (also at the parent) |
| Mutants M1-M17 (`gates/mutants.log`) | revert; Q1 removed; Q2 removed; 4b -> 5r, 5e -> 5e, 5r -> 5r, 6-7, 5r -> 5e exempt; rows 0-2 only; unbound source into node 5 exempt; only without the PDE split; 4b -> 5e refused; unbound target exempt; unbound source exempt; table1 "9" bound; entry without table1 bound; observation endpoint exempt | 17 of 17 killed (M10 by the exhaustive class alone; M17 by the behavioural test alone, since the oracle domain has stage nodes only) |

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

Pending: the lead's fresh-context reviewer, after T8.

## Open items

- T8: submit `$WORK/out/H-SIMCAL-EDGES/2/slurm/submit.sh` (each submission approved by the user), then `login.sh`;
  record the merge here.
- The fresh review (E4.10).
