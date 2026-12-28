# Check a training table before training, and read Parquet and ROOT tables (lane O1)

## Background

5% of -999 in one feature lowered the test AUC of `train_classifier.py` from 0.789 to 0.684 without a warning (task file, WP-O). A copied
label, a duplicated event or a variable that only simulation fills give a good AUC and a useless model. No tool looks for them before a training.
The shared reader has CSV and `.npz`; the trainers and appliers of other lanes also need Parquet and ROOT.

## Objective

`check_training_inputs.py` names every sentinel, constant or class-only feature and leak it finds, and says which probe could not run;
`table_reader.py` reads the four formats under interface I1 without a change of an id.

## Scope

### In Scope

- Files owned: `skills/hep-ml/scripts/check_training_inputs.py`, `skills/hep-ml/assets/table_reader.py`; the section "Input checks before
  training" of `references/ml-analysis-training-and-data.md`; the tests `test_check_training_inputs.py`, `test_table_reader.py` and
  `test_table_reader_columnar.py`.
- WP-O items 1, 3 and 4, and the shared reader. Interface provided: I1. Interfaces used: I5 (split test), I4 (reads a manifest).

### Out of Scope

- `missing_values` in the trainer (D1), hash splits (O2), the split test itself (N1).
- A change of the data: the tool reports, it repairs nothing.

## Repository Context

- `core/status.py` (exit codes), `check_split_integrity.canonical_key` (one text form of ids), `assets/hep_metrics.py` (weighted AUC).
- `domain_shift_report.split_test` is not in the integration branch yet. Unit tests use a small stand-in that keeps I5; the studies use
  the file of commit b8823a69a, read with `git show`; the merged one is tested in JN-6. Without it a split probe is `not-run`.

## Technical Approach

1. Reader: Parquet (pyarrow) and ROOT (uproot) into one internal form (flat values, nulls, row lengths), then one conversion for both.
2. Sentinels, three rules on the exact values of a feature: a usual default value (nines, -1, limits of number types) outside the range of the
   rest; a repeated value further from the rest than the rest is wide; in a feature that is not integer, a value at least 20 times
   as frequent as the values next to it. A value can be declared as missing or as real, and is then no finding.
3. Constant and class-only features; AUC of every feature and of its missing flag, one class against the rest.
4. Permuted labels: a 1-nearest-neighbour classifier, because it memorizes, so an event on both sides of a fold shows at once, with the closed
   form AUC = 1/2 + q/2 for a share q of rows with a copy in the training folds. Whole groups are permuted if each has one class, otherwise
   whole events. Mean of the per-fold AUCs, repeated permutations.
5. Split and source from features with I5, by group; sources only within one class and one process. The tests share the error rate.
6. Content hash of the features for one event under several ids; events in several groups and groups in several splits by comparison of keys.

## Deliverables

- The two product files, the page section, the three test modules.
- In this folder: this card, `state.yaml`, the studies, the texts for CHANGELOG, README and the capability matrix.

## Acceptance Criteria

All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance |
| --- | --- | --- |
| R1 | Ids "007", 2^53 + 1, the limits of int64 and uint64 from Parquet and ROOT, `read_table` and `read_cells` | exact |
| R2 | Nulls: `read_cells` None; `as_stored` refused with column and row, also in a later chunk; float NaN; integer refused; integers next to a null keep their last digit | exact |
| R3 | List columns, empty rows included: object array, one array per row, no padding | equal to the lists written |
| R4 | Chunks joined equal the table for sizes 1, 7, all, None, across row groups and baskets; no chunk larger than asked; a table without rows gives one empty chunk | exact |
| R5 | Same table in the four formats gives the same arrays; ROOT also equal to uproot's own `library="np"` | exact |
| R6 | Cut and garbage files, missing or repeated column, unsupported types, no or several trees without `tree` | `TableError`; a missing package `MissingDependency` |
| S1 | 5% of -999 in one of 5 features, 20,000 rows | one finding, with feature, value and exact fraction |
| S2 | -1 in a positive feature, two sentinels in one feature, a clipped maximum, a spike far from the rest | each found |
| S3 | Clean features: falling spectrum with a real peak (float64, float32, rounded to 1/10 and 1/50 of the peak width), counts, charge, flags; 200 toys | no sentinel finding in any |
| L1 | Label copy, duplicated events under other ids, simulation-only flag, 100 toys each | found in all |
| L2 | Clean samples: one file per process; groups of two rows; mixture of one-class and mixed groups; 400 toys each, 5% nominal | at most 10% false alarms in total (the limit of row N2 "size"), at most 1% from the permuted labels, none from the checks without a test |
| L3 | Permuted labels with a share of the events present in two folds | mean AUC 1/2 + q/2 within 0.01 |
| L4 | Negative control: labels permuted within groups on the clean mixture | mean AUC above 0.52, so that the rule matters |
| L5 | Split by row in grouped data with run offsets against split by group: group test on the clean split | false alarms at most 10% over 400 toys; a split by a feature is found in 95 of 100 toys |
| L6 | Source probe: shifted file inside one class and process found in 95 of 100 toys; without a declared process it does not enter the verdict | as stated |
| C1 | Bad input exit 2, missing package exit 3, probe that cannot run exit 3 with `verdict: inconclusive`; strict JSON; no traceback | exact |
| C2 | 1,000,000 rows with 20 features: time and peak memory | reported only |

