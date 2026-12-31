# Simulation-Based Inference: the Training Side

Training neural estimators for inference when the likelihood is only available through a simulator. The validity of
the resulting intervals, coverage claims and the final statistical result belong to hep-statistics
([ml-assisted-inference.md](../../hep-statistics/references/ml-assisted-inference.md)). This file covers choosing
and training the estimator, and the diagnostics the ML side must hand over. The overview is
[scientific-machine-learning.md](scientific-machine-learning.md). Citations were looked up on INSPIRE-HEP or arXiv
on 2026-10-13. For a review of the field, see Cranmer, Brehmer, Louppe, PNAS 117 (2020) 30055, arXiv:1911.01429.

## Choosing the estimator

| Estimator | Learns | Use when | Watch |
|---|---|---|---|
| NRE (ratio) | r(x; θ₀, θ₁) or r(x, θ) via a classifier | Frequentist tests, likelihood scans, NSBI in collider analyses | Calibration of the classifier output (Cranmer, Pavez, Louppe, arXiv:1506.02169) |
| NPE (posterior) | p(θ\|x) with a conditional flow | Bayesian analysis; fast amortized posteriors | The training prior is baked in; change it by importance reweighting with the prior ratio (within its support) or retrain |
| NLE (likelihood) | p(x\|θ) with a conditional flow | Combining many observations or experiments; MCMC on top | Needs low-dimensional x or a summary; MCMC diagnostics are still needed |

- **Per-event and per-dataset inference.** For per-event x, a ratio or likelihood estimate multiplies over events;
  errors multiply too, so per-event calibration matters more than for one-shot inference.
- **Summary statistics.** If x is high-dimensional, either learn a summary jointly with the estimator or use a
  physics summary. A learned summary that discards information costs sensitivity, not validity. Validity costs come
  from miscalibration.

## Training

- **Parameter sampling defines the training domain.** Sample θ (and nuisance parameters ν) over a range that
  comfortably contains the region the inference will explore. For NPE that sampling distribution *is* the prior.
  For NRE and NLE, it only sets where the estimator is reliable; record it, and treat queries outside it as
  extrapolation.
- **Nuisance parameters.** Include ν as simulator parameters and either learn them jointly (then marginalize or
  profile) or parameterize the estimator in ν. Learning only at nominal ν and adding systematics afterwards is not
  equivalent.
- **Simulation budget.** Hold out simulations at parameter points not used in training, for the closure checks.
  Split by parameter point and simulation seed.
- **Ensembles.** Train several estimators (different seeds, data subsets). Averaging reduces variance, and the spread
  is a method uncertainty to hand over. Balanced NRE pushes estimators towards conservative, not overconfident,
  posteriors (Delaunoy et al., arXiv:2208.13624).
- **Event weights.** Signed simulation weights need the treatment in [ml-analysis.md](ml-analysis.md); for ratio
  estimation with signed weights, see Drnevich et al., arXiv:2410.10216.

## Diagnostics to hand over

1. **Ratio calibration** (NRE): with r = p₁/p₀, the identities E₀[r] = 1 and E₁[1/r] = 1 on held-out data, plus
   the classifier's reliability, with the power of that test stated. `hep-statistics/scripts/ratio_estimation.py` is an
   experimental starting point.
   A classifier ratio used only to reweight stored MC for one correction node (cross-fitting, calibration, the
   prior ratio, effective sample size) is not SBI: [learned-density-ratio-reweighting.md](learned-density-ratio-reweighting.md).
2. **Closure on a known problem:** a toy where the likelihood is analytic, processed by the same pipeline.
3. **Posterior calibration** (NPE/NLE):
   - **Simulation-based calibration (SBC):** rank histograms should be uniform (Talts et al., arXiv:1804.06788).
   - **TARP**, an expected-coverage test that needs only samples from the estimated posterior (Lemos et al.,
     arXiv:2302.03026).
   - **Coverage in bins of the data:** averaging over the prior can hide regions that fail. A correct posterior is nominal in every bin of a
     quantity computed from the data alone, but not in bins of the true θ. Coverage at fixed θ is a frequentist property, checked by
     hep-statistics for the final interval.
4. **Sharpness beside coverage.** A posterior can be calibrated and uninformative (the prior is calibrated); report
   its width (for example the posterior standard deviation or the expected interval length per θ) next to coverage.
   Neural posterior and ratio estimators can be overconfident: a benchmark found that NPE, NRE, NLE and ABC variants
   all can yield overconfident approximations, and that ensembling reduces the problem (Hermans et al., arXiv:2110.06581,
   TMLR version per its arXiv comment, abstract read 2026-10-14). Check coverage before trusting a sharp posterior.
5. **Simulator misspecification:** posterior or likelihood predictive checks against data in control regions. SBC
   cannot detect a wrong simulator; this check can.
6. **The handover:** these diagnostics, the training domain, and the ensemble spread go to hep-statistics in the
   `ml-artifact`. The coverage claim for the final interval is made there, with toys through the full pipeline.

## Diagnostics from files

