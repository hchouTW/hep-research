# Resampling: bootstrap, block bootstrap, jackknife, permutation

Resampling estimates the sampling distribution of a statistic from the data themselves. It is the right tool when no
likelihood is at hand or the statistic has no simple error formula (a median, a ratio of sums, a width), and the wrong
one in a few well-known situations, which `core/stats/resample.py` checks before it answers. Every run is seeded,
echoes its seed and resample count, and writes an `assumption_ledger` ([applicability](applicability.md)).

## Contents

1. [Which operation](#which-operation)
2. [Input and the order of the values](#input-and-the-order-of-the-values)
3. [Intervals: percentile and BCa](#intervals-percentile-and-bca)
4. [Serially correlated data: block bootstrap](#serially-correlated-data-block-bootstrap)
5. [Where the bootstrap fails](#where-the-bootstrap-fails)
6. [Jackknife](#jackknife)
7. [Permutation tests and p-values](#permutation-tests-and-p-values)
8. [Validated range](#validated-range)
9. [Related tools](#related-tools)
10. [Overlapping samples: the Poisson bootstrap](#overlapping-samples-the-poisson-bootstrap)

## Which operation

| Question | Run (`<plugin root>/core/stats/resample.py`) | Notes |
|---|---|---|
| Error and interval of a statistic of independent values | `bootstrap --method bca` (or `percentile`) | BCa corrects bias and skewness; checked against SciPy |
| The same for an ordered, serially correlated series | `block-bootstrap --scheme moving` (or `stationary`) | the i.i.d. bootstrap routes here when it detects serial correlation |
| A parameter on a boundary (estimate near a declared bound) | a Neyman or Feldman-Cousins construction (`poisson_diagnostics.py fc-interval`, `likelihood_limits.py`) | the bootstrap warns there; `m-out-of-n` only on request, it undercovers |
| A maximum or minimum | `parametric-bootstrap --family ...` | the bootstrap routes here; the family is the user's model |
| Bias and standard error of a smooth statistic, few values | `jackknife` | its t interval of a mean is the Student-t interval |
| Do two samples (or paired values) differ? | `permutation` | exact up to 200000 arrangements, else Monte Carlo |

Statistics: `mean`, `median`, `std`, `var`, `quantile` (with `--quantile`), `max`, `min`. Each operation prints its
estimate, interval or p-value, the configuration, and the ledger. Subcommands and options are in the
[command reference](core-stats-commands.md#resamplepy-bootstrap-jackknife-permutation).

## Input and the order of the values

`{"sample": [...], "order": "sequential" | "exchangeable"}`, and for `permutation` `{"a": [...], "b": [...],
"paired": true | false, "order": ...}`. `order` has no default. With `sequential` (values in recording order: a time
series, consecutive runs) the lag-1 autocorrelation is tested, z = r1 sqrt(n), two-sided normal p-value; with
`exchangeable` the order carries no information and is not tested. A non-significant autocorrelation does not
establish independence, so the data-generating assumption is a declaration: without the declaration
`independent-draws` (or `stationary-series`, `root-n-rate`, `exchangeable-under-null`) in the `--applicability` file
the run warns that the assumption is made and not checked. An optional `"parameter_bounds": {"lower": ..., "upper":
...}` declares that the estimand is restricted; `bootstrap` and `m-out-of-n` then clip the estimate and the interval to
the bounds, and the other operations (including a route to them) say in a warning that they ignore the bounds.

## Intervals: percentile and BCa

The percentile interval takes the α/2 and 1 − α/2 quantiles of the B bootstrap replicates (linear interpolation,
Hyndman-Fan type 7, as R, NumPy and SciPy). BCa (Efron and Tibshirani 1993, sections 14.3 and 15.4) shifts those
levels by the bias correction z0 = Φ⁻¹(mean of the fractions θ* < θ̂ and θ* ≤ θ̂) and the acceleration a = Σd³/(6
(Σd²)^(3/2)) of the jackknife deviations d; its endpoints equal `scipy.stats.bootstrap(method="BCa")` on the same
replicates to 1e-10 of the endpoint plus the standard error. BCa is undefined when every replicate lies on one side of
θ̂ or every jackknife value is equal: the run then fails (`bca-defined`) rather than print a number. Use B ≥ 1000 for
intervals (`enough-resamples` warns below); 95% endpoints need more than 68% ones.

Coverage is not guaranteed at small n: BCa undercovers by order 1/n for every statistic, the Gaussian mean included
(measured −0.023 at n = 20, both CLs), and for strongly skewed parents (lognormal: measured −0.036 at n = 100, both
CLs). Below 10 values a
bootstrap of the mean is not used at all: the run routes to the jackknife, whose t interval is the Student-t interval
(the rule of hep-ml's `compare_model_runs.py`, where the percentile bootstrap of 3 to 10 seeds gave false
"improvements" in 11% to 26% of trials).

## Serially correlated data: block bootstrap

Resampling single values destroys serial correlation; for a positively correlated series the i.i.d. bootstrap
underestimates the error of a mean (measured 95% coverage 0.853 for AR(1) with ρ = 0.3, n = 2000). The block bootstrap resamples
runs of consecutive values: moving blocks (Künsch 1989: ⌈n/l⌉ overlapping blocks of length l with uniform starts,
joined and cut to n) or the stationary bootstrap (Politis and Romano 1994: uniform starts on the circle, geometric
lengths of mean l). The block length is part of the result: `auto` is the declared rule l = ⌈1.5 n^(1/3)⌉ (order
n^(1/3), Hall, Horowitz and Jing 1995), recorded in the output with the rule; a user length is recorded as declared.
The interval is the percentile interval; BCa is not offered for blocks (its jackknife acceleration assumes independent
values). Extreme-value statistics are refused (`smooth-statistic`): neither the block bootstrap nor an i.i.d.
parametric family handles them under dependence.

## Where the bootstrap fails

- **Parameter on a boundary.** When the estimand is restricted (θ ≥ 0) and the estimate lies near the bound, the
  bootstrap and the parametric bootstrap are inconsistent (Andrews 2000), and no resampling interval is uniformly
  valid there: the equal-tailed m-out-of-n interval undercovers (Andrews and Guggenberger 2009). Within 3 bootstrap
  standard errors of a declared bound (`interior-parameter`, a `[Proposal]` threshold) the run warns and reports the
  clipped interval; the method for a bounded parameter is a Neyman or Feldman-Cousins construction with toys at the
  hypothesized value when a likelihood exists (`poisson_diagnostics.py fc-interval`, `likelihood_limits.py`).
  `m-out-of-n` runs only when asked for (m = ⌈n^(2/3)⌉ by default; interval from the root √m(θ*_m − θ̂), scaled
  by 1/√n and intersected with the bounds; it assumes a √n rate, declared as `root-n-rate`), and near a bound it
  warns (`boundary-coverage`) with the coverage measured below.
- **Extreme values.** The bootstrap distribution of a maximum or minimum puts mass about 1 − 1/e on θ̂ itself and
  never exceeds the sample range: the run routes to the parametric bootstrap of a declared family (`--family
  gaussian | exponential | uniform`), whose basic interval 2θ̂ − q is reported with the percentile interval beside
  it. Without `--family` the run is rejected rather than bootstrap a maximum.
- **Degenerate replicates.** A statistic that takes one value on every resample (a median of mostly tied values) has
  no interval: `nondegenerate-distribution` fails.

## Jackknife

Leave-one-out values θ₍ᵢ₎ give the bias (n − 1)(θ̄₍.₎ − θ̂), the standard error √((n − 1)/n Σ(θ₍ᵢ₎ − θ̄₍.₎)²) and
the t interval θ̂ ± t₍ₙ₋₁₎ SE. For the mean SE equals s/√n, so the interval is the Student-t interval. The jackknife
standard error of a non-smooth statistic (median, quantile, maximum, minimum) is inconsistent: the run is refused
(`smooth-statistic`); use `bootstrap`. Serial correlation in a sequential sample is a warning (use
`block-bootstrap`).

## Permutation tests and p-values

The statistic is the difference stat(b) − stat(a) (mean or median); paired values use the statistic of the
differences under random sign flips. Up to 200000 arrangements the test enumerates them all and p = k/N (the observed
arrangement included, as `compare_model_runs.py` does); beyond, B random arrangements give p = (1 + #{T_b ≥ T_obs}) /
(B + 1), never k/B, which can be 0. The output gives the smallest p the construction can report. The null is
exchangeability: the same distribution of the two samples (not only the same mean), or differences symmetric about
zero; declare it (`exchangeable-under-null`). Permuting serially correlated values breaks their dependence and gives a
wrong null: the run is refused (`serial-correlation`; its outcome can be overridden with a justification, for example
blocks of independent runs). For time series use surrogates that keep the autocorrelation: phase-randomized
surrogates (`time_structure.py lag`) or AR(1) and OU surrogates (`periodicity_scan.py`). A one-sided alternative is a
sidedness choice: bind it to a decision record (`flip-flopping`), or the publication gate holds the result.

## Validated range

Measured coverage from the pre-registered INF-2 studies (`VALIDATION.md`, HEPSTATS-INF2-STUDIES; mean as the
statistic; binomial errors about 0.005 at 68% and 0.002 to 0.003 at 95%):

| Interval | Data | 68% CL | 95% CL | Range |
|---|---|---|---|---|
| BCa, B = 2000 | Gaussian, n = 100 | 0.678 | 0.946 | validated (within ±0.02) |
| BCa, B = 2000 | exponential, n = 200 | 0.672 | 0.947 | validated (within ±0.02) |
| BCa, B = 2000 | lognormal, n = 100 | 0.644 | 0.914 | outside: undercovers |
| BCa, B = 2000 | Gaussian, n = 20 | 0.657 | 0.927 | outside: undercovers |
| moving block, l = 19, B = 1000 | AR(1), n = 2000, ρ = 0.05 / 0.1 / 0.2 | 0.671 / 0.670 / 0.664 | 0.944 / 0.942 / 0.942 | validated (at least nominal − 0.03) |
| moving block | AR(1), n = 2000, ρ = 0.3 | 0.671 | 0.943 | validated at 95%; recorded at 68% |
| moving block | AR(1), n = 2000, ρ = 0.5 | 0.655 | 0.935 | outside |
| moving block, l = 12 | AR(1), n = 500, ρ = 0.5 | 0.630 | 0.924 | outside: undercovers |
| i.i.d. percentile | AR(1), n = 2000, ρ = 0.3 | 0.540 | 0.853 | wrong method (negative test) |

Near a declared bound (mean of 400 Gaussian values, bound θ ≥ 0, 95% CL, B = 1000, 1000 toys per point, binomial
errors 0.007 for the clipped interval and 0.013 to 0.016 for m-out-of-n; slow test
`tests/core/test_resample_boundary_coverage.py`, `VALIDATION.md` HEPSTATS-INF2-BOUNDARY):

| True value, in standard errors from the bound | 0.5 | 1 | 2 | 3 |
|---|---|---|---|---|
| clipped percentile (`bootstrap`, warns `interior-parameter`) | 0.949 | 0.946 | 0.948 | 0.949 |
| `m-out-of-n`, m = ⌈n^(2/3)⌉ (warns `boundary-coverage`) | 0.519 | 0.586 | 0.673 | 0.763 |

Outside the validated rows the run warns (`validated-sample-size`, `moderate-skewness`, `validated-dependence`) and
the table above, not the nominal level, is the guide to the coverage.

## Related tools

- `compare_model_runs.py` (hep-ml): seed-to-seed comparison of training runs, with the same small-sample rule and
  exact permutation p-value.
- `core/stats/batch_means.py`: batch means of independent events (not a method for correlated series).
- `sweighted_fit.py bootstrap`: a bootstrap of an sWeighted fit (refits every resample).
- Covariances estimated from resamples need the finite-sample corrections of the covariance tools before they enter a
  χ² ([covariance assembly](combinations.md)).

## Overlapping samples: the Poisson bootstrap

Two measurements that share events are statistically correlated: nested selections, a varied cut against the nominal
one, partially overlapping signal regions, or two analyses of the same data. `core/stats/poisson_bootstrap.py`
(hep-statistics UNC-2) estimates that correlation by giving every event an independent Poisson(1) weight in each
replica and recomputing every measurement from the weighted events. For sums the result is exact in the limit of many
replicas: Cov(Σ a_e, Σ b_e) = Σ_shared a_e b_e, so two counts with n_A and n_B events, n_AB of them shared, have
ρ = n_AB / √(n_A n_B) (nested: √(n_B / n_A)). The tool prints this limit beside the replica estimate for every pair of
sums. Commands: [command reference](core-stats-commands.md#poisson_bootstrappy-correlation-of-overlapping-data).

- **Why Poisson weights.** Each event's weight is independent of every other event's, so an analysis that sees only
  some of the events still draws the same weights for them. A multinomial bootstrap fixes the total and couples all
  events: it cannot be shared between analyses that select different events.
- **Event keys.** Across analyses the weights come from a declared unique key: run and event number, plus the block
  where the experiment has one, and a stream policy for data (one weight for an event recorded in several streams, or
  one per stream); the sample identifier and event number for simulation. Without keys the tool rejects the input.
  Key values are made canonical, so an event number read as the integer 42 (ROOT) and as the text "42" (CSV) gets the
  same weights. Integer-like text that is not canonical ("007", "+5") is rejected as ambiguous, as is a role that
  holds integers for some events and other text for others.
  Within one analysis, a seed and the event index will do (scope `single-analysis`); such replicas are never paired
  across analyses.
- **Resample events, never bin contents.** An event that enters two bins, two measurements or a fit and its
  background estimate must carry the same weight in all of them. Resampling each bin's count independently gives zero
  correlation for two measurements that share half their events (a test shows this). When the selection is
  deterministic, filling the final histograms with the weights is the whole method. Otherwise every data-dependent step
  (fits, data-driven backgrounds, corrections or thresholds derived from the data) reruns once per replica; declare
  `weights-through-chain` with `covariance` once that is done.
- **Conditional on the sample.** A bootstrap covariance is a plug-in estimate given the observed events. Below about
  10 effective events in a measurement (`[Proposal]`) it is unreliable, and the run warns: use a model-based covariance
  there.
- **Enough replicas.** The standard error of a correlation coefficient is about (1 − ρ²)/√R. The tool compares the
  largest one with a declared tolerance (0.03 `[Proposal]`, so R ≈ 1100 at ρ = 0). Above it, the run is incomplete
  and gives `replicas_needed`. Replica ranges can run as separate jobs (`--first-replica`) and be joined with
  `covariance`.
- **Correlations near ±1.** The covariance is checked to be positive definite. A measurement entered twice, or no more
  replicas than measurements, is refused rather than repaired.
- **Downstream.** The correlation and the `standard_errors` enter `build_covariance.py` as a `matrix` source, or a
  combination (`combine_measurements.py`, likelihood-level combinations) as the statistical correlation. Inverting a
  replica covariance in a χ² is noisy at finite R. Given the observed events the replicas are independent draws, so
  the corrections of `covariance_fit.py --covariance-from-samples` (Hartlap, Sellentin–Heavens, parameter errors)
  account for the finite number of replicas here too. For the Hartlap factor see Hartlap, Simon and Schneider,
  astro-ph/0608064, Sec. 5 (about 1% bias of the inverse left with 40 bootstrap realisations); the others were checked by
  simulation. They do not replace replicas: the fit stays less precise than with many. The error of the bootstrap
  covariance itself stays at any R: its weights follow the fluctuations of the data, which pulls a fitted normalization
  low (in one simulation with 10 bins of 20 to 55 events, by 3%, 0.4 of its error). Use enough replicas that the
  replica noise is negligible against the covariance, and state R.
- **Who owns which case.** Within one analysis that has event-level pass flags, the yields' correlation is a direct
  computation from the flags (planned for the cutflow statistics, hep-statistics SEL-3). Across analyses, or without
  flags, use this tool. The
  paired bootstrap of simulated samples in hep-measurement's
  [systematics](../../hep-measurement/references/systematics.md#is-a-variations-shift-significant) is the same idea
  for the simulation side of a cut variation.
