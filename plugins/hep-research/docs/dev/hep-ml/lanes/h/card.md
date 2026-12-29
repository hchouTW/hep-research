# Train the reweighting steps of OmniFold and write per-event weights (lane H)

## Background
hep-ml describes the training side of OmniFold but ships no tool for it, and `references/unfolding.md` of hep-statistics says that the training side belongs here (WP-H). The lane was parked for its budget; the author asked for it on 2026-12-29. Sources, read in full: arXiv:1911.09107 (method), arXiv:2105.04448 (unmatched events, background), arXiv:2507.09582 (practical guide, EPJC 86 (2026) 106).

## Objective
`omnifold_train.py` reweights a simulation iteratively with cross-fitted classifiers, takes fakes, inefficiency, background and negative weights as required declarations, and writes per-event weights for every iteration, member, replica and alternative prior, with binned summaries for hep-statistics.

## Scope

### In Scope
- `skills/hep-ml/scripts/omnifold_train.py`; the new page `skills/hep-ml/references/omnifold-training.md`; the sections "ML unfolding (training side)" and "OmniFold training tool" of `ml-analysis-training-and-data.md`; one row of `ml-analysis.md`; `tests/skills/hep_ml/test_omnifold_train.py`; the module lists of both backend jobs; `tests/skills/test_cli_robustness.py`; this folder; regenerated inventories.
- In files of unit FIX-4, asked for by the coordinator: the counts in the README of hep-ml and one line in the CHANGELOG.
- Interfaces used: I1 (reader), I4 (manifest), I7 (trainer modules), I9 (fold rules). Provided: none; the files are described in the help of the script.

### Out of Scope
- The choice of the number of iterations, coverage and the final result (hep-statistics). README, capability matrix and full CHANGELOG words: `elsewhere.md`.
- Set models in the network backend, replacement of negative weights by positive ones, merging replicas of several runs, stored models: `follow-ups.md`.

## Repository Context
- `skills/hep-ml/assets/training_loop.py`, `training_models.py`, `table_reader.py`, `fold_rules.py`, `bdt_folds.py` (class `FoldManifest`), `core/status.py`, `core/stats/statistical_toys.py` (`_unfold`, the D'Agostini iterations, reference of row C1), `contracts/validate.py` (block `reweighting_validation`).
- xgboost 3.4.1 refuses negative weights; signed weights enter through the gradient.

## Technical Approach
1. Step 1 at detector level, step 1b for lost events, step 2 at particle level, step 2b for fakes. Ratio = exp(margin) times the ratio of the class sums in the training folds, then one factor so that the reweighted sum is the target sum.
2. Steps 1b, 2 and 2b compare the same events with two weights: one row with a label between 0 and 1.
3. Folds by group, by the rule of `make_grouped_splits.py --mode hash` or its manifest. Bootstrap: one Poisson number per group, with a stream of its own for each table.
4. `inconclusive` when few groups carry the weights, or when measured events lie where the simulation has almost none.

## Deliverables
- Script, page, tests; `studies/` with toys, study, broken variants and results; `elsewhere.md`, `follow-ups.md`, `sources.md`, `state.yaml`.

## Acceptance Criteria
Fixed before the first counted run. Pilots used 2 toys per row with other seeds (toy numbers 1000 and 1001). Particle level t, detector level r = t + N(0, 0.5), simulation t ~ N(0, 1), truth N(0.2, 0.8), 5 iterations, one member, 5 folds, defaults of the tool. "Near" means: |mean over the toys - expected value| at most 3.5 standard errors plus the allowance, in every entry.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| A1 | Closure, measured events equal to the simulated ones row by row, all trees on all rows, 5 toys of 10,000 | every weight within 1e-5 of 1 | invariant |
| A2 | Closure, other events of the same density; xgboost 40 toys of 10,000, network 16 toys of 5,000 | contents of 6 bins over the true ones near 1, allowance 0.005 and 0.01; spread of the weights reported | closed form |
| B1 | Gaussian; xgboost 40 toys of 50,000, network 16 toys of 20,000 | mean and width after each of 5 iterations near the closed form of the iterations, allowance 0.01 and 0.02; the bias after 5 iterations is below half of that after 1; residual bias reported for each | closed form |
| C1 | Binned limit: one-hot bins (6 by 6), 20 toys of 20,000, against the D'Agostini iterations of `core/stats` | largest difference in units of the root of the content: at most 0.1 with 200 trees at rate 0.1 without cross-fitting, at most 1 with 5 folds; 50 trees reported | other implementation |
| D1 | Acceptance: truth N(0.3, 0.9), efficiency 0.5 to 0.9, fakes in a fixed number per matched event at equal r ("learned") or with a fixed density ("prior"); 20 toys of 20,000 | yield and mean near the update rule integrated on a grid, allowance 0.01, for both treatments of the lost events and for the case that all these events are left out; left out: yield wrong by at least 0.08; matching declaration with "learned" inefficiency at iteration 5: yield within 0.02 and mean within 0.03 of the truth | numerical integration |
| D2 | Background declared in both ways, 20 toys | as D1, allowance 0.01 | numerical integration |
| D3 | Signed weights: 4,000 events of weight -1 cancel 4,000 of weight +1; 20 toys | as B1, allowance 0.01 | closed form |
| D4 | `--prior-weights` that turn the simulation into the truth; 20 toys of 20,000 | mean and width near the truth at every iteration, allowance 0.01 | known truth |
| E1 | Study with 200 toys of 5,000 events and 25 replicas at 1, 3 and 5 iterations | coverage of one replica standard deviation and bias reported, no claim. Condition on the replicas only: root mean square error over the scatter of the toys between 0.75 and 1.5 in each bin | known truth |
| F1 | 1,000,000 events per sample, 4 features | time and peak memory reported | - |
| G | Tests: a missing declaration of each of the four is refused and named; a declaration that the table contradicts is refused; measured events outside the simulation, and one event with most of the weight, give `inconclusive`; same seed same result; row order without effect on the folds and the Poisson numbers; interruption leaves nothing; missing backend exit 3; damaged input exit 2 without a traceback | as stated | behavioral |
| J | JN-5: rows A2 and B1 with both backends, the network through the merged trainer modules | as A2 and B1 | - |

- Broken variants that must be caught by a test: listed in `studies/broken_variants.py`.
- Gates G1 to G9 and ACC.
- Core-hours: 45 (studies 10, gates of two rounds 30, repeats 5); hard limit 70.

## Validation
- `python3 -m unittest tests.skills.hep_ml.test_omnifold_train`; the study as a Slurm array, seed = base seed of the row + number of the toy; the broken variants on a copy of the plugin.
- G1, lane-level G2 and G3 as Slurm jobs.

## Open Questions
- None that blocks.

## References
- Task file: WP-H, JN-5, D1 to D7, Sections 3.5, 3.6, 4; `interfaces.md` I1, I4, I7, I9.
