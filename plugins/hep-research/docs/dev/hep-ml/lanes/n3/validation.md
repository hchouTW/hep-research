## MODEL-COMPARISON-TEST-SAMPLE (2026-12-28, E6): the finite test sample in compare_model_runs.py

| Evidence test (file::Class::method) | Oracle kind | Parent commit result | Fix commit result | Skipped? | Environment |
|---|---|---|---|---|---|
| tests/skills/hep_ml/test_compare_model_runs_test_sample.py::SeedScoresOracle::test_equal_models_on_every_test_sample_of_a_finite_population | exhaustive | fail (assertion; 366 of 400 samples) | pass | no | E6 |
| tests/skills/hep_ml/test_compare_model_runs_test_sample.py::SeedScoresOracle::test_no_claim_where_the_scipy_bootstrap_over_events_contains_zero | independent-implementation | fail (assertion; 8 of 8 samples) | pass | no | E6 |
| tests/skills/hep_ml/test_compare_model_runs_test_sample.py::SeedScoresText::test_the_text_names_the_seeds_and_this_test_sample | behavioral | fail (assertion) | pass | no | E6 |
| tests/skills/hep_ml/test_compare_model_runs_test_sample.py::SeedScoresText::test_not_supported_and_the_numbers_stay | behavioral | pass | pass | no | E6 |

Eleven mutants of the script are killed, the revert of the verdict text among them.

Toy study, per-event scores, 5% nominal, 2,000 events, 1,000 resamples, 400 toys per row, base seed 20261228 (standard errors in ratio test sample / seeds):

| Case | ratio 3 | ratio 1 | ratio 0.3 | Limit |
|---|---|---|---|---|
| 3 seeds | 6.3% | 5.5% | 7.5% | 12% |
| 5 seeds | 6.3% | 6.0% | 4.8% | 9% |
| 10 seeds | 4.5% | 6.8% | 5.0% | 9% |

With 40 groups that share an offset (5 seeds, ratio 3): 4.8%; with 10% of the events of weight -1 as well: 5.5%; the same toys without
the group column: 31.8% (control). With 20 signal events in 2,000: 4.3%. A true AUC difference of 0.03 at 20,000 events was found in
100 of 100 toys. Two equal models with 5 seeds and 2,000 events, through the command line: 3 of 60 called different (before: 57 of 60).
Synthetic events only.

Few seeds, reported only (2,000 toys per case, base seed 20261229, 500 resamples), largest rate over the ratios 3, 1, 0.5, 0.3 and 0.15: 2 paired
seeds 12.9%, 3 paired seeds 7.8%, both at ratio 0.3; 2 against 10 unpaired seeds 10.7% at ratio 0.15. The interval is too narrow
there, which the help and the page state; with 2 seeds the output says it too.
