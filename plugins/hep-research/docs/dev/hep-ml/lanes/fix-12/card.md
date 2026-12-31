# Detectable effect at the chosen level, and constant columns (repair unit FIX-12)

## Background
Older fault 7 of the first sign-off pack: for scores per seed, the detectable effect of `compare_model_runs.py` was that of 95% at every `--level`. In addition, a CI failure showed that the standard deviation of
equal numbers is 0 or about 1e-15 of their size, depending on their last digit, their count and the processor. So a test "standard deviation above 0" is no test for a constant.

## In scope
- A: the detectable effect of scores per seed; the state of audit item B1 (`student_t_quantile`).
- B: every standardisation and every test for a constant in hep-ml: wrong result shown or not, one shared rule for those that are wrong.

## Out of scope
`check_surrogate_domain.py` (FIX-10), `train_bdt.py`, the `bdt_*` files and `hep_metrics.cell_resample` (FIX-11).

## Approach
- A: the factor for the level is computed from the interval that the script uses, Student's below 10 seeds and the bootstrap from 10 on. The table of 95% stays, and the ratio of the two factors is applied to it.
  So the default level keeps its numbers, and there is no jump at 95%.
- B: `table_reader.varying`: a column varies when its largest and smallest value differ by more than 1e-14 of their size and by more than 1e-150; integers are compared exactly.

## Results
| Check | Result |
| --- | --- |
| Share of 1,000 toys in which the reported effect is found; 3, 5, 9 seeds; levels 0.68 to 0.999 | before 3% to 100%, now 77% to 83% (`studies/level-before.json`, `level-after.json`) |
| The same with 10 to 40 seeds | before 32% to 99%, now 78% to 91%; 80% to 90% at the default level, as before |
| Factors against `scipy.stats.nct` | 2e-3 below 10 seeds (the table has three digits), 1e-4 for the ratio to 95% |
| B1 | closed by FIX-9: quantiles beyond 1000 are right, a tail below 1e-12 is refused. Nothing to do |
| Broken variants | 40 of 40 noticed (`broken-variants.json`) |

## After review 1
- Scores per event had the fault of part A too, in 0.98.0 to 0.100.0. 09a47b23e repaired it in 0.101.0 without a record. It has an entry of its own, because it is another fix.
- The best-of-N difference of arms that are equal up to rounding is 0, so the remark on it no longer appears.
- A column with a range below about 1e-150 counts as constant: before, 1e-163 gave a stored std of 0 (never released).
- `apply_standardization` warns about a stored std below 1e-9 of the mean. The review named 1e-14; with a million rows the rounding is 1e-11.
- SciPy, SymPy, scikit-learn, exact fractions and decimal numbers are the oracles now; each has a parent record.

## After review 2
- The large tables, the two reports and OmniFold are repaired, each with a test that failed before. The old limits stay beside `varying`, so nothing that was refused before is accepted now.
- 282 of 300 random tables give the same standardisation byte by byte; the other 18 have a constant column in single precision, which is refused now (the trainer reads double precision). 40 random pairs of samples give the same numbers in both reports and in the OmniFold tests.
- The warnings about stored models leave out a std of exactly 1, and say what to do when the feature did vary.
- No trainer fits its standardisation in parts: the tables are read whole, only `inference.py` reads in parts. The standardisation uses no weights.

## After review 3
- `omnifold_train.detector_tests`: two different constants always fail. Before, the mean was tested only if rounding gave an error above 0, and 13 of 120 pairs of samples passed. In the reviewer's runs other checks ended the run.
- The warning of `inference.py` about a feature without a training range asks for a small stored std too, and names the floor of releases before 0.10.0.

