# `core/stats` command reference

Per-module reference for the scripts in `<plugin root>/core/stats/`, split from the [core/stats guide](core-stats-guide.md) (conventions, caps, choosing a tool, [skill scripts](skill-scripts.md), failure modes), which applies to everything here. Each section says which question a subcommand answers, what it assumes, what it needs and returns, when to use it instead of an alternative, and what it does not do. Run any script with `--help` for its input format.

## Contents

1. [`poisson_diagnostics.py`: exact Poisson constructions](#poisson_diagnosticspy-exact-poisson-constructions)
2. [`likelihood_limits.py`: profile-likelihood constructions](#likelihood_limitspy-profile-likelihood-constructions)
3. [`statistical_toys.py`: narrow toy studies](#statistical_toyspy-narrow-toy-studies)
4. [`template_fit.py`: Barlow-Beeston template fits](#template_fitpy-barlow-beeston-template-fits)
5. [`unfolding_diagnostics.py`: regularization, closure, folding](#unfolding_diagnosticspy-regularization-closure-folding)
6. [`validate_covariance.py` and `validate_response.py`](#validate_covariancepy-and-validate_responsepy)
7. [Validation tools outside `core/stats`](#validation-tools-outside-corestats)
8. [`toy_ensemble.py`: toy ensembles](#toy_ensemblepy-toy-ensembles)
9. [Broken power law](#broken-power-law)
10. [Caps](#caps)
11. [Not implemented](#not-implemented)
12. [`model_spec.py`: model specification](#model_specpy-model-specification)
13. [Applicability and the assumption ledger](#applicability-and-the-assumption-ledger)
14. [Multiple testing](#multiple-testing)
15. [Efficiencies and ratios (`efficiency.py`)](#efficiencies-and-ratios-efficiencypy)
16. [`resample.py`: bootstrap, jackknife, permutation](#resamplepy-bootstrap-jackknife-permutation)
17. [Covariances estimated from samples](#covariances-estimated-from-samples)
18. [Extension points (`extension_points.py`)](#extension-points-extension_pointspy)
19. [Numerical guards in phase 2](#numerical-guards-in-phase-2)
20. [Two-sample and goodness-of-fit tests](#two-sample-and-goodness-of-fit-tests)
21. [Bayesian engine (`bayes_diagnostics.py`)](#bayesian-engine-bayes_diagnosticspy)
22. [`intervals.py`: general intervals and tests](#intervalspy-general-intervals-and-tests)
23. [Model comparison (`model_comparison.py`)](#model-comparison-model_comparisonpy)
24. [Cutflow format `cutflow/1` (`contracts/cutflow.py`)](#cutflow-format-cutflow1-contractscutflowpy)
25. [Likelihood-level combination (`combine_likelihoods.py`)](#likelihood-level-combination-combine_likelihoodspy)
26. [Unfolding coverage gate (`unfolding_coverage_gate.py`)](#unfolding-coverage-gate-unfolding_coverage_gatepy)
27. [Robust fits and errors in variables (`robust_fit.py`)](#robust-fits-and-errors-in-variables-robust_fitpy)
28. [Nonparametric backgrounds (`nonparametric_background.py`)](#nonparametric-backgrounds-nonparametric_backgroundpy)
29. [`shapes.py`: signal and resolution shapes](#shapespy-signal-and-resolution-shapes)
30. [Fisher forecasts (`fisher_forecast.py`)](#fisher-forecasts-fisher_forecastpy)
31. [Cut correlations and factorization (`cutflow_factorization.py`)](#cut-correlations-and-factorization-cutflow_factorizationpy)
32. [`poisson_bootstrap.py`: correlation of overlapping data](#poisson_bootstrappy-correlation-of-overlapping-data)
33. [Cutflow efficiencies (`cutflow_stats.py`)](#cutflow-efficiencies-cutflow_statspy)
34. [2D look-elsewhere (`look_elsewhere_2d.py`, `euler_characteristic.py`)](#2d-look-elsewhere-look_elsewhere_2dpy-euler_characteristicpy)
35. [Cut optimization (`cutflow_optimize.py`)](#cut-optimization-cutflow_optimizepy)
36. [Cutflow comparison and synchronization (`cutflow_compare.py`)](#cutflow-comparison-and-synchronization-cutflow_comparepy)
37. [Choice of background function (`background_functions.py`)](#choice-of-background-function-background_functionspy)
38. [Data-driven backgrounds (`data_driven_background.py`)](#data-driven-backgrounds-data_driven_backgroundpy)
39. [Effective likelihood for weighted MC (`template_fit.py eff-fit`)](#effective-likelihood-for-weighted-mc-template_fitpy-eff-fit)
40. [Cut variations (`cutflow_stats.py variation`)](#cut-variations-cutflow_statspy-variation)
41. [Systematic templates (`syst_templates.py`)](#systematic-templates-syst_templatespy)
42. [Multi-era joint fit (`multi_era_fit.py`)](#multi-era-joint-fit-multi_era_fitpy)
43. [Neutrino-oscillation statistics (`oscillation_stats.py`)](#neutrino-oscillation-statistics-oscillation_statspy)
44. [Combination of p-values (`combine_pvalues.py`)](#combination-of-p-values-combine_pvaluespy)
45. [State-space models (`state_space.py`)](#state-space-models-state_spacepy)
46. [Full-sky anisotropy (`sky_anisotropy.py`)](#full-sky-anisotropy-sky_anisotropypy)
47. [Low-background and rare-event searches (`rare_event_limits.py`)](#low-background-and-rare-event-searches-rare_event_limitspy)
48. [Flavour and angular analyses (`amplitude_and_angular.py`)](#flavour-and-angular-analyses-amplitude_and_angularpy)
49. [Matrix element method (`matrix_element_likelihood.py`)](#matrix-element-method-matrix_element_likelihoodpy)
50. [Shared implementations (R5b)](#shared-implementations-r5b)
51. [Resonance searches (`resonance_search.py`)](#resonance-searches-resonance_searchpy)
52. [Point sources and variability (`point_source.py`)](#point-sources-and-variability-point_sourcepy)

## `poisson_diagnostics.py`: exact Poisson constructions

Single-bin counting with an exactly known background (no toys except `coverage`). A background uncertainty is
available only as a Cousins-Highland marginalization (`--sigma-b`).

- `upper-limit --n N --b B --cl CL`: classical one-sided upper limit on a signal mean, from
  `P(N' <= N | s + B) = 1 - CL`. For `N = 0`, `B = 0` it is `-ln(1 - CL)` (about 3.00 at 95%). When the limit is zero
  or negative (`N` small against `B`) the script reports no limit: that is not a result. Use `fc-interval` or
  `cls-limit` and report the expected sensitivity. For `N = 0` the classical limit is `-ln(1 - CL) - B`: it shrinks as
  `B` grows; it is `B`-independent only for a flat-prior Bayesian bound, which answers a different question.
- `interval --n N --cl CL`: Garwood central interval on a Poisson mean; conservative (coverage at least `CL`).
- `fc-interval --n N --b B --cl CL [--step X]`: Feldman-Cousins unified interval on `s >= 0` with a known background,
  by a deterministic grid scan (default step 0.005; the step bounds the accuracy and discreteness makes it slightly
  conservative). The upper end is forced non-increasing in `B`, as Feldman and Cousins did for their tables; this
  reproduces their Tables IV and VI (90% and 95%, `N = 0..10`, `B = 0..5`) within 0.01, for example `N = 0`, `B = 2`,
  90%: upper 1.26 (`tests/core/test_stats_poisson.py`). `--plain-construction` gives the unadjusted interval at this
  `B` alone (1.08 there); the output names the construction in `construction`. A lower bound of 0 at small `N` is
  expected, not a failure. With
  `--sigma-b S [--nodes K]` the background is marginalized over a truncated normal prior (default step 0.02); it
  converges to the known-background interval as `S -> 0`. That is not a profile treatment and its coverage at the true
  background is not guaranteed.
- `cls-limit --n N --b B --cl CL [--sigma-b S] [--nodes K]`: CLs upper limit (`CLs = CLs+b / CLb`) with the median and
  1- and 2-sigma expected limits under background only. CLs is a modified frequentist exclusion prescription (PDG,
  Statistics review): it over-covers by design and is not an exact nominal-coverage Neyman or Feldman-Cousins
  confidence belt, nor a Bayesian credible bound; a toy or plug-in implementation of it does not guarantee its
  coverage either. A Feldman-Cousins interval is not a CLs limit: never label one as the other. With `--sigma-b`, vary `sigma_b`
  and check the result moves little.
- `coverage --mu MU --cl CL --toys T --seed S`: fraction of seeded pseudo-experiments whose Garwood interval contains
  `MU`. Coverage of a discrete distribution oscillates with the true mean: one number is a diagnostic, scan the mean
  before claiming coverage.

Decision rule: a known background, one bin, no nuisance: use this module. Anything with an uncertain background,
nuisance parameters or a template fit needs `likelihood_limits.py` or a toy construction. Means above 1e5 (500 for
`fc-interval`) are outside the validated range.

`cls-limit` and `fc-interval` take `--applicability FILE` and print an `assumption_ledger`
([applicability](#applicability-and-the-assumption-ledger)).

## `likelihood_limits.py`: profile-likelihood constructions

Counting experiments with one signal strength `mu >= 0` and a Gaussian-constrained background (single bin unless
stated). The asymptotic results use the one-sided `q-tilde` and half-chi2 forms (Cowan et al. 2011); toys are seeded
and use common random numbers across a scan.

- `profile-limit --n --b --sigma-b [--cl --toys --seed]`: asymptotic upper limit (`q-tilde = z^2`) and a toy-calibrated
  limit; for `sigma_b = 0` the toy limit is compared with the exact classical limit. The asymptotic limit undershoots
  at small counts; the toy limit is the reference and is toy-noise limited.
- `profile-significance --n --b --sigma-b [--toys --seed]`: `q0` with the nuisance profiled; toy, half-chi2 asymptotic
  and naive Wilks p-values, and for `sigma_b = 0` the exact Poisson tail.
- `profile-fc --n --b --sigma-b [--cl --step --toys --seed]`: Feldman-Cousins-style interval with the nuisance profiled
  (critical values from toys at the profiled background). It reduces to Feldman-Cousins at `sigma_b = 0` and does not
  guarantee coverage over all true backgrounds; compare it with the marginalized `fc-interval --sigma-b` (they can
  differ either way).
- `profile-cls --n --b --sigma-b [--cl --expected-toys --toys --seed]`: CLs from toys of the one-sided profile
  statistic, with observed and (with `--expected-toys`) median and 1/2-sigma expected limits; it reproduces the exact
  `cls-limit` for a known background within toy noise.
- `multibin-limit --input FILE [--cl --toys --seed]`: bins sharing one `mu` with no, independent per-bin (Gaussian) or
  one common multiplicative background nuisance; the asymptotic observed limit (CLs+b-type, `q-tilde = z^2`) and the
  asymptotic CLs limit, the expected median and 1/2-sigma limits for both from the Asimov data set, and a seeded-toy
  p-value at the asymptotic limit as the calibration check (it should be near `1 - cl`; if not, use a toy-calibrated
  construction). Shapes and other nuisances are not modeled. A per-bin `mc_stat` (MC-statistics uncertainty of the
  background, also in `shape-limit` and `contour`) adds a Barlow-Beeston-lite factor per bin; leave it out only when
  the templates' MC statistics are negligible.
  Note: the expected limits reported under `clsb` (`asymptotic_expected_limits.clsb`, also for `shape-limit`) are
  the bands of this tool's own observed limit, defined by `q-tilde = z^2`; they are not the CCGV CLs+b (p_s+b =
  alpha) bands that `core/stats/intervals.py cls` (`expected_clsb`) and `pcl` report. Below the median the two
  differ: one bin, b = 100, s = 1, cl 0.95, the -1 sigma band is 9.537 here against 6.588 in `intervals.py`, and the
  -2 sigma band 6.011 against 0 (the CLs bands agree). Each matches its own observed limit; use `intervals.py` for
  p-value CLs+b bands and power constraints.
- `shape-limit --input FILE [--cl --toys --seed --cls-toys --cls-points --cls-max-runtime]`: multi-bin limit with several nuisances:
  background and signal normalization, background and signal shape by vertical interpolation (piecewise linear
  `code0` by default, or the smooth `code4p`; asymmetric normalization factors `hi`/`lo` with `code4`, `code1` or
  `code0`, as in pyhf), a damped Newton profile, the same asymptotic limits and bands as `multibin-limit`, and an
  optional toy p-value at the limit. With `--cls-toys N` it adds a toy-based CLs limit and expected 1/2-sigma limits on
  a grid of `--cls-points` values of `mu` (use it at low counts, where the asymptotic bands are too wide; the cost grows
  as toys x grid points x two fits: the run times three profile evaluations on the data, records
  `toy_cls_runtime_estimate_s` and refuses (exit 2) above `--cls-max-runtime`, default 600 s). A one-bin count
  with `b = 0` and `n = 0` reaches its optimum on the `mu = 0` boundary, judged by KKT; the toy CLs limit then
  equals CLs+b, `-ln(1 - cl)` within its Monte Carlo range. A normalization nuisance may be `gaussian` (factor `1 + sigma theta`), `lognormal`
  (`exp(sigma theta)`) or `gamma` (`1 + sigma theta` with a Poisson auxiliary measurement of `tau = 1/sigma^2`); an
  optional correlation matrix correlates the Gaussian-type nuisances (gamma ones cannot be correlated). Choose the
  constraint from the origin of the uncertainty ([nuisance modeling](nuisance-modeling.md)), not by convenience. Slow
  for many nuisances. Without toys (`--toys 0`, no `--cls-toys`) it runs on the asymptotic path at ordinary sizes (up to
  100 bins, 1e4 expected background events per bin, 1e6 events; `path` in the output); its asymptotic CLs limit agrees
  with pyhf 0.7.6 within 1% at 100 bins x 1000 events (`tests/adapters/test_backend_likelihood_equivalence.py`). The
  toy paths keep the small caps and point to the pyhf adapter beyond them.
- `shape-significance --input FILE [--toys --seed]`: discovery statistic q0 of a `shape-limit` model (several bins,
  the same nuisances): asymptotic p-value and, with `--toys`, a toy p-value from background-only toys at the nuisances
  profiled at `mu = 0` with the auxiliary measurements redrawn, reported through `toy_tail` (a bound at zero
  exceedances). Without nuisances it equals `look_elsewhere.py local` at the same template to 1e-6. Without toys the
  asymptotic caps apply.
- `shape-gof --input FILE [--mu --toys --seed]`: saturated-model goodness of fit of a `shape-limit` model (Poisson
  bins plus constraint terms, so pulled nuisances count), `mu` fitted (`mu >= 0`) or fixed, calibrated by toys from
  the fitted model; the chi-square reference (bins - 1 or bins degrees of freedom) is approximate and
  anti-conservative at a few events per bin. For template yields without nuisances use
  `sensitivity_and_gof.py gof`.
- `contour --input FILE [--cl 0.6827,0.95 --rays 36]`: two signal strengths (bins with `s1` and `s2`; the shape-limit
  nuisances except signal shapes; `mc_stat`): best fit, Hessian covariance and profile-likelihood contours at the
  chi-square 2-dof levels. Wilks coverage was checked with toys at about 50 events per bin; at low counts, check it
  with toys at the true point before quoting a region.
- `neyman-limit --n --b --sigma-b [--cl --beta --points --toys --seed]`: an approximation of the Berger-Boos
  construction over the background nuisance (finite nuisance grid, seeded toys): a signal is excluded only if the
  supremum of the toy p-value over the `(1 - beta)` confidence set of the background, plus `beta`, is at most
  `1 - cl`. The output carries the toy errors, a `coverage_claim` and whether the inputs lie in the range validated by
  seeded coverage scans. Single-bin background nuisance only.
- `neyman-coverage --s --b --sigma-b [--cl --beta --outer --inner --points --seed]`: coverage at one true point of the
  plug-in profile construction against the supremum construction. Outside the validated range, run it at the true
  values that matter before relying on `neyman-limit`; a single point is not global coverage.

Every toy p-value in this module carries `toy_tail` (see the guide's [Common conventions](core-stats-guide.md#common-conventions)); `shape-limit`, `shape-gof` and
`contour` carry `fit_diagnostics` and a `status` that sets the exit code. Write a `statistical-result` from any of
these outputs with `<plugin root>/skills/hep-statistics/scripts/result_artifact.py`, which keeps the status (a failed
fit becomes `fit_status: failed` with the `failed` label) and writes a toy p-value with no exceedance as a typed
bound. An output without a `status` (for example `li_ma_significance.py`) is refused unless `--assume-status` names
it, and the assumption is recorded (`results.cli_status_assumed`); a coverage value or toy count under
`--coverage-check not-checked` is refused. Check a result before calling it validated with `contracts/validate.py RESULT.json --gate publication`.

Decision rule: with an uncertain background prefer `profile-limit`, `profile-significance` or `multibin-limit` to a
marginalized result, and compare the two: the profile and the marginalized (Cousins-Highland) treatments answer
different questions, so a difference between them is information about the nuisance treatment, not an uncertainty to
add to the result; only a model or method uncertainty prescribed before the result (with its owner) is quantified and
combined. A profile limit is not a CLs limit (no CLs protection). Always report the expected sensitivity next to an observed limit. Near a boundary
or at small counts quote the toy value, not the asymptotic one.

Every subcommand also takes `--allow-outside-validated-range` (S7): it lifts the caps marked (o) in the [caps table](#caps), lists each cap exceeded and labels the output `outside-validated-range`.

`profile-cls`, `profile-significance` and `shape-limit` take `--applicability FILE` and print an `assumption_ledger`
([applicability](#applicability-and-the-assumption-ledger)). Below the asymptotic-counts threshold (an expected
background under 10 [Proposal], in the smallest bin for `shape-limit`), an uncalibrated or undecided asymptotic result
is `incomplete`, exit 3: `shape-limit` needs `--toys` (calibration at the limit) or `--cls-toys` (toy CLs limit);
`profile-significance` needs enough `--toys` for its calibration gate to decide. `contour` and `shape-significance`
(hep-statistics T2) also take `--applicability FILE`: asymptotic-counts warns below the threshold (in `shape-significance`
a toy p-value from `--toys` replaces the half-chi2 one, action method-switched) and fit-converged records the observed
fit; status and exit codes are unchanged. `profile-cls` is `incomplete` (`cls-undetermined`, exit 3) when its toys
cannot resolve CLs at the limit: the upper end of `observed_limit_mc_range` is not reached in the scan, or fewer than
one signal-plus-background toy is expected beyond the observation there (`expected_clsb_toys_at_limit` =
(1 - cl) x CLb x toys < 1). In practice the MC range needs about CLb x toys >= 90 at cl 0.95. At the default 1000
toys, n = 0 with b > 3 (at b = 3, 3 of 6 runs: those with sigma_b 0.1), n = 1 at b = 5, n = 2 at b = 6, n = 3 at b = 8 and n = 5 at b = 10 are incomplete. With
`--toys` below about 200-400 most runs are, even n = b. Give more `--toys` (n = 0, b = 2 is ok at 1000 toys but incomplete at 400), or use
`poisson_diagnostics.py cls-limit` for a known background.

## `statistical_toys.py`: narrow toy studies

Each subcommand answers one question under stated simplifications.

- `boundary --n --b [--toys --seed]`: discovery `q0` at the `s >= 0` boundary with a known background: exact Poisson,
  toy, half-chi2 and naive Wilks (chi2, 1 dof, which doubles the p-value) p-values and the fraction of toys at
  `q0 = 0` (about one half at large `B`). Run it before quoting a Wilks significance near a boundary; an uncertain
  background is not covered.
- `template-stat --sig --bkg --n-data --f --mc-sig --mc-bkg [--toys --seed]`: a one-parameter template-fraction fit with
  true and with finite-MC templates; bias, spread ratio (finite over true) and boundary fraction. It measures the cost
  of ignoring MC statistics; it is not a Barlow-Beeston fit. A spread ratio above about 1.1, or a bias above a stated
  fraction of the statistical error, is the trigger to put template statistics in the likelihood or enlarge the
  sample (a `[Proposal]` threshold).
- `template-bb ...` (same options): the same toys fit three ways (true templates, naive finite templates, a
  Barlow-Beeston-lite per-bin nuisance after Conway); bias, spread, pull width and coverage of the
  `delta lnL = 0.5` interval. A naive pull width above 1 with low coverage, restored by the nuisance, is the evidence
  that template statistics must enter the likelihood. It is the per-bin total-count approximation; use
  `template_fit.py` for several templates.
- `ratio-measured --input FILE [--toys --seed]`: per-bin ratios of two measured vectors with a supplied joint
  covariance (numerator then denominator, cross block included): linear and toy sigma, nonlinearity bias, bin-to-bin
  correlation, and a constant-ratio fit with the full covariance against diagonal only. Only symmetry and positive
  semi-definiteness of your covariance are checked.
- `ratio-cov --input FILE [--toys --seed]`: per-bin ratios with declared systematics (per-bin fractional sigma for
  numerator and denominator, numerator-denominator `rho`, bin-to-bin `full`, `none` or `exponential`); the weighted-mean
  spread against the independent-bins assumption. Use it only when no measured covariance exists.
- `ratio-cov-analytic --input FILE`: the full covariance matrix of the same per-bin ratios (same input) without toys,
  for every numerator and denominator count at least 1e4 (up to 1e12): first-order Poisson term `r^2 (1/N + 1/D)`,
  exact log-normal systematics. It agrees with toys within 5% per element at denominators 1e5-1e7
  (`tests/core/test_stats_statistical_toys.py`); below 1e4 it refuses and points to `ratio-cov`.
- `ratio-toys --n1 --n2 --sys name:sigma_num:sigma_den:rho [--toys --seed]`: ratio of two Poisson counts with
  multiplicative systematic nuisances of declared correlation; statistical, systematic and total spread against the
  residual, "cancels" and "independent" assumptions, plus the low-denominator bias. Run it before claiming that a ratio
  cancels a systematic; the correlation is your input.
- `unfold-scan --input FILE [--toys --seed]`: D'Agostini unfolding of seeded toys of a supplied response and truth;
  rms relative bias, spread and their sum per iteration. The bias is against the truth you supply, so the scan is
  circular: repeat with a different truth and prior before choosing an iteration count, and document the stopping rule
  separately.

Every subcommand also takes `--allow-outside-validated-range` (S7): it lifts the caps marked (o) in the [caps table](#caps), lists each cap exceeded and labels the output `outside-validated-range`.

`unfold-scan` and `ratio-cov` take `--applicability FILE` and print an `assumption_ledger`
([applicability](#applicability-and-the-assumption-ledger)).

## `template_fit.py`: Barlow-Beeston template fits

Several templates with free yields and the full per-template Barlow-Beeston likelihood (Barlow & Beeston 1993): one
nuisance per bin and template with a Poisson constraint from the MC count, profiled bin by bin through the single
Barlow-Beeston multiplier; yields by Nelder-Mead and errors from a numerical Hessian.

- `bb-fit --input FILE`: naive and full fits, yields, errors and the error inflation. Both fits keep the highest of several starts.
- `bb-toys --input FILE [--toys --seed]`: MC and data redrawn; bias, spread, pull width (standard deviation and robust
  MAD) and coverage per yield for each fit.
- `wbb-fit --input FILE`: weighted MC (per-bin sums of weights and of squared weights, effective counts with the
  scaled-Poisson constraint), shape nuisances (vertical interpolation between down, nominal and up per-bin weight sums)
  and normalization nuisances (a linear factor on a yield), all with a unit Gaussian constraint and fitted jointly
  with the yields by BFGS. The likelihood can have several maxima: the fit keeps the highest of several starts, which
  is no proof with nuisances. A yield at 0 has `at_boundary` true and error null.
- `wbb-toys --input FILE [--toys --seed]`: toys for the weighted fit (effective counts redrawn at the nominal scale;
  data at the true yields with every nuisance at zero).
- `eff-fit --input FILE [--mc-bootstrap R --seed S] [--applicability FILE]` (MOD-1): weighted MC with the
  Argüelles-Schneider-Yuan effective likelihood as the MC-statistics term against the naive fit, declared `mc_rules`
  for bins with net weight <= 0, mixed signs or no MC; `--mc-bootstrap` gives the Poisson-bootstrap MC-statistical
  error of the naive yields from event-level templates
  ([effective likelihood](#effective-likelihood-for-weighted-mc-template_fitpy-eff-fit)).
- `eff-toys --input FILE --toys N --seed S [--mc-fluctuation scaled-poisson | bootstrap] [--applicability FILE]`:
  toys for it (bias, pull width, coverage of both fits; a yield on its bound is counted in `boundary_fits` and left out
  of the pulls and coverage; `pulls_used` counts the toys with a pull; `boundary-fits` (effective-likelihood fit) warns
  when that is frequent).

Limits: up to 6 templates, 8 nuisances and 60 bins; Hessian errors are unreliable for a yield near zero. Every fit
reports its diagnostics (minimizer convergence, a finite likelihood at the optimum, covariance quality, yields at the
boundary). A bin with data and no MC in any template makes the naive fit infeasible (reported in `naive_fit_failed`);
the Barlow-Beeston fit keeps each template's true content in such a bin as a nuisance and describes it. The status
follows the Barlow-Beeston fit: unconverged (or infeasible) means `failed` with **exit code 1**.

Decision rule: use `bb-fit`/`bb-toys` instead of the one-parameter `template-bb` whenever there are several templates,
and quote the full-fit error when `bb-fit` shows it inflated. Use either Barlow-Beeston or a per-bin `staterror`-type
nuisance for one statistical source, never both ([nuisance modeling](nuisance-modeling.md)).

Every subcommand also takes `--allow-outside-validated-range` (S7): it lifts the caps marked (o) in the [caps table](#caps), lists each cap exceeded and labels the output `outside-validated-range`.

## `unfolding_diagnostics.py`: regularization, closure, folding

Small response matrices (at most 60 bins; orientation and efficiency convention of `validate_response.py`), independent
Poisson data, no systematics. `--method` is `dagostini` (iterations; nonlinear, spread from toys; not accepted by
`regularized-scan`, which is analytic: scan D'Agostini iterations with `statistical_toys.py unfold-scan`), `tikhonov`
(curvature penalty, strength relative to the mean diagonal of `R^T W^2 R`) or `tsvd` (retained singular values of the
Poisson-weighted response); `--param` sets the strength, iterations or truncation.

- `regularized-scan --input --method [--values --toys --seed]`: analytic bias and covariance of the linear methods per
  setting, the minimum adjacent-bin correlation (strongly negative means too weak a regularization) and the fraction
  of toys with a negative bin.
- `closure --input --method --param [--toys --seed]`: noise-free closure of a different `test_truth` (the model
  dependence of the response weights and prior) with its bias significance, and seeded pulls (mean with standard
  error, width).
- `fold-compare --input --method --param [--toys --seed]`: a power-law index from a forward-folded Poisson likelihood
  against an unfold-then-chi2 fit with the unfolded covariance; bias and spread of each, with the true spectral form
  assumed known.
- `response-stat --input --method --param [--response-model --toys --seed]`: the response redrawn from finite generated
  counts; spread from data, from the response and from both, and the response share of the variance. It records
  `toys_generated`, `toys_used` and `toys_skipped` with the reason (a redrawn column with no event is never filled),
  never renormalizes a column, and counts toys where the independent-cell model gives a column efficiency above 1
  (use `--response-model multinomial` for high-efficiency columns).
- `outer-coverage --input --method --values --criterion --toys --seed`: independent outer-toy validation (linear
  methods). Every toy draws data from the generation truth (`test_truth` if given), redraws the MC response
  (`mc_events_per_truth_bin`, multinomial) and the efficiency factors (`efficiency_uncertainty`) when declared,
  chooses the regularization inside the toy (`gcv`, `loo_cv`, `l_curve_corner`; one value or `fixed`: none), and
  builds that toy's covariance from its own counts and estimate. It reports the bias per bin, marginal and
  simultaneous (chi-square, n_truth dof) coverage at 68.27%, the settings chosen and every toy's outcome (failures
  count as not covering). `covariance_omits` drops a generated source from the covariance: a negative baseline that
  must undercover. Pulls measured on the ensemble that tuned the regularization are not this evidence.
- `response-covariance --input --method --param [--response-model --toys --seed]`: the finite-response effect
  propagated analytically at first order (numerical Jacobian of the estimator, also for D'Agostini) as a full
  covariance among truth bins, cross-checked against toys. `--response-model multinomial` uses the exact multinomial
  covariance with a lost-event class (`Var R_ij = R_ij (1 - R_ij) / gen_j`, `Cov(R_ij, R_kj) = -R_ij R_kj / gen_j`),
  appropriate for high-efficiency columns; an `efficiency_uncertainty` entry adds a declared systematic scaling whole
  columns.
- `dagostini-unfold --input --param [--response-model]`: unfolds the measured `data` (input also `response`,
  optional `prior` and `mc_events_per_truth_bin`) with `--param` D'Agostini iterations and returns the estimate with its
  first-order covariance: data (Poisson at the folded estimate) and response statistics (`multinomial` by default, or
  `poisson_cells`), separately and in total, with correlations. No toys, so counts up to 1e9 and generated events up to
  1e12 are accepted; on a 15 x 15 example its variances agree with toys within 10%
  (`tests/core/test_stats_unfolding_outer.py`). Choose the iterations with `unfold-scan` and `closure` first.
- `response-measured --input --method --param`: first-order propagation of a supplied measured response covariance
  (row-major reco-truth cells) or of response replicas, with every replica unfolded as a nonlinear cross-check; the
  shift of the replica mean is reported as a bias, not a covariance.
- `choose-regularization --input --method [--values --toys --seed]`: L-curve corner (a heuristic), generalized and
  exact leave-one-out cross-validation for the given data, and a toy comparison of each criterion against the best
  fixed setting.
- `nonparam-fold --input [--tau --compare-tau --prior --toys --seed]`: penalized Poisson maximum likelihood of the
  (log-parametrized) truth bins with a Laplace covariance, against Tikhonov on the same toys. `--prior` is
  `log_curvature` (exact for a power law), `log_slope`, `entropy` (toward a flat or supplied default), `curvature` or
  `none` (can be unstable). The log-curvature and log-slope priors favor falling spectra: say so and repeat with
  another prior.
- `compare-fold-priors --input --priors name:tau,... [--toys --seed]`: several priors on the same toys; strengths are
  not comparable across priors and the ranking is circular for the supplied truth.
- `choose-penalty-poisson --input [--prior --taus --toys --seed]`: Poisson-exact leave-one-bin-out cross-validation of
  the forward-fold penalty, with a toy comparison; it can favor too weak a penalty for strongly correlated neighbors.

Decision rules: run `regularized-scan` and `closure` before fixing a strength, and choose it by a stated criterion (for
example closure bias on a different truth below a stated fraction of the statistical sigma and no adjacent correlation
below a stated value), not from the scan's own minimum. A pull width above 1 or a mean pull beyond about 3 standard
errors is a trigger to add an uncertainty or change the method (`[Proposal]` thresholds). When the strength is chosen
from data, compare the criteria on toys with `choose-regularization`; the L-curve corner is often far from the best
fixed setting. Quote the response covariance as a full matrix with the data covariance when the unfolded result is
fitted, run `fold-compare` when a parameter is fitted from an unfolded spectrum, and `response-stat` when the response
comes from a finite MC sample.

Every subcommand also takes `--allow-outside-validated-range` (S7): it lifts the caps marked (o) in the [caps table](#caps), lists each cap exceeded and labels the output `outside-validated-range`.

`closure` takes `--applicability FILE` and prints an `assumption_ledger` ([applicability](#applicability-and-the-assumption-ledger);
hep-statistics T2): test-truth-differs, closure-bias-negligible, mean-pull-unbiased and pull-width-covered warn; the
status and exit code are unchanged.

## `validate_covariance.py` and `validate_response.py`

Single-command validators that never modify their input (no subcommands).

- `validate_covariance.py FILE.json [--strict] [--demo-psd-clip]`: asymmetry, negative variance, non-PSD, impossible
  correlations, zero-variance rows with covariance, near-singularity and blocks that do not add up. PSD, rank and
  conditioning are judged on the correlation matrix D^-1/2 C D^-1/2, so they do not depend on each bin's units (a
  negative eigenvalue of the correlation structure fails even when one bin's variance dominates); `metrics` reports the
  scaled and the unscaled eigenvalues. `--demo-psd-clip`
  shows the effect of eigenvalue clipping as a labeled `[Proposal]` diagnostic, never as a repair: a construction error
  is fixed at its source.
- `validate_response.py FILE.json [--strict]`: orientation, normalization against the declared convention, efficiency
  or acceptance counted twice or not at all, probability lost outside the axes, empty bins, phase-space holes, and with
  `closure` spectra the folded residuals (counts are divided by `generated_per_truth_bin`; without it the closure is
  `not_assessable`). `metadata.intended_use` sets the identifiability verdict: rank deficiency, fewer reco than truth
  bins and empty truth bins are errors for `unfolding` and when the use is undeclared (plus a warning to declare it),
  warnings for `forward_folding` and `parametric_fit`. Declare `unfolding` before an unfolding. A clean report says
  `"physical_validity": "not_assessed"`. A `response` artifact is converted to this input with
  `contracts/response_adapter.py`.

Run both before an unfolding, a forward fold or a fit that uses a supplied matrix. A column sum below one has two
readings (inefficiency, or migration outside the tabulated range); the declared metadata decides which.

## Validation tools outside `core/stats`

Each tool states its validity domain and has a test with an
independent oracle and a negative baseline; the ones marked EXPERIMENTAL are controlled examples, not general support.
Scripts are in `<plugin root>/skills/hep-statistics/scripts/` unless an adapter path is given; run `--help` first.

| Tool | Question | Oracle and negative baseline (test) |
|---|---|---|
| `result_artifact.py` | write a `statistical-result` that keeps a CLI's status; `--paradigm` frequentist, bayesian or likelihood-only | failed fit -> `failed` label; zero-exceedance bound typed; an MCMC result is `bayesian` with priors, sampler, convergence (`test_result_artifact.py`) |
| `covariance_fit.py` | fits with a declared covariance: constrained spectra, C(theta) with ln det, multiplicative (Peelle) | closed forms; diagonal approximation and data-scaled covariance detected (`test_covariance_fit.py`) |
| `covariance_fit.py fit` (`tabulated-grid`) | parameters on a grid of gated predictions (multilinear, no extrapolation), cross sections as a nuisance or a model set, degenerate directions compared with the theory spec | synthetic grids: recovery (Asimov and 200 toys), the flat direction of a model that depends on D0/L only, refusals, exit 3 for a missing covariance (`test_grid_fit.py`) |
| `sweighted_fit.py` | sWeighted fits: naive, SumW2, sandwich, asymptotic, bootstrap; sPlot independence check | RooFit AsymptoticError, toys and bootstrap; broken factorization flagged invalid (`test_sweighted_fit.py`) |
| `bayes_calibration.py` | posterior quantiles vs a conjugate posterior; SBC with stated power (not PPC, not coverage) | missing Jacobian and mis-scaled posteriors fail (`test_bayes_calibration.py`); `bayes_diagnostics.py` matches ArviZ 0.23.4 (`test_bayes_arviz_oracle.py`) |
| `eft_scan.py` (EXPERIMENTAL) | quadratic (EFT-like) models: disconnected sets, joint vs profiled, toy belt | closed-form boundaries; hull never reported (`test_eft_scan.py`) |
| `discrete_profile.py` (EXPERIMENTAL) | envelope over background forms fixed in advance, reselected in every toy | truths inside and outside the family; a single form as baseline (`examples/stats-benchmarks/discrete-profile/`) |
| `global_significance.py` (EXPERIMENTAL) | global p of the complete procedure: 1D/2D scans, refitted normalization, selection variants | look_elsewhere brute force; Gross-Vitells flagged where not validated (`test_global_significance.py`) |
| `pcl_efficiency_ratio.py` (EXPERIMENTAL) | PCL with a stated power threshold; Clopper-Pearson vs Beta credible; Fieller sets | exact coverage sums; delta method fails (`test_pcl_efficiency_ratio.py`) |
| `ratio_estimation.py` (EXPERIMENTAL) | classifier likelihood ratio on a calibratable Gaussian model | exact ratio; domain shift and wrong nuisance rejected with stated power (`test_ratio_estimation.py`) |
| `adapters/pyhf-combine/assets/backend_comparison.py` | the same likelihood in core and pyhf: pointwise and profiled | 1e-15 / 1e-11; wrong interpolation code caught (`test_backend_likelihood_equivalence.py`) |
| `adapters/pyhf-combine/assets/model_card.py` | SR/CR fits from a model card: shared auxiliary measurements, contamination | closed form; omitted contamination biases by the analytic amount (`test_sr_cr_model_card.py`) |
| `examples/stats-benchmarks/published-likelihood-sbottom/` | a public full likelihood (HEPData ins1748602) against preregistered paper values | full CLs scans and bands; a fit without the control region fails |

Contract side: `contracts/validate.py --strict` and `--gate publication`, `contracts/migrate_statistical_result.py`, and
`tools/run_required_backends.py` (a required backend missing fails, never skips).

Publication-gate rules of contracts 2.6.0 (`_stat_hardening`, `_bayesian_hardening` in `contracts/validate.py`; the
gate always applies them, the validator natively from 2.6.0 or with `--strict`). Failed: a `synthetic` or `asimov`
label (`gate.not_observed_data`: a result on synthetic data is never a result on data); toy coverage whose 68.27%
Clopper-Pearson upper end, from round(coverage x n_toys) of n_toys, lies more than 0.01 below nominal; `coverage.cl`
different from `results.cl`; a recorded coverage interval the counts do not allow; a p-value of exactly 0 (record the
bound); a probability-like `results` value (p0, p_value, CLs, CLb, CLs+b, `p_...`) outside [0, 1]; z and p that
disagree by more than 0.01 one-sided (`significance.convention: "two-sided"` uses p/2); global_z above local_z; a
construction and a recognized test statistic that do not belong together (Feldman-Cousins: likelihood ratio or chi2;
CLs: q_mu, q-tilde, the LEP statistic, likelihood ratio, chi2; asymptotic and Wilks: q0, q_mu, q-tilde, likelihood
ratio, chi2; Neyman and Feldman-Cousins do not produce CLs/CLb values); a `model_sha256` that is not 64 hex digits.
Unresolved: fewer than 200 coverage toys; an observed limit without the expected median and both bands; global_z
without global_p; toys (construction, coverage, goodness of fit, significance) without `extension.seeds` or
`coverage.seed`; toy goodness of fit without `n_toys`; Bayesian: an improper prior whose propriety is not
`{argument, ref}`, a parameter of interest without a prior, bulk or tail ESS below 100 per chain, no chain count.

## `toy_ensemble.py`: toy ensembles

`toy_ensemble.py` (a library, and the subcommand `run-model`). A toy study states its ensemble explicitly (no default):
`conditional-fluctuated-aux` (nuisances at the conditional fit, auxiliary measurements redrawn: the profile
construction), `conditional-fixed-aux`, `unconditional-prior` (nuisances drawn from their constraints: a
prior-predictive average, not coverage at a true nuisance) or `plug-in` (nuisances at a given point, as in a
coverage study at a true point). Toy i uses a seed derived from (seed, i), so partitioned tasks merge to the single
run and `merge` refuses duplicates and gaps. Every toy has one outcome (ok, fit_failed, invalid_data, empty_data,
timeout, error); `coverage` keeps C/N, (C+F)/N and C/(N-F) with exact intervals and takes the headline from a
predeclared failure policy; `coverage_gate` passes a point when the one-sided lower bound (Bonferroni over a
grid) is at least nominal - 0.01, fails it when the upper bound is below, and otherwise reports insufficient
precision. Results of different ensembles are never pooled; there are no automatic retries.
`likelihood_limits.shape_toy_generator` and `shape_q_evaluator` connect it to the shape model (every toy refitted).
Benchmarks: `<plugin root>/examples/stats-benchmarks/` (coverage grid of the counting constructions).
Any model-spec/1 model runs coverage directly: `run_model(spec, model, theta, evaluate, aux_obs=None)` takes its toys
from `model.toy_generator(spec.kind, theta, aux_obs)` with the generator stream the model declares (`generator.rng`:
`python-random`, or `numpy-pcg64` = `numpy.random.default_rng(toy_seed(seed, i))`), passes each `Toy(main, aux,
theta_gen)` to `evaluate`, and adds a `model` record (implementation, data hash, stream, theta) that `merge` keeps
and requires equal across tasks. It refuses a model without a generator or the kind, and one whose declared
`ensemble` or `generator.rng` contradicts the request. `run(..., rng_factory=...)` (default `random.Random`) is the
same loop for a hand-written generator. Through the adapters the coverage of the coverage-grid benchmark, of
shape-limit's q-tilde test and of the modulation-series closure is bit-identical to the tools' own runs at the same
seed and `EnsembleSpec`.

`run-model --model FILE [--dataset FILE] --ensemble KIND --seed N --toys N [--theta JSON] [--task-id I --n-tasks K]
[--failure-policy P] [--allow-plugin] [--applicability FILE]` prints task I's toys of a model-spec document (one row
each: index, outcome, `main`, `aux`, `theta_gen`) with the ensemble and model records; `--toys` 1 to 100000,
`--theta` a JSON object by name (default: the init column). Its applicability conditions (contract
`toy_ensemble.json`, [applicability](applicability.md)) are evaluated on every `run_model` call, Python or CLI:
`generator-provides-kind`, `declared-ensemble-matches`, `generator-rng-matches` (reject: the refusals above),
`theta-inside-domain` (reject: theta finite, inside the bounds, finite -ln L), `toy-failure-rate` (warn above 0.01 failed, [Proposal]) and the shared `ensemble-consistency` on the first 50 toys'
`Toy` records (wrong generation scheme: `failed`, exit 1; fewer than two toys, or `unconditional-prior` without a
visible generation point or constrained nuisance: not checked). The result carries `assumption_ledger`; `merge`
keeps each item's worst outcome across tasks (so `ensemble-consistency` is not checked when any task has fewer than
two toys: size partitions accordingly), and recomputes `toy-failure-rate` from the merged counts.

## Broken power law

`broken_power_law.py` (helper, no CLI) is the plugin's one parametrization, used by
`covariance_fit.py` here and by hep-measurement `cr_spectrum_powerlaw_fit.py`, which give identical model values
(`tests/core/test_stats_broken_power_law.py`). Parameters `[ln A, gamma1, gamma2, ln x_b]`;
`ln F = ln A - gamma1 (u - h) - gamma2 h`, `u = ln(x / x_b)`, with `h = max(u, 0)` for a sharp break and
`h = s ln((1 + e^(u/s)) / 2)` for a smooth one: `F = A (x/x_b)^-gamma1` below and `A (x/x_b)^-gamma2` above a
sharp break, `F = A (x/x_b)^-gamma1 [(1 + (x/x_b)^(1/s)) / 2]^(-(gamma2 - gamma1) s)` for a smooth one. Indices
are positive for a falling spectrum; `A = F(x_b)` in both forms (without the 1/2, A would be
`F(x_b) 2^((gamma2 - gamma1) s)`); s is the transition width in ln x, and s -> 0 gives the sharp form with the
same parameters. x is the caller's abscissa (energy, energy per nucleon or rigidity) and x_b is in its units; a
form written as `[1 + (x/x_b)^(Delta gamma / s)]^s` uses another s and another normalization: convert before
comparing. The two tools minimize different objectives (chi2 in ln F with the linearized covariance; chi2 in F
with the full covariance), so on the same points their fits agree to a fraction of sigma (0.17 sigma at most on
40 seeded toys), and exactly on Asimov points. A sharp break makes the chi2 kinked in ln x_b: start
`covariance_fit.py fit` from a profiled break (the hep-measurement fit or `break-scan`), not from a guess.

## Fits on a grid of predictions (`tabulated-grid`)

`covariance_fit.py fit` with `"model": "tabulated-grid"` fits parameters that a prediction code tabulates on a grid
(for example D0 and L of a diffusion model, or a slab model's escape grammage) to one measurement, without running
user code. Grid representation (no schema change): **one `prediction` artifact per grid node**, with
`"representation": "grid"`, the node in `parameter_point` and the observable's bins in `values`; a single artifact
cannot carry the parameter axes. A grid over (D0, L):

```json
{"model": "tabulated-grid",
 "measurement": "ratio-data.json",
 "predictions": ["pred-D0_1.0-L_2.0.json", "pred-D0_1.0-L_4.0.json", "..."],
 "grid": {"parameters": [{"name": "D0", "scale": "log"}, {"name": "L", "scale": "log"}]},
 "theory_spec": "theory-spec.json",
 "combinations": ["D0/L"],
 "multiplicative": {"relative_cov": [[0.0025, "..."]], "mode": "nuisance"},
 "model_set": {"alternative_key": "xs_set",
               "prescription": {"kind": "min-max", "owner": "hep-theory", "justification": "..."}},
 "gate_plan": {"measurement_conditions": {"phi": 0.5}}}
```

Each node's `parameter_point` holds `D0` and `L` (numbers; `scale: "log"` interpolates and fits in ln D0, ln L, which
makes a D0/L degeneracy a straight line; use the same log spacing on both axes), the alternative key when cross-section
sets are model alternatives, and any fixed parameter, which must then appear in `gate_plan.measurement_conditions`.
The nodes must form the full rectilinear grid, at least two per axis. Paths are relative to the input file.

- **Gate first.** Every prediction goes through `contracts/comparison/gate.py` `check()` against the measurement
  (a `dataset-record` with data); one that is not comparable, or a fit without a measurement, is refused (exit 1).
  The grid parameters are what is fitted, so they are passed to the gate as conditions equal to the node's values.
- **Data covariance** from the measurement's uncertainty components (`uncorrelated`, `fully-correlated`,
  `covariance` with `covariance_ref`, a JSON `{"matrix"}`); a component with correlation `unknown`, an unreadable
  ref, or no covariance at all is listed under `missing` with `"status": "incomplete"`, exit 3. No diagonal matrix
  is assumed.
- **Cross sections:** a common normalization as a constrained nuisance (`multiplicative`, mode `nuisance`, the form
  recommended for a common normalization in `combinations.md`), and/or alternative sets fitted one by one, with `model_set()` and
  `envelope()` (min-max, a hep-theory prescription, never Gaussian) over the fitted parameters and combinations.
  `cross_section_uncertainty.mode` records `none`, `nuisance`, `model-set` or `nuisance+model-set`.
- **Kinks:** the interpolated chi2 has kinks at the nodes; the fit searches on from cell to cell and warns when the best
  fit is on a node, where the errors use the slope of the parabola through that node and the next on each side.
- **No extrapolation:** interpolation is multilinear in the fit coordinates; a start or an evaluation outside the
  grid, or a best fit on an edge with chi2 still falling outward, is refused (exit 1).
- **Degenerate directions:** the Fisher matrix J^T C^-1 J (J over one grid cell; the nuisance profiled) is
  diagonalized; a direction whose 1-sigma half-width exceeds half the grid chord along it is reported with its
  eigenvector and the condition number, and compared with the theory spec's `degenerate_directions` (`"D0/L"`
  predicts the flat direction (1, 1) in (ln D0, ln L)); a mismatch is a warning. Parameters along a flat direction
  get no error; `combinations` such as `D0/L` get a value and `sigma_ln` when they are orthogonal to it. The best
  fit along a flat direction is not a measurement.

Measured on synthetic grids (`tests/skills/hep_statistics/test_grid_fit.py`): Asimov recovery within 0.1 sigma;
200 toys give pulls with mean within 4 standard errors of 0 and width within 0.15 of 1; a ratio that depends on L/D0
only gives one flat direction along (1, 1)/sqrt(2), matched to `D0/L`, with D0/L recovered within 2%. Not validated:
grids from a real propagation code, more than a few parameters (the start scans every node), and interval coverage
along a near-flat direction.

## Propagation fits through a provider (`propagation_fit.py`)

`skills/hep-statistics/scripts/propagation_fit.py fit` fits transport parameters to several datasets at once with
predictions from a `cr-provider/1` provider (core/provider: only an entrypoint in the registry the caller passes in
runs, as a subprocess, with a cache). Use it instead of `tabulated-grid` when the parameters are more than two or
three, or when the provider gives cross-section components; the grid path stays for 2-3 grid parameters and never
takes provider output.

```bash
python3 tools/provider_registry.py --write "$WORK/registry.json"
python3 skills/hep-statistics/scripts/propagation_fit.py fit --input config.json \
    --provider-registry "$WORK/registry.json" --cache-dir "$WORK/cache" --out "$WORK/fit" --max-evaluations 2000
```

```json
{"provider": {"id": "<provider id>", "version": "<version>"},
 "datasets": [{"name": "set-a", "measurement": "set-a.json", "observable": "B/C"}],
 "parameters": {"D0_cm2_s": {"start": 2.5e28, "scale": "log"}, "delta": {"start": 0.45}},
 "fixed": {"R0_gv": 1.0}, "nuisances": [{"name": "xs-C-B", "kind": "production-norm", "channel": "C->B",
                                         "prior_sigma": 0.1}],
 "families": [{"name": "diffusion", "free": ["D0_cm2_s", "delta"], "fixed": {"L_kpc": 4.0}}],
 "intervals": ["delta"],
 "toys": {"family": "diffusion", "n": 1000, "seed": 1, "truth": {"D0_cm2_s": 3e28, "delta": 0.5},
          "test": ["D0_cm2_s", "delta", "flattest"]},
 "family_toys": {"n": 200, "seed": 2, "alpha": 0.05}, "posterior": {"family": "diffusion", "steps": 20000}}
```

- **Datasets** are `dataset-record` artifacts; the covariance comes from their uncertainty components as in
  `tabulated-grid` (missing: exit 3, `incomplete`). The provider's prediction at the start is gated first (the
  parameters sent to the provider are passed as conditions; any other `parameter_point` key, such as a cross-section
  set, must be stated in `gate_plan.measurement_conditions`); its
  `bin_semantics` and binning conventions must be the data's: a bin-averaged ratio is never fitted to data declared
  as a ratio of bin integrals (refused, exit 1). Datasets with a `period` need `phi_<period>_gv` applied per isotope
  (P4 of the propagation plan). The fit-side isotopic path is implemented (cr-flux-fits G1, `modulation.by` `fit`):
  a provider that serves the want item `isotopic-lis` returns its unmodulated isotopic LIS and the fit modulates each
  isotope through the modulation model tool contract before forming ratios. A provider that returns only ratios is
  refused (`modulation-needs-isotopic-lis`), unless its declaration carries a
  `modulation` block listing `phi_<period>_gv` (contracts 3.15.0: model `force-field`, the implementation, and a
  passing result of the conformance gate `tools/provider_registry.py --conformance`, which compares the provider's
  modulated output with the plugin's force-field tool applied to its own isotopic LIS within at most 1e-3). The
  declaration decides, not a `phi` in the domain; the result's `modulation` records `by: provider` with the declared
  model and implementation. A top-of-atmosphere prediction for a dataset the fit did not ask the provider to modulate
  is refused (`double-modulation`): the fit never applies a second force field.
- **Model:** the prediction is the sum of the provider's components, each times at most one multiplier: a
  production norm (prior ~10%) or a parent abundance (free or with a prior). They enter linearly and are profiled
  exactly. Inelastic changes and production slopes need a provider parameter or energy-basis components and are
  refused otherwise. Everything stays inside the provider domain; a start or truth outside it is refused
  (`out-of-domain`).
- **Families** are declared, never inferred. One whose parameters the provider lacks (for example BIG or SLIM with
  `V_A_kms`, `R_break_gv` for a closed form without them) is listed under `families_not_expressible` with the names.
- **Convergence:** `fit_diagnostics.newton_fit` verdict in offsets from the best fit
  (`fit_diagnostics.bounded_verdict`; with `optimizer.noise` and `optimizer.coordinates`, the noise-aware verdicts of
  `fit_diagnostics.py`); a coordinate on a domain bound gets `boundary_kkt`; an exactly flat direction (Fisher eigenvalue below 1e-8 of the largest) is held, and its
  parameters get no error. At most 5 restarts (`restart-cap`; an unconverged fit without restarts has
  `not-converged`, and a run with no converged fit writes no `statistical-result.json`). With
  `optimizer.polish_steps`, a polished point with a higher -ln L than the optimizer's is discarded and the optimizer's
  point is judged.
- **Noise-aware convergence** (opt-in, for a provider with numerical noise such as USINE's 6-digit tables):
  `"optimizer": {"noise": {"mode": "measure", "max_evaluations": 40}}` or `{"mode": "declared", "sigma_m2lnl": s}`.
  The noise floor of -2 ln L at the best fit is measured as the residual scatter of a quadratic fitted to -ln L at 5
  points spaced 0.02 conditional sigma along each interior coordinate (4 evaluations per coordinate), the verdict's,
  Fisher matrix's and later restarts' difference steps become h_i = a / sqrt(F_ii) with a = clip(2 sqrt(sigma_f V),
  0.1, 1) (sigma_f = sigma_noise / 2, V the sum of the variance inflation factors), and the fit converges when
  EDM <= max(1e-5, 0.5 sigma_noise), the other conditions unchanged. The fit records `noise` and the verdict's
  `edm_threshold`. Without `optimizer.noise` the verdict is the 1e-5 one, unchanged. Rule and justification:
  `VALIDATION.md` section CRPROP-K1.
- **Degeneracies:** the Fisher screen and profile scans of `degeneracy.py` in object form; with `theory_spec` (a base
  theory-spec) and `--out`, a `theory-spec.json` carrying only the profile-scan entries (with `valid_range`) is written
  and validated, next to `statistical-result.json`.
- **Toys, family calibration, posterior** run on a response model (tensor Chebyshev interpolation of the components
  on a box of +-5 sigma, built from provider evaluations and refused unless its error at random provider points is
  below 0.02 of the data sigma; the error is added to the covariance). Coverage: profile delta chi2 <= 1 at the truth;
  a bound uses the toys' 68.27% quantile; tolerance z_m sqrt(p(1-p)/n) with Bonferroni over m quantities.
  More than 2% failed toys stop the study. Families: delta chi2 to the best family, its p-value from toys generated
  at that family's fit (no Wilks). Posterior: random-walk Metropolis, at most 2e5 steps per chain, `bayes_diagnostics`;
  no interval when R-hat > 1.01 or ESS < 400 (`unvalidated`).
- **A parameter that enters only through its square** (B/C depends on `V_A_kms` through V_A^2): declare
  `"parameters": {"V_A_kms": {"start": 60, "step": 0.3, "enters_squared": true}}` (linear axis, provider domain from
  0). Near p = 0 the Jacobian column in p vanishes, so toy fits creep towards the bound until the evaluation cap
  (`restart-cap`) or take a long step out of an emulator's domain. A toy or family-calibration fit that fails in p
  (not converged, or its first attempt refused as out of domain) spends its remaining restarts in w = p^2 on
  [0, max^2], from the failed point, with difference step h x max; the verdict is unchanged (EDM <= 1e-5,
  `boundary_kkt` at w = 0). Fits that converge in p, the main fits, profile intervals and the posterior are unchanged;
  toy rows record `square_retry`. Diagnosis and justification: `VALIDATION.md` section CRPROP-L1.
- **Covariance alternatives** (`covariance_alternatives`: a `build_covariance.py` source model with `lengths`) are
  fitted one by one and reported side by side, never combined.
- **Emulator error** (hep-statistics DOM-4): an emulator served as a provider is not exact. `"emulator_error":
  {"from": "provider"}` adds the numerical uncertainty components of the provider's prediction at the start point
  (the `emulator` provider's principal components, fully correlated, and its dropped part, uncorrelated) to each
  dataset covariance, then reads them again at the best fit: if the added sigma moved by more than 10% in any bin,
  the covariance is rebuilt there and every family is fitted once more (`emulator_error.best_fit_check` records both
  readings and the change; a warning if it still moves after that one refit); `{"from": "accuracy-bound", "fraction": 0.1}` adds fraction x the data sigma per bin,
  uncorrelated: an approximation that uses a maximum bound as an uncorrelated 1-sigma error. For `emulator-pbar` the
  0.1 bounds only the background part; its dark-matter part is bounded by 5% relative, and an observable with
  sigma_data null (the pbar flux) is not judged, so neither is covered. `{"from": "datasets"}` records that the dataset covariance
  already holds it. That covariance serves every fit, interval, toy and posterior and is added again to every
  covariance alternative; `emulator_error` in the result and in `statistical-result.json` (`extension.emulator_error`)
  gives the added sigma per bin and its warnings (`entered` is true only when the fit added the error; `state`:
  `added`, `stated-by-caller`, `pending`). Since 0.82.0 an `emulator` or `emulator-pbar` fit without the key is
  refused before the provider starts (exit 1, `emulator-error-undeclared`; the message names the provider's sources):
  declare `{"from": "datasets"}` when the dataset covariance already holds the error. Other providers need no key.
  `provider` with a provider
  that returns no numerical component is refused (`emulator-error-missing`), a component or fraction the engine
  cannot use with `emulator-error-invalid`. The helpers are `core/simulator_inference/engine.py` `prediction_error_covariance` and
  `accuracy_bound_covariance` (the simulator-inference engine, R3).
- **Global propagation fits stay outside v1** (DOM-4): the reproduction tolerance D9 (`VALIDATION.md` CRPROP-F1:
  delta and K10 inside the windows at a converged fit, for BIG, SLIM and QUAINT) is NOT MET as written: under the
  cr-flux-fits F1C default BIG and SLIM meet it and QUAINT-Vc0 does not converge (`VALIDATION.md` CRFLUX-F1C,
  F1C-R18). A non-converged family is `failed` and is not a result. `VALIDATION.md` section HEPSTATS-DOM4-D9
  records the verdict per family.
- **Engine closure** (hep-statistics R3b): `"engine_closure": {"family", "truth", "boundary", "level", "seed",
  "max_iterations"}` runs
  the closure test G8 of one family through the simulator-inference engine
  (`core/simulator_inference/engine.py` `closure_study`; `core/simcal/engine.py` is its alias): an interior point at the
  truth (moved 2 sigma inside the domain if needed) and a boundary point 0.5 sigma inside the lower domain bound of
  `boundary`, sigma the Fisher sigma at the truth; per point a response model, N_c pseudo-data sets (N_c from
  `core/simulator_inference/closure.py`: 93 at level `standard`, 483 at `full` for two parameters) fitted from the point, profile
  intervals at 68% and 95%; Holm over the bias and the undercoverage, alpha 0.05. G8 failed or incomplete makes the run
  `failed` (`closure-failed`); `engine_closure` in the result holds the decision, the count of replaced (non-converged)
  pseudo-data sets per reason (`not_converged_reasons`), and `statistical-result.json` its seed and outcome
  (`extension.seeds.engine_closure`, `extension.engine_closure`). Scope: the response model is centred on each
  injection point and every fit starts there, so G8 tests the engine's closure path (estimator and profile intervals
  on the response model), not the start values, restarts or best-fit-centred response box of a production fit; with a
  fine response model (5 nodes, error about 1e-5 data sigma in the R3b study) the emulator-error component is
  negligible, and a coarse one enters the covariance and lowers the chi2 (tested).

Measured with the closed-form B/C provider on SYNTHETIC data (`examples/propagation-fit/run.py`, criteria in
`VALIDATION.md` section CRPROP-C2): Asimov recovery within 0.1 sigma, also at a domain bound (one-sided width);
1000 toys cover `D0_cm2_s`, `delta` and the nearly flat (ln D0, C->B norm) direction within the Bonferroni band;
an exact D0/L degeneracy found by the screen and by a profile scan over L. Not validated: real data, a provider
with isotopic fluxes (modulation), more than three transport coordinates in a response model.


## Conventions in detail

- **Fit verdicts** (`fit_diagnostics.py`, helper, no CLI). The damped Newton fits of `shape-limit`, `shape-gof` and
  `contour` return a verdict: `converged` only with a finite NLL, a positive-definite Hessian and EDM = g^T H^-1 g / 2
  at most 1e-5 (stricter than iminuit's default: see the EDM threshold below); otherwise `failed` with reasons
  (`invalid_domain`, `hessian_not_positive_definite`, `gradient_not_small`, `max_iterations`, `line_search_stalled`). A best fit on the
  boundary `mu = 0` is checked by the KKT condition (the profile rises into `mu > 0`), not by an interior Hessian. A
  conditional NLL below the global one by more than 1e-4 triggers a global refit from the conditional point and, if
  it remains, a recorded failure, never a silently clipped `q`. Results carry `fit_diagnostics` (fits, failures and
  reasons for the observed data and for toys) and `status`: `failed` (exit 1) when a fit on the data failed,
  `incomplete` (exit 3) when only toy fits failed; failed toys are counted, never dropped, and toy p-values then
  carry the range `[k/N, (k+F)/N]`.
- **Certified fits** (`scaled_fit.py`, helper, no CLI; `fit_diagnostics.resolved_fit`). The fits of `intervals.py`, of the
  tools built on it and of the built-in toys accept an end only when the Hessian, measured again along its own principal axes
  in steps of a fraction of one standard deviation, is the unit matrix within 0.1 and EDM is at most 1e-9. The verdict
  does not depend on the units of the parameters. Any other fit is repeated by a search in those axes, within the bounds;
  without a certificate it fails (`no_certificate`) for every subcommand. A minimum on a bound is accepted only when no
  step away from the bound, on any scale, lowers -ln L.
- **Other minima** (`minima.py`, helper, no CLI). Cheap descents from displaced nuisances look for other minima of -ln L
  of the data and of the Asimov data set of an expected limit. `intervals.py`, `shape-limit`, `shape-significance`,
  `shape-gof`, `contour`, `syst_templates.py`, `uncertainty_breakdown.py` and `multi_era_fit.py` use the same search and
  the same warnings, and so do the toys, except those of `shape-limit` and `shape-significance`. The starts are given with the `profile` subcommand.
  They only choose starts: each printed number comes from a certified fit from the lowest end, and a refused start that
  ended lower refuses the fit (`refused_start_is_lower`).
- **Numerical guards** (`fit_diagnostics.py`, hep-statistics R7a). Hessian rules: the free-parameter Hessian is
  classified on its unit-diagonal form, so parameter units do not matter: a negative eigenvalue (a saddle, or not yet
  at the minimum) adds the reason `hessian_negative_eigenvalue`, a zero one (within three times the noise of the
  finite differences, measured from the estimates at steps h and 2h and floored at the rounding of one evaluation: a
  flat direction) `hessian_singular`, both beside `hessian_not_positive_definite`; a fit that converges with a
  condition number above 1e6, or a near-zero eigenvalue the factorization still accepts (also a parameter whose
  curvature the step cannot resolve), carries the warning `hessian_ill_conditioned` (counted under `warnings` in
  `fit_diagnostics`): use profile intervals there, not Hessian errors. Boundary minima (`boundary_minimum`, one or
  several bounds): after the first-order KKT sign test, weakly active bounds (outward derivative within the EDM
  tolerance of zero) need the Hessian over them and the free parameters (one-sided differences from the allowed side)
  positive on every feasible direction (positive definite, or a copositive Schur complement; above 12 weakly active
  bounds not decided, sent to the profile scan); strictly active ones need the free-parameter Hessian positive
  definite; checking the blocks separately, or the bounds one at a time, is not enough. `shape-limit`, `shape-gof` and
  `contour` at `mu = 0`, and `covariance_fit.py` at its active bounds (jointly), use it (failure reasons
  `boundary_second_order_violated`, `boundary_hessian_singular`; event `boundary_weakly_active`). Multistart
  (`multistart`, `start_points`, `n_starts` = max(2d, 16)): the standard-library form of simcal's section 7.4 starts,
  basins separated by an NLL barrier of 0.05 on the segment between endpoints, ties within 0.005 broken in the
  lexicographic order of x, flags `multimodal` and `tie`. Identifiability (`profile_scan`): a parameter whose profile
  (converged points only, measured from its minimum) rises by less than 0.5 over its declared range is not identified:
  no point estimate, the scan is the result, and a statistical-result carries `identified: false` with
  `identifiability.method` (contracts 3.31.0). Caps that are not overridable go through `_caps.refuse` with their kind
  (`numerical-accuracy`, `partitioning`).
- **Noise-aware verdicts** (`fit_diagnostics.py`, hep-statistics R7c; moved unchanged from `propagation_fit.py`, whose
  `optimizer.noise` and F1C campaign verdict now call them, with the same output). For an objective whose evaluations
  carry numerical noise (a simulator, or a provider printing rounded tables) the 1e-5 EDM rule cannot hold even at
  the true minimum. `noise_floor` measures the noise of one -2 ln L evaluation (residual scatter of a quadratic at 5
  points per coordinate, 0.02 conditional sigma apart; it assumes white noise, independent from point to point),
  `noise_steps` sizes the difference steps from it, `noise_edm_threshold` gives max(1e-5, 0.5 sigma), never less
  than 1e-5; `bounded_verdict` judges a point with those steps and that threshold (KKT at the bounds), and
  `iterated_verdict` iterates the stencil verdict in whitened or axis coordinates with damped Newton trials between
  stencils and an optional quadratic `response_surface` (or `response_surface_truncated`, inside the domain). An
  engine that does not ask for them keeps the 1e-5 rule. Correlated (random-walk) noise, such as the step noise of a
  histogram template, is not what `noise_floor` measures: hep-detector's `momentum_scale_fit.py cosmics` checks it on
  chi2 itself (`chi2_roughness`).
- **Toy tails** (`tail_estimation.py`, helper, no CLI). A toy p-value is k exceedances of N toys. Outputs carry
  `toy_tail`: k, N, the estimate k/N (None at k = 0), the Clopper-Pearson interval at 68.27%, and at k = 0 a one-sided
  95% upper bound `1 - 0.05^(1/N)` (0.0295 for N = 100); the legacy `p_value_toys` and binomial-error fields are None
  where they would claim p = 0 or an error of 0. Exact Poisson tails stay in log space (`log_p_value_exact_poisson`).
- **EDM threshold.** The fit verdict's EDM limit of 1e-5 is stricter than iminuit's default: Migrad stops at
  EDM < 0.002 x tol x errordef, with tol 0.1, that is 1e-4 for a negative log-likelihood with errordef 0.5; the
  threshold depends on the tolerance (iminuit reference documentation).
- **Poisson domain.** A negative or non-finite Poisson mean is outside every likelihood here (NLL = +inf); a mean of
  0 is allowed only for an empty bin. A shape template that interpolates below zero is therefore excluded by the fit
  instead of being read as an empty bin.
- **Toy ensembles** (`toy_ensemble.py`, library and `run-model`): every toy study states its ensemble, counts every toy's outcome and never pools ensembles ([details](#toy_ensemblepy-toy-ensembles)).
- **Broken power law** (`broken_power_law.py`, helper, no CLI): one parametrization for `covariance_fit.py` and hep-measurement `cr_spectrum_powerlaw_fit.py` ([conventions](#broken-power-law)).
- **Change points** (`change_point.py`, helper, no CLI): weighted trends, binary segmentation, CUSUM and toy-calibrated thresholds for a declared false-alarm rate; used by hep-detector `stability_monitor.py`.
- **Simulation studies** (`distributions.py`, `batch_means.py`, `decisions.py`, helpers, no CLI): t and F quantiles; batch means over K blocks (exact intervals at low counts, quantiles, block-mode MPV); the equivalence gate and the detection limit. Only study-layer gates of Geant4 studies; verdicts belong to `contracts/design.py`.
- **Covariance and correlation matrices** go through one strict Cholesky (`_linalg.py`, private, no CLI) on the matrix scaled to a unit diagonal, so units never change the verdict. A pivot below -1e-10 is an error naming the matrix; a fit refuses a singular matrix; toy sampling accepts a semi-definite one, recording the shift in `regularization`. Nothing is repaired silently.

## Caps

Each module refuses inputs beyond its own range (exit 2); the ranges differ by subcommand (the [guide](core-stats-guide.md#common-conventions) states the rule). This table is checked against the code by `test_core_stats_guide.py` (`CapsTable`):

| Where | Cap | Beyond it |
|---|---|---|
| every Poisson routine (`_poisson.py` `MAX_MEAN`) | mean <= 1e5 | asymptotic or Gaussian treatment, labeled as such |
| `poisson_diagnostics.py fc-interval` (`FC_MAX_TOTAL_MEAN`) | total mean <= 500 | `cls-limit`, or `likelihood_limits.py profile-fc` |
| `likelihood_limits.py` single-bin subcommands (`_inputs1`: profile-*, neyman-*) | b <= 200, sigma_b <= 100 | the pyhf adapter, or the asymptotic formulas labeled as such |
| `likelihood_limits.py multibin-limit` | bins <= 50 (o), bin b <= 200, total n <= 400 (o), mc_stat <= 100 | the pyhf adapter |
| `likelihood_limits.py shape-limit` with toys, `shape-gof`, `contour` (`SHAPE_TOY_CAPS`) | bins <= 40 (o), bin b <= 200, total n <= 400 (o), mc_stat <= 100, nuisances <= 8 (o) | `shape-limit` without toys, or the pyhf adapter |
| `likelihood_limits.py shape-limit` without toys (`SHAPE_ASYMPTOTIC_CAPS`) | bins <= 100 (o), bin b <= 1e4, total n <= 1000000 (o), nuisances <= 8 (o) | the pyhf adapter |
| `likelihood_limits.py` toy counts | toys 100 to 100000 | partition the toys (hep-computing) and merge |
| `statistical_toys.py` toy counts (`MAX_TOYS`) | toys <= 200000 | partition the toys and merge |
| `statistical_toys.py ratio-cov` | numerator, denominator <= 1e5 | `ratio-cov-analytic`, or `ratio-measured` (measured covariance, denominator <= 1e12) |
| `statistical_toys.py ratio-cov-analytic` (`ANALYTIC_MIN_COUNTS`, `ANALYTIC_MAX_COUNTS`) | counts 1e4 to 1e12 | below: `ratio-cov` (toys) |
| `statistical_toys.py unfold-scan` | reco and truth bins <= 60 (o) | a dedicated unfolding framework |
| `unfolding_diagnostics.py` response-stat, outer-coverage, response-covariance | mc_events <= 1e5 | the analytic response covariance by hand, labeled |
| `unfolding_diagnostics.py` response-covariance, response-measured | response cells <= 400 | rebin, or a dedicated framework |
| `unfolding_diagnostics.py response-stat` with `tsvd` | truth bins <= 20 (o) | `tikhonov`, or a dedicated framework |
| `unfolding_diagnostics.py` Jacobian diagnostics (response-covariance, response-measured) with `tsvd` | bins <= 15 (o) | `tikhonov` |
| `unfolding_diagnostics.py dagostini-unfold` (`UNFOLD_MAX_COUNTS`, `UNFOLD_MAX_MC_EVENTS`) | data <= 1e9, mc_events <= 1e12 | a dedicated framework |
| `template_fit.py` (`MAX_TEMPLATES`, `MAX_BINS`) | templates <= 6 (o), bins <= 60 (o), nuisances <= 8 (o) | the pyhf adapter |
| `resample.py` (`MAX_RESAMPLES`, `MAX_DRAWS`) | resamples 100 to 100000, resamples x sample size <= 5e7 (o) | partition the resamples and merge; more draws only with the override |
| `model_comparison.py` (skill script; `MIN_TOYS`, `MAX_TOYS`, `MAX_SCAN`, `MAX_BOUNDARY`) | toys 99 to 1000000, scan grid <= 10000 points, boundary parameters <= 10 for the chi-bar-square weights | partition the toys and merge; above 10 boundary parameters the run routes to `lrt-toys` |
| `nonparametric_background.py` (skill script; `MAX_BINS`, `MAX_MASSES`, `MAX_EVENTS`, `MAX_RESAMPLES`, `MAX_MC_TOYS`) | bins <= 400 (o), scan masses <= 200 (o), kde events <= 200000 (o), kde resamples 49 to 5000, template toys <= 10000 | larger inputs only with the override; partition resamples and toys |
| `background_functions.py` (skill script; `MAX_BINS`, `MAX_MASSES`, `MAX_CANDIDATES`, `MAX_TOYS`, `MAX_MC_TOYS`, `MAX_COVERAGE_TOYS`) | bins <= 400 (o), scan masses <= 200 (o), candidate functions <= 12 (o), order toys 99 to 100000, template toys <= 10000, coverage toys 50 to 5000 per candidate | larger inputs only with the override; partition the toys |
| `two_sample.py` (skill script; `MAX_RESAMPLES`, `MAX_PAIRWISE`, `MAX_POOLED`) | resamples 99 to 100000, pooled events <= 5000 for energy, mmd, knn (o), <= 100000 for ad, ks and goodness of fit (o); centered bootstrap smallest effective sample size >= 100 (o) | partition the resamples and merge; larger samples only with the override |
| `intervals.py` (`MAX_TOYS`, `MAX_GRID`, `MAX_TOY_FITS`, `EXACT_MAX_MEAN`) | toys <= 100000 per hypothesis and grid value, grid values <= 2001, toy evaluations <= 4e6, exact single-count total mean <= 500 | partition the toys and merge; toys beyond the exact range |

(o): overridable with `--allow-outside-validated-range` (`_caps.py`): the run goes ahead, lists each cap exceeded and is labeled `outside-validated-range`, which the publication gate refuses without a validation record. The other caps protect numerical accuracy or are handled by partitioning; a toy loop estimated above 10 s prints the estimate to stderr first.

## Not implemented

Weights that vary within a bin in the toy MC; non-Gaussian or correlated priors in the template fit; a Berger-Boos construction for several nuisances or for the multi-bin or shape model; bin-to-bin correlated shape nuisances; correlated gamma nuisances; Poisson-exact cross-validation for the linear estimators and K-fold variants; forward-folding priors learned from data or with free hyperparameters; efficiency uncertainties that depend on the unfolded spectrum; a measured covariance of anything other than the response cells. Each would be a framework, not a diagnostic. Post-fit impacts, look-elsewhere corrections, expected sensitivity, goodness of fit and Bayesian convergence live outside `core/stats` (the [guide](core-stats-guide.md): reference index; [skill scripts](skill-scripts.md)).

## Inference scripts outside hep-statistics

Read `--help` first. `cr_spectrum_powerlaw_fit.py` fits a single or
continuous broken power law in log flux (a full covariance, linearized); a free break is calibrated here
(`break-scan`, `global_significance.py`). `particle_ratio_with_uncertainty.py` gives a ratio or fraction of two yields by the
delta method with one optional correlation coefficient: with correlated points or bin-to-bin correlated
systematics use `covariance_fit.py fit` or
`statistical_toys.py ratio-cov` / `ratio-measured` here, and at low counts an exact construction
(`pcl_efficiency_ratio.py ratio`, Fieller or Clopper-Pearson). Two different "counting references":
`skills/hep-measurement/scripts/counting_reference.py` is a flat-prior Bayesian upper bound with an exactly known
background (not CLs, no nuisances); the frequentist counting constructions are `core/stats/poisson_diagnostics.py`
(and `likelihood_limits.py` with an uncertain background). pyhf and Combine starting points: `adapters/pyhf-combine/assets/` (with `pyhf_nuisance_diagnostics.py` for pulls, constraints and impacts); unbinned fits: `adapters/unbinned-fit/assets/unbinned_fit.py`.

## Failure modes

- Quoting the classical limit when it is zero or negative; reading a Feldman-Cousins lower bound of 0 as a failure or
  as evidence for zero signal; quoting a CLs limit without its expected band, or as an exact-coverage confidence
  interval or a Bayesian bound.
- Quoting an asymptotic limit or significance at small counts without the toy calibration; a boundary significance
  from naive Wilks; reporting a profile limit as CLs.
- Treating a profile-construction interval or limit as having guaranteed coverage, or the finite-grid `neyman-limit` as
  a proof of coverage; reading one coverage number as proof of coverage; omitting the seed.
- Using an exact interval for a count whose background is uncertain, as if it were known; reporting a marginalized
  result without varying `sigma_b`; choosing a Gaussian, log-normal or gamma constraint by convenience.
- Ignoring finite MC statistics in a response or template; quoting a naive-fit error when `bb-fit` shows it inflated;
  using independent response cells for a high-efficiency column; ignoring an efficiency systematic that scales whole
  columns.
- Choosing a regularization or iteration count from a scan that used the same truth as its prior; picking one
  criterion without a toy comparison; ignoring a strongly negative adjacent-bin correlation; letting a fitted index
  depend on the regularization without `fold-compare`; quoting a Laplace error of a penalized fit without toys;
  treating a pull width near 1 on one truth as validation on another; comparing forward-fold priors by their ranking
  on one truth.
- Using a diagonal-only covariance for a ratio or fit whose bins share systematics; assuming a ratio cancels a
  systematic without a stated correlation.
- Feeding a `failed` template fit into an inference, or applying a script outside its stated range (means above 1e5,
  or 500 for `fc-interval`; more than 60 bins, more than 6 templates or 8 nuisances) without a validated
  approximation.

## `model_spec.py`: model specification

`model_spec.py` (a library, and the subcommand `check`; standard library) binds a model-spec/1 document, the next version of the model card
`contracts/schemas/statistical_model.json` (contracts 3.33.0), to an executable model: `from_document(doc, *,
allow_plugin=False, base_dir=None, dataset=None)` or, for a model given only as a callable, `from_callable(nll,
parameters, *, generator=None, kinds=(), properties=None, constants=None, dataset=None)` (opaque mode). Validate the document first with `contracts.validate` (`check_model_form`,
`check_model_spec`; inside a statistical-result `validate_artifact` does it). Two forms: the card form (channels,
samples, constraints, poi, ensemble, as before) and the spec form (`"schema": "model-spec/1"`: a `parameters` table
and an `nll` block, for chi2 fits to points, unbinned fits and user NLLs).

- `nll(theta)` is -ln L in float64 (not -2 ln L), +inf outside the bounds or the domain (a NaN parameter included),
  never NaN or -inf (such a value raises `ModelEvaluationError`); the dropped constant terms are declared in `nll.constants` and `nll.dropped_terms`.
  `magnitude(theta)` is the M of the agreement tolerance 1e-8 + 1e-12 M (sum of the term magnitudes).
- `toy_generator(kind, theta, aux_obs)` returns `generate(rng, index)` for `toy_ensemble.run`; each toy is a
  `Toy(main, aux, theta_gen)`. `generator.provides: false` removes the generator and `generator.kinds` narrows the
  kinds (a declared kind the implementation cannot generate is refused). `data_sha256()` hashes the data blocks
  (model-data/1, little-endian float64; the bytes, so -0.0 and 0.0 hash differently, 3 and 3.0 alike).
- `ledger_items()` lists, in the assumption-ledger format (`source: model-spec`, `result: not-checked`,
  `action: none`), the checks the model cannot support: analytic gradient, undeclared properties, missing generator
  and undeclared constants are optional; a missing data hash is not.
- Builtins (`nll.implementation.kind: builtin`): `binned-poisson` (card form; code4 normalization factors with
  standard Gaussian constraints, log-normal and Poisson forms; under `unconditional-prior` a Poisson-constrained
  factor is drawn from Gamma(shape tau a, scale 1/tau), tau = 1/width^2, the posterior under the scale prior 1/f,
  mean a; a flat prior would give shape tau a + 1), `binned-poisson-bb` (Barlow-Beeston with the MC counts
  in the data block `mc_counts`) and `gaussian-chi2/<constant|line|broken-power-law>` (data blocks `x`, `y`, `cov`).
  They share no code with the tools, so comparing a tool with its builtin twin checks both.
- Order of the parameter table: free when the names are the implementation's own; each value goes to the parameter of
  its name (`gaussian-chi2` and `covariance-fit`: `c`; `a`, `b` for a + b x; `log_a`, `gamma1`, `gamma2`, `log_xb`;
  `counting-on-off`: `s`, `b`; the names a tool writes into its own documents otherwise; an `eft-quadratic` document
  without `names` in its form is read by position). Under other names the table is
  read by position in that order, since such names cannot be matched. `tail-extrapolation` and plugins are always read by
  position; `unbinned-gauss-exp` and `pyhf-workspace` refuse a table in another order.
- Auxiliary values: give them by the name of the constrained parameter, `--dataset` `{"aux": {"alpha": 0.5, "beta":
  -2.0}}` (`binned-poisson`, `likelihood-limits-shape`, `pyhf-workspace`; also in `nll(theta, dataset)` and
  `toy_generator`). `from_document` accepts a plain list only when its order cannot matter (one value, or equal values)
  or when the document's `constraints` list the parameters in the order the implementation reads (`aux_names`: first
  use in the samples; background, then signal; pyhf's `auxdata_order`); otherwise it is refused.
- Adapters (`kind: adapter`, registered when their module is imported): `likelihood-limits-shape` (integer counts
  only) and `template-fit` (`model_adapters.py` in `core/stats`; for Barlow-Beeston a yield of exactly 0 is +inf,
  since `template_fit`'s likelihood is discontinuous there), `covariance-fit` (`covariance_fit.py`; its model in
  `metadata.provenance.covariance_fit_model`), `tail-extrapolation` (`tail_extrapolation.py`; the control-region
  fit, family in `metadata.provenance.tail_extrapolation_model`, data blocks `edges` and `counts`; a plugin family
  needs `allow_plugin`), `unbinned-gauss-exp` (`adapters/unbinned-fit/assets/unbinned_fit.py`), `pyhf-workspace`
  (`adapters/pyhf-combine/assets/model_card.py`, needs pyhf) and `counting-on-off`
  (`examples/stats-benchmarks/coverage-grid/run.py`, the on/off counting model of its coverage benchmark). A user NLL (`kind: plugin`,
  `path:function`) runs only with `allow_plugin` (`--allow-plugin`).
- Adapters of the PDF and EFT tools (hep-statistics DOM-11): `eft-quadratic` (`eft_quadratic.py` in `core/stats`,
  helper, no CLI, standard library; registered through `model_adapters.py`): the quadratic form of `eft_scan.py`
  (`b`, `I`, `Q`; nu = b + sum c_k I_k + sum_kl c_k c_l Q_kl over ordered pairs, so a cross term counted once is
  split as Q_kl = Q_lk = B_kl / 2) in `metadata.provenance.eft_quadratic`, data block `observed`, one poi per
  coefficient, +inf where any mean is <= 0; `from_morphing_basis` is the `eft_scan_input` of `syst_templates.py morph
  --method quadratic`, `from_truncation_bins` converts hep-theory `eft_truncation.py` inputs (one per bin), and
  `model_spec_document` writes the document. `hessian-profiling` (`hessian_profiling.py`): -ln L(w) = [chi2_new(w) +
  sum_k (tbar_k w_k)^2] / 2, one nuisance per eigenvector, data block `data`, minimum at the tool's w_min; no poi
  and no generator. It is registered only when a Python caller imports `hessian_profiling.py` (not by
  `model_adapters.py`): `model_spec.py check` and `intervals.py` on its document report it as not registered.
  `model_comparison.py` registers the core adapters (`eft-quadratic` included) since DOM-11.
- `check --model FILE [--dataset FILE] [--allow-plugin] [--applicability FILE]` binds the document (validate it
  first) and prints the parameter table, -ln L and its magnitude at the init column, the data hash, the generator
  kinds and stream, and the ledger: the conditions of contract `model_spec.json` (`data-hash-declared`, warn when
  `nll.data_sha256` is absent; `data-hash-matches`, reject; `nll-finite-at-init`, reject), then `ledger_items()`.
  Python: `check_document(doc, dataset=None, allow_plugin=False, base_dir=None, options=None)`.
- Agreement of five tool models with their builtin twins (Delta NLL, MLE, negative controls) is tested in
  `tests/core/test_model_spec_consistency.py`; toy CLs agreement is a separate batch study.
- Generators added for coverage through `toy_ensemble.run_model`: `template-fit` (plug-in; with `mc_counts` the MC
  counts and then the data are redrawn by `template_fit.bb_toy_draw`, the stream of `bb-toys`, so `Toy.main` is
  `{"observed", "mc_counts"}`; without them only the data) and the adapter `modulation-series`
  (`modulation_series_fit.py`, a synthetic closure configuration in
  `metadata.provenance.modulation_series_closure`, built by `closure_model_spec(cfg, base)`: -ln L = chi2 / 2 + b.b / 2
  with C(tau) scaled to the closure truth; kind `unconditional-prior`, since each toy draws the nuisances from their
  unit-normal prior; `numpy-pcg64`, so at the closure truth its toys are the `closure` command's toys). C(tau) is
  scaled once, to the closure truth's prediction: coverage studied at theta away from the truth still uses the
  truth-scaled noise and errors. The nuisances in theta must be 0 (the prior centre); nonzero values are refused,
  since the generator would replace them with its prior draws.

## Applicability and the assumption ledger

`applicability.py` (helper, no CLI; hep-statistics R6b, contracts 3.32.0) checks, at run time, the statistical
applicability conditions an operation declares in its tool contract (`contracts/tool_contracts/*.json`, block
`applicability`, read through the generated `applicability_table.json`) and writes the `assumption_ledger` of the run.
The migrated operations take `--applicability FILE` (overrides with a justification, declarations, the sidedness
decision record, label evidence); without it every run behaves as declared. What each `on_fail` does to the run status,
what the ledger items mean, and how the publication gate reads them: [applicability](applicability.md).

## Multiple testing

`multiplicity.py` (helper, no CLI; hep-statistics TST-2) holds the one implementation of the multiple-testing
procedures: adjusted p-values and step-rule rejections of Bonferroni, Holm, Sidak, Benjamini-Hochberg and
Benjamini-Yekutieli, the Bonferroni, Sidak and intersection-union per-test levels, and the familywise rate of n tests
(1 - (1 - alpha)^n for independent tests, min(1, n alpha) otherwise). Its users: `multiple_testing.py`, the G8 Holm
decision of `core/simulator_inference/closure.py`, and hep-computing's `check_definitions.py` (per-bin levels, cross-round cap).

`multiple_testing.py {bonferroni,holm,sidak,bh,by} --input FILE [--level L] [--applicability FILE]` (skill script,
standard library) applies one procedure to a family of p-values. `--input`: `pvalues` (list or object), `dependence`
(`independent`, `prds`, `gaussian`, default `arbitrary`), `sidedness`, `correlation` (gaussian only). `--level`: alpha
or q; without it only adjusted p-values. Declared conditions (`contracts/tool_contracts/multiple_testing.json`):
`p-values-in-unit-interval` (reject, every operation), `sidak-dependence` (route to `bonferroni`), `bh-dependence`
(route to `by`). Exit codes: 0 ok; 2 rejected input; 3 incomplete. Which correction answers which question, and the
dependence rules: [multiple testing](multiple-testing.md).

## Efficiencies and ratios (`efficiency.py`)

`skills/hep-statistics/scripts/efficiency.py` (needs NumPy and SciPy; hep-statistics SEL-1) gathers the efficiency and
ratio intervals in one tool, built on `pcl_efficiency_ratio.py` and `core/stats/batch_means.py`. The topic and the
choice of method are covered in hep-measurement's
[histograms and efficiencies](../../hep-measurement/references/histograms-efficiencies.md#efficiencies). Every
subcommand declares its applicability conditions, prints the `assumption_ledger` and takes `--applicability FILE`.
The default level is 0.6827.

- `interval --k K --n N`: Wilson by default, or `--method jeffreys|clopper-pearson|wald`. Wilson and Jeffreys carry the
  Brown-Cai-DasGupta boundary modification (Wilson: the lower bound is chi2_{2x}(alpha)/(2n) for x = 1 ... x* and
  the upper bound mirrors it; x* = 2 for n <= 50, 3 above; guarded never to narrow Wilson, which matters only below
  about 85% CL, where the rule, derived for 95%, would raise the lower bound. Jeffreys: u(0) = 1 - (alpha/2)^(1/n), l(n) = (alpha/2)^(1/n),
  l(1) = 0, u(n-1) = 1). `--no-boundary-modification` drops it, with a warning. Wald is given only on request and
  always warns. At k = 0 or n, `one_sided` holds the one-sided bound at the same level, labelled as such.
- `coverage --n N [--method ...]`: exact coverage, summed over the binomial distribution, on the pre-registered grid of
  115 efficiencies from 1e-4 to 1 - 1e-4 (or `--efficiencies`). It gives the mean, the minimum and the one-sided
  criterion mean >= cl - 0.02 `[Proposal]`. At 95% CL over n = 2 ... 1000, the modified Wilson minimum is 0.916
  (unmodified: 0.828).
- `weighted --input FILE` (`passed`, `weights` per event): the Clopper-Pearson form at the smaller of Kish's count and the
  variance-matched n_eff by default (`ess-clopper-pearson`). `ess-wilson` and `ess-jeffreys` on request are narrower and
  cover too little with few events of the rarer outcome; `normal` on request warns. Signed or zero weights route to
  `weighted-bootstrap` (an event-level Poisson bootstrap, percentile interval, not clipped to [0, 1]). Both operations
  warn when Kish's count of the passing or failing events is below 10 `[Proposal]`. `--max-weight W` declares the largest
  weight an event of the population can have and selects `gamma-max-weight`, which allows for unseen events of that weight.
  It was studied at the levels 0.6827, 0.95, 0.97, 0.99 and 0.9973, with wider limits above 0.95. Above 0.9973 the run is
  refused (exit 1, `interval` null, numbers under `not_used`), because nothing was studied there. At 0.95 do not quote one end as
  a limit: it can miss in up to about 0.05 of the cases (twice the nominal 0.025). Every run without a declared largest weight, `weighted-bootstrap` included, warns that a class of
  events missing from the sample is not covered. Measured coverage:
  [hep-measurement](../../hep-measurement/references/histograms-efficiencies.md).
- `turn-on --input FILE` (`points` of x, k, n): a binomial maximum-likelihood fit of A Phi((x - mu)/sigma), with
  `--plateau` or `--free-plateau`. It gives the inverse Fisher covariance and the deviance. The asymptotic p-value is
  withheld when an expected count is below 5 `[Proposal]`. `turn-on-chi2` is the Neyman chi2 fit; it routes to
  `turn-on` when any point has fewer than 10 `[Proposal]` passing or failing events.
- `turn-on`, opt-in extension (without these options the output is unchanged): `--shape erf|logistic|gompertz` and
  `--with-falling-edge` fit A G((x - mu)/sigma) [1 - Phi((x - mu_high)/sigma_high)] with 0 < A <= 1 (parameter
  `amplitude`; fixed by `--plateau`, default 1, so give `--free-plateau` unless A is known; with `--range` a fixed A
  that the data do not support warns, and a check that could not be made is reported as not checked). A fit that did
  not converge, or whose points do not determine every position and width (for example one point on the falling edge),
  has null results, status failed and exit 1, and is counted in `failures` with its reason and the interval roots. The
  fit is the lowest minimum of a scan over all positions and widths. With few events or few points on the rise, a step
  between two points often has the lowest deviance; that is such a failure, even if a smooth curve looks good. Then add
  events or points on the rise. With a free A on its bound 1 (`amplitude_at_bound`), or with 1 - A below 3 times its
  error, `amplitude_lower_limit` gives the A where the profile deviance is 1 higher, and a warning states the distance to it
  in units of the quoted error. Above 1 that error is too small on the lower side, below 1 it is too large. For
  erf it is usually too small where the scan reaches well onto the plateau, on the bound often by a large factor or it is 0,
  and often about right or too large where the scan ends less than about 3 widths above the midpoint. For logistic and
  Gompertz, on the bound, it is mostly too large up to about 7 widths above the midpoint, either way near 9, and too small
  from about 12, by a large factor on a long plateau. Where `--range` reaches the plateau, the distance
  is the same for `plateau_value`, but not the ratio: with A on the bound its error contains the slope of the edge, that of A
  does not, so its ratio can be much smaller. The warning gives it, or says that the error is not checked because the
  range ends where the edge still matters. The limit has no fixed coverage.
  For a steep edge it is that of a counting experiment: with no failure in N plateau events it is 1 - 1/(2N). So it always
  holds up to 0.5 expected failures, in only 39% of scans just above 0.5, in 63% at 1, and between 68% and 91% from 2 to 8,
  with jumps in between. Simulated scans with a wide edge and a short plateau (erf, sigma 1.5 to 3.6 times the spacing of the points,
  2 to 9 points more than 4.5 sigma above the midpoint, 150 scans per value) held in 58% to 89% at 0.7 and in 62% to 89% at 1, depending on the design.
  With a long plateau (40 to 100 points) the coverage goes down to the counting value also for a wide edge, 50% at 0.7. If points lie on the plateau, the warning gives their
  range and counts: for a stated coverage use `interval --method clopper-pearson` on them. Only the extension has this
  check: `--free-plateau` alone gives no such warning, so add `--shape erf`. More than
  10000 distinct x (1500 with a falling edge) are refused: add up k and n in bins of x much narrower than the edges. A
  deviance above 5 per degree of freedom `[Proposal]` warns: the shape is wrong, for example because of a pedestal,
  which the model does not contain, and the threshold belongs to a wrong curve.
  - `--range LOW HIGH` (the declared analysis range, not the outer bin centres) adds `plateau_value`, the maximum of the
    fitted curve over that range and not A; `threshold`, where the rising side reaches `--threshold-fraction` (default
    0.99) of it; `plateau_end`, the same on a falling edge; and `curve`, the table that a trigger design states.
    `threshold.interval` is the profile-likelihood interval; `interval_inverse_fisher` is symmetric and beside it. In a
    sparse scan with a steep rise the profile can jump at the x of a point; the endpoint is then that x. The interval is
    null, with a reason in `failures`, where the likelihood does not limit the threshold, as when a flat curve is allowed.
    Warnings: the range does not reach the plateau (`plateau_value` below 0.99 A `[Proposal]`), or leaves the points.
  - `--shape-spread` (erf only): `shape_systematic.spread` is the largest deviation of the logistic and Gompertz
    thresholds from the erf one, `combined_interval` adds it in quadrature on each side. It need not cover the bias of a
    wrong shape: with a Gompertz truth the combined interval covers in about half of the registered toys.
  - `--secondary-bins`: input `bins`, a list of `{bin, points}`, one independent fit each. A bin that cannot be fitted
    (too few points, half the plateau not crossed, no determined minimum) is a counted failure with its reason and
    exit 1; the other bins keep their results. Malformed numbers in any bin are bad input (exit 2).
  - `--weighted-events`: points `{x, passed, weights}`, fitted as effective counts (eps n_eff, n_eff) with the n_eff of
    `weighted`. Signed or zero weights are refused; n_eff below 10 `[Proposal]` warns. Very unequal weights in a point,
    (sum w)^2/(N sum w^2) below 0.8 `[Proposal]`, warn too: that n_eff overstates the information and the interval
    covers too little. Coverage of the 68.27% interval in 2000 toys each (erf, A 0.97, mu 30, sigma 5, 30 points from 1
    to 59, 300 events per point; statistical error 0.011): 0.676 for weights uniform in 0.5 to 2, 0.584 for exponential
    weights, 0.364 when each event has weight 20 with probability 5%, else 1. Another design gives other values.
- `corrected-yield --input FILE`: N = sum n_b/eps_b with the count variance (`--count-model poisson|binomial`) and
  the efficiency variance g^T V g (g_b = -n_b/eps_b^2, optional `efficiency_covariance`). Events of one efficiency bin
  are treated together. The independence of the efficiency sample is a declared condition.
- `ratio --x --sx --y --sy --overlap disjoint|shared|subset [--rho]`: Fieller's set and the delta method. Shared or
  subset events without `--rho` are refused (exit 1).
- `poisson-ratio --n1 --n2 [--exposure1 --exposure2]`: the conditional binomial interval of a ratio of Poisson rates.

Exit codes: 0 ok; 1 refused or failed; 2 bad input; 3 incomplete (applicability declaration missing).

## `resample.py`: bootstrap, jackknife, permutation

Resampling of one sample (or two, for `permutation`) with a built-in `--statistic` (`mean`, `median`, `std`, `var`,
`quantile` with `--quantile Q`, `max`, `min`); hep-statistics INF-2. Input `--input` JSON: `{"sample": [...], "order":
"sequential" | "exchangeable"}` (no default; `sequential` tests the lag-1 autocorrelation), optional
`"parameter_bounds": {"lower", "upper"}`; for `permutation` `{"a", "b", "paired", "order"}`. Every subcommand takes
`--applicability FILE` and `--allow-outside-validated-range`, prints the `assumption_ledger`, and on a route runs the
operation switched to (output field `method_switched_from`). Seeded (`--seed`, required except `jackknife`);
`--resamples` B (default 2000, permutation 9999); `--cl` (default 0.95). Method, conditions and the validated range:
[resampling](resampling.md).

- `bootstrap --method percentile|bca`: estimate, bootstrap standard error and bias, interval. BCa endpoints equal
  SciPy's on the same replicates (type-7 quantiles, z0 tie convention of SciPy, jackknife acceleration). Routes:
  serial correlation of a sequential sample to `block-bootstrap` (`--scheme`, `--block-length` apply), a `max` or
  `min` to `parametric-bootstrap` (needs `--family`), the mean of fewer than 10 values to `jackknife`. An estimate
  within 3 standard errors of a declared bound warns (`interior-parameter`): no resampling interval is uniformly
  valid there; use a Neyman or Feldman-Cousins construction.
- `block-bootstrap --scheme moving|stationary [--block-length L|auto]`: percentile interval of an ordered series; the
  block length and its rule (`auto`: ceil(1.5 n^(1/3))) are in the output field `block`.
- `m-out-of-n [--m M|auto]`: resamples of size m (auto ceil(n^(2/3))); interval from the root sqrt(m)(theta*_m -
  theta_hat), scaled by 1/sqrt(n), intersected with the declared bounds. On explicit request only: near a declared
  bound it undercovers (`boundary-coverage` warns; measured coverage in [resampling](resampling.md)).
- `parametric-bootstrap --family gaussian|exponential|uniform`: resamples from the family fitted to the sample; basic
  interval, `percentile_interval` beside it.
- `jackknife`: leave-one-out bias, standard error and t interval (the Student-t interval for the mean); refused for a
  non-smooth statistic.
- `permutation [--alternative two-sided|greater|less]`: difference of mean or median (paired: sign flips of the
  differences); exact up to 200000 arrangements (p = k/N), else p = (1 + k)/(B + 1); refused for serially correlated
  sequential values (surrogates: `time_structure.py lag`, `periodicity_scan.py`).

Exit codes: 0 ok; 1 refused or failed (an applicability condition); 2 rejected input; 3 incomplete (a missing
declaration). Standard library only.

## Covariances estimated from samples

`covariance_fit.py fit --covariance-from-samples N` (hep-statistics UNC-1; skill script) fits with a covariance that
was itself estimated from N replicas: simulations or a parametric bootstrap generated from the model. For a bootstrap
of the observed events the corrections cover only the finite number of replicas
([resampling](resampling.md#overlapping-samples-the-poisson-bootstrap), "Downstream"). The input is the plain fit (`y`, `x`, `model`, `constraints`, `start`; no `multiplicative`,
`datasets` or grid) with either `cov` (the sample covariance) or `cov_samples` (the N x n replicas; the tool computes
S and checks the replicas' marginal skewness and kurtosis with the D'Agostino and Anscombe-Glynn tests: a warning
when the smallest p-value times the number of tests is below 0.01 `[Proposal]`; not checked below N = 8 for the
skewness and N = 5 for the kurtosis). At N of about 100 or more the warning fires at roughly twice the nominal
rate on Gaussian replicas: the normal approximation of the kurtosis test is loose in the far tail. `--sample-mean estimated` (default: S about the replicas'
mean, nu = N - 1) or `known` (S about a known mean, nu = N; give `cov_samples_mean` with `cov_samples`). The formulas
are in `sample_covariance.py` (helper, no CLI; needs NumPy, and SciPy for the Hotelling p-values).

- **Hartlap** (default): chi2 is multiplied by (nu - p - 1)/nu, (N - p - 2)/(N - 1) about the sample mean (the same
  function as simcal's `bootstrap_report_factor`); p is the dimension of the quadratic form (n minus the declared
  constraints). Unbiased in mean, not chi2-distributed; `chi2_uncorrected` keeps the plain value.
- **Parameter errors** (`--parameter-errors`): `exact` (default) multiplies the Hartlap-corrected parameter
  covariance by (nu - 1)(nu - p - 1)/[(nu - p + n_theta - 1)(nu - p + n_theta)] (2.036 at p = 20, n_theta = 2,
  N = 30; relative to F^-1 with the true covariance the factor is (nu - 1)/(nu - 1 - (p - n_theta)), 2.80);
  `percival` multiplies the Hartlap-corrected covariance by m1; `dodelson-schneider` is a factor on F^-1 itself,
  applied to the unbiased estimate of F^-1 (the Hartlap-corrected covariance times (nu - p - 1)/(nu - p + n_theta)).
  `sample_covariance.parameter_errors.multiplies` says which. The factors are linear-Gaussian results. A
  Dodelson-Schneider or Percival factor that is undefined (N <= p + 4) or more than 10% `[Proposal]` off the exact
  one is replaced by the exact factor, with a warning.
- **Sellentin-Heavens**: `covariance_fit.py fit-sellentin-heavens --input F --covariance-from-samples N`, -2 ln L =
  (nu + 1) ln(1 + chi2/nu) with the uncorrected S, needs only nu >= p. Never stacked on Hartlap. Its
  `theta_errors` are the Bayesian curvature of the posterior: they undercover at small N/p (about 44% for a nominal
  68% interval at p = 20, N = 30). `theta_errors_frequentist` gives the exact frequentist errors (the uncorrected
  parameter covariance times (nu - 1) nu/[(nu - p + n_theta - 1)(nu - p + n_theta)]; null when
  nu - 1 <= p - n_theta). `fit` routes the chi2 report here (ledger `method-switched`) when N/p is below 3
  `[Proposal]`; its parameter errors then stay the exact frequentist ones. When nu <= p + 1 it also routes, and the
  errors are then reported as in `fit-sellentin-heavens`.
- **p-value**: Hotelling's T^2 of the uncorrected chi2 with d = dof, chi2 (nu - d + 1)/(nu d) ~ F(d, nu - d + 1),
  exact for a linear model, for both corrections.
- **Ledoit-Wolf** (`--shrinkage ledoit-wolf`, needs `cov_samples`): variances kept, correlations shrunk toward zero
  with the Ledoit-Wolf intensity; works for N <= p; biased, so no Hartlap or Sellentin-Heavens factor is applied and
  the run warns.
- **Refusals** (exit 1): nu < p (S singular); a `y` equal to a replica or to their mean. A warning when the
  independence of `y` from the replicas is not declared (`--applicability` with `"declarations": [{"name":
  "data-independent-of-samples", "justification": ...}]`). Do not declare it for a bootstrap of the observed events:
  the warning then says what the corrections leave out. Conditions and ledger: [applicability](applicability.md).

## Extension points (`extension_points.py`)

`extension_points.py` (helper, no CLI; standard library only; hep-statistics R8) defines the seven extension points
of the controlled registry (`core/provider/extensions.py`, format `extension-registry/1`): model, prior, correlation
model, test statistic, ordering rule, regularization, and sampler or optimizer. Each point has built-in components and
a correctness requirement. User components come only from a declaration file the caller names, and run only with
`--allow-plugin`. A result made with a user component is labeled `component-unclosed` until closure evidence is
attached. The existing `--allow-plugin` options of `covariance_fit.py` and `tail_extrapolation.py` load their plugin
through the registry's loader: their behaviour is unchanged, and they add an `extension_components` record. Points,
interfaces, declaration format, Python API and closure rules: [extension points](extension-points.md).

## Numerical guards in phase 2

The fault classes of the numerical-guard layer (hep-statistics R7b, after the R7a core in
[Conventions in detail](#conventions-in-detail)): each case ends correct, failed or incomplete, or carries a
warning; no number is changed or repaired. No known escape remains: the former E3b is closed by
multistart by default (last item).

- **Near-singular joint covariance**: `combine_measurements.py` reports `joint_covariance_conditioning` (condition
  number of the joint covariance on its correlation matrix, `near_singular` above 1e10, as `covariance_fit.py`), and
  a near-singular matrix (for example a correlation 1 - 1e-12) is combined with a warning and the ledger item
  `joint-covariance-conditioning` (warn). An exactly singular one is still refused.
- **Identifiability in a CLI**: `profile_scan(..., fit=..., grid=...)` takes an engine's own inner fit and an explicit
  grid. `skills/hep-measurement/scripts/isotope_fraction.py fit` scans every isotope fraction over [0, 1] (21 points
  plus the best-fit fraction; inner fit from the warm start and from the best fit, the lower kept; reflected, not
  floored, coordinates) in each bin with two or more isotopes whose fit outcome is converged-at-boundary or
  covariance-warning. A fraction whose profile rises by less than 0.5 has a null value and error
  (`identified: false`, `identifiability.scans` is the result); otherwise the 68.27% profile interval
  (`profile_interval_68`, each end located on the profile by bisection between the bracketing grid points, to 1e-5)
  replaces the Hessian error there. The scan is inconclusive (`identified: null`, `inconclusive_parameters`, a
  warning, the Hessian error kept) when its lowest point lies above the best fit by more than `DNLL_TOL` (1e-4), an
  end of its interval cannot be located, or its interval does not contain the fitted fraction.
  At a valid boundary minimum (the INF-1 engine's bounded fit of the bin, first- and second-order KKT; any parameter
  on a bound, so a background yield at 0 routes a bin whose fractions are interior) each identified fraction also
  gets the toy-calibrated 68.27% Feldman-Cousins interval of `core/stats/intervals.py` `neyman_grid` through the
  model-spec adapter `fraction_model` (`toy_calibrated_interval_68`, `interval_68_method`, the record
  `boundary_route` with seeds, toys, p-values, end resolution and p-value error; `profile_interval_68` stays as the
  asymptotic interval). The toy p-value is (k + 1) / (n + 1), k of n toys at or above the observed statistic, failed
  toys counted in k. Ensemble `conditional-fluctuated-aux`: nuisances and the Barlow-Beeston true template counts
  at their conditional best fit, the data and the MC template counts regenerated as Poisson counts in every toy
  (holding the MC fixed leaves out the template statistics and undercovers). Each refined end is the innermost
  rejected point: never narrower than the bisection bracket, but not free of the toys' Monte Carlo error, which
  `end_mc_error` estimates per end (binomial p-value error over the p-value slope between the bracketing grid
  values; a warning when it exceeds the end resolution or 10% of the width, e.g. about 0.03-0.05 on a flat p-value
  curve at 100 toys). `--boundary-toys`, default 100 per grid value, 0 = not calibrated; the error falls as
  1/sqrt(toys); a routed bin costs about 40-100 s (FIX-ISOTOPE-BOUNDARY).
- **Boundary minimum in the ledger**: a valid boundary minimum of the reported fit (first- and second-order KKT) is the
  ledger item `boundary-minimum` (source `numerical-guard`, result pass, `summary: true`): `shape-limit` at `mu = 0`
  (counted in `fit_diagnostics.observed.boundary_minima`) and `covariance_fit.py fit` at its active bounds (output
  `boundary_minimum`; their `theta_errors` are null). `fit_diagnostics.boundary_ledger_item` builds it.
- **High toy failure rate** (threshold `[Proposal]`): `toy_ensemble.coverage` warns when the failed fraction exceeds
  the binomial standard error at nominal, and `coverage_gate` when a pass under `count-as-covering` would fail with the failures counted as not
  covering; `template_fit.py bb-toys` and `wbb-toys` warn when failed plus skipped toys exceed
  sqrt(0.6827 x 0.3173 / toys_used).
- **Small effective sample size**: `template_fit.py wbb-fit` warns (`small_effective_samples`, fit status
  converged-with-warnings) when a weighted template has fewer than 10 `[Proposal]` Kish effective entries
  (sum w)^2 / sum w^2; `efficiency.py weighted` warns when the
  passing or the failing events have fewer than 10.
- **Asymptotic formula outside its domain**: `look_elsewhere.py` warns when the expected background under the signal at
  the maximum (bins with at least 1% of the template's peak) is below 10 `[Proposal]`: the half-chi2 local p, and the
  Gross-Vitells global p built on it, are then outside their domain (the brute global p comes from toys).
- **Fit warnings kept**: `skills/hep-detector/scripts/calorimeter_resolution.py --shape-fit` carries the fit's
  `hessian_ill_conditioned` in `minimizer.warnings`.
- **Multiple minima from one start**: `covariance_fit.py` warns when a nonlinear model (exponential-normalized, broken
  power laws, plugin) fitted from one start fits very poorly (`p_value` below 1e-3 `[Proposal]`): the minimizer may
  have stopped in a local minimum, or the model does not describe the data. With a sample covariance it is judged on
  the reported `p_value` (the Hotelling value).
- **Multistart by default** (FIX-MULTISTART, closes the former known escape E3b, a local minimum whose fit is still
  acceptable): `covariance_fit.py fit` fits a nonlinear model whose free parameters all have finite `bounds`
  (datasets form) from max(2d, 16) starts: the user start, then deterministic Halton points in the box
  (`fit_diagnostics.start_points`, fixed seed `MULTISTART_SEED`), basins by `fit_diagnostics.multistart`; the lowest
  minimum is reported (the user start's when within 0.005 in NLL). Output `multistart` (starts, converged, seed,
  `distinct_minima`, `basins`, `user_start`); tied minima add a warning, and so does p < 1e-3 after the starts.
  Opt out with `"multistart": false` in the input. A nonlinear fit from one start (a bound open or missing, the plain form, or opted out) carries
  `multistart.ran: false` and a "single start, ..." warning: give finite bounds to every free parameter to remove it.

## Two-sample and goodness-of-fit tests

`two_sample.py` (hep-statistics TST-1; skill script, needs NumPy and SciPy) tests whether k >= 2 samples of unbinned,
optionally weighted, events in any number of coordinates share one distribution, and whether a 1D sample follows a
declared family. Subcommands (operations of `contracts/tool_contracts/two_sample.json`): `permutation` (labels
permuted with the (x, w) pairs; routes to `bootstrap` for weights that vary within a sample unless
`joint-exchangeable` is declared), `bootstrap` (centered bootstrap of equal weighted distributions; `knn` refused),
`gof-reference` (exact Kolmogorov distribution, external parameters only; fitted parameters and `ad` route to
`gof-parametric-bootstrap`), `gof-parametric-bootstrap` (KS or AD, refitting every replicate when the parameters were
fitted). Options: `--input`, `--statistic` (energy, mmd, knn, ad, ks; goodness of fit ks, ad), `--resamples` (999),
`--seed`, `--scale` (pooled-std or none), `--bandwidth` (median or a number), `--neighbours` (5),
`--applicability`, `--allow-outside-validated-range`. Every resampled p-value is (1 + #{T_b >= T_obs}) / (B + 1);
negative weights are rejected. `split_consistency.py --mode unbinned` runs the same k-sample test on split samples.
The statistics, null distributions and family fits are in `distribution_tests.py` (helper, no CLI; needs NumPy, and
SciPy for the goodness-of-fit CDFs). Choice of statistic, weights, the Lilliefors problem and validation:
[two-sample tests](two-sample.md).

## Bayesian engine (`bayes_diagnostics.py`)

The general Bayesian subcommands of `skills/hep-statistics/scripts/bayes_diagnostics.py` (hep-statistics INF-3) rest
on three helpers without a CLI (NumPy needed; the rest standard library):

- `mcmc.py`: the rank-normalized split R-hat, bulk and tail ESS and quantile MCSE that `diagnose` has always used
  (moved here unchanged and re-exported by the script), `metropolis_chain` (adaptive random-walk Metropolis: proposal
  covariance and scale tuned toward acceptance 0.234, or 0.44 in one dimension, during burn-in only; the kept draws
  use a fixed kernel), `sample_chains` (dispersed starts, chain c seeded `toy_seed(seed, c)`), `summarize`,
  `convergence` (the tool-contract conditions), `prior_sensitivity` (importance reweighting to alternative priors;
  representable when the weight ESS is at least 10% and the support lies inside the base prior's) and `posterior`.
  `core_metropolis` is the built-in `sampler-optimizer` component `core-metropolis` of `extension_points.py`.
- `evidence.py`: `prior_transform` (exact for uniform priors, a tabulated inverse CDF otherwise; infinite support
  refused), `nested_sampling` (static nested sampling with a constrained random walk in the unit cube; ln Z error
  sqrt(H / n_live); defaults n_live 400, 20 + 10 d steps, stop at a remaining ln Z below 0.01), `bridge_sampling`
  (iterative Meng-Wong with a Gaussian proposal fitted to the draws; error from the relative mean square error),
  `gaussian_box_log_evidence` (the analytic oracle: exact for a diagonal covariance; for a correlated one only when
  every box edge is at least 8 standard deviations from the mean) and `agreement`.
- `sampler_formats.py`: readers of saved sampler output (`read_emcee`, `read_arviz_arrays`, `read_dynesty_results`,
  `read_ultranest_dir`; NumPy files are loaded with `allow_pickle=False`) and `weighted_summary`. Tested on synthetic
  files in the documented layouts only, not against the packages themselves.

Subcommands (one JSON `--input`; `--extension-registry`, `--allow-plugin` and `--applicability` as for the other
extension-point scripts): `posterior`, `evidence`, `bayes-factor`, plus `import --format
emcee|arviz-npz|dynesty-npz|ultranest-dir` and `demo-sampler --sampler demo|core-metropolis`. Exit codes 0 ok, 1
failed or refused, 2 rejected, 3 incomplete. Input keys and conditions (the accuracy studies are pre-registered;
results pending): [inference recipes](inference-recipes.md#bayesian-inference) and the tool contract
`contracts/tool_contracts/bayes_diagnostics.json`.

## `intervals.py`: general intervals and tests

Intervals, limits and tests on any `model-spec/1` model ([model specification](#model_specpy-model-specification));
hep-statistics INF-1. Common options: `--model FILE` (a model-spec document; the adapters of `model_adapters.py` are
registered), `--dataset FILE` (data blocks overriding the model's), `--poi NAME` (default: the single poi row),
`--cl`, `--allow-plugin` (a plugin NLL or user components), `--extension-registry FILE` (user test statistics and
orderings, [extension points](extension-points.md)) and `--applicability FILE`. Fits keep the parameter bounds of
the model; a fit that stops on a bound must be a valid boundary minimum (`fit_diagnostics.boundary_minimum`,
condition `boundary-minimum`). Toys follow `toy_ensemble.EnsembleSpec`: `--toys N` needs `--seed` and `--ensemble`
(no default); `plug-in` needs `--theta-gen '{"nuisance": value}'`; failed toy fits are counted (status
`incomplete`). A toy construction runs on the grid `--poi-range LO HI` with `--points` values (default 41).
Limits and intervals do not depend on the unit of the POI. Up to 0.93.0 those of `cls`, `pcl` and the exact `neyman` were
wrong, or the interval was empty, with status ok, when one signal event was a small POI value.

- `wald [--sides unified|upper|lower]`: mu-hat +- z sigma, sigma from the inverse finite-difference Hessian of the
  free parameters; refused when the Hessian is not positive definite (`hessian-pd`), warns above condition number
  1e6. The differences are repeated with steps scaled to the parameters' widths when the fixed step does not give
  sigma to 1 % `[Proposal]`; when no step does (counts above about 1e7 with almost degenerate parameters) the run is
  refused (`sigma-step-error`): use `profile`.
- `profile [--sides ...]`: where -ln L_profile rises by z^2/2 (two-sided z = Phi^-1((1 + cl)/2), one-sided
  Phi^-1(cl)); an end that is not bracketed inside the POI's range fails (`profile-bracketed`).
  Each fit needs a certificate that does not depend on the units of the parameters ([certified
  fits](#conventions-in-detail)); a refused fit gives no end. A conditional fit below the best fit restarts the global fit
  from there, also for `wald`, `lrt`, `cls` and `neyman`. Up to 0.93.0 a narrow or very wide unit, or a second
  minimum, could give a wrong end.
- Several minima of -ln L are ordinary when the up and down templates of a systematic lie on the same side, also for one
  of 1 to 3 %, and possible with any strongly correlated nuisances. The fits of the data (best fit, the fit at each end,
  the fit at `--mu0`) and of the Asimov data set of asymptotic `cls` and `pcl` therefore also start from each
  constrained nuisance displaced by 0.75, 1.5, 3, 6, 12 ... widths, up to the largest pull that a lower minimum can
  have, and use the lowest minimum; the scan goes on when an end is not on the lowest branch, and each limit is checked
  by the full search. When more than one minimum is seen, the output has `several_minima` (for the Asimov data set under
  `asimov_data_set`) and a warning. The warning `several-minima-possible` comes when one was seen but the two variations
  of a systematic do not lie on different sides (also when one of the factors is exactly 1), when a free nuisance can
  have several minima, or when a fit of the data lies more than 8 standard deviations above the best one.
  A minimum that no start reaches cannot be excluded. In the random models of the tests, with an independent reference,
  the search missed the lowest one in fewer than 0.3 % of the accepted best fits and `syst_templates.py fit` results,
  0.6 % of asymptotic `cls` results and 1 % of `shape-limit`, `shape-significance`, `shape-gof` and `contour` results
  (upper limits at 95 % CL); in `oscillation_stats.py` with a free mass splitting in up to about 1 % of the best fits.
  Other inputs can be worse: earlier versions of the search looked as good until a new kind of model was tried. Toys get
  the same search. A best fit that is not unique (two contributions of the same shape, `best-fit-not-unique`) does not
  refuse `cls`, `pcl`, `lrt`, `neyman` and `profile`, which need the minimum value only. When the POI itself is the
  parameter that is not determined, `profile` gives the interval, `mu_hat` null and `mu_hat_range`. `wald` is refused,
  and so is every method when -ln L falls or stays level without an end. Where the other parameters take up the whole
  signal in the Asimov data, the asymptotic CLs+b limit has no width (`clsb-limit-without-width`): use the CLs limit or
  toys. Models without constraint information (matrix elements) take fewer starts. Asymptotic `cls` takes 0.7 s of CPU
  time in the median and up to 2 minutes with many nuisances and events.
- Both route to `neyman` with the Feldman-Cousins ordering (for `unified` and for `--sides upper`; `--sides lower`
  has no route) when the POI or a nuisance
  sits on a valid boundary minimum (`regular-mle`), and `profile` also below 10 expected counts
  (`asymptotic-counts`). The route runs in-process (output `method_switched_from`) with the toy options given, or
  exactly for a single count; else the run is `incomplete` and the asymptotic numbers are not reported.
  With `--sides upper` the route reports the two-sided FC interval at the requested CL and its upper end serves as
  the one-sided result; at the boundary this is conservative (the FC upper end over-covers a one-sided statement).
  `--step` and `--plain-construction` apply to the exact route.
- `neyman [--ordering feldman-cousins|upper|central|ID] [--statistic ID]`: the Neyman construction. A one-bin
  `binned-poisson` card without nuisances (a Poisson count with known background) is constructed exactly from the
  R8 acceptance regions on a POI grid of `--step` (in POI units; default: the POI value of 0.001 signal events; refused
  outside 0.0001 to 0.1 signal events); the Feldman-Cousins upper ends are made
  non-increasing in the background as in the published tables (Feldman and Cousins 1998, Sec. IV.A) unless
  `--plain-construction`; total means up to 500 (`exact-enumeration-range`). User orderings run only there. Other
  models need toys: at each grid value the statistic's toy distribution at that value (two-sided t with the bounded
  MLE for `feldman-cousins`, the `--statistic` for `upper`, two one-sided tests at (1 - cl)/2 for `central`). The toy
  p-value is (k + 1) / (n + 1), k of n toys at or above the observed statistic, so few toys do not under-cover.
  An empty acceptance set (for example `n = 0`, `b = 3` with `upper` or `central`: P(N <= 0 | b) < 1 - cl at s = 0)
  gives `"empty": true`, both ends null, an `empty-interval` warning and status `incomplete` (exit 3, reason
  `empty-interval`; ok up to 0.93.0), on the toy path too. On the toy path the fit on
  the data must converge (`fit-converged`, failed, exit 1). A toy construction (`upper` or `central`) that accepts
  only the POI's bound, by the q-mu test that is identically 0 there, is not a result: the grid cannot tell an upper
  end below the next grid value from an empty set (n = 0, b = 0.5, `--poi-range 0 100` with 41 points: exact
  [0, 1.802], but only mu = 0 is accepted). Status `incomplete` (exit 3, reason `refine-grid`), both ends null, a
  `refine-grid` warning naming the next grid value, `degenerate_bound_only` and `upper_end_below` in the
  construction; refine the grid between the bound and that value (or use the exact path for a single count).
- `cls [--statistic q-tilde-mu|q-mu|ID]`: CLs = CLs+b / CLb upper limit with expected 1/2-sigma limits and the CLs+b
  limit. Asymptotic with the background-only Asimov data set (builtin `binned-poisson` cards) when the R8 statistic's
  `asymptotic-counts` holds; else toys (`--toys`; s+b toys at mu with seed `--seed`, b-only toys at the POI's lower
  bound with seed + 1, the same toys at every grid value), the run `incomplete` without them.
  `toy-cls-mc-error` warns when the relative MC error of CLs at the limit exceeds 0.1. Toys: a grid value where
  no b-only toy reaches the observed statistic leaves CLs unresolved and is skipped in the crossing (warning); a
  limit that does not cross inside `--poi-range` is `incomplete` (`limit-beyond-grid`), and one at the first grid
  value warns. Asymptotic expected CLs+b limits are z + N in units of the Asimov sigma for every band N (CCGV 2011
  eq. (66), second branch below the median), the POI's lower bound when z + N <= 0. The asymptotic search starts several
  standard deviations above the best fit; an upper end of `--poi-range` ends the CLs+b search at 64 times its value;
  a CLs+b limit or band not found there is null, named in the warning `limit-beyond-grid`, and the CLs limit stays
  valid. A CLs limit, observed or expected, beyond the POI's upper bound is refused (exit 2) and named.
- `pcl [--power-threshold P]`: the CLs+b limit, never below the expected CLs+b limit at the power threshold (default
  Phi(-1) = 0.158655, the -1 sigma band; asymptotic: z + N as for `cls`); with toys the threshold must be one of
  the reported bands Phi(k), k = -2..2, matched within 5e-6 (0.02275, 0.15866, 0.5, 0.84134, 0.97725).
- `lrt --mu0 X [--sides ...] [--undefined-under-h0 NAME ...]`: t = 2 (NLL(mu0) - NLL_min); reference chi2(1) for the
  two-sided t (`--sides unified`) at an interior mu0; half chi2(0) + half chi2(1) for a one-sided q (`--sides upper`
  or `lower`, p = 1 - Phi(sqrt q), CCGV 2011) and when mu0 is on the POI's bound with every other parameter interior.
  A parameter undefined under H0 (Davies), a nuisance on its bound at mu0 (`chernoff-single-boundary`, at any mu0)
  or few counts route to `lrt-toys`.
- `lrt-toys --mu0 X --toys N --seed S --ensemble KIND`: the toy-calibrated test (`p_toys`: k exceedances of N with
  the Clopper-Pearson interval, never p = 0).

One-sided choices (`--sides upper|lower`, `cls`, `pcl`) are recorded as `flip-flopping` and bound to a decision
record of `--applicability` (else not checked). Output is labeled `[General method]`. A Combine counting datacard
becomes a card with `adapters/pyhf-combine/assets/datacard_card.py --datacard F --ensemble KIND` (symmetric `lnN`
and `gmN` translated exactly; shape datacards refused); a pyhf workspace binds through the `pyhf-workspace` adapter,
whose toy generator gives toy CLs here.

Exit codes: 0 ok; 1 refused or failed (a fit on the data failed, a boundary stop that is not a valid minimum, a
non-positive-definite Wald Hessian); 2 rejected input; 3 incomplete (a route or calibration needing toys not run,
failed toy fits, a missing declaration). Standard library only.

Norm of a vector parameter (Python only, no subcommand): `norm_upper_limit(estimate, covariance, cl=0.95,
power_constrained=True)` is the Neyman upper limit on s = |a| from a Gaussian estimate of 1 to 3 components with a
known covariance (an amplitude such as a dipole |d|). The direction of a is a nuisance: s is excluded only if
P(|a-hat| <= |a-hat_obs| | a = s u) < 1 - cl for every unit vector u. For an isotropic covariance this needs no
search (closed forms for 1 and 3 components); otherwise the supremum is searched on a grid over one quadrant or
octant of the covariance's eigenbasis (5 deg for 2 components, 10 deg for 3) and refined by a pattern search to
0.1 deg, and the probabilities come from a quadrature with the radial integral in closed form (accuracy about 1e-7).
The limit is power-constrained at the expected limit (the limit at the median of |a-hat| for a = 0), so it is never
empty; `power_constrained=False` gives the plain Neyman limit (None when empty). cl must lie in [0.5, 1).
The result holds in the Gaussian limit with the covariance taken as the same at every s. `norm_cdf(radius, mean,
covariance)` gives P(|x| <= radius). For 2 components this is the construction of hep-measurement's `anisotropy.py`
right-ascension limit. Malformed input raises `IntervalsError`: a covariance that is not symmetric
positive-definite, more than 3 components, or an eigenvalue ratio above 100 `[Proposal]`.

## Model comparison (`model_comparison.py`)

`skills/hep-statistics/scripts/model_comparison.py` (hep-statistics INF-4; NumPy and SciPy) compares models given as
model-spec/1 documents ([model specification](#model_specpy-model-specification)): builtin, adapter or plugin NLLs.
Fits use L-BFGS-B within the parameter bounds; the verdict is `fit_diagnostics.newton_fit` on the coordinates off
their bounds and `boundary_minimum` on the active ones. Subcommands (one JSON `--input`; `--allow-plugin`,
`--allow-outside-validated-range` and `--applicability` as elsewhere):

- `lrt`: q = 2 (NLL_0 - NLL_1), the null holding the parameters of `null.fixed`. The asymptotic reference is the
  chi-bar-square `sum_j w_j chi2_{k-b+j}` over the b tested parameters whose null value is on a bound, weights from the
  observed information at the null point (Kudo 1963; Shapiro 1985; Silvapulle and Sen 2005, 3.6): Wilks `chi2_k` for
  b = 0, the half mixture `1/2 chi2_{k-1} + 1/2 chi2_k` for b = 1. With parameters tested at upper bounds the cone is
  `F theta_B >= 0` (F = -1 on them), so the weights come from `F V F` (`reference.boundary_sides`). Orthant probabilities are closed forms up to three
  dimensions and SciPy's seeded multivariate normal CDF above. The run routes to `lrt-toys` when an untested
  parameter is on a bound at the null fit, the information is not positive definite, b is above 10 or the weights
  fail their sum checks (`chibar-weights`), and for the
  global p of a parameter not identified under the null (Davies: declared in `unidentified_under_null`, or detected
  because the null NLL does not change with it; its values come from `scan`); the fixed-position local p is reported
  beside it. The detection probes the NLL at a few points and misses a dependence that is only numerical noise (a
  numerically integrated normalization, for example): declare such parameters in `unidentified_under_null`. A
  two-model input (`models: {null, alternative}`) is not shown to be nested and routes to `non-nested`.
  A route runs when the input has `toys {n, seed, ensemble}`; without them the run is incomplete (exit 3).
- `lrt-toys`: the same q calibrated by toys generated at the null fit by the model's generator (or a `generator`
  plugin `path:function` for a plugin NLL, kind `plug-in`), seeds `toy_ensemble.toy_seed(seed, i)`; with a scan every
  toy maximizes q over the same grid. p = (1 + k + f)/(n + 1), failed toys counted in the tail; more than 2% failed
  toys fail the run (`toy-failures-max`, [Proposal]).
- `non-nested`: T = 2 (NLL_A - NLL_B) on the same data and constant-term convention (`same-data`, refused otherwise),
  toys under each model at its fit fitted by both: `p_A = P(T >= T_obs | A)` and `p_B = P(T <= T_obs | B)`, both
  reported; the second model's toys use seed + 1. Never a chi-square reference.
- `information-criteria`: AIC, AICc and BIC (the last two with a declared `n_obs`), differences and Akaike weights;
  warns on a fitted parameter on a bound and on a missing `n_obs`.
- `cross-validation`: K-fold predictive NLL of held-out data units at the training fit (default units for
  gaussian-chi2 builtins: points of `x` and `y`, rows and columns of `cov`); a covariance with off-diagonal terms is
  refused (`independent-units`), as is a plugin NLL without that declaration.
- `bayes-factor`: `bayes_diagnostics.py bayes-factor` on the same input ([Bayesian engine](#bayesian-engine-bayes_diagnosticspy)).

Exit codes 0 ok, 1 failed or refused, 2 rejected, 3 incomplete. Conditions: the tool contract
`contracts/tool_contracts/model_comparison.json`; when to use which comparison:
[inference recipes](inference-recipes.md#model-comparison). The domain tools keep their own comparisons
(`propagation_fit.py` families and break toys, `covariance_fit.py break-scan`, `simcal_fit.py` g2).

## Cutflow format `cutflow/1` (`contracts/cutflow.py`)

`cutflow/1` (schema `contracts/schemas/cutflow.json`, contracts 3.34.0) holds a cutflow as one document: a rooted
tree of steps (`initial` root, `selection` and `region` steps naming their `parent`; optional `children`: `partition`,
`disjoint` or `may-overlap`) and, per sample (`data`, `mc` or `published`, with its `status_label` and declared
`weights`: `unit`, `constant`, `non-negative` or `signed`), one entry per step: counts (`n`, `sumw`, `sumw2`, optional
`n_pos`, `n_neg`, `sumw_pos`, `sumw_neg`, `sumabsw`, `weight_change`, `bins`), `missing` or `masked`. Optional:
cross-step weight products C_ab, a fixed binning, and an event table (CSV with one predicate flag per step, bound by its
sha256). Step names and definitions are hep-measurement's; producing the numbers is hep-computing's. Example:
`skills/hep-measurement/assets/cutflow.synthetic.json`.

- `python3 contracts/cutflow.py validate FILE [--tol-factor K] [--applicability FILE]`: rules CF-01 to CF-15 (module
  docstring); exit 0 ok, 2 rejected (schema, tree, rising unweighted counts, Cauchy-Schwarz, components, undeclared
  weight change, weight products, event table, bins, children), 3 incomplete (a missing entry, `n`, `sumw`, bins or
  event table, and `sumw2` of a weighted sample, which is never assumed equal to `sumw`). Float sums are compared
  within k min(1, n eps) of their terms (eps of the declared `accumulation`, float64 or float32; k = 4); the report
  states the tolerance, `sum_rules` (`weak` when k min(1, n eps) exceeds 1e-3; once k n eps >= 1, which for float32
  means n above about 4.2e6, the float sum rules have no power at all, only the integer rules on `n` remain, and the
  `sum-rule-resolution` ledger warning says so), the derived
  `covariance_inputs` (`aggregate`, `weight-products`, `events` or `insufficient`) and a CF-14 warning when a masked
  value is recoverable by subtraction.
- Event table path: `events.path` is resolved relative to the folder of the cutflow file (`base_dir` in the
  library); an absolute path or one with `..` is accepted, because the file is only hashed and read, never written.
- Library: `read_cutflow(document, base_dir)` returns the report and a view (None when rejected); act on `ok`, or
  explicitly on the complete parts of an `incomplete` document. `make_yield_table.py --cutflow` (hep-measurement)
  renders region yields from it.
- What the rules cannot catch: an undeclared weight change is seen without an event table only when it raises a
  quantity that cannot rise (a scale factor s on a step keeping a fraction f of the parent's `sumw2`: seen at least
  when s^2 f > 1, and also when s times the kept fraction of `sumabsw`, `sumw_pos`, `sumw_neg` or, for non-negative
  weights, `sumw` exceeds 1; a factor below 1, such as s = 0.95, never); the event table catches every one. `sqrt(sumw2)`
  stored as `sumw2` is caught only when wbar^2 > w_rms/sqrt(n), or, for non-negative weights, when
  sqrt(sumw2) > sumw^2. `sumw2` may fall or rise where a weight change is declared; `sumw` may rise with signed
  weights or a declared change. Bin migration between steps is not covered (fixed assignment only).
- Applicability (tool contract `contracts/tool_contracts/cutflow.json`, method `cutflow-consistency`, all warn):
  `sum-rule-resolution` (relative tolerance above 1e-3), `weight-change-detectable` (a weighted sample without event
  table), `sumw2-swap-detectable` (the swap above would pass).

## Likelihood-level combination (`combine_likelihoods.py`)

`skills/hep-statistics/scripts/combine_likelihoods.py` (hep-statistics CMB-1; NumPy and SciPy) combines measurements
of one POI at the likelihood level, with every shared systematic an exposed nuisance profiled once, jointly
([likelihood-level combination](combinations.md#likelihood-level-combination)). The combination plan
(`plan_combination`) runs first; a dataset with a likelihood counts as covariance present. Subcommands (one JSON
`--input`; `--applicability` as elsewhere):

- `combine`: the maximum of the joint profile likelihood and the interval where -ln L rises by 1/2, the profile curve,
  the nuisances at the maximum and, for parametric inputs, the Gaussian-approximation BLUE weights (information only).
- `rho-scan --nuisance NAME --rho 0,0.25,...`: the same combination at each correlation coefficient of one shared
  nuisance, with the range of the central value and of the interval width over the scan.

Inputs per dataset id (`likelihoods`): `gaussian` {value, sigma, shifts}, `asymmetric` {value, plus, minus, method,
shifts} (Barlow's likelihoods of `combine_asymmetric.py`), or `table`: a profile curve {poi, nll}, or a curve in
(POI, theta) {poi, nuisance, nuisance_values, nll, constraint_removed} with theta in units of its unit Gaussian
(cubic splines, no extrapolation). `shifts` are the linear shifts of the measured value per unit nuisance. Correlation
model (`nuisances {name: {rho, declared}}`): `nu_ik = sqrt(rho_k) theta_k + sqrt(1 - rho_k) eta_ik` with unit-Gaussian
constraints on theta_k and every eta_ik, each added once (0 <= rho <= 1; rho = 1 is one shared nuisance).

Refused (exit 1): the plan refuses; a declared correlation whose source is not an exposed nuisance of both inputs
(`curve-sum-independent`: summing curves profiles a shared nuisance separately in each input; two inputs with
statistical error s_s and a fully shared systematic s_t give (s_s^2 + s_t^2)/2 instead of s_s^2/2 + s_t^2); a shared
nuisance with rho > 0 and no matching declared correlation, or with a declared independence; a constraint counted
twice (a table with `constraint_removed` false; `check_model_card`, `stats.duplicate_auxiliary`); the same likelihood
under two ids. Failed (exit 1): an unconverged fit, an interval cut by the POI range, a nuisance at its table edge.
A rho with `declared` false is incomplete (exit 3) unless `rho_scan {name: [values]}` is attached (`rho-declared`,
calibrate; values in [0, 1], else rejected). In `combine` the nominal fit and every scan row get the failure checks and
the BLUE warning, as in `rho-scan`; the spread counts the rows whose interval is open. Negative BLUE weights warn. Conditions: `contracts/tool_contracts/combine_likelihoods.json`.

## Unfolding coverage gate (`unfolding_coverage_gate.py`)

`skills/hep-statistics/scripts/unfolding_coverage_gate.py` (hep-statistics CMB-2; standard library) gates a
regularized unfolding procedure on its coverage over a family of truths declared in advance. The toys are those of
`unfolding_diagnostics.py outer-coverage`: Poisson data at the truth through the true response (with the MC response
and the efficiency redrawn when declared), the regularization chosen inside the toy, the covariance built from the
toy's own counts. Truth t uses seeds `toy_seed(seed + t, i)`; all procedures of one run share the toys.

- `plan --bins B --truths T [--nominal C] [--alpha A] [--delta D]`: m = (B + 1) T tests and the required toys,
  max(ceil(z^2_{1-A/m} C (1 - C) / D^2), ceil(C (1 - C) / 0.01^2)); no toys.
- `gate --input F --toys N --seed S`: per bin and joint coverage at every truth, bias with its standard error, the
  one-sided Clopper-Pearson upper bound at 1 - A/m (information only), the failing tests, the smallest margin and the
  verdict. Input: `response`, `truth` (the analyst's model truth, weights of the linear methods), `truths` (at least 3
  `{name, values}`), `procedure` (`method` tikhonov or tsvd, `values`, `criterion` gcv, loo_cv, l_curve_corner or
  fixed, `undersmooth_steps`, `interval` standard or bias-corrected, `bias_correction_iterations`), optional `joint`
  (`{"rule": "inverse"}` or `{"rule": "pseudo-inverse", "rank": r}`), `rcond` (1e-12), `nominal` (0.6827), `alpha`
  (0.05), `delta` (min(0.03, 0.3 (1 - C)) `[Proposal]`), `mc_events_per_truth_bin`, `efficiency_uncertainty`,
  `covariance_omits` (as `outer-coverage`).
- `choose --input F --toys N --seed S`: the gate of each fixed setting of `procedure.values` on the same toys, the
  strongest setting that does not fail, and its gate again on independent toys (seed + 1000 + t), which decides.
- Status and exit: 0 pass; 1 `failed` (a coverage below C - delta, or no setting passes, or the verification fails);
  2 rejected input; 3 `incomplete` (every test passes with fewer toys than required: calibrate with more toys).
  Failed toys (a near-singular covariance under the inverse rule, a declared rank not available, an empty redrawn
  response column, no L-curve corner) count as not covering.
- Applicability (tool contract `contracts/tool_contracts/unfolding_coverage_gate.json`; methods
  `unfolding-coverage-toy-count`, `unfolding-coverage-gate`, `unfolding-coverage-choice`): `response-probabilities`,
  `truth-efficiency`, `truth-family-size` (>= 3 `[Proposal]`) reject; `coverage-per-bin`, `coverage-joint`,
  `setting-passes`, `verification-passes` fail; `toy-count-sufficient` calibrate (input `toys`); `delta-default` and
  `toy-failure-rate` warn.
- Library: `toys_required`, `Problem`, `Procedure`, `run_family` (additive counts of an index range; `merge_counts`)
  and `verdict`, for batch studies; `coverage_report(out)` gives the calibration record of the R8 `coverage-report`
  obligation. What it does not do: D'Agostini iterations and forward folding (their covariance is not linear in the
  counts), and systematics other than the response statistics and the efficiency scale factors.

## Robust fits and errors in variables (`robust_fit.py`)

`skills/hep-statistics/scripts/robust_fit.py` (hep-statistics MOD-6; NumPy and SciPy) over the library `robust.py` (`core/stats/robust.py`)
fits a curve y = f(x; theta) to points with known errors `sigma` (families `polynomial` in (x - x0), `gaussian-peak`
with area, mean, width and a polynomial background, `exponential`, `power-law`; analytic Jacobians, the minimizer
rescaled to the start so that tiny or huge parameters and narrow peaks fit). Subcommands (one JSON `--input`;
`--allow-outside-validated-range` and `--applicability` as elsewhere):

- `fit --loss gauss | huber | student-t`: `gauss` is the chi2 fit (Hessian interval; `gaussian-residuals` warns when
  a standardized residual is beyond the Bonferroni level 0.05). `huber` (`--huber-k`, default 1.345, efficiency 0.95
  at the Gaussian) is an M-estimator with the sandwich covariance A^-1 B A^-1, never the Hessian alone. `student-t`
  (`--nu`, default 4, fixed) is the t likelihood with scale `sigma`; its Fisher covariance is ((nu + 1) / (nu + 3)
  J'J)^-1 and the sandwich is reported beside it; the loss is not convex, so the fit also starts from the
  least-squares and Huber solutions and from least-squares fits of the points below and above the median residual
  (`unique-minimum` warns on a second minimum within 0.5 in -ln L). Robust intervals come from `--toys N --seed S`
  generated at the fit from the declared `contamination` (gaussian, student-t, or a mixture of a fraction of points
  from N(shift, width^2) in units of sigma): the studentized bootstrap interval, the toy bias and spread. Without toys
  the run is incomplete (exit 3, `interval-toy-calibrated`); toys without a declared contamination are rejected.
- `eiv`: x errors `sigma_x` and y errors `sigma_y`; the true x of each point is a nuisance profiled jointly with theta
  (chi2 with n - p degrees of freedom; York's straight-line solution for a line). No shared error scale is fitted
  (`fit_scale` is rejected: Neyman-Scott); `goodness-of-fit` warns below p = 0.001. The interval is the toy-calibrated
  one (`--toys`, Wilks not assumed) and `eiv-bias-small` warns when the toy bias exceeds 0.2 toy standard deviations
  (the order sigma_x^2 bias of a nonlinear model). Interval coverage is tested for a straight line only (study
  `robust_calibration`, configuration E); nonlinear calibration is demonstrated, not coverage-tested. The errors are
  the Gauss-Newton (expected-information) approximation of the profile curvature (York's covariance for a line).
- `outliers`: the fit (`--loss`, default gauss), then per point the standardized residual r / sqrt(1 - h), the
  leverage h, the leave-one-out residual with its p-value and the Bonferroni p (flagged below `--alpha`, default
  0.05) and the parameter shifts in standard errors. Points are never removed.

Exit codes 0 ok, 1 failed, 2 rejected, 3 incomplete. Caps: 5000 points (`fit`), 500 (`eiv`), 1000 (`outliers`),
10000 toys (partition beyond). Conditions: the tool contract `contracts/tool_contracts/robust_fit.json`; when to use
which: [likelihood fitting](likelihood-fitting.md#robust-likelihoods-and-errors-in-variables).

## Nonparametric backgrounds (`nonparametric_background.py`)

`skills/hep-statistics/scripts/nonparametric_background.py` (hep-statistics MOD-5; NumPy and SciPy) over the helpers
`nonparametric.py` (GP, P-spline and KDE engines; the GP hyperparameter posterior is `core/simcal/vmodel_infer.py`'s)
and `spurious_signal.py` (threshold, verdict and systematic of a spurious-signal scan, standard library; shared with
the choice of background function). Subcommands (one JSON `--input`; `--allow-outside-validated-range` and
`--applicability` as elsewhere):

- `gp-fit`, `spline-fit`: background = r (polynomial trend + smooth deviation) with r a fixed log-quadratic reference
  (or none), plus an optional Gaussian signal of declared mass and width; the hyperparameters are integrated over a
  posterior grid (outputs are mixtures; `yield_at_mode` for comparison only). A signal yield needs
  `--spurious-signal FILE` (else exit 3) and then carries `spurious_systematic` and `total_error`.
- `spurious-signal --method gp|spline`: yields on a background-only template over the declared masses, against the
  declared threshold (`fraction-of-data-error` or `events`; no default); refused above it; `--mc-toys N --seed S`
  for the template-statistics allowance.
- `kde`: Gaussian KDE with reflection, Silverman, Scott or fixed bandwidth, bias estimate, bootstrap covariance.

Exit codes 0 ok, 1 refused or failed, 2 rejected, 3 incomplete. Conditions: the tool contract
`contracts/tool_contracts/nonparametric_background.json`; method and rules:
[nonparametric backgrounds](nonparametric-background.md).

## `shapes.py`: signal and resolution shapes

`shapes.py` (a library, and the subcommands `evaluate`, `convolve` and `fit`, each with `--input FILE` and
`--applicability FILE`; standard library, SciPy for `voigtian`, NumPy for FFT convolution) holds normalized shapes for
signal peaks and resolutions: `make(family, params, lo, hi, options)` returns a shape whose `pdf` is normalized over the
declared range `[lo, hi]` (an end may be unbounded where the family is normalizable there; in JSON `null`, `"-inf"` or
`"inf"`) and zero outside it.

- Families: `gauss`; `crystal-ball` (one tail, option `side` low or high); `double-crystal-ball`; `voigtian` (width =
  Breit-Wigner FWHM); `breit-wigner`; `relativistic-bw` (constant or running width with Blatt-Weisskopf factors, the
  Breit-Wigner of hep-theory's [amplitudes and widths](../../hep-theory/references/amplitudes-and-widths.md), BW not pole
  parameters); `novosibirsk`; `johnson-su`; `argus` (general power p); `exponential`; `decay` (lifetime: exponential
  times an acceptance `none`, `power` or `histogram` of the true decay time, convolved with a Gaussian resolution
  `sigma_t`; `"time": "measured"` in the acceptance applies it to the measured time instead). The parameter
  conventions follow the corresponding RooFit PDFs.
- Normalization: closed form where one exists (Gaussian, Crystal Ball including the logarithmic tail at n = 1,
  Johnson SU, Breit-Wigner, exponential, decay without acceptance or with a histogram acceptance, Voigtian on the
  whole line), a series or incomplete gamma functions for Argus (any range below m0, strongly negative c included;
  quadrature over Delta u = (b - a)(b + a) / m0^2 on ranges narrower than 1e-4 u_b, checked in m), the exact integral of the interpolant for an FFT result, otherwise adaptive
  Gauss-Kronrod quadrature; the output names the method. `normalization-verified` compares it with an independent
  integral (relative 1e-8, else `failed`, exit 1); it is `not-checked` only when that integral does not converge (very
  heavy power tails on an unbounded range, such as a Crystal Ball tail with n just above 1).
- Conditions on the range: a Crystal Ball tail with n <= 1 is not normalizable on an unbounded side (rejected); on a
  bounded side any n > 0 is allowed. Moments (`evaluate` with `"moments": 1` or `2`): a tail on an unbounded side
  needs n > 2 for the mean and n > 3 for the variance (a tail on a bounded side is cut off); a Voigtian with width > 0
  and a Breit-Wigner have no mean on an unbounded range, a relativistic Breit-Wigner unbounded above a mean but no
  variance (density ~ m^-3; only a running width with l = 2 and radius 0 falls fast enough to have one); on
  a bounded range every moment exists (quadrature). A moment quadrature that does not converge gives null values and
  `moments-exist` `not-checked`, never a rejection.
- `convolve`: closed form for Gaussian with Gaussian, Breit-Wigner with Gaussian (a Voigtian) and decay with Gaussian;
  otherwise FFT on the range extended by `extend` (default 10 resolution widths; `boundary: "extend"`) or with the shape
  mirrored at the ends (`"mirror"`), zero padded (no wrap-around), cut back and renormalized on the range. The output
  records the method, boundary, extension and grid step; `fft-extension` (below 8 widths) and `fft-grid-step` (fewer
  than 10 grid steps per width) warn. The resolution is `{"sigma", "mean"}` or a shape with a finite kernel `range`.
  The FFT result agrees with direct convolution to about 1e-6 of the peak for smooth kernels; a kernel with a step (a
  one-sided resolution; `kernel_max_step` above about 0.2 in the record) limits it to about 1e-4. For an FFT result
  `normalization-verified` only re-integrates the tabulated interpolant; `normalization_grid_estimate` (trapezoid on
  the grid against every second point) estimates the error of the interpolant's integral (not the pointwise accuracy
  above), and `fft-discretization` warns above 1e-8 (use more `points`).
- `fit`: unbinned maximum likelihood of one shape (not extended) or of components with yields (extended); component
  parameters are numbers (fixed) or names in the `parameters` table. The NLL is the model-spec/1 adapter
  `shapes-unbinned` (see [model specification](#model_specpy-model-specification); `model_document()` writes the
  document; extended: the parameter-free ln n! is dropped and declared), minimized by `fit_diagnostics.newton_fit` with
  each free parameter measured in units of its estimated error (so narrow peaks such as 5.28 +- 0.002 fit as well as
  wide ones), errors from the inverse Hessian (`errors_note` says why errors are missing); `fit-converged` fails a fit
  without the verdict or with a flat direction. A minimum on a lower or upper bound of the parameter table (a signal
  yield at 0, also when started exactly at 0) is accepted by the first- and second-order KKT conditions of
  `fit_diagnostics.boundary_minimum`: the parameters within three errors of their nearer bound are fixed there, the
  others must converge, the value must not exceed the search's end value, and the derivative into the range, in units
  of the error measured one-sided from the bound, must not be below -1e-4 (evidence `kkt_at_bound`); a result that
  needs a profile scan, a step that does not move the parameter, a collapsed error at the bound, or a -ln L more than
  EDM_TOL (1e-5) lower one error (at most half the range) inside is not accepted. A
  start on a bound whose minimum lies inside restarts one error inside and converges there for yields (tested with
  440 and 20 200 events) and Gaussian locations (errors up to 1.4e4 in their own units); for the location of a
  heavy-tailed or concave shape (Johnson SU, Voigtian, Breit-Wigner, relativistic Breit-Wigner, Crystal Ball) started
  on a bound far from the data the fit can stay `failed`: start inside the range. The accepted point is a local
  minimum on the bound; a weakly active bound with a flat direction stays `failed` (use a profile scan). Accepted: status ok, `parameter-at-bound`
  warns, no Hessian error for that parameter (report a profile scan). Several near-bound parameters are tested
  together; if only some of them are active the fit stays `failed` (a limitation). Events outside the range are rejected. The
  adapter's generator draws plug-in toys for `toy_ensemble.run_model`. A lifetime fit is a fit of `decay`.

Exit codes 0 ok, 1 failed, 2 rejected, 3 incomplete (declaration or SciPy/NumPy missing). Conditions: the tool contract
`contracts/tool_contracts/shapes.json`. Detector-response line shapes (resolution, residuals, effective sigmas and
the goodness of fit beyond each join) stay with hep-detector's `calorimeter_resolution.py --shape-fit`
([resolution shape models](../../hep-detector/references/resolution-shape-models.md)); its Crystal Ball core and tails
equal these on the whole line.

## Fisher forecasts (`fisher_forecast.py`)

Question: how precisely would a planned measurement constrain its parameters, which combinations would it leave
unconstrained, and how do both change with the exposure or an external constraint? Answer with the Fisher information
at a stated parameter point theta0 (the Cramer-Rao forecast Sigma = F^-1 of the expected, Asimov, information). Every
output is labeled `projection`: a forecast, never a result (a statistical-result written from it fails the publication
gate, `gate.projection`).

- `python3 skills/hep-statistics/scripts/fisher_forecast.py forecast --spec SPEC [--poi NAME] [--k 2,4,10]
  [--toys N --seed S] [--tau-approx T] [--applicability FILE]` (needs NumPy). Spec forms: `linear-gaussian`
  (design matrix A and covariance C, exact), `jacobian-gaussian` and `jacobian-poisson` (a linearization the tool
  cannot check), `model-spec` (the model-spec/1 builtins binned-poisson and gaussian-chi2/<family>, evaluated on their
  Asimov data at theta0). Optional: `priors` (Gaussian widths added to F), `prior_ranges` (uniform-prior boxes:
  information gain sigma / sigma_prior with sigma_prior = range / sqrt(12), the simcal identifiability measures, the
  box of the degeneracy screen), `covariance_fixed` (Gaussian forms: the covariance part that does not shrink with
  the exposure; required with `--k`, no default). One convention for every Gaussian form: the given covariance
  (`covariance`, or `dataset.cov` of gaussian-chi2) is the total at the current exposure and `covariance_fixed` is
  the part of it that stays, so at k the covariance is (C - C_fixed) / k + C_fixed and the k = 1 forecast does not
  change.
- Output: F (data and fixed parts), Sigma, marginal errors (others profiled) and conditional errors (others fixed:
  always smaller; quoting them is the classic optimistic forecast), correlations, the eigen screen and degenerate
  directions (the rule of `degeneracy.py`), `expected_relative_uncertainty` of `--poi`, and `projections` at k times
  the exposure (data information times k; constraints, priors and `covariance_fixed` fixed: with statistical
  information alone this is `project_uncertainty.py`'s statistical-like class, sigma / sqrt(k)).
- Nonlinear models: the condition `asimov-quadratic` (threshold 0.1 relative, [Proposal]) compares the Asimov -ln L at
  theta0 +- 1 sigma along each eigen-direction of Sigma with 0.5; above it the run is `incomplete` (exit 3) until
  `--toys N --seed S` (model-spec form) compares every forecast error with the toy spread of the fitted estimates by
  the R1 approximation rule (`--tau-approx`, default 0.1 [Proposal]; alpha 0.05 over the m compared parameters; too
  few toys for power 0.8 is `undecided`, exit 3). When the toys disagree, `forecast_errors` are the toy spreads
  (ledger `method-switched`). Toy fits run in u = x / sigma (Fisher conditional errors, not centred; a bound maps back to itself exactly;
  once more in parameter units if that fails) and start one error inside a lower or upper bound that theta0 is on or within one
  error of; a fit failing on a bound counts only when the refit on the bound is not higher and the KKT derivative,
  in error units with the bound shifted to 0, is >= -1e-4 (so a minimum more than about 1e-4 sigma inside is refused
  whatever the parameter's unit or the bound's distance; one refit from the inward point the derivative names);
  A fit counts only when its minimum is resolved above the rounding of -ln L (position noise eps |-ln L| / step
  at most 0.01 errors) and, for the parameter-unit refit, not above the point the failed fit reached; otherwise the
  toy fails. More than 1% failed fits is `failed`. Limit: it follows the total -ln L over all bins (total counts),
  not the counts per bin. With the estimate within a few errors of 0 (background dominated, signal near 0; or an
  error much larger than 1 in the parameter's unit), some toys fail from about 1e7 total counts (1-2 in 60 at 1e7,
  1-15 in 60 at 1e8), so `--toys` reports `failed`. Above about 4e9 in |-ln L| (about 2.5e8 total counts) most toys
  fail. Accepted estimates can be up to about 0.014 errors off there (the 0.01 is a noise scale, not a bound). The
  rounding scale is |-ln L| itself, right for the two families `--toys` accepts.
  Toy estimates without spread (all equal) make the comparison `undecided`.
- Shared algebra: `fisher.py` (helper, no CLI; needs NumPy) holds `fisher_gaussian`, `fisher_poisson`, `covariance`,
  `eigen_screen` (called by `degeneracy.fisher_screen`), `correlation_measures` (called by
  `core/simcal/identify.measures`) and the toy comparison (`spread_from_sums`, `approximation_rule`). A matrix whose
  eigenvalues differ by more than 1e10 only because of the units is screened and inverted with unit diagonal; its
  `eigen` entries carry `"axes": "unit-diagonal"`.
- Design evaluation (hep-detector): `result_artifact.py --paradigm likelihood-only --label asimov` keeps the
  `projection` label; `design_estimates.py precision-from-result` reads `results.expected_relative_uncertainty` for
  `evaluate_design.py run --figure-of-merit expected-precision --fidelity F3`.
- Not covered: Fisher forecasts of other model-spec families (binned-poisson-bb, unbinned, plugins: give a jacobian
  form), systematics the spec does not declare, and anything beyond the neighbourhood of theta0 (use toys or profile
  scans, `degeneracy.py`).

## Cut correlations and factorization (`cutflow_factorization.py`)

`skills/hep-statistics/scripts/cutflow_factorization.py` (needs NumPy and SciPy; hep-statistics SEL-3) answers how the
cuts of one analysis depend on each other, from the event table of a [cutflow/1](#cutflow-format-cutflow1-contractscutflowpy)
sample. The cuts are steps (`--cuts A,B,...`, or `--step S` for every step from the base to S); the base population is
the events passing `--base` (default the root). Every step between the base and a cut must be a cut of the set, and
the event table must give each cut's predicate on every event of the base population (`flag_semantics: predicate`,
no empty flag there); otherwise the run is incomplete (exit 3). Efficiencies use the event weights at the base step
(a weight change declared at a cut warns). The topic text, with the chained factors and the factorization bias, is
hep-measurement's [correction chain](../../hep-measurement/references/correction-chain.md#factorized-efficiency).

- `n-minus-one`: eps_k = W(all cuts) / W(all cuts but k), the efficiency of each cut after all the others, with a
  [SEL-1 interval](#efficiencies-and-ratios-efficiencypy) (Wilson by default, Jeffreys, Clopper-Pearson, Wald only on
  request; a labelled one-sided bound when nothing or everything passes). Weighted events use the effective-sample-size
  method; signed weights or n_eff below 10 `[Proposal]` route to `bootstrap`. A cut whose other cuts pass no event has
  no N-1 efficiency (null, with the reason).
- `factorization`: for each pair (all pairs, or `--pairs A:B,...`) the 2x2 table in the base population, or with
  `--population others` in the events passing every other cut. It reports eps_A, eps_B, eps_AB, the correction factor
  C = eps_AB / (eps_A eps_B) = W11 W / (WA WB) with its uncertainty (delta method on log C over the four cells,
  Var(log C) = sum_c g_c^2 S_c with S_c the cell sum of squared weights; for unit weights 1/n11 - 1/nA - 1/nB +
  2 n11/(nA nB) - 1/N), the odds ratio (unweighted: conditional maximum likelihood with its exact interval, and the
  sample odds ratio W11 W00 / (W10 W01)), and a test: the two-sided Fisher exact test (unweighted) or a Wald test of
  log C = 0 (weighted). The weighted Wald test is anti-conservative just above the n_eff >= 10 `[Proposal]` route
  threshold (its size, given that the route did not fire, was 0.129 and 0.169 at nominal 0.05 for N = 200,
  pA = 0.2, pB = 0.3 and N = 1000, pA = pB = 0.1, measured in the SEL-3 review); with a smallest cell n_eff near 10,
  run `bootstrap` or raise the threshold through the applicability file. Steps without a flag column (not
  applicable) cannot be cuts or overlap regions. A pair whose C is not defined (W11, WA or WB not positive) makes the
  run fail and gets no test or decision, unweighted or weighted; the correction runs over the defined pairs. Several pairs are corrected with `--correction` (Holm by default, [multiple testing](#multiple-testing))
  at `--level` (0.05).
- `bootstrap`: the same quantities from an event-level Poisson(1) bootstrap (percentile intervals; the test p-value is
  min(1, 2 (k + 1) / (B + 1)), k the replicates of log C on the smaller side of 0); the route target for weighted events.
  When the correction factor of the observed events is not defined the run fails and no test is reported; an N-1
  estimate outside [0, 1] or outside its interval (signed weights) is warned about. `--n-boot` must be at least 100 on
  every run.
- `overlap`: the covariance and correlation matrix of the yields of several regions (`--regions`, default the region
  steps) from the event flags: Cov(W_r, W_s) = sum over events in both of w_r w_s for Poisson event counts (data, or
  `initial_count: poisson`), minus W_r W_s / N for a fixed number N of initial events. Inputs for combinations of
  regions that share events (CMB-1, MOD-7). Without event flags, or across analyses, use the Poisson bootstrap of the
  yields (UNC-2); this tool needs the flags.

How to read the result. Whenever an analysis writes a total efficiency as the product eps_A eps_B (trigger times
selection, for example), include C with its uncertainty: eps_AB = C eps_A eps_B. The test only decides whether an
extra systematic uncertainty for the non-factorization is indicated (`extra_systematic_indicated`); a test that does
not reject does not show that the cuts are independent (low power at small counts, while at large counts even tiny
deviations are rejected). Never take the uncertainty of C by adding the relative errors of eps_AB, eps_A and eps_B in
quadrature as if independent: they share events, and at independence the correct Var(log C) = (1 - pA)(1 - pB) /
(N pA pB) is far smaller (for N = 1000, pA = 0.5, pB = 0.6 the naive sum is more than three times larger; negative
test in `tests/skills/hep_statistics/test_cutflow_factorization.py`).

Measured properties (SYNTHETIC, exact summation unless stated): the Fisher p-values are super-uniform, P(p <= alpha)
<= alpha at N = 4 to 50 and alpha = 0.01 to 0.3173 (largest ratio 0.82 alpha); the Holm-corrected family of the three
pairs of three independent cuts stays at or below 0.45 alpha at N = 6 and 12, while the uncorrected family reaches
1.51 alpha. The unweighted log-scale interval of C at 68.27% CL covers 0.656 to 0.698 at N = 20 and 0.682 to 0.683 at
N = 200 (two cell configurations); the weighted interval covers 0.682 and 0.684 in 2200 toys of about 2000 events
with Gamma-distributed weights (VALIDATION HEPSTATS-SEL3-FACTORIZATION).

Applicability (tool contract `contracts/tool_contracts/cutflow_factorization.json`): `n-minus-one` (method
`n-minus-one-efficiency`: `wald-requested` warn, `weights-at-base` warn, `event-weights-positive` and
`effective-sample-size` route to `bootstrap`, `denominators-nonempty` warn); `factorization` (`cut-factorization-2x2`:
`weights-at-base` warn, the two weight routes, `delta-interval-counts` warn below 5 events in a cell `[Proposal]`,
`correction-factor-defined` fail when W11, WA or WB is not positive); `bootstrap` (`cut-factorization-bootstrap`:
`bootstrap-replicates` warn below 1000 `[Proposal]`, `bootstrap-defined-fraction` warn above 0.01 `[Proposal]`,
`estimates-inside-intervals` warn, `correction-factor-defined` fail when pairs are present);
`overlap` (`region-overlap-covariance`: `count-model-declared` warn for a simulated sample without `initial_count`,
`variances-positive` warn). Exit codes: 0 ok, 1 failed, 2 bad input or a rejected cutflow/1 document, 3 incomplete.

## `poisson_bootstrap.py`: correlation of overlapping data

The statistical covariance of measurements that share events, by the Poisson bootstrap with weights fixed by each
event's key (hep-statistics UNC-2). Replica r gives event e the weight w_er ~ Poisson(1), computed from the event key,
the namespace and r alone (scheme `blake2b64-splitmix64-poisson1/1`, specified in the module docstring), so two
analyses that declare the same scheme give the same event the same weights. `weights` needs only the standard library;
`correlate` and `covariance` need NumPy (exit 3, `missing-dependency`, without it). Method, scope and limits:
[resampling](resampling.md#overlapping-samples-the-poisson-bootstrap).

- `weights --input FILE [--replicas 10 --first-replica 0]`: input `{"scheme", "events": [{"key": {...}}]}`; prints each
  event's weights for replicas [first, first + R), its hash and the `scheme_digest` (at most 1e6 numbers).
- `correlate --input FILE [--replicas 2000 (`[Proposal]` default) --first-replica 0 --emit-replicas]`: input `{"scheme", "events": [{"key",
  "channels": {name: contribution}, "values": {name: number}}], "measurements": [...]}`; a measurement is a `sum` of a
  channel, a weighted `mean` of a value over a channel, or a `ratio` of two channels. Every replica refills every
  measurement from the weighted events, so an event in several channels is resampled once. Output: `nominal`,
  `standard_errors`, `covariance`, `correlation`, `correlation_standard_errors` ((1 - rho^2)/sqrt(R)),
  `replicas_needed`, `effective_events`, and `exact_bootstrap_covariance` (sum_e a_e b_e, the R -> infinity limit,
  for pairs of sums). `--emit-replicas` adds `replica_values` in the form `covariance` reads.
- `covariance --input FILE`: input `{"measurements": [{"name", "analysis", "scheme", "first_replica", "replicas",
  "nominal"?, "events"?, "effective_events"?}], "chain"?}`, replica values that each analysis computed by rerunning its
  whole chain (fits, data-driven backgrounds, data-derived corrections) once per replica with these weights; `null`
  marks a replica in which the measurement is undefined. Replicas are paired by index.
- Scheme (`"scheme"`): `scope` `cross-analysis` (keys: data `run` and `event`, `block` where the experiment has one,
  and `stream_policy` `physical-event` or `per-stream`; simulation `sample` and `event`; `fields` maps each role to
  the field name) or `single-analysis` (an integer `seed` and the event index: one analysis only); `namespace`
  separates independent bootstrap campaigns. Key values are integers or strings, made canonical: a canonical decimal
  string ("42", "-3") is that integer, so integer and text readings of one event agree; other integer-like strings
  ("007", "+5", "-0", " 5") and control characters are rejected, and so is a role holding integers for some events
  and other strings for others (`event-keys-declared`). In `covariance`, `bootstrap-counts-sufficient` is checked on
  the measurements that give `events` or `effective_events`; the others are listed in the ledger as without counts.
- Conditions (contract `contracts/tool_contracts/poisson_bootstrap.json`): `event-keys-declared` and
  `event-keys-unique` (reject), `bootstrap-counts-sufficient` (warn below 10 `[Proposal]` effective events),
  `replicas-defined` (fail), `covariance-positive-definite` (refuse; never repaired), `replicas-converged` (incomplete
  above the tolerance 0.03 `[Proposal]` on every coefficient's standard error; `replicas_needed` gives R),
  `same-weight-scheme` and `scheme-scope` (reject), `weights-through-chain` (declared; warns when undeclared).
  Thresholds can be overridden with `--applicability FILE`.
- Importable: `normalize_scheme`, `scheme_digest`, `event_hash`, `poisson_weight` (standard library), `event_weights`
  (NumPy array), `replica_statistics`, `replica_covariance`, `correlation_standard_errors`, `replicas_needed`.

Exit codes 0 ok, 1 refused or failed, 2 rejected, 3 incomplete (more replicas needed, NumPy missing, or a missing
declaration).

## Cutflow efficiencies (`cutflow_stats.py`)

`skills/hep-statistics/scripts/cutflow_stats.py` (needs NumPy and SciPy; hep-statistics SEL-2) reads a `cutflow/1`
document through `contracts/cutflow.py` (a rejected document is rejected, exit 2) and prints, for one sample
(`--sample`, needed when the document holds more than one data or mc sample), the conditional and cumulative
efficiency of every step with its interval, and their covariance matrices. The statistics, the formulas and the
common error of adding cumulative errors as if independent: [cutflow statistics](cutflow-statistics.md). Every
subcommand declares its applicability conditions (tool contract `cutflow_stats.json`), prints the
`assumption_ledger` and takes `--applicability FILE`. The default level is 0.6827.

- `efficiency --cutflow FILE [--sample S] [--cl CL] [--method wilson|jeffreys|clopper-pearson|wald]
  [--no-boundary-modification]`: intervals as `efficiency.py interval` for unit weights, at the effective counts for
  non-negative weights, normal (with a warning) for signed weights; `cumulative_covariance`,
  `conditional_covariance` and `yield_covariance` by the delta method (null entries with their reasons when C_ab
  cannot be derived: status `incomplete`, exit 3), `consistency` (the telescoping check). Routes in-process to
  `efficiency-toys` (unit or constant weights, a step may be undefined) or `efficiency-bootstrap` (weighted, small
  effective sample size).
- `efficiency-toys --cutflow FILE [--n-toys N] [--seed S]`: multinomial toys over the cells of the tree, kept when
  every step is defined; covariance and correlation conditional on that. Unit or constant weights only.
- `efficiency-bootstrap --cutflow FILE [--n-boot B] [--seed S]`: Poisson(1) bootstrap of the event table
  (percentile intervals, not clipped); without an event table the run is `incomplete` (exit 3).

Caps: `--n-toys` and `--n-boot` from 100 to 10^6 and 10^5. Exit codes: 0 ok; 1 failed (non-finite output); 2 rejected
input; 3 incomplete (also toys whose cells cannot be formed without the event table).

## 2D look-elsewhere (`look_elsewhere_2d.py`, `euler_characteristic.py`)

`skills/hep-statistics/scripts/look_elsewhere_2d.py` (hep-statistics TST-5; NumPy) gives the global p of the maximum
of a 2D scan from background-only toy fields of the same scan (`toy_fields` in the JSON input, or a `.npy` array
`toy_fields_npy`, shape toys x n1 x n2) and the observed maximum or field. `--applicability` as elsewhere; declare
`toys-under-null` when the toy fields repeat the whole scan under the background-only hypothesis.

- `euler`: the Vitells-Gross Euler-characteristic expansion for the declared `local_null` (`chi2` with `dof` s, or
  `q0`), N1 and N2 fitted at `thresholds` (default `[1, 2]`; two solved, more by generalized least squares) with
  their covariance, the global p, its error from that covariance, the trials factor and `trials_method`
  `euler-characteristic`. Routes to `brute`: `local-null-covered` (one-sided fields with s >= 2), `grid-resolution`
  (lag-1 correlation of the statistic at least 0.8 along each axis, [Proposal]), `local-null-marginal` (fraction of
  points above each fitting level within 10% of the null tail, [Proposal]; low counts), `global-p-range` (above 0.1),
  `expansion-toy-check` (calibrate: the expansion against the toys at the observed maximum when 10 or more toys reach
  it, else at the highest level with 10 exceedances, by the R1 approximation rule; sigma ignores the covariance of the
  fit and the toy count, about 1% either way; tau 0.20 at p <= 1e-2 to 0.15 at p = 0.1; fewer than 100 toys leave it
  undecided, exit 3).
  `coefficients-identified` (a non-positive N2 or singular design) fails the run (exit 1).
- `brute`: k/n of the toy maxima with the exact interval (`tail_estimation.toy_tail`); no exceedance gives the 95%
  bound and a warning (`observed-within-toy-reach`).

Exit codes 0 ok, 1 failed, 2 rejected, 3 incomplete. Conditions: the tool contract
`contracts/tool_contracts/look_elsewhere_2d.json`.

`euler_characteristic.py` (helper, no CLI; hep-statistics TST-5; NumPy imported when used) holds the one
implementation: the Euler characteristic V - E + F of a thresholded grid (the full rectangle, boundary included), the
chi2 and q0 Euler-characteristic densities, the fit of N1 and N2 and its covariance, the expansion with its error, the
grid and marginal checks and the run-time toy check. `global_significance.py` uses it for the `euler_characteristic`
block of its 2D scans with one selection variant (q0 field, levels 1 and 2), a cross-check beside its toys.

## Cut optimization (`cutflow_optimize.py`)

Statistics of a cut optimization on a `cutflow/1` document (hep-statistics SEL-4): figures of merit, the choice among
candidate steps and the control of the optimization bias. The search over cut values may be run elsewhere
(hep-computing, hep-ml); the candidates are steps of the cutflow, for a 1D scan a nested chain in scan order. The rules
are those of hep-measurement's [selection optimization without
bias](../../hep-measurement/references/analysis-design.md#selection-optimization-without-bias). Needs NumPy.

- `scan --cutflow FILE --candidates S1,S2,... [--fom asimov-z|s-over-sqrt-s-plus-b|punzi|expected-limit]`: s (signal
  samples, `process_role` signal by default) and b (background samples, plus `--data-sample` counts) at every
  candidate with MC errors from `sumw2`; s/sqrt(b), s/sqrt(s+b), the Asimov significance (with `--sigma-b-rel` the
  background-uncertainty form of `sensitivity_and_gof.py asimov-z`), the Punzi figure (`expected_bands.py`,
  `--punzi-a`, default 5) and the median expected CLs limit on the signal strength (exact enumeration of
  `expected_bands.py`, b <= 200). The MC error of the signal efficiency and of the Punzi figure is binomial (passing
  and failing events of the denominator step) only where the denominator is the candidate or one of its ancestors
  and no signal sample declares a `weight_change` after it on the path; elsewhere the denominator is treated as fixed,
  and `signal_efficiency_error_form` names the reason (`weight-change-on-path`, `denominator-not-ancestor`); the
  fixed-denominator form can understate the error when a few heavy failing events dominate. The best candidate (optionally
  after `--smooth W`), the plateau within `--plateau` (default 0.95) of the best, and `--choose plateau` for its middle
  candidate. With two or more candidates the result is evaluated on the sample it was chosen on and carries
  `optimization_label: optimization-biased`, which `result_artifact.py` turns into the sticky artifact label
  (unresolved at the publication gate) until a completed `holdout` output (status ok, a held-out figure) of the same
  cutflow document (sha256), the same candidates and the same choice procedure (figure of merit, `--sigma-b-rel`,
  `--punzi-a`, best choice without smoothing, efficiency denominator, samples), raw or the artifact written from it,
  is attached with `--applicability` evidence `{"for": "optimization-bias", "ref",
  "sha256"}` (ref relative to the `--applicability` file's folder). Any other evidence for `optimization-bias` (a
  `calibrate` output, another cutflow or candidate list, a file that is not an output, a hash mismatch) is rejected
  (exit 2). The check guards against mistakes, not against forgery: a hand-edited output with a recomputed hash is
  not detected (user-declared evidence is not signed). A holdout of a single candidate is never evidence (it makes no
  choice), and no evidence is accepted with `--optimized-elsewhere`; so `--optimized-elsewhere`, `--smooth`, `--choose
  plateau`, `--fom expected-limit` and an unrouted `scan-s-over-sqrt-b` always keep `optimization-biased`. The scan's `chosen_fom` stays the same-sample value; the
  held-out value is in the evidence.
- `scan-s-over-sqrt-b`: the choice by s/sqrt(b), which is valid only for s << b and b >> 1 (b = 100, s = 100 gives 10
  against Z_A = 8.8). When the smallest b over the candidates is below 10 or the largest s/b above 0.1 (both
  `[Proposal]`), it routes to `scan` with the Asimov significance (`method-switched`).
- `holdout ... [--folds K --single-split --split-seed N]`: needs the event tables. Events go to folds by
  sha256 of the event key and the seed; each fold is evaluated at the choice made on the other folds (K-fold
  cross-validation; `--single-split`: one held-out fold). No optimization bias; the same-sample value is printed beside.
  The value estimates the performance of the procedure (a choice made on (K-1)/K of the events, or on half), not the
  value of the full-sample choice. Without `key_columns` the key is the row index and the folds follow the row order
  (`fold_keys`). `holdout` and `calibrate` repeat the best-candidate choice without smoothing and reject `--smooth`
  and `--choose plateau`.
- `calibrate ... [--n-boot 2000 --seed N]`: full-procedure calibration (as `global_significance.py` repeats the choice
  among selection variants inside every toy): a Poisson(1) bootstrap of the event tables with the optimization inside
  every replicate; the bootstrap optimism E[F_r(c_r) - F(c_r)] of the figure, s and b is subtracted, and the
  distribution of the chosen candidate gives the uncertainty of the location of the optimum. The correction is
  approximate and under-corrects: the replicates share the sample's noise (in the SEL-4 review probe it removed about
  55-60% of the bias of s and b; Z_A +2.7% became +0.8%), and for Z_A it also contains the plug-in bias of the
  non-linear figure under resampling. It is therefore not evidence that lifts `optimization-biased`; use `holdout`.
- Blinding: only simulated samples are read by default. `--data-sample` is checked, advisory only, by
  `core/blinding/optimization.py` against the steps the cutflow masks as blinded (a step-level declaration: the other
  steps count as not blinded) and `--project`'s blinding block (its `blinded` observable IDs are matched against step
  names; IDs that name no step and `regions` are not evaluated and judge no step, and are reported in
  `blinding_check` and the ledger evidence as `policy_unmatched` and `regions_not_evaluated`, with `not_checked`);
  data in a blinded step is refused (exit 1), data in a step nothing judges is warned; the samples read are in the ledger item `optimization-samples`.
- Applicability (tool contract `contracts/tool_contracts/cutflow_optimize.json`): `fom-mc-precision`,
  `background-mc-events`, `optimization-bias-calibrated`, `optimization-samples`, `fold-background-mc-events`,
  `bootstrap-replicates`, `replicates-defined` (warn); `s-over-sqrt-b-background`, `s-over-sqrt-b-signal-fraction`
  (route to `scan`). Exit 0 ok, 1 refused (blinded data), 2 rejected, 3 incomplete (missing yields, missing or
  unreadable event tables, a zero signal yield at the denominator with `punzi`, an internal error).

## Cutflow comparison and synchronization (`cutflow_compare.py`)

`skills/hep-statistics/scripts/cutflow_compare.py` (standard library only; hep-statistics SEL-6) compares two samples
of one `cutflow/1` document (`--cutflow`, with `--sample-a`, `--sample-b` unless the choice is unique) or one sample
of each of two documents (`--other`), step by step; documents are read through `contracts/cutflow.py` (a rejected
document is rejected, exit 2), steps are matched by name and must have the same parent on both sides. The conditional
efficiency of a step is taken relative to its nearest ancestor with counts on both sides. Every subcommand declares
its applicability conditions (tool contract `cutflow_compare.json`), prints the `assumption_ledger` and takes
`--applicability FILE`. Exit codes: 0 ok (a failed sync or a disagreeing comparison is a result, not an error);
2 rejected input; 3 incomplete. Tracing the cause of a difference (definitions, code) is hep-computing's and
hep-measurement's work.

- `stepwise --cutflow FILE [--other FILE] [--level 0.05] [--correction holm|bonferroni] [--steps S1,S2]`: data versus
  simulation, or any two independent samples. Compares conditional efficiencies, never cumulative yields; Fisher's
  exact test per step for unit or constant weights on both sides, otherwise a normal test with the delta-method
  variance [C_kk - 2 eps C_rk + eps^2 C_rr] / W_r^2 (C_rk from `sumw2`, the declared weight products or the event
  table; a weight change without either leaves the step null and the run `incomplete`); Holm (default) over the
  steps. A step after a zero count is null with `undefined: n_parent=0`; masked steps are listed and skipped.
  Conditions: `samples-unpaired` (samples of the same kind sharing at least half of BOTH tables' events,
  0.5 `[Proposal]`: route to `paired`; data and `mc` are never paired automatically; overridable with a
  justification; equal keys are taken as the same events, so two independent same-kind samples keyed by row
  index are paired without a warning: keep the unpaired test with that override), `event-keys-not-paired` (keys
  found in both tables but not paired: different kinds or an overlap below the threshold: warn),
  `samples-independent` (declared, warn, when pairing cannot be checked), `effective-sample-size` >= 10
  `[Proposal]` (warn).
- `cumulative ...`: a stepwise comparison of cumulative yields double counts (Cov(E_j, E_k) = E_k (1 - E_j) / n_0
  for nested steps); it always routes to `stepwise` (`cumulative-steps-correlated`, not overridable).
- `paired ...`: the same events under two selections (event tables, matched by key columns): among the events that
  pass the reference step in both, b pass the step only in A and c only in B; exact McNemar (b against
  Binomial(b + c, 1/2)) with Holm over the steps. Without event tables on both sides: `incomplete`. Treating such
  pairs as independent samples overestimates the variance of the difference for positively correlated pairs.
- `sync --tolerance-count N | --tolerance-fraction F [--max-listed 1000]`: two frameworks on the same events. The
  outcome is deterministic, so a discordant event is a difference of definition or code, never a fluctuation: the
  verdict compares b + c (and (b + c) / (a + b + c)) at every step with the pre-registered tolerance and lists the
  discordant events by key; an event missing from one table fails every step there. The exact McNemar p is printed
  as a secondary check of a systematic pass-rate difference only: b = c = 500 gives p = 1 while the sync has failed.
  Without event tables on both sides it routes to `sync-counts`.
- `sync-counts --tolerance-count N | --tolerance-fraction F`: |n_A - n_B| per step (fraction of max(n_A, n_B)),
  no statistical errors; this is only a lower bound on b + c, warned (`event-level-agreement-unverified`).
- `published --cutflow FILE [--recast NAME] [--published NAME] --tolerance-fraction TAU [--alpha 0.05]`: a recast
  (`mc`) against a published cutflow (`published`): a step agrees when |eps_rec - eps_pub| <= TAU eps_pub +
  z_{1-alpha/(2m)} sigma (m steps compared, Bonferroni), sigma from the recast's statistical error and the published
  uncertainties read as nested statistical errors, Var = [s_k^2 (1 - 2 eps) + eps^2 s_r^2] / Y_r^2 (declared
  condition `published-uncertainty-statistical`; without stated uncertainties only the recast's error enters,
  warned). TAU is fixed before the comparison (the recasting validation of
  [recasting toolchain](../../hep-theory/references/recasting-toolchain.md) quotes 10-20% per step for a fast
  simulation). Ratios of cumulative efficiencies are printed for reading only. With no comparable step the run is
  `incomplete` (`agrees: null`). Example:
  `examples/recasting/published_cutflow.json` (synthetic).
## Choice of background function (`background_functions.py`)

`skills/hep-statistics/scripts/background_functions.py` (hep-statistics MOD-3; NumPy and SciPy) over the helper
`background_families.py` (the parametric families, their bin integrals, nesting and Poisson fits; the module also
holds the forms of `tail_extrapolation.py` and `discrete_profile.py`, kept as they were, which those tools import) and `spurious_signal.py` (MOD-5's verdict and
systematic). A function is `{"family", "order"}`: `expo-poly` (exp of a polynomial in u), `power-law` (x^-(p1 + p2 ln
x + ...)), `dijet` (3 to 5 parameters, z = x / sqrt_s), `ua2`, `bernstein` (orders 0 to 12), `exp-sum`, `landau`.
Subcommands (one JSON `--input`; `--allow-outside-validated-range` and `--applicability` as elsewhere):

- `order-select --order-test f-test|wilks`: Poisson fits of the candidates in the order given; each consecutive pair is
  tested (F from the Poisson deviances, or Wilks); the first function whose test against the next does not reject
  at the declared `alpha` is selected. Non-nested pairs (different families), irregular pairs (`exp-sum`: the extra
  amplitude on its boundary, the extra slope not identified) and expected counts below 10 `[Proposal]` route to
  `order-toys` (run when the input has `toys`, else exit 3). An input with a `signal` is refused: a with/without-peak
  comparison is a Davies problem, not an order selection.
- `order-toys`: the same sequence with toys at the smaller function's fit (plug-in): nested pairs by P(q >= q_obs),
  non-nested pairs by toys under each function, both tails reported (as `model_comparison.py non-nested`); toy
  p-values (1 + k + f) / (n + 1).
- `spurious-signal`: each candidate fitted as signal plus background to a background-only template at the declared
  masses, against the declared threshold (no default); candidates above it are rejected, the accepted ones carry
  max |S_spur| as `systematic`; `--mc-toys N --seed S` for the template-statistics allowance (scaled-Poisson
  fluctuations of the template; a failed toy fit is retried once from the background-only fit, and a candidate with
  more failed toys than `toy-failures-max`, 0.02 `[Proposal]`, is not measured; an allowance reaching the threshold
  fails the run); without `template_variance` the MC error is null and `template-mc-error-negligible` must be
  declared; refused when no candidate passes.
- `signal-fit --spurious-signal FILE`: yield, Hessian error, local significance at the declared mass (chi2_1; the
  global p-value is `look_elsewhere.py` or `global_significance.py`), `spurious_systematic` and `total_error`; without
  the file exit 3; a function above its threshold is refused.
- `discrete-profile --spurious-signal FILE --coverage-toys N --seed S`: envelope over the accepted candidates with
  the declared `penalty_per_parameter` (no default), its interval at `cl` and `total_interval` with the largest
  spurious signal of the candidates; coverage toys from each candidate at mu-hat; without the scan or the toys exit 3;
  a coverage clearly below nominal - delta fails (exit 1).

Exit codes 0 ok, 1 refused or failed, 2 rejected, 3 incomplete. Conditions: the tool contract
`contracts/tool_contracts/background_functions.json`; method and rules:
[choice of background function](nuisance-modeling.md#choice-of-background-function).

## Data-driven backgrounds (`data_driven_background.py`)

`skills/hep-statistics/scripts/data_driven_background.py` (hep-statistics MOD-7; standard library, `--cutflow` of
`kappa` needs NumPy and SciPy) gives the likelihood forms of data-driven background estimates. The practice (why the
joint fit, kappa, negative estimates) is in hep-measurement's
[background estimation](../../hep-measurement/references/backgrounds.md#statistical-treatment-of-data-driven-estimates);
region definitions and selections come from hep-measurement. Intervals are profile-likelihood intervals at `--cl`
(default 0.6827; -2 Delta ln L = z^2, Wilks), with every nuisance profiled and the convergence verdict of
`fit_diagnostics.py` reported for the estimate and both endpoints; estimates are never truncated.

- `abcd --counts nA,nB,nC,nD --signal sA,sB,sC,sD --kappa K --kappa-rel-unc R --kappa-source mc|validation|sideband`:
  joint four-region Poisson likelihood, `b_A = kappa b_B b_C / b_D`, signal `mu s_X` in every region, kappa
  log-normal (R > 0 required). Output `mu` (estimate, interval, `significance` = sqrt(q0) with the sign of mu, the
  profiled yields) and `region_by_region` (the subtraction that ignores contamination, for comparison).
  `--counts blind,nB,nC,nD`: the target is `background_A`, predicted from B, C, D at `--blind-mu` (default 0).
- `kappa --yields FILE | --cutflow FILE --pair X:Y --source ...`: kappa = (A D)/(B C) with Var(ln kappa) = sum S_c /
  W_c^2, a test of kappa = 1 (Fisher exact for counts, Wald for weighted yields), `detectable_deviation` (the factor
  detected with 80% power at `--level`), `extra_systematic_indicated`, and `for_abcd` (the values for `abcd`). The
  yields file is `{"regions": {"A": n or {"sumw", "sumw2"}, ...}}`; with `--cutflow`, A = both cuts pass (the odds
  ratio of `cutflow_factorization.py factorization`).
- `transfer --n-cr N` with one source of alpha (`--alpha` and `--alpha-rel-unc`; `--sr-width`/`--cr-width`;
  `--mc-sr W,S --mc-cr W,S`) or `--sidebands LO,HI,LO,HI --signal-window LO,HI --n-left N --n-right N --shape
  flat|linear`: `background_SR` with `sigma_stat` (alpha^2 n_CR, or the linear coefficients), `sigma_transfer` and
  `components_abs` (MC statistics, `--syst NAME=REL`, `--shape-rel-unc`, or the linear-minus-flat shape term), and the
  exact (Garwood) statistical interval. With `--n-sr`: `signal_gaussian`, or at low counts the routed `on_off` result.
- `on-off --n-on N --n-off N --alpha A [--alpha-rel-unc R]`: `signal` (s with its interval) and `significance`
  (sqrt(q0); equal to `li_ma_significance.py` for exact alpha). At low counts prefer `li_ma_significance.py
  --exact-conditional` or toys for the p-value.
- `matrix-method --n-tight N --n-loose-not-tight N (--real-eff R,S | --real-counts K/N) (--fake-eff F,S |
  --fake-counts K/N)`: `traditional` (inversion, its event weights and delta-method error) and `likelihood` (fakes in
  the tight sample >= 0, r and f constrained; the primary `estimate`).
- `fake-factor --n-anti N (--fake-factor F --fake-factor-rel-unc R | --fake-counts T,A) [--prompt P
  --prompt-rel-unc R]`: `traditional` F (N - p) and `likelihood` (fakes >= 0; the primary `estimate`).

Applicability (tool contract `contracts/tool_contracts/data_driven_background.json`; thresholds `[Proposal]`,
overridable with `--applicability`): `abcd` rejects kappa without uncertainty (`kappa-uncertainty`), refuses an empty
control region (`control-regions-nonempty`, exit 1), warns without contamination unless `no-signal-contamination` is
declared, below 10 counts (`asymptotic-counts`) and on a negative mu (`estimate-nonnegative`), and fails when a
nuisance fit does not converge (`fit-converged`); `kappa` fails without four positive yields (`kappa-defined`) and warns
when the test does not reject but detects only deviations above a factor 1.25 (`independence-test-power`); `transfer`
warns without a shape term (`shape-term`) and routes to `on-off` below 10 counts (`gaussian-counts`; also with
`--n-cr 0` when alpha is known; a non-positive two-sideband estimate there is refused, `routable-transfer`, exit 1;
with linear coefficients of opposite signs the excess linear variance enters alpha's width, `sideband-extrapolation`
warns), and warns below 10 control counts (`control-counts`: the Gaussian sigma_stat is not valid there, use
`stat_interval_exact`);
`matrix-method`
rejects r <= f and warns when r - f < 0.1 (`efficiency-separation`); `fake-factor` rejects a fake factor without
uncertainty. `fit-converged` also fails when an endpoint search does not converge or -2 Delta ln L re-evaluated at
an endpoint is not z^2 within 1e-3; a nuisance minimum on the boundary lambda = 0 of a region with no events (ON/OFF
with n_on = 0, ABCD with n_A = 0) is valid and recorded as `boundary-minimum` (only that face is recorded; yields
of non-empty regions approach 0 in log space as limits, unrecorded); an interval that reaches the lower bound 0 of a
non-negative target carries `at_bound`. After the interval search the profile is scanned on 13 points over the
interval plus one point beyond each end (a quarter of the interval width out); a point below the minimum restarts the minimization (twice at most), and if one remains
`fit-converged` fails. The scan is a heuristic: it sees a missed minimum only where the profile lies below it at one of
those 15 points (a narrow dip between them or a basin beyond the margins is not seen), so it does not prove a global
minimum. Very small control counts can end `failed` (never a wrong `ok`), and at such inputs the verdict can depend on
the warm start of the nuisance fits. On the low-count two-sideband route with a large folded relative width of alpha
the interval is conservative and approximate (wide and asymmetric). Coverage and bias are checked in the study of
VALIDATION HEPSTATS-MOD7 at the counts it states. Exit codes: 0 ok, 1 refused or failed, 2 rejected input, 3
incomplete. Tests:
`tests/skills/hep_statistics/test_data_driven_background.py`; bias and coverage study:
`docs/dev/hep-statistics-plan/studies/MOD-7/` (development record; source repository only).

## Effective likelihood for weighted MC (`template_fit.py eff-fit`)

hep-statistics MOD-1. `template_fit.py eff-fit --input F [--mc-bootstrap R --seed S]` fits template yields to binned
data with the Argüelles-Schneider-Yuan effective likelihood as the MC-statistics term, against the naive fit
(templates exact). Input as `wbb-fit` (counts, `{"sumw", "sumw2"}`, optional shape and normalization nuisances), plus
`"weights": "signed"` with an optional `"sumw_neg"` per bin, event-level templates `{"events": {"bin": [...], "w":
[...]}}`, and `"mc_rules"`: `net_weight` `reject` (default) or `merge`; `mixed_sign` `reject` (default) or
`moment-match`; `empty_bin` `mean-weight` (default) or `merge`. Output: `effective_likelihood` and `naive` yields with
Hessian errors and diagnostics, `error_inflation_eff_over_naive`, `mc_handling` (rules, merged bins, mixed-sign and
empty bins, Kish entries per template), `assumption_ledger`; with `--mc-bootstrap`, `mc_bootstrap` (the spread of the
naive yields over Poisson-bootstrap replicas of the MC at fixed data, and its quadrature sum with the naive error).
`eff-toys --input F --toys N --seed S [--mc-fluctuation scaled-poisson | bootstrap]` gives bias, pull width and
1-sigma coverage of both fits with the MC redrawn; pulls and coverage leave out fits with a yield on its bound
(`boundary_fits`, `pulls_used`), so they are conditional on being off the boundary, and the warn condition
`boundary-fits` fires when a template's boundary fraction in the effective-likelihood fit exceeds the binomial error of a 1-sigma coverage. Assumes independent bins and data counts; errors are symmetric
Hessian errors (unreliable near a boundary). Use `bb-fit` (unweighted) or `wbb-fit` (positive weights, effective-count
Barlow-Beeston) for the profiled per-bin nuisances; `eff-fit` for weighted MC without per-bin nuisances, for signed
templates under declared rules, and for bins without MC. Exit 0 ok, 1 fit failed, 2 rejected (including a reject
condition), 3 missing declaration. Caps as `wbb-fit` (templates <= 6 (o), bins <= 60 (o), nuisances <= 8 (o));
event-level templates at most 200000 events, `--mc-bootstrap` 20 to 5000 replicas.

## Cut variations (`cutflow_stats.py variation`)

`skills/hep-statistics/scripts/cutflow_stats.py` (needs NumPy and SciPy; hep-statistics SEL-5) tests whether the shift
of a result under a cut variation is statistical. The statistics, the input document and the conditions:
[cut variations](cutflow-statistics.md#cut-variations).

- `variation --variations FILE` or `variation --cutflow FILE --sample DATA --mc-sample MC --nominal STEP --varied
  STEP,... [--cut-value STEP=VALUE ...]`: per variation the shift, its statistical error (Barlow's subset form
  sigma_sub^2 - sigma_full^2 for nested selections, per part; sigma_1^2 + sigma_2^2 for disjoint ones; the bootstrap
  correlation for overlaps), z and the two-sided p-value (`tests`); for three or more cut values the generalized
  least squares slope test with the subset covariance (`trend`); the `decision` (decisive test, level, the variations
  listed as systematic with their reasons). Routes in-process to `variation-bootstrap` when a precondition fails
  (inefficient estimator, dependent complement, sigma_sub not above sigma_full, overlap correlation unknown).
- `variation-bootstrap` (same inputs, `--n-boot B --seed S` for `cutflow/1` event tables): the same tests from
  Poisson-bootstrap replicas (UNC-2 weights; replicas are result values, see the reference); without replicas or event
  tables the run is `incomplete` (exit 3).

Exit codes: 0 ok; 1 failed (non-finite output); 2 rejected input; 3 incomplete. Conditions: the operations
`variation` and `variation-bootstrap` of `contracts/tool_contracts/cutflow_stats.json`.
## Systematic templates (`syst_templates.py`)

`<plugin root>/skills/hep-statistics/scripts/syst_templates.py` turns raw systematic variations into the templates of
a binned likelihood and shows what each treatment does to the result (hep-statistics MOD-2; standard library only).
The template set is a `likelihood_limits.py shape-limit` input (bins `n`, `b`, `s`, optional `mc_stat`; nuisances
`background_norm`, `signal_norm`, `background_shape`, `signal_shape`; optional `correlation`). Every shape nuisance
and every `hi`/`lo` normalization must name its `interpolation` (shapes `code0` or `code4p`, `hi`/`lo` `code0`,
`code1` or `code4`); an undeclared code is rejected. Operations that change the set print it as `shape_input`, which
`shape-limit` and `model_adapters.shape_spec` (the model-spec/1 binding) read unchanged. The fits are those of
`shape-limit`'s model (mu >= `--poi-lower`, default 0), on the Asimov data set at `--asimov-mu` (default 1) or on the
observed counts (`--compare-on observed`); each comparison reports mu_hat and the Hessian sigma_mu with and without
the treatment, and the change in units of sigma_mu.

- `fit`: mu_hat and sigma_mu of one set. When a nuisance has a piecewise interpolation (`code0`, `code1`) also `mu_errors`: `minus` and
  `plus`, the distances at which -ln L, minimized over the nuisances, lies 1/2 above its minimum. They exist too where the best fit lies on
  the kink at theta = 0 and there is no Hessian error (`sigma_mu` null, warning `no-error`). Where the up and down sides of such a kink have
  errors that differ by more than 10 % `[Proposal]`, the warning `two-errors` gives both (`sigma_mu_sides`), because sigma_mu lies between
  them: quote `minus` and `plus`. A side is null where mu reaches `--poi-lower` first (`minus_at_bound`), or
  where a fit at fixed mu could not be certified (warning `error-side-missing`; 0.1 % of the sides in random sets). Usually a second for a
  few nuisances, for eight about half a minute, in rare cases more than a minute.
- `positivity`: the minimum expected content of each sample in each bin over the box |theta| <= A (A the declared
  bound, else `--range`, default 5 `[Proposal]`), per nuisance and jointly. The shape shifts are additive and
  separable, so the joint minimum is exact. It also gives `safe_symmetric_bound`, the largest box in which every
  content stays positive. Example (from the spec): nominal 1, up 15, down 0.5 with `code4p` reaches -0.111 at theta =
  -1/3; with down 0.05 a single shape stays positive up to about 11 times the nominal.
- `smooth --nuisance N --method poly|kernel`: smooths the relative variation (up - nominal) / nominal and the down
  side with a weighted polynomial (`--degree`, 0 to 5) or a Gaussian kernel in the bin index (`--bandwidth`, in bins).
  The weights come from `up_err`/`down_err`, the MC errors of the variation, which are required. The run records the
  method and its parameters. When the raw variation departs from the smoothed one beyond those errors (chi2 with n -
  trace(S) degrees of freedom, p below 0.01 `[Proposal]`), the smoothing removed a real shape: that nuisance keeps its
  raw templates. One ledger item covers all smoothed nuisances (the smallest p, with each nuisance's p and those kept
  raw). A smoothed content <= 0 fails (`template-nonnegative`), never clipped.
- `symmetrize --nuisance N --method average|mirror-up|mirror-down|larger-side|one-sided`: `average` gives nominal +-
  (up - down) / 2. It is refused when up and down move the same way in more than half of the total shift, because
  averaging would cancel the effect, and for a one-sided variation (one side under 5% `[Proposal]` of the total shift,
  for example down = nominal), because averaging would halve it. Both checks are global over the template: a variation
  that is one-sided bin by bin (up moves only some bins, down only others) passes them and is still averaged; use
  `one-sided` or keep the raw templates for it. `larger-side` mirrors the side with the larger total |shift|, chosen
  for the whole template and never bin by bin. The mirror methods warn unless `symmetric-effect` is declared. A
  two-point variation (`"two_point": true`) takes only `mirror-up` or `one-sided` (down = nominal). A mirrored content
  <= 0 where the nominal is > 0 fails and is never clipped.
- `prune`: decides with impacts by refit on the Asimov data set: each nuisance is fixed at +-1 with the others
  refitted, and the POI shift is divided by sigma_mu. Nuisances below `--impact-threshold` (0.05 `[Proposal]`) are
  candidates. The decision uses the impact on the result, never the template size. The pruned and the full set are
  then fitted on the analysis data. If mu_hat or sigma_mu moves by more than 0.1 sigma_mu `[Proposal]`, the pruning is
  not adopted and the full set is the result. Decisions on observed data (`--decision-data observed`) need the
  declaration `pruning-frozen-before-unblinding`.
- `decorrelate`: builds one set from eras (`{"eras": {...}, "systematics": [...]}`). Each systematic has an
  `era_correlation` in the vocabulary of `systematics[].era_correlation` of the measurement spec. The value comes from
  the input or, by name, from `--measurement-spec`. `correlated` gives one nuisance over all eras, `uncorrelated` one
  per era, and `partial` one per era with constraint correlation `rho`. The output gives the result under the declared
  scheme, under all-correlated and all-uncorrelated, and a `--rho-scan` for partial systematics. Channels and
  experiments are not handled here: that needs a contract change of the measurement spec. For correlated measurements
  combined at the likelihood level, the rho scan of `combine_likelihoods.py` applies.
- `morph --target T --method vertical|horizontal|moment|quadratic`: interpolates between template points (`edges`, and
  `templates` with `value`, `counts`, `errors` or `unweighted: true`) and never extrapolates (one parameter: outside
  the range of the points; two coefficients: outside their convex hull). `vertical` interpolates bin contents
  linearly. `horizontal` interpolates the quantile functions (Read 1999). `moment` interpolates the mean and width and
  shifts and scales each neighbour (Baak et al. 2015). `quadratic` is EFT morphing in one or two coefficients: it
  solves b, I and Q per bin and prints them as `eft_scan_input` for `eft_scan.py`. Closure: every interior point is
  left out and morphed from the others. The chi2 with the template errors gives a p-value per point (Bonferroni over
  the points; fail below 0.01 `[Proposal]`), and the nearest template without morphing is reported beside it. Without
  a closure point the run is incomplete (exit 3). A moving peak does not close under `vertical`; use `horizontal` or
  `moment`.

Guard and bound: at every parameter point (mu, theta) a fit evaluates, the total mu s + b of every bin must be > 0 (>=
0 where the nominal background is 0) and every normalization factor > 0; deliberately stricter than spec 3.7, every
sample must also keep a content > 0 in each bin where its nominal is > 0. A failing point gives `failed` (exit 1) and
is never clipped. `positivity` checks the samples and factors (with mu >= 0 their positivity implies the total's).
`--nuisance-bound A` declares the parameter-space restriction |theta| <= A and needs the declaration `nuisance-bound`;
the ledger records it as `declared`. Applicability (tool contract `contracts/tool_contracts/syst_templates.json`):
`interpolation-declared`, `nuisance-bound-declared`, `pruning-frozen-before-unblinding`, `era-correlation-declared`
and `target-inside-range` reject; `expected-yield-positive`, `fit-converged`, `template-nonnegative` and
`morphing-closure` fail; `variation-two-sided` and `variation-not-one-sided` refuse; `smoothing-keeps-shape` and
`pruning-poi-change` route to `fit`; `poi-shift-small` and `scheme-sensitivity` warn above 0.1 sigma_mu `[Proposal]`;
`symmetric-effect` warns; `closure-point-available` calibrates. Exit codes: 0 ok, 1 failed or refused, 2 rejected
input, 3 incomplete. Guidance: [nuisance modeling](nuisance-modeling.md#smoothing-symmetrization-and-pruning).

## Multi-era joint fit (`multi_era_fit.py`)

`skills/hep-statistics/scripts/multi_era_fit.py fit --input SPEC.json [--cl C ...] [--model-out FILE]
[--applicability FILE] [--status LABEL]` (hep-statistics DOM-2; standard library, the `split_consistency.py` step
needs NumPy and SciPy) fits one truth spectrum (`poi.kind: bins`, the Phi_j) or one normalization of a declared shape
(`poi.kind: normalization`) to all eras at once. It consumes the stacked response of hep-detector's
`skills/hep-detector/scripts/mix_period_responses.py stack` (`kind: stacked-response`; it never rebuilds per-era
responses): with `weights_applied` true the per-era acceptance and collection time are already in the blocks,
otherwise `exposure` (the same weights JSON as the stacking step) supplies them; both, or neither, is rejected
(`exposure-applied-once`). Inputs: `counts` and optional `background` per era (reco bins), `era_nuisances`
(required; an explicit `[]` fits without era nuisances, the merged fit, and warns `no-era-nuisance`; a list:
`name`, `era_correlation` correlated | uncorrelated | partial, or `systematic` naming a `measurement_spec` entry whose
`era_correlation` and `effect: normalization` it takes; `constraint` gaussian | free; `width` (one number or one per
era); `eras`; `correlation` for partial), `consistency` (`mode` gaussian (default, the per-era fits) or unbinned
(TST-1, with `events`, `seed`, `statistic`, `resamples`)). The model is a `model-spec/1` card (one channel per era,
code-4 normalization factors, Gaussian constraints; a partial scheme enters as Cholesky components of D rho D),
written with `--model-out` and fitted with the `core/stats/intervals.py` engines.

Order: the declaration checks, then split consistency (written to the ledger; `split-consistency` warns below its
threshold 0.01 `[Proposal]`, the level given to `split_consistency.py`), then always the joint fit with era nuisances:
there is no merge option, since merging on the test's outcome would be a pretest estimator. Output `results`
(per POI: `estimate`, `sigma` = half-width of the 68.27% profile interval, `sigma_hessian`, `intervals` per `--cl`),
`era_nuisances_fitted` (value, sigma, pull), `consistency`, `covariance` (inverse Hessian), `model` and the
`assumption_ledger`. Conditions (tool contract `multi_era_fit.json`): `exposure-applied-once`,
`era-correlation-declared`, `era-correlation-positive-definite` and `truth-bins-identified` reject;
`era-normalization-identifiable` refuses (a free nuisance on every era leaves the common normalization undetermined);
`no-era-nuisance` warns (an empty `era_nuisances`); `free-era-nuisance` warns (that era's normalization
information is lost); `split-consistency` and `asymptotic-counts` (below 10 expected events in a bin `[Proposal]`) warn; `boundary-minimum`, `fit-converged`,
`hessian-pd` and `profile-bracketed` fail; `regular-mle` refuses (an estimate on a bound: use a boundary-aware
construction). In the linear-Gaussian limit an era-2 shift delta moves the POI by w2 delta, w2 =
(sigma_2^2 + sigma_era^2)^-1 / [sigma_1^-2 + (sigma_2^2 + sigma_era^2)^-1]. Exit codes: 0 ok, 1 failed or refused,
2 rejected input, 3 incomplete (split consistency could not run: `split-consistency-not-run` without NumPy or SciPy,
`split-consistency-failed` when it ran and gave no p-value, e.g. rejected input or a timeout; the joint fit is still
reported). With fewer than two testable eras the test is not attempted (a warning). Guidance:
[time-series inference](time-series-inference.md#multi-era-joint-fits).

## Neutrino-oscillation statistics (`oscillation_stats.py`)

`skills/hep-statistics/scripts/oscillation_stats.py` does inference on oscillation parameters. The probabilities come
from hep-theory's `neutrino_oscillation.py` (three flavours in vacuum or constant-density matter, which needs NumPy) or
from the closed two-flavour formula sin^2 2theta sin^2(1.267 dm2 L / E). The constructions are those of
`core/stats/intervals.py` and the toys are those of `core/stats/toy_ensemble.py`. The input (`--input`) is a JSON
object. `channels` lists the channels. Each channel has a `probability` (`{"kind": "two-flavour", "mode":
"appearance"|"disappearance"}` or `{"kind": "three-flavour", "from", "to", "antineutrino", "density_g_cm3", "ye"}`),
a `baseline_km`, and `bins`. Each bin has `energy_gev` (or `energies_gev`, which are averaged), `unoscillated`,
`background` and an integer `observed`. `parameters` lists the parameters, each with `name`, `value`, `role`
(`poi`, `nuisance` or fixed), optional `lower`/`upper`, and an optional Gaussian `constraint` (`sigma`, `observed`).
The two-flavour parameters are `sin2_2theta` and `dm2`. The three-flavour parameters are `theta12`, `theta13`,
`theta23`, `delta_cp`, `dm21` and `dm31` (`angle_unit` deg or rad). `signal_norm` and `background_norm` are optional.
The expected count is signal_norm u P + background_norm b.

- `interval --points N --toys T --seed S --ensemble KIND [--poi-range LO HI] [--theta-gen JSON]`: a Feldman-Cousins
  interval of one parameter, built by `run_neyman` with multistart fits: four phases of a free `delta_cp`, and the
  mirrored start 90 deg - theta23 (pi/2 - theta23 in rad) of a free `theta23`. `delta_cp` is periodic. It is
  unbounded in the fit (the likelihood is periodic in it), and bounds on it are refused. The grid covers exactly one
  period [LO, LO + 360) in deg, or [LO, LO + 2 pi) in rad, with no duplicated endpoint, and any other range is refused (`periodic-grid-one-period`). The
  accepted set is reported as arcs on the circle (`accepted_set.arcs`; an arc with `wraps: true` passes through LO,
  and `to_unwrapped` gives its end beyond the period). A free mass splitting, in which -ln L has a minimum per
  oscillation period, is scanned over its bounds in steps of 0.2 in the phase dm2 L / E, for the data, the Asimov data set and the
  toys; at the lowest minima of the scan the other parameters are fitted before the full fits start. Above 4,000 points
  (about 250 periods) the steps are longer and the warning `splitting-scan-coarse` asks for bounds. A free `theta23` is fitted from both octants, and the
  `octant` block gives the two minima (fitted from several starts per octant). When they differ by less than 0.5 in
  -ln L `[Proposal]`, the octant is not resolved and the run warns (`octant-resolved`). An unresolved octant can give
  an accepted set of two runs, one in each octant. `minimum_at_octant_boundary` names an octant whose minimum lies on
  45 deg, meaning it has no interior minimum. `--theta-gen` (plug-in only) must be a JSON object of free, unscanned
  parameters with finite values inside their bounds. Anything else is rejected (exit 2). The Wilks chi2_1 set on the same grid is printed under
  `not_used.wilks_set` as a comparison only.
- `mass-ordering [--toys T --seed S --ensemble KIND]`: the test of the normal against the inverted ordering. The
  statistic is T = 2 (NLL_IO - NLL_NO). The inverted hypothesis mirrors `dm31` (a constraint on `dm31` constrains
  |dm31|), and every free (non-fixed) parameter is refitted under each hypothesis. T0 of each ordering is computed from its Asimov data
  set. The output gives the Gaussian-limit p-values from N(+T0, 2 sqrt T0) under NO and N(-T0, 2 sqrt T0) under IO
  (Blennow, Coloma, Huber and Schwetz 2014), and `median_sensitivity` (sqrt T0). sqrt T0 is the median sensitivity of
  that approximation, never the observed significance. Without toys, `gaussian-limit` calibrates and the run is
  incomplete (exit 3). With toys, the NO ensemble uses seed S and the IO ensemble seed S + 1. p_inverted is
  P(T >= T_obs | IO), p_normal is P(T <= T_obs | NO), and the toy tails are compared with the approximation by the R1
  rule (`gaussian-limit`; undecided with fewer than 10 toys in a tail). A resolved ordering, where no toy of the other
  ordering reaches T_obs, therefore gives an incomplete run (exit 3), with the toy bound (`upper_bound_95`) and the
  approximation's value side by side. The Gaussian approximation is not offered as a route for such runs. Any failed
  toy fit is counted and also makes the run incomplete. A toy-failure fraction above 1% additionally warns. The
  acceptance study is
  `docs/dev/hep-statistics-plan/studies/DOM-6/` (source repository).
- `raster --dm2-values LIST --mixing-range LO HI --mixing-points N --toys ...` and `global-scan` (same options): two
  different questions. `raster` gives a one-parameter Feldman-Cousins interval of sin^2 2theta at each fixed dm2.
  `global-scan` gives the joint two-parameter Neyman region in (sin^2 2theta, dm2), with toys at every grid point
  (`minimum-inside-dm2-grid` warns when the best dm2 lies on the grid edge). dm2 is undefined at zero mixing, a
  Davies case: every dm2 has the same likelihood there, so the no-mixing line is accepted or rejected as a whole. The
  toys of every grid value use the same seed stream (common random numbers), so neighbouring acceptances are
  correlated. The cost is about G T (G + 1) fits for G grid values and T toys. It is printed as `cost`, and a scan
  above 5,000,000 fits `[Proposal]` is rejected. Never read one output as the other.
- `pull-covariance --input F`: the pull (nuisance-parameter) and covariance forms of chi2 for linear shifts
  (`observed`, `prediction`, `stat_sigma` or `stat_covariance`, and `shifts` with `up` and optional `down`). The
  two forms are equal by the Woodbury identity when the shifts are linear, the errors Gaussian and the pull priors
  unit Gaussian. The output gives both values, their difference, and the pulls with their posterior errors.
  Asymmetric shifts break the identity: `linear-in-pulls` warns, and a piecewise-linear pull fit is added.

Applicability (tool contract `contracts/tool_contracts/oscillation_stats.json`): `periodic-grid-one-period` and
`covariance-positive-definite` reject. `fit-converged` fails. `gaussian-limit` calibrates. `octant-resolved`,
`asymptotic-counts`, `toy-failure-rate`, `minimum-inside-dm2-grid`, `linear-in-pulls` and `gaussian-errors`
(declarable) warn. Exit codes: 0 ok, 1 failed, 2 rejected input, 3 incomplete (no toys where they are required, or
three-flavour probabilities without NumPy). Physics of the probabilities:
[neutrino oscillations](../../hep-theory/references/neutrino-oscillations.md).
## Combination of p-values (`combine_pvalues.py`)

`combine_pvalues.py {fisher,brown,stouffer,tippett,bonferroni,hmp} --input FILE [--applicability FILE]` and
`combine_pvalues.py toys --input FILE --statistic {fisher,stouffer,tippett,hmp} --toys B --seed N` (skill script,
hep-statistics TST-4; `brown`, `hmp` and `toys` need NumPy and SciPy, imported when used, the others the standard
library) combine the p-values of L separate tests into one test of the global null. `--input`: the format of
`multiple_testing.py` (`pvalues`, `dependence`, `sidedness`, `correlation`) plus `weights` (Stouffer; positive, in
the order of `pvalues`). `fisher`: -2 sum ln p against chi2 with 2L degrees of freedom. `brown`: Brown's scaled
chi-square with Cov(-2 ln p_i, -2 ln p_j) from the Hermite (Mehler) series under the declared Gaussian correlation
(one- or two-sided; series remainder reported). `stouffer`: sum w z / sqrt(w^T R w). `tippett`: 1 - (1 - p_min)^L
(the Sidak adjustment of the smallest p, `multiplicity.py`). `bonferroni`: min(1, L p_min). `hmp`: Wilson's
Landau-corrected harmonic mean p-value (`scipy.stats.landau`, location ln L + 1 - gamma + ln(pi/2), scale pi/2).
`toys`: (1 + #{T_b >= T_obs}) / (B + 1) over B in [99, 1000000] toy families z ~ N(0, R), seeded
`numpy.random.default_rng(N)`. Declared conditions (`contracts/tool_contracts/combine_pvalues.json`):
`p-values-in-unit-interval` (reject p outside (0, 1], every operation), `likelihood-combination-unavailable` (warn
unless declared, every operation), `fisher-independence` (route to `brown`), `brown-dependence-model`,
`stouffer-dependence`, `tippett-dependence`, `hmp-independence`, `toys-dependence-model` (route to `bonferroni`),
`stouffer-one-sided` (route to `fisher`), `hmp-number-of-tests` (L >= 10 `[Proposal]`, route to `tippett`). Each
operation visited along a route records its own ledger items; `route` lists the operations. Exit codes: 0 ok; 2
rejected input; 3 incomplete (NumPy or SciPy missing, declaration missing). Which method answers which question, and
the dependence rules: [combining p-values](multiple-testing.md#combining-p-values).
## State-space models (`state_space.py`)

`skills/hep-statistics/scripts/state_space.py smooth --input SERIES.json [--cl C ...]` and `test --input SERIES.json
--component C --toys N --seed S` (hep-statistics DOM-3; standard library) fit a linear Gaussian state-space model to a
series with known errors: components `level` (random walk), `slope` (local linear trend), `ar1` or `ou` (stationary red
noise, the models of `periodicity_scan.py`) and `irregular` (extra white noise), each variance and `phi` or `tau`
fixed or `"free"`; `initial` diffuse (default; exact diffuse likelihood of the augmented Kalman filter) or fixed
(initial level and slope as ML parameters). `smooth`: ML hyperparameters (every subset of free variances at 0 is a
candidate; a bound is accepted only as a valid boundary minimum), the filtered and smoothed components and signal with
standard deviations and intervals, standardized innovations with the Ljung-Box test, and the zero-noise reference
(`core/stats/change_point.py` weighted fit). `test`: the likelihood ratio of a zero variance of the component against
a free one, its null distribution from plug-in toys of the null fit (`p = (1 + #{LR* >= LR}) / (1 + N)`, failed toy
fits counted as exceeding), the pile-up fraction of the toys and, only for a stationary component with fixed
dynamics, the unused `1/2 chi2_0 + 1/2 chi2_1` reference.

Conditions (tool contract `state_space.json`; thresholds `[Proposal]`): `times-ordered` rejects;
`measurement-errors-independent` (off-diagonal correlation of a given covariance above 0.05) and
`gaussian-measurement-errors` (given counts below 20: a non-Gaussian state-space method is needed, not shipped)
refuse; `fit-converged` and `boundary-minimum` fail; `variance-on-boundary` and `hyperparameters-known` warn;
`residual-whiteness` warns below p = 0.01 (the p-value in the ledger); `residual-whiteness-strict` fails only under a
strict threshold declared in advance (default 0); `test` also: `boundary-null-calibrated` calibrates (the toy p-value
replaces the reference, `method-switched`; without `--toys` incomplete) and `toy-fits-converged` fails above 1% failed
toy fits; a failed `test` run reports `p_value` null (the computed value as `p_value_not_a_result`). Caps: 20000
points (validated range), 10000 toys (not overridable). Exit codes: 0 ok, 1 failed or refused, 2 rejected input, 3
incomplete. Guidance: [state-space models](state-space-models.md).
## Full-sky anisotropy (`sky_anisotropy.py`)

`skills/hep-statistics/scripts/sky_anisotropy.py` (hep-statistics DOM-1; NumPy, imported when used) works on a
HEALPix exposure map. Design guidance (estimand, exposure methods, spurious modulations, the right-ascension analysis)
is in hep-measurement's [cosmic-ray measurements](../../hep-measurement/references/cosmic-ray-measurements.md#anisotropy).

Exposure-map format `sky-exposure-map/1` (a JSON object; other tools may read it, for example a point-source
analysis): `format` (that string), `nside` (a power of 2, at most 64), `ordering` (`ring`, the HEALPix RING numbering
of Gorski et al. 2005; `nested` is rejected), `frame` (a non-empty name such as `equatorial`; the events must be in
the same frame), `exposure` (12 nside^2 values, finite and >= 0, the relative directional exposure of each pixel on
any common scale; 0 is outside the field of view; at least one > 0), and optional `provenance`, `description` and
`exposure_unit` strings. Pixel p has centre (theta, phi), theta = 90 deg - latitude, phi = longitude, and area
4 pi / (12 nside^2) sr; the exposure is constant over a pixel. Importable helpers for other tools:
`read_exposure_map`, `pix2ang_ring`, `ang2pix_ring`, `pixel_vectors`, `real_ylm`, `bin_events`,
`isotropic_directions`, `pair_counts`.

- `map --exposure-map FILE`: validates and describes the map (sky fraction, uniformity, pixel area);
  `exposure-provenance` warns when the map states no provenance. With `--ground-latitude-deg A --max-zenith-deg Z
  --nside N --out FILE` it writes the declination-only exposure of an Earth-fixed detector with full duty cycle
  (Sommers 2001, arXiv:astro-ph/0004016 pp. 6-7), a planning model.
- `multipole --exposure-map FILE --events CSV --lmax L [--method joint|inverse-exposure] [--toys N --seed S]`: the
  events (`--lon-column`, `--lat-column`, default `ra_deg`, `dec_deg`) are binned into the map's pixels; an event in a
  pixel without exposure is rejected. `joint` (default) fits all real harmonic coefficients a_lm with l <= L together
  with the exposure (Billoir and Deligny 2008: a = K^-1 b, b_lm = sum_p n_p Y_lm(u_p), K = sum_p omega_p Omega Y_lm
  Y_l'm'). L has no default: declare it before looking. The dipole d = sqrt(3) (a_11, a_1-1, a_10) / a_00 is
  conditional on L; the fit is repeated at L - 1 and L + 1, and `lmax-sensitivity` warns when the dipole at L + 1 shifts
  more than isotropy allows (p < 0.01 `[Proposal]`). The shift at L - 1 is reported, not judged: it says that l = L is
  needed. The shift chi2 uses the covariance difference of the nested fits. With
  `--toys` it is calibrated with the same isotropic toys as the amplitude (`p_toys`, the p that is checked; at least
  99 toys are needed to reach 0.01). Without toys its `p_gaussian_limit` is valid only in the Gaussian limit: at
  1000 events on a partial sky (Sommers map at latitude -35 deg, zenith 60 deg, nside 8, L = 2), the smaller of the
  two shift p-values is below 0.01 in 7.2% of isotropic skies against about 2% nominal (DOM-1 review). `gaussian-limit` warns when sigma(a_00) / a_00 of the joint fit is above 0.03 `[Proposal]`. The dipole
  is a ratio to a_00, so its Gaussian-limit covariances and the chi2 p without toys are then unreliable.
  `inverse-exposure` is Sommers' estimator 3 sum(u / omega) / sum(1 / omega), valid only with exposure in every
  pixel: on a partial sky it ignores the multipole coupling and fails (`multipole-coupling`, exit 1). A singular
  coupling matrix fails (`coupling-matrix-regular`); `coupling-conditioning` warns above a condition number of 1e6
  `[Proposal]`. `coupling.dipole_error_growth` gives the dipole error at each lmax up to L relative to lmax 1, per
  component and along the worst direction, and `dipole-error-growth` warns when the latter exceeds 10 `[Proposal]`: for
  latitude -35 deg and zenith angles up to 60 deg it is 5.9 at L = 3, 16 at L = 4 and 124 at L = 6, where the condition
  number is still below its limit. Covariances are Gaussian-limit (at isotropy and at the fitted intensity).
  `sigma_component_rms_isotropic` = sqrt(tr C / 3) is the rms of the three component standard deviations at isotropy.
  It is not the standard deviation of the amplitude, which is Rice-like and biased upward. The isotropy p-value of the
  dipole amplitude uses the analytic law |d|^2 N / 3 ~ chi2(3) only for a uniform full-sky exposure with at least 100
  events (`analytic-null`); otherwise it needs `--toys` (isotropic skies on the same map with the observed number of
  events, multinomial pixel counts, generated through `core/stats/toy_ensemble.py run_model` as a plug-in ensemble),
  and without toys the run is incomplete (exit 3) with no p-value: the Rayleigh form is never used on a non-uniform
  exposure. p = (k + F + 1) / (N + 1), with k toys at least as large and F failed toys; the exact (Clopper-Pearson)
  interval of k / N is computed for any N up to the cap.
- `correlation --exposure-map FILE --events CSV --scales-deg PSI... --toys N --seed S`: pair counts within each
  declared scale (cumulative) against isotropic skies drawn as continuous directions on the map; per scale the toy
  mean and the local p of an excess, and the global p of the smallest local p over the scales from the same toys (the
  trials of the scale scan). `scale-above-pixel` warns when a scale is below the pixel size.

`multipole --upper-limit-cl CL` (optional, `--method joint` only) adds `amplitude_upper_limit`: the upper limit on
|d| from `intervals.py` `norm_upper_limit` (above) with the isotropic-null covariance of d, the dipole direction a
nuisance, power-constrained at the expected limit. It is a Gaussian-limit result (`gaussian-limit`) and is
conditional on lmax. Declare before looking that the limit is reported whatever the isotropy p-value
(flip-flopping). Without the flag no limit is computed, and the output is unchanged (`upper_limit` with `computed`
false). Never quote a symmetric Wald interval on the amplitude. Exit codes: 0 ok; 1 failed (also an arithmetic error inside
the computation, reported as JSON with `failure` `arithmetic-error`); 2 rejected input; 3 incomplete (the p-value
needs toys, NumPy missing, or the applicability declaration missing). Tool contract: `contracts/tool_contracts/sky_anisotropy.json`.
## Low-background and rare-event searches (`rare_event_limits.py`)

`skills/hep-statistics/scripts/rare_event_limits.py` gives the limits of searches with a handful of events and a
background that is not known well enough to subtract. The input of `max-gap` and `optimum-interval` (`--input`) is a
JSON object: `window` [lo, hi], `events` (energies, every one inside the window), and `signal_spectrum`, either
`{"energies": [...], "rates": [...]}` (dR/dE at increasing energies that cover the window, linear between nodes, any
units) or `{"from": "dm_direct_rate", "output": <the JSON of hep-theory's dm_direct_rate.py>, "exposure": <kg day>}`.
The optional `signal_per_unit` (expected signal events in the window per unit of the signal parameter; computed for
`dm_direct_rate` input, per cm^2 of sigma_n) converts the limit on mu, the expected number of signal events in the
window, into a limit on the parameter.

- `max-gap [--cl CL]`: Yellin's maximum gap (Phys. Rev. D 66, 032005 (2002)). The events are mapped to the signal
  cumulative fraction u = F(E); the largest gap, window edges included, holds x = mu g expected signal events, and the
  limit solves C0(x, mu) = CL with Yellin's closed form. With no events it is -ln(1 - CL) (2.303 at 90%). The
  alternating sum is formed in log space and summed in decimal arithmetic when its cancellation needs it, so it holds
  up to 10000 events (mu up to 200000). Standard library only.
- `optimum-interval [--cl CL]`: Yellin's optimum interval. C_max = max_n C_n over the largest intervals with at most n
  events, and mu is excluded when C_max exceeds C_max-bar(CL, mu). C_n and C_max-bar come from Monte Carlo on the
  registered grid of mu (0.5 to 51.65; steps of 0.05 below 5 and 3% above), two independent toy sets per grid value
  (20000 toys each, seed 202669599). The registered table `assets/rare_event_limits_cmax.json` (CL 0.9 and 0.95) is
  recomputed at run time and compared (`calibration-table-match`: a difference fails). The limit is the first excluded
  grid value, conservative by at most one grid step; the interpolated value is shown beside it. A limit outside the
  grid fails (`limit-inside-grid`, exit 1). A failed run prints no `upper_limit`; its value is under `not_used`. The calibration's coverage error sqrt(CL (1 - CL) / 20000) is printed. Needs
  NumPy (without it: incomplete, exit 3).
- `calibrate [--cl CL ...] [--toys K] [--seed S] [--mu-max M]`: the C_max-bar table; at the registered seed and toy
  count it reproduces the registered asset. At least 1000 toys (`calibration-toys`).
- `rolke --n N (--b B [--sigma-b SB] | --off M --tau T) [--efficiency E [--sigma-eff SE] | --eff-trials M
  --eff-passed K] [--cl CL] [--toys T --seed S --ensemble KIND --poi-range LO HI --points N]`: the Rolke-Lopez-Conrad
  profile-likelihood interval (Nucl. Instrum. Meth. A551 (2005) 493) of a signal count with a background from an OFF
  count or a Gaussian measurement and an efficiency from a binomial count or a Gaussian measurement. The interval is
  {s >= 0 : 2 (NLL_p(s) - NLL_p(s-hat)) <= z^2}, z = Phi^-1((1 + CL) / 2), with the fits of `core/stats/intervals.py`.
  Every fit takes the exact minimum (closed form in b, bisection in e). `replaced_fits` counts the numerical fits that
  did not converge or stopped more than 1e-5 in the NLL above it, for the asymptotic interval, the toys' generation
  points and the toy construction (the last also as `rolke_exact_minimum` in `fit_diagnostics.events`); a run that
  stops prints no counts. An NLL without a finite minimum stays a failed fit.
  Below 10 expected events `[Proposal]` (`asymptotic-counts`) the asymptotic interval needs calibration: with
  `--toys` the engine's Feldman-Cousins construction on the same model replaces it (method switched, its ledger
  included); without toys the run is incomplete (exit 3) and the asymptotic interval is printed under `not_used`.
  `ensemble-consistency` is `not-checked` when the declared ensemble can give toys as constant as the inspected ones at
  every grid value with probability 1e-3 or more (for example e = 1 with all trials passed, or 2 toys); note and
  evidence state the bound p^(T - 1), p the probability of the counts in one of the T toys.
- `discovery --b B [--sigma-b SB] [--z Z] [--power P] [--signal-per-unit S]`: the smallest signal that reaches Z (3 by
  default) with probability P. A known background uses the exact Poisson tail of `expected_bands.py`; with
  `--sigma-b` only the median (P = 0.5) is defined, the Asimov signal with Z_A(s, b, sigma_b) = Z of
  `sensitivity_and_gof.py` (G. Cowan, 2012 note, eq. 20; other P rejected; `asimov-discovery-counts` warns below
  b = 10). A known-background discovery reached with at most 2 events warns (`discovery-few-events`).
- `neutrino-fog --input F`: the median discovery limit against exposure for a signal and an irreducible background
  (`signal_per_unit_exposure`, `background_per_exposure`, `background_uncertainty` fractional, increasing `exposures`,
  at least 3, optional `z`) and the index n = -(d ln sigma_DL / d ln exposure)^-1 (O'Hare, Phys. Rev. Lett. 127,
  251802 (2021)): about 1 background free, about 2 Poisson limited, above 2 the fog, where the background uncertainty
  stops the gain from exposure. Below the Asimov threshold the exact known-background tail is used and the change of
  method is reported (`method_changes_at`). Counting only: spectral discrimination between signal and the neutrino
  background is not modelled.

The Yellin methods never subtract the background (the ledger says so), need the signal's spectral shape, give upper
limits only and never a discovery claim; their coverage is a property of the ensemble. Do not mix them with
known-background methods in one result without saying so; with a background model that is trusted, a likelihood
with that background is more powerful. These two rules are printed with every Yellin result (`statement`); the tool
cannot enforce them. Applicability (tool contract `contracts/tool_contracts/rare_event_limits.json`):
`events-inside-window`, `calibration-toys`, `median-only-with-uncertainty` and `exposure-grid` reject;
`registered-calibration`, `calibration-table-match`, `limit-inside-grid` and `fit-converged` fail; `asymptotic-counts`
calibrates; `discovery-few-events`, `asimov-discovery-counts` and `background-uncertainty-negligible` warn; `no-background-subtraction` is
recorded in every Yellin ledger. Exit codes: 0 ok, 1 failed, 2 rejected input, 3 incomplete. The acceptance study is
`docs/dev/hep-statistics-plan/studies/DOM-5/` (source repository). Measurement side (exposure, efficiencies, the
neutrino backgrounds): hep-measurement's
[rare-event measurements](../../hep-measurement/references/rare-event-and-neutrino-measurements.md).
## Flavour and angular analyses (`amplitude_and_angular.py`)

`<plugin root>/skills/hep-statistics/scripts/amplitude_and_angular.py` (hep-statistics DOM-9; NumPy and SciPy
imported when used) runs four inferences of flavour physics on supplied events; each prints JSON labeled
`[General method]` with an assumption ledger. Guidance: [flavour and angular analysis](flavour-and-angular-analysis.md).

- `amplitude-fit --input F`: coherent amplitude fit of per-event component amplitudes (`data` and `mc`, `re` and `im`
  arrays of events x components; the first component is the reference, `c = 1`). The normalization is the MC
  integral matrix `M`; the covariance is statistical (inverse Hessian, or the weighted forms below) plus the
  MC-integration term from the per-MC-event influence on the estimate, reported separately and in the total, also
  for the fit fractions, magnitudes and phases. `multistart` and `start_box` start the fit from several points.
  `parameters` is the first-order bias-corrected estimate (data and MC parts of the O(1/N) bias, subtracted; the
  covariances and derived quantities follow it through J = 1 - db/dtheta); `parameters_mle`, `uncertainty_mle` and
  `bias_correction` (b, its parts, `max_abs_bias_over_error`, J) are reported beside it; `"bias_correction": false`
  reports the MLE; no correction with sWeights.
- `moments --input F`: weighted means of Legendre (cosine variables) and Fourier (angles) product terms, the density
  coefficients `<g> / int g^2` with their covariance, after declared foldings (`if_negative` with `negate` or
  `shift`); a term odd under a folding is rejected.
- `tagging --input F`: tagging efficiency, per-event dilution from the calibration `p0 + p1 (eta - eta_ref)`,
  effective tagging power with statistical and calibration errors and, with `asymmetry`, the dilution-corrected
  asymmetry of `(1 + q D A) / 2`.
- `time-fit --input F`: tagged decay-time fit of `S`, `C` (any of `tau`, `dgamma`, `dm`, `A_dg` can be freed) with a
  Gaussian resolution in closed form and an acceptance of the measured time (the `decay` acceptances of `shapes.py`);
  the mistag calibration stays at its central values and is propagated by the Jacobian of the estimates
  (`uncertainty.calibration`). With `dm` and `S` or `C` free, `dm` is scanned over the start +- 3 / `tau` and the lowest
  minimum found there is given; `dm_search` gives the scanned `window`, one more point `point_near_zero` (0.01 / `tau`, with `S` free) and
  the other minima with their -ln L above it. If -ln L is lowest where no minimum exists
  (`dm` to 0 with `S` beyond all bounds) or parameters are degenerate, the fit fails (exit 1) without uncertainties:
  take `dm` out of `free` and give its known value.

Weights (`weights`, not for `tagging`): `none`, `known` (sandwich covariance) or `sweights` from declared
discriminant densities (the stacked estimating-equation covariance of Langenbruch, the one of the unbinned adapter);
the naive inverse weighted Hessian is never reported. Applicability (tool contract
`contracts/tool_contracts/amplitude_and_angular.json`): `weights-declared`, `amplitudes-valid`, `mc-weights-positive`,
`components-independent`, `variables-in-range`, `fold-preserves-term`, `tags-valid`, `mistag-in-unit-interval`,
`calibration-covariance-valid`, `events-inside-range`, `parameters-in-domain`, `acceptance-measured-time` and
`dilution-nonzero` (tagging with `asymmetry`; time-fit with S or C free) reject;
`fit-converged` and `normalization-verified` (relative 1e-8) fail; `mc-integration-share` (above 0.25 of the
statistical variance `[Proposal]`), `effective-sample-size` (below 100 effective events `[Proposal]`) and
`physical-boundary` (|A| > 1, or S^2 + C^2 > 1 at the estimate: no boundary is imposed) warn;
`sweights-factorization`, `sweights-shapes-fixed` and `no-tagging-asymmetry` are declarations that warn when not
declared. The model-spec/1 adapters `amplitude-mc` and `tagged-decay-time` are registered when the script is
imported. Exit codes: 0 ok, 1 failed (a fail condition, or a numerical failure with its reason), 2 rejected
input, 3 incomplete (declaration, NumPy or SciPy missing).
## Matrix element method (`matrix_element_likelihood.py`)

`skills/hep-statistics/scripts/matrix_element_likelihood.py` (hep-statistics MOD-8; NumPy and SciPy) over the library
`matrix_element.py` (`core/stats/matrix_element.py`) fits the per-event matrix element likelihood
P(x | theta) = sum_k f_k integral |M_k|^2 eps W dy / sigma_k with the acceptance normalization sigma_k over the
reconstruction window. Families `breit-wigner`, `angular-afb`, `exponential`, `flat` (one parton-level variable, up to
3 processes); a Gaussian transfer function whose scale `tf.scale` and shift `tf.shift` are constrained nuisances
(`scale_uncertainty`, `shift_uncertainty` required). Per-event integrals: randomized quasi Monte Carlo (the
simulator-inference engine's scrambled Sobol points, rotated per event and replica; `--points` 32, `--replicas` 8,
`--integration-seed` 1), a transfer-function channel and a Breit-Wigner channel per resonance (balance heuristic).
Fits and the Wald interval come from `intervals.py` on the model-spec binding (an opaque model); the profile interval
uses the same conditional fits with Brent's method to 1e-3 sigma. Subcommands (one JSON `--input`;
`--allow-outside-validated-range` and `--applicability` as elsewhere):

- `fit`: `{"model", "events"}`; MLE, Wald and profile interval of the POI (`--cl`), the integration bias
  (1/2) sum (sigma_i / P_i)^2 (`integration-precision` fails above 0.05 `[Proposal]`), the normalization change under
  doubled quadrature panels in units of -ln L (`normalization-precision` fails above 0.01), a refit with independent
  integration points (`integration-seed-stability` fails above 0.1 sigma), `poi-interior` and `asymptotic-events`
  (below 100 events) warn. `--closure-toys N --seed S` refits N samples generated at the fitted point
  (`acceptance-closure` calibrates by the R1 approximation rule, tau = `--closure-tolerance` toy sd, default 0.1:
  holds when |bias| <= tau + 1.96 sigma_comb and (1.96 + 0.84) sigma_comb <= tau, about 800 toys; a bias beyond or an
  undecided closure is incomplete); without it the run is incomplete (exit 3). More than 1% failed closure toys
  fails (`closure-toy-failures`).
- `closure`: `{"model", "n_events", "truth"}` with `--toys N --seed S`: bias, its standard error, toy sd, pull mean
  and width, the fraction of Wald intervals covering the truth; `closure-unbiased` fails on a bias beyond tau + 1.96
  sigma_comb, `closure-decided` makes an unresolved closure incomplete (exit 3, result inconclusive),
  `closure-toy-failures` fails above 1% failed toys, `enough-toys` warns below 800.
- The closure toys keep the transfer-function constraint centres nominal: their pull width and Wald coverage are
  conditional on that and are no coverage check when the transfer-function uncertainties are comparable to the
  statistical error.

`events-in-window` and `tf-nuisances-profiled` reject; `tf-exact` warns unless declared (both uncertainties 0).
Exit codes 0 ok, 1 failed, 2 rejected, 3 incomplete. Caps: 20000 events and 1024 points x replicas (o), 2000 closure
toys (partition beyond). Conditions: the tool contract `contracts/tool_contracts/matrix_element_likelihood.json`;
the method, its normalization and its relation to NSBI: [matrix element method](matrix-element-method.md).

## Shared implementations (R5b)

Code that several tools had copied lives once in a helper (hep-statistics R5b); each tool keeps its CLI, its input
checks and its output, unchanged bit for bit (golden tests against the code before the merge):

- `mcmc.py` `random_walk_metropolis(logp, x, lp, steps, rng, propose, keep_from=, inside=)`: the fixed-kernel
  random-walk Metropolis loop of `propagation_fit.py` (posterior), `metropolis_posterior` of the module
  `core.simcal.interval` and `bayes_diagnostics.py demo-sampler`. A proposal outside `inside` is rejected without a
  density call or a uniform draw. Bit for bit for the posterior's `burn_fraction` in [0, 1) (the `demo-sampler`
  command always burns 1000 steps); a negative `burn_fraction` is not checked and now raises `ValueError` (before R5b
  it gave a padded posterior). The general sampler stays `metropolis_chain` (adaptive burn-in).
- `_poisson.py` `asimov_q0_counting(s, b, variance=None)`: the Asimov discovery q0 of a counting experiment (Cowan et
  al. 2011 eq. 97; with a background variance, Cowan 2012 eq. 20), unclipped; used by `sensitivity_and_gof.py
  asimov-z`, `expected_bands.py`, `project_uncertainty.py` and hep-ml's `skills/hep-ml/scripts/train_bdt.py`.
- `template_fit.py` `log_likelihood_barlow_beeston`, `nelder_mead`, `fit_yields_full`, `hessian_cov`: public names
  of the Barlow-Beeston likelihood, the minimizer, the full fit and the Hessian covariance, for callers outside
  `core/stats` (hep-detector's `skills/hep-detector/scripts/charge_confusion_rate.py`).

## Resonance searches (`resonance_search.py`)

`skills/hep-statistics/scripts/resonance_search.py` (hep-statistics DOM-8; NumPy and SciPy, imported when used) is
for bump hunts and resonance searches on a binned spectrum; every result is `[General method]`. When to use which
subcommand, the Davies problem and the interference regimes: [resonance searches](resonance-searches.md). The mass and
width are undefined without a signal, so every global p over a scan comes from background-only toys of the whole
scan; no global p is a local asymptotic formula with a trials factor guessed from the grid.

- `bumphunter --input F --toys N --seed S [--min-width 1] [--max-width W] [--sides excess|deficit|both]`: BumpHunter
  (Choudalakis 2011) with a known background: every window of contiguous bins, the exact Poisson tail of its count,
  t = -ln of the smallest tail, and the global p = the fraction of toys reaching the observed t (with its 95%
  Clopper-Pearson interval, and the upper bound when no toy reaches it; `toys-reach-observed` warns then). The best
  window, its local p and the trials factor are reported; a tail below the double range is computed in log space
  (`ln_local_p`; `local_p` is then 0 with a note).
- `scan --input F --toys N --seed S [--fit-levels 1 2]`: q0 at every template on a mass x width grid (Gaussian bin
  integrals, or `morph` references in mass morphed by `syst_templates.py` vertical, horizontal or moment morphing,
  with a leave-one-out closure that fails above an L1 distance of 0.05 `[Proposal]`, `morph-closure`, exit 1; with
  fewer than three reference masses no closure point is left and the run is incomplete, `closure-point-available`,
  exit 3). The
  global p comes from the toys; with one width the Gross-Vitells upcrossing expansion and with several widths the
  Vitells-Gross Euler characteristic (`euler_characteristic.py`) are fitted from the same toys and checked against
  them (`lee-toy-check`); the expansion is the headline only when that check holds, the grid resolves the template
  correlation (`grid-resolution`, neighbour correlation >= 0.8), the global p is at most 0.1 (`lee-domain`) and
  the toys reach the observed maximum fewer than 10 times.
  `asymptotic-counts` warns below 10 background events under the best template (bins above 1% of its peak).
- `interference-test --input F (--toys N --seed S --ensemble KIND [--theta-gen JSON] | --asymptotic)`: nu_k = b_k + g^2 S_k + g I_k,
  tested at g = 0 with both signs of g, on a model-spec card (`model_spec.py`) with optional Gaussian-constrained
  normalization nuisances on the background or on the signal (scaling S and I together). A nuisance theta of width w
  scales its samples by the HistFactory code-4 factor: (1 + w)^theta for theta >= 1, (1 - w)^(-theta) for
  theta <= -1 and a sixth-order polynomial matched in value, slope and curvature between; it is not the linear
  1 + w theta (equal at theta = 0 and +-1; for w = 0.1 within 8e-4 between and 0.81 against 0.80 at theta = -2). q = 2 (NLL(0) - NLL_min), the global fit
  started on both sides of 0 and at -r/2. The local p comes from toys (`toy_ensemble.py run_model`, the declared
  ensemble; plug-in needs `--theta-gen`, a JSON object {nuisance: value} of the generation point, recorded in
  `toys.generation`). `--asymptotic` gives a closed-form p only for a constant ratio r = I_k / S_k (the bounded
  Gaussian law in h = g^2 + r g with d = h_min / sigma_h: between 1/2 chi2_0 + 1/2 chi2_1 at d = 0 and chi2_1 for
  large d); for one such point without toys `toys-given` is recorded not-checked with the reason. With different S
  and I shapes `closed-form-regime` is not met (warned, no asymptotic p) and, without toys, the run is incomplete
  (exit 3): chi2_1 is not a conservative bound there. kappa = 3 sigma_g^2 / sigma_h is reported with
  `interference_dominated` (kappa <= 0.05 `[Proposal]`), but no p-value is read from it (not studied). Several `points` (masses or widths) give a local q per point and the global p of the
  largest from the same toys (no global p without toys).
- `interference-interval --input F --construction fc|cls --toys N --seed S --ensemble KIND [--theta-gen JSON]
  [--cl 0.95] [--points 41]`: the g values not excluded on a grid over `g_range`, by a Feldman-Cousins Neyman
  construction with the two-sided profile ratio or by CLs run separately for g >= 0 and g <= 0, both starting at
  g = 0; the allowed set is reported as its disjoint branches (`allowed_branches`, the outermost accepted grid values,
  split at every gap and every g interval that is not tested), never as their hull, with the next
  rejected grid values beyond them (`allowed_branches_outer`, stopped at `g_range` and at intervals not tested; an
  unresolved value is passed over). A CLs value the toys do not resolve (no background-only toy reaches the observed
  statistic) is listed in `unresolved_g` and makes the run incomplete (exit 3). Each resolved CLs row carries its toy
  MC range (`cls_mc_interval`, the 95% Clopper-Pearson ends of CLs+b over those of CLb); `cls-mc-resolved` warns
  where that range contains alpha. When CLs is accepted again beyond its first crossing on one side of g = 0 (for
  example at the partner branch of the exact symmetry) the single-crossing limit of that side is not reported
  (`cls_limits.not_reported`, `cls-single-crossing` warns): the allowed set is `allowed_branches`. Plug-in toys of
  every g are made at the `--theta-gen` nuisances (`generation`). `grid-edge` warns when a branch touches the grid
  edge. The conditional ensembles test every grid value that is excluded at the nominal nuisances and allowed at pulled
  ones, with toys at the conditional best fit on the data (`excluded_at_nominal` and `theta_gen` in the row,
  `grid.untested_g`); plug-in tests those that its point allows. `excluded-g-reachable` names every other one with the
  reason (no converged fit, the plug-in point, no pull within 40 prior widths, unconditional-prior). The coverage with these
  values has not been studied yet. `generation.tool_fit_g` lists the g whose conditional toys are drawn at the tool's own
  best fit: the values above, and allowed ones where the generator of `core/stats` does not converge (best fit on the
  moving bound). A CLs limit whose crossing lies across g that are not tested is named in
  `cls_limits.interpolated_across_untested_g` and in the warning `limit-across-untested-g`.

Positivity: points with a negative expectation at nominal nuisances are outside the parameter space, a declared bound
listed in the ledger (`expected-yield-positive`, with the excluded g intervals); a declared `physical_region` that
contains such a point is refused (`physical-region-positive`, exit 1). With constant r (and no bin with S_k = 0 and
I_k != 0) nu is invariant under g -> -g - r: the output names the mirror value, the interval has both branches, and an
exclusion is a statement about the pair (`two-branch-symmetry` warns). Exit codes: 0 ok; 1 refused or failed; 2
rejected input (also a background, observed count or expected count over `g_range` above 1e12, the range of the
Poisson toys); 3 incomplete (NumPy or SciPy missing, toys needed but not given, failed toy fits, an unresolved CLs
value, a morphing without a closure point, the applicability declaration missing). A fit whose minimum lies on the
positivity bound (a bin with no event where the expectation can reach 0; nuisances move the bound) is accepted when the
first- and second-order KKT conditions hold there: ledger item `boundary-minimum`, `g_hat_on_positivity_bound` for the
data, `toy_fits_on_positivity_bound` for the toys of an interval. Coverage next to the bound has not been measured
since this was added. Tool contract:
`contracts/tool_contracts/resonance_search.json`.

## Point sources and variability (`point_source.py`)

`skills/hep-statistics/scripts/point_source.py` (hep-statistics DOM-7; NumPy, imported when used) works on event lists
(CSV: `--ra-column`, `--dec-column`, default `ra_deg`, `dec_deg`, equatorial degrees; optional `--sigma-column` in deg
and `--energy-column`, log10 energy). The methods and their references are in
[astroparticle statistics](astroparticle-statistics.md#point-sources-test-statistics-periodicity-and-variability). The
point-spread function (`--psf-sigma-deg` or the per-event column) and the exposure come from hep-detector.

Likelihood (Braun et al. 2008): L(n_s, gamma) = prod_i [n_s / N S_i + (1 - n_s / N) B_i], 0 <= n_s <= N, TS =
2 ln [L(n_s_hat) / L(0)]. S_i is a von Mises-Fisher density with kappa_i = 1 / sigma_i^2 (radians), times the signal
energy PDF. B_i is the background density: with `--exposure-map` (`sky-exposure-map/1` of
[full-sky anisotropy](#full-sky-anisotropy-sky_anisotropypy), equatorial frame) an isotropic flux seen through the map.
A map uniform in right ascension ring by ring within 0.01 (the `scramble-symmetry` threshold, so every map that
scrambling accepts) is used as a declination profile: the ring means, linear in cos(theta) between ring centres. A scrambled event then keeps its density, which a pixel lookup would not, since HEALPix pixel
edges are not lines of constant declination;
without it the data's density in sin(declination) (`--sindec-bins`, default 20), uniform in right ascension. Each
is multiplied by the events' own energy histogram. The fit and the likelihood-ratio test of n_s = 0 run in
`core/stats/intervals.py` (INF-1). Energy PDF format `point-source-energy-pdf/1`: `format`, `log10_energy_edges` (k + 1
increasing values), `gammas` (m increasing indices), `signal` (m rows of k non-negative values, normalized per row),
optional `provenance`, `description`. `--gamma G` interpolates between the two neighbouring rows; `--gamma free`
takes the largest TS over the rows. S is normalized on the whole sphere, so near the edge of the exposure
E[S / B] < 1 under the signal and the fit is conservative there: `fit`, `stack` and `scan` (at the hottest position)
warn when less than 0.99 `[Proposal]` of the PSF lies on the exposed sky.

- `fit --source-ra-deg A --source-dec-deg D [--scrambles N --seed S]`: n_s_hat, gamma, TS and
  b_eff = N / (E_B[(S / B)^2] - 1), the background-only Gaussian-limit variance of n_s_hat as a count (expectation
  over the background density by quadrature). The asymptotic p (1/2 chi2_0 + 1/2 chi2_1, Chernoff 1954) is used only
  when the index is fixed (`gamma-identified`) and b_eff >= 100 (`asymptotic-counts`, `[Proposal]`, overridable).
  Otherwise both conditions are calibrated by scrambles: p = (k + F + 1) / (N + 1), with k scrambles at or above
  the observed TS and F failed ones, and the ledger records method-switched. Without scrambles the run is
  incomplete (exit 3) and `p_value` is null. With no excess, n_s stops on its bound 0 (ledger item
  `boundary-minimum`, a valid boundary minimum): TS = 0 and the asymptotic p is 1/2, the chi2_0 half of the mixture.
- `stack --catalogue CSV --weighting equal|column`: one n_s for S_i = sum_k w_k R_k S_ik / sum_k w_k R_k, where R_k is
  the relative exposure at source k (1 without a map) and the `weight` column is used with `column`. The p-value
  follows the rules of `fit`; b_eff is a lower bound here. `catalogue-fixed` warns unless
  `catalogue-fixed-before-unblinding` is declared. `acceptance-weighting` warns when no exposure map is given:
  then R_k = 1 and the stacked signal is weighted by the declared weights alone, with no detector acceptance at each
  source.
- `scan --grid healpix --nside n | --grid radec --ra-range LO HI --dec-range LO HI --step-deg D [--scrambles N --seed S]
  [--euler [--euler-levels U...]] [--out FILE]`: a TS map on the grid. HEALPix grids use only the exposed pixels when
  a map is given. The output gives the hottest position, the top five, and the hottest spot's local p, which is for
  reference only. The global p of the largest TS over the grid comes from scrambled skies scanned on the same grid
  (`scrambled-trials`; without scrambles the run is incomplete). The output also gives the trial factor
  p_global / p_local and N_eff = ln(1 - p_global) / ln(1 - p_local). `grid-resolution` warns when the spacing is above
  the median PSF width. With `--grid radec`, `--euler` adds the Euler-characteristic expansion of
  [2D look-elsewhere](#2d-look-elsewhere-look_elsewhere_2dpy-euler_characteristicpy). Its N1 and N2 are fitted from
  the scrambled maps, and it comes with its toy check (`euler-toy-check`, not-checked when the scrambles cannot resolve
  it). It is reported beside the scrambles, never instead of them. `--out` writes the map as `point-source-ts-map/1`.
- `bayesian-blocks --events CSV [--time-column t] | --bins CSV (start, stop, counts) --p0 P [--start T0 --stop T1]
  [--toys N --seed S]`: Scargle et al. (2013) blocks with the eq. 21 prior ncp = 4 - ln(73.53 p0 N^-0.478). The prior
  is an empirical calibration for event data. Each block gives its counts, rate and Poisson error. With `--toys`,
  constant-rate data sets with the same counts and span give the false-positive fraction and the p of variability
  (k + F + 1) / (N + 1). `prior-simulated` warns without toys. `--start` and `--stop` apply to event times only
  (rejected with `--bins`). A change point alone is not a significant flare.

Scrambling (`fit`, `stack`, `scan`) draws new right ascensions and keeps declinations, energies and PSF widths. Scramble
i uses toy_seed(S, i). With a map, `scramble-symmetry` refuses (exit 1) when the per-ring spread of the exposure in right
ascension is above 0.01 `[Proposal]`. Without a map, `ra-uniform-acceptance` must be declared; otherwise the run is
refused. A failed scramble, scrambled scan or constant-rate toy counts as exceeding (`toy-failure-rate`): a failed
fraction above 0.01 `[Proposal]` warns, above 0.05 `[Proposal]` the run is incomplete (exit 3, reason `toy-failures`).
Caps (rejected outside): 200000 events, 20000 grid positions (a radec grid is checked before it is built, and spans at
most 360 deg in right ascension), 100000 scrambles or toys (partition beyond), 1000 sources, 20000 block cells, 64 gamma
rows, PSF width in [0.01, 30] deg. Exit codes: 0 ok; 1 refused or failed (also an arithmetic error, as JSON with
`failure` `arithmetic-error`); 2 rejected input (also an `--out` file that cannot be written); 3 incomplete (a p-value
that needs scrambles, more than 5% failed scrambles or toys, NumPy missing, or the applicability declaration missing). Tool contract: `contracts/tool_contracts/point_source.json`.