`<plugin root>/skills/hep-ml/scripts/sbi_diagnostics.py` checks posterior draws or ratio estimates of any framework, stored as `.npz`,
Parquet, ROOT or CSV. Its error rate (default 5%) is that of the whole report. Exit 0: every check ran, found nothing and could have found the
declared faults; 1: miscalibrated; 3: inconclusive, with the reasons.

```
python3 sbi_diagnostics.py --estimates posterior.npz --kind posterior --draws-are independent \
  --truth-columns theta --draw-columns draws --data-columns x_mean        # theta [N, D], draws [N, L, D], x_mean [N]
python3 sbi_diagnostics.py --estimates ratio.npz --kind ratio --log-ratio-column log_r    # label 1: drawn from p1, the numerator
```

**Input.** True parameters from the prior of the posterior, one simulated data set each, none used in training. The first axis is the
simulation; some frameworks return the draws first. Draws count once each: weighted draws, for example after importance reweighting, are
resampled to unweighted ones first, from many more draws than are kept, since copies are not independent draws. `notes`
names unused columns with one value per draw, which may be weights. Memory grows with N x L (about 7 GB for
100,000 x 1,000): for more, use fewer draws of each simulation or a random part of the simulations.

| Check | What a correct posterior does | Blind to |
|---|---|---|
| Ranks (SBC) | The true value has L + 1 equally likely ranks among L draws | Faults that cancel over the prior |
| TARP | The same for the distance to a random point, for all parameters at once | A posterior that ignores the data, if the point does not depend on them (arXiv:2302.03026, Section 4.3) |
| Bins of the data | The same in every bin | What does not change along the chosen quantity |
| Sharpness | – (no verdict) | Width 1 relative to the prior: calibrated and useless |

- **Levels are counted in ranks.** Central intervals accept a..L-a and have the nominal level (L + 1 - 2a)/(L + 1). Sample quantiles and k/L are
  off by about 1/L, which large samples of simulations report as a fault.
- **Bins come from the data alone:** a summary statistic, an energy, a number of hits. Not from the true parameter: for a correct posterior the
  coverage is then too high in the middle of the prior and too low at its edge (`--true-value-bins` shows it, without a verdict). Not from
  the draws under test, which share their fluctuation with the ranks. The tool names a column that is recognized as one of these; a noisy
  copy of the true value, a mixture of several parameters or a column of a few draws can escape. Data that fix a parameter almost exactly
  look the same if the posterior is far too wide: the message names both readings. Checks that the values do not allow are listed as not made.
- **Which quantity?** One that the posterior should depend on, and one that describes the conditions (multiplicity, angle, exposure). Every
  further column and bin raises the number of tests, and so the size of the fault that can still be found.
- **Draws must be independent.** Declare chains with `--draws-are correlated`, in the order of the sampler and without burn-in: they are
  thinned until the autocorrelation is at most 0.02, or 3 of its standard errors for few or short chains; the limit used and the number of
  draws left are reported, and above 0.1 the chains are not tested. Serial correlation, copies and shared
  random numbers in draws that were called independent make the report inconclusive. Shuffled chains and chains that all missed a mode
  look like independent draws.
- **Finding nothing needs power.** The report gives the chance to find a posterior too narrow by 0.7 or shifted by 0.3 of its width, everywhere
  and in one bin, for the given numbers of simulations, draws and tests. Below 0.8 it is inconclusive: use more simulations or fewer
  tests, not a larger error rate. These faults are a choice (`--power-width`, `--power-shift`); smaller ones can remain. A wrong correlation between
  parameters shows only in TARP, or in a parameter that you add yourself, such as a sum or a product.
- **Reading a finding.** `too-narrow`: overconfident; `shifted-low`: the draws lie below the true values. Found in bins only: look which bins, and
  compare with the training domain. After a change of the estimator, test on new simulations.

**Ratios.** r = p1/p0 is tested through the probability of p1 that it implies, which is bounded, in bins of r. E0[r] = 1 and E1[1/r] = 1 are listed with
their errors and tested only when the error of the mean means something: with rare large ratios the mean lies below 1 in most samples even
for an exact ratio, and the report is then inconclusive and gives the effective number of events. If the two samples are too far
apart for that, check the ratio between closer hypotheses, or the final interval. Events count once: weighted events and several ratios
from one simulation are outside the method. A ratio that depends on parameters is checked
at one pair of points per call, or over the prior: label 1 for pairs (θ, x) simulated together, label 0 for pairs whose θ comes from
another draw of the prior, with different simulations for the two labels.

The output has the block `sbi_validation` (posteriors only). Copy it into the run summary of the training under this name, then run
`scripts/write_ml_artifact.py`. For the task `inference` it also needs `--calibration`, else it refuses. For a posterior used as trained, without a
map fitted afterwards, write: `{"calibration": {"method": "none, posterior as trained", "fit_sample": <training simulations>, "validation":
{"metric": "coverage of the 68% interval", "sample": <simulations of this check>, "after": <one number>}}}`. The number is
`observed` from `coverage.intervals`, of the parameter farthest from `nominal`; the two samples must be different ones. The block covers the trained estimator on its simulator; the coverage of the
final interval belongs to hep-statistics, and a wrong simulator is not seen here.
