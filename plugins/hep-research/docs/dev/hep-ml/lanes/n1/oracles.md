# Oracles of lane N1

| Fix | Test (in `tests/skills/hep_ml/test_domain_shift_verdict.py`) | Kind | Basis | `expected_from` | Parent |
| --- | --- | --- | --- | --- | --- |
| N1 | `CorrelationChangeOracle::test_auc_agrees_with_the_likelihood_ratio` | independent-implementation | third-party (SciPy `multivariate_normal`, `mannwhitneyu`) | third-party-definition | fails by assertion |
| N1, supporting | `SplitTest::test_statistic_equals_the_brunner_munzel_test` | independent-implementation | third-party (SciPy `brunnermunzel`) | third-party-definition | new function, does not count |
| N2 | `GroupedDataOracle::test_p_value_agrees_with_the_enumeration_of_all_resamples` | exhaustive | exhaustive | exhaustive | fails by assertion |
| N2 | `GroupedDataOracle::test_p_value_agrees_with_the_t_test_of_the_runs` | independent-implementation | third-party (SciPy `ttest_ind`) | third-party-definition | fails by assertion |
| N1, round 1 | `SplitTest::test_standard_error_leaves_out_one_group_at_a_time` | independent-implementation | third-party (SciPy `mannwhitneyu` with explicit deletion) | third-party-definition | new function; fails by assertion on f24d1eeb1 |
| N2, round 1 | `GroupedDataOracle::test_false_alarms_with_one_large_run` | invariant | - | general-result | fails by assertion, also on f24d1eeb1 |
| N2, supporting | `GroupedDataOracle::test_false_alarms_of_one_population_in_runs` | invariant | - | general-result | fails by assertion |
| N2, round 2 | `GroupedDataOracle::test_no_shift_is_not_reported_without_the_power_to_see_one` | invariant | - | general-result | passes on the parent (its row-level p-values reject everything); fails by assertion on ea011b4d6 |
| N1 and N2, round 2 | `SplitTest::test_smallest_degrees_of_freedom`, `Verdict::test_critical_distance_of_rows` | independent-implementation | third-party (SciPy `nct`, `kstwobign`) | third-party-definition | new function and key |
| N2, round 3 | `GroupedDataOracle::test_false_alarms_with_few_dominating_rows`, `::test_false_alarms_with_a_rare_value` | invariant | - | general-result | error on the parent (new options); fail by assertion on c674a00d4 |
| N1, round 3 | `SplitTest::test_rank_sum_test_equals_scipy` | independent-implementation | third-party (SciPy `mannwhitneyu`) | third-party-definition | new function |
| N2, round 4 | `GroupedDataOracle::test_change_of_a_rare_value_in_runs_is_found` | invariant | - | general-result | fails by assertion, also on 8687bb2a4 |
| N2, round 4 | `GroupedData::test_row_level_test_of_a_flag_agrees_with_the_binomials` | exhaustive | third-party (SciPy `binom`) | exhaustive | new function |
| N1 and N2, round 4 | `GroupedData::test_row_level_test_with_weights_that_depend_on_the_feature`, `SplitTest::test_rank_sum_test_with_weights_that_depend_on_the_score` | analytic | variance of a weighted fraction and of the AUC | analytic | new functions |
| N2, round 5 | `GroupedDataOracle::test_change_of_a_flag_in_single_rows_is_found` | invariant | - | general-result | fails by assertion on the released script |
