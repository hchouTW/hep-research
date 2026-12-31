# hep-ml: correction of wrong results, for your sign-off

Made for commit `4fec5026a` of main (release 0.97.0), on 2026-12-30. Nothing is pushed, merged, tagged or released.
`<top>` is the checkout of the repository and `<work root>` the work folder of the task; file names after "Evidence" are below `<work root>/lanes/`.

## Overview

Three command-line tools of the hep-ml skill gave wrong or misleading results. In the cases of fixes 1 to 5 they ended normally, without a warning. All studies below use synthetic data.
"Before" and "0.93.0" are measurements with release 0.93.0 or earlier. They also hold for the releases from 0.94.0 to 0.97.0: `train_bdt.py` and `domain_shift_report.py` are the same files there, and `compare_model_runs.py` only accepts two more names for `--status`.

| Fix (name in the ledger) | What was wrong | Who is affected | Severity | What changes in numbers |
|---|---|---|---|---|
| 1. BDT-WEIGHT-SCALE | `train_bdt.py` used event weights as they are. With small weights the trees could not split, and the BDT learned nothing | weights whose mean is not 1, for example weights normalized to a cross section; releases since 0.14.0 | **S1** | AUC 0.497 before, 0.792 now (all weights 0.0001) |
| 2. BDT-ASIMOV-TIED-SCORES | the search for the best cut placed cuts between events with equal scores, so Z depended on the order of the rows | `objective: asimov`; strongest for small models and files with the signal first; since 0.14.0 | **S1** | Z 10.59 before, 1.71 now, and another model is selected |
| 3. DOMAIN-SHIFT-CORRELATION-BLIND | `domain_shift_report.py` did not see a change of the correlation between features | comparisons of simulation with data; since 0.14.0 | S2 | correlation 0 against 0.8: "no shift" before, shift now |
| 4. DOMAIN-SHIFT-GROUPS-AS-ROWS | the same tool counted the events of one run as independent | data with a group column (run, period); since 0.14.0 | S2 | runs in both samples: false alarms 25 of 60 before, 2 of 60 now, at 5% nominal. **Weak changes in few groups are now often "not decided", and some cases are worse than before (decision 2)** |
| 5. MODEL-COMPARISON-TEST-SAMPLE | `compare_model_runs.py` called a model better although only the training seeds were varied, not the test events | comparisons of scores per seed; since 0.3.0 | S2 | equal models called different in 57 of 60 cases before, 3 of 60 now with scores per event |
| 6. BDT-EVENT-KEY-FORM | event numbers above 2^53 were rounded, and one number got another fold when stored as another type | very large event numbers, or event numbers stored as decimals; since 0.14.0 | S2, no wrong result | other folds for these inputs; integers below 2^53 keep theirs |
| 7. BDT-KEY-COLUMN-LENGTH and BDT-KEY-COLUMN-SCALAR | an event-number column of a wrong length or shape ended in a crash; a column that was too long was cut without a word | malformed files; since 0.14.0 | S4 | such files are refused (exit 2) |

- The field `review` is empty in all eight ledger entries. Nobody has signed for you.
- **Fix 4 trades false alarms against missed small changes.** With the group column given it calls equal samples "shift" much less often. The price: small real changes in few groups are often not found, and in
  three situations it gives more false alarms than release 0.93.0 (decision 2).
- **Seven older faults were found and not repaired** (decision 5). Two of them give wrong results without a warning.

**Reviews.** An independent reviewer read each of the three fixes until no critical or major finding was left. Fix 4 was then repaired once more, because groups in only one sample still gave too many false alarms: up to 42% in the
three cases of the finding, up to 84% in the study made for the repair;
the repair had three more reviews, the last with 0 critical and 0 major points and one minor one, a missing comparison with 0.93.0, which is now in the texts. This pack had three reviews before that
repair and two after it. The last one read the merges with main up to `4fec5026a`, the number 0.98.0, the new numbers for one source and two claims, part 5, and the correction of a CI job and its test (part 5):
0 critical, 0 major and three minor points about this text. They are corrected as the reviewer proposed (decision 6, and two points in part 4), and nothing else has changed since. All reviews were made by agents, not by a physicist.

### Your decisions

1. **Sign the two S1 entries**, BDT-WEIGHT-SCALE and BDT-ASIMOV-TIED-SCORES? You can sign the other six too; 0.93.0 did so for its S2 entries.
   - Recommendation: sign the two.
   - Otherwise: step 2 stops, and there is no release. `docs/maintenance.md` asks for every S1 signature before the next minor release. Say what is missing.
