# Ablation and Design Review Reference

Establishing that a change helped. Most reported improvements are confounded, within seed noise, or bought by a budget
the baseline did not get. Test: `<plugin root>/skills/hep-ml/scripts/compare_model_runs.py` with per-event scores
(`--baseline-events`, `--variant-events`, `--metric auc` or `rmse`; columns in `--help`).

- **Seed variance is one floor.** Run the baseline more than once; an improvement smaller than the spread of an
  unchanged configuration is unsupported. Report the distribution, never best-of-N (its expectation rises with N).
- **The size of the test sample is the other floor.** All seeds are scored on the same finite test sample, which favours
  one model by chance, and more seeds do not average that away: two equally good models, 5 seeds each on 2,000 test
  events, differed "significantly" over the seeds in 57 of 60 synthetic trials. The tool adds both variances: a bootstrap
  over test groups, paired between the models, and the spread over the seeds. Give the `group` (run, event) when rows are
  correlated; without it the interval is too narrow. "Not supported" with the larger part from the test sample asks for
  more test events, otherwise for more seeds. Use at least 5 seeds: where the seeds dominate, equal models differ at the
  95% level in up to 13% of toys with 2 seeds and 8% with 3.
- **Look at the score of each seed.** If one arm is skewed from seed to seed (hardly trained, or some trainings fail), 5 seeds
  are too few. With synthetic networks and simulated scores, a 95% interval covered 90 to 93%, and a stable baseline against an
  unstable variant of equal mean AUC gave a false "better" in 8% instead of 2.5%. Train further or use 20 seeds (about 94%); 10 did not repair it.
- **Seed scores alone** (one number per seed) carry only the first floor. An interval that excludes zero then reads
  `seed-difference-only`: a statement about this test sample, not about the models. Below 10 seeds it is a Student-t
  interval on the seed means, with the exact permutation p-value beside it.
- **Matched budgets:** the same compute (FLOPs or wall-clock, say which), the same tuning effort (re-tune the learning
  rate for both: an untuned baseline is the most common confound), the same data and preprocessing, the same
  evaluation and checkpoint selection on validation.
- **One change at a time.** Bundled changes cannot be attributed; ablate them afterwards (leave-one-out shows what is
  load-bearing, add-one-in what is sufficient; disagreement between the two reveals interactions).
- **Statistics:** pair the comparison (same data, splits, seeds), report an interval on the difference (overlapping
  individual error bars do not imply no difference), correct for many variants or confirm the winner on a held-out
  set, and weigh practical against statistical significance (a reliable 0.1% gain that doubles inference cost is not
  an improvement).

| Symptom | Likely confound |
|---|---|
| gain vanishes on a re-run | seed noise, one baseline run |
| gain disappears when the baseline LR is retuned | the change was a learning-rate change |
| gain shrinks with scale | a regularization effect superseded by more data |
| gain only for one checkpoint | checkpoint selection on the test set |
| large gain from a tiny change | something else changed: check the diff |

An ablation shows a component's contribution, not its mechanism: "the model uses X for reason Z" needs the checks in
[interpretability-and-explainability.md](interpretability-and-explainability.md). Deliver seeds and spreads, the
matched quantity, the paired interval, per-component ablations (or a statement that results are bundled), the
checkpoint rule, and the cost of the change beside its benefit.
