# Answers to review 1 of lane G

| Finding | Answer | Test |
| --- | --- | --- |
| Critical: `confirm.level` and the detectable effect | Fixed: computed here from the error, the degrees of freedom and the level. It is a planning number now and decides no verdict | `test_level_changes_the_interval_and_the_effect_that_is_seen`; `studies/true_gain.py` |
| Major 1: later confirmations read as first ones | Fixed: registered in `confirmations/` before the first training, numbered, listed in `confirm` and `collect`, label `repeated-confirmation`, level 1 - (1 - level)/k | `test_later_confirmations_are_numbered_and_stricter` |
| Major 2: events of the search accepted as new | Fixed: groups and ids compared by value with the rule of `apply_bdt.py`; rows with the same features and label refused; `not_checked` names the rest | `test_events_of_the_search_are_no_new_events` |
| Major 3: the reverse model fails the confirmation | Fixed: it is trained on copies of the searched events, the unused ones have no weight; if it still fails, its validation part is drawn again, up to five times. After five failures the confirmation stops with a message that names this model | `test_few_unused_events_and_a_large_child_weight` |
| Minor: `collect --campaign` after a retry | Fixed: a success replaces a failure, never the reverse; `failures_replaced`, `too_late` | `test_a_success_replaces_a_recorded_failure` |
| Minor: repeated `plan` changes the campaign | Fixed: one manifest for each chunk size; without `--chunk-size` the largest planned one is shown | `test_chunks_and_local_run_give_the_same_table` |
| Minor: signals | Fixed: SIGTERM, SIGINT and SIGHUP end the trainings of this process, exit 3, no record | `test_signals_end_the_trainings_and_leave_no_record`, `test_signal_during_a_confirmation` |
| Minor: abbreviated options | Refused, also the beginnings of options that are not reserved | `test_the_beginning_of_an_option_is_refused` |
| Minor: `no-better` with an interval that contains `smallest_effect` | Rule changed: the interval must exclude it (amendment of the card) | `test_no_better_needs_an_interval_that_excludes_the_smallest_effect` |
| Minor: citation | Read at the source (NIPS 12, p. 310, Eq. 7 and the text below it); page says to what the paper applies it and to what this tool does | - |
| Minor: "widening is needed" | Changed to conservative, with the numbers of both toy sets | - |

# Answers to review 2 of lane G

| Finding | Answer | Test |
| --- | --- | --- |
| Major 1: independent samples refused as copies | Fixed: a table is refused only when chance gives so many shared values with a probability below 0.001. The bound needs no law of the features and counts the repetitions inside both tables, also when there are none; a frequent value counts once. Below the limit the number is reported. The message no longer says that the rows are the same events | `test_identical_rows_are_refused_when_chance_does_not_explain_them`, `test_fresh_samples_of_discrete_features_are_accepted`; `studies/copied_rows.py` |
| Major 2: a second winner on the same events without a number | Fixed: the tested winners are part of the key, so another winner is the next confirmation with the stricter level. A recorded verdict is never written again; another result of the same confirmation exits with 2 | `test_another_winner_after_a_retry_is_the_next_confirmation`, `test_another_winner_from_a_campaign_is_the_next_confirmation`, `test_verdicts_stay_and_removed_records_are_noticed` |
| Minor: removed records not noticed | Fixed: folders `confirmation-<key>` without a record give a warning in `confirm` and `collect`, set the label and count for the level | `test_verdicts_stay_and_removed_records_are_noticed` |
| Time and memory of `confirm` | In the help and on the page | - |

Found in the own search for the same two kinds of fault:

- Honest input refused: fractional groups or ids that lie within 1e-6 of each other counted as the same. 1,000 against 1,000 random numbers, or time
  stamps in seconds, were refused. Now one must be the other after rounding (`test_names_that_are_only_near_each_other_are_different`).
- Honest input refused: ids that differ only in case. Case now counts when one of the tables needs it to tell its names apart.
- An attempt not counted: scores of a confirmation removed or changed, then the call repeated. The second result replaced the first
  one. It is refused now.

# Answers to review 3 of lane G

| Finding | Answer | Test |
| --- | --- | --- |
| Major: independent tables with few groups refused | Fixed with the reviewer's exact limit, derived in the card and checked against all subsets of up to 5 + 5 places. Its places are rows, not groups: with groups it still refused independent tables with groups of unequal size (one large run and 50 small ones: 8 of 8). The count for values of the same groups became one common factor for the same reason | `test_chance_of_both_is_the_largest_one_of_all_subsets`, `test_fresh_samples_with_few_or_unequal_groups_are_accepted`; `studies/copied_rows.py`, rows "runs" |
| Minor: "ten copied events" | Help and page: ten from ten groups, about 100 from one run, more when rows repeat inside a table | - |
| Minor: one near number compared | Fixed: both neighbours; 2,000 of 2,000 time stamps with 3 decimals are recognized in both directions | `test_names_that_are_only_near_each_other_are_different` |
| Minor: names that differ only in case | Help and page say it, and `not_checked` names the case when it happens | same test |
| Minor: deleted record and folder | On the page | - |
| Minor: heading and K7 of the card | Heading corrected; pilot, first wording and reason named | - |