2. **Release fix 4 as it is, or only the two severe BDT fixes now?** Fix 4 trades false alarms against missed small changes. If you release it, you accept:
   - **Four cases that are worse than 0.93.0.** Numbers are false alarms at 5% nominal, except in the last case.

     | Case | 0.93.0 | Now |
     |---|---|---|
     | The data have runs, but no group column is given; whole runs share a flag (2% of 40, 5% of 40, 1% of 100 runs) | 28, 61, 21 of 120 | **83, 93, 80 of 120** |
     | Simulation files beside data runs under one column name (40 beside 40, a flag in 2% of them), two sets of toys | 12, 16 of 240 | **94, 116 of 240** |
     | A flag with heavy weights is missing by chance in a weighted sample: weighted simulation beside runs; 800 single weighted rows | 2% to 4%; 11% to 56% | **0% to 61%; 3% to 81%** |
     | A real but weak change in few groups is found: 8 runs beside single rows, shift of 0.5 sigma; a flag of 5% that 40 groups have lost | 100%; 100% | **16%; 0%**. The others: "not decided" in 62% and "no shift" in 22%; "not decided" in 100% |

   - **"Not decided" is now a frequent answer** (`inconclusive`, exit 3) when only one sample has groups, or when one has at least 1.5 times as many groups. A shift of 0.3 sigma between runs is found in 97% of the cases with 56 beside 40 runs,
     but in 58% with 64 beside 40.
   - **The names of the group columns have a meaning.** One name for both samples says "groups of the same kind", such as runs and runs. Two names say "different kinds", such as files and runs. A wrong choice costs: two names for runs in both
     samples find a shift of 0.3 sigma in 33 instead of 94 of 100 cases, and never a flag that changes from 1% to 4%; one name for files and runs gives 39% to 48% false alarms.
   - **Larger groups:** if the groups that hold a value are 3 to 10 times larger than the others, 7% to 23% false alarms, and the output does not say so. 0.93.0 gave 66% to 82% there.
   - **One row of the study is not met:** a flag in 4% of the single rows against 1% of the rows in 40 groups should be found in 180 of 200 cases and is found in 1. No valid test can find it in more than about 17%. 0.93.0 found it in 9.

   Your choice:
   - **A. Release all eight corrections** (recommended). When the group columns are given with the right names, false alarms are at most 5% in all 140 cases of the three studies of the repair, where whole groups share a value or an offset. 0.93.0 gave
     1% to 100% in the 135 cases where it was run. Not covered by this are heavy weights and larger groups (above). The page of the tool gives the numbers above. Choose this if "not decided" is better for you than a wrong "shift".
   - **B. Release only the BDT corrections now**, with the two severe ones (S1). They do not depend on the other fixes. Choose this if you compare samples without a group column, or look for small changes in few runs.
     It needs work before part 4 can start, see part 3: a new branch, new records, new checks, a new review. Fixes 3 to 5 then stay out, and the released version keeps these faults: up to 57 of 60 false differences in fix 5, and no sign of a changed
     correlation in fix 3.
   - Otherwise: say which of the cases above is not acceptable. Fix 4 then needs a new study, and the release waits for it.
3. **BDT-EVENT-KEY-FORM: no advisory?** It is recorded as `sci-fix`, S2. Folds change for some inputs, but no released result was wrong.
   - Recommendation: keep it so, and decide the waiver (step 1b).
   - Otherwise: step 2 stops. An agent must first write an advisory, or change the entry to `robust-fix` with S4; the commit message keeps its old prefix. Both need new commits and a new check.
4. **BDT-KEY-COLUMN-LENGTH as S4?** S4 is for changes that change no result. But a file with a key column that is too long gave a result before (610 numbers for 600 labels) and is refused now.
   - Recommendation: keep S4. That file was not valid, and the ledger says so openly.
   - Otherwise: S2, with an independent test and an advisory or a waiver. This also needs new commits before step 2.
5. **Which older faults are repaired, and when?** They are in part 2.
   - Recommendation: fault 1 as soon as possible, then 2 and 3, and 4 to 7 with the next hep-ml release.
   - Otherwise: they stay as they are. This release does not depend on it. Faults 1 and 2 then go on giving wrong results without a warning.
6. **Release number 0.98.0?** The releases from 0.94.0 to 0.97.0 went out with other work.
   - Recommendation: yes. It is a minor release, because results change and there are new options.
   - Otherwise: set `VERSION` in `settings.sh` before step 2.
   - 0.99.0 is taken by work of another session that waits for the tag of this release. Merge nothing else into main, also not pull request 546, until step 7 is done; otherwise the branch must be merged and checked again.
7. **Publish?** Only you may start steps 1 to 3 and 5 to 7 of part 4.
   - Recommendation: yes, after decisions 1 to 4 and 6.
   - Otherwise: nothing happens. The branches stay local, and release 0.97.0 keeps the faults. If main moves in the meantime, the branch must be merged and checked again.

Part 1 describes the fixes, part 2 the older faults, part 4 the commands, and part 5 what was tested and what was not.

## Part 1: the fixes

### 1. BDT-WEIGHT-SCALE (S1)

XGBoost and scikit-learn have absolute limits for the weight in a leaf. If all weights are small, no split passes the limit. The trained model then gives one score for all events, and the tool
reported `ok`. The training weights of each fold are now divided by their mean absolute value.

