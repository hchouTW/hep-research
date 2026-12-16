# Likelihood Construction and Fitting

## Binned likelihoods

A common model is `L(mu,theta)=product_cb Pois(n_cb | nu_cb(mu,theta)) × L_aux(a | theta)`, where c denotes nonoverlapping channels and b bins. Expected counts combine processes and modifiers; interference or EFT models need not reduce to `mu*s+b`.

Auxiliary likelihood terms describe control measurements. In a frequentist treatment they should not simply be called Bayesian priors. A Bayesian analysis additionally specifies priors and avoids reusing the same information. List observables, global observables, POIs, nuisance parameters, fixed parameters, units, and bounds.

## Unbinned and extended likelihoods

A normalized shape-only likelihood omits total-rate information. To estimate rates, use an extended likelihood such as `exp(-nu)*nu^N/N! × product_i f(x_i)`, with appropriate mixtures/intensities for multiple processes. Normalize consistently over the fit range, especially for sidebands, disjoint ranges, and restricted mass windows.

A covariance correction for weighted unbinned fits does not automatically guarantee coverage. Signed weights and sWeights need suitable methods. Do not treat background-subtracted observations as independent pure-signal Poisson data.

## Weighted unbinned fits and sWeights

**sPlot** (Pivk & Le Diberder, NIM A 555 (2005) 356). A fit of the yields in a discriminating variable (e.g. a mass) gives per-event sWeights that project out one component in a control variable (e.g. a decay time). The method assumes that, within each component, the control variable is statistically independent of the discriminating variable, and that the discriminating model (shapes and component list) is correct. sWeights can be negative; never clip or drop them. The weights are themselves estimated from the data, so their uncertainty belongs in the covariance of anything fitted with them.

**Weighted unbinned maximum likelihood** (Langenbruch, EPJC 82 (2022) 393). The inverse Hessian of the weighted log-likelihood is not a covariance: it treats `sum w` as the event count. The "sum w²" sandwich `H^-1 (sum w² g g^T) H^-1` corrects for the weights but treats them as known constants. For sWeights the asymptotically correct covariance stacks the estimating equations of the yields, of the weights' normalization and of the fitted parameters, and propagates all of them (a joint M-estimator sandwich). Even the correct covariance is asymptotic: check coverage with toys.

**COWs** (custom orthogonal weight functions; Dembinski, Kenzie, Langenbruch, Schmelling, NIM A 1040 (2022) 167270) generalize sWeights and are the tool when the independence assumption fails or the discriminating model has to be relaxed; they still need their own covariance treatment.

**Signed generator weights** (e.g. from NLO generators) in an unbinned fit: use the weighted likelihood with a sandwich covariance and a toy coverage check; a negative per-event density contribution can make the likelihood ill-defined, so check that the weighted model density stays positive where events lie.

**Background subtraction** (sideband or sWeight subtraction) does not produce Poisson-distributed pure-signal data; do not fit the subtracted counts as if it did.

