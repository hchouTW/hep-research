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

**Round 1 of fixes (written before the code and the counted runs).**

Row G, "measured events outside the simulation give `inconclusive`", was **not met** at a0a2a3471 with the default training (review 1, H-C1; the only test of a gap had other training settings). It stays recorded as failed at first. Class of the fault: an answer `ok` with nothing behind it.

Support test, once per run and without the classifier: both samples are thinned to one size n. A measured event has support unless the ball that holds its 40 nearest measured events holds at most 2 simulated events and less than 1/20 of the measured weight (less the background there). Simulated events of any number with less than 1/1000 of it count as none. The balls are taken in ranks, for each feature, each pair and all features together. With unequal weights 40 grows as n / effective n. The same test with the samples exchanged gives the share of simulation without a measured counterpart. Stated smallest share for a compact group of events: s = max(1.5 limit, 80 / effective n), limit 0.01 (measured) and 0.05 (simulated). (Changed after a pilot with other seeds and before the counted runs: 50 neighbours and 1.5 max(limit, 50 / n) found 53 of 60 groups at n = 2,000.)

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| V1 | Power, 100 toys each: a compact group with share s in a gap of one feature, and in the empty corner of a correlated pair (correlation 0.95, each feature inside its range), alone and among 5 features, n = 2,000 and 20,000; n = 200,000 with 20 toys | found in at least 95% | known truth |
| V2 | False alarms, 100 toys each (20 at 100,000): equal densities, n = 1,000, 5,000, 20,000, 100,000, with 1, 2, 5 and 10 features, half of them Gaussian and half with long tails (Student, 3 degrees of freedom) | `inconclusive` in at most 2% of each case | known truth |
| V3 | False alarms for good simulation of another shape, n = 20,000, 2 features, 100 toys: truth N(0.2, 0.8) and N(0.3, 1.2) for the prior N(0, 1); exponential spectra with slopes 1 and 0.8; simulation in slices with weights over 3 decades; rows in groups of 5 nearly equal ones; one decimal in the measured sample only; whole numbers (Poisson 4 and 5) | at most 2% of each case | known truth |
| V4 | Whole tool, default training, both backends: gap of the review with 400, 1,000 and 2,000 of 20,000 events; corner of a pair with 3% | exit 3, `inconclusive`, reason names the features | review 1 |
| V5 | Measured sample: 20 events; 4 runs; one event with 10%, 30%, 50% of the weight; the same net of a subtracted background | exit 3, the reason names the measured sample; 1,000 equal events pass | review 1 |
| V6 | Lost events without declaration: r = -999, -9999, -1 below a positive feature: refused. -5 and other values: `inconclusive`. nan: refused. A placeholder for a missing object that both samples hold: `ok` | as stated | review 1 |
| V7 | Units, one feature constant in one sample, simulation much smaller than the data, prior weights that kill a region, nearly all fakes, few simulated events with a detector level, detector level without relation to the particle level | none gives `ok`; what the tool cannot see is listed on the page | behavioral |
| V8 | Rows A1 to F1 again at the final code | as above, exit 0 in every toy | as above |

- Limit for the largest share of one group: 0.05 (was 0.1), for the simulated and the measured sample.
- Core-hours of this round: 25, total 38 of 45.

**Round 2 of fixes (conditions written before the counted runs; rows of earlier rounds stay as recorded).**

Not met at ffb562734 (review 2): V1 as stated, for n from about 4,000 to 10,000 (H2-M2); V2 and V3 for a feature with a spike at its edge (H2-M1); the iterations run away for a shift of one width and the verdict is `ok` (H2-C1).

