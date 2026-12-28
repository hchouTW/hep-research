# Answers to review round 1 (reviewer-m1-1, at 142a356a7)

| Finding | Done |
| --- | --- |
| M1-1 (major) | Fixed. Rule written into the card before the grid was run; new grader `boosting_settings`; constants from 2,304 grid points: no setting with an AUC of 0.75 or more is refused, 76 below it are accepted (0.727 to 0.75). All settings of the review are in `also_right`; the rubric gives full marks whichever setting is changed. The earlier refusal of a lowered `min_child_weight` rested on one split of the events (0.745); the mean over three is 0.776. Sentence in `follow-ups.md` corrected |
| M1-2 | Fixed: "95% confidence (two-sided)" in both languages |
| M1-3 | Fixed: the command is parsed. It needs the run summary, `next_data.csv`, `--sample-kind data`, `--region control`, `--out`; `--fold-rule` may only be `own-fold`; shell comments and file names do not count |
| M1-4 | Fixed: "80%" is 0.8, and stays 80 only where the prompt asks for percent; the Unicode minus sign is read |
| M1-5 | Fixed: values that cannot train and invented features fail |
| M1-6 | Fixed: 0.0089 to 0.0178. Paired 0.0127 with its roundings inside; unpaired 0.024 and the difference 0.020 outside |
| M1-7 | Fixed: upper edge 3.35e5, one-sided Wilson limit 3.309e5 inside |
| M1-8 | Fixed: sentence reworded, changed rows marked [c] and [r1] |
| M1-9 | Fixed: 690 runs |

Added on request: the report prints one line that every proposal in these cases is wrong, only when it holds such runs.

New kinds of answers graded: complete commands with a comment, a misleading file name, `--option=value`, line continuations, a list of words, shortened options, a later command; commands for another file, region or kind; percent signs in fraction and percent fields; Unicode minus; settings that cannot train.
