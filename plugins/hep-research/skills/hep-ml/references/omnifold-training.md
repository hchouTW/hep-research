# Training OmniFold: steps, declarations, uncertainties

Part of [ml-analysis.md](ml-analysis.md). This page is the training side of unbinned unfolding with
`<plugin root>/skills/hep-ml/scripts/omnifold_train.py`. The number of iterations, coverage and the final result belong to hep-statistics
([unfolding](../../hep-statistics/references/unfolding.md)); a set of weights from this tool is not yet a measurement.

Sources, read in full on 2026-12-29: **[O]** Andreassen et al., PRL 124 (2020) 182001, arXiv:1911.09107v2; **[S]** Andreassen et al.,
arXiv:2105.04448v1; **[G]** the practical guide, Canelli et al., Eur. Phys. J. C 86 (2026) 106, read as arXiv:2507.09582v1. The numbers of single
measurements below are quoted from [G], not from the measurements.

## What one iteration does

Each simulated event has a particle level t, a detector level r and a weight w. The push weight nu starts at 1.

| Step | Classifier | Gives |
| --- | --- | --- |
| 1 | r: measured events against simulation with w nu | omega = nu times the ratio |
| 1b | t: matched events with w omega against the same with w | omega for events without a detector level |
| 2 | t: all particle-level events with w omega against the same with w | the new nu, a function of t |
| 2b | r: matched events with w nu against the same with w | nu for fakes |

- Steps 1 and 2 follow the two steps after Eq. (3) in [O]; 1b and 2b are steps (ii)(b) and (ii)(e) in Section 2 of [S]. [O] writes step 2 as the old nu
  times a ratio to the simulation with the old nu (`step_two: incremental` here); the table shows the default `full`.
- **Steps 1b, 2 and 2b go on from their function of the last iteration** and only learn what changed (the target stays that of the table). Trained anew each time, they
  miss the same part again in every iteration: with 4 features and 50 trees the means stopped 0.08 widths short, whatever the number of iterations. With 2 folds such a training is
  also unstable: the difference between the folds doubles per iteration.
- With binned inputs the method is iterative Bayesian unfolding ([O], Eq. 4 and the text after it; [G], Section II). Test it that way once: one-hot bin
  features and a classifier that has converged. That test compares iteration by iteration, so each
  training must converge alone: 200 trees at rate 0.1 in both steps (`rounds`, `rounds_of_averages`) agree with the D'Agostini iterations, 50 do not. For a result at the last iteration the defaults are enough (see "Rounds and iterations").
- Stopping after a finite number of iterations is the regularization: less variance, more bias toward the prior ([O], Appendix).
- `step_two`: `full` learns the map from the original simulation, `incremental` from the iteration before. [G] (Section III.B.1.c) reports that one
  measurement found the second one worse, with a larger variance of the weights, and that this has not been tested extensively.

## Declarations without a default

The tool refuses a configuration that lacks one of these, and one that the table contradicts.

| Key | Values | Meaning |
| --- | --- | --- |
| `inefficiency` | `none`, `learned`, `prior` | Events that only pass the particle-level selection. `learned`: step 1b, the average weight of matched events at the same t. `prior`: they keep the weight of the iteration before, so convergence is slower |
| `fakes` | `none`, `learned`, `prior` | Events that only pass the detector-level selection. `learned`: step 2b; right when the number of fakes per matched event at equal r is that of the simulation. `prior`: right when their absolute number is |
| `background` | `none`, `add-to-simulation`, `subtract-from-data` | Other processes at detector level. The first adds them to the simulation in step 1 with a fixed weight, the second gives them to the measured events with a negative weight |
| `negative_weights` | `none`, `signed` | `signed` trains and evaluates with the sign |