Cause of H2-C1, from `studies/drift_cause.py` (pilot seeds, one change at a time, 4 to 8 toys): step 1 with cross-fitting. Out of fold the reweighted simulation of a region no longer sums to the data there, and with few simulated events of large weight the mean of the ratio lies above the ratio of the means, in every iteration again. Without cross-fitting in step 1, or with a smooth fit in step 1, there is no drift. `min_child_weight` counted weight, so one or two heavy events filled a leaf. Remedy: the leaf limit counts effective events, and 50 rounds instead of 100. The defaults were chosen on toys of one shift and size only (10,000 events, one width); W1 is the test of that choice.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| W1 | Shift of the truth by 0.5, 0.7, 1 and 1.5 widths, 5,000, 10,000 and 40,000 events, whole tool with defaults, 5 iterations; xgboost 20 toys, network 5 toys per case; beside it iterative Bayesian unfolding of the same samples (40 by 40 bins) | of the `ok` results of a backend at most 5% have a mean wrong by more than 0.05 + 3 standard errors of the measured mean, and none by more than 0.15 + 3 standard errors; share of `inconclusive` reported for each case; at 0.5 and 0.7 widths at least 90% `ok` | known truth |
| W2 | V1 at n = 2,000, 3,000, 4,000, 5,000, 6,000, 7,000, 8,000, 10,000, 14,000, 20,000 and 200,000 with the new stated share max(1.5 limit, limit + 60 / n, 80 / n) | found in at least 95% of each case | known truth |
| W3 | V2 again; V3 with 5% exact zeros in 2 features and 30% in 1 and 2 features, both samples | `inconclusive` in at most 2% of each case | known truth |
| W4 | Blind search: 400 random settings (shape, shift, width, size, smearing, efficiency, fakes, background, iterations), seeds not looked at before | reported as a table: share of `ok` with a yield or mean beyond the error stated in the script, and the worst case. Condition: at most 5% of the `ok` results | known truth |
| W5 | A1 to F1 and V4 again at the final code | as before | as above |

- Undeclared events with a repeated value that is no usual default: `inconclusive` above 1% of the weight, a warning below, `ok` when the value is listed as real. Reason: the yield is wrong by just that share, and a real spike costs the user one line.
- **Check for convergence** (added after W1 to W5, before the counted runs of W4b). W4 stays as recorded: 18 of 375 `ok` beyond the stated error (4.8%). Measure: the largest change by the last iteration of the yield (relative), and of mean and width of each particle feature (in units of the width); limit 0.02, at least half a statistical error. Chosen on 400 pilot settings with other seeds (base 860,000): there 19 of 373 `ok` lay beyond; with the check 1 of 297, and 58 good runs became `inconclusive`. An extrapolation of the remaining change was no better. The error that the simulation alone gives to the unfolded mean does not mark the cases with long tails (0.005 to 0.033 there, up to 0.032 in good runs), so no such check was added.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| W4b | Blind search again, 400 new settings and seeds (base 840,000), same definition of "beyond", stopping `converged` | at most 3% of the `ok` results beyond the stated error; number of good runs that become `inconclusive` reported by number of iterations | known truth |
| W1, A1 to F1 | Again with the check and the default stopping `converged`: exit 0 in every toy of A1 to F1 | as before | as before |

- C1 was **not met** at 2d3068f2f with the default stopping: exit 3 in a toy, because the width of the indicator of the lowest bin still changed by 0.0208 at iteration 5 (limit 0.02). The change is real and the tool is not altered. C1 compares iteration 5 with iteration 5 of the reference, so it stops early on purpose and now declares it. D4, behind it in the same task, had not run.
- C1 was **not met** at a59d29f9e: the first form of the check for a rise gave `inconclusive` for a distance that went from 0.0006 to 0.0077 at an error of 0.010. Changed before any toy of W1, W3 or W4 had run: a rise is counted from one error at least. Weights are not touched by it.
- If W1 misses its limit, it is reported; the defaults are not tuned on the counted seeds.
- Hours of this round: at most 20 without gates.

**Second worker, round 1 (conditions written before the counted runs; pilots with seeds that are never counted, `--pilot` and toy numbers above 5,000).**