### Added for review round 1, before the first run of these rows

| Id | Check | Expected value and tolerance |
| --- | --- | --- |
| S4 | Declared and usual default values in float32 (-999.9, -99.9, -999.99, -9999.9, -9999.99, -1e30, the limits of the types) | the declared rows, exactly; the nines as `usual-default` |
| S5 | Codes and ratios without a default, 60 tables of 2,000 or 20,000 rows each: charge in {-1, 1, 2, 6, 8, 26}, layer in {-1, 1, ..., 4}, mass points 200 to 600 and 2000, particle codes with a nucleus | no finding in any |
| S6 | Ratio of two Poisson counts (means 5 and 8), 60 tables | a finding in at most 5% |
| L3b | A share of the events twice under other ids, 40 toys | permuted labels: mean AUC 0.5 within 0.01 (it does not see them); `duplicates` finds them in all; shifted by 1e-9: found by no check (stated on the page) |
| L7 | Separation without order, features without relation to the label: Cauchy, log-normal with sigma 3, zero-inflated, counts, codes, 1% flag, integers up to 2,000, run offsets; signed and heavy-tailed weights; 300 toys | no finding; mean of each feature 0.5 within 0.003 |
| L8 | Two centred normal distributions with width ratio r, 20,000 rows; optimum AUC (2/pi) atan(r), rank AUC 0.5 | mean within 0.003 of the optimum at 0.985 and 0.995; flagged in at most 5% of 100 toys at 0.985 and in at least 95% at 0.995 |
| L9 | The two examples of the review (code +-11 against +-211; near 0 against near +-5), 100 toys each | found in all |
| L10 | Chance bound exp(-m KL(a, 1/2)) of the separation, m = 16 rows of the smaller class, no relation to the label, 20,000 toys | share of toys at or above a = 0.7, 0.8, 0.9 not above the bound |
| P1 | A requested check that compared nothing or only a part of the table | status `incomplete`, exit 3, and an entry in `not_run`, unless there is a finding |

Rules fixed with these rows:

- Separation without order: 5 folds by group; every value is a bin if there are at most 1,000 distinct values with 10 rows each on average,
  otherwise 100 bins of equal content (20 rows at least); missing values are a bin. Score of a bin: weighted class share in the training
  folds. Mean over the folds of the weighted AUC. Flagged from `--max-feature-auc` (0.99) on, if (number of features) x (number of class
  questions) x exp(-m KL) is at most 0.001; m is the effective number of rows of the smaller class, or of groups if each group has one class. A
  feature above the limit for which chance is not excluded makes the check incomplete.
- Split check: incomplete if more than 1% of the rows have no split. Below that their number is reported.
- Sources: a requested comparison (`--source-column`) is incomplete if any class and process has one source only (changed in round 2). Several files without that option
  are compared if there is something to compare; one file per process is then no failure of a check. The toys "one file per process" of
  row L2 therefore give three files and no source column. This replaces their first form, which asked for the comparison.
