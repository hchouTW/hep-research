# Conditions of every test, path by path (review rounds 3 and 4)

Functions are those of `skills/hep-ml/scripts/domain_shift_report.py`. Tests are in `tests/skills/hep_ml/test_domain_shift_verdict.py`;
"units" is `test_every_sample_needs_eight_effective_units`, which runs all four combinations of rows and runs, with the heavy unit in the reference,
the target or neither, and with periods. "study" is `toy-study.json`, "tied" is `tied-study.json`.

Paths: **R** row-level p-value (no group column in either sample), **B** group bootstrap (both samples grouped), **M** group bootstrap with one sample
of single rows, either way round, **C** classifier. Weights change the path only inside B and M: there single rows are drawn as multinomial counts
(unit weights) or normal sums (other weights); groups are drawn the same way with and without weights.

| Condition | R, unit weights | R, weighted | B, unit or weighted | M, rows of unit weight | M, rows weighted | C, all paths |
| --- | --- | --- | --- | --- | --- | --- |
| At least 8 effective units in every sample | `_shortages` in `_set_p_values`; `test_critical_distance_of_rows` | the same line; units; study "heavy ... beside unit rows" | the same line; units, `test_few_groups_give_no_p_value`; study "unequal", "inside runs of both" | the same line; units | the same line (R3-1); units, `test_false_alarms_with_few_dominating_rows`; study "heavy ... beside runs" | `_shortages` in `split_test`; units, `test_reasons_for_not_running` |
| The same for a period | `_shortage` in `_set_p_values`; `test_period_of_few_rows_reports_the_distance_only` | the same; units | the same; `test_period_with_few_groups_reports_the_distance_only` | the same; units | the same; units | no periods |
| Degrees of freedom | not needed: the variance under the null is F(1 - F) sum w^2, nothing is estimated | the same | minimum in `_shortage`; `test_distances_need_three_degrees_of_freedom` | for the grouped sample as in B; the rows as in R | the rows have no minimum (explained below); study "heavy 20%, 30%" | Welch-Satterthwaite number with groups or rows as units; `test_does_not_run_without_the_power_to_reject` |
| Critical value below 1 | `blind` in `compare_samples`; `test_critical_distance_of_rows` | the same line | the same line; `test_unreachable_critical_distance_gives_no_verdict` | the same line | the same line | end of `split_test`; `test_does_not_run_without_the_power_to_reject` |
| Normal approximation | continuous: Kolmogorov distribution with the small-sample factor; study "n1-size". Ties: `row_level_test`, multinomial from the pooled fractions, decides through `p_ties`; `test_change_of_a_flag_in_single_rows_is_found`; tied | the same with effective rows; ties: `cell_spread`; `test_false_alarms_with_a_heavy_row_in_a_tail`; study "heavy", tied | t factor per draw in `_Resampler`; `test_p_value_agrees_with_the_t_test_of_the_runs`, enumeration test; study "n2-size", 8 runs | multinomial counts, no approximation; study "n2-size" | normal sums; `test_resampled_spread_of_ungrouped_rows`; study "heavy" | Student's t in `auc_test`, `rank_sum_test`; `test_statistic_equals_the_brunner_munzel_test`, `test_rank_sum_test_equals_scipy`; study "heavy", "rare value" |
| Zero or too small spread | the variance does not come from the sample | the same | the p-value is the larger one of the bootstrap and of `row_level_test`; `test_reported_p_value_is_the_larger_one`, `test_change_of_a_rare_value_in_runs_is_found`; study "rare value", tied | the same; `test_false_alarms_with_a_rare_value`; study "rare value", tied | the same, `cell_spread` for the weights; tied "heavy flag" | no spread in `auc_test`, then `rank_sum_test`; `test_missing_rare_value_is_no_shift`, `test_perfect_separation_and_constant_scores`; study "rare value" |
| Weights that depend on the feature | - | ties: `cell_spread`; continuous: effective rows only | in the group sums; row level: `cell_spread` | - | in the normal sums; row level: `cell_spread`; `test_row_level_test_with_weights_that_depend_on_the_feature` | in the group sums; row level: `cell_spread` in `rank_sum_test`; `test_rank_sum_test_with_weights_that_depend_on_the_score` |
| What could have been found | `critical_d`; for at most 20 values `few_values`; `test_few_values_say_what_could_be_found` | the same | the same, the larger critical distance of the two tests | the same | the same | `critical_auc`, the larger one of the two tests |
| Enough training rows | - | - | - | - | - | `lacking` in `split_test`, effective rows in each sample alone, named in `reason_detail`; `test_reasons_for_not_running` |

Explained, not closed by code:

- **No minimum of degrees of freedom for weighted single rows (R, M).** The spread of single rows follows from the weights and F, not from a few group means.
  One row can hold 35% at 8 effective rows. The study cases with one row of 20% and 30% of the weight test this.
- **A rare condition shared by whole runs, beside a sample without runs (M).** If it occurs in a few percent of the runs and none of the runs taken has
  it, the runs do not show their true spread, and rows without a group column cannot show it either. No condition on the numbers detects this; the page says so.
  With runs in both samples the other sample shows the spread.
- **binned chi2.** It gets no p-value below 8 effective units like the KS distance, but no other condition: it is descriptive and not part of the verdict.
  The page says that it does not hold for weights that differ between bins.
- **pair_drivers, Wasserstein-1.** Descriptive, without p-value.
- **Negative weights** are refused (exit 2); rows of weight 0 are dropped before every count (`_checked_sample`).
- **Validity of `row_level_test`.** Under the null both samples have one distribution and rows are independent; groups only add to this spread. The cell fractions are estimated
  from both samples with their effective rows. Equal weights: exact for ties up to that error. Other weights: Poisson counts with the mean and variance of each cell, to first order in
  the total. More than 256 distinct values are merged into cells of equal content, which lowers the critical distance by about 2%.
- **A value with large weights that only an unweighted other sample shows.** The weighted sample does not contain it and the other one does not carry the weights, so nothing in the data
  tells its true spread. The page says so; tied, "heavy flag" beside unit rows, gives the rate.
- **Period without groups, ties.** The per-period p-value stays the asymptotic one of the released script. It is not part of the verdict; the page says so.
- **The same, marked since round 5.** `absent_values` finds stretches where a sample with unequal weights has no row although rows of equal weight would, and names them when the distance is not
  above `critical_d` without them; `test_missing_heavy_value_is_marked`, `test_ordinary_shifts_are_not_marked`. In `absent-value.json` every `true` with the value missing beside an unweighted sample
  has the remark, and five real shifts have it in 0% to 2.5%. No remark when both samples are weighted alike: the alarm there comes mostly from the classifier test.
