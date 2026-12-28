# The list of small repairs, item by item

"Test" names the test that fails on the parent and with the broken variant of `studies/broken_variants.py`.

| Item | Answer |
| --- | --- |
| C1 review 4, minor 1 (required): statement for group names alone | Done, with the wording of the review, on stderr, in `not_checked` and on the page. Test `test_group_names_alone`. It is printed whenever `compared_by` is `["group"]`, so also for data scored with a run trained on simulation |
| C1 review 4, minor 2 (required): time stamps as event keys and ids | Done. Test `test_time_stamps_as_names_of_events`; the refusals for real rounding stay, test `test_names_of_events_with_rounding_noise_are_still_refused`. Not covered: noise wider than 0.001 of the smallest step in a column that also holds other numbers; the page says so |
| B2 review 1, minor 4: manifest of the user overwritten | Done: refused, exit 2, also through symbolic and hard links. Test `test_the_manifest_of_the_user_is_never_replaced` |
| B2, minor 2: noise in the comparison of the policies | Done, one sentence on the page |
| B2, minor 3: refusal for an unused validation part | Done. Test `test_an_unused_validation_part_does_not_end_the_run` |
| B2, minor 5: three variants without a test | Done: `test_a_small_negative_rest_is_not_taken_for_rounding`, `test_an_unused_validation_part_does_not_end_the_run`, and path and SHA-256 of the manifest in the existing test of the summary |
| B2, minor 6: fields in I2 and the changelog | Done in the changelog; I2 had them already |
| B2, minor 1 | Not done here: file of lane B1 |
| O2 review 2, finding 1: `verified` with ids that have no group | Done. Test `test_ids_without_a_group_are_not_called_verified` |
| O2 review 2, finding 2: case rule of the record | Done in the tool, so the trainers need no option. Test `test_the_case_rule_of_the_record_holds_for_the_leakage_check` |
| O2 review 2, finding 3: warning for a temporal manifest | Done. Test `test_temporal_boundaries_hold` |
| Ids named by the event key in the real chain | Done. Tests `test_a_changed_run_number_is_noticed_by_the_event` and `test_no_training_event_is_scored_by_a_model_that_saw_it` |
| C1 tests: workaround `without_counts` | Nothing to do: it is no longer in the tree |
| `id_column` of I2 instead of a guess | Already in lane C1; used here also for events without a group |
| O1 review 3, minor 1: `class-only` counts groups | Done. Test `test_flags_of_whole_runs_are_judged_by_the_number_of_runs` |
| O1 review 3, minor 2: "Not covered" | Done on the page and in the help |
| O1 review 3, minor 3: one line on stderr | Done. Test `test_command_line`, which had asked for an empty stderr |
| O1 review 3, minor 4: rows without a split | Done. Test `test_split_manifest` |
| S2 review 2: unknown lane names in `example_tests.py` | Done, exit 1 with the list of names |
| S2 review 2: state table in `bdt_inputs.py` | Not done: file of lane F2, noted for JN-7 |
| Recommend an `id` in the training configuration | Done on the page; the help of `train_bdt.py` belongs to lane F2, noted for JN-7 |
| `test_inference_set_models.py`: version of D2 | Nothing to do: the base has it |
| Events without a group in `apply_bdt.py`, and the message "Expecting value" | Done. Class `NullGroupTests` and `test_join_bdt_chain_formats.py` |
| Expected flagged fraction beside `domain.full_model` | Done as `domain_check.models`. Test `test_expected_fraction_of_flags` |
