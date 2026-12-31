- sci-fix DOMAIN-SHIFT-CORRELATION-BLIND (S2, advisory SFA-2026-NEXT; affected since 0.14.0): `domain_shift_report.py` sees a change of the
  correlation between features. The logistic fit has the products of feature pairs, and its AUC is tested on the held-out half of the groups.
  **Changed results**: samples that differ in correlations only are a shift now; `classifier_test` holds the AUC of the test half, and its p-value
  has a valid null. The feature distances and the classifier test get half of `--alpha` each. `shift_detected` is `null` (exit 3,
  `domain_shift.status: not-checked`) when a test could not run and none rejects; `not_run` names it. `--folds` has no effect any more. New:
  `--classifier bdt`, `--pairs`, `pair_drivers`, `critical_auc`, `blind_to`, `groups`, `limits`.
- sci-fix DOMAIN-SHIFT-GROUPS-AS-ROWS (S2, advisory SFA-2026-NEXT+1; affected since 0.14.0): with a group column the p-values of
  `domain_shift_report.py` come from a bootstrap of whole groups. **Changed results**: `ks.p`, `binned_chi2.p`, the per-period `ks_p`, `drivers` and
  the verdict on grouped data; before, samples of one population in 20 runs were called shifted in 25 of 60 cases at 5% nominal, now in 2 of 60.
  The error rate holds for groups of unequal size too. Every sample, grouped or not, and every period needs 8
  effective units (1 / sum of the squared weight shares of its groups or rows), the p-value is never below that of independent rows, and a test that
  cannot reject, with a critical value of 1 or more or too few degrees of freedom to find a shift of 1 sigma, counts as not run: with 20 runs, one of
  them with 20% or more of the rows, `false` is no longer reported. **Loss of power**: with 8 equal runs a shift of 0.5 sigma is found in 51% of the
  cases; with 20 runs of which one holds 20% to 30%, a shift of 1 sigma is found in 54% to 62% and is `null` otherwise. New:
  `--reference-group-column`, `--target-group-column`, `--resamples`, `ks.critical_d`, `not_run.detail`, `remark` beside `--outcome no-shift` with
  an open verdict. Without groups the distances are unchanged, and their p-values from 8 effective rows on; below, for example
  3,000 events of which one holds 60% of the weight, the p-values and the verdict are `null` now.
  **Features with few distinct values** (flags, counts, many zeros) are tested with a reference that is right for ties, with and without groups: a flag
  in 1% against 4% of 2,000 rows per sample is a shift in 100 of 100 cases, before in 29. Without groups `ks.p` stays and the new `ks.p_ties` decides, so the
  verdict can change to `shift`. New: `few_values`, which says what change of a fraction would have been found, `row_draws`, `n_eff_train_rows_per_sample`;
  a period whose rows all have weight zero gives `null` instead of the invalid `NaN`.
  **Not covered**: a value with large weights that a weighted sample does not contain, beside an unweighted one, such as weighted simulation beside data in
  runs. The report says `shift` each time the value is missing: false alarms in 3% to 83% of the comparisons for rows that weigh 5 to 200 times the others; with
  runs the earlier version gave 2% to 4%. The new `remark` names the values, because a real loss looks the same. With both samples weighted alike and
  weights of 50 to 100 the rate is 10% to 14%, without a remark. `ks.decided_by` names the p-value that decided.