| Case: 20,000 events, 4 features, 60 trees of depth 3, 2 folds | Before | Now |
|---|---|---|
| all weights 1, XGBoost | AUC 0.792 | 0.792 |
| all weights 0.001 or 0.0001, XGBoost | **0.497** | 0.792 |
| all weights 0.0001, scikit-learn | 0.792 | 0.792 |
| all weights 0.000001 and smaller, scikit-learn | **0.497** | 0.792 |

- Independent checks: the exact AUC of this toy is 0.795; scikit-learn called directly gives 0.792. In 240 cases with factors from 1e-8 to 1e3 the scores did not change at all.
- A model without any split now ends as `failed` (exit 1). Too little weight in one class gives a warning. The new option `class_balancing: equal-sum` gives both classes the same total weight.
- **Your old results change** whenever the mean weight was not 1, also where the old run learned something: `min_child_weight` and `reg_lambda` now refer to normalized weights.
  `training_weight_scale: none` gives the old behavior.
- Limits: the limits of the warning (10 times `min_child_weight` for XGBoost, 0.02 for scikit-learn) come from a few toys. The warning does not see a model that is weak because of a
  large `reg_lambda` (review, `reg_lambda` 100: AUC 0.744 with a signal weight of 0.002 against 0.780 with 0.01, no warning). Two existing tests were changed on purpose, as the task allowed.
- Evidence: `a/evidence-round0/ACC.txt`, `a/evidence/ACC.txt`, `a/review-1/review.json` (A-6), `t2/evidence/small-weights-*.txt`. Grade C3 D3. Advisory SFA-2026-135.

### 2. BDT-ASIMOV-TIED-SCORES (S1)

A small BDT gives many events the same score. The old search tried a cut after every event in the order of the file. A cut between two events of equal score cannot be made in an analysis. With the
signal rows first, it looked as if nearly only signal was selected. Now cuts are tried only between different scores.

| Case: 40,000 events, signal weight 0.01, background weight 1 | Before | Now |
|---|---|---|
| file with the signal first | **Z 10.59**, depth 1 with 3 trees selected, AUC 0.673 | Z 1.713, depth 3 with 100 trees, AUC 0.744 |
| same events, mixed order | Z 1.712, depth 3 with 100 trees, AUC 0.744 | Z 1.708, same model, AUC 0.744 |

- Independent check: all 6,371,846 possible orders and labels of up to 7 events agree with a search by brute force.
- New output: the cut with its signal, its background and the effective number of background events, with a warning below 10. The option `asimov_min_background_neff` sets a minimum.
- Limits: this exhaustive check has unit weights; weighted and signed samples are covered by other tests. The order of the rows can still change Z in the third decimal, through rounding inside XGBoost.
- Evidence: `a/evidence-round0/ACC.txt`. Grade C4 D3. Advisory SFA-2026-136.

### 3. DOMAIN-SHIFT-CORRELATION-BLIND and 4. DOMAIN-SHIFT-GROUPS-AS-ROWS (S2)

The report has two tests: distances for each feature, and a classifier that tries to separate the samples. The classifier now also uses products of two features, so it sees correlations. With a group
column, whole groups are drawn at random for the p-values instead of single events.

| Case, 5% nominal | Before | Now |
|---|---|---|
| two features, correlation 0 against 0.8 | no shift | shift |
| correlation 0.1 in one pair, 20,000 rows per sample; 2, 5, 20 features | not visible for the old test | found in 100, 100, 76 of 100 |
| two samples of one population, 20 runs each | 25 of 60 called shifted | 2 of 60 |
| the same in 18 settings | | 1.5% to 5.0% of 1,000 |
| a flag set in 1% against 4% of 2,000 rows per sample | found in 29 of 100 | found in 300 of 300 |

**The repair of fix 4 (groups in one sample, or many more groups in one).** Whole runs can share a value that the other runs do not have. If the 40 runs of the data miss it by chance, 2,000 rows look like strong
evidence, but they are only 40 independent pieces. A "shift" now also has to be larger than what missed groups could explain. If only this last test fails, the answer is "not decided".

| Equal samples, a flag shared by whole groups; "shift" is a false alarm | 0.93.0 | First version of the fix | Now | Now "not decided" |
|---|---|---|---|---|
| groups in one sample: 2% of 40, 5% of 40, 1% of 100 groups | 11, 44, 2 of 120 | 50, 24, 40 of 120 | **0, 0, 0 of 120** | 50, 24, 40 of 120 |
| 2,500 simulated events beside 40 runs, flag in 2%, 5% of the groups | 26, 93 of 300 | 146, 49 of 300 | **2, 0 of 300** | 144, 49 of 300 |
| files beside runs with two column names, 16 cases | 5% to 45% of 240 in the 15 cases where it was run | not measured | **0 of 240 in each** | 3% to 52% |