- **The table must hold the unmatched events**, with a column of 0 and 1 for each selection. With `none` the tool refuses events that fail one of these columns, nan, and
  events with only default values at one level (-999, 9999, -1 below a positive feature). Another value that repeats in every feature of a level gives `inconclusive` above `repeated_share` (1% of the weight), below it a warning: the yield is wrong by that share if these events have no such level. If the value is real, for example exact zeros, list it in `missing_quantity_values`. If they were removed before, `none` passes and the result is wrong: in the toy of the tests
  (efficiency 0.5 to 0.9, 15% fakes) the yield is off by about 11%. Declared, it comes back.
- [S] (Section 2) gives the average weight or a weight of 1 as the two choices for unmatched events. [G] (Section III.D.b) quotes better convergence for the
  average weight than for including these events directly.
- **Normalization.** `fakes: prior` and both background treatments compare absolute numbers: scale the weights of the simulation and of the background to the
  luminosity of the measured sample first. Otherwise the scale of the simulation drops out after the first iteration, except with `inefficiency: prior`.
- **Background in the papers.** [S] (step (i)) first reweights the measured events to data minus background, with positive weights; `subtract-from-data` skips that step and
  trains step 1 with the negative weights. [G] (Section III.D.a) recommends to put the background with negative weights into the simulated sample, and lists
  tests of such methods as open work (Section IV.A); the tool does not do it this way. `add-to-simulation` needs no negative weight.
- **Negative weights.** Signed training is unstable where the net weight of a region is near zero ([ml-analysis-weights.md](ml-analysis-weights.md)). One
  measurement replaced such weights by positive ones with a smaller spread before the unfolding ([G], Section III.C.b); the tool does not do this.
- Limits of the method that no setting removes: the detector response of the simulation is taken as right ([O], Appendix), and a feature that drives the
  response but is not an input biases the result ([O], introduction).

## Ratios, empty regions, dominance

- The ratio is exp(margin) of the classifier times the ratio of the class sums. It does not go through p / (1 - p), so p near 1 is no division by zero.
- With `renormalize` each ratio is scaled so that the reweighted sum equals the target sum. The factor is in `checks` (`reached_over_wanted`); one far from 1
  means a badly trained ratio.
- **Few heavy events and cross-fitting.** Out of fold the reweighted simulation of a region does not sum to the data there. Where a few simulated events with
  large weights carry a region, for example the tail toward which the truth is shifted, the ratio is then too large on average, and again in every iteration.
  So the leaf limit `min_child_weight` counts effective events (it is multiplied by the spread of the weights) and is 30. With a limit of 10 a drift came back.
- **A network** is used in a step only if it lowers the held-out loss; otherwise the step keeps the function of the last iteration.
- Reweighting cannot create events: measured events where the simulation has none put their yield on other events. The classifier does not show this
  reliably, so a test without one runs first (next section).

## When the verdict is inconclusive

Exit 3, the files are written, and the reasons name the sample, the feature and the limit. All limits are proposals (`limits`).

- **`inconclusive` does not mean wrong, and good results get it often.** In the blind search below 218 of 371 good results (59%) did, and 157 of 297 (53%) with 4 iterations or more. **This misses the conditions set before the
  search**, at most 35% and 20%. The reason is the rule on the size of the simulation, added after it: half of the toys had fewer simulated than measured events, and none had replicas. Without the rule it was 22% and 11%.
  In ten fixed cases the condition was at least 70% `ok`; one case missed it, with 13 of 20 (one feature, 5,000 events, a shift of 1 width).
- **The verdict holds for the last iteration only**, and so do the tests at detector level, the distance, the convergence and `ok_covers`. `checks` has one entry per iteration with `enough_events`: it looks at the events behind the
  weights and at nothing else, so `true` stands also at an iteration that is far from the data. To use an earlier iteration, judge it by a run that ends there (`iterations`).

