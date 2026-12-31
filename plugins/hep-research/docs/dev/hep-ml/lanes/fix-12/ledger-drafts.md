# Drafts of ledger entries (not signed, no advisory numbers)

Every evidence test failed by assertion with the released code (95c88718d) and passes now. SYNTHETIC data only.

## SEED-DETECTABLE-EFFECT-LEVEL: S1 suggested, C3 D3
- Title: the detectable effect of `compare_model_runs.py` for scores per seed was that of a 95% interval at every `--level`; it belongs to the chosen level now.
- Affected: 0.3.0 to 0.101.0, only with a level other than 0.95 and scores per seed. Too small above 0.95 (factor 2.2 at 0.99 and 7 at 0.999 for 3 seeds, 1.2 and 1.5 for 20), too large below (2.0 at 0.8 for 3 seeds, 1.3 for 20).
- Not affected: the interval, the verdict, the default level, scores per event.
- How to recognize: "(5% two-sided, 80% power)" beside another level.
- Remedy: repeat the comparison, or read the effect as that of 95%.
- Fix: 0deb04584, parent 30cef29df. Tests in `test_audit_small_corrections.py::SmallSeedComparisonTests`:
  - independent implementation (third party): `test_detectable_effect_against_the_noncentral_t_distribution`, `scipy.stats.nct`;
  - analytic: `test_detectable_effect_far_out_against_the_closed_form`, quantiles of chi-square with 1 and 2 degrees of freedom;
  - toys: `test_detectable_effect_is_seen_with_80_percent_at_every_level`. Pass on the parent too (they guard what must stay): `..._of_the_default_level_is_that_of_the_table`, `..._grows_with_the_level_and_with_the_spread`.
- Mutants: revert, the normal distribution for few seeds, Student's interval from 10 seeds on, 70% instead of 80%.

## SEED-SCORES-EQUAL-UP-TO-ROUNDING: S2 suggested, C2 D3
- Title: scores per seed that differ in the last digit only gave an interval without width beside zero, so "the variant is better".
- Affected: 0.3.0 to 0.101.0, when all seeds have the same rounding difference, such as 0.3 and 0.1 + 0.2.
- Test: `test_scores_equal_up_to_rounding_are_equal` (analytic: the numbers are equal as decimals). Mutants: revert, a limit of 1e-6. Fix 0deb04584.

## CONSTANT-COLUMN-LAST-DIGIT: S1 suggested, C2 D3
- Title: whether a column is constant was decided by "standard deviation above 0", which depends on the last digit of the constant. Now by the largest and the smallest value.
- Affected: `set_classifier.py`, 0.6.17 to 0.101.0 (its folder had another name first), S1; `omnifold_train.py` with a network, S1, `train_classifier.py --protected-column`, `waveform_regressor.py`,
  `score_systematics.py`, `correct_inputs.py`, S2, all in 0.101.0 only.
- Trigger: a feature that is constant in the training and has another value later; a constant protected column or waveform; equal scores of all matched events.
- Remedy: look for constant columns; standardise and train again. Nothing to do when every feature varies.
- Tests: `test_table_reader.py::ConstantColumns` (new function, no parent record) and, with parent records, `test_a_constant_feature_is_not_scaled` in `test_set_classifier.py` and `test_omnifold_train.py`,
  `test_a_constant_protected_column_is_refused_whatever_its_last_digit`, `test_constant_waveforms_are_refused_whatever_their_last_digit`, `test_equal_scores_have_no_correlation`,
  `test_a_constant_condition_has_one_scale_whatever_its_last_digit`.
- Gap: one kind of oracle (analytic: equal numbers have the spread 0), and S1 asks for C3. Fix 002f9b50c.

## CALIBRATION-ROUNDING-IS-A-CHANGE: S2 suggested, C2 D3
- Title: the paired test of `calibration.py` took a change of all log-odds by rounding for a gain or a loss.
- Affected: 0.101.0. Seen for the function only, not in a run of the script. A maintainer may prefer a line in the CHANGELOG without an entry.
- Test: `test_calibration.py::RoundingIsNoChange`. Mutants: revert, a limit of 1. Fix 3a4d02f8a.