| Real change | 0.93.0 | Now |
|---|---|---|
| flag in 1% of the single rows, 4% of the rows in 40 groups | found in 2 of 200 | 200 of 200 |
| correlation 0.8, offsets 0.3, 20 runs beside single rows | 130 of 200 | 200 of 200 |
| shift of 0.5 sigma, offsets 0.3, 20 runs; 8 runs beside single rows | 200; 200 of 200 | 199; **33** of 200 |
| a flag of 5% that 40, 100, 200 groups have lost | 200 of 200 each | **0, 94**, 200 of 200 |
| shift of 0.3 sigma, offsets 0.3, 40 runs beside 56, 64, 80, 120, 2,500 groups | 100 of 100 each | 97, **58, 68, 80**, 91 of 100 |

**Limits, heavy weights** (weight of the rows that hold a flag with 5% or 2% of the total weight; false alarms of 400):

| Case | Weight | 0.93.0 | Now |
|---|---|---|---|
| (a) both samples weighted alike, 20,000 rows beside 800 single rows | 50; 100 | 32.5%; 43.5% | **12.5%; 13.0%**, no remark |
| the same, beside 20 runs of 40 rows | 50; 100 | 12.2%; 17.0% | 0%; 0%, not decided in 11%; 24% |
| (b) the flag is missing by chance: 20,000 unit rows beside 20 weighted runs of 40 | 5, 20, 50, 100, 200 | 3, 2, 2, 4, 4% | 0% each, not decided in 4, 16, 42, 82, 100% |
| 20,000 unit rows beside 800 single weighted rows | the same | 11, 21, 38, 46, 56% | **3, 20, 50, 67, 81%** |
| 5,000 weighted rows beside 20 unit runs of 100 | the same | 4, 4, 2, 3, 2% | **0, 0.2, 11, 36, 61%** |

- In case (b) the method cannot know that a value exists which the sample does not contain, and a real loss looks the same. The report names the missing values in a `remark` if the distances give the alarm. Every false
  alarm of the last two rows in which the flag was really missing had it; in the row with 800 single weighted rows 30 of 883 had none. A shift that only the classifier sees never has one, so no remark does not mean that no value is missing.
- **Less power with few or unequal runs, also with runs in both samples.** With 8 equal runs a shift of 0.5 sigma is found in 51% of the cases. If one of 20 runs holds 20% to 30% of the rows, a shift of 1 sigma is found in 54% to
  62%; otherwise the answer is "not decided", never "no shift".
- The other limits are in decision 2: no group column, one name for different kinds of groups, larger groups, and the study row that is not met.
- The default classifier does not see a relation that needs three or more features together. The output says so.
- Evidence: `n1/evidence/acc.md`, `toy-study.json`, `tied-study.json`, `absent-value.json`, `appendix-c.txt`; `n1/review-6/review.json`; for the repair `n1/one-sided/card.md`, `results.json` and `n1/fix-2/review-3/review.json`. Grades C2 D3. Advisories SFA-2026-137 and -138.

### 5. MODEL-COMPARISON-TEST-SAMPLE (S2)

If two models are compared with five seeds on one test sample, the seeds show only how much the training varies. The test sample itself favors one model by chance. The old text called this
"Supported". Now the text says `seed-difference-only` and speaks of this test sample only. With scores per event (`--baseline-events`, `--variant-events`) the interval covers both effects.

| Case, 5% nominal | Before | Now |
|---|---|---|
| two equal models, 5 seeds, 2,000 test events | called different in 57 of 60 | 3 of 60, with scores per event |
| 3, 5, 10 seeds, three settings each | | 4.5% to 7.5% of 400 |
| events in 40 groups with a common offset | | 4.8% (31.8% if the groups are not given) |
| true AUC difference 0.03, 20,000 events | | found in 100 of 100 |

- The numbers for scores per seed do not change; only the text does.
- Limits: with 2 or 3 seeds the interval is too narrow (up to 12.9% and 7.8% false differences); the help says so. All seeds use one training sample, whose scatter is not included.
- Evidence: `n3/evidence/acc.txt`. Grade C2 D3. Advisory SFA-2026-139.

### 6. BDT-EVENT-KEY-FORM (S2) and 7. the two S4 entries

- Event numbers above 2^53 are now read exactly. One number has one form, whether it is stored as integer, decimal or text. No released result was wrong: the old folds were valid too, and with 2 or 4
  folds such files were refused. This is why the entry has no advisory but a proposed waiver (decision 3).
- An event-number column that is too short, too long or a single value is refused. Before, a column that was too long gave a result from its first rows.
- **Looked at and left alone:** event numbers stored as `float32` lose digits from 2^24 on. In the released tool the folds are still valid, because events with the same rounded number stay together; with 2
  folds the run ends as `incomplete`. A refusal would stop files that work today. It matters only when the same events are matched in another table. That step (`apply_bdt.py`) exists only on the integration
  branch of this task, and there the tool warns or refuses. The same holds for `float32` group columns with fractions.
