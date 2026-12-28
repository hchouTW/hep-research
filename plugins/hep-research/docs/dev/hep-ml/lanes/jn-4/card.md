# Join the hyperparameter search with the trainers, the split tool and the model comparison (join JN-4)

## Background
`search_hyperparameters.py` (lane G) was tested with a stub objective through the scheduler, and with both trainers in small local runs. It has not run on an outer split made by `make_grouped_splits.py` (O2), with the resampled weights of B2, or with a regression of the PyTorch trainer (D1). Two points of review 4 of lane G were the condition for its merge, and the detectable effect of `compare_model_runs.py` (N3) ignores `--level`.

## Objective
Search, batch chunks and confirmation give the same, independently checked numbers with the real tools on all sides, for both trainers and both tasks; no event of an outer fold influences the choice made without it; the interval of the comparison covers the true difference as declared.

## Scope

### In Scope
- New tests: `tests/skills/hep_ml/test_join_search_bdt.py`, `tests/skills/hep_ml/test_join_search_torch.py`; their entries in the backend jobs of `.github/workflows/tests.yml` and in `tools/optional_modules.json`.
- Repairs in `skills/hep-ml/scripts/search_hyperparameters.py`, `skills/hep-ml/scripts/compare_model_runs.py`, the section "Running a hyperparameter search", with tests in the modules of these tools.

### Out of Scope
- `train_bdt.py` and its modules, `train_classifier.py`, `apply_bdt.py`, the split tools; needs there go to the list of the join concerned. Seed scores of `compare_model_runs.py` (released behaviour).

## Repository Context
- `interfaces.md`: I4, I6, I9. `lanes/g/card.md`, `lanes/b2/card.md`. B2 provides resampled training weights and `fold_manifest`; the search passes its folds by an integer key and needs no `fold_manifest`.

## Technical Approach
1. One set of checks, run for BDT and network, classifier and regression: nested search by halving with two rounds; outer folds from a hash manifest of the split tool; signed weights, resampled for the BDT classifier.
2. Oracles in the tests: the fold rule with `hashlib`, sums over pairs of events, plain sums, a second search on a table whose outer fold holds other events.
3. Coverage: a real search chooses the winner; a pool of real trainings of winner and reference scores a large population, whose difference is the truth; toys draw test groups and replicas.

## Deliverables
- Tests, repairs, `studies/interval_coverage.py`, `studies/broken_variants.py`, `state.yaml`, `changelog.md`, `follow-ups.md`.

## Acceptance Criteria
All tolerances are fixed here, before the first run of the join tests and the study.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| B1 | WP-G "Batch", four cells (two trainers, two tasks), two rounds of halving through the Slurm shims, records of the chunks only | the table of the local run, identical | WP-G |
| O1 | The events of outer fold 0 get other features, labels and weights: all trials and the winner of the search without fold 0 | identical, model hashes included; every trial of the other searches changes (control) | influence |
| O2 | Outer folds of the manifest, and the events given to each search, against the rule written with `hashlib` | exact | written rule of I9 |
| E1 | Per-event files of the confirmation: every event once, in its own fold, with its own label, weight and group | exact | input table |
| E2 | Performance of each outer fold and the difference of the arms, against sums over pairs (AUC) or events (RMSE) | 1e-9 | exhaustive |
| E3 | `compare_model_runs.py` by hand on these files: difference, interval times the widening, detectable effect | 1e-9 | other call |
| E4 | A reference that is much worse by construction | `better-than-reference` in all four cells | control |
| C1 | Coverage: four cells, 3 searched tables each, 500 toys per table, 300 test groups of 3 rows that share most of their features, 5 replicas from a pool of 40. Seed 20261231 | 95% interval: truth inside in at least 93% of the 1,500 toys of each cell | declared level |
| C2 | Same toys, 80% interval from the reported variances and degrees of freedom | at least 77% | declared level |
| C3 | Controls on the same toys, lowest of the four cells: interval from the seeds alone; interval with every row as its own group | below 90%, both | power of the study |
| C4 | Rates above the declared level | reported, no limit: the scatter of single scores enters both parts, as the help says | documented |
| D1 | Detectable effect of per-event scores at levels 0.8, 0.9, 0.95, 0.99, 0.999: tail of Student's density beyond (effect - half width) / error, integrated numerically | 0.2 within 1e-5; the printed text names the level | closed form |
| K1 | Reviewer's independent tables with one row per channel and run (all 18 rows of `cases.py`, 20 toys each) | none refused | review 4 of G |
| K2 | For every other row of the reviewer's scripts | no refusal more than before; every row of copies that was refused in all toys still is | review 4 of G |
| K3 | A run of 200 events copied under another name, features rounded so that a few values repeat inside the tables by chance, no repetition inside a group | refused | the new code must not switch the check off |
| K4 | Texts of review 4: page, docstring, message | as the review asks | review |
| R1 | `negative_weights: resample` in a search | accepted, trained, confirmed | B2 |

- A prototype of the content check ran on `cases.py` with 10 toys and on `more.py` before this card was written: no table with one row per channel refused, the other rows as before.
- C1 covers one estimand: the difference for the given searched table, averaged over the choice of the validation part. The variation of the searched table is not in the interval of a plain confirmation.
- Not repeated: the toys of lane G for nested searches (N1 to N3, E1, P1), and K5 to K7 and K12 of its card. The new code of the content check takes the larger of two limits, so it can refuse no table that was accepted; it acts only when no value repeats inside a group, and never when the shared values are more than four times those repeated inside a table.
- Pilot of the study: one more table per cell with 6 trainings and 20 toys, for time and faults only.
- Broken variants for every changed line, and for the faults that the join targets: an outer fold inside the searched events; folds of rows; |w| in the comparison; absent groups; labels of other events; chunk records shifted.
- Gates G1 to G9 and ACC. Core-hours: 15 as a hard limit. Fix rounds: at most three.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_join_search_bdt tests.skills.hep_ml.test_join_search_torch tests.skills.hep_ml.test_search_hyperparameters tests.skills.hep_ml.test_compare_model_runs_test_sample`; the study; the broken variants; G1 to G3 as Slurm jobs.

## Open Questions
- None that blocks.

## References
- Task file: WP-G, WP-N fix N3, Sections 3.5 to 3.7; reviews of lane G.