| Check | What it needs |
| --- | --- |
| Enough events | `effective_events` = (sum W)^2 / sum W^2 over the **groups**, and the largest share of one group: for the measured sample less background and fakes, for the simulation with both levels, and for the unfolded weights of each iteration (`enough_events`; one `false` makes the run `inconclusive`) |
| Size of the simulation | At least as many effective events in the simulation with both levels as in the measured sample less background and fakes, or `bootstrap` replicas with the source `simulation`. With such replicas it is a warning: their scatter is the error. For n replicas that scatter is itself uncertain by about 1/sqrt(2(n-1)): 71% with 2, 16% with 20 |
| Support | At most `unsupported_share` of the measured weight where the simulation has almost no event, and at most `unmatched_share` of the simulation where almost nothing was measured |
| Relation of the levels | If the samples differed clearly at the start, the last iteration brings the simulation at least 10% closer (`refolding`) in the detector feature that differed most |
| Description of the data | After the last iteration the largest difference of the cumulative distributions is below `refolding_distance` errors in every detector feature. It shows a training or a number of iterations that is too small, and some wrong responses |
| Tests at detector level | After the last iteration, without a classifier: mean, width and 10 cells of each detector feature, covariance and 4 by 4 cells of each pair, against their statistical errors (`detector_tests`). `inconclusive` if one fails, or if a shift of `detector_resolution` (0.2 widths) would not be found |
| No drift | No iteration is farther from the data than an earlier one by more than `refolding_rise` errors, counted from a distance of one error at least. `smallest_at_iteration` names the nearest iteration; it is no recommendation, because a choice made on the data needs its own study |
| Convergence | The last iteration changes the yield, and mean and width of each particle feature, by at most `last_change` (2%, or 0.02 widths; at least half a statistical error). `convergence` has the change per iteration |
| Alternative priors | All of this, and no part of the unfolded yield where the factor removes the simulation |

- **Support test.** An event has no counterpart if the ball around it that holds its 40 nearest events of its own sample holds at most 2 of the other one. It runs
  in ranks, for each feature, each pair and all together. It finds a compact group of events with a share of max(1.5%, 1% + 60 / n, 80 / n), n being the
  smaller sample (at most 100,000 are used); the output has the number for the run (`smallest_share_found`). Measured on toys: such a group is found in 95% to 100% of
  them (n = 2,000 to 200,000, up to 5 features), and equal densities never failed (100
  toys per case for n = 1,000 to 20,000, 20 for 100,000; 1 to 10 features without repeated values).
- Not found: smaller or widely spread groups, and an empty combination of three or more features that no pair shows, unless the ball in all features sees it.
- A simulation that is much broader than the data is allowed, but it exceeds `unmatched_share`: raise that limit after a look at the feature that is named.
- **What gives `ok` although the result is wrong**, because one pair of samples cannot show it: a detector response that differs between data and simulation
  (scale, shift, resolution, sign), a wrong luminosity where absolute numbers count, background or lost events that were removed before without a
  declaration, truth events where the simulation is empty at particle level, a selection that differs slightly, repeated events with new ids. With a warning only: undeclared
  fakes or lost events that hold a repeated value, below `repeated_share`. A bias smaller than `refolding_distance` errors at detector level is not seen either, and it
  can be larger at particle level.
- **What the tests at detector level can find.** `detector_error_rate` (5%) is the chance of a false alarm over all tests together, for two independent samples: half for the means, half for the rest,
  divided by their number. Measured: 4.5% in 2,400 pairs. `smallest_shift_found` gives for each detector feature the shift of the mean that is found in about 9 of 10 cases (measured 91%), and
  `smallest_particle_shift_found` the same for the particle level, through a straight-line fit of the response. **Read the second number: a smaller bias is not excluded by `ok`.** `null` means that no measured feature follows this one.
- **What no check at detector level can see:** a bias that the smearing hides (the particle-level number is then large), the size of the regularization bias, single tails, and a
  structure of three or more features that no pair shows. In a toy where only the sign of a product of three features differed, `ok` came with a tenth of the true effect.