## Part B, place by place
| Place | Finding |
| --- | --- |
| `set_classifier.fit_standardization` | **Wrong.** Constant 0.1, 1/3, 91.2 or 1e5 + 0.1 in 1,000 or 5,000 particles: spread 1e-14 of the value, so a new particle with 1.1 times the value gets 1e12 to 2e13; with 0.5 it gets 0.05 |
| `omnifold_train.TorchTrainer` | **Wrong** for a feature that is constant in the training rows only: margin 4e10 to 9e11 for 1.1 times the value, 4e4 to 9e5 for one part in 1e7. With 0.5: below 0.1 |
| `train_classifier.py --protected-column` | **Wrong.** A constant column was refused with 0.5 and accepted with 0.1 (1,000 events), so the run ended with "ok" and a penalty that does nothing |
| `waveform_regressor.train_regressor` | **Wrong.** The same for constant waveforms in double precision (not in single precision or integers) |
| `score_systematics.check_match` | **Wrong warning.** Equal scores 0.1 of independent samples had "the correlation 1.00", a constant against a variable "0.00"; none with 0.5 |
| `correct_inputs.Domain` | **Wrong count.** A row with another value of a constant condition counted as "in a sparse region" too, or not. The share of rows out of domain is the same |
| `calibration.log_odds_change` | **Wrong verdict** for a map that changes scores by rounding only: "worse" in 100 of 100 toys with an offset. Shown for the function; no run of the script is known in which a fitted map is that close to no change |
| `compare_model_runs.compare` | **Wrong verdict**: 0.3 against 0.1 + 0.2 for every seed gave "better" |
| `correct_inputs`, the three standardisations | Harmless: the trees cannot split on a constant, and the linear part cuts inputs to the range of the training. Corrected values are the same bit by bit for 1.1 times the constant |
| `domain_shift_report.py`, `hidden_groups_test` | Harmless: at a cut above all values the share is a sum divided by the same sum, exactly 1. For its other tests see the lines below |
| `sbi_diagnostics.py`, both places | Harmless: a constant data column gives no finding for six constants and six sizes, and a column with one bin is not used in any case. `folded`, `rank_shape` and `chain_ranks` have a limit or half-integer ranks |
| `training_data.fit_standardization` (event and particle features) | **Wrong for large tables.** The first judgement, "harmless, limit relative to the size", was made with few rows. The rounding of the standard deviation of two or more columns passes that limit of 1e-12 for 100000.1 with 100,000 rows, 91.2 with 150,000 and 0.1 with a million. A value 1.1 times the constant then becomes 5e9 to 5e10, one in single precision 1e3 to 2e4 |
| `generative_report.distances` | **Wrong numbers for large tables**, no verdict. A constant of a million rows counted as a feature: the Frechet distance to its copy in single precision was 3e6 instead of 2e-6 |
| `domain_shift_report.py`, `_Design`, `_correlations` | The constant entered as rounding: the AUC of the classifier test changed in the tenth digit at most, no verdict. Shared rule all the same |
| `waveform_regressor.py`, targets | A constant target of a million pulses was accepted; the training then stopped without a finite loss, so no result was wrong |
| `omnifold_train.detector_tests` | **Wrong verdict**, in small tables too: the mean of a constant in both samples was 60 to 110 "errors" apart, for all five constants tried (20,000 and 5,000 events); a run with the constant 0.1 ended as `inconclusive` |
| `omnifold_train.convergence` | **Wrong verdict, rare**: in 50 of 1,500 toys the constant was named as not converged |
| `training_data.domain_warnings` | A constant in the record of an earlier trainer could be named as part of a relation (read in the code and from the size of the rounding, not run); the stored range decides now |
| `correct_inputs.py`, constant feature | Harmless with a million rows: 1e-14 against a limit of 1e-12, because least squares removes the mean again |
| `domain_shift_report.py`, `auc_test`, `rank_sum_test`; `sbi_diagnostics.py`, `computed_from_truth` | Harmless with a million rows: no difference for equal scores, no finding for a constant column |
| `train_classifier.py`, regression target | Harmless: limit 1e-5 |
| `training_data.training_weights` (cells) | Harmless: differences of equal numbers are exactly 0 for every scale |
| `train_emulator.py` | Harmless: a component of rounding size is multiplied by its own size again |
| `check_training_inputs.py`, `search_hyperparameters.py` | Harmless: the spread is reported, or a second limit decides |
| `bdt_weights.py`, `bdt_records.py`, `check_surrogate_domain.py` | Harmless: they compare the largest and the smallest value, or have a relative limit |
| `bdt_evaluation.py`, `signal_sigma == 0` | **Wrong, not repaired here** (FIX-11): see [follow-ups.md](follow-ups.md) |
