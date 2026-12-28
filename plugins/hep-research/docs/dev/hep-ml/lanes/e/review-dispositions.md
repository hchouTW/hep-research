# Answers to review 1 of lane E

| Finding | Answer | Test |
| --- | --- | --- |
| M1 | Fixed: a collision is (sample, group); `groups_span_samples` for collisions with rows in several samples | `test_groups_of_two_samples` (both cases against a bootstrap, and each wrong declaration fails), `test_group_across_samples` |
| M2 | Fixed: `code4p` on a grid up to 5, each source alone and all at one common size with the worst signs; the page says what is not checked and gives the route for a source that moves signal and background | `ZeroContentTests` (the three examples of the review, against a pyhf scan), `SharedSourceRouteTests` |
| m1 | Recorded in `follow-ups.md`, `state.yaml` and the ACC evidence | - |
| m2 | Refused | `test_varied_bin_with_nothing_expected` |
| m3 | Everything but simulation, or null without a region and without the label observed, is refused | `test_input_files` |
| m4 | The message names the remedy | `test_input_files` |
| m5 | Refused with the remedy, also with lists of files | `test_changed_label_in_several_files` |
| m6 | A change below 1e-12 of the weight is none; stated in the help | `test_rounding_is_no_change` |
| m7 | Text on normalization and interpolation; `same_direction` in the summary and a warning | `test_same_direction` |
| m8 | Text changed | - |
| m9 | `template_set_problems` changed in a commit of its own | `test_absent_and_null_fallback` |
| m10 | Another fold of a matched id is refused | `test_input_files` |
| Wrong declarations | The warning names the kept columns that differ for equal ids; few common ids are reported | `test_warning_names_the_evidence`, `test_warns_about_few_common_ids` |
| Domain flags (from the review of C1) | `training_domain`: flagged, not flagged and not checked selected events per sample | `test_training_domain` |