- **Also left alone:** a `.npz` file in which the label, the weight or a feature is a single value still ends in a crash (exit 1). This is older than the task and gives no wrong result; the same check can be added later.
- Evidence: `a/record/ledger-entries.json`, `t2/evidence/key-column-*.txt`, `t2/evidence/float32-keys-*.txt`.

## Part 2: older faults found, not fixed, your decision

All seven are in every release from 0.92.1 to 0.97.0: between these releases the scripts changed only in the list of names for `--status`. They are not part of the branch. Each one is reproduced with
`python3 <work root>/lanes/t2/repro/older_faults.py <top>/plugins/hep-research OUT_DIR PART`; the output is in `t2/evidence/older-faults-33407bfa9.txt`. Faults 1, 4, 5 and 6 are in the class
`DomainModel` of `check_surrogate_domain.py`, which `train_classifier.py` and `inference.py` also use. Most serious first.

1. **A feature in small units is not checked (silent, serious; part `units`).** The tool must say whether a query lies in the region of the training data. If one feature varies by about 1 (an energy in GeV) and
   another by about 1e-9 (a time in s), a query 500 standard deviations away in time is "inside", with exit 0. With the time in ns, 5 standard deviations are "outside". It happens when the spreads differ by a factor
   of about 1e7 or more; at 1e6 the check still worked. Proposal: divide each feature by its own spread first. Severity S2 (a wrong verdict); thresholds in saved models change. **Repair this one first.**
2. **The regression report of `train_bdt.py` ignores the sign of weights (silent; part `regression`).** The page on weights says "Never use |w| for evaluation". In a toy where 20% of the events have weight -1, the
   prediction is 5.9% too high with signed weights; the report gives a mean bias of 0.0% and no warning. The output does say `|physical weights|` in the field `evaluated_on`, but the option is called
   `abs-train-signed-eval`, which promises an evaluation with signed weights. For an exact prediction the report gives a median response of 0.93 instead of 1.00.
   Proposal: use signed weights and state the method; print a warning as long as this is not done. Severity S1 (`docs/maintenance.md`: a silently wrong number). Samples without negative weights do not change.
3. **`cell_resample` can leave negative weights and say it did not (partly silent; part `resample`).** If another event has the same features as the negative one, the cell can close without the negative event. With 4 integer
   features, 3,071 of 3,102 negative weights stayed, while `cells_still_negative` was 0. With 3 continuous features none stayed. The field `n_negative_after` is right. Proposal: always start the cell with
   the negative event. Severity S2; resampled weights change for samples with equal events.
4. **Ordinary events in single precision are flagged (loud; part `precision`).** If the training features obey an exact relation (such as a, b, a+b, a-b), are stored in double precision, and have a mean of 100 or more
   standard deviations, 57% to 62% of ordinary `float32` events are called "outside" or "sparse"; at 1,000 it is 93%. Proposal: a tolerance that follows the precision of the input. Severity S2.
5. **Features with few values are flagged when events are checked one by one (loud; part `discrete`).** With two flags all ordinary events are flagged, with three integer features a median of 62%. In one call for all events it
   is 0%. The cause is rounding. Proposal: repair it together with 4. Severity S2.
6. **Few groups give an IndexError (loud; part `onegroup`).** With 2 or 5 equal groups the tool ends as `rejected` with the text "IndexError: index -1 is out of bounds"; with 10 groups it works. Proposal: a clear message that more
   groups are needed. Severity S4.
7. **`compare_model_runs.py --level` does not change the "detectable effect" (minor; part `level`).** The interval and the verdict are right. The quoted smallest detectable effect always belongs to 95%. A true
   effect of that size was found in 95%, 83%, 65% and 45% of 1,000 toys at the levels 0.8, 0.95, 0.99 and 0.999, instead of about 80%. The table states "5% two-sided", the verdict sentence does not. Proposal: compute it for the
   chosen level. Severity S3.

## Part 3: more on decision 2, what choice B needs

The numbers behind decision 2 are in part 1, fixes 3 and 4. Choice B releases the BDT corrections alone. Nothing of it is prepared, except that these points were checked:

- **The code can be separated.** The BDT work is a branch of its own, `sci-fix/hep-ml-a` (`566857776`), with the commits that the ledger names. A trial merge with main at `4fec5026a` had conflicts only in the two generated files
  `docs/reference-inventory.json` and `.md`, which are made again with their tool.
- **What comes with it.** That branch holds the two S1 fixes, and also BDT-EVENT-KEY-FORM (S2) and BDT-KEY-COLUMN-LENGTH (S4), which change the same script. So decisions 3 and 4 stay. BDT-KEY-COLUMN-SCALAR (S4) was made later on
  the joint branch (`d375c20a2`); it can be taken over as a new commit with a new hash in the ledger, or wait.