Not met at 648e367f1 (review 3, H3-C1): with 3 to 5 features every mean is up to 0.09 widths off toward the simulation, more iterations do not help, verdict `ok`.

Cause, tested with one change at a time (1 to 6 features, 5,000 to 40,000 events, shifts of 0.2 to 1 width, correlations 0 to 0.6, 6 toys each):
- Step 2 learned the whole push weight anew in every iteration with 50 trees that all features share. What it missed was missed again each time. With the same step 1 and
  200 trees in step 2 the bias at 4 features went from -0.084 to -0.002.
- A step 2 that starts anew has a second fault, found on the way: with 2 folds the difference between the folds doubles in every iteration, with both backends (means off by 0.4 widths
  after 10 iterations; the verdict was `inconclusive` in the runs seen).
- The drift of H2-C1 is the noise of step 1 where few events have large weights. A leaf limit of 30 effective events in place of 10 removes it (at most 0.01 between iterations 5 and 20).

Design chosen: steps 1b, 2 and 2b go on from the function of the last iteration (both backends); 50 trees in step 1, 100 in the averages, leaf limit 30. A network that does not lower the
held-out loss is not used. Tried and dropped: step 1 stopped by a held-out loss (it stops while the bias is still 0.02 to 0.04, and lost more good results), one chain of trainings per fold without
cross-fitting inside (biased toward the simulation by 0.02 to 0.05), a network used only if its gain is above one error (stops at a bias of 0.05).

Verdict: tests at detector level after the last iteration that do not involve a classifier (`detector_tests`): mean, width and 10 cells per feature, covariance and 4 by 4 cells per pair; false alarms in at most
5% over all of them for independent samples; the smallest shift that is found is in the output, for the detector level and through the linear response for the particle level.

"Beyond" as in W1: a mean off by more than 0.05 widths + 3 standard errors, in any feature, or the yield by more than 0.03 + 3 standard errors.

| Id | Check | Expected value and tolerance | Basis |
| --- | --- | --- | --- |
| X1 | Fixed cases with 1 to 5 features, all shifted, 5,000 to 40,000 events, one with correlation 0.6; xgboost 20 toys, network 5 toys per case | at most 3% of the `ok` results beyond; in each case at least 70% `ok` (network 60%); bias and error of the width reported | known truth |
| X2 | Blind search, 400 settings: 1 to 5 features of four shapes, correlations, equal, lognormal and signed weights, 2,000 to 50,000 events in each sample, lost events, fakes, background, 2 to 10 iterations, a tenth with the network | at most 3% of the `ok` results beyond. Of the good results at most 35% are `inconclusive`, with 4 or more iterations at most 20%. Reported by number of features, backend, weights, iterations and sizes, with the widths | known truth |
| X3 | Data with the density of the simulation, 1, 2, 3 and 5 features, 3,000 and 10,000 events, 25 toys each | at most 5% not `ok` | known truth |
| X4 | The tests at detector level alone, two independent samples, 1, 2 and 5 features, 2,000 and 20,000 events, 400 pairs each | false alarms in at most 9% of each case (nominal 5%); the stated smallest shift found in at least 84% (nominal 90%) | known truth |
| X5 | As X2, 400 settings, with random numbers of trees (3 to 316 in either step), depth 1 to 6, leaf limit 1 to 100, rate 0.03 to 0.3, 2 to 10 folds | at most 5% of the `ok` results beyond: the verdict must not rest on a good training | known truth |
| X6 | W1, W4b, V4 and A1 to F1 again at the final code, same seeds | as before | as above |