- (Replaced in round 2.) A spike must also stand out 6 times more than the fifth strongest value of the feature (see the note on S6). -1 is no default in whole numbers that have 1 but not 0.
  In a feature with fewer than 50 distinct values that repeat 10 times on average, only a negative value counts as a far spike,
  unless the others are the whole numbers from 0 on with at most 20% left out (counts; this exception was added before the first run,
  because a unit test, 1000 among counts, showed the loss).
- Note on S6. The first run, with 4 times instead of 6, failed: 5 of 60 tables. The tolerance stays. The factor 6 was chosen on 1,200 other
  tables (three pairs of means, own seeds: at most 2% per setting) and all rows are run again. S6 then also has 300 tables that no earlier
  run used, with the same limit.
- All rows S1 to L6 and C2 are run again, since the script changes.

### Added for review round 2, before the first run of these rows

| Id | Check | Expected value and tolerance |
| --- | --- | --- |
| S7 | 1 to 8 default values at 2% or 5% of the rows each, 20,000 rows, inside and outside the range of a normal and of a positive feature, 100 tables per setting | all values are findings in at least 95% of the tables, per setting |
| S7 | Defaults a rule lets through: -1 in a count that starts at 1, one value inside a feature of many whole numbers, an extra 0 in a ratio of counts, at 2% and 10% | in `values_to_check` in all tables; -5 in a ratio is a finding in at least 95% |
| S8 | Ratios of Poisson counts without a default, means 5/8, 3/5, 8/5, 10/12, 20/30, 30/50, 3/20, 50/60, and the fraction of hits used; 2,000 and 20,000 rows; 100 tables per setting | a finding in at most 5% of the tables, per setting; the share with a listed value is reported and stated on the page |
| L11 | Ten run offsets without relation to the class; 8, 12, 20, 40 runs of one class, or with 1 of 200 rows of the other; 100 tables each | a finding in at most 1%; a noisy label copy is a finding in all tables with 40 runs, and a finding or in `may_be_chance` in all others |

Rules fixed with these rows; they replace the rule on the fifth strongest value and the note on S6:

- A rule may lower the rank of a value that stands out, it never hides it. Such a value goes to `values_to_check` with its share, the rule that
  let it through and the options that declare it. If there is no finding but such a value, the exit code is 0 and the verdict is `values-to-check`,
  not `no-problem-found`.
- A feature repeats values by construction if at least 5 values are weak spikes (3 to 20 times as frequent as the 20 values next to them, and
  repeated). Only there a spike is listed and not a finding, unless it is negative and the rest is not. Limits chosen on 240 tables with
  own seeds, checked on 12 more.
- A repeated negative value below a feature that is otherwise not negative is a finding (listed only, if the others are whole numbers).
- `implausibly-strong` has the chance bound too, with a factor 2 for the two directions. The number of independent rows is the effective number for
  the weights divided by 1 + (rows per group - 1) x (intraclass correlation of the class), so groups of one class count once.
- Permuted labels on a part of the rows are named in `sampled`; exit 0 stays. A class and process with one source is named in
  `not_in_verdict`; only if no class and process has two sources is a requested comparison `not-run`.
- `--accept-features` covers the value of a feature, its separation and its missing flag.
- All toy rows and C2 are run again.

- Broken variants the tests must catch: ids through float; nulls of an `as_stored` column turned into NaN; offsets of a sliced list
  column ignored; sentinel rule without the neighbour comparison; labels permuted within groups; row-wise folds; sources
  compared across processes; duplicates compared without ids.
- Seeds: toy i of configuration c uses `SeedSequence([20261229, c, i])`; the result does not depend on the number of tasks.
- For the added rows also: declared values compared in float64 only; bins fitted on the tested fold; folds by row; bound without the number of
  features; rows without a split not counted; one-sided handling of a class without weight.
- Core-hours: 30, gate jobs included.
- Fix rounds: at most three, then report.

## Validation

- The three test modules with the pinned environment; the studies as job arrays, first with 1/20 of the toys.
- G1 to G9 as in Section 3.6 of the task file; G3 also with `--require pyarrow,uproot,awkward,pyhf` for the reader modules.

## Open Questions

- None that blocks. A null list (a row without a list, not an empty one) has no rule in I1; it is refused outside `read_cells`.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-O, fix N1, Sections 3.5, 3.6, 4; `docs/dev/hep-ml/interfaces.md`, I1, I4, I5.
