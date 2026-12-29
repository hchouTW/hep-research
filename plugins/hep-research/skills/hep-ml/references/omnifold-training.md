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

- Steps 1 and 2 are Eq. (3) and the two steps after it in [O]; 1b and 2b are steps (ii)(b) and (ii)(e) in Section 2 of [S].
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

- **The table must hold the unmatched events.** If they were removed before, `none` passes the check and the result is wrong: in the toy of the tests
  (efficiency 0.5 to 0.9, 15% fakes) the yield is off by about 11%. Declared, it comes back.
- [S] (Section 2) gives the average weight or a weight of 1 as the two choices for unmatched events. [G] (Section III.D.b) quotes better convergence for the
  average weight than for including these events directly.
- **Normalization.** `fakes: prior` and both background treatments compare absolute numbers: scale the weights of the simulation and of the background to the
  luminosity of the measured sample first. Otherwise the scale of the simulation drops out after the first iteration, except with `inefficiency: prior`.
- [G] (Section III.D.a) recommends simulated background as events with negative weights for backgrounds that matter, and lists tests of such methods as
  open work (Section IV.A). `add-to-simulation` needs no negative weight.
- **Negative weights.** Signed training is unstable where the net weight of a region is near zero ([ml-analysis-weights.md](ml-analysis-weights.md)). One
  measurement replaced such weights by positive ones with a smaller spread before the unfolding ([G], Section III.C.b); the tool does not do this.
- Limits of the method that no setting removes: the detector response of the simulation is taken as right ([O], Appendix), and a feature that drives the
  response but is not an input biases the result ([O], introduction).

## Ratios, empty regions, dominance

- The ratio is exp(margin) of the classifier times the ratio of the class sums. It does not go through p / (1 - p), so p near 1 is no division by zero.
- With `renormalize` each ratio is scaled so that the reweighted sum equals the target sum. The factor is in `checks` (`reached_over_wanted`); one far from 1
  means a badly trained ratio.
- Reweighting cannot create events. Measured events where the simulation has none put their yield on other events. The tool looks for a measured share above
  `unsupported_share` outside the simulated range of a feature, or with a step-1 density ratio above `support_ratio`. It cannot see truth events in a region of the
  particle level that the simulation leaves empty.
- `effective_events` = (sum W)^2 / sum W^2 over the weights W of the **groups**. Too few of them, or one group with too large a share, also give `verdict:
  inconclusive` (exit 3; the files are written). All limits are proposals and can be changed in `limits`.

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
  response as well. One measurement estimated this uncertainty from a prior reweighted to describe the data with a method other than OmniFold ([G], Section III.F.1).
- **Cost:** iterations x steps (2 to 4) x folds x (members + replicas x members per replica + priors x members + members for closure) trainings. `trainings` in the
  output has the number. With 1,000,000 events per sample, 4 features and 4 threads, 50 XGBoost trainings took 4.3 minutes and 1.2 GB.

## Iterations

`iterations` has no default and the tool gives results for all of them. [G] (Section III.B.1.a): most measurements used about 5 and one neutrino study 20 to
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

In a study of one shifted Gaussian (200 toys, 5,000 events per sample, 25 replicas, 6 bins) the replica error was 1.03 to 1.30 times the true scatter.
One such error covered the truth in 0 to 35% of the toys after 1 iteration, where the bias dominates, in 60 to 76% after 3 and in 64 to 76% after 5. This
is one example, not a statement about coverage.

`write_ml_artifact.py --run-summary <out-dir>/run_summary.json` makes the `ml-artifact` with the task `reweighting`. The models are not kept, only their hash.
