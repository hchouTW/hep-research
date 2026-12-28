# Notes and follow-ups of lane E

**Changed after the first run** (the card is left as it was)

- C4, control: with the six bins of C3 the pulls had an RMS of 1.089, below the 1.10 of the card. The code was right and the toy too weak:
  for equal ids of independent samples the error is too small by 1 / sqrt(1 - p) in a bin that holds a fraction p of the events. The
  control now has two bins of p = 0.5; the limit is still 1.10. C4 with the right declaration is tested with both binnings.
- H1: the first expected contents of the hand-made table had an addition error (3.0 for 2.5 - 0.5 = 2.0), found by the first run.
- L1: the first toy had a steep last bin that `positivity` rightly refused; the toy has smaller shifts and wider bins now.
- The variant "matching across classes by id alone" survived the first set of tests; a source that acts on two samples with the same
  ids was added.

**Decisions**

- `events` (`same-events` or `independent`) is required. Task file item 3 matches by id alone, which would take two productions with the
  same numbering for shared events. A score correlation of equal ids that contradicts the declaration gives a warning.
- `--nominal` and the files of a variation may be lists, because signal and background usually are separate files. Events are matched by
  sample and id.
- An optional `group_column` sums the rows of one collision before squaring.
- Real data as input is refused: a background template from a control region belongs to the background estimate.

**Follow-ups**

- `syst_templates.py smooth` takes the errors of the bins as independent, while migration correlates them (hep-statistics).
- `staterror` does not know a correlation between samples (one collision with rows in signal and background). The tool warns.
- JN-2: real scores of `apply_bdt.py` and `inference.py`; the example step.
