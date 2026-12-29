Words for CHANGELOG.md (which the author of the release changes):

- hep-ml: `scripts/check_training_inputs.py` compares a split or source with the rest of the same table by dealing the whole groups out again at random when the numbers of groups
  differ by 1.5 times or more. Before, such a difference was often `too-few-groups` (exit 3): with 10 runs beside 50 a move of one standard deviation was found in 2 of 100 toys, now in 100. **Changed
  results** where that reason was given. Each test names the condition in `condition_for_few_groups`. This replaces the entry of the port of FIX-2 on this script ("10 runs beside 50 show a move of 3 standard deviations, not one of 1").
  Limit: if the groups of the two parts differ much in size and whole groups share a value, false findings exceed the level: 10% (runs of 120 rows beside 30) and 13% (200 beside 15) at a level of 5%. From a
  ratio of 2 on the result has `group_size_ratio` and a note, which the finding repeats. Splits of `make_grouped_splits.py` keep the level.
- hep-ml: `split_test` of `scripts/domain_shift_report.py` has the option `one_population`, off by default; without it nothing changes.
- hep-ml: `scripts/generative_report.py`, **changed default**: `same_group_kind` is null, which takes two different names in `group_column` for groups of two kinds, as `domain_shift_report.py` and
  `correct_inputs.py` do. Files beside runs then give no false differences, at the price of power; `true` restores the old behaviour. The report states the value in `same_group_kind`. One name, or groups in one file: unchanged.
