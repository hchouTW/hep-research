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
