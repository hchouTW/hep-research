# State-Space Models of a Binned Time Series

Linear Gaussian state-space models for a flux, rate or fitted parameter (for example a per-period modulation potential)
measured in consecutive time bins with known errors: a slowly varying level or trend, a stationary red-noise
component, and independent measurement errors, separated by the Kalman filter and smoother. The tool is
`<plugin root>/skills/hep-statistics/scripts/state_space.py` (standard library;
[command reference](core-stats-commands.md#state-space-models-state_spacepy)). Covariance between time bins,
periodicity and joint fits of several periods are in [time-series inference](time-series-inference.md).

Status: **tested** on synthetic series (oracles, negative benchmarks; the preregistered study `state_space_calibration`,
`VALIDATION.md` HEPSTATS-DOM3, passes: smoothed-level coverage with known variances and the size of the
zero-variance test at 0.05, local level, T = 100, unit errors). Coverage with estimated variances is not claimed.

## Contents

1. [Model](#model)
2. [Filter, smoother and hyperparameters](#filter-smoother-and-hyperparameters)
3. [Testing a zero state-noise variance](#testing-a-zero-state-noise-variance)
4. [Applicability](#applicability)
5. [Relation to the other time-series tools](#relation-to-the-other-time-series-tools)
6. [Sources](#sources)

## Model

`y_i = level(t_i) + c(t_i) + e_i`, `e_i ~ N(0, sigma_i^2 + w)` independent, with the components declared in the input:

- **level**: a random walk, variance `q_level` per unit time; with **slope** a local linear trend (continuous-time
  integrated random walk, slope variance `q_slope` per unit time). Both start diffuse (unknown, no prior).
- **ar1** (on the sample index, coefficient `phi`) or **ou** (Ornstein-Uhlenbeck in time, correlation
  `exp(-|dt| / tau)`, for uneven sampling): a stationary component of variance `s2`. These are the red-noise models of
  `periodicity_scan.py`; the OU covariance is the `exp-time` kernel of `build_covariance.py`. With `tau` large at fixed
  `2 s2 / tau` the OU component becomes the random-walk level (the local-level limit).
- **irregular**: an extra white-noise variance `w` beyond the quoted errors.

Each variance and `phi` or `tau` is a number (fixed) or `"free"` (maximum likelihood). The signal-to-noise ratio
`q = q_level / sigma^2` sets everything for a local level with constant errors: the steady-state predicted variance is
`sigma^2 (q + sqrt(q^2 + 4 q)) / 2`, the smoothed variance in the interior `sigma^2 sqrt(q / (q + 4))`, and the
smoother is a two-sided exponential average with ratio `1 - K`, `K` the steady-state gain (checked by the tests).

## Filter, smoother and hyperparameters

- **Diffuse start.** `initial: diffuse` (default) uses the exact diffuse likelihood of the augmented Kalman filter (the
  restricted likelihood of `y = X delta + u`); `initial: fixed` treats the initial level and slope as fixed parameters
  (the profile likelihood). The smoothed variances include the uncertainty of the initial state.
- **Outputs.** Filtered and smoothed means and standard deviations of each component and of the signal, smoothed
  intervals at each `--cl`, the standardized one-step innovations, and the zero-noise reference
  (`change_point.weighted_fit`: the weighted mean, or the weighted line with a slope), which the model reproduces when
  every state variance is 0.
- **Plug-in intervals.** The smoothed intervals are conditional on the fitted hyperparameters; their uncertainty is
  not propagated (`hyperparameters-known` warns). On short series, or when a variance is small, they can undercover:
  at the midpoint of T = 100 with unit errors the DOM-3 study measured 0.677 and 0.950 (q = 1) but 0.657 and 0.927
  (q = 0.1) at nominal 0.683 and 0.95 (4000 series each, binomial error at most 0.008).
- **Estimates at zero.** Every subset of free variances at 0 is a candidate fit, so a variance on its bound is found
  exactly and accepted only as a valid boundary minimum (first- and second-order conditions). The interior fits start
  at 1e-3, 0.1 and 1 times the data scale; when the chosen bound fails its check (an interior minimum was missed: the
  likelihood in a variance can have two minima), every candidate is refitted from four more starts and the choice is
  repeated once. The ML estimate of a
  random-walk variance is 0 with probability well above 1/2 even when the variance is small but positive: for a local
  level with T = 100 and `q_level = 0` it is 0 with probability about 0.65 (diffuse) and about 0.93 (initial level
  fixed); the DOM-3 study measured 0.654 and 0.923 (4000 series, unit errors). An estimate at 0 is warned (`variance-on-boundary`); it is not evidence that the level is constant.

## Testing a zero state-noise variance

`state_space.py test --component C --toys N --seed S` tests `variance(C) = 0` against a free variance with the
likelihood ratio `LR = 2 (NLL_0 - NLL_1)`, every other free hyperparameter refitted under both hypotheses.

- **Boundary null.** Zero is on the boundary of the parameter space, so the null distribution of LR is non-standard.
  For a random-walk component (level, slope) the mass at `LR = 0` is the pile-up probability above, and
  `1/2 chi2_0 + 1/2 chi2_1` does not hold even asymptotically. The p-value is therefore always calibrated with toys
  from the null fit (plug-in), `p = (1 + #{LR* >= LR}) / (1 + N)`, failed toy fits counted as exceeding; the output
  also gives the pile-up fraction of the toys.
- **Stationary components.** For an ar1, ou or irregular component with fixed dynamics the mixture
  `1/2 chi2_0 + 1/2 chi2_1` is the asymptotic limit, but it converges slowly and the finite-sample figures depend on the
  setting (`phi = 0.5`, T = 100, white-noise data): with a constant mean fitted by ML (`level` variance 0, `initial:
  fixed`) and known unit errors the pile-up is about 0.596 and the tail at nominal 0.05 about 0.032 (0.590 and 0.034
  with the noise variance free: the figures the task specification quotes); with a known zero mean (no level) the
  DOM-3 study measured 0.539 and 0.047 (4000 series); the tool reports it as `chibar_reference` and never uses it.
  Using it requires a toy verification under the R1 approximation rule with a preregistered tolerance.
- **Davies.** With `phi` or `tau` free, they are not identified at zero variance; no chi-bar-square reference applies
  and only the toy p-value is reported.
- An alternative is a locally best invariant test with its tabulated null distribution (Nyblom and Makelainen 1983);
  the tool does not ship one.

## Applicability

Conditions of the tool contract `contracts/tool_contracts/state_space.json` (thresholds `[Proposal]`, overridable with
a justification in `--applicability`):

- **Gaussian errors.** The linear-Gaussian filter needs Gaussian measurement errors. With the counts behind each value
  given, fewer than 20 counts in a bin is refused: low Poisson counts need a non-Gaussian state-space model (a Poisson
  observation density with a simulation or Laplace filter), which the plugin does not ship.
- **Independent errors.** Per-period values from one joint fit share nuisances and are correlated (their differences
  are better known than each value). A covariance with an off-diagonal correlation above 0.05 is refused: put the
  common part into the model, or fit with the full covariance (`build_covariance.py series`, `covariance_fit.py`).
- **Residual whiteness.** The Ljung-Box test of the standardized innovations (as in `modulation_series_fit.py`) warns
  below p = 0.01 and records the p-value; a level-alpha test fails a fraction alpha of correct models, so it is not a
  failure. It fails the run only under a strict threshold declared in advance (`residual-whiteness-strict`).
- **Convergence.** A hyperparameter fit that does not converge, or stops on a bound that is not a valid minimum,
  fails; failed toy fits above 1% of the toys fail the test.

## Relation to the other time-series tools

- `periodicity_scan.py` uses the same AR(1) and OU models as nulls for a periodogram search; `state_space.py` fits them
  as components and returns the smoothed path.
- `time_structure.py` and `core/stats/change_point.py` find abrupt steps; a random-walk level absorbs a step as a burst
  of state noise and whitens the innovations around it, so test change points separately when a step is expected.
- `modulation_series_fit.py` returns per-period modulation parameters with a correlated covariance; smoothing that
  series needs the independence above (use the per-period fits' own errors only when their correlation is negligible,
  or model the shared part).
- Closure first: generate series from known hyperparameters and check the smoothed coverage before using the intervals.

## Sources

- de Jong, P., Ann. Statist. 19 (1991) 1073 (the diffuse Kalman filter: augmented filter, diffuse likelihood).
- Durbin, J. and Koopman, S. J., *Time Series Analysis by State Space Methods*, 2nd ed., Oxford University Press (2012)
  (filter, state smoother, local level and local linear trend models, diagnostics).
- Harvey, A. C., *Forecasting, Structural Time Series Models and the Kalman Filter*, Cambridge University Press (1989).
- Ljung, G. M. and Box, G. E. P., Biometrika 65 (1978) 297 (the portmanteau whiteness test).
- Nyblom, J. and Makelainen, T., J. Am. Stat. Assoc. 78 (1983) 856 (tests for a random-walk component).
- Shephard, N. G. and Harvey, A. C., J. Time Ser. Anal. 11 (1990) 339 (the probability of estimating a deterministic
  level in the local level model).
