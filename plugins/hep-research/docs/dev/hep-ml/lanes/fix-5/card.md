# Unit FIX-5: whole-group permutation for parts of one sample, and the kind of groups in generative_report.py

## Fault
1. `check_training_inputs.py` compares a split (or a source file) with the rest of ONE sample. `split_test` guards against values that few groups miss with
   `hidden_groups_test`, which knows nothing of the other sample's groups. With 10 validation runs beside 50 others a shift of one standard deviation is therefore
   never a finding (0 of 20; 20 of 20 before that guard existed, but then with too many false alarms).
2. `generative_report.py` counts the groups of both files as one kind although the user names two columns: false alarms for files beside runs.

## Rule for 1
Option `one_population` of `split_test`, false by default, true only in `check_training_inputs.py`. It says that the groups of both arguments are draws from one
population. Where the present condition applies (`side_with_few_groups`, from the ratio 1.5 on), the held-out groups of both parts, with their rows, scores and weights, are
dealt out again at random, as many to each part as before, and the AUC is computed each time. p = (1 + draws with an AUC at least as large) / (1 + draws), with
max(2000, 50 / alpha) draws. The p-value of the test is the larger one of this and the present two (spread between groups; independent rows). `critical_auc` covers it as well.
- **What is assumed.** Under "no difference" the groups can be exchanged: the number of rows, the weights and the content of a group come from one law, the same for both parts. The classifier is
  fitted on other groups, so the held-out scores do not spoil this. Then p is valid for every law of the content, also a value shared by whole groups, for every spread of the
  group sizes and for weights. Not covered: sizes or weights that differ between the parts by construction (a split into large and small groups). There the test from
  the spread between groups is still asked for as well; the study shows what that gives. A group that lies in both parts counts as two groups; they are alike, so the test finds less, not more.
- If there are fewer than 1 / alpha ways to deal the groups out, the test cannot reject: `too-few-groups`, never "ok".
- Above 2,000 held-out groups, or above 200,000 draws (alpha below 0.00025), the present condition stays. The output says which was used (`condition_for_few_groups`: `permutation`, `missed-groups` or null).
- Without the option the output is the same as before, byte for byte.

## Rule for 2
`same_group_kind` null (new default), true or false, as in `correct_inputs.py`: null is false if the two files name different columns, else true. The report states the value used. With two names a note
says that this costs power and that `true` restores it.

## Conditions, fixed before the counted run
Toys: 2 features, 100 rows per run unless said otherwise, run offsets of 0.1, level 5% for size rows, 1% for power rows. Direct calls of `split_test` as the check makes them. Size rows: 2,000 toys, at most 135 rejections (5% gives
100 +- 9.7; 135 is exceeded by chance in 1 of 4,000 runs). The rate is reported with its error.

| Row | Case (runs of the part beside the others) | Limit |
| --- | --- | --- |
| S1 | 10 beside 50, no more | 135 of 2,000 |
| S2 | 20 beside 40 | 135 |
| S3 | 5 beside 25 with 100 rows: fewer than the 8 groups that every test needs, so never "ok" | 0 of 2,000 that ran |
| S3b | 8 beside 40 | 135 |
| S4 | 10 beside 50, a flag shared by 10% of the runs | 135 |
| S5 | 20 beside 40, a flag shared by 5% | 135 |
| S6 | 20 beside 100, a flag of 5% in runs that are 5 times larger | 135 |
| S7 | 10 beside 50, offsets of 1.0 | 135 |
| S8 | 20 beside 40, offsets of 1.0 | 135 |
| S9 | 20 beside 80, unequal sizes (log-normal, width 0.7) and a flag of 20% | 135 |
| S10 | 20 beside 80, event weights (log-normal, width 0.5) and weights of whole runs (width 0.5), flag of 10% | 135 |
| S11 | 20 beside 40, trees, a flag shared by 10%; 500 toys | 42 of 500 |
| S12 | 50 beside 10: the part is the larger one, flag of 10% | 135 |
| S13 | 200 single events beside 1,000 (events as groups, 1 to 3 rows) | 135 |
| S14 | The whole check on tables with 40, 10 and 10 runs, flag of 10%, `--alpha` 0.05; 400 toys | at most 35 of 400 tables with a finding |
| S15 | Outside the assumption: 20 runs of 30 rows beside 60 of 120; and 20 of 120 beside 60 of 30, offsets 1.0 | reported |
| P1 | 10 beside 50 and 20 beside 40: move of 1 standard deviation, 100 toys | at least 95 of 100 each |
| P2 | Same, move of 0.3 and scale of 1.3 | at most 10 of 100 fewer than without any condition on the same toys |
| E1 | Default of `split_test` and all of `domain_shift_report.py` against the base: the 1,410 outputs of `same_output.py`, direct calls with the option absent, and the three other callers | all equal, except the two-name default of rule 2 |

S1 to S10 and S12 also run with the present condition and with none, for comparison. Seeds: counted run 20262001, pilots 20261951.
Broken variants: every deciding line of both rules, broken, must be caught by a test.

## Hours
Declared 5 core-hours, limit 7.5 with the gates. The site charges two cores per task at least, so jobs ask for 2. Estimate: study 1.5, equality 0.4, static check 0.5, bdt set 1.5, torch set 0.7, lane modules 2.0:
6.6, so the pilots, variants and the readers run on the login node (at most 2 processes).

## Round 2, after review 1 (written while its runs were going, after the results of the first two rows on sizes)
- When the two older tests do not reject, the permutation takes 2,000 draws, not 50 / alpha: the verdict cannot depend on it. All draws are taken all the same with at most 1,000 / alpha ways to deal, and if a perfect deal among
  the 2,000 would make the critical AUC 1. Condition: status, reason, verdict and AUC equal to the version before in every toy of the cases S1 to S15, P and page, at their own level and at 1%, 0.1% and 0.03%.
- Parts whose mean group sizes differ by a factor of 2 or more: the result says so. Four of the reviewer's cases with own seeds (20263001), 2,000 toys each, reported.
