# Make the BDT trainer faster and smaller without changing its answer (lane F2)

## Background

A training on 200,000 events spends more time on TreeSHAP and on tables of Python objects than on trees. Every cell of the input is a
Python object for a while, every grid point builds its matrix again, and the models of all grid points are kept.

## Objective

`train_bdt.py` reads only the needed columns as arrays, builds one matrix per fold, keeps the best models only and computes TreeSHAP on a
declared number of events. Models, scores, folds, selection and metrics stay byte-identical on the CPU.

## Scope

### In Scope

- `assets/bdt_inputs.py`: reading through I1; checks that end with exit 2 instead of a traceback; no new files after a failed run.
- `assets/bdt_backends.py`: `importance_events`, `device`, one `QuantileDMatrix` per fold for `tree_method` "hist", best models only.
- `scripts/train_bdt.py`: the order of stages, the docstring for the keys of this lane.
- `tests/skills/hep_ml/test_bdt_inputs_and_backends.py`; the studies in this folder.

### Out of Scope

- JN-7: the 2x speed gate against S2, the 8 GB limit, the texts of B2 and C2 in the docstring, sentinels in single precision.
- |w| in the regression report: an older fault on the author's list. It is neither changed nor hidden.
- Folds, weights, metrics and records: files of B2, B1 and C2.

## Repository Context

Parent: 2f0692f14 (task/hep-ml with S2 and B2). Interfaces used: I1, I2, I9. Seams: `docs/dev/hep-ml/lanes/s2/seams.md`.

## Technical Approach

1. Columns that other modules need, ids, labels and keys come back as stored; features, weight and mass as float64. Features stay float64 in
   `state["x"]`, because the training domain, sentinels and scikit-learn use all digits; only the matrix for XGBoost is float32, to which
   XGBoost rounds anyway.
2. A `QuantileDMatrix` of a fold is used again for every grid point. With one grid point it is freed after its fold.
3. TreeSHAP on a simple random subsample of all events, without replacement, from a random stream of its own; each event is explained by the model
   of its own fold, as before. Recorded: number of events, and the standard error of each value as an estimate of the value for "all":
   s / sqrt(m) sqrt(1 - m/N). It does not cover the spread of the training sample.
4. `device` is opt-in; a run whose device is not there ends before anything is written.
5. Files that a failed run added are removed.

## Deliverables

- The files above; `state.yaml`, studies and `changelog.md` here.

## Acceptance Criteria

Fixed before the first run. Exact unless a number is given.

- [ ] `compare_outputs.py` of S2 against the parent, all cases: only declared differences. Good runs: `defaults_used` and the added fields of
      `importance`; every file byte-identical. Refused runs: same exit code, or 2 instead of a traceback; files of a failed run gone.
- [ ] 30,000 events, both weight signs, with groups: default against parent, everything but `tree_shap_mean_abs` byte-identical; with
      `importance_events: "all"` that too. Up to 20,000 events nothing else differs without any option.
- [ ] Matrix check: `QuantileDMatrix` used twice against a fresh `DMatrix`, models and predictions byte-identical for missing values, ties, constant and
      empty features, zero and heavy-tailed weights, subsampling, 1 and 2 threads, both objectives, depth 2 to 6.
- [ ] Error of TreeSHAP: 400 subsamples of one trained run, events in correlated groups and weights of both signs: for every feature the mean
      pull against "all" is within 4/sqrt(400) = 0.2 and its standard deviation between 0.85 and 1.15.
- [ ] Reader: null, NaN, infinite and sentinel values, integers above 2^53, text ids, dictionary columns, flags, text numbers, negative zero, chunk
      borders, in each format that can hold them: the parent's result or exit 2 without a traceback.
- [ ] Configuration: a non-finite number anywhere, and wrong types of each key, give exit 2 without a traceback and without new files.
- [ ] Time at 200,000 events, 20 features, 2 folds, depth 4, 100 trees, 2 threads, median of at least 5 alternating pairs on one node: at most
      0.67 of the parent's. Memory of the process tree there: at most the parent's.
- [ ] No regression in small runs: at 2,000 events at most 1.05 times the parent's time.
- [ ] Every broken variant of the study is found by a test.

## Validation

- Studies: `compare_with_parent.py`, `measure_runs.py`, `importance_error.py`, `broken_variants.py`. Times and memory also at 2,000, 20,000 and
  1,000,000 events, depths 3 and 6, a grid of 4, five folds; largest input 5,000,000 events. Sizes without a gain are named.
- Core-hours: at most 18 (G2 7, G1 3, G3 2, comparison 1, times 3, variants 1, one repetition of a part).

## Open Questions

- None that stops the work. The default of `importance_events`, 20,000, is confirmed by the orchestrator.

## References

- `docs/dev/hep-ml/hep-ml-task.md`, WP-F and Section 3.7; `docs/dev/hep-ml/interfaces.md`, I1, I2, I9.