- **How often `ok` was wrong**, in 400 random toys with 1 to 5 features (four shapes, correlations, equal, lognormal and signed weights, 2,000 to 50,000 events in each sample, lost events, fakes, background, 2 to 10
  iterations, a tenth with the network). "Off" is a mean by more than 0.05 widths or the yield by more than 3%, plus 3 standard errors of the measured sample; the error of the simulation is left out. The table is without the rule on the size of the simulation:

  | Features | Toys | `ok` | `ok` but off |
  | --- | --- | --- | --- |
  | 1 | 61 | 46 | 0 |
  | 2 | 88 | 75 | 1 |
  | 3 | 82 | 53 | 3 |
  | 4 | 95 | 74 | 2 |
  | 5 | 74 | 50 | 1 |
  | all | 400 | 298 | 7 (2.3%) |

  The worst `ok` mean was off by 0.10 widths, the worst yield by 8%. **All 7 had fewer simulated than measured events**: 7 of 145 `ok` there (4.8%), 0 of 153 with at least as many. Most of these errors have the size of
  the fluctuation of the simulation, which only replicas show. So such a run without replicas of the simulation is `inconclusive`: of the 298 `ok` results 153 stay, none of them off. The price are good results: without the rule 80 of 371 (22%) were
  `inconclusive`, 47 of 74 with 2 or 3 iterations and 33 of 297 (11%) with 4 or more; with it 218 (59%), and 157 of 297 (53%) with 4 or more, because half of the toys had a small simulation. Simulate more events, or run replicas.
- **`ok` speaks of means and yield only** (`ok_covers` in the output). **Widths and tails are worse:** in 23 of the 298 `ok` results a width was off by more than 8%, at most by 31%, and the content of the upper 5% of a feature was off by up to a fifth in small tries.
  If the width, a tail or a correlation is the result, study that quantity itself with a known target.

## Cross-fitting, ensembles, replicas, priors

- **Folds go by group** (event, run, seed), with the rule or a manifest of `make_grouped_splits.py --folds K`. An event never gets a weight from a model that
  saw its group. Later steps use weights that were made with models of other folds, so the separation is exact per training, not over the chain. If the measured
  events are simulated ones, give both tables the same rule.
- **Members** repeat the whole chain with other seeds; the weights are averaged per event (`mean` or `median`). [G] (Section III.E): typically 4 to 10
  trainings, 100 in two measurements, and the standard error over the members enters as an uncertainty. With XGBoost members differ only when
  `subsample` is below 1.
- **Replicas** give every group a Poisson(1) weight, independently in data and simulation, and repeat all trainings. [G] (Section III.I) quotes 50 to 100 replicas.
  With one member each, the scatter contains the training noise too. The covariance of R replicas has rank R - 1 at most.
- **`--prior-weights`** starts from another particle-level distribution. The factor must be a function of the particle-level features; anything else changes the
  response as well. It is scaled to keep the particle-level sum, so only its shape counts. One measurement estimated this uncertainty from a prior reweighted to describe the data with a method other than OmniFold ([G], Section III.F.1).
- **Cost:** iterations x steps (2 to 4) x folds x (members + replicas x members per replica + priors x members + members for closure) trainings. `trainings` in the
  output has the number. With 1,000,000 events per sample, 4 features and 4 threads, a run with 50 XGBoost trainings took 3 minutes and 1.2 GB.

## Rounds and iterations

Neither replaces the other: rounds decide what one training can learn, iterations undo the smearing. `iterations` has no default and the tool gives results for all of them.

- **One feature:** start with the default rounds (50 in step 1, 100 in the averages) and 4 to 6 iterations; 2 or 3 are mostly `not-converged`. In a fixed study a shift of 1 width with 5,000 events
  gave `ok` in only 13 of 20 toys (14 were asked for) although all 20 were good: events at the edge of the simulation, or a detector test that failed. The mean had an average bias of 0.02 widths there, below 0.001 with 10,000 events.