The tool `<plugin root>/skills/hep-statistics/scripts/sweighted_fit.py` runs this chain on supplied events and reports the
naive, SumW2, sandwich (the weights treated as known; equal to RooFit's AsymptoticError) and asymptotically correct uncertainties with a bootstrap of
the whole chain, and marks the result invalid when a predeclared sideband test rejects the m-t independence sPlot
needs. `covariance_fit.py` fits binned measurements with a declared covariance (constraints, C(theta), multiplicative
normalizations). Signed-weight templates do not belong in an effective-count Barlow-Beeston likelihood
(`template_fit.py` refuses them); use a Gaussian MC-statistics term (`shape-limit` `mc_stat`), validated with 20%
negative weights in `tests/core/test_stats_weighted_mc.py`.

### Verified walkthrough: sWeighted lifetime fit (verified 2026-10-03)

`tests/skills/hep_statistics/test_weighted_unbinned_fit.py` (SYNTHETIC, seed 20261003, 300 toys): a Gaussian mass peak (mean 0.5, width 0.05) with Poisson(1000) signal events on a flat background with Poisson(2000) events in m in [0, 1]; signal decay times exponential with tau = 1, background with tau = 3. Per toy, an extended fit of the two yields in m, sWeights, and the weighted fit of the signal lifetime. Pull widths of the lifetime:

| Covariance | Pull width |
|---|---|
| (a) inverse weighted Hessian | 2.799 |
| sum w² sandwich, weights treated as known | 1.013 |
| (b) full sandwich including the yield fit | 1.020 |

The mean fitted lifetime is 0.997. Only (b) is asserted (width in [0.9, 1.1]); (a) underestimates the uncertainty by almost a factor of three. The sum w² result is close here but is not guaranteed to be in general.

When the background decay time depends on the mass (tau_b = 1 + 4|m - 0.5|, so the independence assumption fails), the same procedure gives a mean lifetime of 0.575 instead of 1, a mean pull of -8.189 with the correct covariance: a correct covariance does not repair a violated assumption. Test the independence assumption (for example, compare control-variable distributions in mass slices of a background-dominated region) and use COWs or a full two-dimensional model when it fails.

**General weighted unbinned fits** (hep-statistics MOD-1): `<plugin root>/adapters/unbinned-fit/assets/unbinned_fit.py
weighted-fit` fits the adapter's extended model (Gaussian peak plus exponential on a closed range) with event weights.
Config `weights.kind` is required: `known` (per-event weights such as `1/efficiency`, signed allowed) gives the
sandwich `H^-1 (sum w^2 s s^T) H^-1` of the extended weighted likelihood; `sweights` computes the sWeights of a
declared component from per-event discriminant densities and gives the stacked-equation covariance above, which
reproduces `sweighted_fit.py` exactly for its lifetime model (test oracle) and covers any parameter of the adapter's
model. The inverse weighted Hessian is printed only as `errors_naive`; no profile interval is given (the weighted
`-log L` is not a log-likelihood). Applicability (`assumption_ledger`): `weights-declared` (reject),
`sweights-factorization` (declared, warned otherwise), `effective-events` (Kish entries, 10, `[Proposal]`, warn),
`fit-converged` (fail). Toy checks with fixed thresholds: efficiency weights, 200 toys, sandwich pull width in
[0.85, 1.15] where the naive width is above 1.2; sWeights, 150 toys, asymptotic pull width in [0.85, 1.15]
(`tests/adapters/test_unbinned_weighted.py`). The model-spec adapter `unbinned-gauss-exp` reads an optional weight
block `w`. Negative-weight practice: hep-measurement's
[weights and normalization](../../hep-measurement/references/weights-normalization.md#negative-weights).

## Identifiability

Check degeneracies before fitting: indistinguishable signal/background shapes, unconstrained CR normalizations, free per-bin backgrounds absorbing signal, or simultaneous freedom in rate and efficiency. Resolve these with justified information or constraints, not arbitrary tightening to make optimization succeed.

## RooFit/RooStats checks

Moved to [RooFit and RooStats methods](roofit-and-roostats-methods.md): the workspace checks, HESSE versus MINOS,
RooMCStudy pulls, the RooStats calculators and the verified signal-plus-background walkthrough.

## Diagnostics

Provide pre/postfit yields, residuals, estimates, correlations, and pulls/constraints. Define a pull convention, such as a shift divided by the prefit standard deviation, and acknowledge when non-Gaussian constraints make that scale inappropriate.

Use goodness-of-fit statistics consistent with the data model. Sparse counts do not automatically justify Gaussian per-bin chi-square tests. Treat zero-count terms in saturated deviance through their limits. Fitted parameters, boundaries, and nuisances affect the reference distribution; use refitted toys when needed. A good goodness-of-fit value does not establish absence of bias; perform closure or injection tests.

Judge injection tests and pulls on an ensemble: a single fit is not expected to return the injected value, so report the ensemble bias, coverage and failure rate. Pulls are standard normal only when the asymptotic approximation holds, the uncertainty definition fits and the parameter is far from a boundary; for low counts or non-Gaussian cases compare against the pull distribution of toys instead.

## Robust likelihoods and errors in variables

Outliers. A chi2 fit gives every point a quadratic pull, so one point far from the curve moves the estimate by many
standard errors and its Hessian errors stay small. Look first (`robust_fit.py outliers`: standardized and
leave-one-out residuals with Bonferroni p-values) and find a cause; do not delete points. A heavy-tailed loss
bounds the pull: Huber's (quadratic within k sigma, linear beyond; 95% efficient on clean Gaussian data at
k = 1.345) or the Student-t likelihood (redescending: far points barely count; efficiency 0.93 at nu = 4 on clean
data). Their intervals need toys: Huber is an M-estimator (sandwich covariance, not the Hessian), the t Fisher
information assumes t-distributed errors, and neither is a Gaussian interval. `robust_fit.py fit --toys` generates
the toys from a contamination model you declare (for example 10% of the points with ten times the error) and
returns the studentized bootstrap interval. No error scale is estimated: k and the t scale are in units of the
declared sigma, so a misstated sigma changes the effective k, the t Fisher covariance and the toys (generated at
the declared sigma); check sigma first (the chi2 fit's goodness of fit on clean data, or the residual spread).
The calibration label (`calibrated` against `method-switched`) compares the toy and analytic intervals within 0.1
of the half-width without a Monte Carlo error term, so at 200 toys it is partly noise; the reported interval is
the calibrated one either way. Neither loss protects against a point far out in x (leverage): it pulls
the curve towards itself and keeps a small residual; the leverage warning names it. With asymmetric contamination
(all outliers on one side) a robust estimate is still biased, less than the chi2 one (Huber more than Student-t).

Errors in x. Least squares that ignores x errors flattens a slope by the reliability ratio
var(x_true) / (var(x_true) + sigma_x^2) (regression dilution). Fit with the true x of each point as a nuisance
(`robust_fit.py eiv`; York's solution for a straight line). Two traps: the maximum-likelihood estimate of an error
scale shared by all points is inconsistent once the true x are profiled (Neyman-Scott: about half the true
variance for a line), so give the errors and read chi2 / ndf; and a nonlinear curve is biased at order sigma_x^2 with
Hessian errors that can be far too small, so measure the bias and calibrate the interval with toys. The coverage of
the toy-calibrated `eiv` interval is tested for a straight line only; for a nonlinear curve the calibration is
demonstrated (an exponential with large x errors), not coverage-tested, so check it with your own toys. The `eiv`
errors are the Gauss-Newton (expected-information) approximation of the profile curvature, equal to York's
covariance for a line (the exact profile curvature differs by about 1% on the Pearson-York data). The scale
nuisances of `covariance_fit.py` (an energy or rigidity scale) and the simcal map term (`core/simcal/map_term.py`)
handle a common x shift; `eiv` handles independent per-point x errors.