- V1 to V3 are not repeated: the support test is unchanged.
- Pilots at these settings: X2 1 of 294 `ok` beyond, 83 of 376 good results lost; X5 4 of 96.
- X6, D1: NOT MET at the first try (6062ff428): the row stopped, because the study accepted only runs with the verdict `ok`. One run in about 20 fails the tests at detector level by design, and the case with both
  groups at the weight of the prior is 3% off after 5 iterations by construction. Changed after that try, before any number of D1, D2, D3, A2-torch or B1-torch was seen: rows A to F compare every finished run whatever its
  verdict and report how many were not `ok`. The tolerances are unchanged. A pilot had shown the case of the prior before; switching the tests off for it alone was not enough.
- X6, C1 trains the averages with the number of trees of its variant.
- Not a row, but a change of an earlier statement: data rounded to one decimal against unrounded simulation were `ok` in a unit test. The trees learn the steps, the width is 7% to 13% off. It is `inconclusive` now.
- Result X1: NOT MET in one of ten cases: 1 feature, 5,000 events, shift 1 width: 13 of 20 `ok`, 14 were asked for. All 20 were within the tolerance; 5 stopped at the support test or the range of the simulation, 2 at the tests at detector level
  (one toy had both). Nothing was changed for it.
- Result X2: met, 7 of 298 `ok` beyond (2.3%), but all 7 had a simulation smaller than the data: 7 of 145 there (4.8%), 0 of 153 elsewhere. This split was planned for the report, without a condition.
- Ruling of review 4 on X1: the condition was at fault, not the tool. The losses come mainly from the support test at the edge of the simulation, and all 20 results were good. The row stays recorded as not met and is not changed.
- After review 4 (H4-m1): `inconclusive` when the simulation has fewer effective events than the measured sample less background and fakes and there are no replicas of the simulation. What it changes in the stored toys
  (`studies/size_rule.py`, samples drawn again from their seeds and counted, no training; `ok` / `ok` beyond / good but not `ok`):

  | Row | Without the rule | With it | Condition with it |
  | --- | --- | --- | --- |
  | X1, X1-torch, X3, W1, W1-torch | - | no toy changes, the samples have equal sizes | as before |
  | X2 | 298 / 7 / 80 of 371 | 153 / 0 / 218 of 371 (59%; 4 or more iterations 157 of 297, 53%) | **NOT MET, only because of this rule**: at most 35% and 20% of the good results may be lost. The 3% of `ok` beyond is met |
  | X5 | 180 / 3 / 89 of 266 | 85 / 0 / 181 of 266 | met |
  | W4b | 296 / 1 / 82 of 377 | 165 / 0 / 212 of 377 | met |

  Half of the settings of X2 have a small simulation and none has replicas, so the loss is what the rule asks for. The row is not changed. A1 to F1 and V4 have samples of the same size, the verdict of the toys is not a condition there or they are `inconclusive` anyway.
- Ruling of review 5 on X2 with the rule: the condition is at fault, not the rule. It was written for a verdict without it, and half of the settings have a small simulation without replicas, which the rule refuses by design.
  Where the simulation is at least as large, 37 of 190 good results are lost (19.5%). The row stays recorded as not met, unchanged. X1 as ruled in review 4.
- Ruling of review 5 on equal sizes: accepted without a margin. Samples of the same size can fall on either side of the rule by chance; a margin would only move the edge, and both ways out (more events, replicas) do not depend on chance.
- Results X3, X4, X5 and X6: met, after the first try of D1 above. F1 (1,000,000 events) is `inconclusive`: the width at detector level is 0.5% too large after 5 iterations, 5.4 errors. The closed form has this difference too, so the verdict is right.
- Tried against the own result, 3 toys each and not counted: smearing of 1.5 widths (`inconclusive`), correlation 0.95, a correlation that only the data have, 6 features, integers, exact zeros, a narrow peak, a steep spectrum, a small simulation,
  100,000 events, 1 and 2 folds, 20 iterations, `incremental`, no renormalization: no `ok` mean beyond 0.05. A structure in the product of three features passed with `ok` and a tenth of the true effect; it is on the page.
- Hours of this round: 16.0 of at most 25.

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
