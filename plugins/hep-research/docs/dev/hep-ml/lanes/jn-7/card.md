# Speed, memory and same answer of the BDT trainer with lanes B1, B2, C2 and F2 (join JN-7)

## Background

B1, B2, C2 and F2 changed `train_bdt.py` at the same time, each against its own parent. Speed, memory and equality of the results count for all four together,
against the commit of S2 from which they started. The notes of their reviews that concern another lane's file were collected for this join.

## Objective

The rows "Same answer", "Speed" and "Memory" of WP-F hold for the four lanes together, and every collected note is done with a test, or not done with a reason.

## Scope

### In Scope

- `assets/bdt_inputs.py`, `bdt_evaluation.py`, `bdt_records.py`, `scripts/train_bdt.py`; their tests; the page `multivariate-analysis-bdt-nn.md`; the lines of the
  trainer in `README.md` and `docs/capability-matrix.md`.
- New: a class of tests for all lanes in one run in `test_bdt_inputs_and_backends.py`; `same_answer.py`, `speed.py`, `broken_variants.py` here.

### Out of Scope

- `apply_bdt.py` (sentinels, three input forms): JN-6. `search_hyperparameters.py`, `compare_model_runs.py`: JN-4. Network tools: JN-3. The row "Resampling": lane F1.

## Repository Context

Parent of all comparisons: 637acef1a, the product head of S2. Interfaces I1, I2, I7, I9.

## Technical Approach

1. Sentinels follow the rule of `training_data.is_sentinel`; the run summary says so (`single_precision` in the preprocessing step), so that `apply_bdt.py` can tell
   older models apart.
2. Before anything is read, the run refuses inputs and links at the places where it writes.
3. Texts of B1, B2 and C2 go into the docstring and the page.

## Deliverables

- The changes above, `state.yaml` with one line per collected note, `changelog.md`.

## Acceptance Criteria

Fixed before the first run.

| Check | Condition |
| --- | --- |
| Same answer, all cases of S2's `compare_outputs.py` | A run that S2 ended with exit 0 ends so here, with byte-identical `fold_manifest.json`, `scores.csv` and models, and equal selection, test metrics, importance, cuts and efficiencies. A run that S2 did not finish does not end with exit 0 |
| Same answer, 30,000 events, both weight signs, two backends, with bins, domain models and a declared sample kind switched on | As above; importance with `"all"` |
| Speed | 200,000 events, 20 features, 2 folds, depth 4, 100 trees, `domain_events` 0 on both sides, 2 threads, median of 5 alternating pairs on one node: at least 2 times faster than S2. Depths 3 and 6 without a gate |
| Domain models | Their time as a line of its own: the same program with 10,000 and 0 `domain_events`; no gate |
| Memory | 5,000,000 events, 20 features, default settings: peak of the process tree at most 8 GB, split check included |
| All lanes in one run | Parquet folder, manifest of `make_grouped_splits.py`, `resample`, bins, sentinels in float32, domain models: scores equal the prediction of the saved models by xgboost alone within 1e-6; the options that only evaluate change no score |
| Sentinel | A table with the sentinel in single precision gives the scores and models of a table with the declared number, byte-identical |
| Files of the user | A run whose `--data`, `--config` or `fold_manifest` is a file that it writes, or that finds a link there, gives exit 2; every file is unchanged |
| Bins of integers | Rows 8,388,606 to 8,388,611 with half-integer edges are counted as in exact arithmetic |
| Broken variants | Each one is found by a test |

Gates G1 to G9 and ACC once, on the final head, together with F2.

## Validation

- `same_answer.py`, `speed.py`, `broken_variants.py`; test modules of the trainer; G1 to G3 as jobs.
- Core-hours: at most 15 (G2 7, G1 and G3 4, speed and memory 1.5, the rest 1).

## Open Questions

- None.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-F and Section 3.7 "Joins"; `docs/dev/hep-ml/interfaces.md`.
