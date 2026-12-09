# Two-sample, k-sample and unbinned goodness-of-fit tests

Purpose: test whether two or more samples of unbinned events (eras, data halves, data and weighted simulation,
control regions) share one distribution, or whether one 1D sample follows a declared family, with p-values that hold
at the sample sizes in hand. Tool: `two_sample.py` (skill script; needs NumPy and SciPy), its engine
`core/stats/distribution_tests.py`, and `split_consistency.py --mode unbinned` for split samples. The domain-shift
report of hep-ml ([robustness and distribution shift](../../hep-ml/references/robustness-and-distribution-shift.md),
`domain_shift_report.py`) stays the tool for simulation-versus-data shift of model inputs (per-feature distances, the
classifier test); it uses asymptotic KS p-values with effective sizes, these tests calibrate by resampling.

## Contents

1. [Choosing a statistic](#choosing-a-statistic)
2. [Calibration](#calibration)
3. [Weights](#weights)
4. [Goodness of fit with fitted parameters](#goodness-of-fit-with-fitted-parameters)
5. [Split samples](#split-samples)
6. [Applicability conditions](#applicability-conditions)
7. [Validation](#validation)

## Choosing a statistic

| Statistic | Dimension | Sensitive to | Notes |
|---|---|---|---|
| `energy` | any | location, scale, correlation; good all-round power | Euclidean distances; no tuning parameter |
| `mmd` | any | depends on the kernel width | Gaussian kernel; `--bandwidth median` (median pooled distance) or a width fixed in advance |
| `knn` | any | local differences, many dimensions | Schilling's same-label neighbour fraction, `--neighbours` (5); permutation only; a tied k-th neighbour distance shares the remaining places equally ([Ties](#ties-and-discrete-data)) |
| `ad` | 1 | tails and shape | k-sample Anderson-Darling (Scholz-Stephens; Pettitt for two samples); with ties the right-continuous A2kN, not the midrank A2akN |
| `ks` | 1 | the largest CDF difference; weak in the tails | for unweighted samples a rank statistic with discrete p-values; weighted ECDF differences are continuous |

`--scale pooled-std` (default) divides each coordinate by its pooled standard deviation, so coordinates with
different units weigh alike; `none` keeps the units. The scale and the median bandwidth use the pooled events without
labels, so they are the same in every permutation. A kernel width tuned by looking at which sample is which (for
example the width that maximizes the statistic) is not permutation invariant: it must be chosen inside every
permutation, which this tool does not do; fix it in advance or use the median heuristic.

Tests of two or more samples answer "same distribution?", not "same mean?". A large p-value says the samples are not
distinguished by this statistic at this size; it does not show they are identical (state the power, [Validation](#validation)).

## Calibration

Every resampled p-value is `(1 + #{T_b >= T_obs}) / (B + 1)`, never `k/B`; ties count as exceedances. For the
permutation test of exchangeable pairs and for the parametric bootstrap of a pivotal statistic (the goodness-of-fit
families below) this gives P(p <= alpha) <= alpha at any size. The centered bootstrap has no such guarantee: it is
asymptotic and can reject too often at small sizes, which is why its validated range below is enforced. The default
`--resamples 999` makes alpha (B + 1) an integer at 0.01, 0.05 and 0.1.

- `permutation`: the labels are permuted together with the (x, w) pairs. Exact for any sample size when the pairs are
  exchangeable under the null: independent events, the same joint distribution of (x, w) in every sample.
- `bootstrap` (centered bootstrap): each sample's (x, w) pairs are resampled with replacement within the sample, and
  the statistic is evaluated on the differences between the resampled and the observed sample measures (the null of
  equal weighted distributions). It keeps each sample's own weight distribution and its dependence on x, which the
  permutation null does not. It is asymptotic; its size is validated only at the configurations listed under
  [Validation](#validation) (200 against 200 events, smallest effective size about 165 in one coordinate and about
  115 in three, one weight distribution), and 100 is the enforced lower bound: a smallest effective size below 100 is
  rejected unless `--allow-outside-validated-range` is given, and such a run is labeled `outside-validated-range`.
  Not for `knn` (refused).

## Weights

- Weights must be >= 0: negative weights are rejected (`non-negative-weights`). There is no signed-weight mode;
  resolve negative weights first (for example by positive reweighting) and say how.
- Unweighted samples, or weights constant within each sample, permute as unweighted samples.
- Weights that vary within a sample: permuting (x, w) pairs tests equal joint (x, w) distributions, which is not the
  question when one sample is data and the other weighted simulation. `permutation` then routes to `bootstrap`
  (`weight-exchangeability`, ledger `method-switched`), unless every sample is the same kind of weighted events and
  `--applicability` declares `joint-exchangeable` with a justification.
- The output reports each sample's effective size n_eff = (sum w)^2 / sum w^2.

## Ties and discrete data

- Permutation p-values stay exact with tied or discrete data (integer features such as multiplicities, clipped or
  rounded values, repeated events) for every statistic: `energy`, `mmd`, `ks` and `ad` depend only on the pooled
  events and the tie groups, and `knn` takes its neighbours without reference to the event order: when several events
  lie at the k-th neighbour distance of an event, the places left after the closer events are shared equally among
  all of them (distance 0 included). Its distances are computed from the coordinate differences of each pair, so
  coincident events are exactly 0 apart whatever their position in the input. Without such ties this is the usual
  statistic; the output field `events_with_tied_kth_neighbour` counts the events that share places. (Taking the
  first neighbours in the pooled order instead would favour the sample listed first and make the test invalid on
  tied data.)
- The centered bootstrap is asymptotic with or without ties; ties add nothing that its validated range covers.
- The goodness-of-fit families are continuous. Tied or rounded values compared with a continuous model distort both
  the Kolmogorov reference and the parametric bootstrap, by an amount that grows with n and with the grid in units of
  the width (roughly with sqrt(n) times the grid over the width). Rejection rate of the correct N(0, 1) model at
  alpha 0.05 for N(0, 1) values rounded to a grid (login-node check, 4000 toys per reference entry, 1000 per
  bootstrap entry, B = 199):

  | n | reference, grid 0.25 | reference, grid 0.1 | parametric bootstrap, grid 0.25: ks | ad |
  |---|---|---|---|---|
  | 10 | 0.031 | 0.051 | 0.082 | 0.056 |
  | 20 | 0.088 | 0.045 | 0.121 | 0.071 |
  | 50 | 0.126 | 0.066 | 0.250 | 0.121 |
  | 100 | 0.200 | 0.080 | 0.510 | 0.215 |
  | 200 | 0.395 | 0.105 | | |
  | 1000 | 1.000 | 0.409 | | |

  At small n the error can go either way (the reference is conservative at n = 10 on the 0.25 grid); at large n
  ties make both tests anti-conservative. Both operations warn (`no-ties`). Resolve it by modelling the resolution
  (round the model the same way and compare with a two-sample permutation test against rounded model events), or
  treat a rejection as possibly caused by the rounding alone. (Conservative behaviour of the Kolmogorov test with
  ties is guaranteed only for a discrete hypothesized model, which this tool does not offer.)

## Goodness of fit with fitted parameters

`gof-reference` uses the exact Kolmogorov distribution (`scipy.stats.kstwo`), valid only for a continuous model whose
parameters were fixed independently of the sample (`"parameters_source": "external"`). When the parameters were fitted
to the same sample, the KS and AD reference distributions do not apply (the Lilliefors problem): the fitted model is
closer to the data than the true one, and the naive p-values are far too large (for 50 Gaussian values with fitted
mean and width, the naive KS p-value is below 0.05 in well under 5% of samples; `test_two_sample.py` writes this as a
negative test). The run routes to `gof-parametric-bootstrap`, which refits the parameters in every replicate (for
location-scale families the null distribution of the statistic is then free of the parameters). Omitting
`parameters` fits gaussian or exponential by maximum likelihood; uniform needs given parameters.

For a multivariate or unbinned goodness of fit, compare the data with a large sample generated from the model using a
two-sample test. If the model was fitted to the same data, that p-value is conservative for the same reason; calibrate
it with a parametric bootstrap that repeats the fit (declare `reference-not-fitted` only when no fit used the data).

## Split samples

`split_consistency.py --mode unbinned --input splits.json --seed S [--statistic energy] [--calibration permutation]
[--alpha A]` runs the k-sample test of `two_sample.py` on event lists (`{"splits": [{"id", "events", "weights"?}]}`),
one overall p-value for all splits, with the ledger of the operation run. Run it before deciding to merge eras: the
default remains the joint fit with era nuisance parameters, since merging only when the test does not reject makes a
pretest estimator. The centered bootstrap's validated range holds here too: splits with an effective size below 100
need `--allow-outside-validated-range`, and the result is labeled `outside-validated-range`. With `--alpha` the
verdict is `inconsistent` when p < alpha (strictly, as in the binned mode), which is at least as conservative as the
rule p <= alpha used elsewhere here: for a continuous statistic (energy, mmd) the size is lower by at most 1/(B + 1); for a
statistic whose resampled values tie (unweighted ks, knn) by P(p = alpha), which can be larger.

## Applicability conditions

Declared in `contracts/tool_contracts/two_sample.json` (operations `permutation`, `bootstrap`, `gof-reference`,
`gof-parametric-bootstrap`; [applicability](applicability.md) for the `--applicability` file):

| Condition | Operations | On fail |
|---|---|---|
| `non-negative-weights` | permutation, bootstrap | reject |
| `weight-exchangeability` (unweighted, constant within samples, or `joint-exchangeable` declared) | permutation | route to bootstrap |
| `exchangeable-under-null` (declared) | permutation | warn |
| `mass-statistic` (not `knn`) | bootstrap | refuse |
| `validated-sample-size` (smallest n_eff >= 100) | bootstrap | warn; below 100 the cap rejects the run (see Caps) |
| `independent-events` (declared) | bootstrap, gof-reference, gof-parametric-bootstrap | warn |
| `reference-not-fitted` (declared) | permutation, bootstrap | warn |
| `enough-resamples` (B >= 999, `[Proposal]`) | permutation, bootstrap, gof-parametric-bootstrap | warn |
| `reference-distribution-known` (`ks` only) | gof-reference | route to gof-parametric-bootstrap |
| `parameters-independent-of-sample` | gof-reference | route to gof-parametric-bootstrap |
| `no-ties` | gof-reference, gof-parametric-bootstrap | warn |

Caps: resamples <= 100000 (partition beyond); pooled events <= 5000 for `energy`, `mmd`, `knn` and <= 100000 for
`ad`, `ks` and a goodness-of-fit sample (overridable with `--allow-outside-validated-range`); the centered bootstrap's
smallest effective sample size >= 100 (a lower bound, overridable; it also applies when a permutation routes to the
bootstrap). Runs beyond a cap carry the label `outside-validated-range`.

## Validation

The uniformity of the p-values under the null (acceptance of TST-1) and the power curves are preregistered studies
run as batch jobs (studies `uniformity` and `power` of TST-1; their results are in `VALIDATION.md`, sections
HEPSTATS-TST1-POWER, HEPSTATS-TST1-UNIFORMITY and HEPSTATS-TST1-UNIFORMITY3). The tested configurations: permutation with one and three
coordinates, unequal sizes, weighted
samples declared joint-exchangeable and three samples; the centered bootstrap of 200 unweighted against 200 weighted
events (effective size about 165 in one coordinate, about 115 in three); the parametric bootstrap with fitted Gaussian
and exponential parameters and the exact Kolmogorov reference with fixed parameters (n = 50). The centered bootstrap at
50 against 50 events (effective size about 40) is recorded, not validated: a login-node exploration before the study
(400 toys per point, B = 199) gave rejection rates of 0.05 to 0.07 at alpha = 0.05 there, and up to 0.09 (KS) at 30
against 30 events.

Uniformity (10000 toys per configuration, B = 999): every tested configuration lies within its preregistered bound
at alpha = 0.01, 0.05 and 0.10 except G-exponential-ad (parametric bootstrap of AD, exponential family, n = 50) at
0.01, 0.0136 against 0.01 +- 0.0032, so the preregistered verdict is fail; no code cause was found (the statistic is
pivotal and the test exact in theory). The preregistered retest of that configuration (40000 toys, fresh seeds)
passes: 0.00975, 0.0492 and 0.1000 at alpha = 0.01, 0.05 and 0.10, within 0.0011, 0.0023 and 0.0032, so its
acceptance follows the retest, while the first verdict stays on record (VALIDATION.md HEPSTATS-TST1-UNIFORMITY3). With
it every tested configuration passes. The centered bootstrap at 50 against 50 events (recorded) rejects above alpha: up to 0.063
(ks) at 0.05.

Power curves (study `power`, 1000 toys per point, B = 999; rejection rate at alpha = 0.05 with its binomial
error, in parentheses at alpha = 0.01; recorded, no threshold):

1D location shift (100 vs 100 events, permutation):

| statistic | shift = 0.0 | shift = 0.1 | shift = 0.2 | shift = 0.3 | shift = 0.5 |
|---|---|---|---|---|---|
| energy | 0.061 ± 0.008 (0.013) | 0.104 ± 0.010 (0.034) | 0.276 ± 0.014 (0.125) | 0.515 ± 0.016 (0.282) | 0.941 ± 0.007 (0.822) |
| mmd | 0.046 ± 0.007 (0.013) | 0.088 ± 0.009 (0.027) | 0.246 ± 0.014 (0.088) | 0.445 ± 0.016 (0.221) | 0.862 ± 0.011 (0.691) |
| knn | 0.042 ± 0.006 (0.006) | 0.050 ± 0.007 (0.013) | 0.082 ± 0.009 (0.016) | 0.113 ± 0.010 (0.035) | 0.391 ± 0.015 (0.188) |
| ad | 0.051 ± 0.007 (0.010) | 0.113 ± 0.010 (0.029) | 0.294 ± 0.014 (0.122) | 0.534 ± 0.016 (0.305) | 0.931 ± 0.008 (0.779) |
| ks | 0.050 ± 0.007 (0.012) | 0.075 ± 0.008 (0.015) | 0.187 ± 0.012 (0.077) | 0.414 ± 0.016 (0.190) | 0.871 ± 0.011 (0.639) |

1D scale factor (100 vs 100 events, permutation):

| statistic | scale = 1.1 | scale = 1.2 | scale = 1.3 | scale = 1.5 |
|---|---|---|---|---|
| energy | 0.062 ± 0.008 (0.012) | 0.117 ± 0.010 (0.021) | 0.214 ± 0.013 (0.034) | 0.595 ± 0.016 (0.177) |
| mmd | 0.076 ± 0.008 (0.019) | 0.177 ± 0.012 (0.053) | 0.391 ± 0.015 (0.136) | 0.771 ± 0.013 (0.489) |
| knn | 0.072 ± 0.008 (0.015) | 0.099 ± 0.009 (0.023) | 0.152 ± 0.011 (0.038) | 0.387 ± 0.015 (0.173) |
| ad | 0.071 ± 0.008 (0.010) | 0.100 ± 0.009 (0.018) | 0.229 ± 0.013 (0.054) | 0.580 ± 0.016 (0.188) |
| ks | 0.057 ± 0.007 (0.013) | 0.085 ± 0.009 (0.016) | 0.097 ± 0.009 (0.020) | 0.254 ± 0.014 (0.067) |

3D shift of coordinate 0 (sizes 100 vs 100, permutation):

| statistic | shift = 0.2 | shift = 0.4 | shift = 0.6 |
|---|---|---|---|
| energy | 0.198 ± 0.013 (0.056) | 0.626 ± 0.015 (0.376) | 0.949 ± 0.007 (0.866) |
| mmd | 0.182 ± 0.012 (0.060) | 0.608 ± 0.015 (0.356) | 0.952 ± 0.007 (0.844) |
| knn | 0.059 ± 0.007 (0.011) | 0.197 ± 0.013 (0.059) | 0.478 ± 0.016 (0.263) |

3D correlation rho of coordinates 0 and 1, marginals unchanged (sizes 100 vs 100, permutation):

| statistic | rho = 0.3 | rho = 0.5 | rho = 0.7 |
|---|---|---|---|
| energy | 0.061 ± 0.008 (0.013) | 0.099 ± 0.009 (0.024) | 0.180 ± 0.012 (0.043) |
| mmd | 0.068 ± 0.008 (0.012) | 0.136 ± 0.011 (0.027) | 0.258 ± 0.014 (0.062) |
| knn | 0.104 ± 0.010 (0.024) | 0.275 ± 0.014 (0.120) | 0.709 ± 0.014 (0.482) |

1D shift, unweighted data vs weighted simulation (200 vs 200 events, centered bootstrap):

| statistic | shift = 0.0 | shift = 0.2 | shift = 0.4 |
|---|---|---|---|
| energy | 0.046 ± 0.007 (0.009) | 0.486 ± 0.016 (0.282) | 0.975 ± 0.005 (0.908) |
| ks | 0.063 ± 0.008 (0.011) | 0.379 ± 0.015 (0.175) | 0.935 ± 0.008 (0.792) |

On these alternatives energy and AD are the most powerful for a location shift in one coordinate, MMD for a scale
change, kNN for a change of the correlation with unchanged marginals (where energy and MMD are weak); kNN is the
weakest for shifts.