- **New records.** The ledger entries, SFA-2026-135 and -136, `CHANGELOG.md`, `VALIDATION.md` and the lists of claims and sources were written in one commit for all eight entries. They must be written again for the BDT entries alone.
  The advisories -137 to -139 and all text about the domain-shift report and the model comparison must stay out.
- **New scripts' settings.** `HEAD_EXPECTED`, the title and the text of the pull request in `settings.sh`, the list of entries in `sign.py`, and `release-check.md`; also `release_edits.py`,
  which writes "three hep-ml scripts" into the CHANGELOG where it would be one. After that `files.sha256` must be made again, otherwise no step starts.
- **New checks and a new review.** All checks of part 5 on the new commit (about 13 core-hours), the script tests, and an independent review of the branch and of this text.
- **Your part:** the same signatures for the two S1 entries.
- **Afterwards** fixes 3 to 5 need a second release, and the joint branch must first be merged with the new main. Fix 5 (`sci-fix/hep-ml-n3`) is also a branch of its own and could come with choice B if you say so. Fix 3 cannot come without fix 4,
  because both change `domain_shift_report.py`.

## Part 4: commands

The branch `sci-fix/hep-ml-p0-release` (head `299ca6f85`) is the P0 branch (`ae6ebad46`) merged with main at `4fec5026a`. Seven scripts do the rest, one per step. They are in `docs/dev/hep-ml/release-p0/`, beside this text, on the branch
`task/hep-ml`. The release branch does not have them, so copy them out first:

```bash
TOP=<top>; TOOLS=<an empty folder of your choice>
FROM=task/hep-ml:plugins/hep-research/docs/dev/hep-ml/release-p0
( set -eu
  files=$(git -C "$TOP" ls-tree --name-only "$FROM")
  for f in $files; do git -C "$TOP" show "$FROM/$f" > "$TOOLS/$f"; done
  echo "copied:" $files )
REPO=$TOP/.claude/worktrees/hep-ml-p0-release      # the checkout that has the release branch
```

Then run one line at a time. Each needs a `python3` of version 3.13 or later with NumPy; signing and steps 2 to 7 need `gh`, logged in to GitHub.

**Decide before step 2:** the signatures of the two S1 entries and the waiver. Steps 2 and 3 stop without them, because after the merge they come too late for this branch.

| Step | Command | What it does | Who |
|---|---|---|---|
| 1a, **needed before step 2** | `bash $TOOLS/1-sign.sh $REPO LOGIN BDT-WEIGHT-SCALE BDT-ASIMOV-TIED-SCORES` | signs the two S1 entries: one local commit, after the ledger tests | **only you** |
| 1a, instead, a separate choice | `bash $TOOLS/1-sign.sh $REPO LOGIN ALL` | signs all eight entries, not only the two (decision 1); also only possible before step 3 | **only you** |
| 1b, **needed before step 2** | `bash $TOOLS/1-sign.sh $REPO --waiver` | decides that BDT-EVENT-KEY-FORM needs no advisory (decision 3) | **only you** |
| 2 | `bash $TOOLS/2-pull-request.sh $REPO` | checks the decisions, rehearses the release commits, then pushes the branch and opens the pull request | **only you** |
| 3 | `bash $TOOLS/3-merge.sh $REPO` | the same checks and rehearsal, waits for the checks on GitHub, then merges with a merge commit | **only you** |
| 4 | copy `$TOOLS/release-check.md`, replace its FILL, then `bash $TOOLS/4-release-commit.sh $REPO <full path of your copy>` | waits for the checks on main, then makes the release commits in a local branch `release/0.98.0` | you, or an agent that you ask; it publishes nothing |
| 5 | `bash $TOOLS/5-release-pull-request.sh $REPO` | pushes that branch and opens its pull request | **only you** |
| 6 | `bash $TOOLS/6-release-merge.sh $REPO` | waits for the checks, then merges | **only you** |
| 7 | `bash $TOOLS/7-tag.sh $REPO` | waits for the checks on main, then tags the release merge by its hash and pushes the tag | **only you** |

- **Another release number:** set `VERSION` in `$TOOLS/settings.sh` before step 2. All steps use it. This was tried with 0.99.0 up to the tag.
- **A mistake in the release text after step 4, but before step 5:** correct your copy of `release-check.md`, delete the local release branch with `git -C $REPO branch -D release/0.98.0` (or your version), and start step 4 again. This was tried once, up to
  the tag. If you only start step 4 again, it changes nothing, and step 5 refuses commits added by hand. After step 5, ask the agent.
- `LOGIN` is your GitHub login. Without a name after it, step 1 signs nothing; `bash $TOOLS/1-sign.sh $REPO` shows what is signed. If you do not want the waiver, or want
  another prefix or severity, tell the agent before step 2: the branch then needs new commits and `settings.sh` new hashes.
