Validation rows (test | oracle kind | parent | fix | skipped | environment), one section per entry:

## BDT-WEIGHT-SCALE (2026-12-28, E6): sci-fix, train_bdt.py, training weights

Parent `23a1889b5`, fix `bbe5c2340`. SYNTHETIC data only.

| Evidence test (file::Class::method) | Oracle kind | Parent commit result | Fix commit result | Skipped? | Environment |
|---|---|---|---|---|---|
| `tests/skills/hep_ml/test_train_bdt.py::SklearnBackend::test_small_weights_reach_the_analytic_auc` | analytic | fail (AssertionError: 0.4973998200121411 != 0.7952066379396372 within 0.015 delta (0.2978068179274961 difference)) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::SklearnBackend::test_small_weights_agree_with_scikit_learn_called_directly` | independent-implementation | fail (AssertionError: 0.4973998200121411 != 0.7922786837981513 within 0.01 delta (0.29487886378601014 difference)) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::SklearnBackend::test_a_constant_factor_on_the_weights_changes_nothing` | invariant or behavioral | fail (AssertionError: {'learning_rate': 0.1, 'max_depth': 2, 'n_estimators': 40} != {'learning_rate': 0.1, 'max_dept) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::SklearnBackend::test_constant_features_fail_and_leave_no_summary` | invariant or behavioral | fail (AssertionError: Tuples differ: (0, 'ok') != (1, 'failed')) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::SklearnBackend::test_a_fold_smaller_than_the_leaf_size_fails` | invariant or behavioral | fail (AssertionError: Tuples differ: (0, 'ok') != (1, 'failed')) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::XgboostBackend::test_small_weights_reach_the_analytic_auc` | analytic | fail (AssertionError: 0.49739982001217686 != 0.7952066379396372 within 0.015 delta (0.29780681792746033 difference)) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::XgboostBackend::test_small_weights_agree_with_scikit_learn_called_directly` | independent-implementation | fail (AssertionError: 0.49739982001217686 != 0.7922786837981513 within 0.01 delta (0.2948788637859744 difference)) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::XgboostBackend::test_a_constant_factor_on_the_weights_changes_nothing` | invariant or behavioral | fail (AssertionError: 0.43244487047195435 not less than 1e-06) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::XgboostBackend::test_constant_features_fail_and_leave_no_summary` | invariant or behavioral | fail (AssertionError: Tuples differ: (0, 'ok') != (1, 'failed')) | pass | no | E6 |

- mutant (revert), training weights not divided by their mean: killed by 6 test(s)
- mutant (other), division by a plain mean, no rounding to float32: killed by 1 test(s)
- mutant (other), early-stopping weights without the class factors and the scale: killed by 2 test(s)
- mutant (other), a model without a split is accepted: killed by 2 test(s)
- mutant (other), run_summary.json of an earlier run is not removed: killed by 2 test(s)
- mutant (other), the mean includes the rows that --negative-weights drop leaves out: killed by 2 test(s)
- mutant (other), the warning uses the first instead of the selected grid point: killed by 1 test(s)

## BDT-ASIMOV-TIED-SCORES (2026-12-28, E6): sci-fix, train_bdt.py, objective asimov

Parent `bbe5c2340`, fix `fb2adb5cf`. SYNTHETIC data only.

| Evidence test (file::Class::method) | Oracle kind | Parent commit result | Fix commit result | Skipped? | Environment |
|---|---|---|---|---|---|
| `tests/skills/hep_ml/test_train_bdt.py::AsimovCut::test_every_small_sample_equals_the_brute_force_maximum` | exhaustive | fail (AssertionError: scores (0, 0, 0), labels (0, 1, 0): 0.8789702624320013 instead of 0.6578682608615393) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::AsimovCut::test_all_scores_tied_gives_the_closed_form` | analytic | fail (AssertionError: 405.24958756334877 != 87.9 within 0.005 delta (317.3495875633488 difference)) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::AsimovCut::test_permuted_rows_give_the_same_significance` | invariant or behavioral | fail (AssertionError: 37 != 1) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::AsimovSelection::test_the_row_order_does_not_change_the_selected_model` | invariant or behavioral | fail (AssertionError: {'learning_rate': 0.1, 'max_depth': 1, 'n_estimators': 3} != {'learning_rate': 0.1, 'max_depth) | pass | no | E6 |

- mutant (revert), a cut after every event in file order: killed by 4 test(s)
- mutant (other), the cut at the first instead of the last event of a tie: killed by 2 test(s)
- mutant (other), sums in file order within a tie: exact equality under permutation is lost: killed by 1 test(s)
- mutant (other), asimov_min_background_neff is not applied in the selection: killed by 1 test(s)

## BDT-EVENT-KEY-FORM (2026-12-28, E6): sci-fix, train_bdt.py, folds from event keys

Parent `fb2adb5cf`, fix `df4f87dd4`. SYNTHETIC data only.

| Evidence test (file::Class::method) | Oracle kind | Parent commit result | Fix commit result | Skipped? | Environment |
|---|---|---|---|---|---|
| `tests/skills/hep_ml/test_train_bdt.py::XgboostBackend::test_the_stored_form_of_the_keys_does_not_matter` | invariant or behavioral | fail (AssertionError: Items in the second set but not the first:) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::XgboostBackend::test_large_event_numbers_fill_every_fold` | invariant or behavioral | fail (AssertionError: 3 != 0 : {'status': 'incomplete', 'status_label': 'synthetic', 'inputs': {'data': '/tmp/hepml.) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::EventKeys::test_folds_around_two_to_the_53_are_exact` | exhaustive | fail (AssertionError: 1024 != 0 : events in a wrong fold) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::SklearnBackend::test_the_stored_form_of_the_keys_does_not_matter` | invariant or behavioral | fail (AssertionError: Items in the second set but not the first:) | pass | no | E6 |
| `tests/skills/hep_ml/test_train_bdt.py::SklearnBackend::test_large_event_numbers_fill_every_fold` | invariant or behavioral | fail (AssertionError: 3 != 0 : {'status': 'incomplete', 'status_label': 'synthetic', 'inputs': {'data': '/tmp/hepml.) | pass | no | E6 |

- mutant (revert), integers parsed through float: killed by 3 test(s)
- mutant (other), keys hashed as written: killed by 2 test(s)
