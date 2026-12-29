# Port of the group repair to the integration branch (unit FIX-2)

## Objective
The repaired split test (`split_test`, I5) can judge groups in one sample only and groups in unequal numbers. Two callers follow:
`generative_report.py` compares such samples instead of refusing them, and `correct_inputs.py` lets the user say whether the groups of both samples
are of one kind. SYNTHETIC toys only.

## Changes
1. Merge of `sci-fix/hep-ml-n1-groups` at 6b68a7bdb. No further change of `domain_shift_report.py`.
2. `generative_report.py`: the refusal `one_grouped` goes. The report has chi-square and Fisher tests of its own per feature that do not go through
   `split_test`; where `side_with_few_groups` names a sample, their p-value is raised to that of `hidden_groups_test` on the same histogram bins
   (or the same marked rows). `same_group_kind` has the same meaning for both. A difference that only this condition does not confirm is a reason (`inconclusive`), never silence.
   Power needs rows that can be exchanged between the samples: with groups in one sample it stays "not computed", so such a report is
   `difference-found` or `inconclusive`, never `no-difference-found`.
3. `correct_inputs.py`: option `same_group_kind`, null (default), true or false. Null: true when both samples name the same column, else false. The report states the value used.
   The split test is no part of the verdict there, so no verdict changes.

## Conditions, fixed before the counted run
Reports with `with_power=False`, error rate 5% for the whole report; a false alarm is `difference-found` for samples of one law. 240 toys, at most 22
false alarms (a rate of 5% exceeds that in fewer than 1 of 1,000 cases) and 100 toys, at least 90 found, are the limits of the FIX-2 study. Limits stay whatever comes out.

| Row | Case | Limit |
| --- | --- | --- |
| P1 | One sample grouped, 40 groups of 25 rows beside 5,000 rows, a flag shared by 2.5%, 10%, 25%, 40% of the groups and two features with offsets; the grouped sample as generated, and at 25% also as full simulation | 22 of 240 each |
| P2 | Same with 100 groups, flag 3%, 10%, 25% | 22 of 240 each |
| P3 | Both grouped, 40 beside 64, 120 and 2,500 groups, flag 5% and 25% | 22 of 240 each |
| P4 | `same_group_kind` false, 40 files beside 40 runs, flag of the runs 5% and 25% | 22 of 240 each |
| P5 | "groups-in-one" of lane I (toy A, 5 energy bins, 40 groups per bin beside 1,000 rows per bin), and the same with toy B (zeros, counts) | 33 of 400, as in lane I; toy B 22 of 240 |
| P6 | A shift by 1 sigma of one feature with offsets of 0.3, 40 groups beside 5,000 rows, and beside 2,500 groups | at least 90 of 100 found |
| P7 | Reports without groups, and with groups of one kind in equal numbers: equal to those of the parent (with the merged split test) in every field | all of 60 |
| P8 | A shift of 0.5; the flag 25% to 50%; groups of toy A 40 beside 40 with a shift of 0.5, one kind and two kinds | reported, no limit |
| P9 | 20 flags, each shared by 30% of the groups: 40 groups beside 5,000 rows, 64 and 2,500 groups, and two kinds 40 beside 40 | 22 of 240 each |

P9 was added after the pilot (20 toys per case) and before the counted run: with one flag the pilot gave the feature tests hardly an occasion to fail. The error of
the test from the spread between groups grows as the level per test falls, so many features show it. 30%, because a second pilot at 25% (40 toys) tested nothing: below 10 expected groups
the report does not test a share. All cases of single features use only the product of the two continuous ones (`pairs`), which saves time.

P1 to P4 and P9 also run without the new condition in the feature tests. The condition stays if without it the feature tests give a
false alarm in more than 14 of 240 toys of some row (their share of the error rate is 2.5%; 2.5% exceeds 14 in 1 of 500 cases) or the report in more than 22. Otherwise it goes. Fixed after the
pilots, which had 0 to 3 such alarms in 20 to 60 toys.
Seeds: counted run 20261901, pilot 20261801. Broken variants: each deciding line of both changes, broken, must be caught by a test.

## Cost, estimated before the first job
2.9 core-hours are left of 22 and are the end: gates 1.8 (static 0.5, backends 0.3, modules 1.0), study 0.4 to 0.6. The pilot, the broken variants and the reader part of G3 run on
the login node (at most 2 processes) or in the merge train.

## Results of the counted run (job 0869, commit edf6d1798, 3 x 0.1 core-hours; numbers in port-results.json)
| Row | Result | Limit | Met |
| --- | --- | --- | --- |
| P1 | 0, 0, 0, 0 and 0 of 240 | 22 | yes |
| P2 | 0, 0, 1 of 240 | 22 | yes |
| P3 | 40 beside 64: 0, 0; beside 120: 0, 0; beside 2,500: 0, 1 of 240 | 22 | yes |
| P4 | 0, 0 of 240 | 22 | yes |
| P5 | toy A 0 of 400, toy B 0 of 240 | 33, 22 | yes |
| P6 | 100 and 100 of 100 | at least 90 | yes |
| P7 | 60 of 60 equal (login node) | all | yes |
| P9 | 0 (5,000 rows), 1 (64 groups), 2 (2,500 groups), 1 (two kinds) of 240 | 22 | yes |
| P8 | Shift 0.5: 100 of 100 in all four cases. The flag from 25% to 50% of 40 groups: 49 of 100 beside 5,000 rows, 37 beside 2,500 groups | none | |

**Is the condition in the feature tests needed?** By the rule fixed above it stays, but only just: without it the feature tests alone gave 15 false alarms of 240 (more than 14) for 20 flags beside
5,000 rows, 12 beside 2,500 groups and 0 to 6 in every other row, and no report exceeded 22. The rule that a share needs 10 expected groups had already removed most of
the fault. The price is small: the change of the flag is found in 49 instead of 54 and 37 instead of 39 of 100, the shifts always. The false alarms that
lane I still saw after that rule came from the split test (its follow-ups), which the merge repairs.

**Broken variants** (studies/port_variants.py, login node): 22 of 22 caught, both controls pass. The first pass missed one, "names of the groups not compared": the test looked for the text with two names only. Corrected and caught.

**Third caller, found by the gates.** `test_join_network_chain` demanded a finding of `check_training_inputs.py` for a scale of 1.3 in 10 validation runs beside 50 others.
With the repaired split test this is `too-few-groups` (exit 3): the price of the condition, not a fault of the port. The test now demands both, no decision for this case and a
finding for a validation part 4 standard deviations away. Docstring and page say what few runs can show, with numbers of studies/few_runs_study.py (few-runs-results.json).

## Record of hours
19.1 of 22 were used before. Study: 0.3 (job 0869). Gates: static check 0.5 (one name in a test refused), backends 1.05 (bdt
stopped after 11 minutes, because the limit of 24 would not have been enough; torch complete), lane modules 1.97. The charge is 3.8 and 22.9 in all, **0.9 more than the 22 that
were allowed**: these two jobs got two cores per task for the one that was asked for, and the driver charges what was given. This was seen only afterwards. No job was started after it.
The static check, the bdt modules that use the changed scripts, the readers and every module affected by the last repair ran on the login node.
Pilots, variants, P7 and the regenerated inventories ran on the login node.
task/hep-ml with JN-6 (0031933c3) was taken in afterwards. Its join test expected the split test of `correct_inputs.py` with groups of different kinds for one column name; it now expects one kind and
the field `same_group_kind`. The cluster runs are from before this merge; the static check and every test module that uses a script changed here ran again after it on the login node.
