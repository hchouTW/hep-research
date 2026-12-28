# Search hyperparameters without quoting the maximum as performance (lane G)

## Background
The hep-ml pages ask for grouped or nested cross-validation, a record of every trial, and a confirmation of the winner on events that no trial used. No tool does this. `train_bdt.py` picks a grid point on validation parts that reuse all events, `train_classifier.py` trains one point. The best of many trials is an optimistic number even when nothing can be learned.

## Objective
`search_hyperparameters.py` plans, runs and collects the trials of a grid, a random search or successive halving over the two trainers (or a user command), locally or as a batch campaign, and compares the winner with a reference configuration on events that no trial used, with an uncertainty and an honest verdict.

## Scope

### In Scope
- Files owned and changed: `skills/hep-ml/scripts/search_hyperparameters.py`, the section "Running a hyperparameter search" of `skills/hep-ml/references/ml-analysis-training-and-data.md`, `tests/skills/hep_ml/test_search_hyperparameters.py`, this folder; regenerated inventories if a gate asks for them.
- Interfaces used: I1 (reader), I4 (a split manifest gives the events kept unused, or the outer folds), I6 (per-event scores for `compare_model_runs.py`), I9 (`group_hash`). Interface provided: none; the configuration file is documented in the script.

### Out of Scope
- Submitting a job, or any change under `adapters/batch-schedulers/`. Bayesian optimization.
- The keys `fold_manifest` of `train_bdt.py` (lane B2): not needed, see Technical Approach 2.
- README, CHANGELOG and capability-matrix lines: their text is in `elsewhere.md`, for the owner of these files.

## Repository Context
- `scripts/train_bdt.py` and `assets/train_classifier.py`, used through their command line and the files `scores.csv`, `test_scores.csv`, `model_fold<k>.json`, `run_summary.json` only; `scripts/compare_model_runs.py`; `assets/table_reader.py`; `assets/fold_rules.py`.
- `adapters/batch-schedulers/batch_campaign.py`, `core/partition/engine.py`, and the scheduler shims in `tests/adapters/batch_shims/`.

## Technical Approach
1. `plan` reads the table, checks groups, classes and weights, writes one table per search and the list of trials of one round. `run` executes trials (all, or a range for one chunk) and writes one record per trial, atomically. `collect` ranks them. `confirm` trains winner and reference again and scores the unused events.
2. Folds follow the group columns. The folds are made here, from a salted hash of the group, and given to `train_bdt.py` through an integer key column whose remainder is the fold, its documented rule. The outer folds use another salt than the inner ones.
3. Trial objective, all from the scores file with signed weights: mean of the per-fold AUC, never the pooled AUC; Asimov significance at the best distinct cut of the out-of-fold scores; RMSE; or one number printed by a user command.
4. `nested: true` runs one search inside every outer fold, and one on all events that gives the recommended point. The outer folds give the performance.
5. Halving: within a round all trials have the same budget; the best are promoted; a failed trial is never promoted; the winner comes from the last round only.
6. Confirmation: replicas change the split into training and validation part (default) or resample groups. Identical models in two replicas are refused. Scores of outer folds are replaced by their ranks inside the fold before they are pooled. The interval of a nested comparison is widened by sqrt(1 + K/(K-1)), because the training samples of outer folds overlap.
7. Verdict: `better-than-reference`, `worse-than-reference`, `no-better-than-reference` only when a gain of the declared `smallest_effect` would have been seen, otherwise `inconclusive` (status `incomplete`, exit 3), also below 10 effective groups.

## Deliverables
- Script, page section and test module; studies with their results; `elsewhere.md`; `state.yaml`.

## Acceptance Criteria
All tolerances are fixed here, before the first run. Base seed of the studies: 20261228; toy i uses base seed + i.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| N1 | Null: 60 toys, 300 groups of 4 rows, label of a whole group by a coin, features shared by the group up to a small noise; nested, 3 outer folds, 2 inner folds, 50 random trials. Mean over toys of the reported performance of the selected point | 0.5 within 3 errors of that mean (scatter of toys / sqrt(60)) | exact expectation |
| N2 | Same toys: the best objective of the search on all events, minus the nested performance; and minus 0.5 | mean above 5 of its errors, both | selection effect |
| N3 | Same toys: verdicts `better` or `worse` | at most 7 of 60 together (5% nominal: 8 or more has probability 1.1%), and at most 5 `better` | binomial |
| E1 | Nothing to gain, but real separation: 40 toys, only `subsample` between 0.7 and 0.9 is searched, reference 0.8; 20 trials; 500 groups searched, 500 unused | at most 6 of 40 toys `better` or `worse` | binomial |
| P1 | Gain is there: label from the product of two features, reference with trees of depth 1; 20 toys of the size of E1 | `better` in at least 18 of 20 | power |
| O1 | Halving with a stub objective of known optimum, 27 grid points, factor 3, budgets 1 to 9 | finds the optimum exactly; budget at most half of the full grid | known optimum |
| R1 | A run stopped with SIGKILL and resumed | JSON of `collect` byte-identical to an uninterrupted run | behavioral |
| B1 | Local run and planned chunks through the Slurm shims, halving with three rounds; records of the chunks only | the same table; 1e-12 not needed, identical | behavioral |
| T1 | Trial AUC against an explicit sum over pairs with signed weights; Asimov against the value that `train_bdt.py` reports for the same run; RMSE against a plain loop | 1e-9 | exhaustive, other implementation |
| T2 | Folds and unused events: no group in two folds, in a search and its unused events, or in training and validation | exact | exhaustive |
| T3 | Order of the rows of the table | same objectives, 1e-12, with an id column (halving stub and T1 metric functions); folds identical | invariant |
| V1 | Failed, timed-out, non-finite and eliminated trials | counted and named in `run` and `collect`; no trial missing without a statement | behavioral |
| V2 | Confirmation with identical models in two replicas; with a shared group in the unused table; without unused events | exit 2; exit 2; exit 3 with the label `optimization-biased` | behavioral |
| V3 | Few unused groups, or a smallest effect below the sensitivity | `inconclusive`, status `incomplete`, exit 3 | behavioral |
| V4 | Bad configuration, damaged records, missing backend | exit 2, 2, 3, no traceback; nothing recorded for a missing backend | behavioral |
| V5 | `train_classifier.py`: search and confirmation | same record format and verdicts | behavioral |

- Broken variants that must be killed: rows instead of groups in the folds; the same salt for outer and inner folds; |w| in the objective; pooled AUC; minimum and maximum exchanged; failed trial promoted; winner taken from all rounds; record overwritten or missing trial ignored; confirm events in the search; inconclusive reported as no difference; interval not widened; replica seeds only.
- Gates G1 to G9 and ACC. G4 may show only the lines of `elsewhere.md`.
- Reported without a limit: time and peak memory for the largest table tried; the verdict rates of N3 with the interval not widened.
- Core-hours: 32 (studies 16, G1 1.5, G2 8, G3 2, repeats after review the rest).
- Fix rounds: at most three; after that stop and report.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_search_hyperparameters`; the broken variants on a copy of the needed files; the toy studies as job arrays, after a pilot with 1/20 of the toys.
- Lane-level G2, G1 and G3 as Slurm jobs.

## Open Questions
- None that blocks. Batch chunks for both trainers with the merged lanes B2, D1 and O2: JN-4.

## References
- Task file: WP-G, D2, D3, Sections 3.5, 3.6 (G8), 4.2, 4.3; `interfaces.md` I1, I2, I4, I6, I9.
