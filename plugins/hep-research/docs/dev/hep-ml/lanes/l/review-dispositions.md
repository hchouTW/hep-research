# Answers to review 1 of lane L (c5dee5e57: 1 critical, 2 major, 4 minor)

| Finding | Answer | Test, study |
| --- | --- | --- |
| L-1 | Fixed. Limits by layers of the weights of the whole cell: heavy events, or whole groups, that did not migrate count with the upper limit of what was not seen; below 10 effective entries no limits and `inconclusive` with the reason. The same function serves `clipped_fraction` and the changes of efficiency and rejection. Help and page name the condition and what is not covered (weights that the sample lacks) | class `UnequalWeights`; U5, U6 (cases of the review and own ones); 6 broken variants |
| L-2 | Fixed with a derivation in the card (part B). The bootstrap is gone. The interval is the hull over all pairs of cuts that six tests do not exclude, with the error divided between choice and limits; the rarer side of the target must hold 10 times the largest weight, otherwise `inconclusive`. It is conservative, and the page says so | `test_interval_is_the_hull_over_all_pairs`, `test_cuts_that_may_be_right`, `test_target_with_too_few_events_has_no_verdict`; U7 (models of the review, the edge case), U8 (held-out models), U9 (still of use) |
| L-3 | Fixed. `clipped_fraction` judges every event whose reference lies beyond the range by more than one step, whatever was stored; the report divides them in clipped, wrapped and other overflow, with a warning for the last two | `test_everything_beyond_the_range_is_judged` (S4) |
| L-4 | Fixed with L-2: the sentence on the half-error quantile is replaced by the derivation; the earlier versions stay in the card as a record | - |
| L-5 | Both counts are reported (`up_to_one_step_beyond`); the page says when to look | `test_coarse_format_and_events_up_to_one_step_beyond` (S5) |
| L-6 | Fixed: a cut at which nothing passes is no usable cut; `inconclusive` with the reason | `test_target_that_no_cut_reaches` (T2) |
| L-7 | Card and `state.yaml` say who raised the limit and why | - |

## Review 2 (d6efa4ee2: 4 minor), answered in unit FIX-4

| Finding | Answer | Test |
| --- | --- | --- |
| L2-1 | Fixed. The weights are divided by a power of 2 near the largest one after reading, so that every digit stays; reports with ordinary weights do not change | `test_unit_of_the_weights` |
| L2-2 | The page limits `inconclusive` to targets that no cut reaches, and says that a declared cut that only one model reaches can pass, with a warning | - |
| L2-3 | The page has a table of the smallest tolerance that passes, and says that coarse scores may never pass | - |
| L2-4 | Said in the help and on the page. The card keeps its text and its hash | - |

Changed calls: the settings `replicas` and `seed` are refused as unknown keys. The tool was never released, so no call of a user breaks.
