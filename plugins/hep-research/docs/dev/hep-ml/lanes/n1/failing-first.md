# Failures recorded before the fixes

| Test | Tree | Result | Output |
| --- | --- | --- | --- |
| `CorrelationChangeOracle::test_auc_agrees_with_the_likelihood_ratio` | parent 33407bfa9 (test file copied in) | fail by assertion: AUC 0.501 against 0.635 and 0.501 against 0.759 | `parent-n1.txt` |
| `CorrelationChangeOracle::test_change_of_correlation_is_a_shift` | the same | fail by assertion: `shift_detected` false | `parent-n1.txt` |
| `GroupedDataOracle::test_p_value_agrees_with_the_enumeration_of_all_resamples` | commit of N1, b4d2a2920 | fail by assertion: 0.948 against 0.703, 0.0001 against 0.117 | `earlier-versions-round1.txt` |
| `GroupedDataOracle::test_false_alarms_of_one_population_in_runs` | the same | fail by assertion: 19 of 40 (limit 8) | the same |
| `GroupedDataOracle::test_p_value_agrees_with_the_t_test_of_the_runs` | the same | fail by assertion: 0.270 against 0.457 | the same |
| `GroupedDataOracle::test_false_alarms_with_one_large_run` | the same | fail by assertion: 99 of 100 (limit 17) | the same |

Review round 1, unequal groups, on the reviewed head f24d1eeb1 (`earlier-versions-round1.txt`):

| Test | Result |
| --- | --- |
| `GroupedDataOracle::test_false_alarms_with_one_large_run` | fail by assertion: 44 of 100 (limit 17) |
| `SplitTest::test_standard_error_leaves_out_one_group_at_a_time` | fail by assertion: 0.141 against 0.223 |
| `GroupedDataOracle::test_p_value_agrees_with_the_enumeration_of_all_resamples` | fail by assertion: 0.659 against 0.703, 0.049 against 0.117. The expected value belongs to the new definition of the bootstrap, so this shows the change, not an error of the old enumeration |
| `GroupedDataOracle::test_p_value_agrees_with_the_t_test_of_the_runs` | passes: equal runs were right to 0.02 before |

`parent-n2.txt` is the output of the first version of the N2 tests (eight groups, plain ratio bootstrap); it is kept as history.
The new tests were written together with the change and then run on the older trees; they were not run before the change was written.
The other tests use functions, options or keys that are new; for them broken variants of the script were run (`mutants.txt`).

Review round 2, tests without power, on the reviewed head ea011b4d6 (`earlier-versions-round2.txt`):

| Test | Result |
| --- | --- |
| `GroupedDataOracle::test_no_shift_is_not_reported_without_the_power_to_see_one` | fail by assertion: at 10 sigma and 25% and 30% the distance test neither rejects nor is listed as not run; at 1 sigma and 30% "no shift" in 18 of 40 (limit 5) |

The other four oracle tests of the class pass there. On the ledger parent b4d2a2920 this test passes, because the row-level p-values reject almost
everything; the ledger draft records it as `pass`. It guards a defect that only the first two versions of this branch had.

Review round 3 and its sweep, on the reviewed head c674a00d4 (`earlier-versions-round3.txt`):

| Test | Result |
| --- | --- |
| `GroupedDataOracle::test_false_alarms_with_few_dominating_rows` | fail by assertion: 23 of 40 with the heavy row in the reference, 28 of 40 in the target (limit 8) |
| `GroupedDataOracle::test_false_alarms_with_a_rare_value` | fail by assertion: 18 of 40 (limit 8) |

The other five oracle tests of the class pass there. On the ledger parent b4d2a2920 both end in an error, because the options `--target-group-column` and
`--reference-group-column` do not exist; the ledger draft records `error`, and the discrimination rests on the other tests.

Review round 4, features with ties, on the reviewed head 8687bb2a4 (`earlier-versions-round4.txt`):

| Test | Result |
| --- | --- |
| `GroupedDataOracle::test_change_of_a_rare_value_in_runs_is_found` (R4-1) | fail by assertion: 3 of 12 found (at least 9); the same on the ledger parent b4d2a2920; passes on c674a00d4 |
| `test_change_of_a_flag_in_single_rows_is_found` (then in `Verdict`) | fail by assertion: 0 of 12 found by the distance (at least 11) |
| `Verdict::test_critical_distance_of_rows` (R4-3, one reason word) | fail by assertion |
| `Verdict::test_no_decision_when_a_test_cannot_run` (R4-3, detail), `::test_period_of_weight_zero_has_no_distance` (R4-4), `::test_few_values_say_what_could_be_found` | error: no detail, NaN in the output, no such key |
| `GroupedData::test_false_alarms_with_a_heavy_row_in_a_tail` | passes there; fails by assertion on 8903872f5, the first version of round 4: 38 of 40 (limit 8) |

Two lines of tests from earlier rounds changed: the reason word without groups, and `not_run` of the classifier, which has a detail now. Nothing else in them changed.
The other new tests use functions that are new; broken variants of the script were run for them (`mutants.txt`).

Review round 5 (`earlier-versions-round5.txt`):

| Test | Result |
| --- | --- |
| `GroupedDataOracle::test_change_of_a_flag_in_single_rows_is_found` (R5-5; no groups) | fail by assertion on the released script, on the ledger parent b4d2a2920 and on 8687bb2a4: 0 of 12 found by the distance (at least 11) |
| `Verdict::test_missing_heavy_value_is_marked` (R5-1), `::test_few_values_without_a_test_say_nothing` (R5-3) | fail by assertion on 58b4c036f |
| `Verdict::test_loss_of_a_value_in_the_middle` (R5-3), `::test_absent_tail_of_a_continuous_feature_is_marked` (R5-1), `::test_asymptotic_p_value_stays_beside_the_one_for_ties` (R5-6) | error on 58b4c036f: new functions and field |
| `Verdict::test_ordinary_shifts_are_not_marked` (R5-1, the other direction) | passes there; catches the broken variant that marks shifts which stay without the absent values |

`Verdict::test_change_of_a_flag_in_single_rows_is_found` of round 4 was split: the number found moved to the Oracle class, the other assertions stay in `test_asymptotic_p_value_stays_beside_the_one_for_ties`.
