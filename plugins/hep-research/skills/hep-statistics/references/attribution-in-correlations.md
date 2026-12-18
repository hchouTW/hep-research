# Attribution in correlations

Use when a quantity measured in your own data (a rate, a flux, a residual, a calibration constant) moves together
with another one and the question is what the co-movement may be attributed to: does it survive the known common
drivers, does one series lead the other, and what may be written about it. This page owns the statistical procedure.
Three neighbours own the rest:

- whether a *published* result supports a causal or mechanism claim, and the evidence matrix behind that verdict:
  hep-citations' [claim-evidence mapping](../../hep-citations/references/claim-evidence-mapping.md);
- whether an argument uses a causal premise its earlier steps did not establish: hep-authoring's
  [logical consistency](../../hep-authoring/references/logical-consistency-and-argument-uniformity.md);
- drawing assumed causal structure as a diagram (roles, confounders, what an arrow means): hep-authoring's
  [statistical diagrams](../../hep-authoring/references/diagrams-statistics.md).

The one-line reading rule ("Correlated" is not "One causes the other") is in the claim-calibration table of
[inference reasoning](statistical-inference-for-physics.md#statistical-claim-calibration). No tool in this skill
does causal inference; the steps below use `time_structure.py lag` and the multiple-testing and resampling tools,
and any regression is your own code (hep-computing).

## Contents

1. [Which question is being asked](#which-question-is-being-asked)
2. [Regress out housekeeping and detector-state variables first](#regress-out-housekeeping-and-detector-state-variables-first)
3. [Test what remains with surrogates](#test-what-remains-with-surrogates)
4. [Granger-type tests](#granger-type-tests)
5. [Confounder checklist](#confounder-checklist)
6. [Wording: a correlation is not written as a cause](#wording-a-correlation-is-not-written-as-a-cause)
7. [Sources](#sources)

## Which question is being asked

Settle the question before computing anything; each one needs more than the one above it.

| Question | What answers it | The strongest sentence it allows |
|---|---|---|
| Do X and Y vary together? | correlation with a p-value that respects the autocorrelation (surrogates) | "X and Y are correlated" |
| Do they still, once the declared common drivers Z are removed? | residual (partial) correlation after regressing both on Z | "the correlation remains after removing Z1 ... Zk" |
| Does the past of X help predict Y? | Granger-type test, conditional on Y's own past and Z | "past values of X improve the prediction of Y" |
| Does changing X change Y? | an intervention (a controlled change of X with everything else held), or a model with stated causal assumptions | a causal sentence that names the intervention or the assumptions |

## Regress out housekeeping and detector-state variables first

Two series that share a driver correlate even when neither acts on the other. Remove the drivers you know before
testing what is left.

1. **Declare Z before looking at the X-Y correlation.** Typical members: time terms (a trend, known periodic terms
   with their periods fixed in advance), environment (temperature, pressure), detector state (high voltage, gains,
   thresholds, the calibration version in use, the count of live channels), and a constant term (without one the
   residual correlation is not the partial correlation). Data-acquisition state (live time, dead time, trigger rate,
   prescale, pile-up) goes into Z only when neither X nor Y drives it: when Y is a rate, correct Y for live time
   (normalize it by the exposure) instead of regressing on it, because rate-driven dead time and pile-up are
   consequences of Y. Choosing Z after seeing which choice makes the correlation appear or vanish is a forking path:
   report every set tried.
2. **Only common causes go into Z.** Do not regress out a variable that X changes and that in turn changes Y (a
   mediator: removing it removes part of the effect being asked about), nor one that Y changes (a consequence of the
   outcome), nor one that both change (a collider: a quality flag or selection efficiency computed from the same
   events. Conditioning on it *can create (or change)* an X-Y correlation). When a variable's role is unclear, report
   the result with and without it.
3. **Regress X and Y on the same Z** (same time grid, same terms, weighted by the per-point uncertainties; with
   correlated noise use generalized least squares with the covariance, e.g. from `build_covariance.py`) and keep the
   residuals. Use the same weights or covariance in both stages (equivalently, whiten X, Y and Z by the Cholesky
   factor of the covariance first and then use ordinary least squares). Then the correlation of the two residual
   series is the partial correlation, and the slope of the residual of Y on the residual of X equals the coefficient
   of X in the joint regression of Y on X and Z (standard linear algebra).
4. **Check identifiability.** Report the R^2 of X regressed on Z: when X is almost a linear function of Z, little of
   X is left and the partial correlation is not determined by the data.
5. **Count the fitted terms.** The residuals carry n - p degrees of freedom for p terms in Z. The surrogate test
   below does not know that the residuals were fitted, so keep p small compared with n and state p next to the
   result.

## Test what remains with surrogates

Neighbouring points of a time series are not independent, so the textbook p-value of a Pearson correlation (n
independent pairs) is too small for autocorrelated series; two unrelated series that both drift can show a large
correlation [Unverified: no source checked]. Use a null that keeps each series' autocorrelation:

- `time_structure.py lag --input pair.json --max-lag L --surrogates N --seed S` takes two series a and b on the same
  even grid (the residuals from the step above), computes the Pearson correlation r(l) for every lag l = -L..L
  (positive l: b later than a) and uses max |r(l)| as the statistic. Phase-randomized surrogates of b keep its power
  spectrum and break any relation to a; the global p counts surrogate maxima at least as large as the observed one,
  so it includes the look-elsewhere effect over the 2L + 1 lags. Commands and output fields:
  [time-series inference](time-series-inference.md) and the tool's `--help`.
- Its conditions: the series are stationary (remove trends and steps first: step 3 above, or
  `time_structure.py changepoint` to locate steps such as calibration updates), the grid is even, and the per-point
  uncertainties are not used (only the values enter an unweighted r): pass the whitened residuals of step 3, or
  state that the tested r is unweighted. Fix L before looking.
- The best lag alone does not give a direction: a common driver that reaches the two quantities with different
  delays also produces a non-zero best lag.
- Testing many candidate drivers or several quantities makes a family of tests: correct it with
  [multiple testing](multiple-testing.md) (`multiple_testing.py`, with the dependence between the tests declared).
- When X and Y are computed from overlapping sets of events, their statistical fluctuations are correlated at lag 0
  by construction. Estimate that part with the Poisson bootstrap
  ([resampling](resampling.md#overlapping-samples-the-poisson-bootstrap)) before reading a lag-0 correlation.

## Granger-type tests

X precedes Y in the Granger sense at lags 1..q when adding X(t-1) ... X(t-q) to a regression of Y(t) on its own past
Y(t-1) ... Y(t-q) and on Z(t) reduces the residual sum of squares by more than chance. The statistic is
F = [(RSS_r - RSS_u) / q] / [RSS_u / (n - k)], with RSS_r and RSS_u the residual sums of squares of the restricted
(without the past of X) and unrestricted regressions, n the number of fitted time points and k the number of terms of
the unrestricted regression. No script in this skill computes it; write the regression in your own
code and take the p-value from surrogates, because the F distribution assumes independent Gaussian residuals.

Two surrogate schemes answer different nulls; name the one used:

| Scheme | Null hypothesis | A small p shows |
|---|---|---|
| Phase-randomized surrogates of X (as in `time_structure.py lag`) | X is independent of Y and Z | an association at some lag, not a direction: a common driver or a same-time relation also rejects |
| Simulate Y from the fitted restricted model (its own lags and Z), resampling its residuals (in blocks if they are autocorrelated: [block bootstrap](resampling.md#serially-correlated-data-block-bootstrap)), with X kept as observed | the past of X adds nothing to the prediction of Y | incremental predictive power of X, the Granger-type question |

Quote a surrogate p as (1 + k) / (1 + N) for k exceedances in N surrogates, as `time_structure.py lag` does, never 0;
give its uncertainty as the Clopper-Pearson interval on k of N (the toy-tail convention of the
[core/stats guide](core-stats-guide.md)). Declare q, Z and the scheme before looking.

What a Granger-type result does not show: that X acts on Y. It can come from a common driver that reaches X first,
from a sampling interval longer than the true delay, from measurement noise on Y or on Z (which weakens Y's own-past
or Z terms, so the past of X absorbs what they miss; with feedback this can reverse the apparent direction), from a
non-linear relation the linear regression misses, or from non-stationary series [Unverified: no source checked; the
noise case was reproduced in a simulation by the package's reviewer].

## Confounder checklist

Go through every row before writing a sentence about attribution; record which rows were checked and how.

| Source | How it makes X and Y co-vary | What to do |
|---|---|---|
| Common time dependence (seasons, solar activity, detector ageing, intensity ramps) | both follow the calendar | time terms in Z; compare sub-periods |
| Environment (temperature, pressure, humidity) | acts on both, often with different delays | in Z, with the delay chosen from the Z-X and Z-Y relations (never from X-Y) and declared first |
| Detector state (high voltage, gains, thresholds, dead or noisy channels, calibration versions) | a change shifts both at the same epoch | in Z, or split at the change points |
| Acquisition state (live time, trigger rate, prescales, rate-dependent efficiency, pile-up) | the rate itself changes the efficiency | in Z only when neither X nor Y drives it; when Y is a rate, normalize Y by the exposure instead |
| Position or orientation of the instrument or beam | both depend on where the measurement was taken | bin or regress on the position variables |
| Shared selection or quality flag | conditioning on a common consequence induces a correlation | report without the flag; with it only as a sensitivity check |
| Same events in both quantities | correlated statistical fluctuations at lag 0 | Poisson bootstrap |
| Reverse direction or feedback | Y changes X (heat from electronics, rate-driven dead time) | look at both signs of the lag; an intervention separates them |
| Analysis choices (time grid, binning, lag range, set Z, many candidates) | the correlation is selected | declare before looking; global p; multiple-testing correction |

## Wording: a correlation is not written as a cause

The rule: **a correlation must not be written as a cause.** A sentence states only what the test in the table of
[Which question is being asked](#which-question-is-being-asked) established.

| Result | Write | Do not write |
|---|---|---|
| Correlation with a surrogate global p | "X and Y are correlated (r = ... at lag ..., global p = ... over lags -L..L)" | "X drives Y", "Y is caused by X", "Y is due to X" |
| Residual correlation after Z | "the correlation remains after regressing out Z1 ... Zk (partial r = ...)" | "the correlation is not instrumental" (only the listed Z were removed) |
| No residual correlation | "no correlation beyond Z is seen (partial r = ..., p = ...)" | "X has no effect on Y" (state the sensitivity, as for any null result) |
| Granger-type test | "past values of X improve the prediction of Y beyond its own past and Z (lags 1..q, p = ...)" | "X causes Y" |
| Intervention or stated causal model | a causal sentence that names the intervention (a high-voltage scan, a controlled setting change) or the assumptions (the diagram) | a causal sentence without either |

hep-authoring writes and revises the sentence and applies this rule there; when the sentence summarises someone
else's published result, hep-citations' [claim-evidence mapping](../../hep-citations/references/claim-evidence-mapping.md)
records whether the evidence separates the competing explanations. No automated check of causal wording exists.

## Sources

The method names below are standard; the bibliographic details are given from memory and have not been checked
against a record (verify them with hep-citations before relying on them):

- Granger, C. W. J., Econometrica 37 (1969) 424 (predictive precedence between time series). [Unverified]
- Theiler, J. et al., Physica D 58 (1992) 77 (phase-randomized surrogate data). [Unverified]
- Frisch, R. and Waugh, F. V., Econometrica 1 (1933) 387; Lovell, M. C., J. Am. Stat. Assoc. 58 (1963) 993 (the
  residual-regression identity of step 3). [Unverified]
- Yule, G. U., J. R. Stat. Soc. 89 (1926) 1 (large correlations between unrelated time series). [Unverified]
- Pearl, J., *Causality*, 2nd ed., Cambridge University Press (2009) (confounders, mediators, colliders). [Unverified]
