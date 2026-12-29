Beside the words that the merge brings, for the lines on the two scripts (CHANGELOG.md itself is changed by the author of the release):

- hep-ml: `scripts/generative_report.py` compares samples of which only one has groups. Before, such a report compared nothing. The power cannot be
  computed then, so it ends as `difference-found` or `inconclusive`. With groups in one sample, 1.5 times as many in one as in the other, or
  `same_group_kind: false`, a difference counts only if groups missed by chance cannot explain it; otherwise a reason names the feature. In place of "It is inconclusive
  when ... only one sample has groups" in the entry of the script: "without findings it is inconclusive when only one sample has groups".
- hep-ml: `scripts/correct_inputs.py` has the option `same_group_kind` for its split test: by default true if both tables name the same group column.
  Before, groups always counted as of different kinds, which cost power. Every `split_test` states the value used. The verdict does not depend on it.
- hep-ml: `scripts/check_training_inputs.py`, **changed results** through the split test: a split or source with few groups beside at least 1.5 times as many is often
  `too-few-groups` (exit 3) where it was a finding. 10 runs beside 50 show a move of 3 standard deviations, not one of 1; 20 beside 40 show 1.
  Replaced by the entry of FIX-5 (lanes/fix-5/changelog.md).
