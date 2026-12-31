# Train MLP, PFN and ParT-lite with one PyTorch trainer (lane D1)

## Background
`train_classifier.py` trains an MLP on CSV input only; `set_classifier.py` has PFN and ParT-lite but trains only on its built-in toy. There is no regression, no decorrelation, no treatment of default values, and a killed run starts again from zero. A default value of -999 in 5% of one feature lowered the test AUC from 0.789 to 0.684 without a message (task file, WP-O item 1).

## Objective
One command, `train_classifier.py`, trains the three models for classification and regression from the formats of the shared reader, with decorrelation, parameter columns, declared missing values, early stopping and exact resume. Present command lines keep their numbers.

## Scope

### In Scope
- Files owned and changed, all in `skills/hep-ml/assets/`: `train_classifier.py`, `training_data.py`, `training_models.py`, `training_loop.py`, `set_classifier.py`, `config.yaml`. Tests: `test_train_classifier_tasks.py`, `test_training_data_columnar.py`. Regenerated inventories if a gate asks for them.
- Interface provided: I7, version 2 with the addition "Values of the domain check". Interfaces used: I1 (reader), I6 (score columns).
- WP-D items 1 to 7 and 9; the points of the S1 review: 0/1 masks, keyword `n_event`, extra loss columns with `n_classes` 1, 2 and None.

### Out of Scope
- `inference.py` (lane D2), Parquet and ROOT inside the reader (lane O1), reference pages, multiclass calibration (Q2).
- DisCo and parameter columns for more than two classes or for a regression: refused with a message.

## Repository Context
- `training_data.read_events` reads CSV by itself today; `table_reader.py` has CSV and `.npz`, Parquet and ROOT come with O1. Until then a Parquet file is refused with the reader's message; the list columns of I1 are tested with arrays in the form that I1 fixes.
- Users of the modules: `test_training_pipeline.py`, `test_training_loop.py`, `test_trainer_oracles.py`, `test_audit_*.py`, `test_interfaces*.py`, `test_set_classifier.py`, `test_gpu_real.py`, `examples/ml-classifier-to-inference/run.py`.

## Technical Approach
1. Data: reader, particle arrays, missing values (fill = training mean, indicator columns), parameter values of background drawn per split from the signal of that split (joint draw, probability by net signal weight).
2. Models: `n_event` in both set networks; optional `output_offset` and `output_scale` in every model configuration, so that a regression gives values in target units.
3. Loop: in-memory batches in the order the DataLoader would give; patience; stop after an epoch; resume state in `last.pt`.
4. Losses: MSE, L1, Huber, quantile; cross-entropy plus DisCo on background in float32. With DisCo the selection value contains the penalty, and a reference run without it gives the sculpting before.
5. Test split: evaluated once, at the end. A run ended by `--stop-after-epoch` evaluates validation only.

## Deliverables
- Code, tests, the study `studies/trainer_study.py` with its result, the text of the CHANGELOG entry, `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance |
| --- | --- | --- |
| A1 | Existing tests of the pipeline | pass unmodified |
| A2 | Default MLP, 5 seeds, against the parent commit: mean test AUC | difference below the standard deviation over seeds; reported whether the score files are identical |
| A3 | PFN and ParT-lite, with and without event features: permuted particles, more padding, other padding values | atol 1e-5; an empty set gives a finite score |
| A4 | 6 epochs, stopped after 3, resumed, for `mlp` and `pfn` with dropout or event features and both loaders | model hash, epoch history, `test_scores.csv` identical; another total, option or sample is refused, exit 2 |
| A5 | DisCo toy with a mass-correlated feature, lambda 5 | JSD at 50% signal efficiency and dCor2 on test background each below half of the reference; rejection loss present |
| A6 | DisCo part of the loss against `hep_metrics.distance_correlation_sq` | 1e-5 |
| A7 | Parameter alone as only feature, held-out test split | AUC 0.5 within 3 standard deviations of the rank formula for one split; control: background left at one value gives AUC away from 0.5 by more than 10 of them |
| A8 | Regression on y = exp(0.8 x + 0.5 e), e normal | weighted mean of \|prediction / truth - 1\| over \|x\| < 1.5 at most 0.03: MSE against exp(0.8 x + 0.125), 0.5 quantile against exp(0.8 x); each against the other's truth above 0.08 |
| A9 | Losses against formulas written in the test and `scipy.special.huber`; signed weights | 1e-6 relative |
| A10 | Loader time per epoch, 200,000 rows, 20 features, batch 128 | at least 5 times lower than the DataLoader without workers; the same rows in the same order |
| A11 | 5% of -999 in one feature, declared as missing | test AUC within 0.01 of the sample whose gaps were filled with the training mean by the test; undeclared: more than 0.03 lower |
| A12 | Missing values: fill, indicators, order, sentinel of a float32 file, `training_missing_rate` | exact on a hand-made table |
| A13 | Masks: 0/1 integers equal booleans in every function; 2, -1, floats and text refused | exact |
| A14 | Truncation rate and cut on a hand-made table | exact |
| A15 | Extra columns with `n_classes` 1, 2, None | every row keeps its value; the net weight is counted per class for 2, in total for 1 and None |
| A16 | `ml-artifact` of a regression run | written and valid, with all four keys of `regression_validation`; closure filled with `--closure-data` |
| A17 | Checkpoints of all kinds | `metadata_problems` empty; loaded with `weights_only=True`; `load_model` gives the scores of the run |
| A18 | Bad input: every refusal | exit 2, one line, no traceback |
| A19 | GPU | `not-run`: no GPU approved |
| A20 | Training domain with a declared sentinel -999 far outside the range, table and event features of sets | equal to the domain of the filled values; range without the sentinel; without a declaration unchanged against the parent |
| R1 | Reported only: time and peak memory of the largest input | - |

- Seeds: 1 to 5 for A2; the others are fixed in the tests.
- Broken variants that must be caught: resume without the loader generator, without the random states, without the patience counter; DisCo on all events; quantile loss with the sign exchanged; fill value from all rows; indicators standardized; domain from the stored sentinel; parameter drawn uniformly over the grid; mask cast with `bool`; event features ignored; in-memory batches without shuffling.
- Gates G1 to G9 and ACC. G3 torch and readers.
- Core-hours: 20 for the lane, gate jobs included. Study about 1.
- At most three fix rounds; then stop and report.

## Validation
- The two test modules on the login node; lane-level G2 with the importers of the changed files, G1 and G3 as jobs; the study as one job at the commit under test.

## Open Questions
- None that blocks.

## References
- Task file: WP-D, WP-O items 1 and 2, Sections 3.5, 3.6, 4.2, 4.3; `interfaces.md` I1, I3, I6, I7.
