# Join the split test, the table readers and the sentinels (join JN-6)

## Background
Fix N1 gives one split test, which `check_training_inputs.py` (O1), `correct_inputs.py` (Q1) and `generative_report.py` (I) call; they were built against a fixture of it.
Reviews of F2, JN-1, JN-3, JN-7 and Q1 left small faults: `apply_bdt.py` cannot read three inputs that `train_bdt.py` takes, the rule for sentinels exists twice and
`apply_bdt.py` follows neither copy, and honest time stamps in bursts can be refused.

## Objective
Every row that uses the split test holds with the real one; trainer and scoring tool read the same tables by the same code and take the same numbers as missing; every item of the
list of this join is done with a test, or not done with a reason.

## Scope

### In Scope
- `assets/table_reader.py`: Parquet folders, short names of leaves, RNTuple fields with a dot, refusal of late branches, forms of a sentinel; `assets/bdt_inputs.py`,
  `assets/training_data.py`, `assets/bdt_evaluation.py` use them. `scripts/apply_bdt.py`: these inputs, the sentinel rule, near misses in bursts.
- `scripts/correct_inputs.py` without the fallback; `assets/inference.py` (undecided map); `assets/bdt_records.py`, `scripts/train_bdt.py` (texts); two reference pages.
- New tests: `tests/skills/hep_ml/test_join_split_test.py`; tests of the changed files in their modules.

### Out of Scope
- `domain_shift_report.py` with its page and tests (FIX-2), `generative_report.py` (lane I), `search_hyperparameters.py`, `compare_model_runs.py` (JN-4). Rows of lane I run only
  if it is merged before the gates. Items of Q3 only if Q3 is on the base.

## Repository Context
- Interfaces I1, I2, I3, I5, I7. Base: train 23, f1198dd7c.

## Technical Approach
1. Near misses: count the repetitions of names always, unless most new names are near misses. The rule comes from review 2 of JN-1, tried there on bursts and doublets; so it is tested here on
   two structures that nobody tuned on.
2. One implementation of each form of input in `table_reader.py`; the trainer keeps only the conversion of values that the shared reader refuses.
3. One function for the forms of a sentinel in `table_reader.py`. `apply_bdt.py` uses it when the run records `single_precision`; an older run keeps its rule.

## Deliverables
- The changes; `studies/`; `state.yaml` with one line for each item of the list; `changelog.md`.

## Acceptance Criteria
All limits are fixed here, before the first run.

| Id | Check | Expected value and tolerance |
| --- | --- | --- |
| M1 | Honest stamps cut to milliseconds, and to tenths: bursts 100/100,000, 30/100,000 (40 seeds each) and 300/1,000,000 (12 seeds) | refused in at most 1 of 40, and 0 of 12 |
| M2 | The same with structures not used to find the rule: trains of 2 to 20 events 0.2 ms apart, and gaps with a power-law tail; 100/100,000, 40 seeds, microseconds, ms, tenths, whole seconds | refused in at most 1 of 40 in every case |
| M3 | Training names with noise of 0.3 to 0.9 `t`: alone, and among 100,000 new uniform stamps, 40 seeds | refused in all. With 3 rows for each event the number refused is reported before and after the change, without a limit |
| R1 | One table as file and as Parquet folder (with hive partition), as split branches with short names, as RNTuple with dots: `train_bdt.py` and `apply_bdt.py` | folds, scores and flags equal as text to those of the plain table |
| R2 | A late branch (ROOT 6 file, 1 and 20 of 60 rows), alone or beside others, in every chunk size, `read_table`, `iter_table`, `read_cells`, both BDT tools | refused, exit 2, column named; the other columns read as before |
| R3 | Results of base and head: `iter_table`, `read_table`, `read_cells` on every format and `read_events` on every format and folder; `apply_bdt.py` with an old run (no `single_precision`) and with a new one, tables without a sentinel in another precision | bit-identical arrays, types and CSV output |
| R4 | Reading 200,000 rows, 20 features, CSV, `.npz`, Parquet, TTree, RNTuple, 5 alternating pairs: median time and peak memory, head against base | each at most 1.10 times the base; a format above it is measured once more with 11 pairs, which decides |
| S1 | Forms of a sentinel: the tables of the tests of JN-3 and JN-7, and 5,000 random numbers | equal to both old functions, exact |
| S2 | Training sample with the sentinel in double precision and sample in float32, and the reverse with the short decimal, through both tools | scores equal to those of the sample with NaN; one warning; an older run: exit 2 or the warning as before |
| T1 | WP-Q "Correction" (A1 of Q1) with the real split test in the normal test run | \|AUC - 0.5\| falls by at least 5; the reason `not-available` is gone |
| T2 | The split test inside `correct_inputs.py` and `check_training_inputs.py` against a direct call of `domain_shift_report.split_test` with tables cut by the test | equal in every field |
| T3 | WP-O "Leakage", split and source, real split test: a label copy of the split and of the source found; clean: one file per process, groups of two rows, one-class and mixed groups | found: exit 1; clean: 0 findings |
| T4 | WP-I "Null", "Localized fault", "Low power" | run if lane I is merged, otherwise "not run" |
| W1 | Undecided log-odds after a two-class map, 60 evaluation events; and a map that is decided | the text "does not decide" once; none |
| W2 | One-class warning: a feature filled in k of 2,000 events at random, two equal classes, 2,000 toys for each k from 1 to 30 | at most 1% for every k; a feature filled in 200 events of one class only: always |

- Each changed line that decides something has a broken variant that a named test finds. Gates G1 to G9 and ACC.
- Core-hours: 12 declared, 15 hard limit (G2 5, G1 1, G3 3, studies 1, variants 1, repeats the rest). At most three fix rounds.

## Validation
- The test modules of the changed files, `studies/`, G1 to G3 as jobs. Pilots are named in `state.yaml`.

## Open Questions
- None that blocks.

## References
- `docs/dev/hep-ml/hep-ml-task.md`: Joins, WP-O, WP-Q, WP-I, fix N1. Reviews: JN-1 round 2, JN-3 round 2, F2 round 3, JN-7 round 1, Q1 round 4.