- Each script stops at the first error. Before a signature, a push, a merge or the tag it prints what it will do and waits until you type a given word. It does so only in a terminal.
- **Steps 2 and 3 ask early what the later steps need:** the decisions; that the tag and the branch of the release do not exist yet; and a rehearsal of the three release commits with the ledger tests, the manifest and the packaging check. The
  rehearsal is made in a separate checkout and thrown away. Steps 5 and 6 ask again for the tag.
- Not knowable early: somebody else merges into main after step 3. Then step 4, 5 or 6 stops. The fixes are in main, but the release must be prepared again from the new main; ask the agent.
- Steps 2 to 7 refuse when main is not the expected commit; step 1 signs only locally and does not look at main. Each script refuses when the branch has more than your signatures after the reviewed commit. The hashes are in `settings.sh`.
- **Optional, between steps 2 and 3:** the job `ledger-evidence` was changed (part 5), and the pull request does not run it. To see it pass before the tag, start it on the pushed branch:
  `gh workflow run statistics-validation.yml --ref sci-fix/hep-ml-p0-release`. On main at `4fec5026a` it took 13 minutes. Without this it runs with the two new packages for the first time after the tag.
- A merge needs the check `checks-complete` and eight others by name, all finished and passed. A failed check that is optional on GitHub also stops the merge; look at it and rerun it, or merge by hand if you accept it.
- **A merge by hand has no guard.** On GitHub main has no branch protection and no rule set, and squash and rebase are allowed. So only the scripts keep a merge with failed checks, without your decisions or with squash from going through. Best is
  the merge commit that step 3 makes. If you merge by hand, use "Create a merge commit" (`--merge`), never squash or rebase, because the ledger names commits by hash and the later steps would refuse.
- GitHub deletes a merged branch. The scripts work with that; the branch in your checkout stays.
- After an interruption start the same step again. It looks first at what is done already and does nothing twice. A step that is killed hard can leave a folder `tmp.*` in the temporary directory; you can delete it.

**Decided too late.** If the pull request was merged without a needed decision, steps 1 to 4 stop and point to this paragraph. If you want to sign more after the merge, step 1 refuses and makes no commit; the release can go on without that signature.
In both cases a decision can still reach main before step 4 with a small second pull request:

1. `git -C $REPO fetch origin`, then `git -C $REPO switch --no-track -c sci-fix/hep-ml-p0-decisions origin/main`. If main has moved on after the merge, ask the agent first.
2. In `$TOOLS/settings.sh` set `BRANCH=sci-fix/hep-ml-p0-decisions`, and set both `MAIN_EXPECTED` and `HEAD_EXPECTED` to the commit of `origin/main`. Change `PR_TITLE` and `PR_BODY` to say what the pull request holds.
3. Start again with step 1, then 2 to 7. The first line of the list in `release-check.md` would name the second pull request for all eight entries, which is wrong: the first one
   brought the fixes. In your copy, before step 4, write the number of the first pull request in that line instead of `{PR}`, and add a line for the second one with the decisions it holds. The changelog and the advisories will also
   name the second pull request. The scripts cannot change that; correct it after the release in a separate pull request.

If an extra commit was made by hand on the local branch after the merge, it does no harm to step 4. To take it away: `git -C $REPO reset --keep <the commit at which the pull request was merged>`.

**What was tried, and how.**

- **With stand-ins only:** every step was run in a clone, against a second local clone in place of GitHub. `gh`, `git` and `python3` were wrappers: `gh` was fully simulated, `git push` and `git tag` were real but wrote only to the local clones.
  146 cases passed: a failing ledger test, no checks reported, a failed, cancelled or skipped check, main moved, a refused merge, a refused push, a wrong or missing confirmation, a tag at another commit, an interruption at seven places, an answer of GitHub that was lost, and the
  next start after it; a decision that is missing before the push and before the merge; a merge by hand without decisions, and the way out above up to the tag; a tag or release branch that exists already; a failing rehearsal; and incomplete copies of the scripts. In addition each single call of `gh`, `git` and `python3` in each step was made to fail once (315 calls). After a failure no later command signed, committed, pushed, opened, merged or tagged anything. The only exception is on purpose: a failed question
  about the checks is asked again.
- **With the real tools:** all 146 cases were run a second time; there one pass of steps 1 and 4 used the real ledger tests, advisory check, release manifest and packaging check on a release commit of 0.98.0, in a clone.
- **Read from the real GitHub, without a change:** the scripts' reading of checks and pull requests was compared with the finished pull requests 536 and 537 and with main. This found one wrong check name, which is corrected.
- **Repeated independently:** the reviewer repeated everything on the scripts as they were before the last corrections: `run_tests.py` 79 cases, `run_tests.py --full` 79 cases, `sweep.py` 229 calls that failed once each; no case was bad.
  The numbers above are for the final scripts.
- **Again after the merge with main at `4fec5026a`**, with the final hashes, the number 0.98.0 and the final text of `release-check.md`: 146 cases, 146 cases with one pass of the real local checks, the 315 calls that fail once, the
  13 cases of the corrected release text, and these 13 cases with the number 0.99.0. No case was bad. The scripts are the same as before.
