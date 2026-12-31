# Serve every model of the trainer with inference.py (lane D2)

## Background
`inference.py` rebuilds one model class (the MLP), reads CSV only and applies a calibration to two classes only. Lane D1 adds set models, regression, missing values and more table formats to the trainer; lane Q2 adds temperature and vector scaling for more classes. Lanes E and L read scored samples (I3).

## Objective
One command scores a sample with any checkpoint of `train_classifier.py`, applies its calibration, checks the training domain on the `domain_features` of the checkpoint, and writes a scored sample that fits I3. Checkpoints of the present trainer give the same scores as before.

## Scope

### In Scope
- WP-D item 8; the calibration call of WP-Q item 3.
- Files owned: `skills/hep-ml/assets/inference.py`, `tests/skills/hep_ml/test_inference_set_models.py`, this folder. Shared lines on record with `allow`: the CHANGELOG entry and regenerated inventories.
- Interfaces used: I1, I7, I8 (version 2, with "Values of the domain check"). Interface provided: I3.

### Out of Scope
- The trainer modules (D1), the calibration fit (Q2), Parquet and ROOT in the reader (O1). Their real combination is JN-3.
- `--external-scores`: same behaviour; it does not write the I3 file.

## Repository Context
- `skills/hep-ml/assets/training_data.py`, `skills/hep-ml/assets/training_models.py`, `skills/hep-ml/assets/training_loop.py`: preprocessing, summary features, `build_model`, `predict`.
- `skills/hep-ml/assets/table_reader.py`: reading. `skills/hep-ml/scripts/check_surrogate_domain.py`: domain model.
- Present users: `tests/skills/hep_ml/test_training_pipeline.py`, `test_audit_domain_method.py`, `test_train_bdt_extensions.py`, `test_assets_smoke.py`, `test_gpu_real.py`.

## Technical Approach
1. Read the table in chunks through the shared reader: numbers as float64, ids, mask and kept columns as stored.
2. Take out the rows with a non-finite event feature that is no declared sentinel, or a non-finite real particle. They get an empty score and count as out of domain. Then call the shared functions on the other rows.
3. Domain check on exactly `domain_features`; for sets through `summary_features`. Event values enter after the step `missing-values` and before `standardize`, particles as stored.
4. Report the rate of declared sentinels per feature beside `training_missing_rate`, and warn when the checkpoint lacks it.
5. Build the model from its configuration and score with `predict`; a regression gives the raw output.
6. Two classes: temperature, Platt, isotonic as before. More classes: the formula of I8, refused unless the class names equal the labels.
7. New option `--scored-sample FILE` with `--keep-columns` writes I3 and its sidecar. `--output` keeps its present form, in which `score` is the calibrated score, so that existing calls keep their meaning.

## Deliverables
- The script, its test module, a CHANGELOG entry, study script and gate evidence.

## Acceptance Criteria
All tolerances are fixed here, before the first run.

| Id | Check | Expected value and tolerance | Expected value comes from |
| --- | --- | --- | --- |
| C1 | Checkpoints of the present trainer, two and four classes, 4,000 rows: rows of parent and new script | identical ids, scores, flags and reasons | parent commit |
| C2 | The same with 20,000 rows | scores within 1e-6, everything else identical | parent commit |
| C3 | The same with a two-class calibration of each method | within 1e-6 | parent commit |
| C4 | MLP score | 1e-5 | forward pass written in NumPy from the weights |
| S1 | PFN and ParT-lite scores of padded and truncated sets | 1e-5 | the network called event by event, without padding, on particles cut by hand |
| S2 | Another order of particles below the cut, wider padding, values in the padding | 1e-5 | symmetry |
| S3 | Event without particles | finite score | definition |
| S4 | Third input: event features, after preprocessing | 1e-6 | sum formula of a small registered model |
| N1 | Rows with NaN or infinity in a feature or a real particle | empty score, flag 1; all other scores as without these rows (1e-6) | invariance |
| N2 | NaN in the padding | scored | definition of I7 |
| D1 | Flags for `domain_features` in another order, a subset, and summary features | exact | ranges evaluated by hand |
| D2 | Particles beyond the cut change `multiplicity` and `sum` | exact | closed list of I7 |
| M1 | Declared sentinels, with a reference of the step written from I7; missing rates | 1e-5, exact flags and rates | hand calculation |
| K1 | Calibration for four classes, temperature and vector | 1e-9 | `apply_class_calibration` of the shared checks, and one case by hand |
| K2 | Wrong labels, two-class file for four classes and the reverse, other model, T <= 0, wrong length | exit 2, nothing written | I8 |
| O1 | Scored sample for two classes, four classes, sets and regression | `scored_sample_problems` is empty | I3 |
| O2 | Kept columns | cell text as in the file, also `007` and 9007199254740993 | input file |
| O3 | Reserved, repeated or missing kept column; repeated id; no id column; output onto an input | exit 2, nothing written | I3 |
| R1 | Regression | raw output, no clipping to [0, 1], 1e-5 | NumPy forward pass |
| L1 | List columns (object arrays as I1 describes) and integer masks | same as the padded table, 1e-6 | invariance |

- Every defect of the list in the broken-variants study must be caught by at least one test.
- Largest input: 1,000,000 table rows and 200,000 sets of 64 particles; time and peak memory are reported, no limit.
- Core-hours: 12, gate jobs included. At most three fix rounds.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_inference_set_models`; the present tests unmodified.
- The comparison with the parent commit in a job. Gates G1 to G9 and ACC.

## Open Questions
- None that blocks. The question on declared sentinels in the domain check was answered by the orchestrator (step 3).

## References
- Task file, WP-D, WP-Q item 3, WP-O item 2; `interfaces.md` I1, I3, I7, I8; `skills/hep-computing/assets/task-template.md`.
