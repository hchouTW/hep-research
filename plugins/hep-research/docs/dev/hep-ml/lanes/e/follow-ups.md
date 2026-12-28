# Notes and follow-ups of lane E

**Changed after the first run** (the card is left as it was)

- **C4, control as the card fixes it: not met, too weak by construction** (reviewer's calculation, `control.py` of review 1). With the six
  bins of C3 it gave 1.089 against a limit of above 1.10; the expected value is 1.098, and only 40% of 60 repeated studies are above the
  limit. For equal ids of independent samples the error is too small by 1 / sqrt(1 - p) in a bin with a fraction p of the events.
  **Replacement, fixed after the first result:** two bins with p = 0.5, expected value 1.414, the same limit of 1.10. The orchestrator accepted it
  after review 1. C4 with the right declaration is met with both binnings.
- H1: the first expected contents of the hand-made table had an addition error (3.0 for 2.5 - 0.5 = 2.0), found by the first run.
- L1: the first toy had a steep last bin that `positivity` rightly refused; the toy has smaller shifts and wider bins now.
- The variant "matching across classes by id alone" survived the first set of tests; a source that acts on two samples with the same
  ids was added.

**Decisions**

- `events` (`same-events` or `independent`) is required. Task file item 3 matches by id alone, which would take two productions with the
  same numbering for shared events. A score correlation of equal ids that contradicts the declaration gives a warning.
- Equal values of `group_column` in two samples are different collisions unless `groups_span_samples` is true (review 1, M1).
- Zero contents are searched on a grid with the interpolation of pyhf, each source alone and all at one common size (review 1, M2). The
  result is a warning, because a content that vanishes far from the data's best fit need not spoil it.
- An id that one sample loses and another gains is refused. With separate files that share ids this can hit events that really came and
  went; the message names the remedy, a prefix per file.
- `--nominal` and the files of a variation may be lists, because signal and background usually are separate files. Events are matched by
  sample and id.
- An optional `group_column` sums the rows of one collision before squaring.
- Real data as input is refused: a background template from a control region belongs to the background estimate.

**Follow-ups**

- `syst_templates.py smooth` takes the errors of the bins as independent, while migration correlates them (hep-statistics).
- `staterror` does not know a correlation between samples (one collision with rows in signal and background). The tool warns.
- JN-2: real scores of `apply_bdt.py` and `inference.py`; the example step.
- `score_pair_problems` of `interface_checks.py` (lane L) still takes a null and an absent `fold_rule.fallback` as different.
