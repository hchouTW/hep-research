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
- With binned inputs the method is iterative Bayesian unfolding ([O], Eq. 4 and the text after it; [G], Section II). Test it that way once: one-hot bin
  features and a classifier that has converged. 200 trees at rate 0.1 agree with the D'Agostini iterations; 50 do not.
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
  So the leaf limit `min_child_weight` counts effective events: it is multiplied by the spread of the weights. More rounds or deeper trees bring the drift back.
- Reweighting cannot create events: measured events where the simulation has none put their yield on other events. The classifier does not show this
  reliably, so a test without one runs first (next section).

## When the verdict is inconclusive

Exit 3, the files are written, and the reasons name the sample, the feature and the limit. All limits are proposals (`limits`).

| Check | What it needs |
| --- | --- |
| Enough events | `effective_events` = (sum W)^2 / sum W^2 over the **groups**, and the largest share of one group: for the measured sample less background and fakes, for the simulation with both levels, and for the unfolded weights of each iteration |
| Support | At most `unsupported_share` of the measured weight where the simulation has almost no event, and at most `unmatched_share` of the simulation where almost nothing was measured |
| Relation of the levels | If the samples differed clearly at the start, the last iteration brings the simulation at least 10% closer (`refolding`) in the detector feature that differed most |
| Description of the data | After the last iteration the largest difference of the cumulative distributions is below `refolding_distance` errors in every detector feature. It shows a training or a number of iterations that is too small, and some wrong responses |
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
- **How often `ok` was wrong**, in 400 random toys of one feature (four shapes, shifts up to 1.2, 2,000 to 40,000 events, with and without lost events, fakes and
  background, 2 to 8 iterations): 307 were `ok`, and in 4 of them (1.3%) mean or yield was off by more than 0.05 widths or 3%, plus 3 standard errors; the worst mean
  by 0.13 widths, after 8 iterations with a smearing of 1.4 widths of the truth. The other three had 2,000 to 5,000 simulated events against 25,000 or more
  measured ones. A simulation smaller than a fifth of the data is a hint, no proof: over three such searches 5 of 81 `ok` results
  were off there, 9 of 797 elsewhere. Use at least as many simulated as measured events. The check for convergence stopped 72 toys alone, 13 of them wrong and 59 good, mostly with 2 to 4
  iterations. For a Gaussian shifted by 0.5 to 1 width no `ok` mean was off by more than 0.05; a shift of 1.5 widths was always `inconclusive`.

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
  output has the number. With 1,000,000 events per sample, 4 features and 4 threads, 50 XGBoost trainings took 2.5 minutes and 1.1 GB.

## Iterations

`iterations` has no default and the tool gives results for all of them.

- **Too few iterations look good at detector level.** The refolded distance can be within its error while the mean at particle level is still off by several
  statistical errors. So a result that still moves at the last iteration is `inconclusive` (`not-converged`). Use more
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
| `reweighting_validation.closure` | One half of the simulated groups unfolded with the other half. The differences are given without a verdict; their errors do not contain the amplification by the unfolding. Passing it says nothing about another truth: add pseudo-data from another generator, and a stress test with reweighted pseudo-data ([G], Section III.G) |
| `reweighting_validation.prior_dependence` | Shift of yield and bins per prior and iteration |
| `reweighting_validation.unmatched_events` | Numbers and treatment of fakes and lost events |
| `histograms.json` | Contents, covariance over the replicas for all bins together: input for the coverage study of hep-statistics, which must repeat the whole training in each toy |
| `weights.npz` | One row per simulated event; every observable of the particle level can be filled later with these weights. Only features that entered step 2 are unfolded |

In a study of one shifted Gaussian (200 toys, 5,000 events per sample, 25 replicas, 6 bins) the replica error was 1.02 to 1.31 times the true scatter.
One such error covered the truth in 0 to 32% of the toys after 1 iteration, where the bias dominates, in 50 to 75% after 3 and in 62 to 77% after 5. This
is one example, not a statement about coverage.

`write_ml_artifact.py --run-summary <out-dir>/run_summary.json` makes the `ml-artifact` with the task `reweighting`. The models are not kept, only their hash.