- Test programs and output: `t2/release-test/`, `t2/evidence/release-steps-*.txt`.
- **Never tried against the real GitHub:** a push, opening a pull request, a merge, a tag, and waiting for checks that are still running.

If main has moved, merge it first (`git merge origin/main`) and check these files by eye. This was done for every release from 0.93.0 to 0.97.0:

| File | What happened | Resolution |
|---|---|---|
| `VALIDATION.md` | conflicts: both sides added sections at the end | first the sections of main, then those of the eight entries |
| `CHANGELOG.md` | conflicts; with 0.93.0 **no conflict was reported**, but the new entries landed in the section of the released 0.93.0 | the entries stand in a section `Unreleased` above the newest release |
| `docs/evidence/sci-fixes.json`, the lists of claims and sources with their index, two test files of the advisories | conflicts with 0.96.0, which brought 81 entries, and with 0.97.0, which brought one | the entries of main unchanged, then the eight new ones |
| numbers of one source and two claims | main had given S2527, C2542 and C2543 to other texts | ours are now S2535, C2555 and C2556, in the lists and in the two S1 entries; nothing else in the entries changed |
| `docs/reference-inventory.*`, `tools/skill_scripts.json` | generated files, with conflicts | made again with their tools, the inventory after the merge commit exists, because it lists commits |
| `skills/hep-ml/scripts/compare_model_runs.py` | with 0.94.0, no conflict | checked: main adds two names to the list for `--status`, nothing else |

After such a merge the branch must be checked again, and `MAIN_EXPECTED` and `HEAD_EXPECTED` in `settings.sh` must be set to the new commits.

The advisory numbers did not have to change. If another branch takes numbers from 135 on before you push, the five numbers must change in the advisories, the ledger, `CHANGELOG.md`, `VALIDATION.md` and two test files.

## Part 5: what was tested, and what was not

All checks ran on the cluster, after the repair of fix 4 and the merge with main at `4fec5026a`. **They ran on two commits.** The complete run was on the merge, `acdfe993d`. One test failed there; it is corrected in the next commit,
`299ca6f85`, the head of the release branch. On the head only the parts in the third column were repeated.

- **The failure.** A test that came to main after release 0.94.0 requires that the CI job `ledger-evidence` installs every package that the evidence in the ledger needs. The entry BDT-WEIGHT-SCALE needs XGBoost and scikit-learn, and the job did not have them.
  Without the correction the tests of the pull request would have failed, and the job itself too, on the release tag.
- **The correction** changes two files, none of them a script of hep-ml: `.github/workflows/statistics-validation.yml` installs the two packages with the versions that `tests.yml` uses, and the test knows that `sklearn` is installed as `scikit-learn`.
  The changed test still fails when either package, or any of the other four, is taken out of the job, and gives the same answer as before (pass) for main's own job and ledger (`t2/ledger-evidence/check-test.txt`).

| Check | Merge `acdfe993d` | Head `299ca6f85` |
|---|---|---|
| static checks (31 checks; 2 for the command-line hosts skipped) | pass | pass |
| all unit tests, 17,880 tests, 463 skipped | **1 failed**, the one above | not repeated as a whole |
| tests without the optional AMS part | pass | not repeated |
| tests with XGBoost, scikit-learn and PyTorch required, 203 and 257 tests | pass | not repeated |
| behavior evaluations, 94 tests | pass | not repeated |
| hep-ml tests, tool tests with the ledger and advisory tests, and on the head also every other test file that mentions the CI files | the same failure | pass, 1,445 tests |
| the command of `ledger-evidence` for our eight entries, no skip allowed | not run | pass, 12 of 12 tests, 25 seconds |
| the same for the whole ledger | not run | 402 of 404 tests pass, in 15 minutes on one core (the time limit of the job is 60 minutes). The other two, evidence of main's entries, need ArviZ and pdg, which the cluster does not have |

The pull request changes a CI file, so GitHub runs the complete set on its final head. Step 3 waits for that and does not merge when a check fails.

Evidence: `t2/evidence/gates.txt`. The repair of fix 4 has its own studies and 52 broken variants of the script, which its tests all caught (`n1/one-sided/`).

Not tested:
- real experiment data; all studies are synthetic;
- GPU training, and versions of XGBoost and scikit-learn other than the pinned ones;
- the CI of GitHub for these commits, and an installation of the upload package. The job `ledger-evidence` with the two added packages has never run on GitHub: it runs weekly and on a release tag, not on a pull request;
- the example `examples/analysis-to-paper`: its stored output comes from release 0.54.0 and was not written again. A new run gives the same files before and after the fix;
- the studies with 240 and 6,371,846 cases were run at an earlier commit of the lane and not repeated, because the code they test did not change afterwards;
- a review by a physicist. All reviews so far were made by agents.