- **Several features** share the trees, so each gets fewer of them. Because the averages go on from the last iteration, later iterations make up for it: with 2 to 5 features and 5 iterations the
  means had an average bias of at most 0.01 widths (160 toys), without a change of the rounds. Do not lower the iterations below 4.
- **Large samples need more iterations.** The tests count statistical errors, so they see ever smaller differences: with 1,000,000 events and 5 iterations a width that was still 0.5% too large
  gave `inconclusive`. This is the bias that 5 iterations leave, not noise; with 300,000 events the same finding was gone after 10 iterations. If such a difference does not matter to you, say so with `detector_error_rate` and give its size.
- **Test your own setting.** Repeat the run with half and with twice the rounds (both keys) and with two more iterations. If a result moves by more than you can accept, the training is part of the result. Far fewer rounds (3 to 20)
  are mostly caught by the tests at detector level: with random settings of the training (3 to 316 trees, depth 1 to 6, 2 to 10 folds) 3 of 180 `ok` results were off.
- **When to trust `ok`:** at least as many effective simulated as measured events (or the scatter of the replicas used as error), 4 iterations or more, `smallest_particle_shift_found` below the bias that matters to you, stable under the test above, and a closure and a stress test passed. Without these, `ok` only says that nothing was found.
- **Too few iterations look good at detector level.** The refolded distance can be within its error while the mean at particle level is still off by several
  statistical errors. The tests at detector level are sharper but have the same limit. So a result that still moves at the last iteration is `inconclusive` (`not-converged`). Use more
  iterations and watch the refolded distance: when it rises, noise takes over. Settle the number in a study with a known target.
- **Stopping early on purpose** is a legitimate regularization: less variance for more bias toward the simulation. Declare it with `stopping: early`. The
  verdict can then be `ok`, with a warning that names the last change. That change is not the bias, which can be several times larger. Its size
  and its place in the uncertainty belong to hep-statistics.
- A small last change is no proof either: with strong smearing or long tails the steps are small and the bias is not.

[G] (Section III.B.1.a): most measurements used about 5 and one neutrino study 20 to
40; the number was chosen in studies with a known target. Make that choice before looking at the unfolded data, with
hep-statistics.

## What to read in the output

| Block | Use |
| --- | --- |
| `verdict`, `reasons`, `warnings`, `ok_covers`, `run_status` | The result of the run, on stdout (there `run_status` is `status`), in `run_summary.json` and again inside `reweighting_validation` |
| `reweighting_validation.closure` | One half of the simulated groups unfolded with the other half. The differences are given without a verdict; their errors do not contain the amplification by the unfolding. Passing it says nothing about another truth: add pseudo-data from another generator, and a stress test with reweighted pseudo-data ([G], Section III.G) |
| `reweighting_validation.prior_dependence` | Shift of yield and bins per prior and iteration |
| `reweighting_validation.unmatched_events` | Numbers and treatment of fakes and lost events |
| `histograms.json` | Contents, covariance over the replicas for all bins together: input for the coverage study of hep-statistics, which must repeat the whole training in each toy |
| `weights.npz` | One row per simulated event; every observable of the particle level can be filled later with these weights. Only features that entered step 2 are unfolded |

In a study of one shifted Gaussian (200 toys, 5,000 events per sample, 25 replicas, 6 bins) the replica error was 1.02 to 1.30 times the true scatter.
One such error covered the truth in 0 to 33% of the toys after 1 iteration, where the bias dominates, in 62 to 76% after 3 and in 65 to 78% after 5. This
is one example, not a statement about coverage.

`write_ml_artifact.py --run-summary <out-dir>/run_summary.json` makes the `ml-artifact` with the task `reweighting`. The models are not kept, only their hash.
The artifact holds the block `reweighting_validation` with the verdict, its reasons, the warnings and `ok_covers`. The writer also writes it for an `inconclusive` run, with exit 0 and no message: read
`extension.reweighting_validation.verdict` before you use such an artifact.
