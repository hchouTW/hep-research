# Nonparametric smooth backgrounds

Purpose: model a smooth background without choosing a parametric family, extract a signal yield at a declared mass
on top of it, or detrend a spectrum, with the two failure modes of smoothers kept visible: the smoother absorbing the
signal, and the smoother's own bias (the spurious signal). Tool: `nonparametric_background.py` (skill script; needs
NumPy and SciPy) over `core/stats/nonparametric.py` and `core/stats/spurious_signal.py`. A parametric family
(`tail_extrapolation.py`, `discrete_profile.py`) is the other route; the spurious-signal rules below are the same.

## Contents

1. [Choosing a smoother](#choosing-a-smoother)
2. [The model](#the-model)
3. [Keeping the signal out of the background](#keeping-the-signal-out-of-the-background)
4. [Hyperparameter uncertainty](#hyperparameter-uncertainty)
5. [The spurious-signal test](#the-spurious-signal-test)
6. [Kernel density estimates](#kernel-density-estimates)
7. [Applicability conditions](#applicability-conditions)
8. [Validation](#validation)

## Choosing a smoother

| Smoother | Operation | Use for | Watch |
|---|---|---|---|
| Gaussian process | `gp-fit` | binned spectra, a signal yield at a declared mass, detrending | length-scale bound in signal widths; the posterior piling up at it |
| P-spline | `spline-fit` | the same, fewer assumptions on stationarity | knot spacing in signal widths |
| Kernel density estimate | `kde` | unbinned background samples (simulation, control region) turned into a smooth template | boundary bias, oversmoothing, bandwidth versus the signal width |

Every signal yield needs the spurious-signal test of the same smoother and settings first (`spurious-signal`).

## The model

The binned smoothers fit y = r (F beta + g) + mu s + eps: r a fixed smooth positive reference (`reference`
`log-quadratic`, the default: exp of a weighted quadratic fit of log y, the bins within 3 signal widths of the mass
left out [Proposal]; `none`: r = 1), F a polynomial trend
(`trend_order` 0 to 2, plus `extra_trend` columns, all with a flat prior), g the smooth deviation (squared-exponential
GP with amplitude f and length l, or the penalized part of a cubic P-spline with amplitude tau), s the unit-yield
Gaussian signal integrated over each bin, eps the bin noise (given variances, or for counts the Poisson variance
iterated twice at the posterior mode, which removes most of the bias of V = y). The reference makes the GP model
relative deviations, so one amplitude serves a spectrum that falls by orders of magnitude; it is smooth on the scale
of the fit range, and the signal window is left out of its fit because a reference that follows part of the peak
is a fixed bump the shrunk deviation g does not remove (the yield would be biased low). The spurious-signal scan uses
at each mass the reference the fit would use. Outputs: the background mean and covariance per bin, the residuals
(detrending), the signal yield and its errors.

## Keeping the signal out of the background

A flexible smoother can explain a peak as background. Two rules (spec MOD-5), of which the second does the work:

- The GP length scale is bounded below by a declared multiple of the signal width (default 3 widths, [Proposal];
  `length_bounds` overrides, and a lower bound below the multiple is refused unless the threshold is overridden with
  a justification); the P-spline knot spacing likewise (default 2 widths, [Proposal]; the step actually used, the
  range divided into equal intervals no shorter than the declared spacing, is the one checked). Without a signal
  (pure detrending) give `length_bounds` or `knot_spacing` explicitly.
- The hyperparameters are fitted with the signal column in the model (the yield is integrated in the restricted
  likelihood), or on separate signal-free data (`hyperparameter_data`, declared `hyperparameter-data-signal-free`).
With the signal column in the model the yield stays unbiased for fixed hyperparameters (up to the spurious signal),
and in tests a looser length bound then changed neither the yield nor its error measurably. Fitted on data
containing the signal without its column, the hyperparameters collapse toward the signal scale and the yield error
grows by about 1.5 to 2 (the negative benchmark of the tests). The length bound is therefore the secondary guard,
needed above all when the hyperparameters come from `hyperparameter_data`. When most of the length-scale posterior
sits at the bound the run warns: the data prefer structure at the signal scale.

## Hyperparameter uncertainty

The hyperparameters are never fixed and treated as exact. The posterior (restricted marginal likelihood, Jeffreys
measure, Half-Normal weight on the amplitude with scale 3 x the RMS residual of the trend fit [Proposal], truncated to
the bounds) is evaluated on a grid around its mode (plus or minus 5 Laplace standard deviations, widened to 10 and 20
while the edge weight is not small); every output is the mixture over the grid: Cov = E[Cov | theta] +
Cov[E | theta]. The yield error is split into `error_within` and `error_between`; `yield_at_mode` and
`error_at_mode` (the hyperparameters fixed at the mode) are shown for comparison only. The GP posterior is the one of
the simulator calibration (`core/simcal/vmodel_infer.py`), reused unchanged.

## The spurious-signal test

The spurious signal S_spur(m) is the yield fitted at mass m on a background-only template (simulation or Asimov)
with the smoother under test. `spurious-signal` scans the declared masses (each at least 2 widths inside the range)
and compares with the declared threshold (no default): `fraction-of-data-error` (|S_spur(m)| <= f x the yield error
with data-like variances at every mass; f = 0.2 is a common choice) or `events`.

- Above the threshold the smoother and its settings are refused as a background model (exit 1).
- Below it, the measured maximum |S_spur| is still carried as a systematic: `gp-fit` and `spline-fit` read the
  scan with `--spurious-signal` (same method, settings and signal width, checked by `settings_sha256`; the fit mass
  inside the scanned range) and report `total_error` = sqrt(error^2 + S_spur^2). Without the scan a yield is
  incomplete (exit 3).
- The template's MC error at the maximum is reported. The maximum over a scan is biased upward by template
  statistics; when that error exceeds half the threshold ([Proposal]) give `--mc-toys N --seed S`: templates
  fluctuated by `template_variance` around the smoothed template give the distribution of the scan maximum from
  template noise alone, and its declared quantile (`--allowance-quantile`, 0.68 [Proposal]) is subtracted before the
  comparison. The systematic carried stays the measured maximum.
- The hyperparameters of the scan come from the template without a signal column (signal-free by construction), not
  by the data procedure (signal column in the fit); at each mass the yield uses the reference the fit would use
  (window left out) on the template's hyperparameter grid (computed with the reference over the whole range).
- A scan whose status is not ok (failed, incomplete, rejected, or refused for a condition other than the threshold)
  is not a measurement: the fit that reads it is incomplete (exit 3).
- Differences from common collider practice: one declared threshold kind per run (published diphoton analyses at
  the LHC accept either 10% of the expected signal or 20% of the statistical error); the template-statistics
  relaxation is a quantile of toy scan maxima ([Proposal]) where those analyses relax by 2 MC standard deviations
  locally.

## Kernel density estimates

`kde` smooths unbinned events (optional non-negative weights) on the support `[edges[0], edges[-1]]` with a Gaussian
kernel. Reflection at both edges (default) removes the boundary bias: without it the estimate at the edge of a flat
density is about half the truth, and the mass beyond the edges is lost. Bandwidth: Silverman (default), Scott, or a
number; only when `--signal-width` is given is a bandwidth below one signal width refused ([Proposal]; without it
the check is not made), because sample fluctuations
at the signal scale survive. The smoothing bias h^2 f''/2 is estimated from the estimate itself; above 5% of the
peak density ([Proposal]) the run warns of oversmoothing (for N(0, 1) and h = 1 the peak is 29% low). The covariance of
the bin expectations comes from a bootstrap of the events with the bandwidth re-selected in every replicate.

## Limitations

- The reference r is fitted to the data (outside the signal window) and then held fixed: the uncertainty of its
  coefficients is not propagated; curvature under the window enters only through the deviation g.
- The P-spline and GP model the bins as independent Gaussian with the given (or iterated Poisson) variances: at low
  counts use a Poisson fit of a parametric family.
- The injection-recovery study covers the configurations preregistered in its study file; the [Proposal] values
  (length factor 3, knot factor 2, reference window 3 widths, amplitude scale, grid criteria, KDE thresholds,
  template precision 0.5, allowance quantile 0.68) await the user's confirmation.

## Applicability conditions

Declared in `contracts/tool_contracts/nonparametric_background.json` ([applicability](applicability.md)):
`length-bound-vs-signal-width`, `knot-spacing-vs-signal-width`, `signal-window-inside-range`,
`hyperparameter-data-signal-free`, `spurious-signal-below-threshold` (refuse); `hyperparameter-posterior-resolved`
(fail); `spurious-signal-measured`, `template-mc-precision` (calibrate); `gaussian-bin-counts`, `independent-bins`,
`length-scale-off-lower-bound`, `template-background-only`, `boundary-corrected`, `smoothing-bias-small`,
`independent-events`, `enough-resamples` (warn); `bandwidth-vs-signal-width` (refuse); `non-negative-weights`
(reject).

## Validation

Oracles and negative benchmarks: `tests/core/test_nonparametric.py` and
`tests/skills/hep_statistics/test_nonparametric_background.py` (source repository only). The injection-recovery
study (coverage of the reported interval and recovery of the injected yield) is recorded in `VALIDATION.md`
(HEPSTATS-MOD5 sections).
